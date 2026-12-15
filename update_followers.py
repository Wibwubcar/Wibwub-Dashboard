#!/usr/bin/env python3
"""
update_followers.py — อัปเดต TikTok Followers ใน Dashboard + Mobile
อ่านจาก FollowerHistory.csv ล่าสุดใน Downloads หรือ data content/
"""
import os, re, csv, sys, zipfile, glob
from datetime import datetime
from pathlib import Path


# ── รหัสจบ (ต้องตรงกับที่เขียนไว้ในพรอมป์ wibwub-daily-followers) ──────────
#   0  สำเร็จ — soc_follow / TK_FOL / FOL_DATA อัปเดตครบ
#   2  ⛔ อ่านวันที่ใน FollowerHistory.csv ไม่ได้เลย (ภาษา/รูปแบบ export เปลี่ยน)
#      → ยังไม่เขียนไฟล์ใด ๆ ต้องแก้ตัวอ่านก่อน
#   3  ⛔ เขียน FOL_DATA (กราฟ Follower รายวัน) ของเดือนปัจจุบันไม่ได้
#      → ไฟล์อื่นเขียนไปแล้ว ห้ามรายงานว่าสำเร็จ
# เดิมสองเคสนี้แค่ print ⚠️ แล้ว exit 0 — 6-9 พ.ย. 69 FOL_DATA ค้าง 5 วัน
# โดยทุกรอบรายงานว่าสำเร็จและการ์ด task_health ขึ้น ✅
def die(code, msg):
    print('⛔ ' + msg)
    sys.exit(code)

MAC_BASE = Path("/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All")
MAC_DL   = Path("/Users/thanasablilutanon/Downloads")

# Portable path resolution: when run inside the sandbox (bash tool), the mac
# paths above don't exist — the same folders are mounted under
# /sessions/<session-name>/mnt/All and /sessions/<session-name>/mnt/Downloads,
# where <session-name> changes every run. Resolve relative to this script's
# own location instead of hardcoding a session name.
if MAC_BASE.exists():
    BASE = MAC_BASE
    DL = MAC_DL
else:
    BASE = Path(__file__).resolve().parent  # .../mnt/All
    DL = BASE.parent / "Downloads"          # .../mnt/Downloads

DASH    = BASE / "WIBWUB_Dashboard.html"
MOBILE  = BASE / "WIBWUB_Mobile.html"

# ── หา zip ล่าสุด ──────────────────────────────────────────────────────────
def find_latest_zip():
    patterns = [
        DL / "Followers_wibwubcar*.zip",
        BASE / "data content" / "Followers_wibwubcar*.zip",
    ]
    all_zips = []
    for p in patterns:
        all_zips += glob.glob(str(p))
    if not all_zips:
        raise FileNotFoundError("ไม่พบไฟล์ Followers zip")
    return max(all_zips, key=os.path.getmtime)

# ── อ่าน FollowerHistory ──────────────────────────────────────────────────
def read_followers(zip_path):
    rows = []
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if 'History' in name or 'history' in name:
                data = z.read(name).decode('utf-8-sig')
                reader = csv.reader(data.splitlines())
                next(reader)  # skip header
                for row in reader:
                    if len(row) >= 2 and row[1].strip().lstrip('"').rstrip('"').isdigit():
                        date_str = row[0].strip().strip('"')
                        count = int(row[1].strip().strip('"'))
                        rows.append((date_str, count))
    return rows  # [(date_str, count), ...]

# ── month name → month number ─────────────────────────────────────────────
MONTH_MAP = {
    'มกราคม':1,'กุมภาพันธ์':2,'มีนาคม':3,'เมษายน':4,
    'พฤษภาคม':5,'มิถุนายน':6,'กรกฎาคม':7,'สิงหาคม':8,
    'กันยายน':9,'ตุลาคม':10,'พฤศจิกายน':11,'ธันวาคม':12
}
EN_MONTH_MAP = {
    'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,
    'july':7,'august':8,'september':9,'october':10,'november':11,'december':12
}


def _month_from_text(s):
    """เลขเดือนจากป้ายวันที่ รับทั้งชื่อไทยเต็ม ชื่ออังกฤษเต็ม และตัวย่ออังกฤษ"""
    for th, n in MONTH_MAP.items():
        if th in s:
            return n
    for w in re.findall(r'[A-Za-z]+', s):
        w = w.lower()
        if len(w) < 3:
            continue
        for en, n in EN_MONTH_MAP.items():
            if en.startswith(w):          # 'nov' -> november, 'may' -> may
                return n
    return None


