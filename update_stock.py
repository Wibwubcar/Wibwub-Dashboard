#!/usr/bin/env python3
"""
update_stock.py — อัปเดต Procurement_Dashboard.html ด้วยข้อมูลสต๊อกล่าสุดจาก Shipnity
รับ input จาก Data Shipnity/stock_snapshot.json (stock/avail/reserved)
และ Data Shipnity/Data_DD-MM-YYYY.xlsx (order-level, ใช้คำนวณ sold7d/sold14d/burn)
Usage: python3 update_stock.py

สถานะ (status) ใหม่ 4 ระดับ อิงจาก "วันคงเหลือ" (avail ÷ burn):
  urgent (หมดเร็วมาก) <=7 วัน, low (ใกล้หมด) 8-14 วัน,
  watch (เริ่มตึง) 15-30 วัน, ok (ปกติ) >30 วัน, oos (หมดสต๊อก) avail<=0
Burn/วัน = sold7d ÷ 7 (ยอดขาย 7 วันล่าสุดเท่านั้น ไม่ใช่ค่าเฉลี่ย 6 เดือนแบบเดิม)

หมายเหตุ (27 ก.ค. 2569): sold7d/sold14d/burn นับ "7/14 วันเต็มล่าสุด ไม่รวมวันนี้" (สิ้นสุดที่เมื่อวาน)
เพื่อกันปัญหาเลขขยับไปมาระหว่างวัน — ถ้ารวมวันนี้ (ที่ยังขายไม่จบวัน) เข้าไปด้วย เลขจะน้อยกว่าจริงเสมอ
เวลาเทียบกับยอดสด Shipnity แล้วดูเหมือนข้อมูลไม่ตรงกัน ทั้งที่จริงๆคือคนละช่วงเวลากัน (partial vs full day)
"""

import glob, json, os, re, sys
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).parent
SNAPSHOT = BASE / "Data Shipnity" / "Stock" / "stock_snapshot.json"
DASHBOARD = BASE / "Procurement_Dashboard.html"
SHIPNITY_DIR = BASE / "Data Shipnity"

# ─── ตั้งชื่อ/หมวดของสินค้าใหม่จากชื่อในไฟล์ออเดอร์ ─────────────────────────────
# snapshot ของ Shipnity ไม่มีชื่อสินค้า (มีแค่ code/available/reserved) สินค้าใหม่ที่
# บล็อก "เพิ่มสินค้าใหม่อัตโนมัติ" ด้านล่างเพิ่มเข้า PRODUCTS จึงได้ name = รหัส SKU และ
# cat = "สินค้า" ทำให้ค้นหาในหน้า Forecast ไม่เจอ และไม่ถูกจัดกลุ่มกับไซส์อื่นของสินค้า
# เดียวกัน (เจอจริง 30 พ.ย. 2569 — SINT020001 / SSUG020038 / SSUG021038 / SAPC020036)
# ไฟล์ออเดอร์ Data_DD-MM-YYYY.xlsx มีชื่อจริงอยู่ที่ row[1] → เก็บไว้ใน name_fallback แล้ว
# รูปแบบชื่อที่เจอมี 2 แบบ:
#   1) "Interior (Interior-100ml (X'mas limited))" — วงเล็บ: ข้างในคือชื่อ ข้างหน้าคือ family
#   2) "Sugar wax - 100ml" / "APC Alkaline"        — ไม่มีวงเล็บ: ตัดไซส์ท้ายชื่อออกเป็น family
# ทั้งสองแบบเติม "น้ำยา " หน้า family เฉพาะเมื่อ family เริ่มด้วยอักษรอังกฤษ (ตรงกับ
# convention ของ cat เดิมในหน้า เช่น "น้ำยา Interior") ถ้าเริ่มด้วยอักษรไทย (เช่น
# "ผ้าไมโครไฟเบอร์") ใช้ family ตรง ๆ ไม่เติม เพราะไม่ใช่น้ำยา
_SIZE_TAIL_RE = re.compile(r'\s*-?\s*\d+(?:\.\d+)?\s*(?:ml|l|cc|g|kg|ลิตร|มล)\b.*$', re.IGNORECASE)


def _cat_from_family(fam):
    fam = fam.strip(" -")
    if not fam:
        return "สินค้า"
    return ("น้ำยา " + fam) if (fam[0].isascii() and fam[0].isalpha()) else fam


