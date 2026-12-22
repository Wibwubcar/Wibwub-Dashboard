#!/bin/bash
# ───────────────────────────────────────────────────────────────────────────
# รอบอัตโนมัติของ "สถานะงานอัตโนมัติ" (task_health.json)
# เรียกจาก LaunchAgent com.wibwub.taskhealth ทุกชั่วโมง นาทีที่ 17 ช่วง 08:17–23:17
#
# ทำ 2 ขั้นตามพรอมป์ scripts/task_prompts/wibwub-task-health.md
#   1) task_health.py --write-json   (exit 3 = มีงานค้าง ไม่ใช่ความผิดพลาดของรอบ)
#   2) gitw.py add + commit เฉพาะ scripts/ops/task_health.json  (ห้าม add -A)
#
# กฎที่ห้ามแก้:
#   · commit ผ่าน gitw.py เท่านั้น — มันรอ .git/*.lock ให้เอง 5 นาที
#     และ unstage คืนให้ถ้า commit ไม่ผ่าน
#   · gitw exit 3 = รอบนี้ไม่ได้ commit → จบรอบเงียบ ๆ ห้ามวน retry
#     (รอบหน้าอีก 1 ชม. เขียนทับให้เอง) การวนรอจะไปกินสล็อตของงานอื่น
#   · "nothing to commit" (exit 1) = ปกติ ไม่ใช่ error
#   · ห้ามลบ lock ของคนอื่น
#
# ไม่ได้ตั้ง execute bit ไว้ — plist เรียกผ่าน /bin/bash <พาธ> โดยตรง
# ───────────────────────────────────────────────────────────────────────────

ROOT="/Users/thanasablilutanon/Library/CloudStorage/GoogleDrive-thanasab.li@gmail.com/.shortcut-targets-by-id/1-TeohYqk3oWyyTHTbnLIjXW8mAqYowRe/Digital Marketing/claude/All"
LOG="$ROOT/logs/task_health_launchd.log"
PY=/usr/bin/python3

mkdir -p "$ROOT/logs" 2>/dev/null

# ตัดล็อกเมื่อโตเกิน 2 MB เก็บครึ่งท้ายไว้ (รันปีละ ~5,800 รอบ)
if [ -f "$LOG" ] && [ "$(wc -c <"$LOG")" -gt 2097152 ]; then
  tail -c 1048576 "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

say() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >>"$LOG"; }

say "── เริ่มรอบ ──"

if [ ! -d "$ROOT" ]; then
  say "❌ เข้าโฟลเดอร์ All ไม่ได้ — ข้ามรอบ (Drive อาจยังไม่ mount)"
  exit 0
fi

# ── ขั้น 1 — เขียนสถานะ ───────────────────────────────────────────────────
OUT=$("$PY" "$ROOT/scripts/ops/task_health.py" --write-json 2>&1)
RC=$?
say "task_health.py exit=$RC $OUT"

if [ "$RC" -ne 0 ] && [ "$RC" -ne 3 ]; then
  # exit 3 = มีแถว ⛔ หรืออ่านบางส่วนไม่ได้ → ไฟล์เขียนแล้ว ทำต่อได้
  say "❌ เขียนสถานะไม่สำเร็จ (exit $RC) — จบรอบ ไม่ commit"
  exit 1
fi

# ── ขั้น 2 — commit ───────────────────────────────────────────────────────
cd "$ROOT" || { say "❌ cd ไม่ได้ — จบรอบ"; exit 1; }

TODAY=$(date '+%Y-%m-%d')

ADD=$("$PY" "$ROOT/scripts/gitw.py" add scripts/ops/task_health.json 2>&1)
RC=$?
if [ "$RC" -ne 0 ]; then
  # exit 3 = ติด lock ของงานอื่นครบ 5 นาที — จบรอบเงียบ ๆ ห้ามวนรอ
  say "⚠️ add ไม่ผ่าน (exit $RC) — ข้อมูลเข้าไฟล์แล้วแต่ยังไม่ได้ commit · $ADD"
  exit 0
fi

CM=$("$PY" "$ROOT/scripts/gitw.py" -c user.name="WIBWUB Bot" \
     -c user.email="marketingwibwub@gmail.com" \
     commit -m "auto-update: สถานะงานอัตโนมัติ $TODAY" 2>&1)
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
