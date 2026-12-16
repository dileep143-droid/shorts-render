# READ-ONLY: reads exact B2 versions by id, computes SHA-1, saves it. Copies nothing, deletes nothing. Prints counts only.
import os, sys, json, configparser, base64, urllib.request, hashlib, boto3, time, threading
from concurrent.futures import ThreadPoolExecutor
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ["R2_BUCKET"]; P = "s2work/b2clean/readall/"; sh = int(sys.argv[1]); N = 6; T0 = time.time()
rows = sorted(json.loads(s3.get_object(Bucket=B, Key=P + "list.json")["Body"].read()), key=lambda r: (-r[1], r[0])); load = [0] * N; mine = []
for r in rows:
    i = load.index(min(load)); load[i] += r[1] + 2000000
    if i == sh: mine.append(r)
key = f"{P}result_{sh}.json"
try: res = json.loads(s3.get_object(Bucket=B, Key=key)["Body"].read())
except s3.exceptions.NoSuchKey: res = {}
c = configparser.ConfigParser(interpolation=None); c.read(os.path.expanduser("~/.config/rclone/rclone.conf")); b2 = c["b2"]
def auth():
    q = urllib.request.Request("https://api.backblazeb2.com/b2api/v3/b2_authorize_account", headers={"Authorization": "Basic " + base64.b64encode((b2["account"] + ":" + b2["key"]).encode()).decode()})
    a = json.load(urllib.request.urlopen(q, timeout=60)); return a["apiInfo"]["storageApi"]["downloadUrl"], a["authorizationToken"]
url, tok = auth(); lk = threading.Lock()
def one(r):
    for t in range(5):
        try:
            h = hashlib.sha1(); g = 0
            with urllib.request.urlopen(urllib.request.Request(url + "/b2api/v3/b2_download_file_by_id?fileId=" + r[0], headers={"Authorization": tok}), timeout=120) as x:
                while 1:
                    d = x.read(1 << 20)
                    if not d: break
                    h.update(d); g += len(d)
            if g == r[1]:
                with lk: res[r[0]] = h.hexdigest()
                return
        except Exception: time.sleep(4 * (t + 1))
todo = [r for r in mine if r[0] not in res]; print("files", len(mine), "to read", len(todo), flush=True)
for i in range(0, len(todo), 80):
    if time.time() - T0 > 300 * 60: break
    with ThreadPoolExecutor(8) as x: list(x.map(one, todo[i:i + 80]))
    s3.put_object(Bucket=B, Key=key, Body=json.dumps(res).encode()); print(time.strftime("%H:%M"), "read", len(res), "of", len(mine), flush=True)
sys.exit(0 if len(res) >= len(mine) else 1)
