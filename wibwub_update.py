#!/usr/bin/env python3
"""
WIBWUB Auto-Update Script (LaunchAgent version)
รันทุกวัน 09:00 / 18:00 ผ่าน macOS LaunchAgent
ถ้า Mac พับตอนนั้น launchd จะรันทันทีตอน Mac ตื่น

ติดตั้ง dependencies (ครั้งแรกครั้งเดียว):
  pip3 install gspread google-auth pandas openpyxl --break-system-packages

ตั้ง Google Service Account (ดูคำแนะนำใน README ด้านล่าง):
  ~/wibwub-service-account.json

=== README: ตั้ง Google Service Account ===
1. ไปที่ https://console.cloud.google.com/
2. สร้าง Project ใหม่ชื่อ "WIBWUB"
3. เปิด "Google Sheets API" (APIs & Services → Enable APIs)
4. IAM & Admin → Service Accounts → Create Service Account
   - ชื่อ: wibwub-updater
   - Role: ไม่ต้องเลือก (กด Continue → Done)
5. คลิก Service Account ที่สร้าง → Keys → Add Key → JSON → Download
6. เปลี่ยนชื่อไฟล์ที่ดาวน์โหลดเป็น wibwub-service-account.json
7. ย้ายไปที่ home folder: mv ~/Downloads/wibwub-service-account.json ~/
8. Copy อีเมล service account (ดูได้ในไฟล์ JSON ที่ "client_email")
9. เปิด Google Sheet ทั้ง 4 ไฟล์ → Share → วางอีเมล service account → Viewer
   - Shopee: https://docs.google.com/spreadsheets/d/10LrzWB8bbCO9FigCQFz5gZ3iSXMVhK0S
   - TikTok: https://docs.google.com/spreadsheets/d/1k22c3PGY6aQjygAX6df_rQLR8aTzL-iz
   - Lazada: https://docs.google.com/spreadsheets/d/1FxLAUiwabmNcBc3TA-bpHqg2MSK7uJ4U
   - TikTok Content: https://docs.google.com/spreadsheets/d/1OWZGQD1wHvIlLAAg_7rJ0CtL-X9vEx4py-cRp_e3NvQ
===========================================
"""

import os, re, json, sys, glob, csv, io, logging, datetime, subprocess
from collections import defaultdict
from pathlib import Path

# ─── Paths ───────────────────────────────────────────────────────────────────
def _find_base():
    """ไล่ขึ้นจากตำแหน่งไฟล์นี้จนเจอโฟลเดอร์ All — ดูจาก marker sw.js + .git

    ห้ามฝังพาธ Mac ตายตัว: งานตั้งเวลาฝั่ง local รันในแซนด์บ็อกซ์ที่ mount โฟลเดอร์ All
    ไว้คนละที่ (/sessions/<ชื่อ>/mnt/All) และชื่อเซสชันเปลี่ยนทุกรอบ (24 ต.ค. 69)
    """
    p = Path(__file__).resolve()
    for d in (p, *p.parents):
        if (d / 'sw.js').is_file() and (d / '.git').exists():
            return d
    raise SystemExit(f'หาโฟลเดอร์ All ไม่เจอ — ไล่ขึ้นจาก {p} แล้วไม่เจอโฟลเดอร์ที่มีทั้ง '
                     'sw.js และ .git · ห้ามเดาพาธ ให้ตรวจว่าสคริปต์ยังอยู่ในโฟลเดอร์ All หรือไม่')


BASE   = _find_base()
CREDS  = Path.home() / 'wibwub-service-account.json'
LOG_FILE = Path.home() / 'Library/Logs/wibwub_update.log'

# ─── Logging ─────────────────────────────────────────────────────────────────
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(LOG_FILE), level=logging.INFO,
    format='[%(asctime)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S'
)
def log(msg):  logging.info(msg);  print(msg)
def err(msg):  logging.error(msg); print(f'ERROR: {msg}', file=sys.stderr)

# ─── Google Sheets IDs / gids ─────────────────────────────────────────────────
# อัปเดต 20 ต.ค. 2569: Shopee/Lazada เดิมชี้ไฟล์ .xlsx ที่ตายแล้ว
#   shopee เก่า 10LrzWB8... แถวสุดท้ายเป็น ['A66',''] (ขยะ)
#   lazada เก่า 1FxLAUiw... ค้างที่ 01-31/05/26 (เก่า 4.5 เดือน)
# ของสดเป็น native Sheet ตามนี้ (แถวสุดท้าย 01-18/10/26 ทั้งคู่ ตรงกับหน้า Dashboard)
SHEETS = {
    'shopee':  ('19P7945wP4mQI0zzWA3qgFsEFOd1VQOLctLfSM0TJMos', 1820466351),
    'lazada':  ('1x8bbjZxgoQe6bT4s1_S8W2A9EONsI4bl4d4znwq9t7E', 1032656124),
    'tiktok':  ('1k22c3PGY6aQjygAX6df_rQLR8aTzL-iz',  150856480),
    'content': ('1OWZGQD1wHvIlLAAg_7rJ0CtL-X9vEx4py-cRp_e3NvQ', 1242793042),
}

# ═════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def parse_num(s):
    if not s: return 0
    try: return float(re.sub(r'[฿,\s%]', '', str(s)))
    except: return 0

def replace_arr(html, name, values, qs=False):
    vs = (json.dumps(values, ensure_ascii=False) if qs
          else '[' + ','.join(str(v) for v in values) + ']')
    # ใช้ lambda เป็น repl เพื่อไม่ให้ re.sub พยายาม decode backslash-escape
    # ในข้อมูลจริง (เช่น \u, \p ที่มาจากชื่อ/ข้อความ) จนพัง "bad escape"
    return re.sub(rf'(const {re.escape(name)}\s*=\s*)\[.*?\]',
                  lambda m: m.group(1) + vs, html, flags=re.DOTALL)

