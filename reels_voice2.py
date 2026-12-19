# v2 19 Dec 2026 (owner): ALL 30 Gemini voices at random, ONE voice per reel in every part and language; a long reel is split into parts
#   and every part is packed only with parts of the SAME voice + language (~8.5 min per request); a short thrown-away closing line takes the
#   end-of-request glitch; every part is word-checked with gemini-3.5-transcribe on the runner (no Kaggle).
# EduOrbex reel voices on GitHub (owner 5 Dec 2026: "generate voice there not here, then save to R2").
# Rules (owner, from the earlier voice work):
#   - Gemini voices only, gemini-3.8-flash-tts, the reel's own voice in all 6 languages.
#   - PACKED requests: one request reads several reels of ONE language + ONE voice, up to ~9 minutes of speech.
#   - Every take is checked (reel boundaries + every line's length vs its text). A reel-language that fails goes into the
#     NEXT pack (attempt +1, max 3, then held for a look) - no single-reel retakes.
#   - Owner keys only (no paid key), ONE request at a time, at most CAP requests per key per Pacific day (half quota or less),
#     a key that gets a quota/refusal error rests for the day. Keys are masked in the log and sent in a header, never in a URL.
# R2 (staging, NOT the app's live voice/ path until the owner approves):
#   s2work/reels_voice/queue.json   items {reel, lang, voice, keys[], texts[]}  (written by the laptop, never by this runner)
#   s2work/reels_voice/state.json   {"done": {"reel|LG": {...}}, "tries": {...}, "held": {...}, "aligned": {...}}
#   s2work/reels_voice/usage/<PT date>.json
#   s2work/reels_voice/<reel>/<lg>_raw.flac + <lg>_lines.json   -> after all 6: <lg>.m4a, <lg>_timings.json, video_slots.json, voice_done.json
import os, re, sys, json, time, base64, subprocess, wave, urllib.request, urllib.error, datetime
import numpy as np, boto3
from botocore.config import Config
B = "eduorbex-media"; P = "s2work/reels_voice2/"   # 19 Dec: new staging, old 7 Dec voices are stale
MODEL = "gemini-3.8-flash-tts"; SR = 24000
CAP = int(os.environ.get("CAP", "10")); MAX_SEC = float(os.environ.get("MAX_SEC", "570"))   # 6 Dec 13:50: estimate runs ~8% long, so 570 estimated = ~8.5 min real speech
RUN_LIMIT = time.time() + float(os.environ.get("RUN_MIN", "300")) * 60
RATE = {"EN": 14.6, "TE": 14.9, "HI": 14.3, "TA": 14.8, "KN": 13.5, "ML": 15.1}   # spoken chars (with spaces) per second, measured on 29 pilot takes 6 Dec
LANGNAME = {"EN": "English", "TE": "Telugu", "HI": "Hindi", "TA": "Tamil", "KN": "Kannada", "ML": "Malayalam"}
FF = os.environ.get("FFMPEG", "ffmpeg")
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
KEYS = [k for k in re.split(r"[,\s;]+", os.environ.get("GEMINI_KEYS", "")) if k]
SHARD, NSHARD = int(os.environ.get("SHARD", "0")), int(os.environ.get("NSHARD", "1"))   # 19 Dec owner: 25 jobs in parallel, one key each
for k in KEYS: print("::add-mask::" + k, flush=True)          # every single key is masked, not only the joined secret
def log(m): print(time.strftime("%H:%M:%S ") + m, flush=True)
def get(k, default=None):
    try: return json.loads(s3.get_object(Bucket=B, Key=P + k)["Body"].read())
    except s3.exceptions.NoSuchKey: return default
def put(k, obj): s3.put_object(Bucket=B, Key=P + k, Body=json.dumps(obj, ensure_ascii=False, indent=1).encode(), ContentType="application/json")
def put_file(k, path, ct): s3.upload_file(path, B, P + k, ExtraArgs={"ContentType": ct})
def pt_day(): return (datetime.datetime.utcnow() - datetime.timedelta(hours=8)).strftime("%Y-%m-%d")   # Gemini quota resets at Pacific midnight