def parse_thai_date(s):
    """ป้ายวันที่ใน FollowerHistory.csv -> datetime (คืน None ถ้าอ่านไม่ออก)

    ภาษาของไฟล์ตามภาษาหน้า TikTok Studio ตอนกด export และสลับได้เอง:
        ไทย     "7 พฤศจิกายน"              วันมาก่อนเดือน
        อังกฤษ  "November 7" / "Nov 7"      เดือนมาก่อนวัน
    9 พ.ย. 69: หน้าเว็บเป็นอังกฤษ ตัวอ่านเดิมรับแค่ไทยจึงคืน None ทุกแถว
    FOL_DATA ของเดือนนั้นถูกข้ามเงียบ ๆ ค้างที่ 4 พ.ย. (แบบเดียวกับหัวคอลัมน์
    export ของ TikTok Ads ที่กลายเป็นไทยเอง 7 พ.ย. 69)
    ⚠️ ห้ามกลับไปใช้ s.split()[0] เป็นวันที่ — รูปอังกฤษโทเคนแรกเป็นชื่อเดือน
    """
    mon = _month_from_text(s)
    if mon is None:
        return None
    m = re.search(r'\d{1,2}', s)          # เลขตัวแรกคือวัน ทั้งสองรูปแบบ
    if not m:
        return None
    try:
        return datetime(datetime.now().year, mon, int(m.group()))
    except ValueError:
        return None

# ── main ──────────────────────────────────────────────────────────────────
zip_path = find_latest_zip()
print(f"📂 อ่านจาก: {Path(zip_path).name}")

rows = read_followers(zip_path)
if not rows:
    raise ValueError("ไม่พบข้อมูลใน FollowerHistory")

# จัด group by month → ค่าสุดท้ายของแต่ละเดือน
by_month = {}
jan_count = None
for date_str, count in rows:
    d = parse_thai_date(date_str)
    if d:
        if d.month == 1 and jan_count is None:
            jan_count = count
        by_month[d.month] = count  # เก็บค่าล่าสุดของเดือนนั้น

# ด่าน: มีแถวแต่อ่านวันที่ไม่ออกแม้แถวเดียว = รูปแบบ/ภาษาของ export เปลี่ยน
# ต้องล้มทั้งรอบ ห้ามเดินต่อไปเขียนไฟล์ด้วยข้อมูลที่ไม่รู้วันที่
if not by_month:
    die(2, 'อ่านวันที่ใน FollowerHistory.csv ไม่ได้เลย (%d แถว) '
           'ป้ายวันที่แถวแรก: %r — รูปแบบหรือภาษาของ export เปลี่ยน '
           'ต้องแก้ parse_thai_date() ก่อน · ยังไม่เขียนไฟล์ใด ๆ'
           % (len(rows), rows[0][0]))

latest_date, latest_count = rows[-1]
latest_k = round(latest_count / 1000, 3)
print(f"📊 Followers ล่าสุด: {latest_count:,} ({latest_k}K) — {latest_date}")

# คำนวณ delta จาก ม.ค.
if jan_count:
    delta = latest_count - jan_count
    delta_k = round(delta / 1000, 1)
    delta_str = f"+{delta_k}K จาก ม.ค."
    print(f"   Delta ม.ค.: {delta_str}")
else:
    delta_str = None

# เดือนของ "ข้อมูลแถวล่าสุด" (ไม่ใช่ datetime.now()) — TikTok export มัก lag
# 1–2 วัน ดังนั้นวันที่ 1 ของเดือนใหม่ ข้อมูลล่าสุดยังเป็นของเดือนก่อน ถ้าใช้
# datetime.now().month จะไปเขียนค่าเดือนก่อนลงช่องเดือนใหม่ที่ยังไม่มีข้อมูลจริง
_latest_d = parse_thai_date(latest_date)
cur_month = _latest_d.month if _latest_d else datetime.now().month
# soc_follow data: [ม.ค., ก.พ., มี.ค., เม.ย., พ.ค., มิ.ย.]
# index = cur_month - 1 (0-indexed)
cur_idx = cur_month - 1

# ── อัปเดต WIBWUB_Dashboard.html ─────────────────────────────────────────
dash = DASH.read_text(encoding='utf-8')

# fallback: CSV ครอบคลุมแค่ 60 วัน จึงไม่มี ม.ค. — ดึงค่า ม.ค. จาก soc_follow
# array ใน Dashboard แทน (index 0) เพื่อไม่ให้ label "จาก ม.ค." ค้างเป็นค่าเก่า
if not delta_str:
    _m = re.search(r"\{label:'TikTok',data:\[\s*([0-9.]+)", dash)
    if _m:
        _jan_k = float(_m.group(1))
        _delta_k = round(latest_k - _jan_k, 1)
        delta_str = f"+{_delta_k}K จาก ม.ค."
        print(f"   Delta ม.ค. (จาก dashboard array): {delta_str}")

