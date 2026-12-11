#!/usr/bin/env python3
"""WIBWUB Affiliate Dashboard — คำขอสินค้า tab updater (SAMP_V2).
Reads the Google Sheet "Top 30 Affiliate" > tab "ขอสินค้า" exported as CSV and rewrites, in WIBWUB_Affiliate_Dashboard.html:
  SAMPLE_MONTHS[*].funnel  (req, appr, shipped=appr, posted, clips, waiting)  — every month, from the sheet (perf.* = TikTok Insights, untouched)
  SAMPLE_LAST7D            (rolling 7 days ending today, Bangkok)
  SAMPLE_PRODUCTS / SAMPLE_PRODUCTS_LAST7D  (per product from col "สินค้าที่ Creator ขอ" — never "สินค้าที่ให้")
  SAMPLE_POSTWAIT          (approved requests still waiting for a post, from col "การลงโพสต์")
                           รวมเป็นจำนวนต่อ (วัน, สินค้า, วันส่ง, สถานะ) — **ไม่มีชื่อครีเอเตอร์**
usage: python3 samp_update.py <csv> [--dry] [--no-commit]     exit 10 = no change
"""
import csv, json, re, sys, subprocess, datetime as dt
from pathlib import Path
from collections import OrderedDict
ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "WIBWUB_Affiliate_Dashboard.html"
BKK = dt.timezone(dt.timedelta(hours=7))
TH = ["ม.ค.","ก.พ.","มี.ค.","เม.ย.","พ.ค.","มิ.ย.","ก.ค.","ส.ค.","ก.ย.","ต.ค.","พ.ย.","ธ.ค."]
POST_FROM = "2026-06"   # คอลัมน์ "การลงโพสต์" เริ่มกรอกจริง มิ.ย. 69
# ── จำนวนคลิป ────────────────────────────────────────────────────────────────
# 19–27 ต.ค. 69 ทีมเปลี่ยนคอลัมน์ "การลงโพสต์" เป็น dropdown ค่าเดิม "โพสต์แล้ว N คลิป"
# ถูกเขียนทับด้วย "ดำเนินการแล้ว" ทั้งคอลัมน์ -> จำนวนคลิปหายจากชีตถาวร
# export ล่าสุดที่ยังมีตัวเลขคือไฟล์ข้างล่าง (19 ต.ค. · 378 แถวที่มีคลิป · รวม 495 คลิป)
# ใช้เป็นแหล่งย้อนหลังอย่างเดียว ห้ามเดาค่าให้แถวที่จับคู่ไม่ได้ และห้ามเติม 0
CLIP_SRC = ROOT / "Data Affiliate" / "ขอสินค้า" / "wibwub_samp_req_1792377363335.csv"
# ถ้าชีตเพิ่มคอลัมน์นับคลิปกลับมาในอนาคต ให้ใช้คอลัมน์นั้นก่อนไฟล์ย้อนหลังเสมอ
CLIP_COL = "จำนวนคลิป"

# ── เขตในหน้า Affiliate ที่ "สคริปต์นี้" เป็นเจ้าของ ──────────────────────────
# ใช้ตอน commit เฉพาะ hunk ของตัวเอง เมื่อไฟล์มีงานของคนอื่นค้างอยู่ด้วย
# (ดูเหตุผลทั้งหมดใน scripts/ops/commit_own_hunks.py — ทางตัน samp ↔ affiliate)
# ⛔ ถ้าเพิ่ม/ลบ const ที่สคริปต์นี้เขียน ต้องแก้รายการนี้ให้ตรงด้วย ไม่งั้นการแก้นั้น
#    จะถูกจัดเป็น "ของคนอื่น" แล้วค้างไม่ได้ commit เงียบ ๆ แบบเดิมอีก
# SAMPLE_MONTHS พิเศษ: บรรทัดเดียวมี funnel (ของเรา) กับ perf (ของ affiliate_update)
#    จึงบอกไว้ด้วย 'only' ว่าของเราคือส่วนไหน ตัวตรวจจะพิสูจน์ว่า perf ไม่ได้เปลี่ยน
SAMP_REGIONS = [
    {'re': r"const SAMPLE_MONTHS = \[\n.*?\n\];", 'need': r"funnel:",
     'only': r"funnel:\{[^}]*\}"},
    {'re': r"const SAMPLE_LAST7D = \{.*?\n\};"},
    {'re': r"const SAMPLE_PRODUCTS = \{\n.*?\n\};"},
    {'re': r"const SAMPLE_PRODUCTS_LAST7D = \{.*?\};"},
    {'re': r"const SAMPLE_POSTWAIT = \[\n.*?\n?\];"},
    {'re': r"const SAMPLE_DATA_ASOF = '[^']*';"},
    {'re': r"const SAMPLE_CLIPS_ASOF = '[^']*';"},
]
sys.path.insert(0, str(ROOT / "scripts" / "ops"))
from commit_own_hunks import commit_own_hunks        # noqa: E402
GITW = [sys.executable, str(ROOT / "scripts" / "gitw.py")]

