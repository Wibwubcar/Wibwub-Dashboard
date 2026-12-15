#!/usr/bin/env python3
"""สร้าง data Ads/followers_tiktok_monthly.json จาก FOL_DATA ใน WIBWUB_Dashboard.html

ทำไมต้องมีไฟล์นี้ (15 ธ.ค. 69): หน้า Ads (`data Ads/WIBWUB_Ads_Dashboard_redesign.html`)
โหลดข้อมูลด้วย fetch() จาก JSON ในโฟลเดอร์เดียวกัน อ่าน `const FOL_DATA` ที่ฝังอยู่ใน
HTML อีกไฟล์ไม่ได้ (WIBWUB_Dashboard.html 1.6 MB — ดึงมาทั้งก้อนทุกครั้งที่เปิดหน้าไม่ไหว)
จึงแปลง FOL_DATA เป็น JSON เล็ก ๆ ให้แทน

**FOL_DATA ยังเป็นแหล่งความจริงเดียว** ไฟล์นี้เป็นของที่สร้างขึ้น ห้ามแก้ด้วยมือ
`update_followers.py` เรียกตัวนี้ทุกรอบหลังเขียน FOL_DATA เสร็จ ตัวเลขจึงตามกันเสมอ
(ต่างจาก followers_meta_monthly.json ที่เก็บด้วยมือจาก Meta Business Suite)

รหัสจบ: 0 = เขียนแล้ว · 10 = เหมือนเดิมไม่ได้เขียน · 2 = หา FOL_DATA ไม่เจอ/ข้อมูลเพี้ยน
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

MONTHS = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน',
          'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม']


def read_dash():
    """(โฟลเดอร์ All, เนื้อ WIBWUB_Dashboard.html) — ยืนยันด้วยการ "อ่านไฟล์ให้ได้"

    ห้ามเช็คด้วย is_dir()/is_file(): โฟลเดอร์ Google Drive บนเครื่องนี้ตอบ False
    แบบหลอก ๆ เป็นช่วง ๆ (ทำ daily-stock ล้ม 4 รอบติด 6 ธ.ค. 69) · สคริปต์อยู่ที่
    <BASE>/scripts/ads/ จึงไล่ขึ้นไปหาตัวที่เปิดไฟล์ dashboard ได้จริง
    """
    here = Path(__file__).resolve()
    for d in here.parents:
        try:
            return d, (d / 'WIBWUB_Dashboard.html').read_text(encoding='utf-8')
        except OSError:
            continue
    die(2, 'เปิด WIBWUB_Dashboard.html ไม่ได้จากโฟลเดอร์ใดเหนือ %s' % here)


def die(code, msg):
    print(json.dumps({'status': 'ERROR', 'error': msg}, ensure_ascii=False))
    sys.exit(code)


def main():
    base, dash = read_dash()
    out_path = base / 'data Ads' / 'followers_tiktok_monthly.json'

    # ชื่อเดือนไทยเต็ม + ปี พ.ศ. · net/end เป็นตัวเลขที่ update_followers.py คำนวณไว้แล้ว
    ent = re.findall(r"\{label:'(\S+) (\d{4})',start:(\d+),end:(\d+),net:(-?\d+)", dash)
    if not ent:
        die(2, 'หา const FOL_DATA ใน WIBWUB_Dashboard.html ไม่เจอ (รูปแบบ label/start/end/net เปลี่ยนไป?)')

    # end_by_month = "ยอด ณ สิ้นเดือน" ตัวจริงจาก FOL_DATA — หน้า Ads ใช้ตอนผู้ใช้เลือก
    # เดือนย้อนหลัง จะได้ไม่ต้องประมาณด้วยการลบ net ถอยหลังแบบที่ Facebook/Instagram ต้องทำ
    net, ends, cur_total, through = {}, {}, None, None
    for th_mo, year_be, _start, end, nt in ent:
        if th_mo not in MONTHS:
            die(2, 'ชื่อเดือนใน FOL_DATA ไม่รู้จัก: %r' % th_mo)
        key = '%d-%02d' % (int(year_be) - 543, MONTHS.index(th_mo) + 1)
        net[key] = int(nt)
        ends[key] = int(end)
        cur_total, through = int(end), key        # รายการสุดท้าย = เดือนล่าสุด

    # ด่าน: ยอดปัจจุบันต้องเป็นหลักหมื่น ไม่ใช่ 0 หรือค่าที่หลุดมาจาก regex ผิดตัว
    if not cur_total or cur_total < 1000:
        die(2, 'ยอดผู้ติดตาม TikTok ล่าสุดดูไม่ถูกต้อง (%r) — ไม่เขียนไฟล์' % cur_total)

    doc = {
        'source': 'const FOL_DATA ใน WIBWUB_Dashboard.html (เขียนโดย update_followers.py)',
        'note': 'ไฟล์นี้สร้างจากสคริปต์ ห้ามแก้ด้วยมือ — แก้ที่ต้นทางคือ FollowerHistory.csv',
        'metric': 'เพิ่มสุทธิรายเดือน (ยอดปลายเดือน − ยอดต้นเดือน) ไม่ใช่ผู้ติดตามใหม่',
        'generated': datetime.now().strftime('%Y-%m-%dT%H:%M'),
        'data_through_month': through,
        'current_total': cur_total,
        'net_by_month': net,
        'end_by_month': ends,
    }
    new = json.dumps(doc, ensure_ascii=False, indent=2) + '\n'

    if out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding='utf-8'))
            same = (old.get('net_by_month') == net and old.get('current_total') == cur_total
                    and old.get('end_by_month') == ends)
        except Exception:
            same = False
        if same:
            print(json.dumps({'status': 'NO_CHANGE', 'months': len(net),
                              'current_total': cur_total}, ensure_ascii=False))
            return 10

    out_path.write_text(new, encoding='utf-8')
    print(json.dumps({'status': 'UPDATED', 'months': len(net), 'current_total': cur_total,
                      'data_through_month': through, 'file': out_path.name}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
