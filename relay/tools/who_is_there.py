"""Whether somebody has entered the relay on Cloudflare: its groups with their pilots, and how many sockets it
has, every few seconds until there is one. Neither the key nor the address is printed.

usage: who_is_there.py <seconds at most>
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

url, key = (Path(__file__).resolve().parents[1] / "connection.txt").read_text(encoding="utf-8").split()


def ask(path, data=None):
    request = urllib.request.Request(url + path, data=data, headers={"apikey": key, "Content-Type": "application/json", "User-Agent": "scDashBoard-check"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        return json.load(answer)


until = time.monotonic() + float(sys.argv[1])
while True:
    groups = [(group["name"] if group["permanent"] else "a group of theirs", group["pilots"]) for group in ask("/rest/v1/rpc/groups_list", b"{}")]
    sockets = ask("/status")["sockets"]
    if sockets or time.monotonic() > until:
        print(time.strftime("%H:%M:%S"), "sockets:", sockets, "| groups and pilots:", groups)
        break
    time.sleep(10)
