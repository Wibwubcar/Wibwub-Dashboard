---
name: wibwub-thursday-affiliate
description: ทุกวัน 10:20/21:20 (ชื่องานหลอก — รันทุกวัน ไม่ใช่เฉพาะพฤหัส) — โหลดไฟล์ TikTok Affiliate → อัปเดต Affiliate Dashboard + Mobile
---
> ⛔ **ห้ามเรียกเครื่องมือขอสิทธิ์ลบไฟล์** (เช่น `allow_cowork_file_delete`)
> งานตั้งเวลาไม่มีคนกดอนุญาต เครื่องมือนี้จะค้างรอจนหมดรอบ — เกิดจริง 5 พ.ย. 69
> `wibwub-shopee-live-daily` เรียกเพื่อลบ `.git/HEAD.lock` ของตัวเอง แล้ว**ค้าง 81 นาที**
> (09:40 → 10:57) กินสล็อตงานพร้อมกัน 1 ใน 3 ไปเปล่า ๆ · ตอนนี้มี hook ตีกลับให้อัตโนมัติแล้ว
> ถ้าติด `.git/index.lock` หรือ `.git/HEAD.lock`: `gitw.py` รอให้แล้วสูงสุด 5 นาที
> **ห้ามลบ lock ของคนอื่น** ถ้าสุดท้ายยังไม่ผ่าน → **รายงานตรง ๆ** ว่ารอบนี้ข้อมูลเข้าไฟล์แล้ว
> แต่ยังไม่ได้ commit แล้วจบรอบ **ห้ามรอต่อ**

## 📂 ขั้น 0 — หาโฟลเดอร์ All ก่อนเสมอ (ทำก่อนทุกอย่าง)

พรอมป์นี้ถูกเรียกได้จาก **2 ฝั่ง** และโฟลเดอร์ All อยู่คนละที่กัน
จึง**ห้ามฝังพาธตายตัว** ให้หาด้วยคำสั่งนี้ทุกครั้ง แล้วใช้ผลลัพธ์เป็น `BASE`

```bash
python3 -c "
import glob, os
CAND = ['/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All',
        os.path.expanduser('~/mnt/All')] + sorted(glob.glob('/sessions/*/mnt/All'))
P = '/scripts/task_prompts/wibwub-thursday-affiliate.md'
for B in CAND:
    try:
        open(B + P).read(1)
        print('BASE OK', B)
        break
    except OSError as e:
        print('ไม่ได้', B, type(e).__name__)
else:
    print('⛔ ไม่พบ BASE')
"
```

> ⛔ **ห้ามเช็ค BASE ด้วย `os.path.isdir` / `os.path.isfile` / `[ -d ... ]` / `[ -f ... ]`**
> เกิดจริง 3–4 พ.ย. 69 กับ `wibwub-daily-stock`: stat บนโฟลเดอร์ Drive ตอบ **False** 5 รอบติด
> ทั้งที่ `open()` ไฟล์เดียวกันได้ปกติ → ต้องเปิดไฟล์จริงใน try/except OSError เท่านั้น
> และ**ทุกคำสั่ง shell ของรอบต้องเป็น `python3` ไม่ใช่แค่คำสั่งแรก**
รวมคำสั่งชั่วคราวที่คิดขึ้นเองตอนไล่หาสาเหตุกลางรอบด้วย (เกิดจริง 7 พ.ย. 69 รอบ 20:25
ของ `wibwub-tiktok-content`: 12 คำสั่งแรกผ่านหมด แล้วไปค้าง 48 นาทีที่คำสั่งที่ 13
ซึ่งขึ้นต้นด้วย `cd <สแครชแพด> &&` — ดูหัวข้อ "กฎคำสั่ง shell" ท้ายไฟล์) ห้ามเป็นลูป `for` ของ bash
> (สร้างกฎอนุญาตถาวรไม่ได้ → รอบค้างจนหมดเวลา)

