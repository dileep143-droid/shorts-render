# B2 -> Google Drive safety check and cleanup (owner 6 Dec 19:15: "delete B2 one by one, only when you are confident it is in Google Drive").
#   python b2drive.py check   : list both sides with SHA-1 (no downloads), compare file by file, upload lists to R2 s2work/b2clean/ ; log = counts only
#   python b2drive.py delete  : hard-delete from B2 ONLY files in the latest 'verified' list (same path, same size, same SHA-1 on Drive), never protected paths
# Public repo: never print file names, only counts. Secrets come from env (RCLONE_CONFIG_* written by the workflow).
import os, sys, json, subprocess, time, boto3
BUCKETS = ["edu-orbex", "edu-orbex-1"]
PROTECT = ("_signing/", "_handoff/", "home.html", "privacy.html", "setup.html", "assets/", "eduorbex-release")   # app signing key, Play listing pages, live AAB link
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
RB = os.environ["R2_BUCKET"]; P = "s2work/b2clean/"
def lsf(remote):
    out = subprocess.run(["rclone", "lsf", "-R", "--files-only", "--fast-list", "--format", "psh", "--hash", "SHA1", "--separator", "\t", remote],
                         capture_output=True, text=True)
    if out.returncode:   # partial listing is still SAFE: a file not listed on Drive is kept, a file not listed on B2 is not touched
        print("listing warning on", remote.split(":")[0], "exit", out.returncode, "- errors saved privately")
        s3.put_object(Bucket=RB, Key=P + "errors_" + remote.replace(":", "_") + ".txt", Body=out.stderr[-200000:].encode("utf-8"))
    if not out.stdout.strip(): raise SystemExit("empty listing - stop")
    d = {}
    for ln in out.stdout.splitlines():
        p, s, h = (ln.split("\t") + ["", "", ""])[:3]; d[p] = (int(s) if s.isdigit() else -1, h.strip().lower())
    return d
def check():
    summary = {}
    for b in BUCKETS:
        src = lsf(f"b2:{b}"); dst = lsf(f"gdrive:{b}")
        ok, nohash, differ, missing, prot = [], [], [], [], []
        for p, (s, h) in src.items():
            if p.startswith(PROTECT) or "/" not in p and p.startswith(PROTECT): prot.append(p); continue
            if p not in dst: missing.append(p); continue
            ds, dh = dst[p]
            if ds != s: differ.append(p)
            elif h and dh and h == dh: ok.append(p)
            elif h and dh: differ.append(p)
            else: nohash.append(p)
        size = lambda L: round(sum(src[p][0] for p in L) / 1e9, 1)
        summary[b] = {"b2_files": len(src), "drive_files": len(dst), "verified_same_sha1": [len(ok), size(ok)], "size_match_no_hash": [len(nohash), size(nohash)],
                      "different": [len(differ), size(differ)], "missing_on_drive": [len(missing), size(missing)], "protected_kept": [len(prot), size(prot)]}
        for nm, L in (("verified", ok), ("nohash", nohash), ("differ", differ), ("missing", missing)):
            s3.put_object(Bucket=RB, Key=f"{P}{b}/{nm}.txt", Body="\n".join(L).encode("utf-8"))
    s3.put_object(Bucket=RB, Key=P + "summary.json", Body=json.dumps(summary, indent=1).encode())
    for b, x in summary.items(): print(b, json.dumps(x))   # counts and GB only
def delete():
    for b in BUCKETS:
        L = [p for p in s3.get_object(Bucket=RB, Key=f"{P}{b}/verified.txt")["Body"].read().decode("utf-8").splitlines() if p and not p.startswith(PROTECT)]
        if not L: continue
        open("del.txt", "w", encoding="utf-8").write("\n".join(L))
        r = subprocess.run(["rclone", "delete", f"b2:{b}", "--files-from-raw", "del.txt", "--b2-hard-delete", "--transfers", "32", "-q", "--log-file", "del.log"])
        left = lsf(f"b2:{b}"); gone = sum(1 for p in L if p not in left)
        print(b, "asked", len(L), "deleted", gone, "exit", r.returncode)
        s3.put_object(Bucket=RB, Key=f"{P}{b}/deleted_{time.strftime('%Y%m%d_%H%M')}.txt", Body="\n".join(p for p in L if p not in left).encode("utf-8"))
{"check": check, "delete": delete}[sys.argv[1]]()
