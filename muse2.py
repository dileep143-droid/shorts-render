# 21 Dec owner (auto mode off, explicit request): open Meta's Muse (muse.ai) from a US GitHub computer and log in with our idle Meta account 26's saved session ("Continue with Meta").
# Never types passwords or codes; stops at any password, code or human check. Screens go to Google Drive; the public log shows counts only.
import os, sys, json, re, boto3
from playwright.sync_api import sync_playwright
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto")
B = os.environ.get("R2_BUCKET", "eduorbex-media"); ACC = sys.argv[1]
open("/tmp/st.json", "wb").write(S3.get_object(Bucket=B, Key=f"s2work/meta_tunnel/session_{ACC}.json")["Body"].read())
exec(open("drive_s3.py", encoding="utf-8").read()); D = LaneS3(S3); OUT = "s2work/ai_lane/musetest2/"
log = []; n = [0]
def snap(pg, tag):
    i = n[0]; n[0] += 1
    try: t = pg.inner_text("body")[:3000]
    except Exception: t = ""
    log.append({"step": i, "tag": tag, "url": pg.url, "text": t})
    try: D.put_object(Bucket=B, Key=OUT + f"s{i:02d}.png", Body=pg.screenshot(full_page=False))
    except Exception: pass
    print("step", i, flush=True); return t
STOP = r"password|passcode|enter (the )?code|verification code|captcha|confirm you'?re human|are you a robot|security check"
BTN = [r"^\s*sign up\s*$", r"^\s*continue as", r"continue with meta", r"log in with meta", r"continue with facebook", r"continue with instagram",
       r"^\s*sign in\s*$", r"get started", r"^\s*continue\s*$", r"^\s*allow\s*$", r"^\s*accept\s*$", r"^\s*agree\s*$", r"^\s*next\s*$"]
with sync_playwright() as p:
    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    cx = br.new_context(storage_state="/tmp/st.json", viewport={"width": 1280, "height": 900}, locale="en-US",
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36")
    pg = cx.new_page(); state = "?"
    pg.goto("https://muse.ai/", timeout=60000); pg.wait_for_timeout(8000)
    for step in range(10):
        pg = cx.pages[-1]
        t = snap(pg, "page")
        if re.search(STOP, t, re.I) or pg.locator("input[type=password]").count():
            state = "STOPPED: needs password/code/human check - owner must do it"; break
        if pg.locator("textarea, [contenteditable=true]").count() and not re.search(r"log ?in|sign in|continue with", t, re.I):
            state = "IN"; break
        hit = None
        for pat in BTN:
            for role in ("button", "link"):
                loc = pg.get_by_role(role, name=re.compile(pat, re.I))
                if loc.count(): hit = loc.first; break
            if hit: break
        if not hit:   # 21 Dec: the Sign up button sits inside a Meta frame - look by visible text in every frame
            for fr in pg.frames:
                for word in ("Sign up", "Continue", "Allow", "Accept", "Agree", "Next", "Get started"):
                    loc = fr.get_by_text(word, exact=True)
                    if loc.count():
                        try:
                            if loc.first.is_visible(): hit = loc.first; break
                        except Exception: pass
                if hit: break
        if not hit: state = "NO BUTTON FOUND"; break
        try: hit.click(timeout=15000)
        except Exception: state = "CLICK FAILED"; break
        pg.wait_for_timeout(9000)
    if state == "IN":
        try:
            box = pg.locator("textarea, [contenteditable=true]").first; box.click()
            box.fill("Hi! In one short line: what can you do, and can you speak Telugu?")
            pg.keyboard.press("Enter"); pg.wait_for_timeout(45000); snap(pg, "answer")
        except Exception as e: log.append({"ask_error": type(e).__name__})
    br.close()
D.put_object(Bucket=B, Key=OUT + "result.json", Body=json.dumps({"state": state, "log": log}).encode(), ContentType="application/json")
print("finished steps", n[0])
