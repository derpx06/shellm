// Real recorded answers (scripts/record_demos.py). Only requests listed here are shown; each was read and is right. Never hand-edit a command.
import data from "../data/demos.json";
export const DISTROS = [["debian", "Debian, Ubuntu"], ["rhel", "Fedora, RHEL"], ["arch", "Arch"], ["alpine", "Alpine"], ["suse", "openSUSE"]];
export function answer(request, distro = "arch") {
  const a = data.answers.find(x => x.request === request && x.distro === distro);
  if (!a) throw new Error(`no recording for "${request}" on ${distro}`);
  return { q: a.request, c: a.command, risk: a.risk, why: a.why.join("; ") };
}
export const MARK = { red: "!!", yellow: "!", change: "~", safe: "" };
