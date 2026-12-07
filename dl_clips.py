# dl_clips.py (6 Dec 2026 owner): the FAST clip downloader for the Meta text workers' clip links. Runs on dileep143-droid/shorts-render
# (PUBLIC repo: the log prints COUNTS ONLY - never ids, prompts, chat or video links). Needs clip_worker.py (+ clip_qa.py for CLIP_QA=1)
# next to it in the repo root, ffmpeg/ffprobe on PATH, secrets CF_R2_ENDPOINT / CF_R2_ACCESS_KEY_ID / CF_R2_SECRET_ACCESS_KEY.
#   python dl_clips.py run        loop: list R2 s2work/clips/links/*.json (written by meta_worker.py), download each video link at once
#                                 (Meta CDN links expire; earliest 'oe=' expiry first), clip_worker.check_clip (+ clip_qa if CLIP_QA=1)
#                                 -> s2work/clips/out/<reel>/<key>_<shot>.mp4 (ok) | s2work/clips/retake/... (failed checks)
#                                 + s2work/clips/results/<id>.json, then the link record is deleted.
#                                 Expired / dead link -> s2work/clips/relink/<id>.json {clip_id, chat, account} -> lane.py sends the SAME
#                                 account's worker back to the chat for a fresh link (never a second clip render).
#                                 Ends after LOOP_MIN (then dispatches itself again if there was work) or after IDLE_MIN with no links.
#   DRY=1 DRY_ROOT=<folder>       local folder instead of R2; dry-video://<mode>/<sec>/<id> links are rendered by clip_worker.FakeMeta,
#                                 dry-expired://... behaves like an expired CDN link. No GitHub call (prints what it would dispatch).
import os, sys, json, math, time, re, hashlib, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_worker as CW
P_LINKS, P_RELINK, P_DL = "s2work/clips/links/", "s2work/clips/relink/", "s2work/clips/dl/"
P_KEEP = "s2work/clips/links_kept/"   # owner 7 Dec 04:50: every link record is KEPT in R2 (never lost after download)
def keep(S, k, rec):
    try: S.put(P_KEEP + k.rsplit("/", 1)[-1][:-5] + "_%d.json" % int(time.time()), json.dumps(rec, ensure_ascii=False))
    except Exception: pass
DRY = CW.DRY
def env_f(k, d): return float(os.environ.get(k, d))
LOOP_MIN, IDLE_MIN, POLL_S = env_f("LOOP_MIN", 300), env_f("IDLE_MIN", 20), env_f("POLL_S", 0 if DRY else 30)
THREADS = int(os.environ.get("DL_THREADS", "4")); SH_I, SH_N = (int(x) for x in (os.environ.get("SHARD") or "0/1").split("/")); TRIES = int(os.environ.get("DL_TRIES", "3")); MAX_FAILS = int(os.environ.get("DL_MAX_FAILS", "4"))
CNT = {"links": 0, "ok": 0, "retake": 0, "relink": 0, "dup": 0, "retry_later": 0, "bad": 0}
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)   # counts only

class Expired(Exception): pass
def link_expiry(src):
    """fbcdn links carry oe=<hex epoch> (expiry). -> epoch or None"""
    try:
        oe = urllib.parse.parse_qs(urllib.parse.urlsplit(src).query).get("oe", [""])[0]
        return int(oe, 16) if oe else None
    except Exception: return None
def fetch(src, tmp):
    if src.startswith("dry-expired://"): raise Expired("dry")
    if src.startswith("dry-video://"): return CW.FakeMeta(tmp).download(src)
    last = None
    for i in range(TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"}), timeout=180) as r:   # proven 6 Dec (Meta 14)
                b = r.read()
            if len(b) < 10000: raise RuntimeError("tiny body")
            return b
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410): raise Expired(str(e.code))   # signed link expired / gone
            last = e
        except Exception as e: last = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(type(last).__name__ if last else "download failed")