def derive_name_cat(code, order_name, ship_name=None):
    """คืน (name, cat) ของสินค้าใหม่ — ถ้าหาชื่อจากไฟล์ออเดอร์ไม่ได้ fallback เป็นรหัสเหมือนเดิม"""
    raw = (order_name or "").strip()
    if not raw:
        return (ship_name or code), "สินค้า"
    i, j = raw.find("("), raw.rfind(")")
    if i > 0 and j > i:
        inner, prefix = raw[i + 1:j].strip(), raw[:i].strip()
        if inner and prefix:
            return inner, _cat_from_family(prefix)
    name = re.sub(r'\s*-\s*', '-', raw)
    fam = _SIZE_TAIL_RE.sub('', raw)
    return name, _cat_from_family(fam or raw)


# ─── อ่าน snapshot จาก Shipnity ─────────────────────────────────────────────
if not SNAPSHOT.exists():
    print(f"❌ ไม่พบ {SNAPSHOT}")
    sys.exit(1)

with open(SNAPSHOT, encoding="utf-8") as f:
    raw = json.load(f)

# ตรวจความสดของ snapshot (ไฟล์นี้ export มือจาก Shipnity ไม่มี LaunchAgent อัตโนมัติ)
snapshot_mtime = datetime.fromtimestamp(SNAPSHOT.stat().st_mtime)
snapshot_date = snapshot_mtime.date()
stale_days = (datetime.now().date() - snapshot_date).days
if stale_days >= 1:
    print(f"⚠️  stock_snapshot.json เก่าแล้ว {stale_days} วัน (แก้ไขล่าสุด {snapshot_mtime.strftime('%d/%m/%Y %H:%M')}) — กรุณา export ใหม่จาก Shipnity")

# สร้าง lookup ด้วย code (SKU)
raw_list = raw["products"] if isinstance(raw, dict) and "products" in raw else raw
ship_map = {p["code"]: p for p in raw_list if isinstance(p,dict) and p.get("code")}
print(f"📦 Shipnity stock: {len(ship_map)} SKUs")

# ─── หาไฟล์ order-level (Data_DD-MM-YYYY.xlsx เท่านั้น — ห้ามใช้ Data-Page-1_*  ───
# เพราะ Data-Page-1_* เป็น export แค่หน้าแรก (~500 แถวล่าสุด) ไม่ใช่ยอดสะสมทั้งเดือน
order_files = sorted(
    glob.glob(str(SHIPNITY_DIR / "Data_[0-9][0-9]-[0-9][0-9]-*.xlsx")),
    key=os.path.getmtime, reverse=True
)

# Shipnity export เป็น "ยอดสะสมตั้งแต่ต้นเดือนถึงวันที่ export" แล้วรีเซ็ตทุกเดือน —
# ไฟล์เดือนใหม่ (เช่น Data_01-08-2026.xlsx) จะไม่มีข้อมูลของเดือนก่อนหน้าเลย
# ถ้าใช้แค่ไฟล์ล่าสุดไฟล์เดียว (order_files[0]) ตอนเปลี่ยนเดือน จะทำให้:
#  1) sold7d/14d/burn คำนวณตกหล่นวันท้ายเดือนก่อนหน้า (หน้าต่าง 7/14 วันคาบเกี่ยวข้ามเดือน)
#  2) HIST_DAILY ของวันท้ายเดือนก่อนหน้าถูกเขียนทับด้วยข้อมูล partial-day
#     (เจอบั๊กนี้ 2 ส.ค. 2569: 31/07 เหลือ 162 หน่วย, 01/08 เหลือ 244 หน่วย ทั้งที่วันอื่นๆ
#     ขายเฉลี่ย 800-1000 หน่วย/วัน — เพราะ order_files[0] ตอนนั้นคือไฟล์เล็กของเดือนใหม่)
# แก้โดย: หา "ไฟล์ล่าสุดของแต่ละเดือน" เฉพาะเดือนที่หน้าต่าง 14 วันครอบคลุมถึง (ปกติ 1-2 เดือน)
# แล้วรวมข้อมูลรายวันจากไฟล์เหล่านั้นเข้าด้วยกัน แทนที่จะใช้ไฟล์เดียว
# รับ __<stamp> ต่อท้ายได้ด้วย — download-mover (safe_mv ใน scripts/wibwub_auto_move.sh)
# ไม่เขียนทับไฟล์ชื่อซ้ำ แต่เปลี่ยนชื่อเป็น Data_DD-MM-YYYY__YYYYMMDD_HHMMSS.xlsx
# ซึ่งเกิดทุกคืนตั้งแต่ daily-stock export เองทั้งรอบ 09:00 และ 19:00 (27 ต.ค. 69)
# เดิม regex ปิดท้ายด้วย \.xlsx$ ติดกับปีพอดี ไฟล์ __stamp จึงถูกข้ามทั้งหมด
# = export รอบเย็นโหลด 34 MB มาแล้วไม่มีใครอ่าน
# ไฟล์วันเดียวกันมีหลายตัว -> order_files เรียงตาม mtime มาก->น้อย และเงื่อนไข day >
# ข้างล่างเป็น strict จึงได้ไฟล์ที่ใหม่สุดของวันนั้นเสมอ
FNAME_RE = re.compile(r'Data_(\d{2})-(\d{2})-(\d{4})(?:__\d{8}_\d{6})?\.xlsx$')
_today_for_months = datetime.now().date()
_d14_for_months = _today_for_months - timedelta(days=14)
target_months = {(_today_for_months.year, _today_for_months.month),
                  (_d14_for_months.year, _d14_for_months.month)}