def die(m, code=1): print(json.dumps({"status": "ERROR", "error": m}, ensure_ascii=False)); sys.exit(code)
def pdate(v):
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", v or "")
    if not m: return None
    y = int(m[3]); y -= 543 if y > 2400 else 0
    try: return dt.date(y, int(m[2]), int(m[1]))
    except ValueError: return None

def clip_backfill():
    """{(วันที่, ครีเอเตอร์): จำนวนคลิป} จาก export 19 ต.ค. + วันสุดท้ายที่แหล่งนี้ครอบคลุม

    คีย์หลักคือ Date+Creator (ตรวจแล้ว 378/378 แถวไม่ซ้ำและไม่กำกวม)
    เก็บ ask ไว้เป็นคีย์สำรองเผื่อ export รอบหลังมีครีเอเตอร์ยื่นซ้ำวันเดียวกัน
    """
    if not CLIP_SRC.exists():
        return {}, {}, None
    rows = list(csv.reader(open(CLIP_SRC, encoding="utf-8-sig")))
    hdr = [h.strip() for h in rows[0]]
    try:
        iD, iC, iA, iP = hdr.index("Date"), hdr.index("Creator"), hdr.index("สินค้าที่ Creator ขอ"), hdr.index("การลงโพสต์")
    except ValueError:
        die(f"ไฟล์แหล่งจำนวนคลิป {CLIP_SRC.name} ไม่มีคอลัมน์ที่ต้องใช้")
    by2, by3, last = {}, {}, None
    for r in rows[1:]:
        if len(r) <= max(iD, iC, iA, iP): continue
        d = pdate(r[iD])
        if not d: continue
        last = d if last is None or d > last else last
        n = sum(int(x) for x in re.findall(r"โพสต์แล้ว\s*(\d+)", r[iP] or ""))
        if not n: continue
        by2[(d, r[iC].strip())] = n
        by3[(d, r[iC].strip(), r[iA].strip())] = n
    return by2, by3, last


