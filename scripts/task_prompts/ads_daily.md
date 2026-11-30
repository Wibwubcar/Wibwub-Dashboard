---
name: ads_daily
description: เรียกจาก 2 ที่ — งาน local wibwub-download-orders-monday (08:35/19:35 เขียน data Ads/ads_daily.json) และงาน code wibwub-ads-daily (09:45/20:45 ทำขั้น KOL + marketing_update)
---
> ⛔ **ห้ามเรียกเครื่องมือขอสิทธิ์ลบไฟล์** (เช่น `allow_cowork_file_delete`)
> งานตั้งเวลาไม่มีคนกดอนุญาต เครื่องมือนี้จะค้างรอจนหมดรอบ — เกิดจริง 5 พ.ย. 69
> `wibwub-shopee-live-daily` เรียกเพื่อลบ `.git/HEAD.lock` ของตัวเอง แล้ว**ค้าง 81 นาที**
> (09:40 → 10:57) กินสล็อตงานพร้อมกัน 1 ใน 3 ไปเปล่า ๆ · ตอนนี้มี hook ตีกลับให้อัตโนมัติแล้ว
> ถ้าติด `.git/index.lock` หรือ `.git/HEAD.lock`: `gitw.py` รอให้แล้วสูงสุด 5 นาที
> **ห้ามลบ lock ของคนอื่น** ถ้าสุดท้ายยังไม่ผ่าน → **รายงานตรง ๆ** ว่ารอบนี้ข้อมูลเข้าไฟล์แล้ว
> แต่ยังไม่ได้ commit แล้วจบรอบ **ห้ามรอต่อ**

## 🧹 ปิดแท็บ Chrome เมื่อจบงาน (ทำทุกครั้ง)
ก่อนจบงาน ไม่ว่าจะสำเร็จ ไม่มีข้อมูลใหม่ หรือเจอ error: เรียก `tabs_context_mcp` ดู tabId ทั้งหมดในกลุ่มแท็บของรอบนี้ แล้วปิดทุกแท็บด้วย `tabs_close_mcp` (ยกเว้นหน้าที่ต้องให้ผู้ใช้ login เอง ให้เหลือแท็บนั้นแท็บเดียวและบอกในรายงาน)

## WIBWUB Ads Dashboard — เติมข้อมูลรายวัน "ยอดขายจริง vs ยอดจาก Ads" + แคมเปญย่อย TikTok GMV Max

หน้าเว็บ `data Ads/WIBWUB_Ads_Dashboard_redesign.html` (ตัวที่ WIBWUB_Dashboard.html ฝังจริงตั้งแต่ 28 ต.ค. 69 · ของเดิม `_new` เก็บไว้เป็นทางถอย ห้ามลบ) อ่านข้อมูลจาก `data Ads/ads_daily.json` (รายวัน — Shopee/TikTok/Lazada), `data Ads/ads_periods.json` (รายเดือน) และ `data Ads/ads_tk_campaigns.json` (แคมเปญย่อย GMV Max) งานนี้ทำให้ไฟล์เหล่านี้ทันสมัยถึง "เมื่อวาน" — ห้ามแก้ HTML

### ขั้น 0 — ไม่มีขั้นหาโฟลเดอร์ ห้ามใช้ shell ค้นหา
สคริปต์ทุกตัวใน `scripts/` หาโฟลเดอร์ All เองจากตำแหน่งไฟล์ (marker `sw.js` + `.git`) จึงไม่ต้องหา `BASE` ก่อน ให้เขียนพาธเต็มในคำสั่ง `python3` ได้เลย
**ห้ามรันลูป `for` / `[ -f ... ]` / ตั้งตัวแปร `BASE=` / `cd` เพื่อหาพาธ** — คำสั่งผสมแบบนี้สร้างกฎอนุญาตถาวรไม่ได้ จึงเด้งกล่องขออนุญาตที่ไม่มีคนกดแล้วค้างทั้งรอบ **ทุกคำสั่ง shell ของรอบต้องขึ้นต้นด้วย `python3` เสมอ — ไม่ใช่แค่คำสั่งแรก**
รวมคำสั่งชั่วคราวที่คิดขึ้นเองตอนไล่หาสาเหตุกลางรอบด้วย (เกิดจริง 7 พ.ย. 69 รอบ 20:25
ของ `wibwub-tiktok-content`: 12 คำสั่งแรกผ่านหมด แล้วไปค้าง 48 นาทีที่คำสั่งที่ 13
ซึ่งขึ้นต้นด้วย `cd <สแครชแพด> &&` — ดูหัวข้อ "กฎคำสั่ง shell" ท้ายไฟล์)
ถ้าคำสั่ง `python3` ตอบว่าไม่พบไฟล์ ให้ลองพาธสำรองที่ขึ้นต้นด้วย `~/mnt/All/` หนึ่งครั้ง ถ้ายังไม่ได้: หยุดและรายงานทันทีว่าเข้าโฟลเดอร์ All ไม่ได้ ห้ามเดาพาธเอง
> เกิดจริงกับงานนี้ 26 ต.ค. 69 (ค้าง 37 ชม. รอบเช้า/เย็นหายหมด) และ 28 ต.ค. 69 20:45 — ลูปนี้เป็นกับดักที่ยิงเป็นครั้งคราว แล้วแต่รอบนั้นจะรันบล็อกนี้จริงไหม