best_file_per_month = {}  # (year, month) -> (day, filepath) — เก็บไฟล์ที่มี "day" มากสุดของเดือนนั้น (สมบูรณ์สุด)
for f in order_files:
    fm = FNAME_RE.search(os.path.basename(f))
    if not fm:
        continue
    day, mon, yr = int(fm.group(1)), int(fm.group(2)), int(fm.group(3))
    key = (yr, mon)
    if key not in target_months:
        continue
    if key not in best_file_per_month or day > best_file_per_month[key][0]:
        best_file_per_month[key] = (day, f)

selected_files = [f for _, f in sorted(best_file_per_month.values())]
# fallback: ถ้า regex หาเดือนจาก filename ไม่เจอเลย ใช้ไฟล์ล่าสุดไฟล์เดียวแบบเดิม (กันพัง)
if not selected_files and order_files:
    selected_files = [order_files[0]]

sold7_map, sold14_map = {}, {}
day_sku_qty = {}  # date_str -> sku -> qty (รวมจากทุกไฟล์ที่เลือก — ใช้อัปเดต HIST_DAILY/HIST_DATES ด้านล่างด้วย)
name_fallback = {}
latest_order_dt = None
if not order_files:
    print("⚠️  ไม่พบไฟล์ Data_DD-MM-YYYY.xlsx ใน Data Shipnity/ — จะข้ามการคำนวณ sold7d/sold14d/burn (ใช้ค่าเดิม)")
