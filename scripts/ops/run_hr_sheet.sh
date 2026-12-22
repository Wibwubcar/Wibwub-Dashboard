#!/bin/bash
# ───────────────────────────────────────────────────────────────────────────
# รอบอัตโนมัติของ "HR → Google Sheet"
# เรียกจาก LaunchAgent com.wibwub.hrsheet เวลา 10:30 · 20:30 · 00:30 ทุกวัน
#
# ทำตามพรอมป์ scripts/task_prompts/wibwub-hr-sheet.md ทุกขั้น
#   1) hr_update.py sheet-auto        — เขียนชีตผ่าน service account
#                                       ไม่ใช้ Chrome ไม่ใช้ Sheets MCP
#   2) task_health.py --write-json    — ทำทุกรอบ ไม่ว่าขั้น 1 จะผ่านหรือไม่
#   3) gitw.py commit เฉพาะ scripts/hr/hr_state.json + scripts/ops/task_health.json
#
# กฎที่ห้ามแก้:
#   · ห้ามใส่ --force-confirm · ห้ามเพิ่มชื่อพนักงานเอง · ห้ามแก้ค่าที่ HR กรอกไว้
#   · commit ผ่าน gitw.py เท่านั้น ห้าม add -A
#   · gitw exit 3 (ติด lock ของงานอื่น) = จบรอบเงียบ ๆ ห้ามวน retry
#
# ไม่ได้ตั้ง execute bit — plist เรียกผ่าน /bin/bash <พาธ> โดยตรง
# ───────────────────────────────────────────────────────────────────────────

ROOT="/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All"
LOG="$ROOT/logs/hr_sheet_launchd.log"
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

# ── ขั้น 1 — เขียน Google Sheet ───────────────────────────────────────────
OUT=$("$PY" "$ROOT/scripts/hr/hr_update.py" sheet-auto 2>&1)
RC=$?
say "sheet-auto exit=$RC $OUT"

case "$RC" in
  0) : ;;   # APPLIED / PARTIAL / ไม่มีอะไรใหม่ — ปกติทั้งหมด
  5)
    # ⚠️ exit 5 = "names missing from sheet '<แท็บ>' column A"
    # ข้อความจริงถูกกลืนหายใน io.StringIO ของ cmd_sheet_auto จึงไม่เคยพิมพ์ออกมา
    # แปลว่ามีชื่อพนักงานในหน้า Dashboard ที่ยังไม่มีแถวในชีตเดือนนี้
    # ⛔ ห้ามเพิ่มแถวเอง — ต้องให้คนเพิ่ม แล้วรอบถัดไปจะเติมย้อนให้เองทั้งหมด
    say "⛔ exit 5 = มีชื่อพนักงานที่ยังไม่มีแถวในชีตเดือนนี้ — รอคนเพิ่มแถว (ห้ามเพิ่มเอง) · ชีตยังไม่ถูกเขียนรอบนี้"
    ;;
  2) say "⛔ exit 2 = ABORT/ตั้งค่าผิด (ดูข้อความข้างบน) — ชีตไม่ถูกเขียน ห้ามเขียนเอง" ;;
  *) say "⚠️ sheet-auto exit=$RC ที่ไม่รู้จัก — ดูข้อความข้างบน" ;;
esac

# ── ขั้น 2 — เขียนสถานะงาน (ทำทุกรอบเสมอ แม้ขั้น 1 จะล้ม) ─────────────────
TH=$("$PY" "$ROOT/scripts/ops/task_health.py" --write-json 2>&1)
TRC=$?
say "task_health.py exit=$TRC $TH"
if [ "$TRC" -ne 0 ] && [ "$TRC" -ne 3 ]; then
  say "❌ เขียนสถานะงานไม่สำเร็จ (exit $TRC)"
fi

# ── ขั้น 3 — commit ───────────────────────────────────────────────────────
cd "$ROOT" || { say "❌ cd ไม่ได้ — จบรอบ"; exit 1; }

TODAY=$(date '+%Y-%m-%d')

ADD=$("$PY" "$ROOT/scripts/gitw.py" add scripts/hr/hr_state.json scripts/ops/task_health.json 2>&1)
RC=$?
if [ "$RC" -ne 0 ]; then
  say "⚠️ add ไม่ผ่าน (exit $RC) — ข้อมูลเข้าชีต/ไฟล์แล้วแต่ยังไม่ได้ commit · $ADD"
  exit 0
fi

CM=$("$PY" "$ROOT/scripts/gitw.py" -c user.name="WIBWUB Bot" \
     -c user.email="marketingwibwub@gmail.com" \
     commit -m "hr-sheet: รอบอัตโนมัติ $TODAY + สถานะงานอัตโนมัติ" 2>&1)
RC=$?
case "$RC" in
  0) say "✅ commit แล้ว · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
  1) say "ℹ️ ไม่มีอะไรเปลี่ยน (nothing to commit) — ปกติ" ;;
  3) say "⚠️ ติด lock ของงานอื่น — รอบนี้ไม่ได้ commit (gitw unstage คืนให้แล้ว) จบรอบ" ;;
  *) say "⚠️ commit ไม่ผ่าน exit=$RC · $(printf '%s' "$CM" | tail -2 | tr '\n' ' ')" ;;
esac

# ไม่ต้อง git push — com.wibwub.autopush push ให้เองภายใน 2 นาที
say "── จบรอบ ──"
exit 0
