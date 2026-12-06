# Clip QA (built 6 Dec 2026, NOT yet run against Meta): extra automatic checks on one downloaded Meta clip, on top of
# clip_worker.check_clip (vertical / length / black / frozen).
#   python clip_qa.py check <clip.mp4> (--prompt "..." | --prompt-file f.txt) [--ref ref.jpg] [--sheet out.jpg]   -> JSON verdict
#   python clip_qa.py calibrate <folder> [<folder> ...] [--burn N]    clips with a prompt .txt beside them (gen/out_b3 style:
#                                                                      x_1.mp4 + x.txt); prints score spread + mismatched-prompt pass rate
# Checks (CPU only; open_clip ViT-B-32 + rapidocr-onnxruntime):
#   - unwanted text : OCR on 4 sampled frames; text-box area / frame area (low-confidence boxes kept: Meta's gibberish scores low)
#   - prompt match  : CLIP cosine between the 4 frames and the prompt's SUBJECT clause (camera / light / grade / "no text" boilerplate
#                     is stripped - CLIP reads only 77 tokens and "no text, no logos" pulls it TOWARDS text)
#   - reference     : CLIP cosine frames vs the reference picture - ADVISORY only (no calibration data yet), never a retake reason
# Verdict: {"verdict": "ok"|"retake", "reasons": [...], "advisory": [...], "scores": {...}}; contact sheet = 4 frames side by side (small JPG).
# Public-log safe: returns data only, prints nothing about prompts.
import json, os, re, sys, shutil, subprocess, math

def env_f(k, d): return float(os.environ.get(k, d))
# thresholds calibrated 6 Dec 2026 on 65 proven Meta clips (gen/out_b3 + gen/out_rs, prompt .txt beside each): own-prompt clip_mean
# min 0.223 / median 0.316, best frame min 0.244; other-prompt median 0.116 (14-18% of wrong-prompt pairs still pass at 0.19-0.20,
# mostly same-reel look-alikes). OCR: every text-free clip <= 1.5% in one frame; burnt captions 3.7%, small gibberish 2.1% in all frames.
CLIP_MIN      = env_f("QA_CLIP_MIN", 0.19)     # mean CLIP cosine (4 frames vs subject clause) below this -> retake: off-prompt
CLIP_FRAME_MIN = env_f("QA_CLIP_FRAME_MIN", 0.21)   # ...or the BEST frame below this
OCR_AREA_ANY  = env_f("QA_OCR_AREA_ANY", 0.030)  # text boxes cover >= 3.0 % of ANY one frame -> retake: text
OCR_AREA_TWO  = env_f("QA_OCR_AREA_TWO", 0.012)  # ...or >= 1.2 % in 2+ of the 4 frames
OCR_MIN_CHARS = int(env_f("QA_OCR_MIN_CHARS", 3))   # boxes with fewer readable characters are ignored (texture noise)
OCR_MIN_CONF  = env_f("QA_OCR_MIN_CONF", 0.35)   # boxes below this OCR confidence are ignored
REF_MIN       = env_f("QA_REF_MIN", 0.45)        # advisory only
N_FRAMES = 4; FW, FH = 432, 768                  # sampled frame size (9:16) for OCR + CLIP
SHEET_W = 180                                     # contact-sheet tile width (4 tiles -> 720 px wide)
# Meta writes a small fixed mark in a corner on some clips: boxes fully inside these zones (fractions of w/h) are ignored.
MASK_ZONES = [tuple(float(v) for v in z.split(",")) for z in os.environ.get("QA_OCR_MASK", "").split(";") if z.strip()]   # "x0,y0,x1,y1;..."

def tool(name):
    e = os.environ.get(name.upper())
    if e: return e
    w = shutil.which(name)
    if w: return w
    lap = r"C:\ffmpeg-master-latest-win64-gpl-shared\bin\%s.exe" % name   # owner laptop
    if os.path.exists(lap): return lap
    raise RuntimeError(name + " not found")

