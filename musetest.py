# 21 Dec owner: small test - can one of our Meta accounts open Meta's Muse from a US GitHub computer? Screenshots + page text to Google Drive. Public log: counts only.
import os, sys, json, re, boto3
from playwright.sync_api import sync_playwright
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ.get("R2_BUCKET", "eduorbex-media"); ACC = sys.argv[1]
open("/tmp/st.json", "wb").write(S3.get_object(Bucket=B, Key=f"s2work/meta_tunnel/session_{ACC}.json")["Body"].read())
exec(open("drive_s3.py", encoding="utf-8").read()); D = LaneS3(S3); OUT = "s2work/ai_lane/musetest/"
URLS = ["https://www.meta.ai/", "https://www.meta.ai/muse", "https://muse.meta.com/", "https://www.meta.ai/?model=muse"]
res = {}
with sync_playwright() as p:
    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    cx = br.new_context(storage_state="/tmp/st.json", viewport={"width": 1280, "height": 900}, locale="en-US",
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36")
    pg = cx.new_page()
    for i, u in enumerate(URLS):
        try:
            pg.goto(u, timeout=60000); pg.wait_for_timeout(8000)
            t = pg.inner_text("body")[:6000]
            res[u] = {"final_url": pg.url, "muse_mentions": len(re.findall(r"muse", t, re.I)), "logged_out": bool(re.search(r"log in|sign up", t, re.I)), "text": t}
            D.put_object(Bucket=B, Key=OUT + f"shot{i}.png", Body=pg.screenshot(full_page=False))
        except Exception as e:
            res[u] = {"error": type(e).__name__}
        print("page", i, "done", flush=True)
    br.close()
D.put_object(Bucket=B, Key=OUT + "result.json", Body=json.dumps(res).encode(), ContentType="application/json")
print("pages", len(res))