def relink(S, k, rec, why):
    cid = rec.get("clip_id") or k.rsplit("/", 1)[-1][:-5]
    S.put(P_RELINK + cid + ".json", json.dumps({"clip_id": cid, "chat": rec.get("chat"), "account": rec.get("account"), "t": time.time(), "why": why}))
    keep(S, k, rec); S.delete(k); CNT["relink"] += 1

def qa(f, job, tmp, S):
    if os.environ.get("CLIP_QA") != "1": return None
    try: import clip_qa
    except Exception as e: return {"verdict": "ok", "reasons": [], "advisory": ["clip_qa unavailable " + type(e).__name__], "scores": {}}
    ref = None
    if job.get("ref_image_r2_key"):
        b = S.get(job["ref_image_r2_key"])
        if b: ref = os.path.join(tmp, "qa_ref_" + re.sub(r"[^A-Za-z0-9_.-]", "_", job["id"]) + ".jpg"); open(ref, "wb").write(b)
    try: return clip_qa.qa_clip(f, job.get("prompt", ""), ref)
    except Exception as e: return {"verdict": "ok", "reasons": [], "advisory": ["clip_qa error " + type(e).__name__], "scores": {}}

def one(S, k, tmp):
    try: rec = json.loads(S.get(k) or b"{}")
    except Exception: rec = {}
    job = rec.get("job") or {}
    if not rec.get("src") or not all(job.get(x) not in (None, "") for x in ("id", "reel", "key", "shot", "sec")):
        S.put(P_DL + "bad/" + k.rsplit("/", 1)[-1], json.dumps(rec)); S.delete(k); CNT["bad"] += 1; return
    cid = job["id"]; ok_key = CW.P_OUT + f"{job['reel']}/{job['key']}_{job['shot']}.mp4"; rt_key = CW.P_RETAKE + f"{job['reel']}/{job['key']}_{job['shot']}.mp4"
    if S.exists(ok_key): keep(S, k, rec); S.delete(k); CNT["dup"] += 1; return   # already made (an earlier link of the same clip)
    exp = link_expiry(rec["src"])
    if exp and exp < time.time() + 20: relink(S, k, rec, "expired before download"); return
    try: data = fetch(rec["src"], tmp)
    except Expired as e:
        early = exp and exp > time.time() + 60
        if early: CNT["refused_early"] = CNT.get("refused_early", 0) + 1; log("WARNING: CDN refused a link BEFORE its expiry (HTTP", str(e) + ") - IP/cookie-bound?")
        relink(S, k, rec, ("HTTP %s before expiry" if early else "expired %s") % e); return
    except Exception as e:
        rec["dl_fails"] = rec.get("dl_fails", 0) + 1; rec["dl_last"] = type(e).__name__
        if rec["dl_fails"] >= MAX_FAILS: relink(S, k, rec, "download failed %d times" % rec["dl_fails"])
        else: S.put(k, json.dumps(rec, ensure_ascii=False)); CNT["retry_later"] += 1
        return
    f = os.path.join(tmp, "dl_" + re.sub(r"[^A-Za-z0-9_.-]", "_", cid) + ".mp4"); open(f, "wb").write(data)
    try:
        want = min(10, math.ceil(float(job["sec"])))
        ok, why, info = CW.check_clip(f, want)
        q = qa(f, job, tmp, S) if ok else None
        if q and q.get("verdict") == "retake": ok = False; why = "; ".join(q["reasons"])
        key = ok_key if ok else rt_key
        S.put(key, data, "video/mp4")
        sheet = q.pop("_sheet", None) if q else None
        if sheet: S.put(key[:-4] + "_sheet.jpg", sheet, "image/jpeg")
        if q: info["qa"] = q
        res = {"id": cid, "reel": job["reel"], "key": job["key"], "shot": job["shot"], "sec": job["sec"], "account": rec.get("account"),
               "state": "ok" if ok else "retake", "reason": why, "r2_key": key, "bytes": len(data), "checks": info, "ref": bool(job.get("ref_image_r2_key")),
               "link_t": rec.get("t"), "dl_after_min": round((time.time() - float(rec.get("t") or time.time())) / 60, 1), "t": time.strftime("%F %T"),
               "via": "meta_worker+dl_clips", "job": job, "src": rec.get("src"), "srcs": rec.get("srcs"), "chat": rec.get("chat"), "share": rec.get("share")}
        S.put(CW.P_RES + cid + ".json", json.dumps(res, indent=1, ensure_ascii=False))
        keep(S, k, rec); S.delete(k); CNT["ok" if ok else "retake"] += 1
    finally:
        try: os.remove(f)
        except Exception: pass