- ได้ `BASE OK <พาธ>` → ใช้พาธ**ที่ด่านนี้คืนมา**เป็น `BASE` ในทุกคำสั่งถัดไป (เขียนพาธเต็มเสมอ)
- `⛔ ไม่พบ BASE` หรือ shell ตอบว่า `No folders are connected`
  → **หยุดทันที** รายงาน `❌ ล้มเหลว — เข้าโฟลเดอร์ All ไม่ได้` แล้วจบงาน ห้ามเดาพาธเอง
- พาธ `/sessions/<ชื่อ>/mnt/All` **ใช้ได้จริงและเป็นพาธเดียวที่เข้าถึงได้เมื่อรอบนั้นได้ Linux sandbox**
  (5 พ.ย. 69 `wibwub-thursday-affiliate` ล้มที่ขั้น 0 เพราะพรอมป์ห้ามใช้พาธนี้)
  **ห้ามฝังชื่อเซสชันตายตัว** — ชื่อเปลี่ยนทุกรอบ ให้ใช้ค่าที่ด่านข้างบนคืนมาเท่านั้น

---


## WIBWUB — อัปเดตข้อมูล Affiliate

BASE = `/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All`

อัปเดต `AF_MO / AF_GMV / AF_NET / AF_COM / AF_CR / CREATORS / CREATOR_MONTHS` ใน
`WIBWUB_Affiliate_Dashboard.html` และ `AFI_GMV / AFI_NET / AFI_COMM` ใน `WIBWUB_Mobile.html`

> **ห้ามเขียนสคริปต์อ่าน xlsx เอง** ตัวคำนวณจริงคือ `process_affiliate()` ใน `wibwub_update.py`
>
> เหตุผล — พรอมป์เวอร์ชันเก่า hardcode คอลัมน์ `1/2/10` ให้ทุกไฟล์ แต่ไฟล์มี **2 รูปแบบ
> ที่ตำแหน่งคอลัมน์ไม่เหมือนกัน**:
> - `Creator_List_*` : returns = col21 · commission = col7
> - `Transaction_Analysis_Creator_List_*` : returns = col4 · commission = col21
>
> ผลคือ commission ไปอ่านคอลัมน์ "จำนวนโชว์เคส" (เลขหลักหน่วย) และ net สูงกว่า gmv หรือติดลบ
> ตัวจริงใช้ `find_col()` จับจากชื่อ header จึงถูกทั้งสองแบบ
> และต้องกรองเฉพาะไฟล์ชื่อมี `Creator_List` (โฟลเดอร์มี Product_List / Video_List /
> Live_List / Core_Metrics / WIBWUB_KOL_Tracker ปนอยู่) แล้วเลือกไฟล์ที่ช่วงวันที่
> **overlap กับเดือนมากสุด** ไม่ใช่ mtime ใหม่สุด

---

## ขั้นที่ 1 — โหลดไฟล์ใหม่จาก TikTok Affiliate (ถ้ามี)

1. Chrome: `list_connected_browsers` → `select_browser` deviceId `b75a6bb0-5b78-4e44-92a8-75224f1ce4ee` → `tabs_context_mcp(createIfEmpty=true)`
2. โหลด **Creator List** ของเดือนปัจจุบันจาก TikTok Affiliate (Transaction Analysis → Creator)
   ถ้าขึ้นหน้า login: **หยุดและรายงาน ห้ามกรอกรหัสผ่าน**
3. ปิดแท็บด้วย `tabs_close_mcp`
4. ย้ายไฟล์เข้าที่ (launchd `com.wibwub.download-mover` อาจย้ายให้แล้ว):

```bash
ls -lt "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/Data Affiliate"/*Creator_List*.xlsx | head -3
```

ถ้าไม่มีไฟล์ใหม่ก็ **ไม่เป็นไร** — ขั้นถัดไปจะคำนวณจากไฟล์ที่มีอยู่และจบด้วย `NO_CHANGE`

## ขั้นที่ 2 — ดูก่อนว่าจะเปลี่ยนอะไร

```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/affiliate_update.py" --dry-run
```

ตรวจด้วยตา: `latest_month` ควรเป็นเดือนปัจจุบัน · `AF_GMV` ไม่ควรต่ำกว่า `current_page.AF_GMV`
· `AF_NET` ต้อง ≤ `AF_GMV` · `AF_COM` ควรเป็นหลักแสน ไม่ใช่หลักหน่วย