else:
    import openpyxl
    today_dt = datetime.now()
    today_date = today_dt.date()
    # ไม่รวม "วันนี้" ในหน้าต่าง 7/14 วัน — วันนี้ยังไม่จบวัน ยอดจะนับได้ไม่ครบเสมอ
    # ไม่ว่าจะรันตอนไหนก็ตาม (เช้า/บ่าย/เย็น) ทำให้ burn/สถานะขยับไปมาโดยไม่มีเหตุผล
    # นับ 7/14 วัน "เต็มวัน" ล่าสุด สิ้นสุดที่เมื่อวาน — เลขจะนิ่ง ไม่ว่าจะเช็คช่วงเวลาไหนของวัน
    d7_start  = (today_dt - timedelta(days=7)).date()   # ขาย 7 วันเต็มล่าสุด (ไม่รวมวันนี้)
    d14_start = (today_dt - timedelta(days=14)).date()  # ขาย 14 วันเต็มล่าสุด (ไม่รวมวันนี้)
    total_rows_seen = 0
    latest_order_dt = None
    # กัน double-count ข้ามไฟล์: เมื่อเปลี่ยนเดือน ไฟล์ของเดือนใหม่ที่ export ตอนต้นเดือนมากๆ
    # (เช่น Data_01-09-2026.xlsx) บางครั้ง Shipnity ยังไม่รีเซ็ต ทำให้ไฟล์นั้นมีข้อมูลของ
    # "ทั้งเดือนก่อนหน้า" ติดมาด้วย (ไม่ใช่แค่เดือนใหม่ตามชื่อไฟล์) — พบเจอจริง 1 ก.ย. 2569:
    # Data_01-09-2026.xlsx มี date range 01-31 ส.ค. ทับซ้อนกับ Data_31-08-2026.xlsx ทั้งไฟล์
    # ผลคือทุกวันที่ในเดือน ส.ค. ถูกนับซ้ำ 2 เท่า (sold7d/14d/burn และ HIST_DAILY พองตัวเป็น 2x)
    # แก้ด้วยการ dedupe รายแถวด้วยคีย์ (เลขที่ออเดอร์, sku) แบบ global ทั้ง run — ถ้าออเดอร์+sku
    # คู่นี้เคยถูกนับจากไฟล์ก่อนหน้าไปแล้ว (ไม่ว่าจะไฟล์ไหน) ให้ข้าม ไม่บวกซ้ำ
    seen_order_sku = set()
    dupe_skipped = 0
    for order_file in selected_files:
        print(f"🧾 ใช้ไฟล์ order-level: {os.path.basename(order_file)} (แก้ไขล่าสุด {datetime.fromtimestamp(os.path.getmtime(order_file)).strftime('%d/%m/%Y %H:%M')})")
        wb = openpyxl.load_workbook(order_file, read_only=True, data_only=True)
        ws = wb.active
        rows_seen = 0
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or not row[0] or len(row) < 20:
                continue
            sku = str(row[0])
            prod_name = row[1]
            qty = row[3] or 0
            order_no = row[4]
            created_raw = row[19]
            if not created_raw:
                continue
            try:
                if isinstance(created_raw, datetime):
                    created_dt_full = created_raw
                else:
                    created_dt_full = datetime.strptime(str(created_raw).strip()[:16], "%d/%m/%Y %H:%M")
                created_date = created_dt_full.date()
            except Exception:
                continue
            if latest_order_dt is None or created_dt_full > latest_order_dt:
                latest_order_dt = created_dt_full
            rows_seen += 1
            dedup_key = (order_no, sku)
            if dedup_key in seen_order_sku:
                dupe_skipped += 1
                continue
            seen_order_sku.add(dedup_key)
            if created_date < today_date and created_date >= d14_start:
                sold14_map[sku] = sold14_map.get(sku, 0) + qty
                if created_date >= d7_start:
                    sold7_map[sku] = sold7_map.get(sku, 0) + qty
            # เก็บทุกวันที่มีในไฟล์นี้ (ปกติคือทั้งเดือนของไฟล์นั้น) ไว้อัปเดต HIST_DAILY ด้านล่าง
            date_str = created_date.strftime("%Y-%m-%d")
            day_sku_qty.setdefault(date_str, {})
            day_sku_qty[date_str][sku] = day_sku_qty[date_str].get(sku, 0) + qty
            if sku not in name_fallback and prod_name:
                name_fallback[sku] = str(prod_name)
        wb.close()
        print(f"   อ่าน {rows_seen} แถวจากไฟล์นี้")
        total_rows_seen += rows_seen
    if dupe_skipped:
        print(f"   ⚠️  ข้าม {dupe_skipped} แถวซ้ำ (ออเดอร์+sku ซ้ำข้ามไฟล์/ในไฟล์เดียวกัน) กัน double-count")
    print(f"   รวมทุกไฟล์ ({total_rows_seen} แถว) → sold7d: {len(sold7_map)} SKU, sold14d: {len(sold14_map)} SKU, {len(day_sku_qty)} วันที่มีข้อมูล")

# ─── อ่าน Procurement_Dashboard.html ─────────────────────────────────────────
html = DASHBOARD.read_text(encoding="utf-8")

# ดึง PRODUCTS array ปัจจุบัน
m = re.search(r'const PRODUCTS = (\[.*?\]);', html, re.DOTALL)
if not m:
    print("❌ ไม่พบ PRODUCTS array ใน Procurement_Dashboard.html")
    sys.exit(1)

products = json.loads(m.group(1))
today = datetime.now().date()
updated = 0

