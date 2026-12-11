#!/usr/bin/env python
"""Declaude runner: codex Astra at max reasoning effort is the editor; Gemini through agy is an optional second list.

usage: python run_declaude.py <workdir> [--dry-run] [--only codex|gemini] [--gemini MODEL_ID]
<workdir> must contain declaude-prompt.md and copy-for-review.txt.

  codex   (always, unless --only gemini) newest `gpt-<version>-astra` in `codex debug models`, effort `max`.
          Writes codex.json, codex.events.jsonl, codex.err. Both files go to the model inline on stdin, so it
          needs no tools and runs in the read-only sandbox.
  gemini  (only with --gemini MODEL_ID or --only gemini) one model id copied from `agy models`.
          Writes gemini.json. agy has no version numbers to sort by any more (Gemini 4 Hydrogen / Carbon /
          Neon), so the id is never guessed here: read `agy models` and `agy changelog` and pass it.

Each side prints its items. Old codex.json / gemini.json in the workdir are overwritten: one workdir per page version.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

# The pages under review are full of Japanese; a cp1252 stdout kills the run
# after the models have already been paid for.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EFFORT = "max"
CODEX_TIMEOUT_S = 45 * 60

AGY = os.path.join(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe")
if not os.path.exists(AGY):
    AGY = "agy"


def codex_exe():
    found = shutil.which("codex")
    if not found:
        raise SystemExit("codex is not on PATH")
    return found


def codex_catalog():
    out = subprocess.run([codex_exe(), "debug", "models"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL).stdout
    start = out.find("{")
    if start < 0:
        raise SystemExit("`codex debug models` printed no JSON")
    return json.loads(out[start:]).get("models", [])


def newest_astra(models):
    """Highest gpt-<version>-astra by numeric version that offers the `max` effort."""
    best, best_v = None, ()
    for m in models:
        mm = re.match(r"gpt-(\d+(?:\.\d+)*)-astra$", m.get("slug") or "")
        if not mm:
            continue
        efforts = [e.get("effort") if isinstance(e, dict) else e for e in m.get("supported_reasoning_levels") or []]
        if EFFORT not in efforts:
            continue
        v = tuple(int(x) for x in mm.group(1).split("."))
        if v > best_v:
            best, best_v = m["slug"], v
    if not best:
        raise SystemExit("no gpt-*-astra model with effort `%s` in `codex debug models`" % EFFORT)
    return best


def agy_models():
    out = subprocess.run([AGY, "models"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         stdin=subprocess.DEVNULL).stdout
    return [line.split("\t")[0].strip() for line in out.splitlines() if "\t" in line]


def first_array(text):
    """The first balanced top-level [ ... ] in the response that parses as JSON.

    A greedy `\\[.*\\]` swallows the "Left alone" prose the prompt asks for
    after the array, and then fails to parse the lot. Balance the brackets
    instead, ignoring any inside strings.
    """
    start = text.find("[")
    while start >= 0:
        depth, instr, esc = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if instr:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    instr = False
                continue
            if c == '"':
                instr = True
            elif c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find("[", start + 1)
    return []


def show(response):
    items = first_array(response)
    for i, it in enumerate(items, 1):
        print("  #%d [%s/%s] %s" % (i, it.get("tell"), it.get("confidence"), (it.get("where") or "")[:40]))
        print("    O: %s" % (it.get("original") or "")[:220])
        print("    R: %s" % (it.get("rewrite") or "")[:220])
    la = response.find("Left alone")
    if la >= 0:
        print("  " + response[la:la + 600].replace("\n", "\n  "))
    return items


def run_codex(workdir, model, dry):
    wd = os.path.abspath(workdir)
    nonce = "codex-%d" % int(time.time())
    prompt_md = open(os.path.join(wd, "declaude-prompt.md"), encoding="utf-8").read()
    copy = open(os.path.join(wd, "copy-for-review.txt"), encoding="utf-8").read()
    prompt = ("Run %s. Two files follow inline. Do exactly what declaude-prompt.md says, applied to "
              "copy-for-review.txt. Everything you need is below: run no commands and read no other files. "
              "Output only what declaude-prompt.md asks for.\n\n"
              "===== declaude-prompt.md =====\n%s\n\n===== copy-for-review.txt =====\n%s\n===== end =====\n"
              % (nonce, prompt_md, copy))
    last = os.path.join(wd, "codex.last.txt")
    cmd = [codex_exe(), "exec", "-m", model, "-c", 'model_reasoning_effort="%s"' % EFFORT,
           "-s", "read-only", "-c", 'approval_policy="never"', "--skip-git-repo-check", "--ephemeral",
           "-C", wd, "--json", "-o", last, "-"]
    print("[codex] model=%s effort=%s" % (model, EFFORT))
    if dry:
        print("  " + " ".join('"%s"' % c if " " in c else c for c in cmd) + "   (prompt on stdin, %d chars)" % len(prompt))
        return None
    if os.path.exists(last):
        os.remove(last)
    t0 = time.time()
    with open(os.path.join(wd, "codex.events.jsonl"), "w", encoding="utf-8") as ev, \
            open(os.path.join(wd, "codex.err"), "w", encoding="utf-8") as err:
        try:
            rc = subprocess.run(cmd, input=prompt, stdout=ev, stderr=err, cwd=wd, text=True, encoding="utf-8",
                                timeout=CODEX_TIMEOUT_S).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    usage = {}
    for line in open(os.path.join(wd, "codex.events.jsonl"), encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "turn.completed":
            for k, v in (e.get("usage") or {}).items():
                if isinstance(v, (int, float)):
                    usage[k] = usage.get(k, 0) + v
    response = open(last, encoding="utf-8", errors="replace").read() if os.path.exists(last) else ""
    json.dump({"model": model, "effort": EFFORT, "exit": rc, "duration_seconds": round(time.time() - t0),
               "usage": usage, "response": response},
              open(os.path.join(wd, "codex.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("  exit=%s %.0fs usage=%s" % (rc, time.time() - t0, usage))
    if not response:
        print("  no answer; see codex.err and codex.events.jsonl")
        return None
    return show(response)


def run_gemini(workdir, model, dry):
    wd = os.path.abspath(workdir)
    nonce = "gemini-%d" % int(time.time())
    prompt = ("Run %s: Read the files %s and %s and do exactly what declaude-prompt.md says. "
              "Output only what it asks for." % (nonce, os.path.join(wd, "declaude-prompt.md"),
                                                 os.path.join(wd, "copy-for-review.txt")))
    cmd = [AGY, "--print", prompt, "--add-dir", wd, "--new-project", "--model", model,
           "--output-format", "json", "--print-timeout", "12m", "--dangerously-skip-permissions"]
    print("[gemini] model=%s" % model)
    if dry:
        print("  " + " ".join('"%s"' % c if " " in c else c for c in cmd))
        return None
    out = os.path.join(wd, "gemini.json")
    with open(out, "w", encoding="utf-8") as f, open(out + ".err", "w") as err:
        subprocess.run(cmd, stdout=f, stderr=err, stdin=subprocess.DEVNULL, cwd=wd)
    try:
        d = json.load(open(out, encoding="utf-8"))
    except Exception as e:
        print("  no JSON (%s); see %s.err" % (e, out))
        return None
    print("  status=%s %.0fs" % (d.get("status"), d.get("duration_seconds") or 0))
    return show(d.get("response", ""))


if __name__ == "__main__":
    argv = sys.argv[1:]
    opts = {}
    for flag in ("--only", "--gemini"):
        if flag in argv:
            k = argv.index(flag)
            if k + 1 >= len(argv):
                raise SystemExit("%s needs a value" % flag)
            opts[flag] = argv[k + 1]
            del argv[k:k + 2]
    dry = "--dry-run" in argv
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    workdir = args[0]
    only = opts.get("--only")
    if only not in (None, "codex", "gemini"):
        raise SystemExit("--only takes codex or gemini")
    for name in ("declaude-prompt.md", "copy-for-review.txt"):
        if not os.path.exists(os.path.join(workdir, name)):
            raise SystemExit("missing %s in %s" % (name, workdir))
    prompt_text = open(os.path.join(workdir, "declaude-prompt.md"), encoding="utf-8").read()
    if re.search(r"\[[A-Z][A-Z ,'-]{6,}\]", prompt_text):
        raise SystemExit("declaude-prompt.md still has an unfilled [PLACEHOLDER]; describe the page first")
    gemini = opts.get("--gemini")
    if only == "gemini" and not gemini:
        raise SystemExit("--only gemini needs --gemini MODEL_ID (copy one from `agy models`)")
    if gemini:
        listed = agy_models()
        if gemini not in listed:
            raise SystemExit("%s is not in `agy models`: %s" % (gemini, ", ".join(listed)))
        if gemini.startswith("claude-"):
            raise SystemExit("the second list is there for a different model's eyes; pick a gemini-* id")
    if only in (None, "codex"):
        astra = newest_astra(codex_catalog())
        print("resolved: editor=%s effort=%s" % (astra, EFFORT))
        run_codex(workdir, astra, dry)
    if gemini and only in (None, "gemini"):
        run_gemini(workdir, gemini, dry)
