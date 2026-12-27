"""How much processor each call to the relay on Cloudflare takes, as Cloudflare itself counts it (wrangler tail),
while live_passwords.py makes private groups. Of each event only its name, its outcome and its times are looked at:
the rest (addresses, headers) is neither printed nor kept.

usage: cpu_time.py <tree> [groups]
"""
import collections
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
environment = dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_HIDE_BANNER="true", CI="1")
tail = subprocess.Popen(["node", str(HERE.parent / "node_modules/wrangler/bin/wrangler.js"), "tail", "relay", "--format", "json"],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=HERE.parent, env=environment)
events, trouble = [], []


def listen():
    text, decoder = "", json.JSONDecoder()
    for line in tail.stdout:
        text += line
        while text.strip():
            text = text.lstrip()
            try:
                event, end = decoder.raw_decode(text)
            except ValueError:
                break  # not whole yet
            text = text[end:]
            what = event.get("event") or {}
            asked = (what.get("request") or {}).get("url") or ""
            name = asked.split("?")[0].rsplit("/", 1)[-1] if asked else ("a message" if "webSocketEvent" in what or "getWebSocketEvent" in what else "other")
            events.append((event.get("executionModel") or event.get("entrypoint") or "", name, event.get("outcome"), event.get("cpuTime"), event.get("wallTime")))


threading.Thread(target=listen, daemon=True).start()
threading.Thread(target=lambda: trouble.extend(line.strip() for line in tail.stderr), daemon=True).start()
time.sleep(8)
if tail.poll() is None:
    done = subprocess.run([sys.executable, "-B", str(HERE / "live_passwords.py"), sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "20"],
                          capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    print(done.stdout.strip())
    time.sleep(4)
if tail.poll() is None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(tail.pid)], capture_output=True)  # ours, with what it started
print("\n".join(trouble)[:600])
groups = collections.defaultdict(list)
for model, name, outcome, cpu, wall in events:
    groups[(model, name)].append((outcome, cpu, wall))
for (model, name), seen in sorted(groups.items()):
    times = sorted(cpu for _outcome, cpu, _wall in seen if cpu is not None)
    if times:
        print(f"{model:15} {name:24} {len(seen):4} times | processor: half in {statistics.median(times):.0f} ms, the most {times[-1]:.0f} ms | "
              f"{dict(collections.Counter(outcome for outcome, _cpu, _wall in seen))}")
