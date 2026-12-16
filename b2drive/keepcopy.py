# Copies a short list of exact B2 versions to Google Drive and verifies every one by SHA-1. Deletes nothing in B2. Prints counts only.
import os, json, configparser, base64, urllib.request, hashlib, subprocess, boto3, sys, shutil, time
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ["R2_BUCKET"]; P = "s2work/b2clean/keep/"; DEST = "gdrive:B2_OLD_VERSIONS_20261216"
rows = json.loads(s3.get_object(Bucket=B, Key=P + "list.json")["Body"].read())
c = configparser.ConfigParser(interpolation=None); c.read(os.path.expanduser("~/.config/rclone/rclone.conf")); b2 = c["b2"]
q = urllib.request.Request("https://api.backblazeb2.com/b2api/v3/b2_authorize_account", headers={"Authorization": "Basic " + base64.b64encode((b2["account"] + ":" + b2["key"]).encode()).decode()})
A = json.load(urllib.request.urlopen(q, timeout=60)); url = A["apiInfo"]["storageApi"]["downloadUrl"]; tok = A["authorizationToken"]
res = []; bad = 0
for i in range(0, len(rows), 30):
    shutil.rmtree("k", ignore_errors=True); part = []
    for b, n, fid, size in rows[i:i + 30]:
        p = os.path.join("k", b, *n.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); h = hashlib.sha1(); ok = False
        for t in range(4):
            try:
                h = hashlib.sha1(); g = 0
                with urllib.request.urlopen(urllib.request.Request(url + "/b2api/v3/b2_download_file_by_id?fileId=" + fid, headers={"Authorization": tok}), timeout=120) as r, open(p, "wb") as f:
                    while 1:
                        x = r.read(1 << 20)
                        if not x: break
                        f.write(x); h.update(x); g += len(x)
                if g == size: ok = True; break
            except Exception as e: print("retry", type(e).__name__, flush=True); time.sleep(5)
        if ok: part.append([b + "/" + n, size, h.hexdigest(), fid])
        else: bad += 1; os.path.exists(p) and os.remove(p)
    u = subprocess.run(["rclone", "copy", "k", DEST, "--transfers", "4", "--tpslimit", "5", "--retries", "8", "--low-level-retries", "20"], capture_output=True)
    print(time.strftime("%H:%M"), "batch", i // 30 + 1, "downloaded", len(part), "upload exit", u.returncode, flush=True); res += part
o = subprocess.run(["rclone", "lsf", "-R", "--files-only", "--format", "psh", "--hash", "SHA1", "--separator", "\t", "--tpslimit", "5", "--retries", "8", DEST], capture_output=True)
D = {p[0]: (int(p[1]), p[2].lower()) for p in (l.split("\t") for l in o.stdout.decode("utf-8", "replace").splitlines()) if len(p) == 3}
good = [r for r in res if D.get(r[0]) == (r[1], r[2])]
s3.put_object(Bucket=B, Key=P + "result.json", Body=json.dumps({"asked": len(rows), "good": good, "not_ok": [r for r in res if r not in good], "download_failed": bad}, ensure_ascii=False).encode())
print("asked", len(rows), "in Drive with the same fingerprint", len(good), "GB", round(sum(r[1] for r in good) / 1e9, 2), flush=True); sys.exit(0 if len(good) == len(rows) else 1)