# ─── อัปเดตแต่ละ product ──────────────────────────────────────────────────────
for p in products:
    sku = p.get("sku", "")
    ship = ship_map.get(sku)

    # อัปเดต stock fields จาก Shipnity (ถ้ามี snapshot ของ SKU นี้)
    if ship:
        p["stock"]    = (ship.get("available", 0) or 0) + (ship.get("reserved", 0) or 0)
        p["reserved"] = ship.get("reserved", 0) or 0
        p["avail"]    = ship.get("available", 0) or 0
        updated += 1

    # อัปเดต sold7d/sold14d/burn จากไฟล์ order-level (ถ้ามี)
    if order_files:
        p["sold7d"]  = int(sold7_map.get(sku, 0))
        p["sold14d"] = int(sold14_map.get(sku, 0))
        p["burn"] = round(p["sold7d"] / 7, 2)

    # คำนวณ days, stockout, status ใหม่ (4 ระดับ: urgent/low/watch/ok/oos)
    burn = p.get("burn", 0) or 0
    avail = p.get("avail", 0) or 0

    if avail <= 0:
        p["days"] = 0
        p["stockout"] = today.strftime("%Y-%m-%d")
        p["status"] = "oos"
    elif burn <= 0:
        p["days"] = 999
        p["stockout"] = "2099-12-31"
        p["status"] = "ok"
    else:
        days = int(avail / burn)
        p["days"] = days
        stockout = today + timedelta(days=days)
        p["stockout"] = stockout.strftime("%Y-%m-%d")
        if days <= 7:
            p["status"] = "urgent"
        elif days <= 14:
            p["status"] = "low"
        elif days <= 30:
            p["status"] = "watch"
        else:
            p["status"] = "ok"

print(f"✅ อัปเดตสต๊อก {updated}/{len(products)} SKUs")

# ─── เช็ค SKU ที่มีใน Shipnity แต่ยังไม่ถูก track ใน Dashboard ─────────────────────
# เดิมจุดนี้แค่ print คำเตือนเฉยๆ ไม่เคยเพิ่มสินค้าใหม่เข้า PRODUCTS จริง — ทำให้สินค้าที่
# เพิ่มใหม่ใน Shipnity (เช่น SKU ตัวเลือกใหม่ของสินค้าเดิม หรือสินค้าใหม่ทั้งตัว) ไม่โผล่ใน
# Dashboard เลยแม้จะรัน update_stock.py ทุกวัน (เจอบั๊กนี้ 24 ก.ย. 2569 — 18 SKU ใหม่หายไป)
# ตอนนี้เพิ่มอัตโนมัติ แต่กรองเฉพาะ code ที่ "มีตัวเลขอยู่ด้วย" เพราะ Shipnity GraphQL คืนทั้ง
# parent (family, code มักเป็นชื่อล้วนไม่มีเลข เช่น "Sugar"/"APC"/"Bucket" — เป็นแค่ยอด rollup
# ของ subproducts ซ้ำกับที่ track แยกอยู่แล้ว) และ subproduct (SKU จริง เช่น "SSUG010024")
# ปนกันมาในไฟล์เดียว — เพิ่มเฉพาะตัวหลังเท่านั้น กัน parent-rollup ทำให้สต๊อกนับซ้ำ
tracked_skus = {p.get("sku", "") for p in products}
missing_skus = [code for code in ship_map if code not in tracked_skus]
real_new_skus = [code for code in missing_skus if any(ch.isdigit() for ch in code) and len(code) >= 3]
skipped_placeholder_skus = [code for code in missing_skus if code not in real_new_skus]

added_new = 0
for code in real_new_skus:
    ship = ship_map[code]
    avail = ship.get("available", 0) or 0
    # ชื่อ/หมวดจากไฟล์ออเดอร์ (row[1] → name_fallback) ไม่ใช่รหัส SKU — ดู derive_name_cat()
    name, cat = derive_name_cat(code, name_fallback.get(code), ship.get("name"))
    if avail <= 0:
        days, stockout, status = 0, today.strftime("%Y-%m-%d"), "oos"
    else:
        days, stockout, status = 999, "2099-12-31", "ok"
    products.append({
        "sku": code, "name": name, "price": 0,
        "stock": (avail + (ship.get("reserved", 0) or 0)), "reserved": ship.get("reserved", 0) or 0,
        "avail": avail, "burn": 0.0, "days": days, "stockout": stockout, "status": status,
        "cat": cat, "sold7d": 0, "sold14d": 0,
    })
    added_new += 1