# อัปเดต TikTok dataset ใน soc_follow chart (แทนค่าในเดือนปัจจุบัน)
def update_tiktok_array(html, new_val, idx):
    def replacer(m):
        arr_str = m.group(1)
        vals = [v.strip() for v in arr_str.split(',')]
        while len(vals) <= idx:
            vals.append('null')
        vals[idx] = str(new_val)
        # trim trailing nulls
        while vals and vals[-1] == 'null':
            vals.pop()
        return "{label:'TikTok',data:[" + ','.join(vals) + "]"
    return re.sub(r"\{label:'TikTok',data:\[([^\]]+)\]", replacer, html)

dash = update_tiktok_array(dash, latest_k, cur_idx)

# ── อัปเดต WIBWUB_Mobile.html ────────────────────────────────────────────
mobile = MOBILE.read_text(encoding='utf-8')

# อัปเดต mks-val (TK Followers)
disp_k = f"{latest_k:.1f}K" if latest_k < 100 else f"{int(latest_k)}K"
mobile = re.sub(
    r'(<div class="mks">[^<]*<div class="mks-ic">📺</div>[^<]*<div class="mks-lbl">TK Followers</div>[^<]*<div class="mks-val">)[^<]*(</div>)',
    rf'\g<1>{disp_k}\g<2>', mobile
)
# อัปเดต mks-sub (delta)
# count=1 สำคัญ: มี "TK Followers" 2 ที่ (การ์ด mks และการ์ด kc) การ์ดที่สอง
# ไม่มี mks-sub ของตัวเอง ถ้าไม่จำกัดจำนวน DOTALL จะวิ่งเลยไปทับ '+it.d+'
# ใน mksRatio() ทำให้ทุกแถวโชว์ delta เดียวกันหมด
if delta_str:
    mobile = re.sub(
        r'(TK Followers.*?<div class="mks-sub">)[^<]*(</div>)',
        rf'\g<1>{delta_str}\g<2>', mobile, count=1, flags=re.DOTALL
    )

# อัปเดต TK_FOL (array ยอด follower ปลายเดือน ที่ Mobile ใช้วาดกราฟ + คำนวณ
# folCur/folMoM/folTotal) — เดิม script ไม่เคยแตะ array นี้ ทำให้ Mobile ค้างที่
# ค่าที่กรอกมือครั้งสุดท้าย และไม่ตรงกับ soc_follow ใน Dashboard
TH_ABBR_ALL = ['ม.ค.','ก.พ.','มี.ค.','เม.ย.','พ.ค.','มิ.ย.','ก.ค.','ส.ค.','ก.ย.','ต.ค.','พ.ย.','ธ.ค.']
_m_fol = re.search(r'const TK_FOL\s*=\s*\[([^\]]*)\];', mobile)
if _m_fol:
    _vals = [v.strip() for v in _m_fol.group(1).split(',') if v.strip()]
    while len(_vals) <= cur_idx:
        _vals.append('0')
    # เดือนที่มีข้อมูลครบใน CSV → เขียนทับด้วยค่าปลายเดือนจริง
    for _mo, _cnt in by_month.items():
        _i = _mo - 1
        if _i < len(_vals):
            _vals[_i] = str(_cnt)
    _vals[cur_idx] = str(latest_count)
    mobile = re.sub(r'const TK_FOL\s*=\s*\[[^\]]*\];',
                    'const TK_FOL = [' + ','.join(_vals) + '];', mobile)
    mobile = re.sub(r"const FOL_M=\[[^\]]*\];",
                    "const FOL_M=[" + ",".join(f"'{m}'" for m in TH_ABBR_ALL[:len(_vals)]) + "];",
                    mobile)
    print(f"✅ TK_FOL อัปเดตแล้ว ({len(_vals)} เดือน, ล่าสุด {latest_count:,})")

MOBILE.write_text(mobile, encoding='utf-8')
print("✅ WIBWUB_Mobile.html อัปเดตแล้ว")

