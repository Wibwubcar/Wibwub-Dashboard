#!/bin/bash
# ───────────────────────────────────────────────────────────────────────────
# รอบอัตโนมัติของ "TikTok Live รายวัน"
# เรียกจาก LaunchAgent com.wibwub.tiktoklive เวลา 10:45 · 21:45 ทุกวัน
# ทำตามพรอมป์ scripts/task_prompts/wibwub-tiktok-live-daily.md
#
# งานนี้ไม่ต้องเปิด Chrome ไม่ต้องโหลดไฟล์ — ข้อมูลต้นทางอยู่ในรีโปแล้วทั้งสองฝั่ง
#   gmv      <- TK_PROD_DATA ใน WIBWUB_Dashboard.html  (งาน tiktok-product-daily)
#   adsCost  <- data Ads/ads_daily.json -> tk_ads.live  (งาน ads-daily)
#
# รหัสจบของ tiktok_live_daily.py:
#   0  = อัปเดต + bump sw.js แล้ว -> ต้อง commit
#   10 = ไม่มีอะไรเปลี่ยน            -> ปกติ ไม่ต้อง commit
#   11 = รอข้อมูลต้นทาง (TK_PROD_DATA ยังไม่มีเมื่อวาน) -> ปกติ รอบถัดไปเก็บเอง
#   2  = ไม่ผ่านด่าน                 -> รายงาน ห้ามแก้ตัวเลขเอง
#
# ไม่ได้ตั้ง execute bit — plist เรียกผ่าน /bin/bash <พาธ> โดยตรง
# ───────────────────────────────────────────────────────────────────────────

ROOT="/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All"
LOG="$ROOT/logs/tiktok_live_launchd.log"
PY=/usr/bin/python3

mkdir -p "$ROOT/logs" 2>/dev/null

if [ -f "$LOG" ] && [ "$(wc -c <"$LOG")" -gt 2097152 ]; then
  tail -c 1048576 "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

say() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >>"$LOG"; }

say "── เริ่มรอบ ──"

if [ ! -d "$ROOT" ]; then
  say "❌ เข้าโฟลเดอร์ All ไม่ได้ — ข้ามรอบ (Drive อาจยังไม่ mount)"
  exit 0
fi

cd "$ROOT" || { say "❌ cd ไม่ได้ — จบรอบ"; exit 1; }

OUT=$("$PY" "$ROOT/scripts/tiktok_live_daily.py" 2>&1)
RC=$?
say "tiktok_live_daily.py exit=$RC $OUT"

case "$RC" in
  0) : ;;
  10) say "ℹ️ ไม่มีข้อมูลใหม่ — ปกติ จบรอบ"; say "── จบรอบ ──"; exit 0 ;;
  11) say "ℹ️ รอข้อมูลต้นทาง (TK_PROD_DATA ยังไม่มีของเมื่อวาน) — ปกติ รอบถัดไปเก็บเอง"
      say "── จบรอบ ──"; exit 0 ;;
  2)  say "⛔ ไม่ผ่านด่าน — ไม่ commit ห้ามแก้ตัวเลขเอง"; say "── จบรอบ ──"; exit 0 ;;
  *)  say "⚠️ exit=$RC ที่ไม่รู้จัก — ไม่ commit"; say "── จบรอบ ──"; exit 0 ;;
esac

# ── commit เฉพาะตอน exit 0 · เฉพาะ 2 ไฟล์นี้ ────────────────────────────
TODAY=$(date '+%Y-%m-%d')

ADD=$("$PY" "$ROOT/scripts/gitw.py" add WIBWUB_Dashboard.html sw.js 2>&1)
RC=$?
if [ "$RC" -ne 0 ]; then
  say "⚠️ add ไม่ผ่าน (exit $RC) — ข้อมูลเข้าไฟล์แล้วแต่ยังไม่ได้ commit · $ADD"
  exit 0
fi

CM=$("$PY" "$ROOT/scripts/gitw.py" -c user.name="WIBWUB Bot" \
     -c user.email="marketingwibwub@gmail.com" \
     commit -m "auto-update: TikTok Live รายวัน $TODAY" 2>&1)
RC=$?
case "$RC" in
  0) say "✅ commit แล้ว · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
  1) say "ℹ️ ไม่มีอะไรเปลี่ยน (nothing to commit) — ปกติ" ;;
  3) say "⚠️ ติด lock ของงานอื่น — รอบนี้ไม่ได้ commit (gitw unstage คืนให้แล้ว) จบรอบ" ;;
  *) say "⚠️ commit ไม่ผ่าน exit=$RC · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
esac

# รีเฟรชการ์ดสถานะให้เห็นผลงานรอบนี้ทันที (คืน exit 0 เสมอ · ห้ามใช้ --write-json)
"$PY" "$ROOT/scripts/ops/task_health.py" --refresh >/dev/null 2>&1

# ไม่ต้อง git push — com.wibwub.autopush push ให้เองภายใน 2 นาที
say "── จบรอบ ──"
exit 0