class Stop(Exception): pass
def tts(text, voice, usage, uk):
    for i, k in enumerate(KEYS):
        tag = "k%02d" % (i + 1); st = usage.setdefault(tag, {"n": 0, "rest": False})
        if st["rest"] or st["n"] >= CAP: continue
        body = {"contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": k})
        st["n"] += 1; put(uk, usage)
        try:
            r = json.load(urllib.request.urlopen(req, timeout=600))
            return np.frombuffer(base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]), dtype="<i2"), tag
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")
            if "location is not supported" in msg.lower():   # runner country, not the key: end this run, the next run gets another machine
                st["n"] -= 1; put(uk, usage); raise Stop("runner location not supported")
            # 6 Dec 14:20: only a DAILY quota refusal rests a key for the day; a per-minute limit or a server hiccup just moves on
            quota = " ".join(re.findall(r'"quotaId":\s*"([^"]+)"', msg)) or msg.replace(chr(10), " ")[:200]
            if e.code == 429 and re.search(r"PerDay|per day|daily", msg, re.I):
                st["rest"] = True; put(uk, usage); log(f"{tag} rests today: daily quota used ({quota})")
            else:
                st["n"] -= 1; st["soft"] = st.get("soft", 0) + 1; put(uk, usage)
                log(f"{tag} skipped once, not rested: HTTP {e.code} {quota}"); time.sleep(20)
        except Exception as e:
            st["n"] -= 1; st["soft"] = st.get("soft", 0) + 1; put(uk, usage); log(f"{tag} skipped once, not rested: {type(e).__name__} {str(e)[:120]}"); time.sleep(10)
    return None, None

def frames(a):
    fr = SR // 50; n = len(a) // fr
    rms = np.sqrt(np.mean((a[:n * fr].astype(np.float32).reshape(n, fr)) ** 2, axis=1))
    return fr, n, rms, max(np.percentile(rms, 20) * 1.8, 150)
def silences(rms, thr, n, min_fr):
    sil, i = [], 0
    while i < n:
        if rms[i] < thr:
            j = i
            while j < n and rms[j] < thr: j += 1
            if j - i >= min_fr and i > 0 and j < n: sil.append((i, j))
            i = j
        else: i += 1
    return sil
def pick_bounds(sil, weights, n, w_len=1.0, w_pos=0.25):
    """one boundary per break, near where the text lengths put it, preferring long silences"""
    tot = sum(weights); out, last, sil = [], 0, list(sil)
    for b in range(1, len(weights)):
        exp = n * sum(weights[:b]) / tot
        cand = [(s, e) for s, e in sil if (s + e) / 2 > last]
        if not cand: return None
        s, e = max(cand, key=lambda c: w_len * (c[1] - c[0]) - w_pos * abs((c[0] + c[1]) / 2 - exp))
        out.append((s, e)); last = (s + e) / 2; sil.remove((s, e))
    return out
def dp_bounds(sil, weights, n, bonus=0.35):
    """choose ALL breaks together (dynamic programming): every piece's length should match its text share, and
    breaks prefer longer silences. Returns len(weights)-1 silences or None."""
    K = len(weights) - 1
    if K == 0: return []
    sil = sorted(sil, key=lambda c: c[0])
    if len(sil) < K: return None
    tot = float(sum(weights)); exp = [n * w / tot for w in weights]
    mid = [(s + e) / 2 for s, e in sil]; S = len(sil)
    lc = lambda d, x: (np.log(max(d, 1.0) / x)) ** 2
    sb = [bonus * np.log(1 + (e - s)) for s, e in sil]
    INF = 1e18; dp = [[INF] * S for _ in range(K)]; bk = [[-1] * S for _ in range(K)]
    for j in range(S): dp[0][j] = lc(mid[j], exp[0]) - sb[j]
    for b in range(1, K):
        for j in range(b, S):
            best, arg = INF, -1
            for i in range(b - 1, j):
                if dp[b - 1][i] >= INF: continue
                c = dp[b - 1][i] + lc(mid[j] - mid[i], exp[b])
                if c < best: best, arg = c, i
            if arg >= 0: dp[b][j] = best - sb[j]; bk[b][j] = arg
    best, j = INF, -1
    for jj in range(K - 1, S):
        c = dp[K - 1][jj] + lc(n - mid[jj], exp[K])
        if c < best: best, j = c, jj
    if j < 0: return None
    out = []
    for b in range(K - 1, -1, -1): out.append(sil[j]); j = bk[b][j]
    return out[::-1]
