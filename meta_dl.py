# 19 Dec owner: download a Meta "artifact" audio file from one of our Meta chats into PRIVATE R2. Public log: counts only.
import os, sys, json, boto3
from playwright.sync_api import sync_playwright
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ.get("R2_BUCKET", "eduorbex-media")
J = json.loads(S3.get_object(Bucket=B, Key=sys.argv[1])["Body"].read())   # {session, chat, match, out}
open("/tmp/st.json", "wb").write(S3.get_object(Bucket=B, Key=J["session"])["Body"].read())
with sync_playwright() as p:
    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    ctx = br.new_context(storage_state="/tmp/st.json", accept_downloads=True, viewport={"width": 1280, "height": 900}, locale="en-IN")
    pg = ctx.new_page(); pg.set_default_timeout(90000)
    pg.goto(J["chat"], wait_until="domcontentloaded", timeout=120000); pg.wait_for_timeout(15000)
    btns = pg.locator("button", has_text=J["match"])
    n = btns.count(); print("matching file buttons:", n, flush=True)
    ok = 0
    if n:
        b = btns.nth(n - 1); b.scroll_into_view_if_needed()
        dl_btn = b.get_by_label("Download artifact")
        if dl_btn.count() == 0: dl_btn = pg.get_by_label("Download artifact").last
        with pg.expect_download(timeout=180000) as d: dl_btn.click()
        path = d.value.path(); data = open(path, "rb").read()
        S3.put_object(Bucket=B, Key=J["out"], Body=data, ContentType="audio/mpeg"); ok = len(data)
    print("saved bytes:", ok, flush=True)
    br.close()
sys.exit(0 if ok else 1)
