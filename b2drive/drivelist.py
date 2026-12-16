# READ-ONLY: lists Google Drive (size + SHA-1 + path) into private storage. Never copies, never deletes. Prints counts only.
import os, subprocess, gzip, boto3, time, sys
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
r = subprocess.run(["rclone", "lsf", "-R", "--files-only", "--format", "psh", "--hash", "SHA1", "--separator", "\t", "--tpslimit", "6", "--retries", "10", "--low-level-retries", "30", "gdrive:"], stdout=open("d.tsv", "wb"), stderr=open("d.err", "wb"))
n = sum(1 for _ in open("d.tsv", "rb")); e = sum(1 for _ in open("d.err", "rb"))
print("exit", r.returncode, "files", n, "error lines", e, flush=True)
if r.returncode == 0:
    s3.put_object(Bucket=os.environ["R2_BUCKET"], Key="s2work/b2clean/final/drive_now.tsv.gz", Body=gzip.compress(open("d.tsv", "rb").read()), Metadata={"files": str(n), "exit": "0", "t": str(int(time.time()))})
sys.exit(r.returncode)