def split_pack(a, items, lg):
    """pack audio -> per item (reel) a list of line pieces; None for an item whose take does not pass the checks"""
    fr, n, rms, thr = frames(a)
    rw = [sum(len(t) for t in it["texts"]) for it in items]
    segs = [(0, n)]
    if len(items) > 1:
        b = dp_bounds(silences(rms, thr, n, 25), rw, n, 1.0)   # reel breaks: >= 0.5 s silences
        if not b: return [None] * len(items)
        segs, cur = [], 0
        for s, e in b: segs.append((cur, s)); cur = e
        segs.append((cur, n))
    res = []
    for it, (s0, e0), w in zip(items, segs, rw):
        dur = (e0 - s0) / 50; exp = w / RATE[lg]
        if not 0.6 * exp < dur < 1.7 * exp: res.append(None); log(f"  {it['reel'][:40]} {lg}: reel length {dur:.0f}s vs expected {exp:.0f}s - next pack"); continue
        sub_rms = rms[s0:e0]; m = e0 - s0
        lw = [max(1, len(t)) for t in it["texts"]]
        b = dp_bounds(silences(sub_rms, thr, m, 5), lw, m)
        if b is None or len(b) != len(lw) - 1: res.append(None); log(f"  {it['reel'][:40]} {lg}: line breaks not found - next pack"); continue
        pieces, cur, bad = [], 0, 0
        for k, (s, e) in enumerate(b + [(m, m)]):
            x, y = cur, s
            while x < y and sub_rms[x] < thr: x += 1
            while y > x and sub_rms[y - 1] < thr: y -= 1
            p = a[max(0, (s0 + x) * fr - fr): min(len(a), (s0 + y) * fr + fr)]
            r = (len(p) / SR) / max(0.4, lw[k] / RATE[lg])
            if lw[k] > 25 and not 0.4 < r < 2.6: bad += 1            # a skipped / merged / doubled line
            pieces.append(p); cur = e
        if bad: res.append(None); log(f"  {it['reel'][:40]} {lg}: {bad} line(s) with the wrong length - next pack"); continue
        res.append(pieces)
    return res

def wav(path, a):
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(a.tobytes())
def enc(a, path, args):
    wav("t.wav", a); subprocess.run([FF, "-y", "-loglevel", "error", "-i", "t.wav"] + args + [path], check=True); os.remove("t.wav")
def dec(path):
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "d.wav"], check=True)
    with wave.open("d.wav") as w: a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    os.remove("d.wav"); return a
def sha(it): return __import__("hashlib").sha1(chr(10).join(it["texts"]).encode("utf-8")).hexdigest()[:16]   # 6 Dec: text fingerprint
def save_item(it, pieces):
    gap = np.zeros(int(0.15 * SR), dtype="<i2"); buf, times, t = [], [], 0.0
    for i, p in enumerate(pieces):
        if i: buf.append(gap); t += 0.15
        times.append((round(t, 3), round(t + len(p) / SR, 3))); buf.append(p); t += len(p) / SR
    lg = it["lang"].lower(); enc(np.concatenate(buf), "raw.flac", ["-c:a", "flac"])
    put_file(f"{it['reel']}/{lg}_raw.flac", "raw.flac", "audio/flac"); os.remove("raw.flac")
    put(f"{it['reel']}/{lg}_lines.json", {"voice": it["voice"], "keys": it["keys"], "times": times, "sha": sha(it)})
    return round(t, 1)

