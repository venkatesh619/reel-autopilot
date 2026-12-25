"""Build a voiced, animated reel from generated images (v2: pro edit).
Usage: python3 scripts/render.py <reel_id> [images_dir] [--content content/reels.json] [--voice af_heart] [--out file]
Images: <images_dir>/<reel_id>/NN.jpg (or NN_a.jpg / NN_b.jpg with --pick).
Models are looked up in $MODEL_DIR (default ./models): kokoro-v1.0.onnx, voices-v1.0.bin, yunet.onnx.
"""
import sys, os, json, subprocess, argparse, math
import numpy as np, cv2, soundfile as sf, cairocffi as c
from kokoro_onnx import Kokoro

W, H, F, SR = 1080, 1920, 30, 24000
LEAD, TAIL, MIN_SCENE = 0.15, 0.45, 2.4
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODEL_DIR = os.environ.get("MODEL_DIR", os.path.join(ROOT, "models"))
ACC = (1.0, 0.52, 0.42); INK = (0.99, 0.97, 0.95); DARK = (0.09, 0.05, 0.10)

ap = argparse.ArgumentParser()
ap.add_argument("reel"); ap.add_argument("images", nargs="?", default=os.path.join(ROOT, "assets", "images"))
ap.add_argument("--fill"); ap.add_argument("--voice", default="af_heart"); ap.add_argument("--stills", action="store_true")
ap.add_argument("--pick", default=""); ap.add_argument("--out"); ap.add_argument("--content", default=os.path.join(ROOT, "content", "reels.json"))
a = ap.parse_args()
pick = dict(kv.split("=") for kv in a.pick.split(",") if kv)

cfg = json.load(open(a.content, encoding="utf-8"))
reel = cfg["reels"][a.reel]
scenes = [dict(s) for s in reel["scenes"]]
cta = reel.get("cta", "")
if a.fill:
    fill = json.load(open(a.fill, encoding="utf-8"))
    for s in scenes:
        for k, v in fill.items():
            for f in ("spoken", "text"):
                s[f] = s[f].replace("{{" + k + "}}", v)
left = [s[f] for s in scenes for f in ("spoken", "text") if "{{" in s[f]]
if left:
    sys.exit("Unfilled placeholders, refusing to build: " + "; ".join(left))

def load(i):
    base = os.path.join(a.images, a.reel, f"{i:02d}")
    for p in (f"{base}_{pick.get(f'{i:02d}', 'a')}.jpg", f"{base}.jpg"):
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            im = cv2.imread(p)
            if im is not None: return im, p
    sys.exit(f"Missing or empty image for scene {i} in {a.images}/{a.reel}")

imgs = []; FACE = []
for i in range(len(scenes)):
    im, _ = load(i)
    g_ = im.mean(axis=2)
    rows = np.where(g_.mean(axis=1) > 10)[0]; cols = np.where(g_.mean(axis=0) > 10)[0]
    if len(rows) and len(cols):
        r0, r1, c0, c1 = rows[0] + 6, rows[-1] - 6, cols[0] + 6, cols[-1] - 6
        if (r1 - r0) > 0.6 * im.shape[0] and (c1 - c0) > 0.6 * im.shape[1]: im = im[r0:r1, c0:c1]
    h, w = im.shape[:2]
    s = max(W / w, H / h) * 1.25  # 25% headroom for camera moves and punch-ins
    im = cv2.resize(im, (math.ceil(w * s), math.ceil(h * s)), interpolation=cv2.INTER_CUBIC)
    blur = cv2.GaussianBlur(im, (0, 0), 3)
    im = cv2.addWeighted(im, 1.35, blur, -0.35, 0)
    imgs.append(np.ascontiguousarray(im))
    ih_, iw_ = im.shape[:2]
    det = cv2.FaceDetectorYN.create(os.path.join(MODEL_DIR, "yunet.onnx"), "", (iw_, ih_), 0.6, 0.3, 5000)
    _, res = det.detect(im)
    boxes = [tuple(float(v) for v in r[:4]) for r in res] if res is not None else []
    if boxes:
        big = max(b[2] * b[3] for b in boxes); boxes = [b for b in boxes if b[2] * b[3] > 0.2 * big]
        x0_ = min(b[0] for b in boxes); x1_ = max(b[0] + b[2] for b in boxes)
        y0_ = min(b[1] for b in boxes); y1_ = max(b[1] + b[3] for b in boxes)
        FACE.append(((x0_ + x1_) / 2 / iw_, (y0_ + y1_) / 2 / ih_, (x1_ - x0_) / iw_, x0_ / iw_, x1_ / iw_))
    else: FACE.append(None)
    print("scene", i, "faces", len(boxes), "->", FACE[-1])