def extract_arr(html, name):
    """อ่านค่าปัจจุบันของ const array จาก HTML — ใช้เทียบกันก่อนเขียนทับ
    เพื่อกันกรณี fetch ข้อมูลใหม่ล้มเหลวบางส่วนแล้วเขียน 0 ทับข้อมูลจริงที่มีอยู่แล้ว"""
    m = re.search(rf'const {re.escape(name)}\s*=\s*(\[.*?\])', html, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None

def write_if_changed(path, html, label):
    path = Path(path)
    if not path.exists(): err(f'{label}: file not found'); return False
    orig = path.read_text(encoding='utf-8')
    if html == orig: log(f'  ℹ️  {label}: no change'); return False
    path.write_text(html, encoding='utf-8')
    log(f'  ✅ {label}: updated'); return True

# ═════════════════════════════════════════════════════════════════════════════
# STEP 0: ตรวจ Google Drive
# ═════════════════════════════════════════════════════════════════════════════
def check_base():
    if not BASE.exists():
        err(f'Google Drive ไม่ได้ mount: {BASE}')
        sys.exit(1)
    log(f'[STEP 0] BASE: {BASE}')

# ═════════════════════════════════════════════════════════════════════════════
# STEP 1: อ่าน Google Sheets ผ่าน gspread
# ═════════════════════════════════════════════════════════════════════════════
def read_sheets():
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        from google.auth.transport.requests import AuthorizedSession
    except ImportError:
        err('กรุณาติดตั้ง: pip3 install gspread google-auth --break-system-packages')
        sys.exit(1)

    if not CREDS.exists():
        err(f'ไม่พบ service account: {CREDS}')
        err('ดูคำแนะนำใน README ด้านบนของไฟล์นี้')
        sys.exit(1)

    scopes = [
        'https://www.googleapis.com/auth/spreadsheets.readonly',
        'https://www.googleapis.com/auth/drive.readonly',
    ]
    creds   = Credentials.from_service_account_file(str(CREDS), scopes=scopes)
    gc      = gspread.authorize(creds)
    session = AuthorizedSession(creds)   # ใช้ download xlsx ผ่าน Drive API

    def fetch_via_drive(sheet_id, gid):
        """ดาวน์โหลด sheet ผ่าน Drive export (รองรับ .xlsx)"""
        # ลอง CSV export สำหรับ tab ที่ระบุก่อน
        url = (f'https://docs.google.com/spreadsheets/d/{sheet_id}'
               f'/export?format=csv&gid={gid}')
        resp = session.get(url)
        if resp.status_code == 200:
            return list(csv.reader(io.StringIO(resp.text, newline='')))

        # fallback: export ทั้งไฟล์เป็น xlsx → หา sheet ที่มี sales data
        try:
            import openpyxl
        except ImportError:
            resp.raise_for_status()   # re-raise original error

        url_xlsx = (f'https://docs.google.com/spreadsheets/d/{sheet_id}'
                    f'/export?format=xlsx')
        r2 = session.get(url_xlsx)
        r2.raise_for_status()
        wb = openpyxl.load_workbook(io.BytesIO(r2.content),
                                    data_only=True, read_only=True)
        # หา sheet ที่มี date pattern "01-XX/MM/YY" = sales data
        target = None
        for ws in wb.worksheets:
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i > 30: break
                if row and re.match(r'01-\d{2}/\d{2}/\d{2}', str(row[0] or '')):
                    target = ws; break
            if target: break
        if not target:
            target = wb.worksheets[0]
        rows = [[str(c) if c is not None else '' for c in row]
                for row in target.iter_rows(values_only=True)]
        wb.close()
        return rows

    data = {}
    log('[STEP 1] อ่าน Google Sheets...')
    for name, (sheet_id, gid) in SHEETS.items():
        try:
            sh = gc.open_by_key(sheet_id)
            ws = next((w for w in sh.worksheets() if w.id == gid), sh.sheet1)
            data[name] = ws.get_all_values()
            log(f'  {name}: {len(data[name])} rows')
        except Exception as e:
            if '400' in str(e) or 'Office file' in str(e):
                # ไฟล์เป็น .xlsx (ไม่ใช่ native Google Sheet) — ใช้ Drive export แทน
                try:
                    data[name] = fetch_via_drive(sheet_id, gid)
                    log(f'  {name}: {len(data[name])} rows (Drive export)')
                except Exception as e2:
                    err(f'  {name}: Drive export failed: {e2}')
                    data[name] = []
            else:
                err(f'  {name}: {e}')
                data[name] = []
    return data

# ═════════════════════════════════════════════════════════════════════════════
# STEP 2: Process Sales (Shopee / TikTok / Lazada)
# ═════════════════════════════════════════════════════════════════════════════
def process_sales(sheets):
    log('[STEP 2] Process Sales...')
    # สร้างเองจากช่วงปี ห้าม hardcode รายเดือน — ของเดิมกระโดดจาก '07/26' ไป '01/27'
    # ทำให้ ส.ค.-ธ.ค. 2569 หายทั้งหมด (process_sales คืนแค่ 7 เดือน latest=ก.ค.)
    # ถ้าเขียนทับหน้าเว็บตอนนั้นจะล้าง ส.ค./ก.ย./ต.ค. ทิ้ง — แก้ 20 ต.ค. 2569
    _yr_now = datetime.datetime.now().year % 100
    ALL_MONTHS = [f'{m:02d}/{y:02d}' for y in range(25, _yr_now + 3) for m in range(1, 13)]

    def money(x):
        v = round(float(x or 0), 2)
        return int(v) if v == int(v) else v

    M_LBL = {'01':'ม.ค.','02':'ก.พ.','03':'มี.ค.','04':'เม.ย.','05':'พ.ค.',
              '06':'มิ.ย.','07':'ก.ค.','08':'ส.ค.','09':'ก.ย.',
              '10':'ต.ค.','11':'พ.ย.','12':'ธ.ค.'}

    # M5 ใน Dashboard ใช้ชื่อเดือนเท่านั้น (ไม่มีปี) เช่น ['ม.ค.','ก.พ.',...,'พ.ค.']
    def to_label(key):
        mm, yy = key.split('/')
        return M_LBL.get(mm, mm)  # เดือนอย่างเดียว ไม่ใส่ปี

    def extract(rows, ch='?'):
        """หา row สุดท้ายของแต่ละเดือน (01-28..31/MM/YY)

        ด่านป้ายเดือนผิด (9 ธ.ค. 69): แถวเป็นยอด "สะสมตั้งแต่วันที่ 1" จึงต้องเดินหน้าเสมอ
        ถ้าเจอวันที่ย้อนหลังในเดือนเดียวกัน = ป้ายวันที่พิมพ์ผิด ให้หยุดพร้อมบอกแถวตรง ๆ
        เกิดจริง 8 ธ.ค. 69: ทีมกรอกยอด 1-7 ธ.ค. แต่พิมพ์ป้ายเป็น `01-07/11/26`
        กฎ "เจอคีย์ซ้ำเอาแถวล่างสุด" จึงทับยอด พ.ย. ทั้งเดือน (7,105,569 -> 1,712,692)
        และเดือน 12/26 ก็ไม่เกิดขึ้นเลย -> ได้ 11 เดือน latest=พ.ย.
        ด่านเดิมที่จับได้คือ "ค่าลดลงผิดปกติ" ซึ่งชี้ไปผิดทาง (เหมือนข้อมูลเดือนเก่าหาย)
        ทำให้ 2 รอบของวันนั้นสรุปสาเหตุผิดทั้งคู่
        **เช็คเฉพาะปีปัจจุบัน** — แถวปี 25 มีวันที่สลับอยู่แล้วหลายจุดโดยไม่มีใครแก้
        (shopee 01-14/09/25, 01-15/09/25 · tiktok/lazada 01-15/09/25) และ `available`
        ก็กรองปีเก่าออกอยู่แล้ว ถ้าเช็คทุกปีจะตีกลับทุกรอบตลอดไป
        """
        _yr_chk = datetime.datetime.now().strftime('%y')
        last_day = {}
        monthly = {}
        for row in rows:
            if not row: continue
            d = str(row[0]).strip()
            # end-of-month: "01-31/05/26"
            m = re.match(r'01-(?:2[89]|3[01])/(\d{2})/(\d{2})$', d)
            if not m:
                # partial month that hasn't reached end yet: "01-17/05/26"
                m = re.match(r'01-\d{2}/(\d{2})/(\d{2})$', d)
                if not m: continue
            # กรองแถวพิมพ์ผิด: ชีตมีแถวที่ regex จับได้เดือน 15 (เจอ 2 ธ.ค. 69)
            # ถ้าไม่กรอง เดือนผีจะเข้าไปใน months_seen แล้วทำ ALL_MONTHS/labels เพี้ยน
            if not 1 <= int(m.group(1)) <= 12:
                continue
            key = f'{m.group(1)}/{m.group(2)}'
            md = re.match(r'01-(\d{2})/', d)
            day = int(md.group(1)) if md else 0
            prev = last_day.get(key)
            if m.group(2) == _yr_chk and prev is not None and day < prev:
                raise ValueError(
                    f'แท็บ {ch} แถว "{d}" มีวันที่ย้อนหลังกว่าแถวก่อนของเดือนเดียวกัน '
                    f'(01-{prev:02d}/{key} มาก่อนแล้ว) — ยอดสะสมต้องเดินหน้าเสมอ · '
                    f'สาเหตุที่พบบ่อยคือพิมพ์เลขเดือนผิด (ข้อมูลเดือนใหม่ แต่ป้ายยังเป็นเดือนเก่า) '
                    f'ให้แก้ป้ายวันที่ในแท็บ "ยอดรายเดือน" แถวล่างสุดก่อน แล้วรันใหม่ '
                    f'— รอบนี้ไม่เขียนไฟล์ ข้อมูลเดิมยังอยู่ครบ')
            last_day[key] = day
            # always overwrite → สุดท้ายที่พบ = ยอดสะสมล่าสุด
            def g(i): return parse_num(row[i]) if i < len(row) else 0
            monthly[key] = row   # เก็บ raw row ไว้ parse ที่ caller
        return monthly

    def parse_shopee(rows):
        # tab "ยอดรายเดือน": 1=ยอดขาย 2=ads 3=ค่าธรรมเนียม 4=คูปอง 5=%คูปอง
        #   6=ลูกค้าใหม่ 7=ลูกค้าเก่า 8=จำนวน order 9=ยกเลิก 10=%ยกเลิก
        raw = extract(rows, 'shopee')
        out = {}
        for key, row in raw.items():
            def g(i): return parse_num(row[i]) if i < len(row) else 0
            out[key] = {'rev': g(1), 'ads': g(2), 'fee': g(3),
                        'new': g(6), 'old': g(7),
                        'cancel_pct': g(10), 'ord': g(8), 'cancel': g(9)}
        return out

    def parse_tiktok(rows):
        # tab "ยอดรายเดือน": 1-3=ยอด Afi (อย่าใช้), 5=ยอดขายรวม 8=ads 10=ค่าธรรมเนียม
        #   17=จำนวน order 18=ยกเลิก 19=%ยกเลิก
        # แก้ 20 ต.ค. 2569: ชีตเพิ่มคอลัมน์ ทำให้ index ตั้งแต่ 9 ขึ้นไปเลื่อน +1
        #   ของเดิมอ่าน fee=[9] ได้ 3.54 (เป็นอัตราส่วน) และ ord=[16] ได้ 1,514 แทน 13,152
        #   ตรวจกับหน้าเว็บแล้ว mapping 5/17/10 ตรง 9/10 เดือน (ส.ค. ชีตต้นทางเป็น 0 เอง)
        raw = extract(rows, 'tiktok')
        out = {}
        for key, row in raw.items():
            def g(i): return parse_num(row[i]) if i < len(row) else 0
            out[key] = {'rev': g(5), 'ads': g(8), 'fee': g(10),
                        'new': g(15), 'old': g(16),
                        'cancel_pct': g(19), 'ord': g(17), 'cancel': g(18)}
        return out

    def parse_lazada(rows):
        # tab "ยอดรายเดือน": 1=ยอดขาย 2=ads 3=ค่าธรรมเนียม 5=% 8=จำนวน order
        #                     9=ยกเลิก order 10=% (ยืนยันหัวคอลัมน์จากชีตจริง 3 ธ.ค. 69)
        raw = extract(rows, 'lazada')
        out = {}
        for key, row in raw.items():
            def g(i): return parse_num(row[i]) if i < len(row) else 0
            out[key] = {'rev': g(1), 'ads': g(2), 'fee': g(3),
                        'cost_pct': g(5), 'ord': g(8),
                        'cancel': g(9), 'cancel_pct': g(10)}
        return out

    shopee = parse_shopee(sheets.get('shopee', []))
    tiktok = parse_tiktok(sheets.get('tiktok', []))
    lazada = parse_lazada(sheets.get('lazada', []))

    # กรองเฉพาะเดือนของปีปัจจุบัน (เช่น XX/26) เพื่อให้ตรงกับ M5 ใน Dashboard
    # M5 = ['ม.ค.','ก.พ.',...] ใช้ชื่อเดือนเท่านั้น ไม่มีปี → ต้องมีเดือนเท่ากัน
    # ใช้ union ของทั้ง 3 แพลตฟอร์ม (ไม่ใช่แค่ shopee) — เดิมถ้า shopee ยังไม่มีเดือนนั้น
    # (แต่ lazada/tiktok มีแล้ว) เดือนนั้นจะหายไปทั้งเดือนจาก Dashboard ทั้งที่มีข้อมูลบางส่วน
    current_yr = datetime.datetime.now().strftime('%y')  # '26'
    months_seen = set(shopee) | set(tiktok) | set(lazada)
    available = [m for m in ALL_MONTHS if m in months_seen and m.endswith(f'/{current_yr}')]
    if not available:
        err('  ไม่พบข้อมูล Sales (shopee/tiktok/lazada ว่างทั้งหมด) — ข้าม Sales'); return None
    missing = [(m, [nm for nm, d in (('shopee',shopee),('tiktok',tiktok),('lazada',lazada)) if m not in d])
               for m in available]
    for m, plats in missing:
        if plats:
            log(f'  WARNING: {m} ไม่มีข้อมูลจาก {", ".join(plats)} (ใช้ 0 แทน)')

    labels = [to_label(m) for m in available]
    n = len(available)
    log(f'  Sales: {n} months, latest={labels[-1]}')

    def sh(m, k): return shopee.get(m, {}).get(k, 0)
    def tk(m, k): return tiktok.get(m, {}).get(k, 0)
    def lz(m, k): return lazada.get(m, {}).get(k, 0)

    def cancel_pct(f, m):
        o, c = f(m, 'ord'), f(m, 'cancel')
        return round(c / o * 100, 2) if o else 0

    return {
        'M4': labels,
        # เงิน = เก็บสตางค์ (ของเดิมใช้ int() ซึ่ง "ตัดทิ้ง" ทำให้ 707,658.99 -> 707,658
        #   และ 742,365 -> 742,364 ทุกครั้งที่รัน) · จำนวนออเดอร์ยังเป็น int ตามเดิม
        'SH_REV':         [money(sh(m,'rev'))       for m in available],
        'SH_ORD':         [int(sh(m,'ord'))          for m in available],
        # 6 อาเรย์นี้เคยเป็นเลขพิมพ์มือบนหน้าเว็บ ไม่มีใครอ่านชีตให้เลย (เจอ 2 ธ.ค. 69)
        # ค่า ต.ค. ค้างเป็นสแนปช็อตต้นเดือน (SH_NEW 889 ทั้งที่ชีตเต็มเดือน 7,725)
        # เทียบ ม.ค.–ก.ย. กับหน้าเว็บแล้วตรง 0.0% ทุกเดือน ยกเว้น ส.ค. ที่พิมพ์มือคลาด
        # (SH_NEW 7,065 vs ชีต 7,323 · SH_OLD 2,357 vs 2,410 — ชีตคือของจริง)
        # SH_ADS: ห้าม overwrite ด้วย spend จากรายงาน Shopee Ads portal (กว้างกว่ากันคนละนิยาม)
        'SH_ADS':         [money(sh(m,'ads'))        for m in available],
        'SH_FEE':         [money(sh(m,'fee'))        for m in available],
        'SH_NEW':         [int(sh(m,'new'))          for m in available],
        'SH_OLD':         [int(sh(m,'old'))          for m in available],
        'TK_NEW':         [int(tk(m,'new'))          for m in available],
        'TK_OLD':         [int(tk(m,'old'))          for m in available],
        # อัตรายกเลิก: คิดจาก (ยกเลิก ÷ ออเดอร์) ไม่ใช่อ่านช่อง % ตรง ๆ เพราะช่อง % ในชีต
        # เป็น #DIV/0! ตอนเดือนที่ยังไม่มีออเดอร์ แล้ว parse_num จะคืน 0 (อ่านเป็นยกเลิก 0%)
        # ค่าที่ได้ตรงกับช่อง % ของชีตทุกเดือนที่มีออเดอร์ (ตรวจแล้ว 3 ธ.ค. 69)
        'SH_CANCEL_PCT':  [cancel_pct(sh, m) for m in available],
        'TK_REV':         [round(tk(m,'rev'),2)      for m in available],
        'TK_ORD':         [int(tk(m,'ord'))           for m in available],
        'TK_CANCEL_PCT':  [cancel_pct(tk, m) for m in available],
        'TK_ADSSPEND':    [money(tk(m,'ads'))         for m in available],
        'TK_FEECOMM':     [money(tk(m,'fee'))         for m in available],
        'LZ_REV':         [money(lz(m,'rev'))         for m in available],
        'LZ_ORD':         [int(lz(m,'ord'))           for m in available],
        'LZ_COST_PCT':    [round(lz(m,'cost_pct'),2) for m in available],
        'LZ_CANCEL_PCT':  [cancel_pct(lz, m) for m in available],
        'n_months': n, 'latest_month': labels[-1],
    }

# ═════════════════════════════════════════════════════════════════════════════
# STEP 3: Process Affiliate (จาก Data Affiliate/ xlsx)
# ═════════════════════════════════════════════════════════════════════════════
def process_affiliate():
    log('[STEP 3] Process Affiliate (xlsx)...')
    try:
        import pandas as pd
    except ImportError:
        err('กรุณาติดตั้ง: pip3 install pandas openpyxl --break-system-packages')
        return None

    AFI_DIR = BASE / 'Data Affiliate'
    if not AFI_DIR.exists():
        err(f'  Data Affiliate/ ไม่พบ: {AFI_DIR}'); return None

    # เดือนเริ่มต้น = พย.68 (พ.ย. 2025) = index 0 — คำนวณเดือนอัตโนมัติ ไม่ต้องแก้ทุกเดือน
    TH_ABBR = {1:'มค',2:'กพ',3:'มีนา',4:'เมษา',5:'พค',6:'มิย',
               7:'กค',8:'สค',9:'กย',10:'ตค',11:'พย',12:'ธค'}
    def ym_to_idx(yr, mo):
        return (yr - 2025) * 12 + (mo - 11)
    def idx_to_label(i):
        mo = (10 + i) % 12 + 1
        yr = 2025 + (10 + i) // 12
        return f'{TH_ABBR[mo]}.{(yr + 543) % 100:02d}'

    def detect_mi(fname):
        # อ่านเดือนจากวันที่ในชื่อไฟล์ (YYYYMMDD...) — รองรับทุกเดือนอัตโนมัติ
        m = re.search(r'(20\d{2})(\d{2})\d{2}', fname)
        if m:
            i = ym_to_idx(int(m.group(1)), int(m.group(2)))
            return i if i >= 0 else None
        # fallback: ชื่อเดือนภาษาอังกฤษ (เดาปีจากไฟล์ date ไม่ได้ จึงข้าม)
        return None

    # สแกนแบบ recursive (os.walk) เพราะไฟล์ Creator_List ฉบับสมบูรณ์ของบางเดือน
    # อาจถูกย้ายไปเก็บในโฟลเดอร์ย่อย (เช่น Data Affiliate/ครีเอเตอร์/) ไม่ใช่แค่ top-level
    # อ่านเฉพาะไฟล์ Creator_List เท่านั้น — ไฟล์ Video_List/Product_List/Live_List/
    # Core_Metrics ใช้ column layout ต่างกัน (col1 อาจเป็น video ID/product ID แทน GMV)
    # ถ้าอ่านปนกัน จะได้ยอด GMV บวก ID ตัวเลขยาวๆ เข้าไปด้วย ทำให้ยอดพังเป็นเลขมหาศาล
    all_files = []
    for root, _dirs, files in os.walk(AFI_DIR):
        for f in files:
            if f.endswith('.xlsx') and not f.startswith(('~', '.')) and 'Creator_List' in f:
                all_files.append(str(Path(root) / f))

    def month_bounds(i):
        mo = (10 + i) % 12 + 1
        yr = 2025 + (10 + i) // 12
        first = datetime.date(yr, mo, 1)
        last = (datetime.date(yr + (mo // 12), mo % 12 + 1, 1) - datetime.timedelta(days=1))
        return first, last

    def parse_range(fname):
        # หาช่วงวันที่ในชื่อไฟล์ "YYYYMMDD-YYYYMMDD"
        m = re.search(r'(20\d{6})-(20\d{6})', fname)
        if not m: return None
        try:
            s = datetime.datetime.strptime(m.group(1), '%Y%m%d').date()
            e = datetime.datetime.strptime(m.group(2), '%Y%m%d').date()
            return s, e
        except Exception:
            return None

    # เลือก "1 ไฟล์ต่อเดือน" คือไฟล์ที่ช่วงวันที่ครอบคลุม (overlap) เดือนนั้นมากที่สุด
    # (ไม่ใช่แค่ end-date ล่าสุด — เพราะไฟล์สัปดาห์สุดท้ายเช่น 20260625-20260701 จะมี
    # end-date ใหม่กว่าไฟล์เต็มเดือน 20260601-20260630 ทั้งที่คลุมข้อมูลเดือนนั้นน้อยกว่ามาก)
    # แทนที่จะไล่ประมวลผลทุกไฟล์ของเดือนเดียวกันแล้ว overwrite ทีละครีเอเตอร์
    # — วิธีเดิมทำให้ครีเอเตอร์ที่หายไปจากไฟล์ใหม่กว่า (แต่มีอยู่ในไฟล์เก่า) ค้างค่าผิดๆ ไว้
    best_per_month = {}   # mi -> (fp, overlap_days, end_date, mtime)
    for fp in all_files:
        fname = os.path.basename(fp)
        mi = detect_mi(fname)
        if mi is None: continue
        rng = parse_range(fname)
        if not rng: continue
        s, e = rng
        tfirst, tlast = month_bounds(mi)
        overlap = (min(e, tlast) - max(s, tfirst)).days + 1
        if overlap <= 0: continue
        # tie-break ชั้นที่ 3 = mtime ใหม่สุด: ช่วงวันที่เดียวกันถูกโหลดซ้ำหลายรอบต่อวัน
        # (top-level + Data Affiliate/ครีเอเตอร์/*__YYYYMMDD_HHMMSS.xlsx) และ export
        # รอบหลังมียอดคืนสินค้าอัปเดตแล้ว → ไฟล์ขนาดเท่ากันแต่ checksum ต่างกัน
        # ถ้าไม่เทียบ mtime ผู้ชนะจะขึ้นกับลำดับ os.walk (top-level มาก่อน = ของเก่ากว่า)
        # ทำให้ตัวเลขบนแดชบอร์ดสลับไปมาระหว่าง export สองรอบในวันเดียวกัน
        try: mt = os.path.getmtime(fp)
        except OSError: mt = 0
        cur = best_per_month.get(mi)
        if cur is None or (overlap, e, mt) > (cur[1], cur[2], cur[3]):
            best_per_month[mi] = (fp, overlap, e, mt)

    xlsx_files = sorted(v[0] for v in best_per_month.values())

    # pass 1: หาเดือนล่าสุดเพื่อกำหนดจำนวนเดือน (อย่างน้อยถึง พค.69 = index 6)
    max_idx = 6
    for f in xlsx_files:
        mi = detect_mi(os.path.basename(f))
        if mi is not None:
            max_idx = max(max_idx, mi)
    MONTH_ORDER = [idx_to_label(i) for i in range(max_idx + 1)]

    c_gmv  = defaultdict(lambda: [None]*len(MONTH_ORDER))
    c_net  = defaultdict(lambda: [None]*len(MONTH_ORDER))
    c_comm = defaultdict(lambda: [None]*len(MONTH_ORDER))
    c_ord  = defaultdict(lambda: [None]*len(MONTH_ORDER))
    c_ret  = defaultdict(lambda: [None]*len(MONTH_ORDER))

    # เก็บช่วงวัน (start_day-end_day) ของไฟล์ที่เลือกใช้ต่อเดือน — ใช้ทำ label
    # แบบ "มิ.ย. (1-30)" / "ก.ค. (1-5)" ให้ตรงกับ format เดิมที่เคยแก้ด้วยมือ
    day_range = {}
    for fp in xlsx_files:
        fname = os.path.basename(fp)
        mi = detect_mi(fname)
        if mi is not None:
            rng = parse_range(fname)
            if rng:
                s, e = rng
                tfirst, tlast = month_bounds(mi)
                ds = max(s, tfirst).day
                de = min(e, tlast).day
                # หมายเหตุ: แสดง (start-end) ทุกเดือนที่มีไฟล์จริง (ทั้งเดือนเต็ม/ไม่เต็ม)
                # เพื่อความชัดเจนของช่วงข้อมูล — ต่างจาก format เดิมที่เคยแก้ด้วยมือซึ่งซ่อน
                # suffix นี้ไว้เฉพาะเดือนเก่าๆ อย่างไม่สม่ำเสมอ (บาง full month มี บางอันไม่มี)
                day_range[mi] = (ds, de)

    # ── หา column gmv/ret/orders/comm จาก "ชื่อ header จริง" ในแถวแรกของไฟล์
    #    (ห้ามใช้ตำแหน่ง column ตายตัวเด็ดขาด — TikTok มีอย่างน้อย 2 format ที่
    #    ตำแหน่ง column ไม่ตรงกัน: "Transaction_Analysis_Creator_List_*" (เก่า)
    #    vs "Creator_List_*" (ใหม่) ถ้า hardcode ตำแหน่งจะได้ net/comm ผิดทันที
    #    ที่ format เปลี่ยน (บั๊คที่เคยเกิดจริง: commD เพี้ยนเป็นเลขหลักหน่วย,
    #    netD สูงกว่า gmvD)
    def find_col(header_row, candidates):
        """หา column index จาก header โดย match แบบ EXACT string เท่านั้น (ไม่ใช่ substring)
           เพราะ format ใหม่มี column คอมมิชชั่นหลายตัวที่ชื่อคล้ายกันมาก เช่น
           'ค่าคอมมิชชั่นโดยประมาณของการร่วมงานแบบกำหนดเป้าหมาย' ซึ่งไม่ใช่ column ที่ต้องการ"""
        for i, h in enumerate(header_row):
            h = str(h).strip() if pd.notna(h) else ''
            if h in candidates:
                return i
        return None

    GMV_HDRS  = ['GMV จากแอฟฟิลิเอต', 'GMV จากครีเอเตอร์']
    RET_HDRS  = ['GMV ของการคืนเงินจากแอฟฟิลิเอต', 'การคืนเงิน']
    ORD_HDRS  = ['คำสั่งซื้อแอฟฟิลิเอต', 'คำสั่งซื้อที่ระบุแหล่งที่มา']
    COMM_HDRS = ['ค่าคอมมิชชั่นโดยประมาณ']

    for fp in xlsx_files:
        fname = os.path.basename(fp)
        mi = detect_mi(fname)
        if mi is None: log(f'  WARNING: ไม่รู้เดือนของ {fname}'); continue
        try:
            df = pd.read_excel(fp, header=None)
            header_row = df.iloc[0].tolist() if len(df) else []
            col_gmv  = find_col(header_row, GMV_HDRS)
            col_ret  = find_col(header_row, RET_HDRS)
            col_ord  = find_col(header_row, ORD_HDRS)
            col_comm = find_col(header_row, COMM_HDRS)
            if col_gmv is None:
                err(f'  ERROR {fname}: หา column GMV ไม่เจอในแถว header (format ไม่รู้จัก) — ข้ามไฟล์นี้ทั้งไฟล์')
                continue
            if col_ret is None or col_ord is None or col_comm is None:
                log(f'  WARNING: {fname} หา column ไม่ครบ (ret={col_ret} ord={col_ord} comm={col_comm}) — ที่ขาดจะนับเป็น 0')
            cnt = 0
            for _, row in df.iterrows():
                name = str(row.iloc[0]).strip().lstrip('@') if pd.notna(row.iloc[0]) else ''
                if not name or name in ['nan','Creator','ชื่อครีเอเตอร์'] or 'Unnamed' in name: continue
                try:
                    def pn(v): return parse_num(v) if pd.notna(v) else 0
                    gmv  = pn(row.iloc[col_gmv])
                    ret  = pn(row.iloc[col_ret])  if col_ret  is not None else 0
                    ordn = pn(row.iloc[col_ord])  if col_ord  is not None else 0
                    comm = pn(row.iloc[col_comm]) if col_comm is not None else 0
                    # sanity guard: ยอด GMV ต่อครีเอเตอร์ต่อเดือนจริงไม่เคยเกินหลักล้านบาท
                    # ถ้าเจอเลขมหาศาล (เช่น video ID/product ID หลุดเข้ามา) ให้ข้ามแถวนี้ทิ้ง
                    if gmv > 10_000_000 or comm > 10_000_000:
                        log(f'  WARNING: ข้ามแถวผิดปกติใน {fname} name={name!r} gmv={gmv} comm={comm}')
                        continue
                    if gmv > 0:
                        c_gmv[name][mi]  = int(gmv)
                        c_net[name][mi]  = int(gmv - ret)
                        c_comm[name][mi] = int(comm)
                        c_ord[name][mi]  = int(ordn)
                        c_ret[name][mi]  = int(ret)
                        cnt += 1
                except: pass
            log(f'  {fname} → {MONTH_ORDER[mi]}: {cnt} creators (col gmv={col_gmv} ret={col_ret} ord={col_ord} comm={col_comm})')
        except Exception as e:
            err(f'  ERROR {fname}: {e}')

    creators = []
    for name in set(c_gmv.keys()):
        mn = c_gmv[name]
        total = sum(v for v in mn if v)
        if not total: continue
        tot_ret  = sum(v for v in c_ret[name]  if v)
        tot_comm = sum(v for v in c_comm[name] if v)
        tot_ord  = sum(v for v in c_ord[name]  if v)
        creators.append({
            'n': name, 't': total, 'ma': sum(1 for v in mn if v), 'mn': mn,
            'returns': tot_ret, 'net': total - tot_ret, 'comm': tot_comm,
            'orders': tot_ord,
            'comm_rate': round(tot_comm / total * 100, 1) if total else 0,
        })
    # tie-break ด้วยชื่อ: c_gmv เป็น set การวนจึงสลับทุกครั้งที่รัน (PYTHONHASHSEED)
    # sort เสถียร แถวที่ยอดเท่ากันเลยสลับที่กันทุกรอบ → CREATORS/CREATOR_MONTHS
    # มี diff ~2,150 บรรทัดทั้งที่ตัวเลขไม่เปลี่ยน แล้วไปติด commit ของงานอื่น (29 ต.ค. 69)
    creators.sort(key=lambda x: (-x['t'], x['n']))

    gmvD  = [sum(c_gmv[c['n']][i]  or 0 for c in creators) for i in range(len(MONTH_ORDER))]
    netD  = [sum(c_net[c['n']][i]  or 0 for c in creators) for i in range(len(MONTH_ORDER))]
    commD = [sum(c_comm[c['n']][i] or 0 for c in creators) for i in range(len(MONTH_ORDER))]
    crD   = [sum(1 for c in creators if (c_gmv[c['n']][i] or 0) > 0) for i in range(len(MONTH_ORDER))]

    log(f'  Affiliate: {len(creators)} creators')
    log(f'  gmvD ={gmvD}')
    log(f'  netD ={netD}   ← ตรวจว่า net ≤ gmv ทุกเดือน')
    log(f'  commD={commD}')

    # ── สร้างชุดข้อมูลพร้อมเขียนลง HTML โดยตรง (ตรงกับชื่อตัวแปรจริงใน
    #    WIBWUB_Affiliate_Dashboard.html: AF_MO/AF_GMV/AF_NET/AF_COM/AF_CR
    #    (เริ่มนับที่ ม.ค. ของปีปัจจุบัน) และ CREATORS/CREATOR_MONTHS
    #    (เริ่มนับที่ มี.ค. ของปีปัจจุบัน) — ป้องกันบัคเดิมที่สคริปต์เขียนไปยัง
    #    ชื่อตัวแปรเก่า (gmvD/netD/commD/crD/months/raw) ที่ไม่มีอยู่จริงในไฟล์
    #    ทำให้ re.sub ไม่เจอ match แล้วไม่อัปเดตอะไรเลยแบบเงียบๆ ทุกเดือน
    THAI_M = {1:'ม.ค.',2:'ก.พ.',3:'มี.ค.',4:'เม.ย.',5:'พ.ค.',6:'มิ.ย.',
              7:'ก.ค.',8:'ส.ค.',9:'ก.ย.',10:'ต.ค.',11:'พ.ย.',12:'ธ.ค.'}
    cur_year = datetime.datetime.now().year
    jan_idx = ym_to_idx(cur_year, 1)
    mar_idx = ym_to_idx(cur_year, 3)

    af_mo = []
    for i in range(max(jan_idx, 0), len(MONTH_ORDER)):
        mo = (10 + i) % 12 + 1
        lbl = THAI_M[mo]
        if i in day_range:
            lbl += f' ({day_range[i][0]}-{day_range[i][1]})'
        af_mo.append(lbl)
    af_gmv = gmvD[max(jan_idx, 0):]
    af_net = netD[max(jan_idx, 0):]
    af_com = commD[max(jan_idx, 0):]
    af_cr  = crD[max(jan_idx, 0):]

    creators_out = [{
        'name': c['n'], 'gmv': c['t'], 'returns': c['returns'], 'net': c['net'],
        'comm': c['comm'], 'orders': c['orders'], 'comm_rate': c['comm_rate'],
    } for c in creators if c['t'] >= 1000]

    creator_months_out = {
        c['n']: [v or 0 for v in c['mn'][max(mar_idx, 0):]] for c in creators
    }

    return {'months': MONTH_ORDER, 'gmvD': gmvD, 'netD': netD,
            'commD': commD, 'crD': crD, 'creators': creators,
            'AF_MO': af_mo, 'AF_GMV': af_gmv, 'AF_NET': af_net,
            'AF_COM': af_com, 'AF_CR': af_cr,
            'CREATORS': creators_out, 'CREATOR_MONTHS': creator_months_out}

# ═════════════════════════════════════════════════════════════════════════════
# STEP 4: Process TikTok Content
# ═════════════════════════════════════════════════════════════════════════════
def process_tiktok_content(rows):
    log('[STEP 4] Process TikTok Content...')
    hdr = None; data_start = 0
    for i, row in enumerate(rows):
        joined = ' '.join(row).lower()
        if ('view' in joined or 'วิว' in joined) and ('pillar' in joined or 'content' in joined):
            hdr = row; data_start = i+1; break
    if not hdr: log('  WARNING: header ไม่พบใน TikTok Content sheet'); return []

    def ci(kws, exclude=()):
        for j, h in enumerate(hdr):
            if j in exclude: continue
            if any(k in h.lower().strip() for k in kws): return j
        return None

    # หมายเหตุ: ชีตนี้ไม่มีคอลัมน์ day/month แยกต่างหาก — มีแค่คอลัมน์ DATE (เช่น "4/3/26")
    # ต้อง parse day/month จาก lbl เอาเอง ห้ามหาคอลัมน์ day/month แยก (จะได้ None เสมอ -> 0 ทุกแถว)
    c_lbl=ci(['วันที่','lbl','date'])
    c_pil=ci(['pillar','category'])
    # ต้อง exclude คอลัมน์ของ c_pil ก่อนหา c_con เพราะ header "Content Pillars"
    # เองก็มีคำว่า "content" อยู่ในตัว ถ้าไม่ exclude จะจับคอลัมน์ pillar ซ้ำ (bug เดิม)
    c_con=ci(['content','caption'], exclude={c_pil} if c_pil is not None else set())
    c_v=ci(['view','วิว'])
    c_love=ci(['love','like'])
    c_com=ci(['comment']); c_sha=ci(['share']); c_sav=ci(['save'])
    c_ret=ci(['ret','retention']); c_wat=ci(['watch','duration'])
    # "Engagement Rate %" คือคอลัมน์ ER จริง (ไม่ใช่ eng total) — ไม่มีคอลัมน์ eng total ในชีต
    # ต้องคำนวณ eng = love+comment+share+save เอง (ห้ามอ่านจากคอลัมน์ 'eng'/'engagement'
    # เพราะจะไปจับคอลัมน์ "Engagement Rate %" ผิด ๆ)
    c_er=ci(['er','rate'])
    c_url=ci(['url','tiktok.com','link','คลิป'])

    def gv(row, c): return row[c] if c is not None and c < len(row) else ''

    PILLAR_KEYWORDS = [
        ('KNOWLEDGE', 'Knowledge'), ('REVIEW', 'Review'), ('TESTIM', 'Review'),
        ('SALE', 'Sale'), ('LIFESTYLE', 'Lifestyle'), ('BRAND EXPERT', 'Brand Expert'),
        ('INTERVIEW', 'Interview'), ('AWARENESS', 'Awareness'),
    ]
    def map_pillar(raw):
        up = (raw or '').upper()
        for kw, mapped in PILLAR_KEYWORDS:
            if kw in up: return mapped
        return 'Other'

    today = datetime.date.today()

    # ── ยกเว้นด่าน off_dates เป็นรายคลิป ───────────────────────────────────
    # บางแถวลิงก์คลิปในชีตชี้ไปคลิปเก่าคนละตัว (ก๊อปลิงก์ผิด) แต่ป้ายวันที่ถูกแล้ว
    # เจ้าของชีตตรวจแล้วและสั่งให้ข้ามไป (9 พ.ย. 69) ไม่ต้องเตือนซ้ำทุกรอบ
    # คีย์เป็น video id เพื่อให้แคบที่สุด — ถ้าทีมแก้ลิงก์ให้ถูก คำเตือนกลับมาเอง
    # และด่านแรก (วันที่เลยวันนี้ = ผิดรูปแบบ) **ไม่ถูกยกเว้น** ยังเตือนทุกกรณี
    #   7129377558268890394 = แถว 89 ป้าย 27/6/26 ลิงก์ชี้คลิป 8 ส.ค. 2022
    DATE_CHECK_SKIP_VIDS = {'7129377558268890394'}

    def vid_date(url):
        """เวลาโพสต์จริงจาก video id ในลิงก์ (32 บิตสูงของ id = unix ts) หรือ None"""
        m = re.search(r'/video/(\d+)', str(url or ''))
        if not m:
            return None
        try:
            ts = int(m.group(1)) >> 32
            return (datetime.datetime.utcfromtimestamp(ts) + datetime.timedelta(hours=7)).date()
        except Exception:
            return None

    posts = []
    bad_dates, off_dates = [], []
    for row in rows[data_start:]:
        if len(row) < 3: continue
        try:
            v = int(parse_num(gv(row, c_v)))
            lbl = gv(row, c_lbl).strip()
            if not v and not lbl: continue
            dm = re.match(r'^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?', lbl)
            day, month = (int(dm.group(1)), int(dm.group(2))) if dm else (0, 0)
            # ── ด่านวันที่ผิดรูปแบบ (เพิ่ม 8 พ.ย. 69) ───────────────────────
            # 6 พ.ย. 69 คอลัมน์ A ของ 3 แถว พ.ย. ถูกเขียนเป็น M/D/Y (ชีต locale
            # en_US + USER_ENTERED) จึงอ่านได้เป็น 11 ม.ค./ก.พ./เม.ย. แล้วคลิป
            # เดือน พ.ย. ไปโผล่ในเดือนอื่น **เงียบ ๆ** ไม่มีใครรู้ 2 วัน
            # จากนี้: อ่านได้เป็นวันที่ที่เลยวันนี้ = ผิดรูปแบบแน่ -> เตือนดัง ๆ
            # แล้วไม่เอาแถวนั้นเข้าเดือนที่ผิด (ดีกว่าปล่อยเข้าไปแบบเงียบ)
            if dm and dm.group(3):
                yr = int(dm.group(3))
                yr += 2000 if yr < 100 else 0
                try:
                    d_lbl = datetime.date(yr, month, day)
                except ValueError:
                    d_lbl = None
                if d_lbl is None or d_lbl > today:
                    bad_dates.append(lbl)
                    continue
                # ด่านที่สอง: เทียบกับเวลาจริงของคลิป — จับการสลับวัน/เดือนได้
                # แม้วันที่จะยังอยู่ในอดีต (ซึ่งด่านแรกจับไม่ได้)
                # ยอมให้คลาดกัน 1 วันเพราะทีมกรอกมือคร่อมเที่ยงคืนอยู่หลายแถว
                _u = str(gv(row, c_url) or '')
                _m = re.search(r'/video/(\d+)', _u)
                _skip = bool(_m) and _m.group(1) in DATE_CHECK_SKIP_VIDS
                d_real = vid_date(_u)
                if d_real and not _skip and abs((d_lbl - d_real).days) >= 2:
                    off_dates.append('%s (คลิปจริง %s)' % (lbl, d_real.strftime('%d/%m/%y')))
            pillar = map_pillar(gv(row, c_pil).strip())
            raw_content = gv(row, c_con).strip()
            love    = int(parse_num(gv(row,c_love)))
            comment = int(parse_num(gv(row,c_com)))
            share   = int(parse_num(gv(row,c_sha)))
            save    = int(parse_num(gv(row,c_sav)))
            posts.append({
                'lbl':  lbl,
                'day':  day,
                'month':month,
                'pillar':  pillar,
                'content': raw_content or f'[{pillar}]',
                'views':   v,
                'eng':     love + comment + share + save,
                'love':    love,
                'comment': comment,
                'share':   share,
                'save':    save,
                'ret':     float(parse_num(gv(row,c_ret))),
                'watch':   float(parse_num(gv(row,c_wat))),
                'er':      float(parse_num(gv(row,c_er))),
                'url':     gv(row,c_url).strip() or '#',
            })
        except: pass
    log(f'  TikTok Content: {len(posts)} posts')
    if bad_dates:
        log('  WARNING: วันที่ในคอลัมน์ A ผิดรูปแบบ %d แถว — ไม่นับเข้าเดือนใด: %s'
            % (len(bad_dates), ', '.join(bad_dates[:8])))
        log('           ต้นเหตุที่เจอมาก่อน: เขียนลงชีตเป็น M/D/Y (ชีต locale en_US)')
        log('           แก้ที่คอลัมน์ A ของแถวนั้นให้เป็นวันที่จริง แล้วรันใหม่')
    if off_dates:
        log('  WARNING: วันที่ไม่ตรงกับเวลาโพสต์จริงของคลิป %d แถว: %s'
            % (len(off_dates), ', '.join(off_dates[:8])))
    return posts

# ═════════════════════════════════════════════════════════════════════════════
# STEP 5: Process Shipnity (Sales_Dashboard)
# ═════════════════════════════════════════════════════════════════════════════
def process_shipnity():
    log('[STEP 5] Process Shipnity...')
    try:
        import openpyxl
    except ImportError:
        err('กรุณาติดตั้ง: pip3 install openpyxl --break-system-packages'); return None

    SHIP_DIR = BASE / 'Data Shipnity'
    if not SHIP_DIR.exists(): err(f'  Data Shipnity/ ไม่พบ'); return None

    def parse_date(v):
        if v is None: return None
        if isinstance(v, (datetime.datetime, datetime.date)):
            dt = v if isinstance(v, datetime.datetime) else datetime.datetime.combine(v, datetime.time())
            return dt.strftime('%Y-%m-%d')
        s = str(v).strip()
        for fmt in ['%d/%m/%Y %H:%M','%d/%m/%Y','%Y-%m-%d %H:%M:%S','%Y-%m-%d']:
            try: return datetime.datetime.strptime(s, fmt).strftime('%Y-%m-%d')
            except: pass
        return None

    CHANNEL_MAP = {'tiktok':'TikTok','tiktokshop':'TikTok','shopee':'Shopee',
                   'facebook':'Facebook','fb':'Facebook','lazada':'Lazada',
                   'line oa':'Line OA','line shopping':'Line Shopping',
                   'carcare':'Carcare','marketing':'Marketing','pos':'POS',
                   'website':'Website','เบิกของ':'เบิกของ'}
    CHANNELS = ["Carcare","Facebook","Lazada","Line OA","Line Shopping",
                "Marketing","POS","Shopee","TikTok","Website","เบิกของ"]
    CH_IDX = {c.lower(): i for i, c in enumerate(CHANNELS)}

    def norm_ch(raw):
        if not raw: return 'Other'
        r = str(raw).lower().strip()
        return CHANNEL_MAP.get(r, raw.strip())

    files = [f for f in glob.glob(str(SHIP_DIR / '*.xlsx'))
             if not os.path.basename(f).startswith('~')]
    agg = defaultdict(lambda: {'q':0, 's':0.0})
    product_set = set()
    order_seen = {}        # order_id → {d, ch, s} — ใช้ dedup order counts
    seen_order_prod = set()  # (order_id, name) — dedup ไฟล์ที่ซ้อนทับกัน

    for fp in sorted(files):
        wb = openpyxl.load_workbook(fp, data_only=True)
        ws = wb.active
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0: continue
            if not row or all(c is None for c in row[:6]): continue
            date_val = None
            for di in [19, 12, 11]:
                if di < len(row) and row[di]:
                    d = parse_date(row[di])
                    if d: date_val = d; break
            if not date_val: continue
            name = str(row[1]).strip() if row[1] else ''
            if not name: continue
            unit_price  = parse_num(row[2]) if len(row) > 2 and row[2] else 0
            qty         = int(parse_num(row[3])) if len(row) > 3 and row[3] else 1
            rev         = unit_price * max(1, qty)
            order_id    = str(row[4]).strip() if len(row) > 4 and row[4] else ''
            order_total = parse_num(row[5]) if len(row) > 5 and row[5] else 0
            ch          = norm_ch(str(row[15]).strip() if len(row) > 15 and row[15] else '')
            if rev <= 0: continue
            # FIX: dedup (order_id, product) เพื่อป้องกัน double-count จากไฟล์ที่ซ้อนทับกัน
            op_key = (order_id, name) if order_id else None
            if op_key and op_key in seen_order_prod: continue
            if op_key: seen_order_prod.add(op_key)
            agg[(date_val, name, ch)]['q'] += qty
            agg[(date_val, name, ch)]['s'] += rev
            product_set.add(name)
            # ติดตาม unique orders (dedup ด้วย order_id) สำหรับ order count + AOV
            if order_id and order_id not in order_seen and order_total > 0:
                order_seen[order_id] = {'d': date_val, 'ch': ch, 's': order_total}
        wb.close()

    products = sorted(product_set)
    PROD_IDX = {p: i for i, p in enumerate(products)}
    lines = []
    for (date, prod, ch), vals in sorted(agg.items()):
        p_i = PROD_IDX.get(prod)
        ch_l = ch.lower()
        c_i  = CH_IDX.get(ch_l)
        if c_i is None:
            c_i = len(CHANNELS); CHANNELS.append(ch); CH_IDX[ch_l] = c_i
        if p_i is None: continue
        lines.append({'d': date, 'p': p_i, 'c': c_i,
                      'q': vals['q'], 's': round(vals['s'], 2)})
    lines.sort(key=lambda x: x['d'])

    # สร้าง order_counts: [{d, c, n, r}] เพื่อให้ JS คำนวณ total_orders และ AOV ได้ถูกต้อง
    oc_agg = {}
    for oid, info in order_seen.items():
        ch_l = info['ch'].lower()
        c_i  = CH_IDX.get(ch_l)
        if c_i is None:
            c_i = len(CHANNELS); CHANNELS.append(info['ch']); CH_IDX[ch_l] = c_i
        key = (info['d'], c_i)
        if key not in oc_agg:
            oc_agg[key] = {'n': 0, 'r': 0.0}
        oc_agg[key]['n'] += 1
        oc_agg[key]['r'] += info['s']
    order_counts = [{'d': d, 'c': c, 'n': v['n'], 'r': round(v['r'], 2)}
                    for (d, c), v in sorted(oc_agg.items())]

    raw = {'date_min': lines[0]['d'] if lines else '',
           'date_max': lines[-1]['d'] if lines else '',
           'channels': CHANNELS, 'products': products,
           'lines': lines, 'order_counts': order_counts}
    log(f'  Shipnity: {len(lines)} lines, {len(order_counts)} order-day-ch groups, {raw["date_min"]} → {raw["date_max"]}')
    return raw

# ═════════════════════════════════════════════════════════════════════════════
# STEP 6: Update HTML Files
# ═════════════════════════════════════════════════════════════════════════════
def update_html(sales, aff, posts, shipnity):
    log('[STEP 6] Update HTML files...')
    # TK/LZ_CANCEL_PCT เพิ่มเข้ามา 3 ธ.ค. 69 — เดิมไม่มีใครเขียน ค้างที่ ต.ค. และ LZ
    # ก.ค.-ต.ค. เป็น 21.92 ซ้ำกัน 4 เดือน · คอลัมน์ยืนยันจากหัวชีตจริง:
    # tiktok 17=จำนวน order 18=ยกเลิก order 19=% · lazada 8/9/10 ชุดเดียวกัน
    # (หมายเหตุเก่าที่ว่า "คอลัมน์ 5 ของ TikTok คือ Gross GMV" ยังจริง — แต่ตอนนี้
    #  parse_tiktok อ่าน g(19) ไม่ใช่ g(5) แล้ว)
    SALES_ARRS = ['SH_REV','SH_ORD','SH_CANCEL_PCT','TK_REV','TK_ORD',
                  'TK_CANCEL_PCT','LZ_CANCEL_PCT',
                  'TK_ADSSPEND','TK_FEECOMM','LZ_REV','LZ_ORD','LZ_COST_PCT',
                  # เพิ่ม 2 ธ.ค. 69 — ก่อนหน้านี้ 6 ตัวนี้ไม่มีใครเขียน เลยค้างที่ ต.ค.
                  'SH_ADS','SH_FEE','SH_NEW','SH_OLD','TK_NEW','TK_OLD']

    # A. Dashboard + Mobile — อัปเดต Sales arrays พร้อมกัน
    if sales:
        THAI_M = {1:'ม.ค.',2:'ก.พ.',3:'มี.ค.',4:'เม.ย.',5:'พ.ค.',6:'มิ.ย.',
                  7:'ก.ค.',8:'ส.ค.',9:'ก.ย.',10:'ต.ค.',11:'พ.ย.',12:'ธ.ค.'}
        _now = datetime.datetime.now()
        badge_str = f'อัปเดต {_now.day} {THAI_M[_now.month]} {_now.year + 543}'
        for fname in ['WIBWUB_Dashboard.html', 'WIBWUB_Mobile.html']:
            fp = BASE / fname
            if not fp.exists(): log(f'  SKIP {fname}'); continue
            html = fp.read_text(encoding='utf-8')
            # กันไม่ให้จำนวนเดือนของ M5/Sales arrays "หด" กลับ (เช่น fetch รอบนี้
            # ตรวจเจอแค่ 5 เดือน ทั้งที่ของเดิมมี 7 เดือนแล้ว) — เคยเกิดจริง
            # (สคริปต์รันตอนที่ยังไม่เห็นข้อมูล มิ.ย./ก.ค. ใน Sheet ครบ) แล้วเขียน
            # ทับ M5+ทุก array ด้วยความยาวสั้นกว่าเดิม ลบข้อมูล มิ.ย./ก.ค. ที่กู้คืนไว้แล้วหายไปหมด
            old_m5 = extract_arr(html, 'M5')
            n_new = len(sales['M4'])
            n_old = len(old_m5) if old_m5 else 0
            months_shrunk = bool(old_m5) and n_new < n_old
            if months_shrunk:
                log(f'  ⚠️  {fname}: fetch ใหม่มีแค่ {n_new} เดือน แต่ของเดิมมี {n_old} เดือน '
                    f'({old_m5}) — ข้าม M5+sales arrays ทั้งหมดของไฟล์นี้รอบนี้ (ป้องกันข้อมูลหาย)')
            else:
                # M5 คือตัวแปร month labels ใน Dashboard/Mobile (ไม่ใช่ M4)
                if 'M5' in html:
                    html = replace_arr(html, 'M5', sales['M4'], qs=True)
                for k in SALES_ARRS:
                    if k in html:
                        new_vals = sales[k]
                        old_vals = extract_arr(html, k)
                        if old_vals and len(new_vals) < len(old_vals):
                            # เผื่อ array นี้ยาวสั้นกว่าเดิมแม้ M5 จะไม่หด (ไม่ควรเกิด แต่กันไว้)
                            log(f'  ⚠️  {k}: fetch ใหม่มีแค่ {len(new_vals)} รายการ แต่ของเดิมมี '
                                f'{len(old_vals)} รายการ — ข้าม (ป้องกันข้อมูลหาย)')
                            continue
                        if old_vals and len(old_vals) <= len(new_vals):
                            merged = []
                            for i, nv in enumerate(new_vals):
                                if i < len(old_vals):
                                    ov = old_vals[i]
                                    # กัน fetch fail บางส่วน (เช่น Sheet เข้าไม่ได้ชั่วคราว) เขียน 0
                                    # ทับข้อมูลจริงที่มีอยู่แล้ว — ถ้าค่าใหม่เป็น 0 แต่ค่าเดิมไม่ใช่ 0/None
                                    # ให้คงค่าเดิมไว้แทน (revenue สะสมไม่ควรลดกลับไป 0 กลางเดือน)
                                    if nv == 0 and ov not in (0, None):
                                        merged.append(ov)
                                        log(f'  ⚠️  {k}[{i}] ({sales["M4"][i]}): ได้ 0 จาก fetch แต่ของเดิมคือ {ov} — คงค่าเดิมไว้ (ป้องกันข้อมูลหาย)')
                                    else:
                                        merged.append(nv)
                                else:
                                    # เดือนใหม่ที่เพิ่มเข้ามาต่อท้าย (ของเดิมไม่มี ไม่ต้อง merge)
                                    merged.append(nv)
                            html = replace_arr(html, k, merged)
                        else:
                            html = replace_arr(html, k, new_vals)
            # อัปเดต badge "อัปเดต D MMM YYYY" ใน header ให้ตรงกับวันที่รันจริง
            # (เดิม hardcode ไว้ตอนสร้างไฟล์ ไม่เคยถูกแตะโดยสคริปต์นี้มาก่อน — ทำให้ badge ค้างวันเก่า)
            html = re.sub(
                r'(id="dash-updated"[^>]*>)อัปเดต \d{1,2} \S+ \d{4}',
                rf'\g<1>{badge_str}',
                html
            )
            # อัปเดต KPI sub-label 2 จุดใน section #products ("ม.ค. – D ก.ย. YYYY" และ
            # "ข้อมูลจาก Shipnity ม.ค.–D ก.ย.") ให้ตรงกับวันที่ fetch สำเร็จจริง (ตัวเดียวกับ
            # badge_str/_now ด้านบน) — เดิม 2 สตริงนี้ hardcode แยกจาก dash-updated โดยสิ้นเชิง
            # (grep ยืนยันว่า wibwub_update.py ไม่เคยแตะ pattern "ม.ค. – " หรือ "Shipnity ม.ค" มาก่อน)
            # ทำให้ค้างวันเก่าเงียบๆ แม้ badge บนสุดจะอัปเดตถูกต้องแล้วก็ตาม (บั๊กที่เคยเกิดจริง
            # กับ dashboard อื่นๆ ใน WIBWUB — ดู skill "wibwub-avoid-stale-hardcoded-labels")
            end_lbl = f'{_now.day} {THAI_M[_now.month]}'
            html = re.sub(
                r'(class="kpi-sub neutral">)ม\.ค\.\s*–\s*\d{1,2}\s*\S+\s*\d{4}(?=</div>)',
                rf'\g<1>ม.ค. – {end_lbl} {_now.year + 543}',
                html
            )
            html = re.sub(
                r'(ข้อมูลจาก Shipnity ม\.ค\.)–\d{1,2}\s*\S+(?=</div>)',
                rf'\g<1>–{end_lbl}',
                html
            )
            write_if_changed(fp, html, fname)

    # B. Affiliate Dashboard
    # หมายเหตุ: ตัวแปรจริงในไฟล์คือ AF_MO/AF_GMV/AF_NET/AF_COM/AF_CR (KPI trend)
    # และ CREATORS/CREATOR_MONTHS (ตาราง creator) — ไม่ใช่ gmvD/netD/commD/crD/months/raw
    # ที่เคยเขียนผิดมาก่อน (เป็นสาเหตุที่ข้อมูล affiliate ไม่เคยถูกอัปเดตโดยอัตโนมัติ)
    if aff:
        fp = BASE / 'WIBWUB_Affiliate_Dashboard.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')

            # B1. KPI trend arrays (Jan-indexed)
            html = replace_arr(html, 'AF_MO',  aff['AF_MO'],  qs=True)
            html = replace_arr(html, 'AF_GMV', aff['AF_GMV'])
            html = replace_arr(html, 'AF_NET', aff['AF_NET'])
            html = replace_arr(html, 'AF_COM', aff['AF_COM'])
            html = replace_arr(html, 'AF_CR',  aff['AF_CR'])

            # B2. CREATORS (creator totals table)
            def esc(s):
                return str(s).replace('\\', '\\\\').replace('"', '\\"')
            creators_js = ',\n'.join(
                '  {name:"'+esc(c['name'])+'",gmv:'+str(c['gmv'])+',returns:'+str(c['returns'])
                +',net:'+str(c['net'])+',comm:'+str(c['comm'])+',orders:'+str(c['orders'])
                +',comm_rate:'+str(c['comm_rate'])+'}'
                for c in aff['CREATORS']
            )
            creators_block = 'const CREATORS = [\n' + creators_js + '\n];'
            # ใช้ lambda เป็น repl กัน re.sub ตีความ backslash ในชื่อ creator เป็น escape sequence
            html = re.sub(r'const CREATORS\s*=\s*\[[\s\S]*?\];', lambda m: creators_block, html)

            # B3. CREATOR_MONTHS (per-creator per-month GMV, Mar-indexed)
            def esc_key(s):
                return str(s).replace('\\', '\\\\').replace("'", "\\'")
            cm_js = ',\n'.join(
                "  '"+esc_key(name)+"':["+','.join(str(v) for v in months)+']'
                for name, months in aff['CREATOR_MONTHS'].items()
            )
            cm_block = 'const CREATOR_MONTHS = {\n' + cm_js + '\n};'
            html = re.sub(r'const CREATOR_MONTHS\s*=\s*\{[\s\S]*?\};', lambda m: cm_block, html)

            write_if_changed(fp, html, 'WIBWUB_Affiliate_Dashboard.html')

    # B1b. Bump cache-busting version บน iframe ที่ WIBWUB_Dashboard.html ใช้ฝัง Affiliate Dashboard
    # (ป้องกันปัญหา: แก้ WIBWUB_Affiliate_Dashboard.html แล้ว แต่ iframe หลักยังแคชโค้ดเก่าเพราะ ?v= ไม่เคยเปลี่ยน)
    if aff:
        fp = BASE / 'WIBWUB_Dashboard.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')
            m = re.search(r'WIBWUB_Affiliate_Dashboard\.html\?v=(\d+)', html)
            if m:
                old_v = int(m.group(1)); new_v = old_v + 1
                html = html.replace(f'WIBWUB_Affiliate_Dashboard.html?v={old_v}',
                                     f'WIBWUB_Affiliate_Dashboard.html?v={new_v}')
                write_if_changed(fp, html, 'WIBWUB_Dashboard.html (affiliate iframe cache-bust)')
                log(f'  ✅ Affiliate iframe cache-bust: v{old_v} → v{new_v}')
            else:
                log('  WARNING: ไม่พบ WIBWUB_Affiliate_Dashboard.html?v=N pattern ใน WIBWUB_Dashboard.html — ข้าม cache-bust')

            # B1c. AF_SUM — สรุป affiliate สำหรับการ์ด KPI 4 ใบบนหน้า Dashboard (3 ธ.ค. 2569)
            # เดิมการ์ดพวกนี้ฝังตัวเลขไว้ในมาร์กอัปและค้างตั้งแต่ ส.ค. (฿4.46M ทั้งที่จริง ฿15.46M)
            g, nt, cm, mo = (aff.get('AF_GMV') or [], aff.get('AF_NET') or [],
                             aff.get('AF_COM') or [], aff.get('AF_MO') or [])
            if g:
                bi = max(range(len(g)), key=lambda i: g[i] or 0)
                tot = sum(x or 0 for x in g)
                af_sum = {
                    'total': round(tot), 'net': round(sum(x or 0 for x in nt)),
                    'comm': round(sum(x or 0 for x in cm)),
                    'best_label': mo[bi] if bi < len(mo) else '', 'best_gmv': round(g[bi] or 0),
                    'best_net': round(nt[bi] or 0) if bi < len(nt) else None,
                    'first_label': next((mo[i] for i, v in enumerate(g) if v), ''),
                    'last_label': next((mo[i] for i in range(len(g) - 1, -1, -1) if g[i]), ''),
                }
                blk = 'const AF_SUM = ' + json.dumps(af_sum, ensure_ascii=False, separators=(',', ':')) + ';'
                if re.search(r'const AF_SUM\s*=\s*\{[\s\S]*?\};', html):
                    html = re.sub(r'const AF_SUM\s*=\s*\{[\s\S]*?\};', lambda m: blk, html)
                    write_if_changed(fp, html, 'WIBWUB_Dashboard.html (AF_SUM)')
                else:
                    err('  WIBWUB_Dashboard.html: ไม่พบ const AF_SUM — การ์ด Affiliate จะไม่อัปเดต')

    # B2. Mobile — AFI arrays (ต้องตรงกับ Affiliate Dashboard เสมอ)
    if aff:
        fp = BASE / 'WIBWUB_Mobile.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')
            for k, v in [('AFI_GMV',aff['gmvD']),('AFI_NET',aff['netD']),('AFI_COMM',aff['commD'])]:
                repl_str = f'const {k}=['+','.join(str(x) for x in v)+']'
                html = re.sub(rf'const {k}\s*=\s*\[.*?\]', lambda m, s=repl_str: s, html)
            write_if_changed(fp, html, 'WIBWUB_Mobile.html (AFI arrays)')

    # C. TikTok Dashboard
    # Safety guard: ถ้า header/column detection พังอีกในอนาคต (เช่น sheet เปลี่ยนโครงสร้าง)
    # แล้ว day/month พาร์สไม่ออกเกือบทุกแถว ห้ามเขียนทับ ALL_POSTS เดิม (จะทำให้กราฟว่างเปล่าอีก)
    if posts:
        zero_dm = sum(1 for p in posts if p['day'] == 0 and p['month'] == 0)
        if len(posts) > 0 and zero_dm / len(posts) > 0.3:
            log(f'  WARNING: TikTok Content {zero_dm}/{len(posts)} posts มี day/month=0 '
                f'(ผิดปกติ — อาจเป็นเพราะ sheet เปลี่ยนโครงสร้าง) ข้ามการเขียน ALL_POSTS รอบนี้')
            posts = []
    if posts:
        def jsv(v):
            # หมายเหตุ: ต้อง escape \, ', \n, \r ทั้งหมดก่อนใส่ใน single-quoted JS string
            # literal — แคปชั่น TikTok มักมีการขึ้นบรรทัดใหม่จริง (raw newline) ซึ่งถ้าไม่ escape
            # จะทำให้ '<script>' ทั้งก้อนพัง (SyntaxError) และปุ่มเลือกเดือนกดไม่ได้ทั้งหมด —
            # บั๊กนี้เคยเกิดซ้ำมาแล้วหลายรอบ (823904a, 52c984a) เพราะ jsv() เดิม escape แค่ ' ตัวเดียว
            if isinstance(v, str):
                s = (v.replace('\\', '\\\\')
                      .replace("'", "\\'")
                      .replace('\r\n', '\\n')
                      .replace('\n', '\\n')
                      .replace('\r', '\\n'))
                return "'" + s + "'"
            return str(v)
        entries = ['  {' + ','.join(f'{k}:{jsv(p[k])}'
                   for k in ['lbl','day','month','pillar','content',
                              'views','eng','love','comment','share','save',
                              'ret','watch','er','url']) + '}'
                   for p in posts]
        new_block = 'ALL_POSTS = [\n' + ',\n'.join(entries) + '\n];'
        fp = BASE / 'WIBWUB_TikTok_Dashboard_v7.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')
            # หมายเหตุ: ต้องแมทช์ถึง "];" (ปิดอาเรย์จริง) ไม่ใช่แค่ "]" ตัวแรกที่เจอ
            # เพราะ entry บางอันมี content เป็น '[Awareness]', '[Interview]' ฯลฯ ที่มี ']'
            # อยู่ในสตริงเอง ถ้าใช้ [\s\S]*?\] เฉยๆ (lazy) มันจะไปตัดจบกลางอาเรย์ที่ ']'
            # ตัวแรกในสตริงเหล่านั้น ทำให้ไฟล์พังและ entry ที่เหลือ (รวมถึง object ถัดไป)
            # หลุดหายหรือเขียนทับผิดตำแหน่ง (สาเหตุของ regression ที่เคยเกิดซ้ำ)
            html = re.sub(r'ALL_POSTS\s*=\s*\[[\s\S]*?\]\s*;', lambda m: new_block, html)
            write_if_changed(fp, html, 'WIBWUB_TikTok_Dashboard_v7.html')

        # C2. แอปมือถือ — ALL_POSTS คนละสคีมากับ v7 (3 ธ.ค. 2569)
        # เดิมโค้ดเขียนแต่ v7 ทั้งที่ tiktok_content_update.py ประกาศ PAGES ไว้ 2 ไฟล์
        # (PAGES ถูกใช้แค่ "นับ" ก่อน/หลัง) คลิปในแอปมือถือเลยค้างที่ มี.ค.–ก.ค. เงียบ ๆ
        # สคีมา Mobile: {lbl, m, pillar, c, views, eng, ret, watch, er, url} — ไม่มี day/love/comment/share/save
        mob = ['  {' + ','.join([
            f"lbl:{jsv(str(p['day']))}", f"m:{p['month']}", f"pillar:{jsv(p['pillar'])}",
            f"c:{jsv(p['content'])}", f"views:{p['views']}", f"eng:{p['eng']}",
            f"ret:{p['ret']}", f"watch:{p['watch']}", f"er:{p['er']}", f"url:{jsv(p['url'])}"]) + '}'
            for p in posts]
        mob_block = 'const ALL_POSTS=[\n' + ',\n'.join(mob) + '\n];'
        fp = BASE / 'WIBWUB_Mobile.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')
            html2 = re.sub(r'const ALL_POSTS\s*=\s*\[[\s\S]*?\]\s*;', lambda m: mob_block, html, count=1)
            if html2 == html and 'const ALL_POSTS' not in html:
                err('  WIBWUB_Mobile.html: ไม่พบ const ALL_POSTS — ไม่ได้เขียนคลิปลงแอปมือถือ')
            else:
                write_if_changed(fp, html2, 'WIBWUB_Mobile.html (ALL_POSTS)')

        # C3. สรุปคลิปเดือนล่าสุด → การ์ด Social บนหน้า Dashboard (ไม่มี ALL_POSTS อยู่ในไฟล์นั้น)
        # เขียนเป็น const ก้อนเดียว ไม่ฝังตัวเลขใน HTML (กันค่าค้างแบบที่เคยเป็น)
        bym = {}
        for q in posts:
            if q.get('month'):
                bym.setdefault(q['month'], []).append(q)
        if bym:
            def stat(mo):
                g = bym[mo]
                v = sum(x['views'] or 0 for x in g); e = sum(x['eng'] or 0 for x in g)
                rets = [x['ret'] for x in g if x.get('ret')]
                return {'month': mo, 'posts': len(g), 'views': v, 'eng': e,
                        'er': round(e / v * 100, 2) if v else None,
                        'ret': round(sum(rets) / len(rets), 1) if rets else None}
            last = max(bym); prev = max((m for m in bym if m < last), default=None)
            # เดือนล่าสุดที่ "จบแล้ว" — การ์ดบนหน้า Social ใช้ตัวนี้เป็นตัวเลขหลัก
            # (เดือนปัจจุบันมีไม่กี่คลิป ถ้าเอามาโชว์จะดูเหมือนยอดตก)
            now_mo = datetime.datetime.now().month
            full = [m for m in bym if m != now_mo]
            tk_soc = {'last': stat(last), 'prev': stat(prev) if prev else None,
                      'last_full': stat(max(full)) if full else None,
                      'by_month': {str(m): stat(m) for m in sorted(bym)}}
            fp = BASE / 'WIBWUB_Dashboard.html'
            if fp.exists():
                html = fp.read_text(encoding='utf-8')
                blk = 'const TK_SOC = ' + json.dumps(tk_soc, ensure_ascii=False, separators=(',', ':')) + ';'
                if re.search(r'const TK_SOC\s*=\s*\{[\s\S]*?\};', html):
                    html = re.sub(r'const TK_SOC\s*=\s*\{[\s\S]*?\};', lambda m: blk, html)
                    write_if_changed(fp, html, 'WIBWUB_Dashboard.html (TK_SOC)')
                else:
                    err('  WIBWUB_Dashboard.html: ไม่พบ const TK_SOC — การ์ด Social จะไม่อัปเดต')

    # D. Sales Dashboard (Shipnity)
    if shipnity:
        fp = BASE / 'Data Shipnity' / 'Sales_Dashboard.html'
        if fp.exists():
            html = fp.read_text(encoding='utf-8')
            raw_js = json.dumps(shipnity, ensure_ascii=False, separators=(',', ':'))
            raw_block = f'const RAW = {raw_js};'
            html = re.sub(r'const RAW\s*=\s*\{[\s\S]*?\};', lambda m: raw_block, html)
            write_if_changed(fp, html, 'Sales_Dashboard.html')