def align(reel, items_by_lang, voice):
    """owner 6 Dec 13:00: ONE video per reel + one small playlist per language. Every language keeps its own natural
    voice (no silence padding, no fitted words, never sped up). Each line's clip is made as long as the LONGEST language
    needs (clip_sec); each language's playlist shows only as much of each clip as that language speaks."""
    L = list(items_by_lang); gap = 0.25; per = {}
    for lg in L:
        s3.download_file(B, P + f"{reel}/{lg.lower()}_raw.flac", "a.flac"); a = dec("a.flac"); os.remove("a.flac")
        info = get(f"{reel}/{lg.lower()}_lines.json"); it = items_by_lang[lg]
        if info.get("sha") != sha(it): log(f"ALIGN skipped {reel} {lg}: text changed after voicing"); return False
        cap = dict(zip(it["keys"], it.get("captions", it["texts"]))); buf, tl, t0 = [], [], 0.0
        for k, (s, e) in zip(info["keys"], info["times"]):
            p = a[int(s * SR): int(e * SR)]
            if buf: buf.append(np.zeros(int(gap * SR), dtype="<i2")); t0 += gap
            tl.append({"key": k, "start_time": round(t0, 3), "end_time": round(t0 + len(p) / SR, 3), "text": cap.get(k, ""), "confidence": 1.0})
            buf.append(p); t0 += len(p) / SR
        enc(np.concatenate(buf), "o.m4a", ["-ac", "1", "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart"])
        put_file(f"{reel}/{lg.lower()}.m4a", "o.m4a", "audio/mp4"); os.remove("o.m4a")
        put(f"{reel}/{lg.lower()}_timings.json", {"track": f"{reel}__{lg.lower()}", "reel_id": reel, "language": lg.lower(), "speaker": voice,
            "method": f"gemini_tts:{MODEL}+packed", "duration": round(t0, 3), "line_count": len(tl), "audio_key": f"voice/{reel}/{lg.lower()}.m4a", "lines": tl})
        per[lg] = {x["key"]: round(x["end_time"] - x["start_time"] + (gap if n < len(tl) - 1 else 0), 3) for n, x in enumerate(tl)}
    keys = items_by_lang["EN"]["keys"]
    clips = [{"key": k, "clip_sec": round(max(per[lg].get(k, 0) for lg in L) + 0.5, 1), "per_lang_sec": {lg: per[lg].get(k, 0) for lg in L}} for k in keys]
    put(f"{reel}/video_slots.json", {"reel": reel, "rule": "one video, one playlist per language; clip = longest language + 0.5 s", "clips": clips,
                                     "per_language_total": {lg: round(sum(per[lg].values()), 2) for lg in L}})
    put(f"{reel}/voice_done.json", {"voice": voice, "langs": L, "seconds": {lg: round(sum(per[lg].values()), 1) for lg in L},
        "sha": {lg: sha(items_by_lang[lg]) for lg in L}, "made": time.strftime("%F %T UTC")})
    log(f"VOICED {reel[:50]}: " + ", ".join(f"{lg} {sum(per[lg].values()):.0f}s" for lg in L))
    return True


VOICES30 = ["Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede", "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba",
            "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Achernar", "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird",
            "Zubenelgenubi", "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat"]
def reel_voice(reel): return VOICES30[int(__import__("hashlib").md5(reel.encode()).hexdigest(), 16) % 30]   # same for every language and part
CLOSE = {"EN": "That is all.", "TE": "అంతే.", "HI": "बस इतना ही.", "TA": "அவ்வளவுதான்.", "KN": "ಅಷ್ಟೇ.", "ML": "അത്രയേ ഉള്ളൂ."}   # thrown away: takes the end glitch
ASR_MODEL = os.environ.get("ASR_MODEL", "gemini-3.5-transcribe")
def est(texts, lg): return sum(len(t) for t in texts) / RATE[lg] + 0.8 * len(texts) + 2.0
def parts_of(it):
    """split a reel-language into parts of whole lines, each under MAX_SEC, as equal as possible"""
    lg = it["lang"]; n = max(1, int(np.ceil(est(it["texts"], lg) / MAX_SEC))); tot = sum(len(t) for t in it["texts"]); out, cur, acc, k = [], [], 0, 1
    for i, t in enumerate(it["texts"]):
        cur.append(i); acc += len(t)
        if k < n and acc >= tot * k / n: out.append(cur); cur = []; k += 1
    if cur: out.append(cur)
    return [{"reel": it["reel"], "lang": lg, "voice": it["voice"], "part": j, "of": len(out), "keys": [it["keys"][i] for i in ix],
             "texts": [it["texts"][i] for i in ix], "full_sha": sha(it)} for j, ix in enumerate(out)]
