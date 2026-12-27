"""Give the local model (qwen4 on Basalt, port 8088) one file to write, run the tests on a copy of
the tree, and hand it back what fails, until they pass or the rounds run out.

usage: loop.py <job.json>

job: {"tree": source tree, "out": work folder, "file": path to write (relative), "prompt": prompt file,
      "tests": [test files], "rounds": 6, "max_tokens": 24000, "start": optional first version}
The source tree is never touched: it works on <out>/tree. The best version is left in <out>/best.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "http://127.0.0.1:8088/v1/chat/completions"
SKIP = shutil.ignore_patterns("__pycache__", ".git", ".superpowers", "config.json", "*.jsonl", "images")
SHOW = 6000  # characters of failures handed back


def ask(messages, max_tokens):
    body = {"model": "qwen4-35b-a3b", "messages": messages, "max_tokens": max_tokens, "temperature": 0.3}
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=1500) as answer:
        data = json.load(answer)
    choice = data["choices"][0]
    return choice["message"].get("content") or "", choice.get("finish_reason"), data.get("usage", {}), time.monotonic() - started


def code_of(text):
    """The longest fenced block of the answer."""
    blocks = re.findall(r"```(?:python|py)?[^\n]*\n(.*?)```", text, re.DOTALL)
    return max(blocks, key=len) if blocks else None


def run_tests(tree, tests):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")

    def one(test):
        try:
            done = subprocess.run([sys.executable, "-B", test], cwd=tree, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=120)
            return test, done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired as exc:
            return test, 1, (exc.stdout or b"").decode("utf-8", "replace") + "\nFAIL the test file did not end in 120 s"
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, tests))


def report(results):
    """What the model gets back: the failed checks and the tracebacks, never the whole output."""
    parts, failed = [], 0
    for test, code, output in results:
        lines = output.splitlines()
        if code == 0 and lines and lines[-1].strip() == "FAILURES: none":
            continue
        fails = [line for line in lines if line.startswith("FAIL ")]
        failed += max(1, len(fails))
        extra = []
        for match in re.finditer(r"Traceback \(most recent call last\):\n(?:.*\n)*?\S.*", output):
            extra.append("\n".join(match.group(0).splitlines()[-9:]))
        parts.append(f"## {test} (exit {code})\n" + "\n".join(line[:500] for line in fails) + "\n\n" + "\n\n".join(extra[:6]))
        if not fails and not extra:
            parts.append(output[-1500:])
    return failed, "\n".join(parts)[:SHOW]


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(job["out"])
    tree = out / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    for part in ("src", "tests", "tools", "packages"):
        shutil.copytree(Path(job["tree"]) / part, tree / part, ignore=SKIP)
    for test in job["tests"]:  # the copy's tests show the traceback of an unexpected exception
        path = tree / test
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("    except Exception as exc:  # reported, never a traceback\n",
                                     "    except Exception as exc:\n        import traceback; traceback.print_exc(file=sys.stdout)\n"), encoding="utf-8")
    messages = [{"role": "user", "content": Path(job["prompt"]).read_text(encoding="utf-8")}]
    best = None
    target = tree / job["file"]
    for number in range(1, job.get("rounds", 6) + 1):
        try:
            text, finish, usage, took = ask(messages, job.get("max_tokens", 24000))
        except Exception as exc:
            print(f"round {number}: the model did not answer: {exc}", flush=True)
            break
        (out / f"answer-{number}.md").write_text(text, encoding="utf-8")
        code = code_of(text)
        print(f"round {number}: {usage.get('completion_tokens', 0)} tokens in {took:.0f} s, {finish}, "
              f"{len(code.splitlines()) if code else 0} lines", flush=True)
        if not code:
            messages += [{"role": "assistant", "content": text[-3000:]},
                         {"role": "user", "content": "I found no fenced code block. Answer with the complete file in one ```python block."}]
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8", newline="\n")
        failed, said = report(run_tests(tree, job["tests"]))
        print(f"          {failed} failed checks", flush=True)
        if best is None or failed < best[0]:
            best = (failed, number)
            (out / "best").mkdir(exist_ok=True)
            shutil.copy(target, out / "best" / target.name)
        (out / f"fails-{number}.txt").write_text(said, encoding="utf-8")
        if failed == 0:
            print("all pass", flush=True)
            break
        # keep the conversation short: the task, the last file, what fails
        messages = messages[:1] + [
            {"role": "assistant", "content": f"```python\n{code}```"},
            {"role": "user", "content": "The tests ran on that file. These checks failed:\n\n" + said
             + "\n\nFind the cause of each one in your file and fix it, without breaking the checks that pass. The tests are right. "
               "Answer with the complete corrected file in one ```python block."}]
    print("best:", best, flush=True)


main()