ด่านที่สคริปต์จะปฏิเสธการเขียน: net > gmv · net ติดลบ · commission เล็กผิดปกติ ·
เดือนหดลง · GMV เดือนเก่าลดเกิน 2%
ถ้า `status` เป็น `ERROR` → **หยุดและรายงาน ห้ามแก้ตัวเลขเอง**

## ขั้นที่ 3 — รันจริง

```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/affiliate_update.py"
```

exit `0` = อัปเดต + bump sw.js แล้ว · `10` = ไม่มีอะไรเปลี่ยน · `2` = ไม่ผ่านด่าน

**`status: PARTIAL` + คีย์ `blocked` = ปกติ ไม่ใช่ error** (เพิ่ม 15 ธ.ค. 69) แปลว่า
AF_GMV/AF_NET/AF_COM/AF_CR **เขียนลงไฟล์เรียบร้อยแล้ว** แต่ขั้นย่อยบางตัว
(`vid` / `af_live` / `prod_monthly`) ติดด่านเลยข้ามไป — ส่วนใหญ่เพราะไฟล์สินค้า/
วีดีโอ/ไลฟ์ของ TikTok ยังไม่ถึงวันเดียวกับไฟล์ครีเอเตอร์ · exit ยังเป็น `0`
ให้ **commit ตามปกติ** แล้วเอาข้อความใน `blocked` ขึ้นรายงานว่าส่วนไหนยังค้าง
เดิมขั้นย่อยพวกนี้ `die()` ฆ่าทั้งรอบ ทำให้ตัวเลขครีเอเตอร์ค้างที่ ธ.ค. 1-10
อยู่ 4 รอบ (13-15 ธ.ค. 69) ทั้งที่ไฟล์ครีเอเตอร์มีถึง 1-14 แล้ว
ดู `mobile_mismatch` ต้องเป็น `[]` (ค่าใน Mobile ตรงกับ Affiliate Dashboard)

## ขั้นที่ 4 — VIDEOS (ถ้ามีไฟล์วีดีโอใหม่)

```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/vid_merge.py"
```

อ่านจาก `Data Affiliate/วีดีโอ/` แล้ว merge เข้า `const VIDEOS` ในหน้า Affiliate
(พรอมป์เก่าคัดลอกโค้ดตัวนี้มาทั้งก้อน — ใช้ไฟล์จริงแทน อย่า inline)

**อ่านรหัสจบ — ห้ามคืนไฟล์จาก .bak เองเด็ดขาด**

| exit | แปลว่า | ต้องทำ |
|---|---|---|
| `0` | เขียน VIDEOS แล้ว | ไปขั้นที่ 5 ตามปกติ |
| `10` | บล็อก VIDEOS เหมือนเดิมทุกตัวอักษร ไม่ได้เขียนไฟล์ | **ปกติ ไม่ใช่ error** ไปขั้นที่ 5 ตามปกติ |
| `11` | ด่านปฏิเสธ เพราะจะทำข้อมูลจริงหาย | **ข้ามเฉพาะขั้นนี้** แล้ว**ไปขั้นที่ 5 commit ส่วนที่เหลือตามปกติ** · เอารายการที่ด่านพิมพ์ (`แถว gmv>0 แต่ date หาย` / `หายไปจากตาราง` / `gmv รวมลดเกิน 20%`) ขึ้นรายงาน |

สคริปต์ **ไม่เขียนไฟล์เลย** เมื่อจบด้วย 10 หรือ 11 ตัวเลข Affiliate ที่ `affiliate_update.py`
เขียนไว้ในไฟล์เดียวกันจึงยังอยู่ครบ — **การคืนไฟล์จาก .bak จะลบตัวเลขพวกนั้นทิ้งไปด้วย**
(เกิดจริง 28 ต.ค. 69 รอบ 21:20 ย้อนไฟล์แล้วไม่ commit ทั้งที่ตัวเลข Affiliate ถูกต้องแล้ว)

