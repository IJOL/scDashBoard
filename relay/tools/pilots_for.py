"""Waits until the user makes a group, and puts invented pilots in it with the tester (tools/realtime_tester.py).

usage: pilots_for.py <name of the group> <its password> <pilots> <minutes to wait at most> [more for the tester, as --places FILE]
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
url, key = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
name, password, pilots, minutes = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
until = time.monotonic() + minutes * 60
told = ""
while time.monotonic() < until:
    request = urllib.request.Request(url + "/rest/v1/rpc/groups_list", data=b"{}", headers={"apikey": key, "Content-Type": "application/json", "User-Agent": "scDashBoard-check"})
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            groups = json.load(answer)
    except OSError:
        groups = []
    found = next((one for one in groups if one["name"].lower() == name.lower()), None)
    now = "not there yet" if found is None else f"private {found['private']}, orders {found['orders']}, pilots {found['pilots']}"
    if now != told:
        told = now
        print(time.strftime("%H:%M:%S"), now, flush=True)
    if found and found["orders"]:
        sys.exit(subprocess.run([sys.executable, "-u", "-B", str(REPO / "tools" / "realtime_tester.py"), "--pilots", pilots, "--group", found["name"], "--password", password, *sys.argv[5:]], cwd=REPO).returncode)
    time.sleep(4)
print("nobody made it")
