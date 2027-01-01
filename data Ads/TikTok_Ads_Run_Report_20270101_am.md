# TikTok Ads Download — 2027-01-01 (รอบเช้า 08:25)
📅 ช่วงข้อมูล: 01/01/2570 – 01/01/2570 (บางส่วน ถึง ~08:28)

✅ GMV Max: Campaign overview data 20270101 - 20270101.xlsx — Total 3,990.22 / 70 ออเดอร์ / 14,886.06 / ROI 3.73 / CPA 57.00
✅ Business Ads: WIBWUBCAR-Campaign Report-2027-01-01 to 2027-01-01.xlsx — 516.50 / 5,781 imp / 116 clicks (2 แคมเปญ, sum == แถวรวม)
   - 03.09.26/Follower: 369.39 / 939 / 4
   - C-Ads TOP  CREATOR: 147.11 / 4,842 / 112
รวม TikTok: spend 4,506.72 / revenue 14,886.06 / 70 ออเดอร์ / ROAS 3.30 / CPA 64.38

⛔ Dashboard: **ไม่ได้อัปเดต (ตั้งใจ)** — DATA_PERIODS.jan / TK_BREAKDOWN.jan คือ ม.ค. 2569 (TikTok 897,521)
คีย์เดือนไม่มีปี เขียน ม.ค. 2570 ลงไปจะทับข้อมูลปีก่อน

ต้องแก้ก่อนจึงจะลง ม.ค. 2570 ได้:
- WIBWUB_Ads_Dashboard.html: ADS_MK / ADS_TH / adsMonths() / adsCurKey() รู้จักแค่ 12 เดือน และป้าย "2569" เขียนตายตัว
- scripts/ads/ensure_month.py: ตอบ "มีอยู่แล้ว" เมื่อเจอ jan ของปีก่อน
- งาน Shopee Ads ใช้คีย์ชุดเดียวกัน ต้องแก้พร้อมกัน

หมายเหตุ: สูตร end_ms ในพรอมป์ทำให้ช่วงเลยไป 2 ม.ค. รอบนี้ใช้เวลาปัจจุบันเป็น end แทน