สคริปต์: `scripts/ads/hook.js`, `scripts/ads/collect.js`, `scripts/ads/ads_daily_update.py`, `scripts/ads/sync_periods.js` — ถ้าหายหรือพัง ให้หยุดและรายงาน ห้ามเขียนวิธีอื่นเอง ตัวเลขทุกตัวให้สคริปต์คำนวณ ห้ามคิดหรือแก้เอง

### ขั้นตอน
1. `python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/ads/ads_daily_update.py" state` → ได้ `from` และ `to` (ดึงซ้ำย้อนหลัง 3 วันเสมอ ตั้งใจให้เป็นแบบนั้น)
   · ถ้าผลลัพธ์มี **`lz_gaps`** = วันที่มีอยู่ในไฟล์แล้วแต่**ขาดคีย์ Lazada** ใน 14 วันล่าสุด
     (สคริปต์ตัดให้ไม่เกิน 3 วันต่อรอบแล้ว เลือกวันใหม่สุดก่อน · ที่เหลือรอบถัดไปหยิบต่อเอง)
     ให้ดึง `lz_real` + `lz_ads` ของวันเหล่านี้**เพิ่ม**ในขั้นที่ 4 แล้ว merge ไปพร้อมกัน
     — ดูหัวข้อ "เติมย้อนหลัง Lazada" ด้านล่าง · **ห้ามดึงเกินจำนวนที่ `lz_gaps` บอก**
     (Lazada ขึ้น CAPTCHA ถ้ายิงถี่) · ถ้า `lz_gaps_total` มากกว่าที่ดึงได้ ให้รายงานตัวเลขนั้น