def dispatch_self():
    repo, tok = os.environ.get("GH_REPO", "dileep143-droid/shorts-render"), os.environ.get("GH_TOKEN", "")
    if DRY or not tok: log("would dispatch the next dl_clips run" if DRY else "no GH_TOKEN - next run comes from the cron"); return
    rq = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/workflows/dl_clips.yml/dispatches", method="POST",
                                data=json.dumps({"ref": os.environ.get("GH_REF", "main"), "inputs": {"shard": os.environ.get("SHARD") or "0/1"}}).encode(),
                                headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": "dl-clips"})
    try: urllib.request.urlopen(rq, timeout=30); log("next dl_clips run dispatched")
    except Exception as e: log("self-dispatch failed", type(e).__name__, "- the cron starts the next run")

def run():
    S = CW.make_store(); tmp = os.environ.get("CLIP_TMP") or ("/tmp/dlclips" if os.name != "nt" else os.path.join(os.environ.get("TEMP", "."), "dlclips"))
    os.makedirs(tmp, exist_ok=True); T0 = time.time(); last_work = time.time(); worked = False; run_id = os.environ.get("GITHUB_RUN_ID", "local")
    log("dl_clips start", "DRY" if DRY else "", "QA" if os.environ.get("CLIP_QA") == "1" else "")
    with ThreadPoolExecutor(THREADS) as ex:
        while True:
            ks = [k for k, _ in S.list(P_LINKS) if k.endswith(".json")]
            ks = [k for k in ks if int(hashlib.md5(k.encode()).hexdigest(), 16) % SH_N == SH_I]   # 7 Dec: parallel downloaders, each its own share
            if ks:
                recs = []
                for k in ks:   # earliest expiry first
                    try: src = json.loads(S.get(k) or b"{}").get("src", "")
                    except Exception: src = ""
                    recs.append((link_expiry(src) or 1e12, k))
                CNT["links"] += len(ks); list(ex.map(lambda k: _safe(S, k, tmp), [k for _, k in sorted(recs)]))
                last_work = time.time(); worked = True
                log("pass:", json.dumps(CNT))
            S.put(P_DL + "hb_%d.json" % SH_I, json.dumps({"t": time.time(), "at": time.strftime("%F %T"), "run": run_id, **CNT}))
            if time.time() - T0 > LOOP_MIN * 60: break
            if time.time() - last_work > IDLE_MIN * 60: break
            if DRY and not ks: break
            time.sleep(POLL_S)
    ended_by_time = time.time() - T0 > LOOP_MIN * 60
    S.put(P_DL + "hb.json", json.dumps({"t": time.time(), "at": time.strftime("%F %T"), "run": run_id, "exited": True, **CNT}))
    log("dl_clips end", json.dumps(CNT), "minutes", round((time.time() - T0) / 60, 1))
    if ended_by_time and worked: dispatch_self()   # busy: chain at once; idle: the */10 cron is enough
def _safe(S, k, tmp):
    try: one(S, k, tmp)
    except Exception as e: CNT["retry_later"] += 1; log("item error", type(e).__name__)
if __name__ == "__main__":
    {"run": run}[sys.argv[1] if len(sys.argv) > 1 else "run"]()
