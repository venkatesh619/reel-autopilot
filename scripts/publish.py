"""Publish one Reel through the official Instagram API (Instagram Login), with the AI label switched on.
Works with the Unified Login (system-user token, graph.facebook.com).
Usage: publish.py --video-url URL --caption-file FILE [--result out.json] [--dry-run]
env: IG_USER_ID, IG_ACCESS_TOKEN, optional IG_API_VERSION (default v27.0), IG_APP_SECRET (only if Meta demands appsecret_proof), IG_GRAPH_BASE (tests)
Never retries media_publish on its own: a retry after an unclear failure could double-post.
"""
import os, sys, json, time, argparse, hmac, hashlib, requests
ap = argparse.ArgumentParser()
ap.add_argument("--video-url", required=True); ap.add_argument("--caption-file", required=True)
ap.add_argument("--result", default="publish_result.json"); ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--poll-seconds", type=int, default=30); ap.add_argument("--max-wait", type=int, default=900)
a = ap.parse_args()
uid, tok = os.environ.get("IG_USER_ID", "").strip(), os.environ.get("IG_ACCESS_TOKEN", "").strip()
ver = os.environ.get("IG_API_VERSION", "").strip()
# New Meta apps use "Unified Login": system-user token, graph.facebook.com. Override with IG_GRAPH_BASE if ever needed.
base = os.environ.get("IG_GRAPH_BASE") or ("https://graph.facebook.com/" + (ver or "v27.0"))
secret = os.environ.get("IG_APP_SECRET", "").strip()
caption = open(a.caption_file, encoding="utf-8").read().strip()
if not uid or not tok: sys.exit("IG_USER_ID / IG_ACCESS_TOKEN secrets are missing.")

def call(method, path, **data):
    data = dict(data); data["access_token"] = tok
    if secret: data["appsecret_proof"] = hmac.new(secret.encode(), tok.encode(), hashlib.sha256).hexdigest()
    r = requests.request(method, f"{base}/{path}", data=data if method == "POST" else None,
                         params=None if method == "POST" else data, timeout=120)
    try: j = r.json()
    except Exception: j = {"raw": r.text[:300]}
    if r.status_code >= 400 or "error" in j:
        err = j.get("error", j)
        msg = f"Instagram API error ({r.status_code}) on {method} {path}: {json.dumps(err)[:500]}"
        if r.status_code in (400, 401) and isinstance(err, dict) and err.get("code") in (190, 102):
            msg += "\nTOKEN_EXPIRED: generate a new token and update the IG_ACCESS_TOKEN secret."
        sys.exit(msg)
    return j

me = call("GET", uid, fields="username")
print("Token OK for account:", me.get("username"))
# the video must be reachable by Instagram's servers
ok = False
for _ in range(36):
    try:
        r = requests.get(a.video_url, stream=True, timeout=30); ct = r.headers.get("content-type", ""); r.close()
        if r.status_code == 200: ok = True; print("Video URL reachable, content-type:", ct); break
        print("Video URL not ready yet:", r.status_code)
    except Exception as e: print("Video URL error:", e)
    time.sleep(10)
if not ok: sys.exit("VIDEO_URL_NOT_REACHABLE: GitHub Pages is not serving the file (is Pages enabled for the media branch?).")
if a.dry_run: print("Dry run: stopping before creating the post."); sys.exit(0)

c = call("POST", f"{uid}/media", media_type="REELS", video_url=a.video_url, caption=caption,
         share_to_feed="true", is_ai_generated="true")
cid = c["id"]; print("Container created:", cid)
t0 = time.time(); status = ""
while time.time() - t0 < a.max_wait:
    time.sleep(a.poll_seconds)
    s = call("GET", cid, fields="status_code,status"); status = s.get("status_code", "")
    print("status:", status, s.get("status", ""))
    if status in ("FINISHED", "ERROR", "EXPIRED"): break
if status != "FINISHED": sys.exit(f"Instagram did not finish processing the video (status {status}). Container {cid}. Nothing was published.")
p = call("POST", f"{uid}/media_publish", creation_id=cid)
mid = p["id"]; print("PUBLISHED media id:", mid)
res = {"media_id": mid, "container_id": cid}
try:
    m = call("GET", mid, fields="permalink,is_ai_generated"); res.update(m)
    if str(m.get("is_ai_generated")).lower() not in ("true", "1"): print("WARNING: could not confirm the AI label on the published reel. Check it in the app.")
except SystemExit as e: print("(could not read back details)", str(e)[:200])
json.dump(res, open(a.result, "w"), indent=1)
