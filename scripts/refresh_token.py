"""Extend the 60-day Instagram token. Prints NEW_TOKEN_DIFFERENT=yes/no and writes the token to $OUT (default token.new) only if it changed.
env: IG_ACCESS_TOKEN. Token must be older than 24 hours and not expired."""
import os, sys, requests
tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
base = os.environ.get("IG_GRAPH_BASE", "https://graph.instagram.com")
r = requests.get(f"{base}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": tok}, timeout=60)
j = r.json()
if r.status_code != 200 or "access_token" not in j: sys.exit("Refresh failed: " + str(j)[:300] + "\nIf the token expired, generate a new one in the Meta app dashboard.")
days = int(j.get("expires_in", 0)) // 86400
print(f"Refreshed. Valid for about {days} more days.")
if j["access_token"] != tok:
    open(os.environ.get("OUT", "token.new"), "w").write(j["access_token"]); print("NEW_TOKEN_DIFFERENT=yes")
else: print("NEW_TOKEN_DIFFERENT=no")