def norm_native(s): return re.sub(r"[\sA-Za-z0-9\W_]+", "", s)
ASR_ERR = [""]
def asr(a):
    """word check: transcribe in 60 s pieces with the free keys"""
    out = []
    for s in range(0, len(a), 60 * SR):
        enc(a[s:s + 61 * SR], "c.mp3", ["-ac", "1", "-b:a", "48k"]); b64 = base64.b64encode(open("c.mp3", "rb").read()).decode(); os.remove("c.mp3"); got = None
        for k in KEYS:
            body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "audio/mp3", "data": b64}}]}]}
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{ASR_MODEL}:generateContent", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "x-goog-api-key": k})
            for t in range(5):
                try:
                    r = json.load(urllib.request.urlopen(req, timeout=240)); p = r["candidates"][0]["content"]["parts"][0]
                    got = (p.get("audioTranscription") or {}).get("text") or "".join(x.get("text", "") for x in r["candidates"][0]["content"]["parts"]); break
                except urllib.error.HTTPError as e: ASR_ERR[0] = f"HTTP {e.code}"; time.sleep(30 if e.code == 429 else 5)
                except Exception as e: ASR_ERR[0] = type(e).__name__; time.sleep(5)
            if got is not None: break
        if got is None: return None
        out.append(got)
    return " ".join(out)
def word_ok(part, pieces):
    import difflib
    h = asr(np.concatenate(pieces))
    if h is None: return True, "unchecked " + ASR_ERR[0]                         # no transcribe key free: keep, listed for a later check
    if part["lang"] == "EN": A, Bh = re.sub(r"\W+", "", " ".join(part["texts"]).lower()), re.sub(r"\W+", "", h.lower())
    else: A, Bh = norm_native(" ".join(part["texts"])), norm_native(h)   # English words may come back in either script: compare the native words
    sim = difflib.SequenceMatcher(None, A, Bh, autojunk=False).ratio() if A else 0; lr = len(Bh) / max(1, len(A))
    return (sim >= 0.80 and 0.8 <= lr <= 1.25), f"sim {sim:.2f} len {lr:.2f}"
def merge(reel, lg, n, full):
    """all parts done -> one <lg>_raw.flac + <lg>_lines.json exactly like v1, so align() works unchanged"""
    buf, keys, times, t = [], [], [], 0.0; gap = np.zeros(int(0.15 * SR), dtype="<i2")
    for j in range(n):
        s3.download_file(B, P + f"{reel}/{lg.lower()}_p{j}_raw.flac", "p.flac"); a = dec("p.flac"); os.remove("p.flac")
        info = get(f"{reel}/{lg.lower()}_p{j}_lines.json")
        for k, (s, e) in zip(info["keys"], info["times"]):
            if buf: buf.append(gap); t += 0.15
            p = a[int(s * SR): int(e * SR)]; keys.append(k); times.append((round(t, 3), round(t + len(p) / SR, 3))); buf.append(p); t += len(p) / SR
    enc(np.concatenate(buf), "raw.flac", ["-c:a", "flac"]); put_file(f"{reel}/{lg.lower()}_raw.flac", "raw.flac", "audio/flac"); os.remove("raw.flac")
    put(f"{reel}/{lg.lower()}_lines.json", {"voice": full["voice"], "keys": keys, "times": times, "sha": sha(full)})
    return round(t, 1)
