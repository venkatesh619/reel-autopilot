"""Tiny queue helper. Usage:
  qtool.py next [pending|ready]        print the id of the next item with that status (empty if none)
  qtool.py mark <id> <status> [--media-id X] [--permalink URL] [--note TEXT]
  qtool.py count <status>
  qtool.py caption <id>                print the final caption for posting
"""
import json, os, sys, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QP = os.path.join(ROOT, "queue", "queue.json"); CP = os.path.join(ROOT, "content", "reels.json")
q = json.load(open(QP, encoding="utf-8"))
cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "next":
    want = sys.argv[2] if len(sys.argv) > 2 else "pending"
    for it in q["items"]:
        if it["status"] == want: print(it["id"]); break
elif cmd == "count":
    print(sum(1 for it in q["items"] if it["status"] == sys.argv[2]))
elif cmd == "mark":
    rid, st = sys.argv[2], sys.argv[3]; extra = sys.argv[4:]
    for it in q["items"]:
        if it["id"] == rid:
            it["status"] = st
            if st == "posted": it["posted_at"] = datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"
            for i in range(0, len(extra) - 1, 2):
                it[extra[i].lstrip("-").replace("-", "_")] = extra[i + 1]
            break
    else: sys.exit("no such id " + rid)
    json.dump(q, open(QP, "w", encoding="utf-8"), indent=1)
elif cmd == "caption":
    r = json.load(open(CP, encoding="utf-8"))["reels"][sys.argv[2]]
    print(r["caption"].rstrip() + "\n\nVisuals in this video are AI-generated.")
else: sys.exit(__doc__)
