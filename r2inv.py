# 21 Dec owner OK (option A): list the private R2 bucket once (~5,000 list calls, ~$0.02), totals by folder and month -> Google Drive. Public log: counts only, no names.
import os, json, time, threading, collections, boto3
from concurrent.futures import ThreadPoolExecutor as TP
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ.get("R2_BUCKET", "eduorbex-media")
CALLS = [0]; L = threading.Lock()
def lst(**k):
    with L: CALLS[0] += 1
    return S3.list_objects_v2(Bucket=B, **k)
top = []; loose = []; tok = None
while True:
    r = lst(Delimiter="/", MaxKeys=1000, **({"ContinuationToken": tok} if tok else {}))
    top += [c["Prefix"] for c in r.get("CommonPrefixes", [])]; loose += r.get("Contents", [])
    if not r.get("IsTruncated"): break
    tok = r["NextContinuationToken"]
AGG = collections.defaultdict(lambda: [0, 0]); MON = collections.defaultdict(lambda: [0, 0]); L2 = threading.Lock()
def add(o):
    k = o["Key"]; p = k.split("/")
    g = "/".join(p[:3]) if k.startswith("s2work/") and len(p) > 3 else ("/".join(p[:2]) if len(p) > 2 else p[0])
    m = o["LastModified"].strftime("%Y-%m")
    with L2:
        AGG[g][0] += 1; AGG[g][1] += o["Size"]; MON[(m, p[0])][0] += 1; MON[(m, p[0])][1] += o["Size"]
for o in loose: add(o)
def walk(p):
    tok = None
    while True:
        r = lst(Prefix=p, MaxKeys=1000, **({"ContinuationToken": tok} if tok else {}))
        for o in r.get("Contents", []): add(o)
        if not r.get("IsTruncated"): return
        tok = r["NextContinuationToken"]
t = time.time()
with TP(8) as x: list(x.map(walk, top))
res = {"calls": CALLS[0], "groups": sorted(([g, n, b] for g, (n, b) in AGG.items()), key=lambda r: -r[2]),
       "months": sorted([m, top_, n, b] for (m, top_), (n, b) in MON.items())}
exec(open("drive_s3.py", encoding="utf-8").read()); D = LaneS3(S3)
D.put_object(Bucket=B, Key="s2work/ai_lane/r2inv/inv.json", Body=json.dumps(res).encode(), ContentType="application/json")
print("done; list calls", CALLS[0], "secs", int(time.time() - t), "objects", sum(r[1] for r in res["groups"]), "GB", round(sum(r[2] for r in res["groups"]) / 1e9, 1))