def save_part(pt, pieces):
    it = dict(pt); it["lang"] = pt["lang"]; lg = pt["lang"].lower()
    gap = np.zeros(int(0.15 * SR), dtype="<i2"); buf, times, t = [], [], 0.0
    for i, p in enumerate(pieces):
        if i: buf.append(gap); t += 0.15
        times.append((round(t, 3), round(t + len(p) / SR, 3))); buf.append(p); t += len(p) / SR
    enc(np.concatenate(buf), "raw.flac", ["-c:a", "flac"]); put_file(f"{pt['reel']}/{lg}_p{pt['part']}_raw.flac", "raw.flac", "audio/flac"); os.remove("raw.flac")
    put(f"{pt['reel']}/{lg}_p{pt['part']}_lines.json", {"voice": pt["voice"], "keys": pt["keys"], "times": times, "sha": pt["full_sha"]})
    return round(t, 1)

def mine(voice, lg): return NSHARD == 1 or int(__import__("hashlib").md5(f"{voice}|{lg}".encode()).hexdigest(), 16) % NSHARD == SHARD
def all_done():
    d = {}
    for o in s3.list_objects_v2(Bucket=B, Prefix=P + "state_").get("Contents", []): d.update((json.loads(s3.get_object(Bucket=B, Key=o["Key"])["Body"].read()) or {}).get("done", {}))
    return d