สคริปต์สำรองไฟล์ให้เองก่อนเขียนทุกครั้ง หมุน 3 ช่อง
`WIBWUB_Affiliate_Dashboard.html.bak-vidmerge-1/2/3` (ทับช่องเก่าสุด) ไว้กู้ด้วยมือเท่านั้น

> แถว `gmv 0` ที่ถูกล้าง `date` เป็นค่าว่าง = **ถูกต้อง ไม่ใช่ความเสียหาย** ตาราง VIDEOS มีแถว
> ยอดศูนย์สะสมอยู่ ~11,200 จาก 14,173 แถว ด่านนับให้ดูเฉย ๆ ไม่ตีธง

## ขั้นที่ 5 — commit (เฉพาะตอนมีอะไรเปลี่ยน)

```bash
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/gitw.py" add WIBWUB_Affiliate_Dashboard.html WIBWUB_Mobile.html sw.js "Data Affiliate"
python3 "/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/scripts/gitw.py" -c user.name="WIBWUB Bot" -c user.email="marketingwibwub@gmail.com" \
    commit -m "auto-update: Affiliate <วันที่วันนี้ เช่น 2026-11-04>"
```

ไม่ต้อง `git push` — launchd `com.wibwub.autopush` push ให้เองภายใน 2 นาที
ถ้า git ติด `index.lock`: **ห้ามวน retry เอง** — `gitw.py` รอ lock ให้แล้วสูงสุด 5 นาที
และถ้าสุดท้าย commit ไม่ผ่าน จะ unstage ไฟล์ของตัวเองคืนให้เอง (เนื้อไฟล์ไม่หาย)
**exit 3 = ไม่ได้ commit** ให้รายงานตรง ๆ ว่ารอบนี้ข้อมูลเข้าไฟล์แล้วแต่ยังไม่ได้ commit
**ห้ามลบ lock ของคนอื่น**

---

## RULES

- ตัวเลขทุกตัวให้สคริปต์คำนวณ ห้ามคิดเอง ห้ามกรอกค่าสมมุติ
- `grep -oP`, `sed -i "s/.../"`, `find -newermt` เป็น GNU-only **พังบน macOS** ห้ามใช้
- ถ้าต้องแก้วิธีคำนวณ ให้แก้ `process_affiliate()` ใน `wibwub_update.py` ที่เดียว
- **ห้ามแก้อาเรย์ด้วยมือ** ให้สคริปต์เขียนเท่านั้น ไม่งั้น Affiliate Dashboard กับ Mobile จะหลุดจากกัน

## สรุปท้ายรอบ (สั้น ๆ ภาษาไทย)

เดือนล่าสุด + GMV / Net / Commission / จำนวนครีเอเตอร์, จำนวน creator ในตาราง,
`mobile_mismatch` ว่าง/ไม่ว่าง, VIDEOS ที่เพิ่ม (ถ้ารัน), commit id หรือ "ไม่มีข้อมูลใหม่", error ถ้ามี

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

---
---

# 🚩 ขั้นที่มีเฉพาะใน SKILL.md — ย้ายเข้ามา 26 ต.ค. 2569

สามขั้นข้างล่างเคยอยู่ใน SKILL.md ของงาน local ที่เดียว พรอมป์ใน repo ไม่มี
ทำให้ "ขั้นที่ 1 — โหลดไฟล์ใหม่" ข้างบนโหลดมาแค่ Creator List แค่ไฟล์เดียว
แต่ "ขั้นที่ 4 — VIDEOS" กลับต้องใช้ไฟล์แท็บ "วีดิโอ" ที่ไม่เคยโหลด
และการอัปเดต `PRODUCTS[].cr / .vid` ก็หายไปทั้งขั้น

**หมายเหตุ 2 ข้อ**
1. STEP 3 ของ SKILL.md (คำสั่งย้ายไฟล์จาก Downloads ด้วยมือ) **ไม่ได้ย้ายมา**
   เพราะ launchd `com.wibwub.download-mover` ย้ายให้เองใน 5 วินาที และกฎของรีโปคือ **ห้าม `cp`/`mv` เอง**
