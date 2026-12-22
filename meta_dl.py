# 19 Dec owner: download a Meta "artifact" audio file from one of our Meta chats into PRIVATE R2. Public log: counts only.

import os, sys, json, boto3

from playwright.sync_api import sync_playwright

S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],

                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")

B = os.environ.get("R2_BUCKET", "eduorbex-media")
if os.environ.get("DRIVE_LANE") and sys.argv[1].startswith("s2work/ai_lane/"):   # 21 Dec owner: job + audio on Google Drive, not R2 (cost)
    exec(open("drive_s3.py", encoding="utf-8").read()); S3 = LaneS3(S3)

J = json.loads(S3.get_object(Bucket=B, Key=sys.argv[1])["Body"].read())   # {session, chat, match, out}

if "list" in J:   # 22 Dec: batch - one browser, many files. {list:[{session,chat,out}]}
    good = 0
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        for ses in dict.fromkeys(x["session"] for x in J["list"]):
            open("/tmp/st.json", "wb").write(S3.get_object(Bucket=B, Key=ses)["Body"].read())
            ctx = br.new_context(storage_state="/tmp/st.json", accept_downloads=True, viewport={"width": 1280, "height": 900}, locale="en-IN")
            for x in [y for y in J["list"] if y["session"] == ses]:
                pg = ctx.new_page()
                try:
                    pg.set_default_timeout(60000); pg.goto(x["chat"], wait_until="domcontentloaded", timeout=90000)
                    b = pg.get_by_label("Download artifact"); b.first.wait_for(state="attached", timeout=45000)
                    for _ in range(3): pg.mouse.wheel(0, 20000); pg.wait_for_timeout(1500)
                    b = b.nth(b.count() - 1); b.scroll_into_view_if_needed()
                    with pg.expect_download(timeout=90000) as d: b.click()
                    S3.put_object(Bucket=B, Key=x["out"], Body=open(d.value.path(), "rb").read()); good += 1
                except Exception as e: print("miss", type(e).__name__, flush=True)
                pg.close()
            ctx.close()
        br.close()
    if J.get("done"): S3.put_object(Bucket=B, Key=J["done"], Body=str(good).encode())
    print("batch saved", good, "of", len(J["list"]), flush=True); sys.exit(0)

open("/tmp/st.json", "wb").write(S3.get_object(Bucket=B, Key=J["session"])["Body"].read())

with sync_playwright() as p:

    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])

    ctx = br.new_context(storage_state="/tmp/st.json", accept_downloads=True, viewport={"width": 1280, "height": 900}, locale="en-IN", user_agent=J.get("ua") or None)

    pg = ctx.new_page(); pg.set_default_timeout(90000)

    pg.goto(J["chat"], wait_until="domcontentloaded", timeout=120000); pg.wait_for_timeout(15000)

    import re

    for _ in range(6):   # long chats load lazily: scroll to the end

        pg.mouse.wheel(0, 20000); pg.wait_for_timeout(2500)

    dls = pg.get_by_label("Download artifact"); n = dls.count(); print("download buttons:", n, flush=True)

    rx = re.compile(J["match"].replace("_", "(_|_x5f_)"))

    cards = pg.locator("button", has_text=rx); print("matching file cards:", cards.count(), flush=True)

    ok = 0

    if n:

        for k in range(min(int(J.get("last", 1)), n)):

            b = dls.nth(n - 1 - k); b.scroll_into_view_if_needed()

            with pg.expect_download(timeout=180000) as d: b.click()

            data = open(d.value.path(), "rb").read(); key = J["out"] + ("" if k == 0 else f".{k}")

            S3.put_object(Bucket=B, Key=key, Body=data); ok += len(data); print("file", k, "bytes", len(data), flush=True)

    else:

        S3.put_object(Bucket=B, Key=J["out"] + ".debug.png", Body=pg.screenshot(full_page=False))

    print("saved bytes:", ok, flush=True)

    br.close()

sys.exit(0 if ok else 1)

