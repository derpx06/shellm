"""The model: a GGUF file run by llama.cpp (llama-cpp-python), same prompt format and sampling as training/eval.
How it is loaded depends on free RAM (see mode()); a smaller copy is made on this machine when RAM is short."""
import os, sys
from collections import Counter
from .core import SYSTEM, normalise, parse_output

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ("shellm-q8.gguf", "shellm-f16.gguf")  # the full model, preferred first
SMALL = "shellm-small.gguf"  # made here from the full file by make_small()
env_mb = lambda name, default: int(os.environ.get(name) or default)


def data_dir(): return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "shellm")


def models():
    """The full model files of the first folder that has any: $SHELLM_MODEL_DIR, the install folder, a source checkout."""
    for d in (os.environ.get("SHELLM_MODEL_DIR"), os.path.join(data_dir(), "model"), os.path.join(HERE, "..", "outputs", "gguf")):
        found = [os.path.join(d, f) for f in FILES if d and os.path.isfile(os.path.join(d, f))]
        if found: return found
    return []


def available_mb():
    if os.environ.get("SHELLM_FAKE_MEM_MB"): return int(os.environ["SHELLM_FAKE_MEM_MB"])  # for tests
    try: return next(int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if l.startswith("MemAvailable"))
    except (OSError, StopIteration): return 8192


def pressure():
    """Share of the last 10 s some task waited for memory (Linux PSI); 0 where the kernel does not report it."""
    if os.environ.get("SHELLM_FAKE_PRESSURE"): return float(os.environ["SHELLM_FAKE_PRESSURE"])
    try: return float(open("/proc/pressure/memory").readline().split("avg10=")[1].split()[0])
    except (OSError, IndexError, ValueError): return 0.0


def mode(free=None):
    """full: full file, background model kept 10 min.  lean: small copy if made, kept 2 min.
    tiny: small copy if made, no background model, one answer.  none: too little RAM to load anything."""
    free = available_mb() if free is None else free
    if free >= env_mb("SHELLM_FULL_MB", 1500): return "full"
    if free >= env_mb("SHELLM_LEAN_MB", 600): return "lean"
    if free >= env_mb("SHELLM_TINY_MB", 350): return "tiny"
    return "none"


def stamp(src):
    """Identifies the full file a small copy was made from: a new model makes the old copy useless."""
    st = os.stat(src)
    return f"{os.path.basename(src)} {st.st_size} {int(st.st_mtime)}\n"


def small_for(src):
    """The small copy made from src, if it is there and current."""
    path = os.path.join(os.path.dirname(src), SMALL)
    try: return path if open(path + ".from").read() == stamp(src) and os.path.isfile(path) else None
    except OSError: return None


def pick(found, how):
    """The file to load for this mode."""
    return (how != "full" and small_for(found[0])) or found[0]


def make_small(src=None, threads_=2):
    """Write a 4-bit copy of the full model next to it (llama.cpp cannot shrink a model while loading it, so this makes a file).
    Kept only if it answers a few plain requests sensibly. Returns the path, or raises."""
    import ctypes, llama_cpp
    src = src or (models() or [None])[0]
    if not src: raise FileNotFoundError("no model file to shrink")
    out = os.path.join(os.path.dirname(src), SMALL); part = out + ".part"
    p = llama_cpp.llama_model_quantize_default_params()
    p.ftype, p.allow_requantize, p.nthread = llama_cpp.LLAMA_FTYPE_MOSTLY_Q4_K_M, True, threads_
    try:
        if llama_cpp.llama_model_quantize(src.encode(), part.encode(), ctypes.byref(p)) != 0: raise RuntimeError("shrinking the model failed")
        m = Model(part, check_ram=False)
        for request, program in (("list the files here", "ls"), ("show free disk space", "df"), ("show running processes", "ps")):
            got = normalise(parse_output(m.generate(request, "posix", n=1)[0]))
            if not got.split()[:1] or program not in got: raise RuntimeError(f"the small copy answered {got!r} to {request!r}")
        del m
        os.replace(part, out)
        with open(out + ".from", "w") as f: f.write(stamp(src))
        return out
    finally:
        if os.path.exists(part): os.remove(part)


def threads():
    """Physical cores, at most 4: more threads spill onto slow cores and hyper-threads."""
    try: n = len({open(f"/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list").read() for i in os.sched_getaffinity(0)})
    except OSError: n = os.cpu_count() or 2
    return int(os.environ.get("SHELLM_THREADS") or max(1, min(4, n)))


def prompt(request, tag, examples=()):
    request = request.replace("<|", "< |")[:1000]  # a request cannot forge chat markers or overflow the context
    head = "Verified similar commands:\n" + "".join(f"- {c}\n" for c in examples) + "\n" if examples else ""  # same text as data/v16/rag_data.py
    return f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\n{head}[{tag}] {request}<|im_end|>\n<|im_start|>assistant\n"


def looks_like_gguf(path):
    """A truncated or wrong file gives a plain message instead of a crash inside llama.cpp."""
    try:
        with open(path, "rb") as f: ok = f.read(4) == b"GGUF"
        return ok and os.path.getsize(path) > 50_000_000
    except OSError: return False


class Model:
    def __init__(self, path=None, check_ram=True):
        from llama_cpp import Llama
        self.mode = mode() if check_ram else "full"
        if self.mode == "none": raise MemoryError(f"only {available_mb()} MB of RAM is free; shellm needs about {env_mb('SHELLM_TINY_MB', 350)} MB. Close something and try again.")
        found = models()
        if not path and not found: raise FileNotFoundError("no model found: run  shellm --setup")
        self.path = path or pick(found, self.mode)
        if not looks_like_gguf(self.path): raise OSError(f"the model file {self.path} is damaged: run  shellm --setup  to get it again")
        self.llm = Llama(model_path=self.path, n_ctx=1536, n_threads=threads(), n_threads_batch=threads(), verbose=False)

    def generate(self, request, tag, n=4, agree=None, max_new=96, examples=()):
        """1 greedy + up to n-1 sampled answers. agree=3 stops as soon as 3 are identical (more cannot change the verdict)."""
        ids = self.llm.tokenize(prompt(request, tag, examples).encode("utf-8", "replace"), add_bos=False, special=True)
        out, seen = [], Counter()
        for i in range(n):
            r = self.llm.create_completion(ids, max_tokens=max_new, temperature=0.0 if i == 0 else 0.7, top_p=0.95, top_k=50, min_p=0.0, repeat_penalty=1.0, stop=["<|im_end|>"])
            out.append(r["choices"][0]["text"])
            seen[normalise(parse_output(out[-1]))] += 1
            if agree and max(seen.values()) >= agree: break
        return out


if __name__ == "__main__" and sys.argv[1:] == ["--make-small"]:  # run detached by serve.py at low priority
    os.nice(19)
    print(make_small())