if added_new:
    print(f"🆕 เพิ่มสินค้าใหม่อัตโนมัติ {added_new} SKU ที่เพิ่งเจอใน Shipnity: {', '.join(real_new_skus)}")
    for code in real_new_skus:
        p_new = next(p for p in products if p["sku"] == code)
        src = "ไฟล์ออเดอร์" if name_fallback.get(code) else "fallback (ไม่พบชื่อในไฟล์ออเดอร์)"
        print(f"   • {code} → name {p_new['name']!r} · cat {p_new['cat']!r} [{src}]")
    print(f"   ⚠️  ราคายังเป็น 0 เสมอ และชื่อ/หมวดมาจากชื่อในไฟล์ออเดอร์ — ตรวจทานด้วยตาอีกรอบได้")
if skipped_placeholder_skus:
    print(f"ℹ️  ข้าม {len(skipped_placeholder_skus)} code ที่ไม่มีตัวเลข (คาดว่าเป็น parent/family rollup ไม่ใช่ SKU จริง): {', '.join(skipped_placeholder_skus[:20])}{' ...' if len(skipped_placeholder_skus) > 20 else ''}")

# ─── สถิติสรุป ─────────────────────────────────────────────────────────────────
urgent = sum(1 for p in products if p["status"] == "urgent")
low    = sum(1 for p in products if p["status"] == "low")
watch  = sum(1 for p in products if p["status"] == "watch")
ok     = sum(1 for p in products if p["status"] == "ok")
oos    = sum(1 for p in products if p["status"] == "oos")
print(f"   🔴 หมดเร็วมาก(≤7d): {urgent}  🟡 ใกล้หมด(8-14d): {low}  🟠 เริ่มตึง(15-30d): {watch}  🟢 ปกติ(>30d): {ok}  ⬛ หมด: {oos}")

# ─── เขียนกลับ HTML ──────────────────────────────────────────────────────────
new_products_json = json.dumps(products, ensure_ascii=False, separators=(',', ':'))
html_new = re.sub(
    r'const PRODUCTS = \[.*?\];',
    f'const PRODUCTS = {new_products_json};',
    html, flags=re.DOTALL
)

# ─── ด่านตรวจว่าไฟล์ออเดอร์ครอบคลุมถึงเมื่อวานจริงไหม ─────────────────
# sold7d/sold14d/burn นับ "7/14 วันเต็มล่าสุด สิ้นสุดเมื่อวาน" ถ้าไฟล์ export
# หยุดไปหลายวัน หน้าต่างจะมีข้อมูลไม่ครบแล้วคำนวณต่ำกว่าจริงแบบเงียบ ๆ
# (เกิดจริง 26 ต.ค. 69: ไฟล์ล่าสุดคือ 24 ต.ค. ทำให้ 7 วันเหลือข้อมูลแค่ ~5 วัน)
_cutoff = datetime.combine(datetime.now().date() - timedelta(days=1),
                           datetime.max.time().replace(microsecond=0))   # เมื่อวาน 23:59:59
if latest_order_dt is None:
    _warn = {"stale": True, "through": "",
             "msg": "ยอด 7 วันไม่ครบ — ไม่พบไฟล์ออเดอร์ Data_DD-MM-YYYY.xlsx เลย"}
elif latest_order_dt < _cutoff:
    _through = latest_order_dt.strftime("%d/%m/%Y %H:%M")
    _missing = (datetime.now().date() - latest_order_dt.date()).days
    _warn = {"stale": True, "through": _through,
             "msg": f"ยอด 7 วันไม่ครบ ข้อมูลถึง {_through} (ขาดไป {_missing} วัน) "
                    f"— ตัวเลขขาย 7/14 วันและ Burn/วัน ต่ำกว่าจริง"}
else:
    _warn = {"stale": False, "through": latest_order_dt.strftime("%d/%m/%Y %H:%M"), "msg": ""}

if _warn["stale"]:
    print(f"⚠️  WARNING: {_warn['msg']}")
else:
    print(f"✅ ไฟล์ออเดอร์ครอบคลุมถึง {_warn['through']} (ครบถึงเมื่อวาน)")