# ---------------- prompt -> subject clause ----------------
LEAD = re.compile(r"(?i)^\s*create an? [\d.]+-second video clip \(duration: [\d.]+ seconds only\)[.,:]?\s*")
BOILER = re.compile(r"(?i)^\s*(9\s*:\s*16|vertical|ultra[- ]realistic|cinematic|photorealistic|film still|shot on|arri|anamorphic|lens\b|"
                    r"camera\b|camera move|one move|locked[- ]off|static camera|handheld|slow (push|pull)|(fast |slow )?push[- ]in|pull[- ]back|"
                    r"crane (up|down)|tracking( shot)?|dolly|rack focus|orbit|drone|"
                    r"(soft |warm |cool |golden |harsh |motivated )?(light|lighting)\b|noon sun|overcast|golden hour|blue hour|firelight|oil lamp|"
                    r"tube ?light|neon|moonlight|grade\b|colou?r grade|teal|muted|desaturated|warm grade|mood\b|calm\b|uncluttered|"
                    r"upper third|no (text|numbers|logos?|brands?|watermarks?|distorted|subtitles|captions)|documentary look|"
                    r"\d+ ?fps|8k|4k|hdr|shallow depth|depth of field|bokeh|film grain)", re.I)
SIZE = re.compile(r"(?i)^\s*(an? )?(extreme close[- ]up|close[- ]up|macro|medium( shot)?|wide( shot)?|aerial( shot)?|top[- ]down|"
                  r"establishing shot)\s*(shot)?\s*(of|:|,)?\s*")
SHORT_TECH = re.compile(r"(?i)\b(dolly|push(es)?[- ]in|pull[- ]back|crane|tracking|track(s)?|orbit(s)?|pan(s)?|tilt(s)?|zoom|grade|graded|"
                        r"light|lighting|lit|mood|tone|palette|camera|lens|focus|frame rate|fps|handheld|locked)\b")
def subject_clause(prompt, max_words=45):
    """The prompt minus the standard lead / camera / light / grade / negative boilerplate (CLIP_RULES_v2 section 4 order)."""
    p = LEAD.sub("", (prompt or "").strip())
    p = re.sub(r"(?i)\bno (text|numbers|logos?|brands?|watermarks?|subtitles|captions)\b[^.]*", " ", p)
    segs = [s.strip() for s in re.split(r"(?<=[.;])\s+|,\s+", p) if s.strip()]
    keep = []
    for s in segs:
        if BOILER.match(s) or re.match(r"(?i)no\b", s): continue
        if len(s.split()) <= 6 and SHORT_TECH.search(s): continue   # "slow dolly forward", "warm sepia grade"
        s = SIZE.sub("", s).strip(" .,;:")
        if len(s) >= 3: keep.append(s)
    out = ", ".join(keep) or p
    return " ".join(out.split()[:max_words])

# ---------------- frames ----------------
def duration(path):
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    try: return float(json.loads(r.stdout or "{}")["format"]["duration"])
    except Exception: return 0.0
