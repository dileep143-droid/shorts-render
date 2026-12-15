# READ-ONLY proof: reads each big B2 file once, computes its SHA-1 and compares with the SHA-1 Google Drive reports. Never copies, never deletes.
# Public repo: prints counts only, never file names.
import os, sys, json, subprocess, time, boto3
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ["R2_BUCKET"]; P = "s2work/b2clean/bigcheck/"
shard, n, limit = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); T0 = time.time()
rows = json.loads(s3.get_object(Bucket=B, Key=P + "list.json")["Body"].read())
rows.sort(key=lambda r: (-r[2], r[0], r[1])); load = [0] * n; mine = []
for r in rows:
    i = load.index(min(load)); load[i] += r[2]
    if i == shard: mine.append(r)
if limit: mine = sorted(mine, key=lambda r: r[2])[:limit]
key = f"{P}result_{shard}of{n}.json"
try: res = json.loads(s3.get_object(Bucket=B, Key=key)["Body"].read())
except s3.exceptions.NoSuchKey: res = {}
todo = [r for r in mine if res.get(r[0] + "/" + r[1], {}).get("ok") is None]
print("files", len(mine), "to read", len(todo), "GB", round(sum(r[2] for r in todo) / 1e9, 1), flush=True)
def save(): s3.put_object(Bucket=B, Key=key, Body=json.dumps(res, ensure_ascii=False).encode("utf-8"))
def batch(b, L):
    open("l.txt", "w", encoding="utf-8").write("\n".join(r[1] for r in L) + "\n")
    out = subprocess.run(["rclone", "hashsum", "SHA1", "--download", f"b2:{b}", "--files-from-raw", "l.txt", "--checkers", "8", "--transfers", "8", "--retries", "5", "--low-level-retries", "20"], capture_output=True)
    got = {}
    for ln in out.stdout.decode("utf-8", "replace").splitlines():
        h, _, p = ln.partition("  ")
        if len(h) == 40: got[p] = h.lower()
    for r in L:
        h = got.get(r[1]); want = r[3] if isinstance(r[3], list) else [r[3]]
        res[r[0] + "/" + r[1]] = {"size": r[2], "b2": h, "drive": want, "ok": (h in want) if h else None}
for b in sorted({r[0] for r in todo}):
    cur, sz = [], 0; L = [r for r in todo if r[0] == b]
    for i, r in enumerate(L):
        cur.append(r); sz += r[2]
        if sz > 6e9 or i == len(L) - 1:
            if time.time() - T0 > 310 * 60: print("time limit - run again to continue", flush=True); save(); sys.exit(0)
            batch(b, cur); save(); cur, sz = [], 0
            v = [res.get(x[0] + "/" + x[1], {}).get("ok") for x in mine]
            print(time.strftime("%H:%M"), "same", v.count(True), "DIFFERENT", v.count(False), "not read yet", v.count(None), flush=True)
