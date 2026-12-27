"""What the relay on Cloudflare answers from the second it is published: one list every 0.4 s for a while, and
each answer that is not a 200, with its body. The key is never printed.

usage: after_publish.py <seconds>
"""
import collections
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
url, key = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
began, seen, odd = time.monotonic(), collections.Counter(), []
while time.monotonic() - began < float(sys.argv[1]):
    request = urllib.request.Request(url + "/rest/v1/rpc/groups_list", data=b"{}", method="POST",
                                     headers={"apikey": key, "Content-Type": "application/json", "User-Agent": "scDashBoard-check"})
    at = round(time.monotonic() - began, 1)
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            seen[answer.status] += 1
    except urllib.error.HTTPError as exc:
        seen[exc.code] += 1
        odd.append((at, exc.code, exc.read()[:120].decode("utf-8", "replace").replace(key, "<key>")))
    except OSError as exc:
        seen[type(exc).__name__] += 1
        odd.append((at, type(exc).__name__, str(exc)[:120]))
    time.sleep(0.4)
print("answers:", dict(seen))
for one in odd[:25]:
    print("  ", one)
