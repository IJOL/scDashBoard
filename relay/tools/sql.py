"""SQL on the published relay: a SELECT with the players' connection, or anything with the owner's key.

usage: sql.py "select * from calibration"
       sql.py "delete from calibration where body = 'Pyro4'" --run

Without --run nothing can change, whatever it says. A row in each line, as JSON. The connection is relay/connection.txt
and the owner's key relay/admin-key.txt, which publish.py --new-admin-key makes; neither is printed.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

RELAY = Path(__file__).resolve().parents[1]


def ask(url, key, query, admin=None):
    """(status, what it answers); with `admin`, the owner's key, the query may change things."""
    request = urllib.request.Request(f"{url}/rest/v1/rpc/sql_{'run' if admin else 'read'}", data=json.dumps({"query": query}).encode("utf-8"), method="POST",
                                     headers={"apikey": key, "Content-Type": "application/json", "User-Agent": "scDashBoard-check",
                                              **({"Authorization": f"Bearer {admin}"} if admin else {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as exc:
        text = exc.read()
        try:
            return exc.code, json.loads(text)
        except ValueError:
            return exc.code, {"message": text[:200].decode("utf-8", "replace")}


def main(args, connection=None, admin=None):
    queries = [one for one in args if one != "--run"]
    if len(queries) != 1:
        print(__doc__)
        return 2
    runs = "--run" in args
    url, key = connection or (RELAY / "connection.txt").read_text(encoding="utf-8").split()
    if runs and admin is None:
        file = RELAY / "admin-key.txt"
        admin = file.read_text(encoding="utf-8").strip() if file.is_file() else ""
    if runs and not admin:
        print("there is no relay/admin-key.txt: publish.py <commit> --new-admin-key makes it")
        return 1
    status, said = ask(url, key, queries[0], admin if runs else None)
    if status != 200:
        print(f"refused ({status}): {said.get('message')}")
        return 1
    for row in said["rows"] if runs else said:
        print(json.dumps(row, ensure_ascii=False))
    if runs:
        print(f"written: {said['written']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
