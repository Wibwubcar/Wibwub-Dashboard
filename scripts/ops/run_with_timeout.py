#!/usr/bin/env python3
"""รันสคริปต์อื่นโดยบังคับ socket timeout — ไม่ต้องแก้ตัวสคริปต์เอง

ที่มา: สคริปต์ฝั่ง marketing (kol_fetch.py, marketing_update.py) ไม่ได้ตั้ง
socket timeout ไว้ ถ้า Google หรือ Shipnity ค้างกลางทาง กระบวนการจะรอไม่รู้จบ
(เคยเจอ CPU 0.3 วินาที แต่ ELAPSED เป็นชั่วโมง) · กับงาน launchd ที่ใช้
StartCalendarInterval อาการนี้ร้ายกว่าเดิม เพราะ launchd ไม่ยิงรอบใหม่ทับรอบที่ยังค้าง
งานจึงตายถาวรเงียบ ๆ จนกว่าจะมีคนมาเห็น

วิธีใช้:  python3 run_with_timeout.py <วินาที> <พาธสคริปต์> [อาร์กิวเมนต์...]

ใช้ runpy เพื่อให้สคริปต์เห็น __name__ == "__main__" และ __file__ ตามพาธจริง
(สคริปต์ในรีโปนี้หาโฟลเดอร์ All จากตำแหน่งไฟล์ตัวเอง) · รหัสจบส่งต่อตามเดิม
"""
import runpy
import socket
import sys

if len(sys.argv) < 3:
    print("ใช้: run_with_timeout.py <วินาที> <พาธสคริปต์> [อาร์กิวเมนต์...]", file=sys.stderr)
    raise SystemExit(2)

socket.setdefaulttimeout(float(sys.argv[1]))
target = sys.argv[2]
sys.argv = sys.argv[2:]
runpy.run_path(target, run_name="__main__")