# voice
k = Kokoro(os.path.join(MODEL_DIR, "kokoro-v1.0.onnx"), os.path.join(MODEL_DIR, "voices-v1.0.bin"))
clips, durs, alen = [], [], []
for sc in scenes:
    au, sr = k.create(sc["spoken"], voice=a.voice, speed=1.0, lang="en-us")
    au = au.astype(np.float32)
    idx = np.where(np.abs(au) > 0.01)[0]
    au = au[idx[0]:idx[-1] + 1] if len(idx) else au
    clips.append(au); alen.append(len(au) / SR); durs.append(max(MIN_SCENE, LEAD + len(au) / SR + TAIL))

# soft whoosh between scenes (synthesised, no copyright)
rng = np.random.default_rng(7)
def whoosh(dur=0.32):
    n = int(dur * SR); nz = rng.standard_normal(n).astype(np.float32)
    nz = np.convolve(nz, np.ones(24) / 24, mode="same")
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return nz * env * 0.5
track = []
for i, (au, d) in enumerate(zip(clips, durs)):
    seg = np.zeros(int(round(d * SR)), dtype=np.float32); o = int(LEAD * SR); seg[o:o + len(au)] = au
    track.append(seg)
audio = np.concatenate(track); audio = audio / np.abs(audio).max() * 0.86
acc = 0.0
for i, d in enumerate(durs):
    if i > 0:
        wsh = whoosh() * 0.05; st = int(max(0, acc - 0.12) * SR); audio[st:st + len(wsh)] += wsh[:len(audio) - st]
    acc += d
# soft ambient pad (synthesised) under the voice
tt = np.arange(len(audio)) / SR
pad = (np.sin(2*np.pi*98*tt) + 0.8*np.sin(2*np.pi*147*tt+1) + 0.6*np.sin(2*np.pi*196*tt+2) + 0.4*np.sin(2*np.pi*233*tt+0.5)) * (0.6 + 0.4*np.sin(2*np.pi*0.11*tt))
pad = pad / np.abs(pad).max() * 0.045
fade = np.minimum(1, np.minimum(tt / 1.2, (tt[-1] - tt) / 1.5))
audio = audio + (pad * fade).astype(np.float32)
audio = np.clip(audio, -0.98, 0.98)
tag = a.reel
import tempfile; wav = os.path.join(tempfile.gettempdir(), f"{tag}.wav"); sf.write(wav, audio, SR)
total = sum(durs); print("scene seconds", [round(d, 2) for d in durs], "total", round(total, 2))

surf = c.ImageSurface(c.FORMAT_ARGB32, W, H); x = c.Context(surf)
ease = lambda t: 1 - (1 - max(0.0, min(1.0, t))) ** 3
def pop(t): # overshoot
    t = max(0.0, min(1.0, t)); return 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2
def font(sz):
    x.select_font_face("Poppins", c.FONT_SLANT_NORMAL, c.FONT_WEIGHT_BOLD); x.set_font_size(sz)
def rr(a_, b, w, h, r):
    x.new_sub_path()
    for cx, cy, a0 in ((a_ + w - r, b + r, -90), (a_ + w - r, b + h - r, 0), (a_ + r, b + h - r, 90), (a_ + r, b + r, 180)):
        x.arc(cx, cy, r, math.radians(a0), math.radians(a0 + 90))
    x.close_path()

def wrap(text, sz, maxw):
    font(sz); lines, cur = [], ""
    for wd in text.split():
        t = (cur + " " + wd).strip()
        if x.text_extents(t)[4] <= maxw or not cur: cur = t
        else: lines.append(cur); cur = wd
    lines.append(cur); return lines
def layout(text):
    for sz in (92, 82, 72, 64, 56):
        ls = wrap(text, sz, 740)
        if len(ls) <= 3: return sz, ls
    return sz, ls

