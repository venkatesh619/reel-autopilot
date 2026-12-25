"""Ask a free Cloudflare Workers AI text model for new reel scripts, validate them hard, and save them.
Usage: gen_ideas.py [--count 5] [--approve]      env: CF_ACCOUNT_ID, CF_API_TOKEN, optional IDEAS_MODEL
Without --approve, results go to content/drafts.json for you to review. With --approve they are added to the queue.
"""
import os, sys, json, re, argparse, requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CP, DP, QP = (os.path.join(ROOT, p) for p in ("content/reels.json", "content/drafts.json", "queue/queue.json"))
BAD = re.compile(r"\b(sex|sexy|nude|naked|porn|hookup|hook-up|onlyfans|kiss(ing)? scene|lingerie|bikini|drunk|drugs?|gun|kill|suicide|abuse|violence|trump|biden|modi|election|vote|religion|muslim|christian|hindu|jew|racist|slur|cure|therapy|diagnos\w*|medication|lawsuit|apple|iphone|google|windows|nike|tinder|bumble|hinge|netflix|coca|starbucks|disney|logo)\b", re.I)
TOPICS = "texting, first dates, meeting families, communication habits, cultural curiosity, planning dates, long distance, apologies, listening, saying no kindly, profile photos, small gestures, holidays with two families"

def clean(t): return re.sub(r"\s+", " ", t.replace("\u2014", ", ").replace("\u2013", "-").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')).strip()

def validate(r, existing):
    errs = []
    for k in ("name", "caption", "cta", "scenes"):
        if k not in r: return [f"missing {k}"]
    if not 4 <= len(r["scenes"]) <= 7: errs.append("need 4-7 scenes")
    if len(r["caption"]) > 600 or len(r["caption"]) < 80: errs.append("caption length")
    if len(r["cta"].split()) > 6: errs.append("cta too long")
    if len(re.findall(r"#\w+", r["caption"])) > 5: errs.append("too many hashtags")
    if r["name"].lower() in existing: errs.append("duplicate topic")
    blob = " ".join([r["name"], r["caption"], r["cta"]] + [s.get(f, "") for s in r["scenes"] for f in ("spoken", "text", "prompt")])
    if BAD.search(blob): errs.append("banned word: " + BAD.search(blob).group(0))
    if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", blob): errs.append("emoji")
    for s in r["scenes"]:
        if set(s) < {"spoken", "text", "prompt"}: errs.append("scene fields"); break
        if len(s["text"].split()) > 6: errs.append("on-screen text over 6 words"); break
        if not 3 <= len(s["spoken"].split()) <= 22: errs.append("spoken length"); break
        if len(s["prompt"].split()) < 6: errs.append("prompt too short"); break
    return errs

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--count", type=int, default=5); ap.add_argument("--approve", action="store_true"); a = ap.parse_args()
    cfg = json.load(open(CP, encoding="utf-8")); q = json.load(open(QP, encoding="utf-8"))
    existing = {r["name"].lower() for r in cfg["reels"].values()}
    acct, tok = os.environ["CF_ACCOUNT_ID"].strip(), os.environ["CF_API_TOKEN"].strip()
    model = os.environ.get("IDEAS_MODEL", "@cf/meta/llama-3.1-8b-instruct")
    sample = json.dumps(cfg["reels"]["r10_date_three"], ensure_ascii=False)
    system = ("You write short Instagram Reel scripts for a clean, warm relationship-advice page for couples and families, including interracial couples. "
              "Plain human language, specific and practical, no hype, no jargon, no emojis, no medical, legal, political or religious claims, no brand names, nothing sexual. "
              "Output ONLY a JSON array. Each item: {name, caption, cta, scenes:[{spoken, text, prompt}]}. 5 scenes. 'text' is max 6 words. 'spoken' is one short sentence. "
              "'prompt' is an image description of real people in a natural setting (include who, where, light), no text or logos. Caption 120-400 characters, ends with 2-4 hashtags. cta max 6 words.")
    user = f"Write {a.count} new reels on different topics from: {TOPICS}. Do not repeat these existing titles: {sorted(existing)}. Example item format:\n{sample}"
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}", headers={"Authorization": "Bearer " + tok},
                      json={"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "max_tokens": 4096}, timeout=180)
    r.raise_for_status(); d = r.json(); d = d.get("result") or d
    return handle(d.get("response", ""), cfg, q, existing, a.approve)

def handle(text, cfg, q, existing, approve):
    m = re.search(r"\[.*\]", text, re.S)
    if not m: sys.exit("Model did not return JSON.")
    try: items = json.loads(m.group(0))
    except Exception as e: sys.exit("Bad JSON from model: " + str(e))
    good = []
    for it in items:
        try:
            it = json.loads(clean(json.dumps(it, ensure_ascii=False)).replace("\\n", "\\n"))
            for s in it.get("scenes", []): s.update({k: clean(s.get(k, "")) for k in ("spoken", "text", "prompt")})
            errs = validate(it, existing)
        except Exception as e: errs = [str(e)]
        if errs: print("rejected:", it.get("name") if isinstance(it, dict) else "?", errs)
        else: good.append(it); existing.add(it["name"].lower())
    print(len(good), "accepted of", len(items))
    if not good: return 0
    if approve:
        n = len(cfg["reels"]) + 1
        for it in good:
            rid = f"r{n:02d}_" + re.sub(r"[^a-z0-9]+", "_", it["name"].lower()).strip("_")[:28]; n += 1
            cfg["reels"][rid] = it; q["items"].append({"id": rid, "status": "pending"})
        json.dump(cfg, open(CP, "w", encoding="utf-8"), ensure_ascii=False, indent=1); json.dump(q, open(QP, "w"), indent=1)
    else:
        old = json.load(open(DP, encoding="utf-8")) if os.path.exists(DP) else []
        json.dump(old + good, open(DP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(good)

if __name__ == "__main__": main()