def main():
    global KEYS
    for k in KEYS: print("::add-mask::" + k, flush=True)
    GOOD = [int(x) - 1 for x in os.environ.get("GOOD", "").split(",") if x.strip()] or list(range(len(KEYS)))   # 19 Dec: 12 of 25 keys refuse the free tier
    if NSHARD > 1: KEYS = [KEYS[GOOD[SHARD % len(GOOD)]]]
    SF = f"state_{SHARD}.json"
    q = get("queue.json", []); st = get(SF, {"done": {}, "tries": {}, "held": {}, "aligned": {}, "parts": {}}); st.setdefault("parts", {})
    uk = f"usage/{pt_day()}_{SHARD}.json"; usage = get(uk, {})
    for it in q: it["voice"] = reel_voice(it["reel"])               # one voice per reel, chosen here so every language and part agree
    q_all = q; q = [it for it in q if (it["shard"] == SHARD if "shard" in it else mine(it["voice"], it["lang"]))]
    id_ = lambda it: it["reel"] + "|" + it["lang"]; pid = lambda p: f"{p['reel']}|{p['lang']}|{p['part']}"
    for it in q:
        d = st["done"].get(id_(it))
        if d and d.get("sha") != sha(it):
            st["done"].pop(id_(it)); st["aligned"].pop(it["reel"], None); [st["parts"].pop(k) for k in list(st["parts"]) if k.startswith(id_(it) + "|")]
            log(f"text changed after voicing: {id_(it)} - voiced again")
    for o in s3.list_objects_v2(Bucket=B, Prefix=P + "state_").get("Contents", []):
        if o["Key"].endswith(SF): continue
        od = json.loads(s3.get_object(Bucket=B, Key=o["Key"])["Body"].read()) or {}
        for k, v in od.get("parts", {}).items(): st["parts"].setdefault(k, v)
        for k, v in od.get("done", {}).items(): st["done"].setdefault(k, v)
    full = {id_(it): it for it in q}
    todo = [p for it in q if id_(it) not in st["done"] and id_(it) not in st["held"] for p in parts_of(it)
            if st["parts"].get(pid(p), {}).get("sha") != p["full_sha"]]
    log(f"queue {len(q)} reel-languages, parts to do {len(todo)}, keys {len(KEYS)}, cap {CAP}/key/day, used today {sum(v['n'] for v in usage.values())}")
    try:
        while todo and time.time() < RUN_LIMIT:
            if not uk.startswith(f"usage/{pt_day()}_"): uk = f"usage/{pt_day()}_{SHARD}.json"; usage = get(uk, {}); log("new Pacific day - fresh quota")
            g = (todo[0]["voice"], todo[0]["lang"]); pack, sec = [], 0.0
            for p in todo:                                     # ONLY the same voice + language in one request
                if (p["voice"], p["lang"]) != g: continue
                s = est(p["texts"], p["lang"])
                if pack and sec + s > MAX_SEC: continue
                pack.append(p); sec += s
            lg = g[1]; close = {"reel": "_close", "lang": lg, "texts": [CLOSE[lg]], "keys": ["_close"]}
            text = (f"Read aloud in {LANGNAME[lg]} like a clear, friendly teacher, at a steady pace. Pause briefly after each line. "
                    f"At every blank line, pause for two full seconds before going on. Read every line exactly as written, nothing added:\n\n"
                    + "\n\n".join("\n".join(p["texts"]) for p in pack + [close]))
            a, tag = tts(text, g[0], usage, uk)
            if a is None:
                if time.time() + 900 < RUN_LIMIT: log("key used up - waiting for the Pacific-day reset"); time.sleep(600); continue
                log("no key free - stopping"); break
            log(f"pack {lg} {g[0]} {len(pack)} parts, expected {sec:.0f}s, got {len(a) / SR:.0f}s ({tag})")
            res = split_pack(a, pack + [close], lg)[:-1]            # the closing line (and the end glitch with it) is thrown away
            for p, pieces in zip(pack, res):
                todo.remove(p); why = "length/line split"
                if pieces is not None:
                    ok, why = word_ok(p, pieces)
                    if ok: st["parts"][pid(p)] = {"sec": save_part(p, pieces), "key": tag, "sha": p["full_sha"], "check": why, "voice": g[0]}; continue
                n = st["tries"][pid(p)] = st["tries"].get(pid(p), 0) + 1
                st.setdefault("fails", []).append([pid(p), why, len(a) / SR, sec]); log(f"  {pid(p)} failed ({why}) - try {n}")
                if len(st["fails"]) <= 3:
                    enc(a, "dbg.mp3", ["-ac", "1", "-b:a", "48k"]); put_file(f"debug/{SHARD}_{len(st['fails'])}.mp3", "dbg.mp3", "audio/mpeg"); os.remove("dbg.mp3")
                    put(f"debug/{SHARD}_{len(st['fails'])}.json", {"part": pid(p), "why": why, "got_sec": len(a) / SR, "expected_pack_sec": sec, "texts": [x["texts"] for x in pack]})
                if n >= 3: st["held"][id_(p)] = f"part {p['part']}: 3 takes failed ({why})"
                else: todo.append(p)                             # next request of the SAME voice + language
            for k, it in full.items():
                if k in st["done"] or k in st["held"]: continue
                ps = parts_of(it)
                if all(st["parts"].get(pid(p), {}).get("sha") == sha(it) for p in ps):
                    st["done"][k] = {"sec": merge(it["reel"], it["lang"], len(ps), it), "parts": len(ps), "at": time.strftime("%F %T"), "sha": sha(it), "voice": it["voice"]}
            put(SF, st)
            dn = all_done(); dn.update(st["done"]); by = {}
            for it in q_all: by.setdefault(it["reel"], {})[it["lang"]] = it
            for reel, L in by.items():                         # every language queued for this reel (Telugu-only reels: EN + TE)
                if reel not in st["aligned"] and "EN" in L and (L["EN"]["shard"] == SHARD if "shard" in L["EN"] else mine(L["EN"]["voice"], "EN")) and all(reel + "|" + lg in dn for lg in L):
                    if align(reel, L, L["EN"]["voice"]): st["aligned"][reel] = time.strftime("%F %T"); put(SF, st)
    except Stop as e: log(f"STOP: {e}")
    put(SF, st)
    q2 = get("queue.json", []); left = [it for it in q2 if id_(it) not in st["done"] and id_(it) not in st["held"]]
    if left and (any(not v["rest"] and v["n"] < CAP for v in usage.values()) or len(usage) < len(KEYS)):
        open("more", "w").write("1"); log("work left and keys free - next run will be started")
    log(f"done reel-languages {len(st['done'])}, parts {len(st['parts'])}, aligned reels {len(st['aligned'])}, held {len(st['held'])}, used today {sum(v['n'] for v in usage.values())}")
if __name__ == "__main__": main()
