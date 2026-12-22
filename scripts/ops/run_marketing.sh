#!/bin/bash
# ───────────────────────────────────────────────────────────────────────────
# รอบอัตโนมัติของ "การตลาด vs ยอดขาย"
# เรียกจาก LaunchAgent com.wibwub.marketing เวลา 09:45 · 20:45 ทุกวัน
#
# ทำเฉพาะ "ขั้นที่ 8 + รีเฟรชการ์ดสถานะ" ของ scripts/task_prompts/ads_daily.md
# ซึ่งเป็นส่วนของงานฝั่ง code (wibwub-ads-daily) — ขั้น 2-7 ที่ต้องเปิด Chrome
# เป็นของงานฝั่ง local (wibwub-download-orders-monday 08:35/19:35) ไม่เกี่ยวกับไฟล์นี้
#
#   kol_fetch.py        ดึงยอด KOL จากชีต (service account) -> data Ads/kol_monthly.json
#   marketing_update.py รวม Ads + KOL + ยอดขาย -> เขียน 2 หน้า
#   exit 0 = อัปเดตแล้ว · 10 = ไม่มีอะไรเปลี่ยน (ทั้งคู่ถือว่าผ่าน) · 2 = ไม่ผ่านด่าน
#
# ทั้งสองตัวยิงเน็ตแต่ไม่ได้ตั้ง socket timeout ไว้ เคยค้างเป็นชั่วโมง
# จึงรันผ่าน run_with_timeout.py 90 วินาที — launchd ไม่ยิงรอบใหม่ทับรอบที่ค้าง
# ถ้าปล่อยให้ค้าง งานจะตายถาวรแบบไม่มีใครเห็น
#
# ไม่ได้ตั้ง execute bit — plist เรียกผ่าน /bin/bash <พาธ> โดยตรง
# ───────────────────────────────────────────────────────────────────────────

ROOT="/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All"
LOG="$ROOT/logs/marketing_launchd.log"
PY=/usr/bin/python3
TMO="$ROOT/scripts/ops/run_with_timeout.py"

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

# ── KOL ── ถ้าพังให้รายงานแล้วไปต่อ ห้ามคัดตัวเลขจากชีตมาใส่มือ
OUT=$("$PY" "$TMO" 90 "$ROOT/scripts/marketing/kol_fetch.py" 2>&1)
RC=$?
say "kol_fetch.py exit=$RC $OUT"
[ "$RC" -ne 0 ] && [ "$RC" -ne 10 ] && say "⚠️ kol_fetch ไม่ผ่าน (exit $RC) — ทำขั้นต่อไปต่อ"

# ── รวมข้อมูลเขียน 2 หน้า ──
OUT=$("$PY" "$TMO" 90 "$ROOT/scripts/marketing/marketing_update.py" 2>&1)
RC=$?
say "marketing_update.py exit=$RC $OUT"
case "$RC" in
  0|10) : ;;
  2) say "⛔ ไม่ผ่านด่านตรวจ (exit 2) — ดูข้อความข้างบน" ;;
  *) say "⚠️ exit=$RC ที่ไม่รู้จัก" ;;
esac

# ── commit ── gitw commit เฉพาะไฟล์ที่ระบุ ถ้าไม่มีอะไรเปลี่ยนจะคืน exit 1 เอง
TODAY=$(date '+%Y-%m-%d')

ADD=$("$PY" "$ROOT/scripts/gitw.py" add "data Ads/kol_monthly.json" WIBWUB_Dashboard.html WIBWUB_Mobile.html sw.js 2>&1)
RC=$?
if [ "$RC" -ne 0 ]; then
  say "⚠️ add ไม่ผ่าน (exit $RC) — ข้อมูลเข้าไฟล์แล้วแต่ยังไม่ได้ commit · $ADD"
  exit 0
fi

CM=$("$PY" "$ROOT/scripts/gitw.py" -c user.name="WIBWUB Bot" \
     -c user.email="marketingwibwub@gmail.com" \
     commit -m "auto-update: การตลาด vs ยอดขาย $TODAY" 2>&1)
RC=$?
case "$RC" in
  0) say "✅ commit แล้ว · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
  1) say "ℹ️ ไม่มีอะไรเปลี่ยน (nothing to commit) — ปกติ" ;;
  3) say "⚠️ ติด lock ของงานอื่น — รอบนี้ไม่ได้ commit (gitw unstage คืนให้แล้ว) จบรอบ" ;;
  *) say "⚠️ commit ไม่ผ่าน exit=$RC · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
esac

# รีเฟรชการ์ดสถานะทุกรอบ แม้ไม่มีอะไร commit (คืน exit 0 เสมอ · ห้ามใช้ --write-json)
"$PY" "$ROOT/scripts/ops/task_health.py" --refresh >/dev/null 2>&1

# ไม่ต้อง git push — com.wibwub.autopush push ให้เองภายใน 2 นาที
say "── จบรอบ ──"
exit 0
