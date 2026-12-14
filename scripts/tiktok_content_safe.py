#!/usr/bin/env python3
"""เรียก tiktok_content_update.py โดยตั้ง socket timeout ก่อน — กันรอบค้างเป็นชั่วโมง

ทำไมต้องมีไฟล์นี้
-----------------
`tiktok_content_update.py` อ่านชีตผ่าน gspread/google-auth ซึ่ง **ไม่ตั้ง socket timeout**
ถ้า TCP/TLS ต่อติดแล้วฝั่ง Google เงียบ (socket ค้างสถานะ ESTABLISHED) โปรเซสจะรอตลอดไป
ไม่มี error ไม่มี exit code และ **ไม่มีแม้แต่บรรทัด `[STEP 1]`** ออกมา

เกิดกับงาน `wibwub-tiktok-content` มาแล้ว 2 ครั้ง ทั้งที่ `--dry-run` รอบเดียวกันผ่านปกติ
(dry-run ผ่าน ไม่ได้แปลว่ารันจริงจะผ่าน — เป็นการสุ่มว่ารอบนั้นเจอ socket ตายไหม):
  · 14 พ.ย. 69 รอบ 20:25 — ค้าง 1 ชม. 28 นาที (CPU 0.29 วิ)
  · 14 ธ.ค. 69 รอบ 20:25 — ค้าง 1 ชม. 16 นาที (CPU 0.35 วิ) แล้วรันผ่านตัวห่อจบใน ~1 นาที
รอบที่ค้างจะคา status `running` ไว้ตลอด แล้วตัวจัดคิวจะ **ข้ามรอบถัดไปทุกรอบ**
(`recordedSkips: per_task_limit`) — ค้าง 1 ครั้ง = งานตายจนกว่าจะมีคนไปกด Stop

วิธีแยกว่าค้างแบบนี้จริง (ไม่ใช่แค่ช้า): ดู **CPU time เทียบ ELAPSED** เสมอ
ถ้า CPU นิ่งที่ ~0.3 วิ ขณะ ELAPSED เป็นชั่วโมง = ค้างจริง · ถ้า CPU เดินตาม elapsed
แทบ 1:1 = กำลังคำนวณจริง อย่าฆ่า

ตัวนี้ไม่ได้ reimplement อะไร — เรียกสคริปต์ตัวเดิมผ่าน `runpy` ในชื่อ `__main__`
เหมือนรันตรง ๆ ทุกประการ แค่ตั้ง `socket.setdefaulttimeout()` ไว้ก่อน
จึงไม่ต้องแก้ `tiktok_content_update.py` (ซึ่งรอบอื่นอาจกำลังใช้อยู่)

ใช้:  python3 scripts/tiktok_content_safe.py [--dry-run]
exit: ส่งต่อของ tiktok_content_update.py ตรง ๆ — 0 = อัปเดตแล้ว · 10 = ไม่มีอะไรเปลี่ยน
      · 2 = ไม่ผ่านด่านตรวจ (ไม่เขียนไฟล์)
"""
import json
import runpy
import socket
import sys
from pathlib import Path

# 90 วิต่อหนึ่งการอ่าน/เขียน socket — มากพอสำหรับชีตใหญ่ แต่ไม่ปล่อยให้รอข้ามชั่วโมง
TIMEOUT_SEC = 90
socket.setdefaulttimeout(TIMEOUT_SEC)

# หาสคริปต์จากตำแหน่งไฟล์นี้ ห้ามฝังพาธ Mac ตายตัว — งานตั้งเวลาฝั่ง local รันในแซนด์บ็อกซ์
# ที่ mount โฟลเดอร์ All ไว้คนละที่ และชื่อเซสชันเปลี่ยนทุกรอบ
TARGET = Path(__file__).resolve().parent / 'tiktok_content_update.py'

if not TARGET.is_file():
    print(json.dumps({'status': 'ERROR',
                      'error': 'หา tiktok_content_update.py ไม่เจอ',
                      'detail': str(TARGET)}, ensure_ascii=False))
    sys.exit(2)

# ให้เห็นความคืบหน้าจริงแม้ถูกรันเป็น background task (stdout จะถูก block-buffer
# เมื่อไม่ใช่ tty ทำให้ไฟล์ output นิ่งสนิทจนแยกไม่ออกว่าค้างหรือกำลังทำงาน)
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

sys.argv = [str(TARGET)] + sys.argv[1:]

code = 0
try:
    runpy.run_path(str(TARGET), run_name='__main__')
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
except socket.timeout:
    print(json.dumps({'status': 'ERROR',
                      'error': f'socket timeout {TIMEOUT_SEC}s — Google ไม่ตอบ',
                      'detail': 'ไม่ได้เขียนไฟล์ ให้รายงานว่ารอบนี้ไม่ได้ข้อมูลใหม่'},
                     ensure_ascii=False))
    code = 2

sys.stdout.flush()
print('WRAPPER_EXIT=%d' % code)
sys.exit(code)