_warn_json = json.dumps(_warn, ensure_ascii=False, separators=(',', ':'))
html_new, _n_warn = re.subn(r'const STOCK_DATA_WARN *= *\{.*?\};',
                            lambda m: f'const STOCK_DATA_WARN = {_warn_json};',
                            html_new, count=1, flags=re.DOTALL)
if _n_warn != 1:
    print("⚠️  WARNING: ไม่พบ const STOCK_DATA_WARN ใน Dashboard — ป้ายเตือนจะไม่ขึ้นบนหน้าเว็บ")

# ─── อัปเดต HIST_DAILY/HIST_DATES/HIST_SKUS (ตาราง "ดูย้อนหลัง") ──────────────────
# เดิมตารางนี้ถูกสร้างครั้งเดียวตอน redesign (ครอบคลุมแค่ ม.ค.-29 มิ.ย. 2569) แล้วไม่เคย
# ถูกแตะอีกเลย ทำให้ "ดูย้อนหลัง" ไม่มีข้อมูลเดือน ก.ค. เป็นต้นไปเลย (เจอบั๊กนี้ 27 ก.ค. 2569)
# จุดนี้เติมข้อมูลรายวันจากไฟล์ order-level เดียวกับด้านบน ให้ครอบคลุมทุกวันในไฟล์เสมอ
if order_files and day_sku_qty:
    hm = re.search(r'const HIST_SKUS=(\[.*?\]);', html_new, re.DOTALL)
    dm = re.search(r'const HIST_DATES=(\[.*?\]);', html_new, re.DOTALL)
    am = re.search(r'const HIST_DAILY=(\{.*?\});', html_new, re.DOTALL)
    if hm and dm and am:
        hist_skus = json.loads(hm.group(1))
        hist_dates = json.loads(dm.group(1))
        hist_daily = json.loads(am.group(1))
        sku_index = {s["s"]: i for i, s in enumerate(hist_skus)}
        prod_name_by_sku = {p.get("sku"): p.get("name") for p in products if p.get("sku")}
        new_skus_added = 0
        for date_str, sku_qty in day_sku_qty.items():
            day_entry = {}
            for sku, qty in sku_qty.items():
                if qty <= 0:
                    continue
                if sku not in sku_index:
                    name = prod_name_by_sku.get(sku) or name_fallback.get(sku) or sku
                    idx = len(hist_skus)
                    hist_skus.append({"s": sku, "n": name})
                    sku_index[sku] = idx
                    new_skus_added += 1
                day_entry[str(sku_index[sku])] = int(qty)
            hist_daily[date_str] = day_entry
        hist_dates = sorted(set(hist_dates) | set(day_sku_qty.keys()))

        def _replace_const(s, name, value, is_obj):
            json_str = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
            pattern = re.compile(rf'const {name}=\{{.*?\}};' if is_obj else rf'const {name}=\[.*?\];', re.DOTALL)
            new_s, n = pattern.subn(lambda m: f'const {name}={json_str};', s, count=1)
            return new_s if n == 1 else s

        html_new = _replace_const(html_new, "HIST_SKUS", hist_skus, is_obj=False)
        html_new = _replace_const(html_new, "HIST_DATES", hist_dates, is_obj=False)
        html_new = _replace_const(html_new, "HIST_DAILY", hist_daily, is_obj=True)
        print(f"🕐 อัปเดต HIST_DAILY: +{len(day_sku_qty)} วันจากไฟล์ (รวม {len(hist_dates)} วัน), +{new_skus_added} SKU ใหม่")
    else:
        print("⚠️  ไม่พบ HIST_SKUS/HIST_DATES/HIST_DAILY ใน Dashboard — ข้ามการอัปเดตตาราง ดูย้อนหลัง")

# อัปเดต last_updated badge ใน header
# ใช้วันที่ของ "ข้อมูล" (snapshot_date) ไม่ใช่วันที่รันสคริปต์ — กันไม่ให้ badge โกหกว่าข้อมูลสดกว่าที่เป็นจริง
date_str = snapshot_date.strftime("%d/%m/%Y")
if stale_days >= 1:
    date_str += f" (⚠️ ข้อมูลเก่า {stale_days} วัน)"