def load(path):
    rows = list(csv.reader(open(path, encoding="utf-8-sig")))
    hdr = [h.strip() for h in rows[0]]
    # ── หา index จาก "ชื่อหัวคอลัมน์" ไม่ใช่ตำแหน่งตายตัว ──────────────────────
    # 11 ธ.ค. 69: ทีมย้าย Creator จากคอลัมน์ B ไปอยู่หลัง Status (คอลัมน์ F) ทำให้
    # ด่าน index ตายตัวเด้ง "expected 'Creator' in column 2, got url" แล้วรอบล้ม
    # 10 ธ.ค. 22:20 และ 11 ธ.ค. 11:19 · ก่อนหน้านั้น 5 ธ.ค. ทีมก็ลบคำว่า "Date"
    # ออกจาก A1 มาแล้ว (คนละเคส) — เลิกผูกกับตำแหน่ง ทีมสลับคอลัมน์ได้อิสระ
    # แต่ยัง die เหมือนเดิมถ้าหาหัวไหนไม่เจอ: ห้ามเดาคอลัมน์ ตัวเลขจะเพี้ยนเงียบ ๆ
    def col(name, pre=False):
        for i, h in enumerate(hdr):
            if h.startswith(name) if pre else h == name:
                return i
        die(f"sheet columns changed: ไม่พบหัวคอลัมน์ '{name}' — หัวที่เจอคือ {hdr}")
    iCre, iUrl = col("Creator"), col("url")
    iAsk, iGive = col("สินค้าที่ Creator ขอ"), col("สินค้าที่ให้")
    iSt, iPost = col("Status"), col("การลงโพสต์")
    iShip = col("Last Contact", pre=True)   # หัวจริงมีบรรทัดที่ 2 ต่อท้าย ("\nวันส่งสินค้าให้")
    # Date ยังเป็นคอลัมน์ A เสมอ แม้ A1 จะว่าง (5 ธ.ค. 69) — ยืนยันด้วยข้อมูลข้างล่าง
    if sum(1 for r in rows[1:21] if r and pdate(r[0])) < 5:
        die(f"คอลัมน์ A ไม่ใช่วันที่ (หัว A1 = '{hdr[0] if hdr else None}') — ชีตเปลี่ยนโครงสร้าง")
    if hdr and hdr[0] != "Date":
        print(f"เตือน: ช่อง A1 ของชีตไม่ใช่ 'Date' (เป็น '{hdr[0]}') — คอลัมน์ A ยังเป็นวันที่ จึงอ่านต่อ", file=sys.stderr)
    iClip = hdr.index(CLIP_COL) if CLIP_COL in hdr else None
    pad = max(12, *(i + 1 for i in (iCre, iUrl, iAsk, iGive, iSt, iPost, iShip, iClip or 0)))
    by2, by3, clip_last = clip_backfill()
    out = []
    for r in rows[1:]:
        r = r + [""] * (pad - len(r)); d = pdate(r[0])
        if not d: continue
        c, ask = r[iCre].strip(), r[iAsk].strip()
        # ลำดับแหล่งจำนวนคลิป: คอลัมน์ในชีต -> ไฟล์ย้อนหลัง 19 ต.ค. -> ไม่รู้ (None)
        # None แปลว่า "ไม่มีข้อมูล" ไม่ใช่ "ศูนย์คลิป" ห้ามแปลงเป็น 0 ที่ไหนทั้งสิ้น
        clip = None
        if iClip is not None and str(r[iClip]).strip().isdigit():
            clip = int(str(r[iClip]).strip())
        elif (d, c, ask) in by3:
            clip = by3[(d, c, ask)]
        elif (d, c) in by2:
            clip = by2[(d, c)]
        elif clip_last is not None and d <= clip_last:
            clip = 0        # อยู่ในช่วงที่แหล่งครอบคลุม แต่แถวนั้นไม่มีคลิป = 0 จริง
        out.append({"d": d, "c": c, "u": r[iUrl].strip(), "ask": ask, "give": r[iGive].strip(), "st": r[iSt].strip(),
                    "post": r[iPost].strip(), "ship": pdate(r[iShip]), "clip": clip})
    globals()["CLIP_LAST"] = clip_last
    globals()["CLIP_FROM_SHEET"] = iClip is not None
    if len(out) < 500: die(f"only {len(out)} dated rows — export looks incomplete")
    return out

def post_kind(p):
    # ชีตใช้ dropdown ตั้งแต่ 19-27 ต.ค. 69: ดำเนินการแล้ว / ยังไม่โพสต์ / เลยกำหนด
    # คำเก่า ("โพสต์แล้ว N คลิป" / "ไลฟ์") คงไว้เพื่ออ่าน export เก่าได้เหมือนเดิม
    # ⚠️ "เลยกำหนด" ต้องไม่ตกไปอยู่ posted — เป็นงานที่ยังไม่โพสต์และเลยกำหนดแล้ว
    if "ดำเนินการแล้ว" in p or re.search(r"โพสต์แล้ว\s*\d*", p) or "ไลฟ์" in p: return "posted"
    if "ยังไม่" in p or "ไม่โพสต์" in p or "เลยกำหนด" in p: return "waiting"
    return ""