# ── อัปเดต FOL_DATA (Follower รายวัน drill-down ในเดือนปัจจุบัน) ──────────
# ก่อนหน้านี้ script นี้อัปเดตแค่ soc_follow (ยอดรวมรายเดือน) แต่ไม่เคยแตะ
# FOL_DATA (array ที่ใช้วาดกราฟ "Follower รายวัน" แยกตามเดือน) ทำให้เดือน
# ปัจจุบันค้างที่วันสุดท้ายที่เคยกรอกด้วยมือ — แก้โดย regenerate เฉพาะ
# "เดือนปัจจุบัน" จากข้อมูลจริงใน FollowerHistory ทุกครั้งที่รัน
TH_MONTHS_ABBR = ['ม.ค.','ก.พ.','มี.ค.','เม.ย.','พ.ค.','มิ.ย.','ก.ค.','ส.ค.','ก.ย.','ต.ค.','พ.ย.','ธ.ค.']
TH_MONTHS_FULL_REV = {v: k for k, v in MONTH_MAP.items()}  # 7 -> 'กรกฎาคม'

def build_fol_month_entry(cur_month, rows, require_complete=False):
    """สร้าง entry FOL_DATA ของเดือนที่ขอจาก FollowerHistory

    require_complete=True ใช้ตอนซ่อม "เดือนที่ปิดแล้ว": จะคืน None ถ้าข้อมูลไม่ครบ
    เดือน หรือไม่มีค่าปลายเดือนก่อนหน้ามาเป็น start — ไม่งั้น start/net/pct จะเพี้ยน
    เพราะ fallback ไปใช้ค่าวันแรกของเดือนแทน
    """
    abbr = TH_MONTHS_ABBR[cur_month - 1]
    full_name = TH_MONTHS_FULL_REV[cur_month]
    year_be = datetime.now().year + 543

    month_rows = []
    prev_month_last = None
    for date_str, count in rows:
        d = parse_thai_date(date_str)
        if not d:
            continue
        if d.month == cur_month:
            month_rows.append((d.day, count))
        elif d.month == cur_month - 1 or (cur_month == 1 and d.month == 12):
            prev_month_last = count  # เก็บค่าล่าสุดของเดือนก่อนหน้าไว้เป็น start

    if not month_rows:
        return None  # ไม่มีข้อมูลเดือนนี้ใน CSV — ข้าม ไม่แตะไฟล์เดิม

    month_rows.sort(key=lambda x: x[0])
    if require_complete:
        import calendar
        ndays = calendar.monthrange(year_be - 543, cur_month)[1]
        if prev_month_last is None or len(month_rows) < ndays:
            return None
    start = prev_month_last if prev_month_last is not None else month_rows[0][1]
    end = month_rows[-1][1]
    net = end - start
    pct = round(net / start * 100, 2) if start else 0
    last_day = month_rows[-1][0]

    days_list = []
    vals_list = []
    for day, count in month_rows:
        if day == 1:
            days_list.append(f"1 {abbr}")
        elif day == last_day:
            days_list.append(f"{day} {abbr}")
        else:
            days_list.append(str(day))
        vals_list.append(count)

    label = f"{full_name} {year_be}"
    sub = (f"{label} · เริ่ม {start:,} → ล่าสุด {end:,} · +{net:,} คน (+{pct}%) "
           f"(ข้อมูลรายวัน 1–{last_day} {abbr})")
    days_js = ",".join(f'"{d}"' for d in days_list)
    vals_js = ",".join(str(v) for v in vals_list)

    return (f"{{label:'{label}',start:{start},end:{end},net:{net},pct:{pct},sub:'{sub}',\n"
            f"         col:'#1A5CDB',\n"
            f"         days:[{days_js}],\n"
            f"         vals:[{vals_js}]}}")

def update_fol_data(html, cur_month, rows, repair=False):
    full_name = TH_MONTHS_FULL_REV[cur_month]
    year_be = datetime.now().year + 543
    new_entry = build_fol_month_entry(cur_month, rows, require_complete=repair)
    if not new_entry:
        if not repair:
            # ไม่ใช่แค่คำเตือน — ผู้เรียกจะจบด้วยรหัส 3 (ดูหัวไฟล์)
            print(f"⚠️  FOL_DATA: ไม่พบข้อมูล {full_name} {year_be} ใน FollowerHistory.csv — ข้าม")
        return html, False
    pattern = re.compile(
        r"\{label:'" + re.escape(f"{full_name} {year_be}") + r"',.*?vals:\[[^\]]*\]\}",
        re.DOTALL
    )
    if not pattern.search(html):
        if repair:
            return html, False      # โหมดซ่อมไม่สร้างเดือนใหม่
        # ขึ้นเดือนใหม่ — ต่อ entry ท้าย FOL_DATA เองแทนการข้าม ไม่งั้นกราฟ
        # "Follower รายวัน" จะค้างที่เดือนก่อนทั้งเดือน จนมีคนไปเพิ่ม entry ด้วยมือ
        i = html.find('const FOL_DATA = [')
        j = html.find('\n      ];', i) if i >= 0 else -1
        if i < 0 or j < 0:
            print("⚠️  FOL_DATA: หาท้ายอาเรย์ไม่เจอ — ไม่เพิ่ม entry เดือนใหม่")
            return html, False
        html2 = html[:j] + '\n        ' + new_entry + ',' + html[j:]
        print(f"✅ FOL_DATA: เพิ่ม entry เดือนใหม่ {full_name} {year_be}")
        return html2, True
    html2 = pattern.sub(lambda m: new_entry, html, count=1)
    return html2, True