html_new = re.sub(
    r'(อัปเดตล่าสุด:?\s*)[\d/]+(?:\s*\(⚠️[^)]*\))?',
    rf'\g<1>{date_str}',
    html_new
)
# จำนวน SKU ในป้าย #stock-asof — เขียนจากฝั่ง Python ด้วย ไม่พึ่ง JS อย่างเดียว
# (ค่าในไฟล์ที่ commit จึงเป็นเลขจริง ไม่ใช่ "—" และถูกต้องแม้เปิดแบบไม่รัน JS)
html_new = re.sub(
    r'(<span id="note-sku-count">)[^<]*(</span>)',
    rf'\g<1>{len(products)}\g<2>',
    html_new
)

# เดิมมี fallback "ถ้าไม่มี badge ให้เพิ่ม" ที่เขียนวันที่ลง <div id="table-note"></div>
# ตัดออก 9 พ.ย. 69: ป้ายวันที่ย้ายไปอยู่ #stock-asof แล้ว ส่วน #table-note ตอนนี้
# ว่างเป็นปกติ (render() ในหน้าเว็บเขียนคำอธิบายคอลัมน์ลงไปเอง) ถ้าเก็บ fallback ไว้
# มันจะยัดวันที่ลงช่องที่ render() เขียนทับทันที = ป้ายหายอีกแบบเดิม

# อัปเดต header badge หลัก "อัปเดต D MMM YYYY" (พ.ศ., ตัวย่อไทย) — เคยเป็น static string ไม่เคยถูกแตะมาก่อน
thai_months = ['ม.ค.','ก.พ.','มี.ค.','เม.ย.','พ.ค.','มิ.ย.','ก.ค.','ส.ค.','ก.ย.','ต.ค.','พ.ย.','ธ.ค.']
thai_date_str = f'{snapshot_date.day} {thai_months[snapshot_date.month-1]} {snapshot_date.year + 543}'
html_new = re.sub(
    r'(อัปเดต )\d{1,2} \S+ \d{4}',
    rf'\g<1>{thai_date_str}',
    html_new
)

DASHBOARD.write_text(html_new, encoding="utf-8")
print(f"💾 บันทึก Procurement_Dashboard.html แล้ว")
print(f"📅 วันที่ของข้อมูล (snapshot): {date_str}")

# ─── Git commit + push ────────────────────────────────────────────────────────
# สคริปต์นี้ไม่มี LaunchAgent ของตัวเอง (รันมือ/ผ่าน run_now.command เท่านั้น)
# และเดิม wibwub_update.py's git_push() ไม่ได้ add ไฟล์นี้เลย ทำให้ Procurement_Dashboard.html
# ไม่เคยถูก push ขึ้นเว็บจริง แม้จะอัปเดตในเครื่องแล้วก็ตาม — commit เองที่นี่กันพลาด
import subprocess, sys
try:
    # ต้องผ่าน gitw.py เท่านั้น — มันเติม `-- <ไฟล์ที่ตัวเอง add>` ให้ commit เอง
    # เดิมใช้ git ตรงแบบไม่ระบุ path: 5 พ.ย. 69 รอบ 19:14 กวาดไฟล์ที่งานอื่น stage
    # ค้างไว้ไป 10 ไฟล์ (aabd90c) แล้ว push ขึ้นรีโปสาธารณะ
    GITW = [sys.executable, str(BASE / "scripts" / "gitw.py")]
    subprocess.run(GITW + ["add", "Procurement_Dashboard.html"],
                   cwd=str(BASE), check=True, capture_output=True)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(BASE))
    if diff.returncode == 0:
        print("   Git: ไม่มีอะไรเปลี่ยน")
    else:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        subprocess.run(GITW + ["-c", "user.name=WIBWUB Bot",
                               "-c", "user.email=marketingwibwub@gmail.com",
                               "commit", "-m", f"auto: update stock {ts}"],
                       cwd=str(BASE), check=True, capture_output=True)
        r = subprocess.run(["git", "push", "origin", "main"], cwd=str(BASE), capture_output=True, text=True)
        if r.returncode == 0:
            print("   ✅ Git pushed")
        else:
            print(f"   ❌ Git push failed: {r.stderr.strip()}")
except subprocess.CalledProcessError as e:
    print(f"   ❌ Git error: {e}")
except Exception as e:
    print(f"   ❌ Git error: {e}")