2. โค้ด STEP 5 ข้างล่างคือโค้ด inline ที่ยกมาตามเดิม (แก้เฉพาะพาธ `/sessions/` → พาธจริง)
   ยัง**ไม่มีสคริปต์รองรับ** ต่างจากขั้นอื่นที่มี `affiliate_update.py` / `vid_merge.py`
   ถ้าค่า `cr`/`vid` ออกมาเพี้ยน → **หยุดรายงาน ห้ามเดาค่าเอง**

---

## STEP 1 — เปิดหน้าและตั้ง Date Range

1. ⚠️ **ต้องระบุ browser ที่ Mac เสมอ ห้ามปล่อยให้เลือกอัตโนมัติ** — ถ้ามีหลาย browser connected อาจไปรันบน PC โดยไม่ตั้งใจ:
   `select_browser(deviceId="b75a6bb0-5b78-4e44-92a8-75224f1ce4ee")` → `tabs_context_mcp(createIfEmpty=true)`
   (ถ้า deviceId นี้ไม่ connected แล้ว ให้เรียก `list_connected_browsers` ก่อน แล้วเลือกตัวที่ `osPlatform` เป็น macOS / `isLocal:true` เท่านั้น — ห้ามเลือก Windows/PC)

2. Navigate ด้วย browser_batch:
   - URL: `https://affiliate.tiktok.com/insights/transaction-analysis?shop_region=TH&shop_id=7494549095358892612`
   - wait 5s → screenshot ยืนยันหน้า "การวิเคราะห์ธุรกรรม" / "Transaction Analysis" โหลดแล้ว

3. Set date range เดือนปัจจุบัน:
   - คลิก date field → เลือก "กำหนดเอง"
   - Start = วันที่ 1 ของเดือน, End = วันล่าสุดที่ available (ถ้าวันนี้ greyed out → วันก่อน)
   - บันทึก end_date จริงที่ระบบยอมรับ

---

## STEP 2 — Export และดาวน์โหลด 4 ไฟล์ทีละ Tab

ทำซ้ำ 4 รอบ — แต่ละ tab มีปุ่ม "ส่งออก" ของตัวเอง
Export เป็น async queue: trigger → รอ → download จาก reports panel

### Tab 1: ครีเอเตอร์
1. ตรวจว่าอยู่ที่ tab **ครีเอเตอร์** (default) — ถ้าไม่ใช่ให้คลิก
2. Scroll หาปุ่ม **"ส่งออก"** เหนือตาราง → คลิก
3. รอ 60-90 วินาที
4. คลิกปุ่ม **"บันทึกการดาวน์โหลดไฟล์"** (document icon) → reports panel
5. หาไฟล์ล่าสุดที่สถานะ **"ดาวน์โหลด"** → คลิก ดาวน์โหลด
   - ถ้ายัง **"กำลังส่งออก"** → รออีก 30s แล้ว refresh panel

### Tab 2: สินค้า
6. คลิก tab **"สินค้า"** → รอ 3s → screenshot
7. ปุ่ม "ส่งออก" → คลิก → รอ 60-90s → download จาก reports panel

### Tab 3: วีดีโอ
8. คลิก tab **"วีดีโอ"** → รอ 3s → screenshot
9. ปุ่ม "ส่งออก" → คลิก → รอ 60-90s → download จาก reports panel

### Tab 4: ไลฟ์สตรีม
10. คลิก tab **"ไลฟ์สตรีม"** → รอ 3s → screenshot
11. ปุ่ม "ส่งออก" → คลิก → รอ 60-90s → download จาก reports panel

> ถ้า panel มีไฟล์ same-day ที่พร้อมอยู่แล้ว → ดาวน์โหลดได้เลย ไม่ต้อง export ใหม่

---


---

## STEP 5 — Process ไฟล์ สินค้า → อัปเดต PRODUCTS cr/vid

