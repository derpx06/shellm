// Facts and recorded answers used across the site. Commands come only from demos.json.
import demos from "../data/demos.json";
export const CMD = "curl -fsSL https://shellm.derpx06.com/install.sh | sh";
export const REPO = "https://github.com/derpx06/shellm";
export const DISTROS = [["debian", "Debian, Ubuntu"], ["rhel", "Fedora, RHEL"], ["arch", "Arch"], ["alpine", "Alpine"], ["suse", "openSUSE"]];
export const ASKS = ["what is using port 8080", "install htop", "delete everything in build", "undo my last commit but keep the changes", "find files bigger than 100MB", "ping a server", "update everything"];
export function answer(request, distro = "arch") {
  const a = demos.answers.find(x => x.request === request && x.distro === distro)
    ?? demos.answers.find(x => x.request === request && x.distro === "arch" && !x.per_distro);
  if (!a) throw new Error(`no recording for "${request}" on ${distro}`);
  return { q: request, c: a.command, risk: a.risk, why: [...a.why, ...a.notes].join("; ").replace(/changes something: /g, "") };
}
export const RISKS = [
  ["red", "!!", "Can destroy data", "It can destroy data or take the machine down.", "delete everything in build"],
  ["yellow", "!", "Know this first", "Services, network, admin rights, overwriting, or code it cannot check.", "remove nginx"],
  ["change", "~", "Changes something", "Your files or settings will be different afterwards.", "undo my last commit but keep the changes"],
  ["safe", "", "Only looks", "Every part is a known read-only command, so there is no mark.", "show hidden files"],
];
export const CHECKS = [
  ["It parses", "The shell is asked to read the command without running it."],
  ["The program is real", "The first word has to be a command it knows. Anything else is marked."],
  ["The flags exist", "Options are compared with the manual page on your machine."],
  ["The answers agree", "When there is doubt, several answers are compared and you can pick."],
];
export const MEMORY = [
  ["1.5 GB or more", "Full", "The whole model, kept ready for 10 minutes."],
  ["0.6 to 1.5 GB", "Lean", "A smaller copy of about 400 MB, kept for 2 minutes."],
  ["0.35 to 0.6 GB", "Tiny", "Loaded for one question and gone after it."],
];
export const FAQ = [
  ["Can it be wrong?", "Yes. It is a beta with a very small model. Read every command before you press Enter."],
  ["Does it run anything by itself?", "Never. It only puts text on your prompt."],
  ["Does it need the internet?", "To install, and once a day to ask whether a newer version exists (no words and no ID are sent; we count you once as an anonymous visitor, using a scrambled form of your network address that cannot be turned back into it). Everything else works offline. Turn the check off with shellm --update-check off."],
  ["What if I don't name the file?", "It leaves a gap in the command for you to fill in."],
  ["Does it work on macOS or Windows?", "Native Windows and macOS are coming soon. Today it runs on Linux, including WSL on Windows."],
  ["Which shells?", "bash, zsh and fish. It needs Python 3.10 or newer, on x86_64 with AVX2 or on aarch64."],
  ["How do I remove it?", "Run shellm --uninstall."],
];
export const LINKS = [["Docs", "/docs/"], ["How it was built", "/how-it-was-built/"], ["Changelog", "/changelog/"], ["GitHub", REPO], ["Model", "https://huggingface.co/Manas200/nl2sh-shellm-small"], ["Training data", "https://huggingface.co/datasets/Manas200/nl2sh-shellm-small-data"]];
export const CREDITS = "MIT code. Built on Qwen2.5-Coder (Apache 2.0) with data including tldr-pages (CC BY 4.0), NL2Bash and NL2SH-ALFA (MIT).";

// Requests passed, in percent; null = not run. alfa: the public test InterCode-ALFA (300). own: our everyday test (676).
// Others are general models not trained for shell. alfa: as published by that test's authors (arXiv 2502.06858, table 5). own: run and judged by us.
export const TESTS = [["alfa", "Public test", "InterCode-ALFA, 300"], ["own", "Our test", "everyday, 676"]];
export const BOARD = [
  { name: "shellm-small", size: "0.5B", ours: true, alfa: 62, own: 84 },
  { name: "Qwen Coder", size: "7B", alfa: 62, own: 81 },
  { name: "Qwen Coder", size: "3B", alfa: 58, own: 69 },
  { name: "Llama 3.1", size: "8B", alfa: 56, own: 70 },
  { name: "Qwen Coder", size: "1.5B", alfa: 50, own: 58 },
  { name: "Llama 3.2", size: "3B", alfa: 49, own: 49 },
  { name: "Qwen Coder", size: "0.5B", alfa: 36, own: 37 },
  { name: "Llama 3.2", size: "1B", alfa: 34, own: 28 },
];