def funnel(rs, mkey=None):
    req = len(rs); appr = sum(r["st"] == "Approve" for r in rs)
    has = any(r["post"] for r in rs) or (mkey is not None and mkey >= POST_FROM)
    if not has: return OrderedDict(req=req, appr=appr, shipped=appr, posted=None, clips=None, waiting=None, sale=0)
    # clips: บวกเฉพาะแถวที่ "รู้จำนวนจริง" · ไม่มีสักแถว = None (หน้าเว็บขึ้นว่าไม่มีข้อมูล)
    known = [r["clip"] for r in rs if r.get("clip") is not None]
    # waiting = "อนุมัติแล้วแต่ยังไม่โพสต์" จึงต้องนับเฉพาะแถวที่ Status = Approve
    # เดิมนับทุกแถวของเดือน ทำให้คำขอที่ถูกปฏิเสธแต่ช่อง "การลงโพสต์" ยังค้างเป็น
    # "ยังไม่โพสต์" หลุดเข้ามาด้วย (29 ต.ค. 69: ต.ค. ได้ 228 ทั้งที่ของจริง 208+18 = 226)
    appr_rows = [r for r in rs if r["st"] == "Approve"]
    return OrderedDict(req=req, appr=appr, shipped=appr, posted=sum(post_kind(r["post"]) == "posted" for r in rs),
                       clips=sum(known) if known else None,
                       waiting=sum(post_kind(r["post"]) == "waiting" for r in appr_rows), sale=0)

def products(rs):
    items = OrderedDict(); un = dict(c=0, appr=0, rej=0, other=0)
    def bump(o, st):
        o["c"] += 1; o["appr" if st == "Approve" else "rej" if st == "Reject" else "other"] += 1
    for r in rs:
        names = [x.strip() for x in re.split(r"[,\n]", r["ask"]) if x.strip() and x.strip() != "-"]
        if not names: bump(un, r["st"]); continue
        for n in dict.fromkeys(names): bump(items.setdefault(n, dict(c=0, appr=0, rej=0, other=0)), r["st"])
    lst = sorted(items.items(), key=lambda kv: -kv[1]["c"])
    return {"total": len(rs), "unspecified": un, "items": [dict(n=n, **v) for n, v in lst]}

def js(o): return json.dumps(o, ensure_ascii=False, separators=(",", ":"))
def jsobj(o):   # {total:..} style keys like the hand-written file
    return re.sub(r'"([A-Za-z_][A-Za-z0-9_]*)":', r"\1:", js(o))