2. อ่านเนื้อหา `hook.js` และ `collect.js` ด้วย `cat` (ใช้วางใน javascript_tool แบบคัดลอกตรงตัว)
3. Chrome: `list_connected_browsers` แล้ว `select_browser` ตัวที่เป็น macOS เท่านั้น (deviceId ปกติคือ b75a6bb0-5b78-4e44-92a8-75224f1ce4ee) → `tabs_context_mcp(createIfEmpty=true)` ใช้ `browser_batch` เสมอ ห้าม navigate เดี่ยว ห้าม wait เกิน 10 วิ
4. แต่ละ kind: navigate → วาง hook.js ทันที → รอหน้าโหลด → เช็คว่า `window.__cap` มี request ที่ต้องใช้ (ดูชื่อจาก `window.__cap.map(c=>c.u.split('?')[0].split('/').pop())`) ถ้ายังไม่มี ให้กดตามวิธีสำรองด้านล่าง → วาง `window.__ADS={kind:'<kind>',from:'<from>',to:'<to>'};` ตามด้วยเนื้อหา collect.js → poll `window.__adsJob` จน `done:true` (ต้องไม่มี `err`) → อ่าน `window.__adsExport(0,900)`, `(900,1800)`, `(1800,2700)`… จนครบ `__adsJob.len` (ผลของ javascript_tool ถูกตัดที่ ~1000 ตัวอักษร ห้ามอ่านทีละมากกว่า 900) → ต่อกันแล้วบันทึกเป็นไฟล์ `scripts/ads/work/<kind>.json` ด้วย heredoc คัดลอกตรงตัว
   - `sh_real` (ต้องมี key-metrics): https://seller.shopee.co.th/datacenter/overview — สำรอง: เปิด dropdown ช่วงเวลาแล้วเลือก "เมื่อวาน"
   - `sh_ads` (ต้องมี get_time_graph): https://seller.shopee.co.th/portal/marketing/pas/index — สำรอง: รีโหลดหน้าแล้ววาง hook.js ใหม่ทันที
   - `tk_real` (ต้องมี us_overview_day_trend): https://seller-th.tiktok.com/compass/data-overview — ต้องกดช่อง "วันที่เริ่มต้น" แล้วเลือก "7 วันที่ผ่านมา" เสมอ (ใช้ find หา element)
   - `tk_ads` (ต้องมี post_overview_stat) และ `tk_camp` (ต้องมี post_campaign_list_v2) ทำในหน้าเดียวกัน: https://ads.tiktok.com/i18n/gmv-max/dashboard?aadvid=7229166192752148482&oec_seller_id=7494549095358892612&bc_id=7229165256428240898&type=product — ถ้าไม่มี post_overview_stat ให้กดปุ่มรีเฟรช (ไอคอนไม่มีชื่อ ถัดจากช่องวันที่ของ Campaign list ใช้ find); ถ้าไม่มี post_campaign_list_v2 ให้กดแท็บ "LIVE GMV Max" ในส่วน Campaign list — รัน `tk_ads` ก่อน แล้วรัน `tk_camp` ในหน้าเดิม
   - `lz_real` และ `lz_ads` (**Lazada — ไม่ต้องใช้ hook.js เลย** ยิง fetch same-origin ตรงได้ ไม่มี signature):
     · `lz_real`: เปิด https://sellercenter.lazada.co.th/ba/dashboard ก่อน แล้ววาง `window.__ADS={kind:'lz_real',...}` + collect.js
     · `lz_ads`: เปิด https://sellercenter.lazada.co.th/sponsor/solutions/ads/productads/#!/overview ก่อน แล้ววาง `window.__ADS={kind:'lz_ads',...}` + collect.js
     · หน้า Ads มีป๊อปอัปหลายอัน (แคมเปญ 11.11 / เติมเงิน) — **กด X หรือ Escape ปิดเท่านั้น ห้ามกด "เข้าร่วมเลย" / "เติมยอด" / เปลี่ยน ROAS** · ป๊อปอัปไม่บล็อก fetch ถ้าปิดไม่ได้ก็ดึงข้อมูลต่อได้
     · ค่า spend = 0 เป็นค่าจริงได้ (กระเป๋าเงิน Ads ติดลบ แคมเปญหยุด) ไม่ใช่ bug — ดูที่ `imp` ถ้ายังมีเลขน้อย ๆ แปลว่าแคมเปญหยุดจริง
     · **ก่อนดึง Lazada ให้ดูก่อนว่ามีของสดอยู่แล้วไหม** งาน `wibwub-lazada-collect`
       รอบ 08:25/19:25 เขียน `work/lz_real.json` + `work/lz_ads.json` ไว้ให้แล้ว
       ถ้าสองไฟล์นี้ถูกแก้ไขภายใน ~3 ชั่วโมงที่ผ่านมาและครอบคลุมช่วง `from`→`to`
       **ให้ใช้ของเดิมเลย ข้ามการเปิด Chrome ไปหา Lazada** (เช็คด้วย `ls -l work/`)
       จะได้ไม่ต้องเสี่ยงว่า session หลุดไปแล้วในรอบนี้
     · **Lazada เป็นออปชัน** ถ้าดึงไม่ได้ (login หลุด / endpoint เปลี่ยน) ให้ข้ามไป merge เฉพาะ Shopee/TikTok แล้วรายงานว่า Lazada ล้มเพราะอะไร — ข้อมูล Lazada เดิมในไฟล์จะไม่ถูกลบ
       ⚠️ **แต่วันที่ข้ามไปจะขาดคีย์ Lazada ถาวร** ถ้าไม่มีใครตามเก็บ: หน้าต่างดึงซ้ำกว้างแค่
       3 วัน พ้นจากนั้นไม่มีไฟล์ชุดไหนมีวันนั้นอีก แล้วด่าน `LZ_REV` ของ `marketing_update.py`
       จะตก exit 2 ทุกรอบแบบไม่มี error ให้เห็น (11 + 23 พ.ย. 69 ทำให้หน้า "การตลาด vs
       ยอดขาย" ค้างที่ asof 15 พ.ย. อยู่ 15 วัน) → **รอบถัดไปต้องเก็บตกจาก `lz_gaps`**

     · **เติมย้อนหลัง Lazada (จาก `lz_gaps` ของขั้นที่ 1)**
       ยิง 2 endpoint เดิมทีละวันตามวันใน `lz_gaps` (same-origin fetch ไม่ต้องมี signature)
       แล้วเขียนเป็น **ไฟล์แยก** `work/lz_real_fix.json` + `work/lz_ads_fix.json`
       (รูปแบบเดียวกับ `work/lz_real.json` — `{kind, from, to, data:{<วันที่>:{...}}}`)
       **ห้ามเขียนทับ `work/lz_real.json`/`lz_ads.json` ของรอบปกติ** แล้วเลือกทางใดทางหนึ่ง:
       - รวมวันของรอบปกติกับวันที่เติมไว้ในไฟล์เดียว แล้ว merge ครั้งเดียว (merge รับวันเก่า
         ที่มีอยู่แล้วได้ — กิ่ง "Lazada อย่างเดียว: คง Shopee/TikTok เดิมไว้") หรือ
       - `python3 "<BASE>/scripts/ads/backfill.py" fill-lz work/lz_real_fix.json work/lz_ads_fix.json`
         (เพิ่มเฉพาะคีย์ที่ขาด ไม่เขียนทับวันที่มีข้อมูลแล้ว · ลองด้วย `--dry-run` ก่อน)
       **ด่านยืนยัน:** ถ้าหน้าเว็บเคยฟ้องว่าด่าน `LZ_REV` ต่างกี่บาท ผลรวม gmv ของวันที่เติม
       ต้องเท่ากับตัวเลขนั้น (30 พ.ย. 69: 12,941.99 + 786.00 = 13,727.99 ตรงเป๊ะ)
     · **ห้ามกรอกรหัสผ่าน และห้ามกดปุ่มเข้าสู่ระบบ Lazada** แม้ช่องจะถูกกรอกไว้ให้แล้วก็ตาม
   - ถ้าหน้าใดขึ้นหน้า login: หยุดและรายงาน ห้ามกรอกรหัสผ่าน · ห้ามเดา/สร้าง signature หรือ token เอง ใช้เฉพาะ request ที่ hook จับได้
**4.95 ถ้า merge เตือนว่ายังขาดคีย์ Lazada**
`merge` จะใส่บรรทัดใน `warnings` ว่า "ยังขาดคีย์ Lazada N วันใน 14 วันล่าสุด: ..."
ให้**ยกบรรทัดนั้นขึ้นรายงานท้ายรอบตรง ๆ** และบอกว่ารอบนี้ตามเก็บได้กี่วัน เหลือกี่วัน
ห้ามเงียบ — ตัวเลขจะไปโผล่ตอนด่าน `LZ_REV` ตกซึ่งอีกหลายวันกว่าจะรู้

**4.9 ด่านก่อน merge — พิมพ์ตารางความครอบคลุมเสมอ (เพิ่ม 27 ต.ค. 69)**

```bash
python3 -c "
import json,glob,os,time
for k in ['sh_real','sh_ads','tk_real','tk_ads','lz_real','lz_ads']:
    f='work/%s.json'%k
    if not os.path.exists(f): print(k.ljust(8),'— ไม่มีไฟล์'); continue
    d=json.load(open(f)); ds=sorted(d['data'])
    age=(time.time()-os.path.getmtime(f))/60
    print(k.ljust(8), ds[0],'->',ds[-1], '(%d วัน, ไฟล์อายุ %.0f นาที)'%(len(ds),age))
"
```

ให้วางตารางนี้ลงในรายงานท้ายรอบทุกครั้ง **ไม่ว่าจะ merge สำเร็จหรือไม่**

- ถ้า 4 ชุดบังคับ (`sh_real`/`sh_ads`/`tk_real`/`tk_ads`) ครอบคลุมวันไม่ตรงกัน **merge จะ exit error ทันที**
  (ด่าน `ads_daily_update.py` บรรทัด `บางชุดขาดวันที่`) ห้ามแก้ด้วยการตัดวันหรือใช้ไฟล์เก่า
  ให้รายงานตรง ๆ ว่า **`ชุด <kind> มีถึง <วัน> → วันที่ <วัน> ถูกตัดทิ้งทั้งแถว`**
  แล้วบอกว่าต้องดึงชุดไหนใหม่ถึงจะเติมวันนั้นได้
- **ห้ามเขียนว่า "ถึง <วัน>" เฉย ๆ** ถ้า merge ไม่ได้รันหรือไม่ได้เพิ่มวันใหม่ —
  ตัวเลขนั้นคือวันสูงสุดที่อยู่ในไฟล์มาก่อนแล้ว ไม่ใช่ผลของรอบนี้
  (27 ต.ค. 69: commit `67c564c` เขียน "ถึง 2026-10-25" ทั้งที่ merge ไม่ได้รันเลย
   แตะแค่ ads_periods/ads_tk_campaigns/sw.js — ไม่มีใครรู้ว่าวันที่ 26 หายไปจนผู้ใช้มาเจอเอง
   ตอนนี้ `ads_daily_update.py commit` แยกข้อความ 2 แบบให้แล้ว แต่รายงานของเอเจนต์ต้องตรงกันด้วย)

5. `python3 ads_daily_update.py merge work/sh_real.json work/sh_ads.json work/tk_real.json work/tk_ads.json work/lz_real.json work/lz_ads.json`
   (ถ้า Lazada ล้ม ให้ตัด 2 ไฟล์ท้ายออก — สคริปต์รับ Lazada แบบไม่บังคับ แต่ถ้าจะใส่ต้องใส่ทั้งคู่) — exit 10 = ข้อมูลรายวันไม่เปลี่ยน (ทำขั้นต่อไปได้) · ถ้า error ว่าขาดวันที่/ค่าติดลบ: หยุดและรายงาน ห้ามเขียนไฟล์เอง
6. `python3 ads_daily_update.py camp work/tk_camp.json` — exit 10 = แคมเปญไม่เปลี่ยน · ถ้า error ว่าผลรวมไม่ตรงหรือมีมากกว่า 100 แคมเปญ: รายงาน (ขั้นอื่นทำต่อได้)
6b. `python3 ads_daily_update.py fbreal` — **ยอดขายจริง Facebook** จากไฟล์ออเดอร์ Shipnity ที่ใหม่สุด
   (`Data Shipnity/Data_DD-MM-YYYY*.xlsx` เลือกตาม mtime) → คีย์ `fb_real` ของแต่ละวันใน `ads_daily.json`
   - นับแถวที่ `ช่องทางติดต่อ` = `facebook` แบบไม่สนตัวพิมพ์ (ไฟล์มีทั้ง `facebook` และ `FACEBOOK`)
     **ห้ามนับ** `LINE_OA` / `Line Shopping` / ช่องอื่น · ยอด = `ยอดขายออเดอร์` นับครั้งเดียวต่อ `เลขที่ออเดอร์`
     (ไฟล์เป็นรายบรรทัดสินค้า ยอดออเดอร์ซ้ำทุกบรรทัด สคริปต์ dedupe ให้แล้ว) · เอาถึงเมื่อวานเท่านั้น
   - เขียนแค่ยอดรวมรายวัน (gmv/orders) **ห้ามเอาชื่อ/เบอร์/ที่อยู่ลูกค้าลงไฟล์ใด ๆ**
   - exit 10 = ไม่มีวันไหนเปลี่ยน (ทำขั้นต่อไปได้) · ถ้า error ว่า "ไม่มีออเดอร์ช่องทาง facebook เลย"
     หรือ "หัวคอลัมน์ไฟล์ออเดอร์เปลี่ยน" = ไฟล์ผิดรูป **สคริปต์ไม่เขียนทับของเดิมให้แล้ว** ให้รายงาน (ขั้นอื่นทำต่อได้)
   - ไฟล์ออเดอร์ 1 ไฟล์ = 1 เดือนปฏิทิน ถ้าจะย้อนเดือนเก่าให้ส่งพาธไฟล์เดือนนั้นเป็นอาร์กิวเมนต์
     (`fbreal "<พาธ>/Data_31-10-2026.xlsx"`) — รอบปกติ**ไม่ต้องทำ**
7. `python3 ads_daily_update.py commit` — sync รายเดือน + bump sw.js + commit เฉพาะไฟล์ Ads (exit 10 = ไม่มีอะไรเปลี่ยน) · auto-push จะ push เอง ไม่ต้อง push
   - ถ้า git ติด `index.lock`: **ห้ามวน retry เอง ห้ามย้ายหรือลบ lock ของคนอื่น** — `gitw.py`
     รอ lock ให้แล้วสูงสุด 5 นาที และถ้าสุดท้าย commit ไม่ผ่าน จะ unstage ไฟล์ของตัวเองคืนให้เอง
     (เนื้อไฟล์ไม่หาย) · **exit 3 = ไม่ได้ commit** ให้รายงานตรง ๆ ว่าข้อมูลเข้าไฟล์แล้วแต่ยังไม่ได้ commit

8. **เมนู "การตลาด vs ยอดขาย"** — ทำต่อทุกครั้งหลังขั้น 7 (ไม่ว่าขั้น 7 จะ exit 0 หรือ 10):
```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/marketing/kol_fetch.py"
```
```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/marketing/marketing_update.py"
```
(`kol_fetch.py` ดึงยอด KOL จากชีต → `data Ads/kol_monthly.json` · `marketing_update.py` รวม Ads + KOL + ยอดขาย → เขียนลง 2 หน้า)
   exit `0` = อัปเดตแล้ว · `10` = ไม่มีอะไรเปลี่ยน (ทั้งคู่ถือว่าผ่าน) · `2` = ไม่ผ่านด่านตรวจ ให้รายงานแล้วไปต่อ
   ถ้ามีไฟล์เปลี่ยน ให้ commit:
```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/gitw.py" add "data Ads/kol_monthly.json" WIBWUB_Dashboard.html WIBWUB_Mobile.html sw.js
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/gitw.py" -c user.name="WIBWUB Bot" -c user.email="marketingwibwub@gmail.com" \
    commit -m "auto-update: การตลาด vs ยอดขาย <วันที่วันนี้ เช่น 2026-11-04>"
```
   > ⚠️ ชีต KOL (`1NEkm1bcHvXO0Ehs6cwaNDkBUUM1A9assALMp5V7S7lo`) มีชื่อ-นามสกุล เลขบัตรประชาชน
   > เลขบัญชีธนาคาร ที่อยู่ เบอร์โทร — **`kol_fetch.py` อ่านแค่ 4 คอลัมน์และเขียนออกเป็นผลรวมรายเดือนเท่านั้น**
   > ห้ามเปิดชีตนี้ด้วยวิธีอื่น ห้ามนำแถวรายบุคคลขึ้นหน้าเว็บ และห้าม commit อะไรที่มีข้อมูลส่วนบุคคล
   > ถ้า `kol_fetch.py` พัง: รายงานแล้วข้าม — ห้าม copy ตัวเลขจากชีตมาใส่มือ

### รีเฟรชการ์ดสถานะ (ทำท้ายรอบทุกครั้ง)

```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/ops/task_health.py" --refresh
```

- ทำให้การ์ดสถานะเห็นผลงานของรอบนี้**ทันที** ไม่ต้องรอตัวตรวจรอบถัดไป (ทุกชั่วโมงที่ :12)
  - เกิดจริง 6 พ.ย. 69: `sales-update` อ่านชีตใหม่ได้ถึง 5/11 ตอน 09:34 แต่การ์ดยังขึ้น
    "รอทีมกรอกชีต ค้าง 31/10" จนถึงรอบ 10:12 ผู้ใช้อ่านแล้วเข้าใจผิดว่างานยังไม่ได้รัน
- **ทำทุกครั้ง แม้รอบนี้ไม่มีอะไร commit** (ความสดของผลงานก็เป็นข้อมูลที่การ์ดใช้)
- **คำสั่งนี้คืน exit 0 เสมอ** ถ้าผลพิมพ์ว่า `"status": "SKIP"` หรือ `"NO_CHANGE"`
  ก็ไม่ใช่ความผิดพลาดของรอบนี้ ให้ไปต่อได้เลย
- ไม่ต้อง `git add` / commit ไฟล์สถานะ — งาน `wibwub-task-health` commit ให้เองทุกชั่วโมง
- ⛔ **ห้ามใช้ `--write-json` แทน** — ธงนั้นเขียนทับไฟล์ทั้งก้อน ถ้ารันจากแซนด์บ็อกซ์
  (งานฝั่ง local อ่านไฟล์เซสชันไม่ได้) จะทับสแนปช็อตที่ดีด้วยผลที่อ่านไม่ครบ ทุกแถวจะกลาย
  เป็น "ตรวจไม่ได้" · `--refresh` รู้จักแยกสองกรณีนี้ให้แล้ว

---

### สรุปท้ายรอบ (สั้นๆ ภาษาไทย)
ช่วงวันที่ที่ดึง, วันที่ที่เพิ่ม/เปลี่ยน (จาก `changed`), ยอดเดือนนี้ถึงวันล่าสุด: Shopee ยอดจริง / ค่าโฆษณา, TikTok ยอดจริง / ค่าโฆษณา, Lazada ยอดจริง / ค่าโฆษณา (จาก `month_to_date` — คีย์ `lz_real` / `lz_spend`), Facebook ยอดขายจริง / ออเดอร์ (จากขั้น 6b — `fb_real.sum_gmv` / `sum_orders` และจำนวนวันที่เปลี่ยน), จำนวนแคมเปญ GMV Max และค่าโฆษณารวม, คำเตือนถ้ามี, commit id หรือ "ไม่มีข้อมูลใหม่", และ error ถ้ามี

---

## 🚨 ทำงานไม่ได้ = ต้องรายงานว่าล้มเหลว ห้ามขึ้นว่าสำเร็จ

**กรณีที่ถือว่าล้มเหลว**

1. **เข้าโฟลเดอร์ All ไม่ได้** (ขั้น 0 ไม่เจอพาธ)
2. **เปิดเว็บไม่ได้** — `navigate`/`browser_batch` คืนข้อความใดข้อความหนึ่งนี้
   - `The approval prompt for this browser action went unanswered for 5 minutes` (กล่องขออนุญาตไม่มีคนกด)
   - `Navigation to this domain is not allowed` (สิทธิ์โดเมนถูกปฏิเสธ)
   - `Tab ... is not in Claude's tab group` / เชื่อมต่อส่วนขยายไม่ได้
3. **สคริปต์ที่พรอมป์ระบุหายหรือพัง**

**สิ่งที่ต้องทำเมื่อล้มเหลว**

1. **ลองครั้งเดียวพอ ห้ามวนลองซ้ำ** — เคยเสียเวลา 5 นาทีต่อหนึ่งเว็บโดยไม่ได้อะไร
   (22 ต.ค. 69 งาน HR ลองทั้ง `browser_batch` และ `javascript_tool` ตรงไปที่แท็บที่ล็อกอินค้างอยู่
   ก็โดนกล่องเดียวกันทั้งคู่ — แท็บที่เปิดค้างไว้ช่วยไม่ได้)
2. ปิดแท็บที่เปิดไว้ด้วย `tabs_close_mcp`
3. จบงานโดยขึ้นต้นบรรทัดแรกด้วย
   `❌ ล้มเหลว — <สาเหตุสั้น ๆ> ไม่ได้ข้อมูลใหม่รอบนี้`
   แล้วบอกด้วยว่าข้อมูลล่าสุดในไฟล์อยู่ถึงวันไหน

**ห้ามทำเด็ดขาด**

- ❌ ห้ามหันไปใช้ไฟล์เก่าแล้วรายงานว่า "สำเร็จ" — ถ้าดึงของใหม่ไม่ได้ ถือว่าล้มเหลว
- ❌ ห้ามเขียน ✅ หรือคำว่า "เสร็จ/สำเร็จ/OK" เมื่อขั้นใดขั้นหนึ่งข้างบนไม่ผ่าน
- ❌ ห้ามเดาตัวเลข หรือคัดลอกตัวเลขจากรอบก่อนมาใส่

> ใช้ไฟล์เดิมได้เฉพาะกรณีที่พรอมป์ระบุไว้ชัดเจนว่าเป็นทางสำรองที่ยอมรับได้
> (เช่น ads-daily ใช้ `work/*.json` ที่ครอบช่วง `from→to` พอดี) และต้อง**รายงานตรง ๆ
> ว่ารอบนี้ใช้ของเดิม ไม่ได้ดึงใหม่**
---

## 🚫 กฎคำสั่ง shell (ทุกงาน — รวมคำสั่งที่คิดขึ้นเองระหว่างรัน)

งานตั้งเวลา **ไม่มีคนนั่งกดอนุญาต** ถ้าคำสั่งไม่แมตช์กฎที่อนุญาตไว้แล้ว
(`Bash(python3 *)` / `Bash(git *)` / `Bash(ls *)` ฯลฯ) งานจะค้างทั้งรอบ
สังเกตง่าย ๆ: ถ้ากล่องขออนุญาตมีแค่ปุ่ม **"Allow once"** โดยไม่มี "Always allow"
แปลว่าคำสั่งนั้นสร้างกฎถาวรไม่ได้ จะถามใหม่ทุกครั้งตลอดไป

**เขียนคำสั่งให้เรียบง่ายที่สุด — 1 คำสั่ง = 1 โปรแกรม + พาธเต็ม**

| ❌ ห้าม | เหตุผลที่โดนถาม | ✅ ใช้แบบนี้ |
|---|---|---|
| `git ...` ทุกรูปแบบ | `git -C` เปิดช่องให้ push หลุด · `cd ... && git` ขึ้นต้นด้วย cd จึงไม่แมตช์กฎ `Bash(git add:*)` → งานค้างรออนุญาต | `python3 "<BASE>/scripts/gitw.py" add/commit/status/log` |
| `cd "<path>" && python3 x.py` | ขึ้นต้นด้วย cd ไม่แมตช์ `Bash(python3 *)` | `python3 "<path เต็ม>/x.py"` |
| `BASE="..."` แล้วใช้ `$BASE` | ตัวแปร = simple_expansion สร้างกฎถาวรไม่ได้ | เขียนพาธเต็มตรง ๆ ทุกครั้ง |
| `for d in ...; do ... done` / `if [ ... ]` | ลูป/เงื่อนไขใน bash ก็เข้าข่ายเดียวกัน | ย้ายตรรกะไปไว้ในสคริปต์ python แล้วเรียกไฟล์นั้น |
| `cmd1; cmd2; cmd3` ต่อกันยาว ๆ | คำสั่งผสมแมตช์กฎไม่ได้ | แยกเป็นคนละคำสั่ง |
| `cmd \| grep -v Warning` · `cmd \| tail -20` · `${pipestatus[1]}` | ไปป์ทำให้ `grep`/`tail` เป็นคำสั่งที่ต้องขออนุญาต**แยกอีกตัว** → เด้งกล่องที่ไม่มีคนกด แล้วรอบนั้นค้างถาวร | รันเปล่า ๆ `python3 "<path เต็ม>"` แล้วอ่านผลทั้งก้อน · `FutureWarning` ของ google-auth เป็นเรื่องปกติ **ห้ามกรองด้วย grep** |

> **เกิดจริง 3 พ.ย. 69 — ไปป์ทำงานล่มทั้งสองฝั่ง**
> - `ads-daily` ค้างที่ 09:48 ตรงคำสั่ง `event_fetch.py 2>&1 | grep -v Warning`
> - `tiktok-content` ค้างตั้งแต่ 2 พ.ย. 20:37 ตรงคำสั่ง `tiktok_content_update.py 2>&1 | tail -20`
> รอบที่ค้างจะคา status `running` ไว้ตลอด แล้ว**ตัวจัดคิวจะข้ามรอบถัดไปทุกรอบ**
> (`recordedSkips: per_task_limit`) — tiktok-content เลยไม่ได้รันเลย 3 รอบติด
> ค้าง 1 ครั้ง = งานตายจนมีคนไปกด Stop ให้ **ห้ามใช้ไปป์เด็ดขาด**

**ถ้าต้องมีตรรกะ (วนลูป / เช็คเงื่อนไข / ประกอบพาธ): เขียนเป็นสคริปต์ python
ไว้ใน `scripts/` แล้วเรียกด้วยพาธเต็ม** เช่น `python3 "<path เต็ม>/scripts/ads/check_downloads.py" tiktok`
วิธีนี้ทั้งอ่านง่ายกว่า ทดสอบแยกได้ และไม่ติดกำแพงสิทธิ์

> ⚠️ **กฎนี้ใช้กับคำสั่งที่คิดขึ้นเองตอนไล่หาสาเหตุด้วย** ไม่ใช่แค่คำสั่งที่พรอมป์เขียนไว้
>
> **เกิดจริง 7 พ.ย. 69 รอบ 20:25 ของ `wibwub-tiktok-content`:** 12 คำสั่งแรกขึ้นต้นด้วย
> `python3` อนุมัติเองใน 1 วินาทีทุกตัว แต่ตอนจะพิสูจน์วันที่ของคลิป เอเจนต์คิดคำสั่ง
> ชั่วคราวขึ้นเองเป็น `cd <สแครชแพด> && python3 -c "..."` → **ค้างรอกล่อง 48 นาที**
> แล้วถูกตีกลับ รอบนั้นจึงจบแบบไม่มีรายงานปิดท้าย และคลิปเดือน พ.ย. ไม่เข้าหน้าเว็บ

🚫 **ห้ามให้คำสั่งขึ้นต้นด้วย `cd` ทุกกรณี** แม้จะ `cd` ไปโฟลเดอร์ที่อนุญาตไว้แล้วก็ตาม
— ตัวเทียบกฎดูคำแรกของคำสั่ง พอคำแรกเป็น `cd` กฎ `Bash(python3 *)` ก็ไม่ถูกใช้

🚫 **ห้ามใช้โฟลเดอร์สแครชแพด** (`/private/tmp/claude-501/...`) วางสคริปต์ชั่วคราว
— พาธนั้นมี id ของเซสชันอยู่ จึง**เปลี่ยนทุกรอบ** สร้างกฎอนุญาตถาวรให้ไม่ได้เลย

✅ **ถ้าต้องเขียนอะไรทดลอง/ตรวจสอบชั่วคราว ให้เขียนเป็นไฟล์** ไว้ใน
`<BASE>/scripts/ops/work/` แล้วเรียกด้วยพาธเต็ม:
`python3 "<BASE>/scripts/ops/work/<ชื่อไฟล์>.py"` — โฟลเดอร์นี้อยู่ใน `.gitignore`
จึงไม่ติดขึ้นรีโปสาธารณะ และคำสั่งขึ้นต้นด้วย `python3` จึงผ่านกฎเดิมทันที
