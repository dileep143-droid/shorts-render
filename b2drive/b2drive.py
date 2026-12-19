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

    slow = ["--tpslimit", "6", "--retries", "10", "--low-level-retries", "30"] if remote.startswith("gdrive") else []   # 15 Dec: Drive 403 rate limit cut the listing short
    out = subprocess.run(["rclone", "lsf", "-R", "--files-only", "--fast-list", "--format", "psh", "--hash", "SHA1", "--separator", "\t"] + slow + [remote],

                         capture_output=True, text=True)

    if out.returncode:   # partial listing is still SAFE: a file not listed on Drive is kept, a file not listed on B2 is not touched

        print("listing warning on", remote.split(":")[0], "exit", out.returncode, "- errors saved privately")

        s3.put_object(Bucket=RB, Key=P + "errors_" + remote.replace(":", "_") + ".txt", Body=out.stderr[-200000:].encode("utf-8"))

    if not out.stdout.strip(): raise SystemExit("empty listing - stop")
    if out.returncode and remote.startswith("gdrive"): raise SystemExit("Drive listing incomplete - stop (nothing compared, nothing deleted)")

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


# 15 Dec owner: "check them in Google Drive and only then delete". Files not proven in Drive (differ / missing / no hash) are
# COPIED to a NEW Drive folder (never overwrites the old backup), VERIFIED by SHA-1 (B2 side hashed by download when B2 has no hash),
# and only VERIFIED files are deleted. Counts only in the log (public repo).
NEW = "B2_FINAL_20261215"
def _get(b, nm):
    try: return [p for p in s3.get_object(Bucket=RB, Key=f"{P}{b}/{nm}.txt")["Body"].read().decode("utf-8").splitlines() if p and not p.startswith(PROTECT)]
    except Exception: return []
def copy():
    for b in BUCKETS:
        L = _get(b, "differ") + _get(b, "missing")
        if not L: print(b, "nothing to copy"); continue
        open("cp.txt", "w", encoding="utf-8").write("\n".join(L))
        r = subprocess.run(["rclone", "copy", f"b2:{b}", f"gdrive:{NEW}/{b}", "--files-from-raw", "cp.txt", "--transfers", "8", "--checkers", "16",
                            "--drive-chunk-size", "64M", "--retries", "5", "--low-level-retries", "20", "-q", "--log-file", "cp.log"])
        print(b, "copy asked", len(L), "exit", r.returncode)
        s3.put_object(Bucket=RB, Key=f"{P}{b}/copy_log_{time.strftime('%Y%m%d_%H%M')}.txt", Body=open("cp.log", "rb").read()[-300000:] if os.path.exists("cp.log") else b"")
def _b2hash(b, paths):
    """SHA-1 of B2 files; files without a stored hash are hashed by downloading them (nothing written to disk)"""
    if not paths: return {}
    open("hs.txt", "w", encoding="utf-8").write("\n".join(paths))
    out = subprocess.run(["rclone", "hashsum", "SHA1", "--download", f"b2:{b}", "--files-from-raw", "hs.txt", "--transfers", "16", "--checkers", "16"], capture_output=True, text=True)
    d = {}
    for ln in out.stdout.splitlines():
        h, _, p = ln.partition("  ")
        if len(h.strip()) == 40: d[p.strip()] = h.strip().lower()
    return d
def verify():
    summary = {}
    for b in BUCKETS:
        src = lsf(f"b2:{b}")
        copied = [p for p in _get(b, "differ") + _get(b, "missing") if p in src]
        nohash = [p for p in _get(b, "nohash") if p in src]
        newd = lsf(f"gdrive:{NEW}/{b}") if copied else {}
        oldd = lsf(f"gdrive:{b}") if nohash else {}
        need = [p for p in copied + nohash if not src[p][1]]
        hb = _b2hash(b, need)
        ok, bad = [], []
        for p, dst in [(p, newd) for p in copied] + [(p, oldd) for p in nohash]:
            s, h = src[p]; h = h or hb.get(p, "")
            ds, dh = dst.get(p, (-2, ""))
            (ok if (ds == s and h and dh and h == dh) else bad).append(p)
        summary[b] = {"copied_checked": len(copied), "nohash_checked": len(nohash), "verified_now": len(ok), "still_not_proven": len(bad)}
        s3.put_object(Bucket=RB, Key=f"{P}{b}/verified2.txt", Body="\n".join(ok).encode("utf-8"))
        s3.put_object(Bucket=RB, Key=f"{P}{b}/not_proven2.txt", Body="\n".join(bad).encode("utf-8"))
    s3.put_object(Bucket=RB, Key=P + "summary2.json", Body=json.dumps(summary, indent=1).encode())
    for b, x in summary.items(): print(b, json.dumps(x))
def delete2():
    for b in BUCKETS:
        L = _get(b, "verified2")
        if not L: print(b, "nothing verified"); continue
        open("del.txt", "w", encoding="utf-8").write("\n".join(L))
        r = subprocess.run(["rclone", "delete", f"b2:{b}", "--files-from-raw", "del.txt", "--b2-hard-delete", "--transfers", "32", "-q", "--log-file", "del.log"])
        left = lsf(f"b2:{b}"); gone = sum(1 for p in L if p not in left)
        print(b, "asked", len(L), "deleted", gone, "exit", r.returncode)
        s3.put_object(Bucket=RB, Key=f"{P}{b}/deleted2_{time.strftime('%Y%m%d_%H%M')}.txt", Body="\n".join(p for p in L if p not in left).encode("utf-8"))
def copyrest():
    I, N = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 1)   # 19 Dec owner: copy B2 files that are not an exact copy anywhere in Drive into gdrive:B2_REST_20261219/<bucket>, then SHA-1 check. Deletes nothing. Counts only.
    for b in BUCKETS:
        L = s3.get_object(Bucket=RB, Key=f"{P}rest/{b}.txt")["Body"].read().decode("utf-8").split("\n"); L = [p for p in L if p.strip() and not p.startswith(PROTECT)]; L = sorted(L)[I::N]
        open("rest.txt", "w", encoding="utf-8").write("\n".join(L))
        r = subprocess.run(["rclone", "copy", f"b2:{b}", f"gdrive:B2_REST_20261219/{b}", "--files-from-raw", "rest.txt", "--transfers", "8", "--checkers", "8", "--drive-chunk-size", "64M", "--tpslimit", "4", "--no-traverse", "--retries", "5", "--low-level-retries", "30", "-q", "--log-file", "copy.log"])
        if N > 1: print(b, "shard", I, "of", N, "listed", len(L), "copy_exit", r.returncode); continue
        c = subprocess.run(["rclone", "check", f"b2:{b}", f"gdrive:B2_REST_20261219/{b}", "--files-from-raw", "rest.txt", "--one-way", "--tpslimit", "8", "--match", "m.txt", "--differ", "d.txt", "--missing-on-dst", "x.txt", "-q"], capture_output=True, text=True)
        n = lambda f: sum(1 for l in open(f, encoding="utf-8") if l.strip()) if os.path.exists(f) else 0
        print(b, "listed", len(L), "copy_exit", r.returncode, "same_sha1", n("m.txt"), "differ", n("d.txt"), "missing", n("x.txt"))
        for nm in ("m", "d", "x"):
            if os.path.exists(nm + ".txt"): s3.put_object(Bucket=RB, Key=f"{P}rest/{b}_{nm}.txt", Body=open(nm + ".txt", "rb").read())
{"copyrest": copyrest, "check": check, "delete": delete, "copy": copy, "verify": verify, "delete2": delete2}[sys.argv[1]]()