def sample_frames(path, n=N_FRAMES):
    """n RGB frames (PIL) at 12.5 / 37.5 / 62.5 / 87.5 % of the clip, letter-boxed to FW x FH."""
    from PIL import Image
    d = duration(path) or 4.0; out = []
    for i in range(n):
        t = d * (i + 0.5) / n
        r = subprocess.run([tool("ffmpeg"), "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                            "-vf", f"scale={FW}:{FH}:force_original_aspect_ratio=decrease,pad={FW}:{FH}:(ow-iw)/2:(oh-ih)/2",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        if len(r.stdout) >= FW * FH * 3: out.append(Image.frombytes("RGB", (FW, FH), r.stdout[:FW * FH * 3]))
    return out
def contact_sheet(frames, path=None, tile_w=SHEET_W):
    from PIL import Image
    if not frames: return None
    th = round(tile_w * frames[0].height / frames[0].width)
    sheet = Image.new("RGB", (tile_w * len(frames) + 2 * (len(frames) - 1), th), (20, 20, 20))
    for i, f in enumerate(frames): sheet.paste(f.resize((tile_w, th)), (i * (tile_w + 2), 0))
    if path: sheet.save(path, "JPEG", quality=80)
    import io; b = io.BytesIO(); sheet.save(b, "JPEG", quality=80); return b.getvalue()

# ---------------- models (lazy singletons) ----------------
_M = {}
def clip_model():
    if "clip" not in _M:
        import torch, open_clip
        torch.set_num_threads(max(1, min(4, os.cpu_count() or 2)))
        m, _, pre = open_clip.create_model_and_transforms("ViT-B-32", pretrained=os.environ.get("QA_CLIP_TAG", "laion2b_s34b_b79k"))
        m.eval(); _M["clip"] = (m, pre, open_clip.get_tokenizer("ViT-B-32"))
    return _M["clip"]
def embed_images(imgs):
    import torch
    m, pre, _ = clip_model()
    with torch.no_grad():
        x = torch.stack([pre(i.convert("RGB")) for i in imgs]); e = m.encode_image(x)
    return e / e.norm(dim=-1, keepdim=True)
def embed_texts(texts):
    import torch
    m, _, tok = clip_model()
    with torch.no_grad(): e = m.encode_text(tok(texts))
    return e / e.norm(dim=-1, keepdim=True)
def ocr_engine():
    if "ocr" not in _M:
        from rapidocr_onnxruntime import RapidOCR
        _M["ocr"] = RapidOCR()
    return _M["ocr"]

# ---------------- checks ----------------
def _poly_area(b):
    return 0.5 * abs(sum(b[i][0] * b[(i + 1) % len(b)][1] - b[(i + 1) % len(b)][0] * b[i][1] for i in range(len(b))))
def _masked(b, w, h):
    xs = [p[0] / w for p in b]; ys = [p[1] / h for p in b]
    return any(min(xs) >= z[0] and max(xs) <= z[2] and min(ys) >= z[1] and max(ys) <= z[3] for z in MASK_ZONES)
def text_scores(frames):
    """-> per-frame text-box area fraction (boxes with >= OCR_MIN_CHARS letters/digits and conf >= OCR_MIN_CONF)."""
    import numpy as np
    eng = ocr_engine(); fr = []; nbox = []
    for f in frames:
        res, _ = eng(np.array(f)[:, :, ::-1].copy())   # RapidOCR takes BGR like cv2
        a = 0.0; n = 0
        for box, txt, conf in res or []:
            if sum(ch.isalnum() for ch in str(txt)) < OCR_MIN_CHARS or float(conf) < OCR_MIN_CONF: continue
            if MASK_ZONES and _masked(box, f.width, f.height): continue
            a += _poly_area(box); n += 1
        fr.append(min(1.0, a / (f.width * f.height))); nbox.append(n)
    return fr, nbox
def qa_clip(path, prompt, ref_path=None, sheet_path=None, frames=None):
    """-> dict verdict. sheet bytes in out['_sheet'] (pop it before json.dumps)."""
    frames = frames if frames is not None else sample_frames(path)
    out = {"verdict": "ok", "reasons": [], "advisory": [], "scores": {}}
    if len(frames) < 2:
        out.update(verdict="retake", reasons=["qa: could not sample frames"]); return out
    sc = out["scores"]
    try:
        area, nbox = text_scores(frames)
        sc.update(text_area=[round(x, 4) for x in area], text_boxes=nbox)
        if max(area) >= OCR_AREA_ANY or sum(1 for x in area if x >= OCR_AREA_TWO) >= 2:
            out["reasons"].append(f"retake: on-screen text (max {max(area) * 100:.1f}% of frame)")
    except Exception as e: out["advisory"].append("ocr unavailable " + type(e).__name__)
    try:
        ie = embed_images(frames); subj = subject_clause(prompt)
        te = embed_texts([subj])
        sims = (ie @ te.T).squeeze(1).tolist()
        sc.update(clip=[round(x, 4) for x in sims], clip_mean=round(sum(sims) / len(sims), 4), clip_max=round(max(sims), 4))
        if sc["clip_mean"] < CLIP_MIN or sc["clip_max"] < CLIP_FRAME_MIN:
            out["reasons"].append(f"retake: off-prompt (clip {sc['clip_mean']:.3f} < {CLIP_MIN})")
        if ref_path and os.path.exists(ref_path):
            from PIL import Image
            re_ = embed_images([Image.open(ref_path)])
            rs = (ie @ re_.T).squeeze(1).tolist(); sc["ref_max"] = round(max(rs), 4); sc["ref_mean"] = round(sum(rs) / len(rs), 4)
            if sc["ref_max"] < REF_MIN: out["advisory"].append(f"looks unlike the reference ({sc['ref_max']:.2f} < {REF_MIN})")
    except Exception as e: out["advisory"].append("clip model unavailable " + type(e).__name__)
    out["_sheet"] = contact_sheet(frames, sheet_path)
    if out["reasons"]: out["verdict"] = "retake"
    return out

# ---------------- calibration (laptop) ----------------
def _pairs(folders):
    for d in folders:
        for f in sorted(os.listdir(d)):
            m = re.match(r"(.+)_\d+\.mp4$", f)
            if m and os.path.exists(os.path.join(d, m.group(1) + ".txt")):
                yield os.path.join(d, f), open(os.path.join(d, m.group(1) + ".txt"), encoding="utf-8").read()
def burn_text(src, dst, mode):
    """Synthetic bad clip: 'title' = big readable caption, 'garble' = small gibberish lines like Meta's."""
    font = "C\\:/Windows/Fonts/arial.ttf" if os.name == "nt" else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if mode == "title": vf = f"drawtext=fontfile='{font}':text='ANCIENT KINGDOM':fontsize=h/18:fontcolor=white:x=(w-tw)/2:y=h*0.15:borderw=3"
    else: vf = ",".join(f"drawtext=fontfile='{font}':text='{t}':fontsize=h/40:fontcolor=white@0.9:x=w*0.1:y=h*{y}"
                        for t, y in (("Thw Mevtra Kinrom 1N", 0.70), ("SAPHOR OF TVE RIKH", 0.74)))
    subprocess.run([tool("ffmpeg"), "-y", "-v", "error", "-i", src, "-vf", vf, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", dst],
                   check=True, timeout=300, stdin=subprocess.DEVNULL)
def calibrate(folders, burn=0, sheets=None):
    import torch
    rows = []; embs = []; texts = []
    for p, prompt in _pairs(folders):
        fr = sample_frames(p); r = qa_clip(p, prompt, frames=fr, sheet_path=os.path.join(sheets, os.path.basename(p)[:-4] + "_sheet.jpg") if sheets else None)
        r.pop("_sheet", None); rows.append((p, r)); embs.append(embed_images(fr)); texts.append(subject_clause(prompt))
        print(f"{os.path.basename(p):22s} {r['verdict']:6s} clip {r['scores'].get('clip_mean')} max {r['scores'].get('clip_max')} "
              f"text {r['scores'].get('text_area')} {r['reasons']}", flush=True)
    te = embed_texts(texts); means = torch.stack([(e @ te.T).mean(0) for e in embs])   # [clip i, prompt j]
    own = means.diag(); n = len(own)
    off = [means[i, j].item() for i in range(n) for j in range(n) if i != j]
    print(f"\nclips {n}  pass {sum(1 for _, r in rows if r['verdict'] == 'ok')}")
    print(f"own-prompt clip_mean: min {own.min():.4f}  p5 {own.sort().values[max(0, int(n * .05))]:.4f}  median {own.median():.4f}")
    print(f"other-prompt clip_mean: median {sorted(off)[len(off) // 2]:.4f}  max {max(off):.4f}")
    for t in (0.15, 0.16, 0.17, 0.18, 0.19, 0.20):
        print(f"  threshold {t:.2f}: own pass {sum(1 for x in own if x >= t)}/{n}   wrong-prompt pass {sum(1 for x in off if x >= t) / len(off) * 100:.1f}%")
    rank = sum(1 for i in range(n) if means[i].argmax().item() == i)
    print(f"own prompt is the best match among all prompts for {rank}/{n} clips")
    if burn:
        tmpd = os.environ.get("QA_TMP", ".")
        for k, (p, prompt) in enumerate(list(_pairs(folders))[:burn]):
            for mode in ("title", "garble"):
                dst = os.path.join(tmpd, f"burn_{mode}_{k}.mp4"); burn_text(p, dst, mode)
                r = qa_clip(dst, prompt, sheet_path=os.path.join(sheets, f"burn_{mode}_{k}_sheet.jpg") if sheets else None); r.pop("_sheet", None)
                print(f"BURN {mode:6s} {os.path.basename(p):20s} -> {r['verdict']} text {r['scores'].get('text_area')}")
                os.remove(dst)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check"); c.add_argument("clip"); c.add_argument("--prompt"); c.add_argument("--prompt-file"); c.add_argument("--ref"); c.add_argument("--sheet")
    k = sp.add_parser("calibrate"); k.add_argument("folders", nargs="+"); k.add_argument("--burn", type=int, default=0); k.add_argument("--sheets")
    a = ap.parse_args()
    if a.cmd == "check":
        pr = a.prompt if a.prompt is not None else open(a.prompt_file, encoding="utf-8").read()
        r = qa_clip(a.clip, pr, a.ref, a.sheet); r.pop("_sheet", None); print(json.dumps(r, indent=1))
        sys.exit(0 if r["verdict"] == "ok" else 2)
    else:
        if a.sheets: os.makedirs(a.sheets, exist_ok=True)
        calibrate(a.folders, a.burn, a.sheets)
