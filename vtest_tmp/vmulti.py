# test (owner 26 Dec): can one saved, signed-in phone run as several copies at the same time? Each copy reads other text. Results go only to private Drive files.
import os
HERE = os.path.dirname(os.path.abspath(__file__)); V = open(HERE + "/vlogin.py", encoding="utf-8").read()
exec(V[:V.index('PAGE = """')]); exec(V[V.index("def ui_():"):V.index("def login(")])
import html
NUM = os.environ["NUM"]; RES = dict(num=NUM, looks=[], parts=[]); fetch("vmulti_in.json", W + "in.json"); IN = json.load(open(W + "in.json", encoding="utf-8"))
def up(p, n): D.d.files().create(body={"name": n, "parents": [FOLDER]}, media_body=MediaFileUpload(p), fields="id").execute(num_retries=5)
def look(w):
    x = ui_(); t = [html.unescape(c) for c in re.findall(r'(?:text|content-desc)="([^"]+)"', x)]
    if any("isn't responding" in c for c in t): press(x, ["Wait"]); time.sleep(3); x = ui_(); t = [html.unescape(c) for c in re.findall(r'(?:text|content-desc)="([^"]+)"', x)]
    j = " ".join(t); s = "LOGIN SCREEN" if re.search(r"Log in or create|Get started with Meta AI|Password", j) else "SIGNED IN" if re.search(r"Ask Meta AI|Reply…", j) else "OTHER"
    RES["looks"].append([w, round(time.time()), s, t[:25]]); log("look", w, s); return s, x
for _ in range(6):
    s, x = look("start")
    if s != "OTHER": break
    time.sleep(8)
rd = W + "ready"; open(rd, "w").write(s); up(rd, f"vmulti_ready_{IN['tag']}_{NUM}")   # wait for the others, so that all run at the same time
t0 = time.time()
while time.time() - t0 < 420 and len(q1(f"name contains 'vmulti_ready_{IN['tag']}' and '{FOLDER}' in parents")) < 4: time.sleep(10)
log("copies ready", len(q1(f"name contains 'vmulti_ready_{IN['tag']}' and '{FOLDER}' in parents")))
nrm = lambda a: " ".join(a.replace("\u200c", "").replace("\u200b", "").split())
if s == "SIGNED IN":
    for n, T in enumerate(IN["parts"][NUM], 1):
        P = dict(n=n, start=time.time()); RES["parts"].append(P)
        try:
            x = ui_(); press(x, ["New chat"]); time.sleep(2); x = ui_(); b = boxes(x); adb("shell", "input", "tap", *mid(b[-1][1])); time.sleep(1.5)
            ST.setClipboard(pb.ClipData(text="Reply with exactly the text below, word for word. Do not add, remove or change anything.\n\n" + T), timeout=10); time.sleep(.8); adb("shell", "input", "keyevent", "279"); time.sleep(2)
            P["sent"] = press(ui_(), ["Send"]); same = False
            for _ in range(20):
                time.sleep(4); x = ui_(); c = [html.unescape(z) for z in re.findall(r'(?:text|content-desc)="([^"]*)"', x)]; same = same or any(nrm(z) == nrm(T) for z in c)
                if "Read aloud" in c: break
            P["same_text"] = same; P["reply"] = "Read aloud" in c
            if not P["reply"]: P["seen"] = c[-25:]; log("part", n, "no reply"); continue
            sec = int(len(T.split()) / 1.6) + 12; th = threading.Thread(target=rec, args=(sec,)); th.start(); time.sleep(1); x = ui_(); m = re.findall(r'content-desc="Read aloud"[^>]*bounds="([^"]+)"', x); P["rec_from"] = time.time(); adb("shell", "input", "tap", *mid(m[-1])); th.join(); P["rec_to"] = time.time()
            p = W + f"vm_{NUM}_{n}.wav"; open(p, "wb").write(REC["data"]); up(p, f"vmulti_{IN['tag']}_{NUM}_{n}.wav"); log("part", n, "recorded, same text", same, "MB", len(REC["data"]) >> 20)
        except Exception as e: P["error"] = type(e).__name__ + " " + str(e)[:150]; log("part", n, type(e).__name__)
time.sleep(20); look("end"); open(W + "res.json", "w").write(json.dumps(RES)); up(W + "res.json", f"vmulti_{IN['tag']}_{NUM}.json"); log("finished"); sh(A + "emu kill", 20)