# ═════════════════════════════════════════════════════════════════════════════
# STEP 7: Bump sw.js
# ═════════════════════════════════════════════════════════════════════════════
def bump_sw():
    log('[STEP 7] Bump sw.js...')
    fp = BASE / 'sw.js'
    if not fp.exists(): err(f'  sw.js ไม่พบ'); return
    content = fp.read_text(encoding='utf-8')
    m = re.search(r"const CACHE = 'wibwub-v(\d+)'", content)
    if not m: err('  CACHE pattern ไม่พบ'); return
    old_v, new_v = int(m.group(1)), int(m.group(1)) + 1
    fp.write_text(content.replace(f"'wibwub-v{old_v}'", f"'wibwub-v{new_v}'"), encoding='utf-8')
    log(f'  ✅ sw.js: v{old_v} → v{new_v}')

# ═════════════════════════════════════════════════════════════════════════════
# STEP 8: Git commit + push
# ═════════════════════════════════════════════════════════════════════════════
def git_push():
    log('[STEP 8] Git push...')
    files = ['WIBWUB_Mobile.html', 'WIBWUB_Dashboard.html',
             'WIBWUB_Affiliate_Dashboard.html', 'WIBWUB_TikTok_Dashboard_v7.html',
             'data Ads/WIBWUB_Ads_Dashboard.html',
             'Data Shipnity/Sales_Dashboard.html', 'sw.js',
             'Procurement_Dashboard.html']
    try:
        # ผ่าน gitw.py เท่านั้น (ดูเหตุผลใน update_stock.py — เคสกวาดไฟล์ 5 พ.ย. 69)
        gitw = [sys.executable, str(BASE / 'scripts' / 'gitw.py')]
        subprocess.run(gitw + ['add'] + files, cwd=str(BASE), check=True,
                       capture_output=True)
        diff = subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=str(BASE))
        if diff.returncode != 0:
            ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
            subprocess.run(gitw + ['-c', 'user.name=WIBWUB Bot',
                                   '-c', 'user.email=marketingwibwub@gmail.com',
                                   'commit', '-m', f'auto: update {ts}'],
                           cwd=str(BASE), check=True, capture_output=True)
        else:
            log('  Git: ไม่มีอะไรเปลี่ยนใหม่ให้ commit')

        # เดิม: ถ้ารอบนี้ไม่มีอะไรใหม่ให้ commit สคริปต์จะ return ทันทีโดยไม่เช็คว่า
        # local มี commit ที่ค้างไม่ได้ push อยู่หรือไม่ (เช่น commit ที่ทำด้วยมือ/
        # ผ่าน Claude นอกรอบ schedule) ทำให้ผู้ใช้ต้องมา push_now.command เองทุกครั้ง
        # แก้โดยเช็ค origin/main..HEAD ทุกรอบ แล้ว push ถ้ามี commit ค้างจริง
        subprocess.run(['git', 'fetch', 'origin', 'main'], cwd=str(BASE),
                       capture_output=True)
        ahead = subprocess.run(['git', 'rev-list', '--count', 'origin/main..HEAD'],
                               cwd=str(BASE), capture_output=True, text=True)
        n_ahead = ahead.stdout.strip() if ahead.returncode == 0 else ''
        if n_ahead and n_ahead != '0':
            r = subprocess.run(['git', 'push', 'origin', 'main'],
                               cwd=str(BASE), capture_output=True, text=True)
            if r.returncode == 0:
                log(f'  ✅ Git pushed ({n_ahead} commit)')
            else:
                err(f'  Git push failed: {r.stderr.strip()}')
        else:
            log('  Git: ไม่มีอะไรต้อง push (up to date กับ origin/main)')
    except subprocess.CalledProcessError as e:
        err(f'  Git error: {e}')
    except Exception as e:
        err(f'  Git error: {e}')

# ═════════════════════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    log('=' * 50)
    log('WIBWUB Auto-Update START')
    log('=' * 50)

    check_base()
    sheets    = read_sheets()
    sales     = process_sales(sheets)
    aff       = process_affiliate()
    posts     = process_tiktok_content(sheets.get('content', []))
    shipnity  = process_shipnity()

    update_html(sales, aff, posts, shipnity)
    bump_sw()
    git_push()

    log('=' * 50)
    log('WIBWUB Auto-Update DONE')
    log('=' * 50)