yy_, xx_ = np.mgrid[0:H, 0:W].astype(np.float32)
vig = (1 - 0.30 * (((xx_ - W / 2) / (W / 2)) ** 2 + ((yy_ - H / 2) / (H / 2)) ** 2) / 2)[..., None].astype(np.float32)
XF = 0.4   # dissolve length in seconds
smooth = lambda u: u * u * (3 - 2 * u)

def camera(i, t, d):
    t = max(0.0, t); u = smooth(max(0.0, min(1.0, t / d)))
    im = imgs[i]; ih, iw = im.shape[:2]
    base = max(W / iw, H / ih)
    vw1 = W / (base * iw); vh1 = H / (base * ih)   # visible fraction of the image at zoom 1
    fc = FACE[i]
    fx, fy, fw, fl, fr_ = (fc if fc else (0.5, 0.45, 0.0, 0.0, 1.0))
    pan = bool(fc) and (fw + 0.07 > vw1 / 1.04)       # faces too wide to fit: slow pan across them
    zmax = max(1.0, vw1 / (fw + 0.07)) if (fw > 0 and not pan) else 9.0
    if pan: z0 = z1 = 1.04
    elif i % 2 == 0: z0, z1 = 1.04, 1.17
    else: z0, z1 = 1.17, 1.04
    z0, z1 = min(z0, zmax), min(z1, zmax)
    z = z0 + (z1 - z0) * u
    vw, vh = vw1 / z, vh1 / z
    if pan:
        ca = fl - 0.04 + vw / 2; cb = fr_ + 0.04 - vw / 2
        if i % 2: ca, cb = cb, ca
        cx = ca + (cb - ca) * u
    else:
        cx = fx + (0.012 if i % 2 == 0 else -0.012) * (u - 0.5)
    cy = fy + (0.07 if fc else 0.02)
    cx = min(max(cx, vw / 2), 1 - vw / 2); cy = min(max(cy, vh / 2), 1 - vh / 2)
    sc = base * z
    sx = 1.6 * math.sin(2 * math.pi * 0.55 * t + i) + 0.8 * math.sin(2 * math.pi * 1.7 * t)
    sy = 1.4 * math.sin(2 * math.pi * 0.7 * t + 2 * i) + 0.7 * math.sin(2 * math.pi * 2.1 * t)
    M = np.float32([[sc, 0, W / 2 - sc * iw * cx + sx], [0, sc, H / 2 - sc * ih * cy + sy]])
    return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def grade(fr):
    f = fr.astype(np.float32) / 255.0
    f = f * (1 - 0.06) + 0.06                      # lifted blacks (film)
    f = f ** 0.95                                  # gentle gamma
    f = f + (f - 0.5) * 0.12 * (1 - np.abs(f - 0.5) * 2)  # soft S-curve
    # split tone (BGR): cool shadows, warm highlights
    lum = f.mean(axis=2)
    sh = ((1 - lum) ** 2)[..., None]; hl = (lum ** 2)[..., None]
    f = f + sh * np.array([0.020, 0.006, -0.012], np.float32) + hl * np.array([-0.015, 0.004, 0.025], np.float32)
    # bloom / halation from highlights
    hi = np.clip((f - 0.72) / 0.28, 0, 1)
    sm = cv2.resize(hi, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
    sm = cv2.GaussianBlur(sm, (0, 0), 9); bl = cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)
    f = f + bl * np.array([0.10, 0.16, 0.26], np.float32)
    return np.clip(f * 255, 0, 255)