def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a: die("usage: samp_update.py <csv>")
    src = a[0]
    if src == "auto":   # newest wibwub_samp_req_*.csv downloaded by Chrome in the last 30 min
        import time, os
        cands = [p for d in (Path.home() / "mnt/Downloads", Path.home() / "Downloads", ROOT / "Data Affiliate/ขอสินค้า") if d.exists()
                 for p in d.glob("wibwub_samp_req_*.csv")]
        cands = [p for p in cands if time.time() - p.stat().st_mtime < 1800]
        if not cands: die("no fresh wibwub_samp_req_*.csv in Downloads (download step failed?)")
        src = str(max(cands, key=lambda p: p.stat().st_mtime))
    R = load(src); today = dt.datetime.now(BKK).date()
    t = PAGE.read_text(encoding="utf-8"); t0 = t
    months = OrderedDict()
    for r in sorted(R, key=lambda r: r["d"]): months.setdefault(r["d"].strftime("%Y-%m"), []).append(r)
    # ---- SAMPLE_MONTHS funnel per month
    m = re.search(r"const SAMPLE_MONTHS = \[\n(.*?)\n\];", t, re.S)
    if not m: die("SAMPLE_MONTHS not found")
    lines = m.group(1).split("\n"); have = {}
    for i, l in enumerate(lines):
        k = re.search(r"\{key:'(\d{4}-\d{2})'", l)
        if k: have[k.group(1)] = i
    changed_past = []
    for mk, rs in months.items():
        f = funnel(rs, mk); fj = "funnel:" + jsobj(f)
        last = (dt.date(int(mk[:4]) + (mk[5:] == "12"), int(mk[5:]) % 12 + 1, 1) - dt.timedelta(days=1))
        cur = mk == today.strftime("%Y-%m")
        if mk in have:
            i = have[mk]; old = re.search(r"funnel:\{[^}]*\}", lines[i]).group(0)
            if old != fj:
                o = re.search(r"req:(\d+)", old); 
                if not cur and o and int(o.group(1)) != f["req"]: changed_past.append(f"{mk}: คำขอ {o.group(1)} → {f['req']}")
                lines[i] = lines[i].replace(old, fj)
            if cur:
                d2 = min(today, last).day
                lines[i] = re.sub(r"label:'[^']*'", f"label:'{TH[int(mk[5:])-1]} {int(mk[:4])+543} (1-{d2})'", lines[i])
                lines[i] = re.sub(r"range:'[^']*'", f"range:'01/{mk[5:]}/{mk[:4]} - {d2:02d}/{mk[5:]}/{mk[:4]}'", lines[i])
                lines[i] = re.sub(r"partial:(true|false)", "partial:true", lines[i])
            elif "partial:true" in lines[i] and today > last:   # month just closed
                lines[i] = re.sub(r"label:'[^']*'", f"label:'{TH[int(mk[5:])-1]} {int(mk[:4])+543}'", lines[i]).replace("partial:true", "partial:false")
                lines[i] = re.sub(r"range:'[^']*'", f"range:'01/{mk[5:]}/{mk[:4]} - {last.day:02d}/{mk[5:]}/{mk[:4]}'", lines[i])
        else:
            d2 = min(today, last).day
            lines.append(f"  {{key:'{mk}', label:'{TH[int(mk[5:])-1]} {int(mk[:4])+543} (1-{d2})', short:'{TH[int(mk[5:])-1]}', partial:true, "
                         f"range:'01/{mk[5:]}/{mk[:4]} - {d2:02d}/{mk[5:]}/{mk[:4]}', {fj}, perf:{{shipped:0,gmv:0,cogs:0,content:0,roi:0}}, noPerfData:true}},")
    t = t[:m.start(1)] + "\n".join(lines) + t[m.end(1):]
    # ---- rolling 7 days (today - 6 .. today)
    w0 = today - dt.timedelta(days=6); r7 = [r for r in R if w0 <= r["d"] <= today]
    win = f"{w0:%d/%m/%Y} - {today:%d/%m/%Y}"
    l7 = ("const SAMPLE_LAST7D = {\n  key:'last7d', label:'7 วันล่าสุด', short:'7 วันล่าสุด', partial:true, rolling:true,\n"
          f"  range:'{win}',\n  funnel:{jsobj(funnel(r7, today.strftime('%Y-%m')))},\n  perf:{{shipped:0, gmv:0, cogs:0, content:0, roi:0}}, noPerfData:true\n}};")
    t, n = re.subn(r"const SAMPLE_LAST7D = \{.*?\n\};", lambda _: l7, t, count=1, flags=re.S)
    if not n: die("SAMPLE_LAST7D not found")
    # ---- products
    keys = sorted(set(months) | set(have))
    sp = "const SAMPLE_PRODUCTS = {\n" + ",\n".join(f"  '{mk}': {jsobj(products(months.get(mk, [])))}" for mk in keys) + "\n};"
    t, n = re.subn(r"const SAMPLE_PRODUCTS = \{\n.*?\n\};", lambda _: sp, t, count=1, flags=re.S)
    if not n: die("SAMPLE_PRODUCTS not found")
    p7 = products(r7); p7["window"] = win
    t, n = re.subn(r"const SAMPLE_PRODUCTS_LAST7D = \{.*?\};\n", lambda _: "const SAMPLE_PRODUCTS_LAST7D = " + jsobj(p7) + ";\n", t, count=1, flags=re.S)
    if not n: die("SAMPLE_PRODUCTS_LAST7D not found")
    # ---- approved requests waiting for a post (since posting was tracked)
    # ⛔ ห้ามใส่ชื่อ / handle / ลิงก์โปรไฟล์ครีเอเตอร์กลับเข้ามาเด็ดขาด
    # รีโปนี้เป็น public + GitHub Pages ทุกอย่างที่ commit = เผยแพร่
    # ก่อน 9 พ.ย. 69 บล็อกนี้ตีพิมพ์ชื่อ (c) และ URL โปรไฟล์ (u) ของครีเอเตอร์ ~290 แถว
    # ผู้ใช้สั่งให้เหลือแค่ "จำนวนที่รอโพสต์" — รวมแถวที่ (วันขอ, สินค้า, วันส่ง, สถานะ)
    # เหมือนกันเป็นแถวเดียวแล้วนับจำนวนไว้ที่คีย์ w
    # ยังเก็บ d/s ไว้ระดับวัน เพราะหน้าเว็บใช้กรองเดือน/7 วันล่าสุด และนับ "รอมาแล้วกี่วัน"
    agg = {}
    for r in R:
        if (r["st"] != "Approve" or r["d"].strftime("%Y-%m") < POST_FROM
                or post_kind(r["post"]) == "posted"):
            continue
        k = (r["d"].isoformat(), r["give"] or r["ask"],
             r["ship"].isoformat() if r["ship"] else "", r["post"] or "ยังไม่กรอก")
        agg[k] = agg.get(k, 0) + 1
    W = [dict(d=k[0], p=k[1], s=k[2], h=k[3], w=v) for k, v in agg.items()]
    W.sort(key=lambda w: (w["s"] or w["d"], w["p"]))
    pw = "const SAMPLE_POSTWAIT = [\n" + ",\n".join(jsobj(w) for w in W) + "\n];"
    if "const SAMPLE_POSTWAIT = [" in t: t = re.sub(r"const SAMPLE_POSTWAIT = \[\n.*?\n?\];", lambda _: pw, t, count=1, flags=re.S)
    else: die("SAMPLE_POSTWAIT not found (run the UI patch first)")
    t = re.sub(r"const SAMPLE_DATA_ASOF = '[^']*';", f"const SAMPLE_DATA_ASOF = '{max(r['d'] for r in R):%d/%m/%Y}';", t)
    # ขอบของ "จำนวนคลิป" ต่างจากขอบของข้อมูลคำขอ เพราะคลิปมาจาก export 19 ต.ค. เท่านั้น
    # หน้าเว็บต้องบอกผู้ใช้ให้รู้ ไม่งั้นจะอ่านว่าคลิปหลัง 19 ต.ค. เป็น 0
    _ca = f"{CLIP_LAST:%d/%m/%Y}" if (CLIP_LAST and not CLIP_FROM_SHEET) else ""
    t = re.sub(r"const SAMPLE_CLIPS_ASOF = '[^']*';", f"const SAMPLE_CLIPS_ASOF = '{_ca}';", t)
    if t == t0:
        # เทียบชีตกับหน้าเว็บแล้วเหมือนกัน — **ไม่ได้แปลว่าไม่มีอะไรต้อง commit**
        # รอบก่อนอาจเขียนไฟล์แล้วข้าม commit ไป (เพราะมีงานอื่นค้างในไฟล์เดียวกัน)
        # ถ้าไม่ตามเก็บที่นี่ จะไม่มีรอบไหนกลับมา commit การแก้นั้นอีกเลย (ทางตัน 9 พ.ย. 69)
        out = {"status": "NO_CHANGE"}
        if "--dry" not in sys.argv and "--no-commit" not in sys.argv:
            out["catchup"] = commit_own_hunks(
                PAGE.name, SAMP_REGIONS,
                f"auto-update: คำขอสินค้า {today} — ตามเก็บบรรทัด SAMPLE_* ที่ค้างจากรอบก่อน")
        # คง exit 10 ไว้ตามเดิมแม้ตามเก็บสำเร็จ เพราะพรอมป์งานตั้งเวลาและ task_expect
        # อ่านรหัสนี้ว่า "ชีตไม่มีข้อมูลใหม่" ซึ่งยังจริง · ผลการตามเก็บอยู่ใน out["catchup"]
        print(json.dumps(out, ensure_ascii=False)); sys.exit(10)
    cur = funnel(months.get(today.strftime("%Y-%m"), []), today.strftime("%Y-%m"))
    summary = {"status": "UPDATED", "source": Path(src).name, "rows": len(R), "latest_row": max(r["d"] for r in R).isoformat(), "this_month": cur,
               "last7d": funnel(r7, "9999"), "waiting_post": sum(w["w"] for w in W), "waiting_post_rows": len(W), "past_month_req_changed": changed_past,
               "clips_source": (CLIP_COL + " (คอลัมน์ในชีต)") if CLIP_FROM_SHEET else CLIP_SRC.name,
               "clips_asof": CLIP_LAST.isoformat() if CLIP_LAST else None,
               # แถวที่ขึ้นว่าโพสต์แล้วแต่ไม่รู้จำนวนคลิป — ไม่ถูกนับ ต้องรายงานทุกครั้ง
               "posted_rows_without_clip_count": sum(
                   1 for r in R if post_kind(r["post"]) == "posted" and r.get("clip") is None),
               "top_products_this_month": [(i["n"], i["c"]) for i in products(months.get(today.strftime("%Y-%m"), []))["items"][:5]]}
    if "--dry" in sys.argv: print(json.dumps(summary, ensure_ascii=False, default=str)); return
    # ถ้าหน้านี้มีงานค้างของคนอื่นอยู่ก่อน การ git add ทั้งไฟล์จะกวาดเข้า commit นี้ด้วย -> เขียนได้ แต่ห้าม commit
    _pre = subprocess.run(["git","-C",str(ROOT),"diff","--name-only","--","WIBWUB_Affiliate_Dashboard.html"],
                          capture_output=True, text=True).stdout.strip()
    # syntax check before writing
    import tempfile; tmpjs = Path(tempfile.gettempdir()) / "wibwub_aff_check.js"
    tmpjs.write_text("\n;\n".join(x for x in re.findall(r"<script>(.*?)</script>", t, re.S)), encoding="utf-8")
    r = subprocess.run(["node", "--check", str(tmpjs)], capture_output=True, text=True)
    if r.returncode: die("node --check failed: " + r.stderr[:400])
    PAGE.with_suffix(".tmp.html").write_text(t, encoding="utf-8"); PAGE.with_suffix(".tmp.html").replace(PAGE)
    if "--no-commit" not in sys.argv and _pre:
        # มีงานของคนอื่นค้างในไฟล์นี้ -> commit เฉพาะ hunk ที่เป็นบรรทัดของเราจริง ๆ
        # เดิมบรรทัดนี้ "ข้าม commit แล้วบอกให้คนมาทำมือ" ซึ่งไม่มีใครมาทำ และรอบถัดไป
        # จะคืน NO_CHANGE ตั้งแต่ก่อนถึงจุดนี้ = การแก้ค้างถาวร (9 พ.ย. 69)
        r_own = commit_own_hunks(
            PAGE.name, SAMP_REGIONS,
            f"auto-update: คำขอสินค้า {today} — {cur['req']} คำขอ / {cur['appr']} อนุมัติ "
            f"/ {cur['posted']} โพสต์แล้ว (เฉพาะบรรทัด SAMPLE_*)")
        summary["own_hunks"] = r_own
        summary["commit"] = (r_own["commit"] if r_own["status"] == "COMMITTED" else
                             "SKIPPED (%s): เขียนข้อมูลใหม่ให้แล้ว แต่ยัง commit ไม่ได้ — %s"
                             % (r_own["status"], r_own.get("error") or r_own.get("note") or
                                "ไม่มี hunk ที่เป็นของงานนี้"))
    elif "--no-commit" not in sys.argv:
        sw = ROOT / "sw.js"; s = sw.read_text(); v = int(re.search(r"wibwub-v(\d+)", s).group(1))
        sw.write_text(s.replace(f"wibwub-v{v}", f"wibwub-v{v+1}", 1))
        # ผ่าน gitw.py เท่านั้น — มันรอ index.lock/HEAD.lock ให้ (เดิมลองเองแค่ 3 ครั้ง
        # และดู index.lock ตัวเดียว) และเติม `-- <ไฟล์ที่ตัวเอง add>` ให้ commit เอง
        # เดิมบรรทัด commit ไม่มี pathspec -> กวาดไฟล์ที่งานอื่น git add ค้างไว้ติดไปได้
        # (เคสเดียวกับ aabd90c 5 พ.ย. 69 ที่ชื่อครีเอเตอร์หลุดขึ้นรีโปสาธารณะ)
        def g(*x):
            return subprocess.run([*GITW, *x], capture_output=True, text=True)
        g("add", "WIBWUB_Affiliate_Dashboard.html", "sw.js")
        c = g("-c", "user.name=WIBWUB Bot", "-c", "user.email=marketingwibwub@gmail.com", "commit", "-m",
              f"auto-update: คำขอสินค้า {today} — {cur['req']} คำขอ / {cur['appr']} อนุมัติ / {cur['posted']} โพสต์แล้ว")
        summary["commit"] = g("log", "-1", "--format=%h").stdout.strip() if c.returncode == 0 else ("FAILED: " + c.stderr[-300:])
    print(json.dumps(summary, ensure_ascii=False, default=str))

if __name__ == "__main__": main()