```python
PROD_DIR = '/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All/Data Affiliate/สินค้า/'
prod_files = sorted(glob.glob(PROD_DIR + '*.xlsx'), key=os.path.getmtime, reverse=True)
if not prod_files:
    print("WARNING: ไม่พบไฟล์ในโฟลเดอร์สินค้า — ข้ามขั้นตอนนี้")
else:
    df_prod = pd.read_excel(prod_files[0], header=None)
    
    # หา header row ที่มีชื่อ column
    header_idx = 0
    for i, row in df_prod.iterrows():
        row_str = ' '.join(str(v) for v in row.values if pd.notna(v))
        if 'สินค้า' in row_str or 'GMV' in row_str or 'ครีเอเตอร์' in row_str:
            header_idx = i
            break
    
    df_prod = pd.read_excel(prod_files[0], header=header_idx)
    print(f"Columns: {list(df_prod.columns)}")
    
    # หา columns สำคัญ (ชื่อ column อาจต่างกันตามเวอร์ชัน TikTok)
    # ค้นหา: product name, ครีเอเตอร์ที่มียอดขาย, วีดีโอ
    cols = {str(c).lower(): i for i, c in enumerate(df_prod.columns)}
    
    # สร้าง product cr/vid dict
    prod_data = {}
    for _, row in df_prod.iterrows():
        name = str(row.iloc[0]) if pd.notna(row.iloc[0]) else ''
        if not name or name == 'nan': continue
        # ค้นหา cr column (ครีเอเตอร์ที่มียอดขาย)
        cr_val = 0
        vid_val = 0
        for col_name, col_idx in cols.items():
            if 'ครีเอเตอร์' in col_name and 'ขาย' in col_name:
                cr_val = int(pd.to_numeric(row.iloc[col_idx], errors='coerce') or 0)
            elif 'วีดีโอ' in col_name or 'video' in col_name:
                vid_val = int(pd.to_numeric(row.iloc[col_idx], errors='coerce') or 0)
        prod_data[name] = {'cr': cr_val, 'vid': vid_val}
    
    print(f"Products found: {list(prod_data.items())[:5]}")
```

**Mapping TikTok product name → PRODUCTS[].name (fuzzy keyword):**
| Keyword | PRODUCTS[].name |
|---|---|
| Leather | WIBWUB Refresh Leather Wipes |
| interior wipe (case-insensitive) | WIBWUB Interior wipes |
| Sugar | WIBWUB Sugar |
| CLEANER | WIBWUB CLEANER |
| interior + "100ml" (เช็คก่อนแถวล่าง) | WIBWUB Interior 100ml |
| Interior (ไม่มี "wipe" และไม่มี "100ml") | WIBWUB Interior |
| Refresh (ไม่มี "Leather") | WIBWUB Refresh |
| Visible | WIBWUB Visible |

**อัปเดต `WIBWUB_Affiliate_Dashboard.html`:**
- `PRODUCTS` array: แก้เฉพาะ `cr` และ `vid` fields (ห้ามแก้ gmv, units, monthly, ret)
- KPI strip สินค้า tab: `ผ่าน X,XXX creators` = รวม cr ทุกสินค้า
- ⛔ **แมปได้ชื่อที่ไม่มีแถวใน `PRODUCTS` → รายงาน ห้ามรวมกับสินค้าอื่น ห้ามทิ้งเงียบ**
  ขึ้นบรรทัดในสรุปท้ายรอบว่า `⚠️ TikTok รายงานสินค้า "<ชื่อใน TikTok>" → แมปเป็น
  "<PRODUCTS[].name>" แต่ยังไม่มีแถวนี้ใน PRODUCTS — cr/vid ของมันยังไม่ได้ลง`
  **ห้ามเพิ่มแถวใหม่เอง** เพราะแถวใหม่ต้องมี `gmv/units/monthly/ret` ซึ่งรอบนี้ห้ามแก้
  (เพิ่ม 25 พ.ย. 69 ตอนมีสินค้าใหม่ `Interior (Interior-100ml (X'mas limited))`
  รหัส `SINT020001` ขายวันแรก 24 พ.ย. — กฎเดิม "Interior ที่ไม่มี wipe" จะดูดมันไป
  รวมกับ `WIBWUB Interior` (500ml) เงียบ ๆ ทำให้ cr/vid ของ 500ml เพี้ยนขึ้น)

---