grain_rng = np.random.default_rng(3)
def draw(T):
    acc = 0
    for i, d in enumerate(durs):
        if T < acc + d or i == len(durs) - 1: break
        acc += d
    t = T - acc; d = durs[i]; sc = scenes[i]; last = (i == len(durs) - 1)
    cur = camera(i, t, d).astype(np.float32)
    if i > 0 and t < XF:
        prev = camera(i - 1, durs[i - 1] + t, durs[i - 1]).astype(np.float32)
        k_ = smooth(t / XF); cur = prev * (1 - k_) + cur * k_
    fr = grade(cur) * vig
    nz = cv2.resize(grain_rng.standard_normal((H // 3, W // 3)).astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    fr = fr + nz[..., None] * 4.5
    if T < 0.5: fr = fr * smooth(T / 0.5)
    if T > total - 0.45: fr = fr * smooth(max(0.0, (total - T) / 0.45))
    fr = np.clip(fr, 0, 255).astype(np.uint8)
    bgra = cv2.cvtColor(fr, cv2.COLOR_BGR2BGRA)
    surf.flush(); buf = np.frombuffer(surf.get_data(), np.uint8).reshape(H, W, 4); buf[:] = bgra; surf.mark_dirty()
    g = c.LinearGradient(0, 600, 0, H)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(0.64, 0.04, 0.02, 0.05, 0.74); g.add_color_stop_rgba(1, 0.04, 0.02, 0.05, 0.80)
    x.set_source(g); x.rectangle(0, 600, W, H - 600); x.fill()
    g2 = c.LinearGradient(0, 0, 0, 400); g2.add_color_stop_rgba(0, 0, 0, 0, 0.35); g2.add_color_stop_rgba(1, 0, 0, 0, 0)
    x.set_source(g2); x.rectangle(0, 0, W, 400); x.fill()
    n = len(durs); gap = 12; bw = (700 - gap * (n - 1)) / n
    for j in range(n):
        sx0 = 90 + j * (bw + gap); before = sum(durs[:j])
        x.set_source_rgba(1, 1, 1, .18); x.rectangle(sx0, 272, bw, 5); x.fill()
        f = max(0, min(1, (T - before) / durs[j]))
        x.set_source_rgba(*INK, .85); x.rectangle(sx0, 272, bw * f, 5); x.fill()
    # word-by-word text, bottom anchored (raised on the last scene to leave room for the ask)
    sz, ls = layout(sc["text"]); lh = sz * 1.25
    y1 = (1235 if (last and cta) else 1400)
    y0 = y1 - lh * (len(ls) - 1)
    nw = len(sc["text"].split()); span = max(0.3, alen[i] * 0.55)
    step = 0.07 if i == 0 else min(0.22, span / max(1, nw)); start = 0.0 if i == 0 else 0.08
    wi = 0
    for m, l in enumerate(ls):
        font(sz); xcur = 90.0; ybase = y0 + m * lh
        for wd in l.split():
            tw = x.text_extents(wd + " ")[4]; ww = x.text_extents(wd)[4]
            q = (t - start - wi * step) / 0.22; wi += 1
            if q > 0:
                e_ = ease(q); al = e_; rise = (1 - e_) * 26
                x.save(); x.translate(0, rise)
                col = ACC if (m == len(ls) - 1 and len(ls) > 1) else INK
                x.set_source_rgba(0, 0, 0, 0.55 * al); x.move_to(xcur + 2, ybase + 4); x.show_text(wd)
                x.set_source_rgba(*col, al); x.move_to(xcur, ybase); x.show_text(wd); x.restore()
            xcur += tw
    x.set_source_rgba(*ACC, 1 if i == 0 else ease(t / 0.3)); x.rectangle(90, y0 - sz * 1.05, 90, 4); x.fill()
    if last and cta:
        q = pop((t - 0.5) / 0.35)
        if q > 0:
            font(46); tw = x.text_extents(cta)[4]; pw, ph = tw + 90, 96
            pulse = 1 + 0.025 * math.sin(2 * math.pi * 1.4 * t)
            cx0, cy0 = 90 + pw / 2, 1300 + ph / 2
            x.save(); x.translate(cx0, cy0); x.scale(q * pulse, q * pulse); x.translate(-cx0, -cy0)
            rr(90, 1300, pw, ph, ph / 2); x.set_source_rgba(*ACC, 1); x.fill()
            font(46); x.set_source_rgba(*DARK, 1); x.move_to(90 + 45, 1300 + ph / 2 + 16); x.show_text(cta); x.restore()
    surf.flush()

out = a.out or os.path.join(os.getcwd(), f"{tag}.mp4")
if a.stills:
    acc = 0
    for i, d in enumerate(durs):
        for fr_ in (0.3, 0.8):
            draw(acc + d * fr_); surf.write_to_png(f"/tmp/{tag}_still{i}_{int(fr_*10)}.png")
        acc += d
    print("stills in /tmp"); sys.exit()
tmp = out + ".part.mp4"
pr = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(F), "-i", "-",
    "-i", wav, "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "9M", "-bufsize", "18M", "-movflags", "+faststart", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-f", "mp4", tmp], stdin=subprocess.PIPE)
for nf in range(int(round(total * F))):
    draw(nf / F); pr.stdin.write(bytes(surf.get_data()))
pr.stdin.close(); assert pr.wait() == 0
os.rename(tmp, out); print("wrote", out)