dash, fol_updated = update_fol_data(dash, cur_month, rows)
if fol_updated:
    print("✅ FOL_DATA (Follower รายวัน) อัปเดตแล้ว")

# ── ซ่อม "เดือนที่ปิดแล้ว" ด้วย ถ้า CSV ยังครอบคลุมครบเดือน ──────────────
# พอขึ้นเดือนใหม่ cur_month จะเป็นเดือนใหม่ วันท้ายของเดือนก่อนจึงค้างตลอดไป
# ไม่มีรอบไหนย้อนไปเขียนให้ (เกิดจริง 30 ต.ค. 69 — ถูก marketing_update เขียนทับ
# แล้วไม่มีใครเติมคืน) CSV เก็บย้อนหลัง ~60 วัน จึงซ่อมได้ภายในเดือนถัดไป
# ข้าม ม.ค. เพราะเดือนก่อนอยู่คนละปี (year_be ในตัวสร้าง entry จะผิด)
if cur_month != 1:
    dash, prev_fixed = update_fol_data(dash, cur_month - 1, rows, repair=True)
    if prev_fixed:
        print(f"✅ FOL_DATA: ซ่อมเดือน {TH_MONTHS_FULL_REV[cur_month - 1]} ให้ครบเดือนแล้ว")

# เขียนไฟล์ครั้งเดียว หลังจากแก้ทั้ง soc_follow และ FOL_DATA แล้ว
DASH.write_text(dash, encoding='utf-8')
print("✅ WIBWUB_Dashboard.html อัปเดตแล้ว")

# ── ส่งต่อให้หน้า Ads (15 ธ.ค. 69) ───────────────────────────────────────
# หน้า Ads อ่าน JSON ด้วย fetch() จะอ่าน const FOL_DATA ใน HTML นี้ไม่ได้
# จึงแปลงเป็น data Ads/followers_tiktok_monthly.json ทุกรอบ ตัวเลขจะได้ไม่ค้าง
# ล้มก็ไม่ทำให้รอบนี้ล้ม (FOL_DATA เขียนไปแล้ว) แต่ต้องขึ้นข้อความให้เห็น
try:
    import subprocess
    _r = subprocess.run([sys.executable, str(BASE / 'scripts' / 'ads' / 'followers_tk_monthly.py')],
                        capture_output=True, text=True, timeout=120)
    print('   followers_tiktok_monthly.json:', (_r.stdout or _r.stderr or '').strip()[:200])
except Exception as _e:
    print('⚠️  สร้าง followers_tiktok_monthly.json ไม่สำเร็จ: %s — หน้า Ads จะใช้ตัวเลขรอบก่อน' % _e)

# ── ย้ายไฟล์ไป data content/ ─────────────────────────────────────────────
today = datetime.now().strftime('%d.%m.%y')
dest_dir = BASE / "data content" / f"Followers_wibwubcar ({today})"
dest_dir.mkdir(parents=True, exist_ok=True)
# extract zip
with zipfile.ZipFile(zip_path) as z:
    z.extractall(dest_dir)
print(f"📁 Extract ไปยัง: data content/Followers_wibwubcar ({today})/")
print(f"\n✅ Done — {latest_count:,} followers ({latest_date})")

# ด่าน: ถึงตรงนี้ไฟล์อื่นเขียนไปแล้ว แต่ถ้ากราฟรายวันของเดือนปัจจุบันไม่ถูกเขียน
# ต้องจบด้วยรหัส 3 ไม่ใช่ 0 — ไม่งั้นรอบรายงานว่าสำเร็จขณะที่หน้าเว็บค้าง
if not fol_updated:
    die(3, 'FOL_DATA เดือน %s ไม่ถูกอัปเดต (กราฟ Follower รายวันจะค้าง) '
           'ทั้งที่อ่าน CSV ได้ %d แถว · ไฟล์อื่นเขียนไปแล้ว ห้ามรายงานว่าสำเร็จ'
           % (TH_MONTHS_FULL_REV[cur_month], len(rows)))
