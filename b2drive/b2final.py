# 22 Dec owner: "do it through GitHub, not the laptop". B2 final step, all on this runner (rclone remotes b2: + gdrive: from the RCLONE_CONF secret).
#  1) copy files that have NO proven copy on Drive into gdrive:B2_REST_20261222/<bucket> (B2 untouched)
#  2) for every group: rclone check by CONTENT (sha1) against its Drive folder -> proven list
#  3) MODE=delete: hard-delete from B2 ONLY proven files; record of every deleted name saved to Drive first. Public log = counts only.
import os, subprocess, sys, json, time, boto3
from botocore.config import Config
MODE = sys.argv[1]; S = time.strftime("%Y%m%d_%H%M")
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
RB = os.environ.get("R2_BUCKET", "eduorbex-media"); P = "_transfer/b2final/"
def get(n): open(n, "wb").write(s3.get_object(Bucket=RB, Key=P + n)["Body"].read()); return n
def rc(*a): return subprocess.run(["rclone", *a, "-q", "--log-file", "/tmp/rc.log"]).returncode
def n(f): return sum(1 for _ in open(f)) if os.path.exists(f) else 0
NEW = "B2_REST_20261222"
# 1) copy
for b, f in (("edu-orbex", "copy_eo.txt"), ("edu-orbex-1", "copy_e1.txt")):
    get(f); rc("copy", f"b2:{b}", f"gdrive:{NEW}/{b}", "--files-from", f, "--transfers", "8", "--checkers", "16")
    print(f"RESULT copied group {f}: {n(f)} files listed", flush=True)
# 2) content check per group
G = [("edu-orbex", "B2_FINAL_20261215/edu-orbex", "v_eo_FINAL.txt"), ("edu-orbex", "B2_REST_20261219/edu-orbex", "v_eo_REST19.txt"),
     ("edu-orbex-1", "B2_REST_20261219/edu-orbex-1", "v_e1_REST19.txt"), ("edu-orbex-1", "edu-orbex-1", "v_e1_MAIN.txt"),
     ("edu-orbex", f"{NEW}/edu-orbex", "copy_eo.txt"), ("edu-orbex-1", f"{NEW}/edu-orbex-1", "copy_e1.txt")]
OK = {"edu-orbex": set(), "edu-orbex-1": set()}
for b, d, f in G:
    if not os.path.exists(f): get(f)
    m, x = f"/tmp/ok_{f}", f"/tmp/bad_{f}"
    rc("check", f"b2:{b}", f"gdrive:{d}", "--one-way", "--checkers", "16", "--files-from", f, "--match", m, "--differ", x, "--missing-on-dst", x + ".miss", "--error", x + ".err")
    OK[b] |= set(l.rstrip("\n") for l in open(m)) if os.path.exists(m) else set()
    print(f"RESULT {f}: listed {n(f)} | same content {n(m)} | different {n(x)} | missing {n(x+'.miss')} | no-hash/error {n(x+'.err')}", flush=True)
for b in OK: print(f"RESULT {b}: proven by content {len(OK[b])}", flush=True)
for b in OK:
    tot = subprocess.run(["rclone", "size", f"b2:{b}", "--json"], capture_output=True, text=True).stdout
    print(f"RESULT B2 {b} now: {tot.strip()}", flush=True)
if MODE != "delete": print("RESULT check only - nothing deleted"); sys.exit(0)
# 3) delete proven only, record first
for b in OK:
    lst = f"/tmp/del_{b}.txt"; open(lst, "w").write("\n".join(sorted(OK[b])) + "\n")
    if rc("copyto", lst, f"gdrive:{NEW}/_deleted_from_b2_{b}_{S}.txt"): print("RESULT STOP: record not saved, nothing deleted"); sys.exit(1)
    rc("delete", f"b2:{b}", "--files-from", lst, "--b2-hard-delete", "--transfers", "16")
    left = subprocess.run(["rclone", "size", f"b2:{b}", "--json"], capture_output=True, text=True).stdout
    print(f"RESULT {b}: deleted {len(OK[b])} proven files | B2 {b} left: {left.strip()}", flush=True)
