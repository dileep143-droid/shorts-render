# Owner's order 16 Dec 2026: remove from B2 only files that are exactly in Google Drive, folder by folder. Public log: counts only, no names.
# Per Drive area: live Drive listing -> every file must be there (path + size + SHA-1) -> files never read before are read in full first -> exact version ids are deleted -> log. Any mismatch stops the run.
import os, sys, json, subprocess, time, collections, configparser, base64, urllib.request, urllib.error, hashlib, boto3, threading
from concurrent.futures import ThreadPoolExecutor
ONLY, REALLY = sys.argv[1], sys.argv[2] == "really"; T0 = time.time()
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ["R2_BUCKET"]; P = "s2work/b2clean/step1/"; say = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
def get(k, d):
    try: return json.loads(s3.get_object(Bucket=B, Key=P + k)["Body"].read())
    except s3.exceptions.NoSuchKey: return d
put = lambda k, d: s3.put_object(Bucket=B, Key=P + k, Body=json.dumps(d, ensure_ascii=False).encode())
rows = get("list.json", None); log = get("deleted.json", {}); assert rows
def root(p): q = p.split("/"); return "/".join(q[:3 if q[1:3] == ["Chandan", "Video"] else 4 if q[1:2] == ["Chandan"] else 2]) if len(q) > 2 else q[0]
G = collections.defaultdict(list)
for r in rows:
    if r[2] not in log: G[root(r[5])].append(r)
c = configparser.ConfigParser(interpolation=None); c.read(os.path.expanduser("~/.config/rclone/rclone.conf")); b2 = c["b2"]; A = {}
def auth():
    q = urllib.request.Request("https://api.backblazeb2.com/b2api/v3/b2_authorize_account", headers={"Authorization": "Basic " + base64.b64encode((b2["account"] + ":" + b2["key"]).encode()).decode()})
    a = json.load(urllib.request.urlopen(q, timeout=60)); s = a["apiInfo"]["storageApi"]; A.update(api=s["apiUrl"], dl=s["downloadUrl"], tok=a["authorizationToken"], cap=s["capabilities"])
auth(); assert "deleteFiles" in A["cap"], "key may not delete"
def again(f):
    for t in range(6):
        try: return f()
        except urllib.error.HTTPError as e:
            if e.code in (408, 429, 500, 503) and t < 5: time.sleep(2 ** t); continue
            raise
        except Exception:
            if t == 5: raise
            time.sleep(2 ** t)
def call(n, d): return again(lambda: json.load(urllib.request.urlopen(urllib.request.Request(A["api"] + "/b2api/v3/" + n, data=json.dumps(d).encode(), headers={"Authorization": A["tok"]}), timeout=90)))
def sha(r):
    def f():
        h = hashlib.sha1(); g = 0
        with urllib.request.urlopen(urllib.request.Request(A["dl"] + "/b2api/v3/b2_download_file_by_id?fileId=" + r[2], headers={"Authorization": A["tok"]}), timeout=120) as x:
            while 1:
                d = x.read(1 << 20)
                if not d: break
                h.update(d); g += len(d)
        assert g == r[3]; return h.hexdigest()
    return again(f)
def test(r):   # '' = may be deleted, 'gone' = version no longer in B2, other text = problem
    try:
        if not r[6]: return "" if sha(r) == r[4] else "content differs"
        i = call("b2_get_file_info", {"fileId": r[2]}); return "" if i["fileName"] == r[1] and i["contentLength"] == r[3] and i["action"] == "upload" else "version differs"
    except urllib.error.HTTPError as e: return "gone" if e.code == 404 else f"http {e.code}"
    except Exception as e: return type(e).__name__
def dele(r):
    try: call("b2_delete_file_version", {"fileName": r[1], "fileId": r[2]}); return "deleted"
    except urllib.error.HTTPError as e:
        if json.loads(e.read() or b"{}").get("code") == "file_not_present": return "already gone"
        raise
def drive(a):
    o = subprocess.run(["rclone", "lsf", "-R", "--files-only", "--fast-list", "--format", "psh", "--hash", "SHA1", "--separator", "\t", "--retries", "8", "--low-level-retries", "30", "--tpslimit", "8", "gdrive:" + a], capture_output=True)
    if o.returncode: say("Drive listing failed"); sys.exit(5)
    return {a + "/" + p[0]: (int(p[1]), p[2].lower()) for p in (l.split("\t") for l in o.stdout.decode("utf-8", "replace").splitlines()) if len(p) == 3}
def wrong(L, D): return [r for r in L if D.get(r[5]) != (r[3], r[4])]
n = gb = 0; order = [ONLY] if ONLY != "ALL" else sorted(G, key=lambda a: -sum(r[3] for r in G[a]))
for num, a in enumerate(order, 1):
    L = G[a]
    if not L: continue
    if time.time() - T0 > 290 * 60: say("time limit, run again to continue"); sys.exit(0)
    D = drive(a); w = wrong(L, D); say("area", num, "of", len(order), "| files", len(L), "GB", round(sum(r[3] for r in L) / 1e9, 2), "| live Drive files", len(D), "| mismatches", len(w))
    if w: put("stop.json", {"area": a, "why": "Drive", "rows": w[:200]}); sys.exit(2)
    F = collections.defaultdict(list)
    for r in L: F["/".join([r[0]] + r[1].split("/")[:-1][:3])].append(r)
    for f in sorted(F, key=lambda f: -sum(r[3] for r in F[f])):
        for i in range(0, len(F[f]), 400):
            K = F[f][i:i + 400]
            if time.time() - T0 > 330 * 60: say("time limit, run again to continue"); sys.exit(0)
            if time.time() - A.setdefault("t", time.time()) > 36000: auth(); A["t"] = time.time()
            with ThreadPoolExecutor(12) as x: v = list(x.map(test, K))
            bad = [[r, s] for r, s in zip(K, v) if s not in ("", "gone")]
            if bad: say("STOP: B2 check failed for", len(bad), "files, nothing in this group deleted"); put("stop.json", {"area": a, "why": "B2", "rows": bad[:200]}); sys.exit(3)
            if REALLY:
                with ThreadPoolExecutor(8) as x: z = list(x.map(lambda rs: "already gone" if rs[1] == "gone" else dele(rs[0]), zip(K, v)))
                for r, s in zip(K, z): log[r[2]] = [r[0] + "/" + r[1], r[3], r[4], r[5], s, time.strftime("%F %T")]
                put("deleted.json", log)
            n += len(K); gb += sum(r[3] for r in K) / 1e9
    if REALLY and len(D) < 20000:
        w = wrong(L, drive(a)); say("   Drive checked again after the delete, mismatches", len(w))
        if w: put("stop.json", {"area": a, "why": "Drive after", "rows": w[:200]}); sys.exit(4)
    say("   folders done", len(F), "| total", "deleted" if REALLY else "REHEARSED (nothing deleted)", n, "files", round(gb, 2), "GB")
say("finished", "deleted" if REALLY else "rehearsal", n, round(gb, 2), "GB")
