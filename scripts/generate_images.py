"""Generate missing scene images for one reel with Cloudflare Workers AI (FLUX.1 schnell, free tier).
Makes 2 variants per scene and keeps the better one (sharp, and with a clear face when the scene has people).
Usage: generate_images.py <reel_id>      env: CF_ACCOUNT_ID, CF_API_TOKEN
"""
import os, sys, json, time, base64, re
import numpy as np, cv2, requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rid = sys.argv[1]
cfg = json.load(open(os.path.join(ROOT, "content", "reels.json"), encoding="utf-8"))
suffix, reel = cfg["style_suffix"], cfg["reels"][rid]
acct, tok = os.environ.get("CF_ACCOUNT_ID", "").strip(), os.environ.get("CF_API_TOKEN", "").strip()
outdir = os.path.join(ROOT, "assets", "images", rid); os.makedirs(outdir, exist_ok=True)
URL = f"{os.environ.get('CF_API_BASE', 'https://api.cloudflare.com/client/v4')}/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell"
PEOPLE = re.compile(r"\b(man|woman|men|women|couple|family|friends|mother|daughter|people|person|girl|boy|portrait)\b", re.I)
yn = os.path.join(os.environ.get("MODEL_DIR", os.path.join(ROOT, "models")), "yunet.onnx")

def gen(prompt):
    for t in range(5):
        r = requests.post(URL, headers={"Authorization": "Bearer " + tok}, json={"prompt": prompt + ", " + suffix, "steps": 8}, timeout=180)
        if r.status_code == 200:
            d = r.json(); d = d.get("result") or d
            return base64.b64decode(d["image"])
        print("HTTP", r.status_code, r.text[:160]);
        if r.status_code in (401, 403): sys.exit("Cloudflare rejected the token. Check CF_ACCOUNT_ID / CF_API_TOKEN secrets.")
        time.sleep(10 * (t + 1))
    sys.exit("Image generation kept failing; stopping so nothing half-made gets posted.")

def score(jpg, people):
    im = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    if im is None: return -1
    sharp = min(cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var(), 300) / 3
    if im.mean() < 25: return -1  # almost black
    s = sharp
    if people:
        det = cv2.FaceDetectorYN.create(yn, "", (im.shape[1], im.shape[0]), 0.6, 0.3, 5000)
        _, res = det.detect(im)
        n = 0 if res is None else len(res)
        s += (1000 if n else 0) + (float(res[:, -1].mean()) * 100 if n else 0) - (50 * max(0, n - 6))
    return s

for i, sc in enumerate(reel["scenes"]):
    path = os.path.join(outdir, f"{i:02d}.jpg")
    if os.path.exists(path) and os.path.getsize(path) > 1000: continue
    people = bool(PEOPLE.search(sc["prompt"]))
    best, bs = None, -2
    for v in range(2):
        jpg = gen(sc["prompt"]); s = score(jpg, people)
        print(f"scene {i} variant {v} score {s:.0f}")
        if s > bs: best, bs = jpg, s
        time.sleep(1)
    if bs < 0: sys.exit(f"Scene {i}: both images unusable.")
    open(path, "wb").write(best); print("saved", path)
