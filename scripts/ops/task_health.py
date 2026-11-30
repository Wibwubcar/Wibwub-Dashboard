#!/usr/bin/env python3
"""ตรวจว่างานตั้งเวลา "ยังทำงานอยู่จริง" ไหม — อ่านอย่างเดียว ไม่แตะทะเบียนงาน

ทำไมต้องมี (28 ต.ค. 69):
  งาน `wibwub-ads-daily` ("การตลาด vs ยอดขาย") ค้างสถานะ running ตั้งแต่ 26 ต.ค. 20:50
  ตัวจัดตารางจึงไม่ยิงรอบใหม่เลย — รอบ 27 ต.ค. เช้า/เย็น และ 28 ต.ค. เช้า หายไปทั้งหมด
  **37 ชั่วโมงโดยไม่มีใครรู้** กว่าจะจับได้ก็ตอนไล่ดู git log ด้วยมือ

ตรวจ 2 ฝั่งคนละวิธี เพราะเข้าถึงข้อมูลได้ไม่เท่ากัน:
  · ฝั่ง local — อ่าน `scheduled-tasks.json` ได้ตรง ๆ (lastRunAt / lastScheduledFor)
    เทียบกับรอบที่ควรจะยิงตาม cron
  · ฝั่ง code — **ไม่มีไฟล์ให้อ่าน** (`~/.claude/scheduled-tasks/<id>/` มีแค่ SKILL.md
    ส่วน lastRunAt/isRunning อยู่ในสโตร์ของแอป ต้องใช้ MCP) -> ตรวจจาก **ผลงานปลายทาง**
    ตาม `scripts/ops/task_expect.json` แทน ซึ่งจับได้ทุกสาเหตุ ไม่ใช่แค่เซสชันค้าง
    (งานถูกปิด · รันแล้วล้มเงียบ · กล่องขออนุญาตไม่มีคนกด · สมาชิกหมดอายุ)

ตรวจ `.git/*.lock` ค้างด้วย — งานตั้งเวลาฝั่ง local **ลบไฟล์ใน .git ไม่ได้**
(พิสูจน์แล้ว 28 ต.ค. 69: git ในแซนด์บ็อกซ์ขึ้น `unable to unlink '.git/objects/../tmp_obj_..':
Operation not permitted`) ทุกรอบที่ commit จึงทิ้ง lock ไว้ให้ฝั่ง Mac มาเก็บ
ถ้า lock ค้างนาน = ทุกงานหลังจากนั้น commit ไม่ได้ทั้งหมด

ใช้:  python3 scripts/ops/task_health.py [--json] [--grace-min 60] [--delay-min 20] [--lock-min 30]
exit: 0 = ปกติ · 3 = มี ⛔ (ให้ขึ้นบรรทัดแรกของรายงานรอบนั้น) · 2 = ตัวตรวจเองมีปัญหา
"""
import sys, io, json, re, glob, argparse, subprocess, hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone


def _find_base():
    p = Path(__file__).resolve()
    for d in (p, *p.parents):
        if (d / 'sw.js').is_file() and (d / '.git').exists():
            return d
    raise SystemExit('หาโฟลเดอร์ All ไม่เจอ — ห้ามเดาพาธ')


BASE = _find_base()
EXPECT = BASE / 'scripts' / 'ops' / 'task_expect.json'
REG_GLOB = str(Path.home() / 'Library' / 'Application Support' / 'Claude' /
               'local-agent-mode-sessions' / '*' / '*' / 'scheduled-tasks.json')


# ───────────────────────── เวลา: บังคับเป็นเวลาไทยเสมอ ─────────────────────────
# แซนด์บ็อกซ์ของงานตั้งเวลาตั้งนาฬิกาเครื่องเป็น **UTC** ถ้าใช้ datetime.now() /
# datetime.fromtimestamp() ตรง ๆ ทุกเวลาที่เขียนลงไฟล์จะเพี้ยนไป 7 ชั่วโมง
#
# เกิดจริง 7 พ.ย. 69: สั่ง `--refresh` ตอน 13:35 แล้ว data_asof ของ TikTok Live
# กลายเป็น "06 Nov 03:41" (ที่ถูกคือ 10:41) และ refreshed_at เป็น 06:35
# แพตช์ไป 13 แถวก่อนจะจับได้ · ไฟล์สถานะนี้คนอ่านเทียบกับนาฬิกาตัวเอง
# เวลาที่ผิด 7 ชม. ทำให้ "สด" กลายเป็น "ค้าง" และกลับกัน
#
# **ห้ามเรียก datetime.now() / datetime.fromtimestamp() ตรง ๆ ในไฟล์นี้อีก**
BKK = timezone(timedelta(hours=7))


def _now():
    """เวลาปัจจุบันตามเวลาไทย (naive) — ใช้แทน datetime.now() ทุกที่"""
    return datetime.now(BKK).replace(tzinfo=None)


def _ts(epoch):
    """epoch -> เวลาไทย (naive) — ใช้กับ mtime ของไฟล์และเวลา commit ของ git"""
    return datetime.fromtimestamp(epoch, BKK).replace(tzinfo=None)


def die(msg, detail=None):
    print(json.dumps({'status': 'ERROR', 'error': msg, 'detail': detail}, ensure_ascii=False))
    sys.exit(2)


# ── cron ─────────────────────────────────────────────────────────────────────
def _field(spec, lo, hi):
    """รองรับ * · a,b,c · a-b · */n (พอสำหรับ cron ที่ใช้จริงในบ้านนี้)"""
    out = set()
    for part in str(spec).split(','):
        step = 1
        if '/' in part:
            part, s = part.split('/', 1)
            step = int(s)
        if part in ('*', ''):
            a, b = lo, hi
        elif '-' in part:
            a, b = (int(x) for x in part.split('-', 1))
        else:
            a = b = int(part)
        out |= set(range(a, b + 1, step))
    return out


def prev_fire(cron, now, back_days=70):   # 70 วัน เพื่อให้ cron รายเดือน (เช่น `0 9 5 * *`) หาเจอ
    """เวลาที่ cron ควรยิงล่าสุด (<= now) · None ถ้าไม่เจอในช่วงที่ไล่ย้อน"""
    try:
        m, h, dom, mon, dow = cron.split()
    except ValueError:
        return None
    M, H = _field(m, 0, 59), _field(h, 0, 23)
    DOM, MON = _field(dom, 1, 31), _field(mon, 1, 12)
    DOW = {d % 7 for d in _field(dow, 0, 7)}
    dom_any, dow_any = str(dom).strip() == '*', str(dow).strip() == '*'
    t = now.replace(second=0, microsecond=0)
    for _ in range(back_days * 24 * 60):
        if t.minute in M and t.hour in H and t.month in MON:
            cd = (t.weekday() + 1) % 7          # python จันทร์=0 -> cron อาทิตย์=0
            # cron มาตรฐาน: ถ้าจำกัดทั้ง dom และ dow ให้ถือว่า "อย่างใดอย่างหนึ่ง"
            ok = (t.day in DOM) if dow_any else (cd in DOW) if dom_any else \
                 (t.day in DOM or cd in DOW)
            if ok:
                return t
        t -= timedelta(minutes=1)
    return None


def iso(s):
    if not s: return None
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(BKK).replace(tzinfo=None)
    except ValueError:
        return None


def hrs(a, b):
    return round((a - b).total_seconds() / 3600, 1)


# ── ฝั่ง local ───────────────────────────────────────────────────────────────
def check_local(now, grace_min, delay_min):
    # เครื่องนี้มีทะเบียนมากกว่า 1 ไฟล์ (คนละ workspace) — เอาเฉพาะอันที่เป็นงาน WIBWUB
    # ไม่งั้นจะไปตรวจงานของโปรเจกต์อื่น (เจอจริง: drhybrid-dashboard-monthly-update)
    out, reg, skipped = [], None, []
    for f in sorted(glob.glob(REG_GLOB)):
        try:
            d = json.loads(Path(f).read_text(encoding='utf-8'))
        except Exception:
            continue
        ts = d.get('scheduledTasks') or []
        mine = [x for x in ts if 'wibwub' in (x.get('filePath') or '').lower()]
        if not mine:
            if ts: skipped.append(Path(f).parts[-3][:8])
            continue
        if reg is None or len(mine) > len(reg):
            reg = mine
    if skipped:
        out.append({'lv': 'ℹ️', 'task': '(ทะเบียนอื่น)',
                    'msg': f'ข้ามทะเบียนของ workspace อื่น {len(skipped)} ไฟล์ — ไม่ใช่งาน WIBWUB'})
    if reg is None:
        # อ่านทะเบียนไม่ได้ = **เรื่องปกติเมื่อรันในแซนด์บ็อกซ์/bridge VM** ซึ่งมองไม่เห็น
        # ~/Library/Application Support ของผู้ใช้ · ไม่ใช่สัญญาณว่างานไม่ได้รัน
        # จึงเป็น ℹ️ ไม่ใช่ ⛔ (ถ้าเป็น ⛔ จะคืน exit 3 แล้วไปขึ้นบรรทัดแรกของทุกรอบ
        # ทั้งที่ผลงานปลายทางถูกตรวจด้วย local_tasks อยู่แล้ว — ผู้ใช้สั่งแก้ 5 พ.ย. 69)
        return [{'lv': 'ℹ️', 'task': '(ทะเบียนงาน local)',
                 'msg': 'อ่าน scheduled-tasks.json ไม่ได้ (รันในแซนด์บ็อกซ์) — '
                        'ข้ามการตรวจเวลารันของงาน local ใช้ผลงานปลายทางตัดสินแทน'}]
    for t in reg:
        if not t.get('enabled'):
            continue
        name = (t.get('filePath') or '').split('/Scheduled/')[-1].split('/')[0] or t.get('id')
        cron, last = t.get('cronExpression', ''), iso(t.get('lastRunAt'))
        exp = prev_fire(cron, now)
        if exp is None:
            out.append({'lv': '⛔', 'task': name, 'msg': f'อ่าน cron ไม่ออก: {cron}'}); continue
        if last is None:
            out.append({'lv': '⛔', 'task': name, 'msg': 'ไม่เคยมีบันทึกการรัน'}); continue
        late = (now - exp).total_seconds() / 60
        if last < exp and late > grace_min:
            out.append({'lv': '⛔', 'task': name,
                        'msg': f'รอบ {exp.strftime("%d %b %H:%M")} ไม่ได้รัน '
                               f'(รอบล่าสุด {last.strftime("%d %b %H:%M")} · ค้าง {hrs(now, last)} ชม.)'})
            continue
        sch = iso(t.get('lastScheduledFor'))
        if sch and (last - sch).total_seconds() / 60 > delay_min:
            out.append({'lv': '⚠️', 'task': name,
                        'msg': f'รอบล่าสุดเริ่มช้า {round((last - sch).total_seconds() / 60)} นาที '
                               f'(ตั้งไว้ {sch.strftime("%H:%M")} เริ่มจริง {last.strftime("%H:%M")}) '
                               f'— น่าจะติดเพดาน 3 งานพร้อมกัน'})
        else:
            out.append({'lv': '✅', 'task': name,
                        'msg': f'รอบล่าสุด {last.strftime("%d %b %H:%M")}'})
    return out


# ── ฝั่ง code ────────────────────────────────────────────────────────────────
def _git_last(pattern):
    r = subprocess.run(['git', '-C', str(BASE), 'log', '-1', '--format=%ct',
                        '--extended-regexp', f'--grep={pattern}'],
                       capture_output=True, text=True)
    s = r.stdout.strip()
    return _ts(int(s)) if s.isdigit() else None


def _git_times(pattern, days=7):
    """เวลาของ commit **ทุกตัว** ที่ข้อความตรง pattern ในช่วงหลัง

    ใช้ตอบว่า "รอบไหนมีผลงานออก" ย้อนหลังได้ ต่างจาก _git_last ที่ตอบได้แค่รอบล่าสุด
    """
    r = subprocess.run(['git', '-C', str(BASE), 'log', '--since=%d.days' % days,
                        '--extended-regexp', '--format=%ct', '--grep=' + pattern],
                       capture_output=True, text=True)
    return sorted(_ts(int(x)) for x in r.stdout.split() if x.isdigit())


def round_had_artifact(start, end, art_at, art_times):
    """รอบที่เริ่ม `start` (จบที่ `end`) มีผลงานออกไหม · **None = บอกไม่ได้**

    ผู้ใช้สั่ง 6 พ.ย. 69: "ล้มติดกัน N รอบ" ให้นับเฉพาะรอบที่ **ผลงานไม่ออก**
    รอบที่มีขั้นสะดุดแล้วลองใหม่จนมีผลงาน ไม่ใช่รอบที่ล้ม
    None ถือเป็น "ไม่นับว่าล้ม" เสมอ — เตือนน้อยไว้ดีกว่าเตือนผิด
    """
    if start is None:
        return None
    pad = timedelta(minutes=2)
    if art_at is not None and art_at >= start - pad:
        return True            # ผลงานล่าสุดเป็นของรอบนี้เอง
    if art_times is None:
        return None            # ไม่มีประวัติผลงานให้ไล่ (kind ที่วัดได้แค่ค่าล่าสุด)
    return any(start - pad <= t <= end for t in art_times)


def check_code(now):
    out = []
    try:
        cfg_all = json.loads(EXPECT.read_text(encoding='utf-8'))
        cfg = cfg_all['code_tasks']
    except Exception as e:
        return [{'lv': '⛔', 'task': '(task_expect.json)',
                 'msg': f'อ่านไม่ได้: {type(e).__name__} — ตรวจฝั่ง code ไม่ได้ทั้งหมด'}]
    for tid, c in cfg.items():
        label, kind, maxh = c.get('label', tid), c.get('kind'), c.get('max_age_hours', 24)
        seen = None
        if kind == 'git_grep':
            seen = _git_last(c['pattern'])
        elif kind in ('mtime', 'regex_date'):
            fp = BASE / c['file']
            if not fp.exists():
                lv = '⚠️' if c.get('optional_file') else '⛔'
                out.append({'lv': lv, 'task': label, 'msg': f'ไม่พบไฟล์ {c["file"]}'}); continue
            if kind == 'mtime':
                seen = _ts(fp.stat().st_mtime)
            else:
                m = re.search(c['pattern'], fp.read_text(encoding='utf-8'))
                if not m:
                    out.append({'lv': '⛔', 'task': label,
                                'msg': f'หาแพทเทิร์นใน {c["file"]} ไม่เจอ — รูปแบบไฟล์อาจเปลี่ยน'}); continue
                seen = datetime.strptime(m.group(1), '%Y-%m-%d')
        elif kind == 'none':
            out.append({'lv': 'ℹ️', 'task': label,
                        'msg': 'ตรวจจากไฟล์ไม่ได้ — ' + c.get('note', '')[:90]}); continue
        else:
            out.append({'lv': '⛔', 'task': label, 'msg': f'kind ไม่รู้จัก: {kind}'}); continue
        if seen is None:
            out.append({'lv': '⛔', 'task': label, 'msg': 'ไม่พบหลักฐานว่าเคยมีผลงานเลย'}); continue
        age = hrs(now, seen)
        lv = '⛔' if age > maxh else '✅'
        # งานที่กินข้อมูลจากชีตที่ทีมกรอก: ผลงานไม่ขยับมักแปลว่าทีมยังไม่กรอก ไม่ใช่งานล้ม
        # ตัวตรวจหน้าสถานะ (build_status) คิดแบบนี้อยู่แล้ว — ตรงนี้เคยไม่คิด จึงรายงานสวนกันเอง
        # (2 พ.ย. 69: sales-update ฝั่ง code หน้าสถานะขึ้น 📝 แต่คำสั่งนี้ขึ้น ⛔ แล้วคืน exit 3)
        if lv == '⛔':
            # งานที่ Claude เก็บข้อมูลเอง ต้องไม่ขึ้นว่า "รอทีมกรอกชีต" ในบรรทัดนี้ด้วย
            # (build_status แก้ไปแล้วตอน e36ff25 แต่ทางนี้ยังพูดคนละเรื่องกับหน้าสถานะ)
            sp = (cfg_all.get('self_paced_tasks') or {}).get(tid)
            if sp:
                # ฟังก์ชันนี้ไม่รู้จัก cron ของงาน — spec ต้องมีคีย์ `cron` ของรอบที่รออยู่เอง
                row = self_paced_row(sp, None, now, age / 24.0)
                out.append({'lv': 'ℹ️', 'task': label,
                            'msg': ('%s · %s · ผลงานล่าสุด %s (%s ชม.)'
                                    % (row['status'], sp.get('note', '')[:70],
                                       seen.strftime('%d %b %H:%M'), age))})
                continue
            sw = sheet_wait_row(tid, cfg_all, now)
            if sw:
                out.append({'lv': '⚠️' if sw[1] else 'ℹ️', 'task': label,
                            'msg': ('%s · ผลงานล่าสุด %s (%s ชม.)'
                                    % (sw[0], seen.strftime('%d %b %H:%M'), age))})
                continue
        # git_grep: ไม่มี commit ไม่ได้แปลว่าไม่ได้รัน (NO_CHANGE ก็ไม่ commit) -> เขียนให้ตรง
        tail = (' — ไม่มีผลงาน อาจรันแล้วแต่ไม่มีข้อมูลใหม่ ให้ไปดูว่างานยังรันอยู่ไหมก่อนสรุป'
                if lv == '⛔' and kind == 'git_grep' else '')
        out.append({'lv': lv, 'task': label,
                    'msg': f'ผลงานล่าสุด {seen.strftime("%d %b %H:%M")} ({age} ชม. · เกณฑ์ {maxh}){tail}'})
    return out


def check_locks(now, lock_min):
    """`.git/*.lock` ค้าง = ทุกงานหลังจากนั้น commit ไม่ได้

    ไม่ลบให้ — หน้าที่ลบเป็นของฝั่ง Mac (launchd) เพราะแซนด์บ็อกซ์ของงานตั้งเวลา
    ไม่มีสิทธิ์ลบไฟล์ใน .git · ตัวตรวจนี้แค่บอกว่ามีค้างอยู่
    """
    g = BASE / '.git'
    out = []
    try:
        locks = sorted(g.rglob('*.lock'))
    except Exception as e:
        return [{'lv': '⛔', 'task': '(.git lock)', 'msg': f'อ่าน .git ไม่ได้: {type(e).__name__}'}]
    old = []
    for p in locks:
        try:
            age = (now - _ts(p.stat().st_mtime)).total_seconds() / 60
        except OSError:
            continue
        if age > lock_min:
            old.append(f'{p.relative_to(g)} ({age:.0f} นาที)')
    if old:
        out.append({'lv': '⛔', 'task': '(.git lock ค้าง)',
                    'msg': 'ค้างอยู่ ' + ' · '.join(old[:4]) +
                           ' — ทุกงานที่ commit หลังจากนี้จะล้มจนกว่าจะถูกลบ '
                           '(ฝั่ง Mac เท่านั้นที่ลบได้ · งานตั้งเวลาลบเองไม่ได้)'})
    # เศษ tmp_obj_* ที่ git ในแซนด์บ็อกซ์ลบไม่ได้ — ไม่บล็อกงาน แต่โตวันละ ~100 ไฟล์
    try:
        tmp = list(g.glob('objects/*/tmp_obj_*'))
    except Exception:
        tmp = []
    if len(tmp) > 1500:
        mb = sum(p.stat().st_size for p in tmp) / 1024 / 1024
        out.append({'lv': '⚠️', 'task': '(.git objects)',
                    'msg': f'เศษไฟล์ tmp_obj_* {len(tmp)} ไฟล์ ({mb:.0f} MB) — ไม่บล็อกงาน '
                           'แต่ควรให้ฝั่ง Mac กวาดทิ้ง'})
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ชั้นสถานะรายงาน (29 ต.ค. 69) — อ่านไฟล์เซสชันจริง แล้วเขียน task_health.json
# ให้หน้า Dashboard อ่าน · ผู้ใช้มองไม่เห็นเซสชันของงานตั้งเวลาในแอป จึงต้องมีหน้านี้
#
# ⚠️ รันได้จากงานฝั่ง code เท่านั้น — ฝั่ง local อยู่ในแซนด์บ็อกซ์ อ่าน
#    ~/Library/Application Support ไม่ได้ · อ่านไม่ได้ต้องขึ้น "ตรวจไม่ได้" ห้ามขึ้น "ปกติ"
# ⚠️ repo เป็นสาธารณะ — JSON ที่เขียนออกไปห้ามมีพาธในเครื่อง session id ชื่อบัญชี อีเมล
# ═════════════════════════════════════════════════════════════════════════════
SESS_CODE = str(Path.home() / 'Library' / 'Application Support' / 'Claude' /
                'claude-code-sessions' / '*' / '*' / 'local_*.json')
SESS_LOCAL = str(Path.home() / 'Library' / 'Application Support' / 'Claude' /
                 'local-agent-mode-sessions' / '*' / '*' / 'local_*.json')
PROJ_GLOB = str(Path.home() / '.claude' / 'projects' / '*')

NOT_STARTED_MIN = 20      # งาน local เริ่มช้าได้ถึง ~15 นาทีเป็นปกติ (วัดจริง 29 ต.ค. 69)
SILENT_MIN = 15           # เซสชันเงียบเกินเท่านี้ + ผลงานยังไม่ออก = ค้าง
STALE_HOURS = 14          # task_health.json เก่ากว่านี้ = ตัวตรวจเองไม่ได้รัน


def _ms(v):
    try:
        return _ts(float(v) / 1000)
    except (TypeError, ValueError):
        return None


def load_sessions(pattern):
    """{taskId: [เซสชันเรียงจากเก่าไปใหม่]} · (None, เหตุผล) ถ้าอ่านไม่ได้"""
    files = glob.glob(pattern)
    if not files:
        return None, 'ไม่พบไฟล์เซสชัน (อ่านโฟลเดอร์ไม่ได้ หรือรันจากฝั่ง local)'
    by = {}
    for f in files:
        try:
            d = json.loads(Path(f).read_text(encoding='utf-8'))
        except Exception:
            continue
        tid = d.get('scheduledTaskId')
        if not tid:
            continue
        by.setdefault(tid, []).append(d)
    for v in by.values():
        v.sort(key=lambda x: x.get('createdAt') or 0)
    return by, None


ERR_PATS = ('"status": "ERROR"', '\\"status\\": \\"ERROR\\"',
            '"status":"ERROR"', '\\"status\\":\\"ERROR\\"')


def _transcript(sess):
    """พาธบันทึกของเซสชัน · ฝั่ง code = ~/.claude/projects/<โปรเจกต์>/<cliSessionId>.jsonl
    ฝั่ง local = <workspace>/<8 ตัวแรกของ sessionId>/audit.jsonl"""
    cli = sess.get('cliSessionId')
    if cli:
        g = glob.glob(str(Path(PROJ_GLOB) / (cli + '.jsonl')))
        if g:
            return g[0]
    # sessionId มาเป็น 'local_<uuid>' — โฟลเดอร์ audit ใช้ 8 ตัวแรกของ uuid ไม่ใช่ของทั้งก้อน
    sid = (sess.get('sessionId') or '').replace('local_', '', 1)[:8]
    if sid:
        for f in glob.glob(SESS_LOCAL):
            cand = Path(f).parent / sid / 'audit.jsonl'
            if cand.exists():
                return str(cand)
    return None


def known_errors_for(task_id, cfg_all, side=''):
    """ข้อความ error ที่ยอมรับได้ของ 'งานนี้เท่านั้น'

    ผูกกับชื่องาน + ข้อความเต็มประโยค ตั้งใจให้แคบ: error เดียวกันในงานอื่นต้องยังเตือน
    และคำกว้าง ๆ (สั้นกว่า 25 ตัวอักษร) ถูกปฏิเสธ กันเผลอใส่ 'ERROR' แล้วปิดตาทั้งระบบ

    คีย์แบบ 'local:<id>' / 'code:<id>' ชนะคีย์ชื่อเปล่า เพราะ id ซ้ำกันข้ามฝั่งได้
    (wibwub-sales-update มีทั้งสองฝั่ง) คีย์ชื่อเปล่ายังใช้ได้เพื่อความเข้ากันได้ย้อนหลัง
    """
    ke = cfg_all.get('known_errors') or {}
    spec = ke.get('%s:%s' % (side, task_id)) if side else None
    if spec is None:
        spec = ke.get(task_id)
    out = []
    for e in (spec or []):
        t = (e.get('text') or '').strip()
        if len(t) >= 25:
            out.append(t)
    return out


def session_facts(sess, now, allow=()):
    """ข้อเท็จจริงที่อ่านได้จริงของเซสชันหนึ่งรอบ — ไม่เดาสถานะ

    **ไม่มีสัญญาณ "จบแล้ว" ที่เชื่อถือได้ฝั่ง code** — บันทึกของฝั่งนั้นไม่มี event
    `result` แบบฝั่ง local (ตรวจแล้ว 29 ต.ค. 69: มีแต่ assistant/api-request/cost-state)
    และ `isRunning` อยู่ในสโตร์ของแอป อ่านจากสคริปต์ไม่ได้
    จึงใช้ "เงียบนานแค่ไหน" คู่กับ "ผลงานปลายทางออกหรือยัง" ตัดสินแทน ตามที่ผู้ใช้กำหนด
    """
    la = _ms(sess.get('lastActivityAt'))
    f = {'silent_min': round((now - la).total_seconds() / 60) if la else None,
         'has_result': None, 'has_error': None, 'ended_with_text': None,
         'known_error_hits': 0}
    p = _transcript(sess)
    if not p:
        return f
    try:
        txt = io.open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return f
    f['has_result'] = ('"type": "result"' in txt) or ('"type":"result"' in txt)
    f['has_error'] = any(e in txt for e in ERR_PATS)
    f['known_error_hits'] = 0
    if f['has_error'] and allow:
        hits = sum(txt.count(a) for a in allow)
        if hits:
            f['known_error_hits'] = hits
            # ยกเว้นได้เฉพาะเมื่อ "ทุก error ที่เจอ" อยู่ในรายการที่รู้จัก
            # นับคร่าว ๆ จากจำนวนครั้งที่สตริง error โผล่ เทียบกับที่ยกเว้นได้
            raw = sum(txt.count(e) for e in ERR_PATS)
            if hits >= raw:
                f['has_error'] = False
    # สัญญาณ "รอบนี้จบแล้ว" ที่เชื่อได้ที่สุด = ข้อความ assistant ก้อนสุดท้ายเป็น text
    # (รายงานปิดท้าย) ไม่ใช่ tool_use ที่ค้างรออนุญาต
    #   ตรวจกับเหตุการณ์จริง 28 ต.ค. 69: HR 20:30 ที่ค้าง -> ['tool_use'] ไม่มี text
    #   ส่วน tiktok-content / tiktok-live รอบเดียวกันที่จบปกติ -> ['text']
    # ข้อจำกัด: รอบที่ถูกสั่งหยุดจะได้เขียนรายงานตอนถูกหยุด ย้อนหลังจึงดูเหมือนจบปกติ
    # (ads-daily 28 ต.ค. 20:45) — ตอนค้างอยู่จริงยังไม่มี text ตัวตรวจจึงจับได้ในเวลาจริง
    last = None
    for line in txt.split('\n'):
        if '"assistant"' not in line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get('type') == 'assistant':
            last = o
    if last is not None:
        cs = (last.get('message') or {}).get('content') or []
        f['ended_with_text'] = any(c.get('type') == 'text' and (c.get('text') or '').strip()
                                   for c in cs)
    return f


TH_MONTHS = {'ม.ค.': 1, 'ก.พ.': 2, 'มี.ค.': 3, 'เม.ย.': 4, 'พ.ค.': 5, 'มิ.ย.': 6,
             'ก.ค.': 7, 'ส.ค.': 8, 'ก.ย.': 9, 'ต.ค.': 10, 'พ.ย.': 11, 'ธ.ค.': 12}


def _th_md(m, cfg, now):
    """แปลง (เดือนไทย, วัน) ที่จับได้ -> datetime โดยเดาปีเป็นปีล่าสุดที่ยังไม่เลยวันนี้

    ใช้กับป้ายบนหน้าเว็บที่เขียนแค่ "พ.ย. (1-7)" ซึ่งไม่มีปีอยู่ในตัวเอง
    คืน None ถ้าแปลงไม่ได้ ผู้เรียกจะรายงานว่า 'ไม่พบหลักฐานผลงาน' ตามปกติ
    """
    try:
        mo = TH_MONTHS.get(m.group(cfg.get('group_month', 1)).strip())
        day = int(m.group(cfg.get('group_day', 2)))
    except (IndexError, ValueError, AttributeError):
        return None
    if not mo:
        return None
    for y in (now.year, now.year - 1):
        try:
            d = datetime(y, mo, day)
        except ValueError:
            continue
        if d <= now:
            return d
    return None


def artifact_age(cfg, now):
    """(อายุเป็นชั่วโมง, ข้อความเวลา, datetime ของผลงาน) · (None, เหตุผล, None) ถ้าตรวจไม่ได้"""
    kind = cfg.get('kind')
    if kind == 'git_grep':
        seen = _git_last(cfg['pattern'])
    elif kind in ('mtime', 'regex_date', 'regex_dt', 'regex_th_md'):
        fp = BASE / cfg['file']
        # ห้ามใช้ fp.exists() เป็นด่าน — stat บนโฟลเดอร์ Drive ตอบ False หลอกได้
        # (เคส daily-stock 3-4 พ.ย. 69) ให้เปิดไฟล์จริงแล้วรับ OSError แทน
        try:
            if kind == 'mtime':
                seen = _ts(fp.stat().st_mtime)
                txt = None
            else:
                txt = fp.read_text(encoding='utf-8')
        except OSError:
            return None, 'อ่านไฟล์ผลงานไม่ได้', None
        if txt is not None:
            m = re.search(cfg['pattern'], txt)
            if not m:
                seen = None
            elif kind == 'regex_date':
                seen = datetime.strptime(m.group(1), '%Y-%m-%d')
            elif kind == 'regex_th_md':
                # ป้ายวันที่ภาษาไทยที่ไม่มีปีในตัวมันเอง (เช่น AF_MO = [... "พ.ย. (1-7)"])
                # เลือกปีที่ทำให้เป็น "วันที่ล่าสุดที่ยังไม่เลยวันนี้" — ไม่ต้องพึ่ง const ปี
                seen = _th_md(m, cfg, now)
            else:
                # regex_dt = เอาเวลาด้วย เพื่อให้เกณฑ์ชั่วโมงใช้ได้จริงกับงานวันละ 2 รอบ
                # (regex_date ปัดเป็น 00:00 รอบเย็นจะกลายเป็น "ค้าง 19 ชม." ทั้งที่เพิ่งรัน)
                seen = datetime.fromisoformat(m.group(1))
    else:
        return None, 'งานนี้ไม่มีผลงานปลายทางให้ตรวจ', None
    if seen is None:
        return None, 'ไม่พบหลักฐานผลงาน', None
    return hrs(now, seen), seen.strftime('%d %b %H:%M'), seen


# ═════════════════════════════════════════════════════════════════════════════
# SKILL.md ตัวจริง vs พรอมป์ในรีโป (4 พ.ย. 69)
#
# ที่มา: 076ca94 แก้ขั้น 0 ของ daily-stock ใน `scripts/task_prompts/` แต่ตัวจริงที่
# งานตั้งเวลาอ่านอยู่ที่ `~/Documents/Claude/Scheduled/<งาน>/SKILL.md` ไม่ถูกแก้
# → รอบ 19:00 ของวันเดียวกันยังล้มที่ `⛔ ไม่พบ BASE` เป็นรอบที่ 5 โดยตัวตรวจขึ้น ✅
#
# ⚠️ ห้ามเทียบ sha ทุกงาน — ตัวจริงของ 22 งานเป็น wrapper สั้น ๆ ที่สั่งว่า
#    "อ่านไฟล์ในรีโปแล้วทำตาม" + กติกาประจำรอบของตัวเอง ต่างจากรีโปโดยตั้งใจ
#    จึงแยกโหมด: copy = ต้องตรงทุกไบต์ · markers = ดูแค่ว่ามีแพทเทิร์นที่เลิกใช้แล้วไหม
# ⚠️ รันได้เฉพาะบนเครื่อง Mac — งาน local อยู่ในแซนด์บ็อกซ์ อ่าน ~/Documents ไม่ได้
#    อ่านไม่ได้ให้เงียบ ห้ามขึ้น ⚠️ ปลอมทุกรอบ
# ═════════════════════════════════════════════════════════════════════════════
LIVE_SKILL_DIR = Path.home() / 'Documents' / 'Claude' / 'Scheduled'

DRIFT_MARKERS = [
    ('os.path.isdir(BASE', 'เช็ค BASE ด้วย stat (stat บนโฟลเดอร์ Drive ตอบ False หลอก)'),
    ('os.path.isfile(BASE', 'เช็ค BASE ด้วย stat (stat บนโฟลเดอร์ Drive ตอบ False หลอก)'),
    ('$(date', 'ใช้ $(date) ในคำสั่ง (เด้งกล่องขออนุญาตที่ไม่มีคนกด → รอบค้าง)'),
    ('mv ".git/', 'สั่งย้าย lock ของคนอื่น'),
    ('stale-%d-%s', 'สั่งย้าย lock ของคนอื่น'),
    ('รอ 20 วินาที', 'สั่งวน retry lock เอง (gitw.py รอและ unstage ให้แล้ว)'),
    ('[ -d "$d/scripts" ]', 'เช็ค BASE ด้วย [ -d ] ในลูป for ของ bash'),
    ('ห้ามใช้พาธ `/sessions/', 'สั่งห้ามใช้พาธ /sessions ทั้งที่เป็นพาธเดียวที่ใช้ได้เมื่อได้ Linux sandbox'),
]

# แพทเทิร์นที่ต้องใช้ regex เพราะต้องดู **บริบทของบรรทัด** ไม่ใช่แค่มีคำนั้นอยู่ (6 พ.ย. 69)
#
# ที่มา: พรอมป์เกือบทุกตัวพูดถึง `git push` / สคริปต์ช่วย push อยู่แล้ว — แต่พูดในฐานะ
# **ข้อห้าม** ("ไม่ต้อง …", "ห้ามบอกผู้ใช้ให้กด …") การจับด้วยคำเปล่า ๆ จะขึ้นเตือนทั้งบ้าน
# จึงจับเฉพาะบรรทัดที่ "สั่งให้ทำ" คือบรรทัดที่ **ไม่มีคำปฏิเสธ/คำเล่าย้อนหลัง** อยู่ด้วย
#
# เจอจริง 6 พ.ย. 69 จากการไล่ดูตัวจริงทั้ง 23 งาน: ที่ยังสั่งแบบเก่ามี 3 ตัว
#   · wibwub-tiktok-product-daily (แก้แล้วรอบนี้ — เปลี่ยนเป็นโหมด copy)
#   · wibwub-shopee-live-daily    (สั่ง commit ด้วย git ตรง + ให้ผู้ใช้กดสคริปต์ push เอง)
#   · wibwub-download-tiktok-ads  (ขั้นที่ 7 ยังบอกให้ผู้ใช้ double-click สคริปต์ push)
NEG = ('ห้าม|ไม่ต้อง|ไม่ใช่|ไม่มีผล|เลิกใช้|ตายแล้ว|ทั้งที่|เคย|ก่อนหน้านี้|มาร์กเกอร์'
       '|Do NOT|do not')
DRIFT_RX = [
    (r'(?m)^(?!.*(?:' + NEG + r')).*push_now',
     'สั่ง/เตือนให้กดสคริปต์ push เอง (launchd com.wibwub.autopush push ให้เองใน 2 นาที)'),
    (r'(?m)^\s*git\s+(?:add|commit|push|reset)\b',
     'สั่ง git ตรงในคำสั่ง — ต้องผ่าน gitw.py (git ตรงกวาดไฟล์ที่งานอื่น stage ค้างไว้ '
     'และตั้งแต่ 4 พ.ย. 69 มี hook ตีกลับ รอบนั้นจะล้มทั้งรอบ)'),
    ('git push origin',
     'สั่ง push ขึ้น remote เอง (launchd com.wibwub.autopush ทำให้อยู่แล้ว)'),
]

# ข้อความที่ "ต้องมี" ในพรอมป์ตัวจริงทุกตัว — ไม่มี = กฎใหม่ยังไม่ถึงรอบจริง
REQUIRED = [
    ('ห้ามเรียกเครื่องมือขอสิทธิ์ลบไฟล์',
     'ไม่มีกฎห้ามเรียกเครื่องมือขอสิทธิ์ลบไฟล์ (เคสค้าง 81 นาที 5 พ.ย. 69)'),
]


def check_skill_sync():
    """เทียบ SKILL.md ตัวจริงกับพรอมป์ในรีโป ตามกติกาใน task_expect.json -> skill_sync"""
    try:
        cfg = json.loads(EXPECT.read_text(encoding='utf-8')).get('skill_sync') or {}
    except Exception:
        return []
    out, unread = [], []
    for folder in sorted(k for k in cfg if not k.startswith('_')):
        spec = cfg[folder] or {}
        live = LIVE_SKILL_DIR / folder / 'SKILL.md'
        try:
            lt = live.read_text(encoding='utf-8')
        except OSError:
            unread.append(folder)
            continue
        why = []
        if spec.get('mode') == 'copy':
            rel = spec.get('repo') or (folder + '.md')
            rp = BASE / 'scripts' / 'task_prompts' / rel
            try:
                rt = rp.read_text(encoding='utf-8')
            except OSError:
                why.append('ไม่พบพรอมป์คู่ในรีโป (%s)' % rel)
            else:
                if hashlib.sha256(lt.encode()).hexdigest() != \
                   hashlib.sha256(rt.encode()).hexdigest():
                    why.append('ตัวจริงไม่ตรงกับ scripts/task_prompts/%s '
                               '(%d vs %d ไบต์) — การแก้ในรีโปยังไม่มีผลกับรอบจริง'
                               % (rel, len(lt.encode()), len(rt.encode())))
        for pat, reason in DRIFT_MARKERS:
            if pat in lt and reason not in why:
                why.append(reason)
        for rx, reason in DRIFT_RX:
            if re.search(rx, lt) and reason not in why:
                why.append(reason)
        for pat, reason in REQUIRED:
            if pat not in lt and reason not in why:
                why.append(reason)
        if why:
            out.append({'lv': '⚠️', 'task': '(SKILL.md) ' + folder,
                        'msg': ' · '.join(why)})
    if unread and len(unread) == len(cfg):
        return [{'lv': 'ℹ️', 'task': '(SKILL.md)',
                 'msg': 'อ่านตัวจริงไม่ได้ทั้งหมด — ตัวตรวจนี้รันได้เฉพาะบนเครื่อง Mac '
                        '(งาน local อยู่ในแซนด์บ็อกซ์)'}]
    for f in unread:
        out.append({'lv': '⚠️', 'task': '(SKILL.md) ' + f,
                    'msg': 'มีในกติกาแต่อ่านไฟล์ตัวจริงไม่ได้ — งานถูกลบหรือเปลี่ยนชื่อโฟลเดอร์?'})
    return out


DESC_TIME = re.compile(r'[0-2]?\d:[0-5]\d')


def desc_vs_cron(prompt_file, cron):
    """เทียบเวลาใน description ของไฟล์พรอมป์กับ cron จริง"""
    fp = BASE / 'scripts' / 'task_prompts' / prompt_file if prompt_file else None
    if not fp or not fp.exists():
        return None, 'ไม่มีไฟล์พรอมป์ให้เทียบ'
    desc = None
    for line in fp.read_text(encoding='utf-8', errors='replace').split('\n')[:12]:
        if line.startswith('description:'):
            desc = line[12:].strip(); break
    if not desc:
        return None, 'ไม่มี description ให้เทียบ'
    got = set(DESC_TIME.findall(desc))
    if not got:
        return None, 'description ไม่ได้ระบุเวลา'
    try:
        mi, hh = cron.split()[0], cron.split()[1]
        want = {'%02d:%02d' % (int(h), int(m))
                for h in hh.split(',') if h.isdigit()
                for m in mi.split(',') if m.isdigit()}
    except Exception:
        return None, 'อ่าน cron ไม่ออก'
    if not want:
        return None, 'cron ไม่ใช่รูปแบบที่เทียบได้'
    # ถือว่า "ตรง" เมื่อ description ครอบคลุมเวลาของตัวเองครบ — เวลาส่วนเกินปล่อยผ่าน
    # เพราะพรอมป์หลายไฟล์อ้างเวลาของงานอื่นไว้ในตารางอ้างอิงโดยตั้งใจ
    # (เช่น wibwub-hr-sheet.md อ้างรอบของงาน local fastmoss · wibwub-content-sheet.md
    #  อ้างทั้งรอบที่ตัวเองถูกเรียกจาก local และจาก code) ถ้าเทียบแบบเท่ากันเป๊ะจะขึ้นเตือนผิด
    if want <= got:
        return True, '%s ครอบคลุม cron %s' % ('/'.join(sorted(got)), '/'.join(sorted(want)))
    return False, 'description %s · cron จริง %s' % ('/'.join(sorted(got)) or '—',
                                                      '/'.join(sorted(want)))


def build_status(now):
    """รวมทุกอย่างเป็นแถวพร้อมขึ้นหน้าเว็บ — ห้ามใส่ข้อมูลที่ระบุตัวตน/พาธ"""
    rows, unreadable = [], []
    code_sess, err_c = load_sessions(SESS_CODE)
    if err_c:
        unreadable.append('เซสชันฝั่ง code: ' + err_c)
    local_sess, err_l = load_sessions(SESS_LOCAL)
    if err_l:
        unreadable.append('เซสชันฝั่ง local: ' + err_l)

    try:
        cfg_all = json.loads(EXPECT.read_text(encoding='utf-8'))
        code_cfg = cfg_all['code_tasks']
    except Exception as e:
        code_cfg = {}
        cfg_all = {}
        unreadable.append('task_expect.json: %s' % type(e).__name__)
    for k in (cfg_all.get('retired_local_tasks') or {}):
        if k.startswith('_') or k.split(':', 1)[0] in ('local', 'code'):
            continue
        unreadable.append("task_expect.json: retired_local_tasks คีย์ '%s' ไม่มีคำนำหน้าฝั่ง "
                          "(local:/code:) — ตัวตรวจข้ามคีย์นี้" % k)

    # ── ทะเบียนงาน local ────────────────────────────────────────────────────
    reg = None
    for f in sorted(glob.glob(REG_GLOB)):
        try:
            d = json.loads(Path(f).read_text(encoding='utf-8'))
        except Exception:
            continue
        mine = [x for x in (d.get('scheduledTasks') or [])
                if 'wibwub' in (x.get('filePath') or '').lower()]
        if mine and (reg is None or len(mine) > len(reg)):
            reg = mine
    if reg is None:
        unreadable.append('ทะเบียนงาน local: อ่านไม่ได้')
    reg_ids = {(x.get('filePath') or '').split('/')[-2] for x in (reg or [])}

    def mk(name, side, cron, last_run, sched, sess_list, acfg, prompt_file, task_id=''):
        r = {'name': name, 'side': side, 'cron': cron, '_tid': task_id}
        # ตัดเซสชันที่เกิดหลังเวลาที่กำลังตรวจทิ้ง เพื่อให้ --at ย้อนหลังได้จริง
        sess_list = [x for x in sess_list if (_ms(x.get('createdAt')) or now) <= now]
        if last_run and last_run > now:
            last_run = _ms(sess_list[-1].get('createdAt')) if sess_list else None
        exp = prev_fire(cron, now) if cron else None
        r['last_round'] = last_run.strftime('%d %b %H:%M') if last_run else '—'
        # ผลงานปลายทาง
        age, when, art_at = (None, None, None)
        if acfg:
            age, when, art_at = artifact_age(acfg, now)
        # age is None = ตรวจไม่ได้ ตอนนั้น `when` เป็น **เหตุผล** ไม่ใช่เวลา
        # ห้ามเอาไปใส่ช่อง "ข้อมูลถึง" ของการ์ด (เคยขึ้นว่า "งานนี้ไม่มีผลงานปลายทางให้ตรวจ")
        r['data_asof'] = when if (when and age is not None) else '—'
        # ช่อง "ข้อมูลถึง" ของงานที่กินข้อมูลจากชีต ต้องเป็น **วันที่ที่ชีตมีข้อมูลถึง**
        # ไม่ใช่เวลา commit ของรอบที่มีข้อมูลใหม่ล่าสุด (6 พ.ย. 69: การ์ดน้องยอดชีตขึ้น
        # "29 Oct 10:37" ซึ่งไม่ตรงกับทั้งวันที่ของชีตและเวลารันรอบล่าสุด — อ่านแล้วสับสน)
        sal = sheet_asof_label(task_id, cfg_all)
        if sal:
            r['data_asof'] = sal
        maxh = (acfg or {}).get('max_age_hours')
        # รอบล่าสุดเริ่มหรือยัง
        started = bool(last_run and exp and last_run >= exp)
        late_min = round((now - exp).total_seconds() / 60) if exp else None
        sess = sess_list[-1] if sess_list else None
        allow = known_errors_for(task_id, cfg_all, side)
        fct = session_facts(sess, now, allow) if sess else {'silent_min': None,
                                                     'has_result': None, 'has_error': None,
                                                     'known_error_hits': 0}
        silent = fct['silent_min']
        r['silent_min'] = silent if silent is not None else ''
        if fct.get('known_error_hits'):
            r['known_error_hits'] = fct['known_error_hits']
        # "ผลงานออกแล้ว" ต้องหมายถึง **ออกสำหรับรอบนี้** คือใหม่กว่าเวลาที่รอบเริ่ม
        # ไม่ใช่แค่ "ยังไม่เกิน max_age_hours" — เกณฑ์ชั่วโมงมักยาวกว่าระยะห่างระหว่างรอบ
        # จึงมองไม่เห็นรอบที่ค้าง (28 ต.ค. 69: HR 20:30 ค้าง แต่ hr_state.json ของรอบ 10:30
        # ยังอายุแค่ 11 ชม. < เกณฑ์ 16 ชม. ตัวตรวจเลยขึ้นว่าปกติทั้งที่งานค้างอยู่)
        fresh = (maxh is not None and age is not None and age <= maxh)
        # kind ที่อ่านได้แค่ "วันที่" ของข้อมูล (regex_date / regex_th_md) เทียบกับเวลา
        # เริ่มรอบไม่ได้เลย — art_at เป็น 00:00 ของวันข้อมูล จึงเก่ากว่าเวลาเริ่มรอบเสมอ
        # และข้อมูลที่สดที่สุดที่ export ให้ได้มักเป็นของ "วันนี้ -1/-2" ด้วย
        # ถ้าปล่อยให้ done_this_round เป็น False ตลอด รอบที่ไม่ได้เขียนบรรทัดปิดท้าย
        # จะขึ้น ⛔ "ค้าง" ทุกครั้ง และรอบที่มีขั้นสะดุดจะขึ้น ⚠️ แม้ข้อมูลครบ
        # → kind แบบนี้ใช้ "ยังอยู่ในเกณฑ์อายุ" เป็นหลักฐานว่ารอบนี้ทำงานออกผลแทน
        date_only = bool(acfg) and acfg.get('kind') in ('regex_date', 'regex_th_md')
        done_this_round = (art_at is not None and last_run is not None
                           and art_at >= last_run - timedelta(minutes=2))
        if date_only and fresh:
            done_this_round = True
        # งาน local ที่ปลดระวางแล้ว: พรอมป์เหลือแค่ตอบ "ข้าม" จึงไม่มีผลงานปลายทาง
        # และไม่ควรถูกนับว่าล้ม — ผู้ใช้หาสวิตช์ปิดในแอปไม่เจอ จึงทำให้ว่างแทน
        # คีย์ต้องเป็น '<ฝั่ง>:<id>' เท่านั้น ห้ามรับ id เปล่า: id ซ้ำกันข้ามฝั่งได้
        # เกิดจริง (2 พ.ย. 69): wibwub-sales-update มีทั้ง local (ปลดระวาง) และ code (ตัวจริง)
        # คีย์เปล่าเลยทำให้ฝั่ง code ขึ้น ✅ "ปลดระวางแล้ว" ทั้งที่ผลงานค้างมา 103 ชม.
        retired = (cfg_all.get('retired_local_tasks') or {}).get('%s:%s' % (side, task_id))
        if retired and started:
            r.update(level='✅', status='ปลดระวางแล้ว',
                     note='ย้ายไป %s — รอบนี้ตอบข้ามตามที่ตั้งใจ' % retired.get('moved_to', 'งานอื่น'))
            return r
        # ── ตัดสินสถานะ ──
        # หมายเหตุสำคัญ (29 ต.ค. 69): สัญญาณที่เชื่อได้มีแค่ 2 อย่างคือ "เวลาเริ่มรอบ"
        # (จากทะเบียน/ไฟล์เซสชัน) กับ "ผลงานปลายทาง" (task_expect.json)
        #   · ฝั่ง code ไม่มี event `result` ในบันทึกเลย
        #   · ฝั่ง local มี `result` บ้างไม่มีบ้าง — ใช้ชี้ขาดไม่ได้
        #   · `status: ERROR` ในบันทึกเป็นสัญญาณระดับ **ขั้นตอน** ไม่ใช่ระดับรอบ
        #     (29 ต.ค. download-shopee-ads และ tiktok-product-daily มีขั้นที่ล้มแต่รอบนั้น
        #      ทำงานต่อจนมีผลงานออกมาจริง) จึงยกเป็น ⚠️ ไม่ใช่ ⛔ เว้นแต่ผลงานไม่ออกด้วย
        if not started and exp is not None:
            if late_min is not None and late_min > NOT_STARTED_MIN:
                r.update(level='⛔', status='ไม่เริ่ม',
                         note='เลยเวลาที่ตั้งไว้ %d นาทีแล้วยังไม่มีรอบใหม่' % late_min)
            else:
                r.update(level='⏳', status='ยังไม่ถึงรอบ / กำลังเริ่ม',
                         note='งานฝั่ง local เริ่มช้าได้ถึง ~15 นาทีเป็นปกติ')
        elif silent is not None and silent <= SILENT_MIN:
            r.update(level='⏳', status='กำลังรัน', note='เริ่มแล้ว เพิ่งมีความเคลื่อนไหว')
        elif fct.get('ended_with_text') is False and not done_this_round:
            r.update(level='⛔', status='ค้าง',
                     note='เซสชันเงียบมา %s นาที และรอบนี้ยังไม่ได้เขียนรายงานปิดท้าย '
                          '(ค้างกลางคำสั่ง)' % silent)
        elif fct.get('ended_with_text') is False:
            # ไม่มีรายงานปิดท้าย **แต่ผลงานของรอบนี้ออกแล้ว** -> รอบนั้นทำงานจบจริง
            # ไม่ใช่งานค้าง (3 พ.ย. 69: ads-daily รอบ 09:45 ขึ้น ⛔ ค้าง ทั้งที่ทะเบียน
            # บอก succeeded และผลงานถูก commit ไปแล้ว เพราะเซสชันไม่ได้เขียนบรรทัดปิดท้าย)
            # ไม่ต้องตรวจความสดต่อ: done_this_round หมายถึงผลงานใหม่กว่าเวลาที่รอบเริ่มอยู่แล้ว
            r.update(level='✅', status='ปกติ',
                     note='ผลงานรอบนี้ออกแล้ว (เซสชันไม่ได้เขียนรายงานปิดท้าย)')
        elif acfg and acfg.get('kind') == 'none':
            # งานที่เขียนลงชีตอย่างเดียว (ไม่มีผลงานในเครื่อง) ถ้าอยู่ในกลุ่ม sheet_source
            # ยังบอกความสดได้จากไฟล์ตัวแทน เช่น clips.json -> ใช้ 📝 แทน ⚠️
            # งานที่ Claude เก็บเอง (self_paced_tasks) ห้ามขึ้น "รอทีมกรอกชีต" — ไม่มีทีมให้รอ
            sp = (cfg_all.get('self_paced_tasks') or {}).get(task_id)
            sw = None if sp else sheet_wait_row(task_id, cfg_all, now)
            if sp:
                # ไม่มีผลงานในเครื่องให้วัดอายุ -> วัดจาก "รอบล่าสุดที่ไม่มีขั้น ERROR"
                sd = (stale_days_no_artifact(sess_list, now, allow)
                      if sp.get('max_stale_days') else None)
                r.update(**self_paced_row(sp, cron, now, sd))
            elif sw and sw[1]:
                r.update(level='⚠️', status='ชีตค้างเกินกำหนด', note=sw[0])
            elif sw and sw[2]:
                r.update(level='✅', status='ปกติ', note=sw[0])
            elif sw:
                r.update(level='📝', status='รอทีมกรอกชีต', note=sw[0])
            else:
                r.update(level='⚠️', status='ตรวจผลงานไม่ได้',
                         note=(acfg.get('note') or 'งานนี้ไม่มีผลงานปลายทางในเครื่องให้ตรวจ')[:90])
        elif acfg and age is None:
            r.update(level='⚠️', status='ตรวจผลงานไม่ได้', note=when or 'อ่านผลงานปลายทางไม่ได้')
        elif acfg and not fresh:
            # งานที่กินข้อมูลจากชีตที่ทีมกรอก: "ข้อมูลไม่ขยับ" มักแปลว่าทีมยังไม่กรอก
            # ไม่ใช่ระบบพัง -> แยกเป็น 📝 ไม่นับในตัวเลขปัญหา · ⚠️/⛔ สงวนให้งานล้ม/ค้าง/ไม่เริ่ม
            # งานที่รอ "รอบของงานอื่น" (ไม่ใช่รอทีม) ต้องมาก่อนการตัดสินแบบรอชีต
            # เช่น TikTok คอนเทนต์ รอรอบเก็บคลิปทุก 5 วันของงานชีตคอนเทนต์
            sp = (cfg_all.get('self_paced_tasks') or {}).get(task_id)
            sw = None if sp else sheet_wait_row(task_id, cfg_all, now)
            if sp:
                r.update(**self_paced_row(sp, cron, now, age / 24.0))
            elif sw and sw[1]:
                r.update(level='⚠️', status='ชีตค้างเกินกำหนด', note=sw[0])
            elif sw and sw[2]:
                # ชีตมาครบตามรอบของตัวเองแล้ว (เช่นรายสัปดาห์ถึงวันอาทิตย์ที่ปิดสัปดาห์)
                # ผลงานยังไม่ขยับเพราะไม่มีอะไรใหม่ให้เขียน ไม่ใช่งานค้าง
                r.update(level='✅', status='ปกติ', note=sw[0])
            elif sw:
                r.update(level='📝', status='รอทีมกรอกชีต', note=sw[0])
            else:
                r.update(level='⚠️', status='ข้อมูลค้าง',
                         note='งานรันผ่าน แต่ผลงานไม่ขยับมา %.0f ชม. (เกณฑ์ %d)' % (age, maxh))
        elif fct.get('ended_with_text') is None:
            r.update(level='⚠️', status='ตรวจไม่ได้',
                     note='อ่านบันทึกของรอบล่าสุดไม่ได้ — ไม่ยืนยันว่าปกติ')
        elif fct.get('has_error'):
            # "มีขั้นที่คืน ERROR" ไม่เท่ากับ "งานล้ม" — เอเจนต์ลองใหม่แล้วผ่านเป็นเรื่องปกติ
            # ถ้าผลงานของรอบนี้ออกแล้วและยังสด ให้เป็น ℹ️ **ไม่นับเป็นปัญหา**
            # (ผู้ใช้สั่ง 6 พ.ย. 69: Shopee Ads รอบ 08:16 ข้อมูลเข้าครบถึง 5/11 และ commit แล้ว
            #  แต่การ์ดขึ้น ⚠️ "มีขั้นที่ล้ม" ทุกวัน — เตือนจนคนเลิกอ่าน)
            # ⚠️ สงวนไว้ให้กรณีที่ **ผลงานไม่ขยับด้วย** เท่านั้น
            if fresh and done_this_round:
                r.update(level='ℹ️', status='มีขั้นสะดุด แต่ลองใหม่จนผ่าน',
                         note='รอบล่าสุดมีขั้นที่คืน status ERROR แต่ผลงานของรอบนี้ออกแล้ว (%s) '
                              '— ไม่นับเป็นปัญหา' % (when or '—'))
            elif not acfg:
                r.update(level='⚠️', status='มีขั้นที่ล้ม',
                         note='รอบล่าสุดมีขั้นที่คืน status ERROR และงานนี้ไม่มีผลงานปลายทาง'
                              'ให้ตรวจ จึงยืนยันไม่ได้ว่าทำต่อจนจบ — ให้เปิดดูรายงานรอบนั้น')
            else:
                r.update(level='⚠️', status='มีขั้นที่ล้ม',
                         note='รอบล่าสุดมีขั้นที่คืน status ERROR และยังไม่เห็นผลงานของรอบนี้ '
                              '— ให้เปิดดูรายงานรอบนั้น')
        else:
            r.update(level='✅', status='ปกติ',
                     note='รอบล่าสุดเริ่มตามเวลา' + (' และผลงานออกแล้ว' if acfg else ''))
        # ล้ม/ค้าง 2 รอบติดขึ้นไป → ยกขึ้นบนสุด
        # หน้าต่างเดิมคงที่ 3 วัน (กันไปนับรอบเก่าตอนงานยังปิดอยู่ แบบที่เจอกับ
        # sales-update ฝั่ง code) แต่งานคาบยาวมองไม่เห็นรอบก่อนหน้าเลย:
        # "ชีตคอนเทนต์ ทุก 5 วัน" มีรอบเดียวในหน้าต่าง 3 วัน -> len(recent) < 2 ทุกครั้ง
        # ตัวนับจึงไม่เคยทำงานแม้ exit 3 ติดกัน 3 รอบ (30 พ.ย. 69)
        # → ขยายเป็น 2.5 คาบของงานนั้นเอง งานวันละ 2 รอบยังได้ 3 วันเท่าเดิม
        nf2 = next_fire(cron, now, now + timedelta(days=14)) if cron else []
        period_h = ((nf2[1] - nf2[0]).total_seconds() / 3600) if len(nf2) >= 2 else None
        win_d = max(3.0, period_h * 2.5 / 24) if period_h else 3.0
        recent = [x for x in sess_list[-12:]
                  if (_ms(x.get('createdAt')) or now) > now - timedelta(days=win_d)]
        if len(recent) >= 2:
            # นับเฉพาะรอบที่ "ผลงานไม่ออก" — รอบที่สะดุดแล้วลองใหม่จนมีผลงานไม่ใช่รอบที่ล้ม
            # (ก่อน 6 พ.ย. 69 นับทุกรอบที่มีขั้น ERROR จึงขึ้น "ล้มติดกัน" ทั้งที่ข้อมูลครบทุกวัน)
            art_times = (_git_times(acfg['pattern'])
                         if acfg and acfg.get('kind') == 'git_grep' else None)
            bad = 0
            for i, s2 in enumerate(reversed(recent)):
                if not session_facts(s2, now, allow).get('has_error'):
                    break
                st2 = _ms(s2.get('createdAt'))
                # ขอบท้ายของรอบนั้น = เวลาที่รอบถัดไปเริ่ม (รอบล่าสุดใช้ now)
                end2 = _ms(recent[len(recent) - i].get('createdAt')) if i else now
                had = round_had_artifact(st2, end2 or now, art_at, art_times)
                # None = "บอกไม่ได้" ปกติถือว่าไม่ล้ม (เตือนน้อยไว้ดีกว่าเตือนผิด)
                # ยกเว้นงานที่ตั้ง no_artifact_counts_bad: งานที่ไม่มีผลงานในเครื่อง
                # ให้ไล่ย้อนเลย (round_had_artifact คืน None ตลอด) แต่ status ERROR
                # ของมันแปลตรงตัวว่า "ไม่ได้เขียนปลายทาง" เช่น content_sheet_update.py
                # exit 3 ที่ด่าน --max-age-min → ให้ ERROR นับเป็นรอบที่ล้มได้
                if had is not False and not (had is None and (acfg or {}).get('no_artifact_counts_bad')):
                    break
                bad += 1
            if bad >= 2:
                if r['level'] not in ('⛔',):
                    r['level'] = '⚠️'
                r['status'] = 'ล้มติดกัน %d รอบ' % bad
                r['repeat'] = bad
                r['note'] = ('รอบล่าสุด %d รอบติดกันมีขั้นที่คืน status ERROR '
                             '— ซ้ำแบบนี้มักไม่ใช่เหตุบังเอิญ' % bad)
        # ── ไฟล์เตือนที่สคริปต์ของงานเขียนเอง (warn_file ใน task_expect.json) ──
        # ใช้กับกรณีที่ "งานรันผ่านจริงแต่ทำครึ่งเดียว" ซึ่งสัญญาณจากเวลา/ไฟล์ผลงาน
        # มองไม่เห็น (เช่น HR เขียนตารางเข้า-ออกครบ แต่ไม่มีแท็บ confirm ot ให้เขียน)
        # ไม่ทับ ⛔ เพราะงานล้ม/ค้างสำคัญกว่า · สคริปต์ลบไฟล์นี้เองเมื่อหายปัญหา
        wf = (acfg or {}).get('warn_file')
        if wf and r['level'] != '⛔':
            wp = BASE / wf
            try:
                w = json.loads(wp.read_text(encoding='utf-8')) if wp.exists() else None
            except (ValueError, OSError):
                w = None
            if w and w.get('note'):
                r['level'] = w.get('level') or r['level']
                r['status'] = w.get('status') or r['status']
                r['note'] = w['note'][:160]
        # description vs cron
        if prompt_file and cron:
            okd, detail = desc_vs_cron(prompt_file, cron)
            if okd is False:
                r['desc_mismatch'] = detail
        return r

    # ฝั่ง local
    for t in (reg or []):
        if not t.get('enabled'):
            continue
        name = (t.get('filePath') or '').split('/Scheduled/')[-1].split('/')[0] or t.get('id')
        pf = None
        try:
            txt = Path(t['filePath']).read_text(encoding='utf-8', errors='replace')
            m = re.findall(r'task_prompts/([A-Za-z0-9_\-]+\.md)', txt)
            pf = m[0] if m else None
        except Exception:
            pass
        # งาน local ก็ตรวจผลงานปลายทางได้ถ้ามีกติกาใน task_expect.json -> local_tasks
        # (ก่อน 4 พ.ย. 69 ส่งเป็น None ตายตัว ทุกงาน local จึงมี data_asof '—' และขึ้น ✅
        #  แค่เพราะ "รอบเริ่มตามเวลา" — daily-stock ล้ม 4 รอบติดโดยตัวตรวจไม่เห็นเลย)
        rows.append(mk(name, 'local', t.get('cronExpression', ''),
                       iso(t.get('lastRunAt')), iso(t.get('lastScheduledFor')),
                       (local_sess or {}).get(t.get('id'), []),
                       (cfg_all.get('local_tasks') or {}).get(t.get('id', '')),
                       pf, t.get('id', '')))
    # ฝั่ง code
    for tid, c in code_cfg.items():
        sl = (code_sess or {}).get(tid, [])
        last = _ms(sl[-1].get('createdAt')) if sl else None
        rows.append(mk(c.get('label', tid), 'code', c.get('cron', ''), last, None, sl, c,
                       tid + '.md', tid))

    order = {'⛔': 0, '⚠️': 1, '📝': 2, 'ℹ️': 3, '⏳': 4, '✅': 5}
    rows.sort(key=lambda r: (order.get(r['level'], 9), r['name']))
    # ── การ์ดที่ไม่ผูกกับงานในทะเบียน (งานที่เป็น "ส่วน B" ของงานอื่น) ──────────
    # ส่วน B ไม่มี taskId ของตัวเอง ถ้าไม่ทำตรงนี้จะไม่มีการ์ดเลย และถ้าไปผูกกับ
    # การ์ดของส่วน A ความล้มของ B จะกลายเป็นความล้มของ A (ผู้ใช้สั่งห้ามไว้ 5 พ.ย. 69)
    # ตัดสินจากอายุผลงานอย่างเดียว เพราะไม่มีเซสชันของตัวเองให้ดู
    # extra_artifacts = ผลงานที่ไม่มี taskId ของตัวเองและไม่ได้อยู่ฝั่ง local
    # (เช่น ตาราง/KPI ที่สคริปต์ของงานอื่นเขียนให้) — ใส่ไว้แยกกลุ่มเพื่อไม่ให้ไป
    # ชนกติกา "งานฝั่ง code ที่ enabled ทุกตัวต้องมีใน code_tasks"
    have = {r['name'] for r in rows}
    extra = [('local', k, v) for k, v in (cfg_all.get('local_tasks') or {}).items()]
    extra += [((v or {}).get('side', 'code'), k, v)
              for k, v in (cfg_all.get('extra_artifacts') or {}).items()]
    for side_, tid, acfg in extra:
        if tid.startswith('_') or not isinstance(acfg, dict):
            continue          # คีย์หมายเหตุ ไม่ใช่งาน
        if tid in reg_ids or (acfg.get('label') or tid) in have:
            continue
        have.add(acfg.get('label') or tid)
        age, when, _at = artifact_age(acfg, now)
        r = {'name': acfg.get('label') or tid, 'side': side_, 'cron': None,
             'last_round': '—', 'data_asof': when if age is not None else '—'}
        mx = acfg.get('max_age_hours')
        if age is None:
            r.update(level='⚠️', status='ตรวจผลงานไม่ได้', note=(when or '')[:90])
        elif mx and age > mx:
            r.update(level='⚠️', status='ข้อมูลค้าง',
                     note='ผลงานล่าสุด %s (%.0f ชม. เกินเกณฑ์ %s)' % (when, age, mx))
        else:
            r.update(level='✅', status='ปกติ', note='ผลงานล่าสุด ' + when)
        rows.append(r)

    crons = [(r['name'], r.get('cron')) for r in rows]
    starts = []
    for by in ((code_sess or {}), (local_sess or {})):
        for lst in by.values():
            for x in lst:
                t = _ms(x.get('createdAt'))
                if t and t <= now:
                    starts.append(t)
    gaps = check_sleep_gaps(now, crons, starts)
    # SKILL.md ตัวจริงไม่ตรงกับรีโป = การแก้ไม่มีผลกับรอบจริง ต้องขึ้นหน้าเว็บด้วย
    #
    # ⚠️ ห้ามเอาไปใส่ `unreadable` (6 พ.ย. 69) — ช่องนั้นหมายถึง "ตัวตรวจอ่านของไม่ได้"
    #    และทำให้ --write-json คืน exit 3 → งานรายชั่วโมงขึ้น ⛔ บรรทัดแรกทุกรอบ
    #    ทั้งที่เป็นปัญหาของพรอมป์งานเดียวที่รู้ตัวแล้ว ไม่ใช่ตัวตรวจพัง
    # -> แปะเป็น ⚠️ ที่ **แถวของงานนั้น** แทน · ถ้าหาแถวไม่เจอจึงค่อยไปลง unreadable
    by_tid = {r.get('_tid'): r for r in rows if r.get('_tid')}
    by_name = {r['name']: r for r in rows}
    for d in check_skill_sync():
        if d['lv'] != '⚠️':
            continue
        folder = d['task'].replace('(SKILL.md)', '').strip()
        row = by_tid.get(folder) or by_name.get(folder)
        if row is None:
            unreadable.append('%s: %s' % (d['task'], d['msg']))
            continue
        row['skill_drift'] = d['msg'][:200]
        row['note'] = ('สถานะรอบ: %s · SKILL.md ตัวจริง: %s'
                       % (row.get('status', '—'), d['msg']))[:300]
        if row['level'] != '⛔':
            row['level'] = '⚠️'
            row['status'] = 'พรอมป์ตัวจริงยังสั่งแบบเก่า'
    # เรียงอีกครั้ง — บล็อกข้างบนเปลี่ยนระดับของแถวหลังเรียงไปแล้ว ถ้าไม่เรียงใหม่
    # แถว ⚠️ จะไปจมอยู่กลางตารางตามชื่อเดิม
    rows.sort(key=lambda r: (order.get(r['level'], 9), r['name']))
    return rows, unreadable, gaps


GAP_HOURS = 2.0           # ไม่มีงานไหนเริ่มเลยนานกว่านี้ ทั้งที่มีรอบถึงกำหนด = น่าสงสัย


def next_fire(cron, after, until):
    """รอบที่ cron ควรยิงในช่วง (after, until] — ไล่ทีละนาที พอสำหรับช่วง 2-12 ชม."""
    out = []
    try:
        m, h, dom, mon, dow = cron.split()
    except ValueError:
        return out
    M, H = _field(m, 0, 59), _field(h, 0, 23)
    DOM, MON = _field(dom, 1, 31), _field(mon, 1, 12)
    DOW = {d % 7 for d in _field(dow, 0, 7)}
    dom_any, dow_any = str(dom).strip() == '*', str(dow).strip() == '*'
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    while t <= until:
        if t.minute in M and t.hour in H and t.month in MON:
            cd = (t.weekday() + 1) % 7
            ok = (t.day in DOM) if dow_any else (cd in DOW) if dom_any else \
                 (t.day in DOM or cd in DOW)
            if ok:
                out.append(t)
        t += timedelta(minutes=1)
    return out


def _parse_iso(v):
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d')
    except (ValueError, TypeError):
        return None


def sheet_dates(spec):
    """อ่าน 'วันสุดท้ายที่ชีตมีข้อมูล' ตาม spec · คืน ({ชื่อ: datetime}, ที่มา)"""
    if not spec:
        return {}, None
    kind, rel = spec.get('kind'), spec.get('file')
    fp = BASE / rel if rel else None
    if fp is None or not fp.exists():
        return {}, None
    try:
        if kind == 'json':
            d = json.loads(fp.read_text(encoding='utf-8'))
            out = {}
            for label, key in (spec.get('map') or {}).items():
                t = _parse_iso(d.get(key))
                if t: out[label] = t
            return out, rel
        if kind == 'mtime':
            return {'ไฟล์': _ts(fp.stat().st_mtime)}, rel
        txt = fp.read_text(encoding='utf-8', errors='replace')
        if kind == 'regex_kv':
            m = re.search(spec['pattern'], txt)
            if not m: return {}, None
            out = {}
            for k, v in re.findall(r"(\w+)\s*:\s*'([^']+)'", m.group(1)):
                t = _parse_iso(v)
                if t: out[k] = t
            return out, rel
        if kind == 'regex_date':
            m = re.search(spec['pattern'], txt)
            if not m: return {}, None
            g = m.groups()
            iso = ('%s-%s-%s' % (g[2], g[1], g[0])) if spec.get('order') == 'dmy' else '-'.join(g)
            t = _parse_iso(iso)
            return ({'ชีต': t} if t else {}), rel
        if kind == 'all_posts':
            # ALL_POSTS เก็บวันแบบ {lbl:'4/3/26',day:4,month:3,...} -> ประกอบเป็นวันที่เอง
            best = None
            for d_, mo in re.findall(r"day:(\d+),month:(\d+)", txt):
                for yr in (_now().year,):
                    try: t = datetime(yr, int(mo), int(d_))
                    except ValueError: continue
                    if t <= _now() and (best is None or t > best): best = t
            return ({'ชีต': best} if best else {}), rel
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return {}, None
    return {}, None


def sheet_asof_label(task_id, cfg_all):
    """วันที่ที่ชีตมีข้อมูลถึง (เอาวันน้อยสุดของกลุ่ม) สำหรับช่อง "ข้อมูลถึง" ของการ์ด

    คืน None ถ้างานนี้ไม่ได้กินข้อมูลจากชีต หรืออ่านวันที่ไม่ได้ — ให้ใช้เวลาผลงานตามเดิม
    """
    spec = (cfg_all.get('sheet_source') or {}).get(task_id)
    if not spec:
        return None
    dates, _src = sheet_dates(spec.get('from'))
    if not dates:
        dates, _src = sheet_dates(spec.get('fallback'))
    if not dates:
        return None
    return 'ชีตถึง ' + min(dates.values()).strftime('%d/%m')


def last_sunday(now):
    """วันอาทิตย์ล่าสุดที่ปิดสัปดาห์แล้ว — ถ้าวันนี้เป็นอาทิตย์ยังไม่นับ (สัปดาห์ยังไม่จบ)"""
    d = now.date()
    return d - timedelta(days=((d.weekday() + 1) % 7) or 7)


def sheet_wait_row(task_id, cfg_all, now):
    """ถ้างานนี้กินข้อมูลจากชีตที่ทีมกรอก -> คืน (ข้อความ, เกินกำหนดไหม, มาตามรอบแล้วไหม)

    cadence `weekly_monday` (3 พ.ย. 69): ทีมกรอกทุกวันจันทร์ ข้อมูลจึงควรถึง
    "วันอาทิตย์ที่ปิดสัปดาห์แล้ว" ถ้าถึงแล้วคือ **ปกติ** ห้ามขึ้นว่าค้าง
    เกณฑ์ max_days แบบเดิมใช้กับชีตรายวันเท่านั้น — เอามาใช้กับชีตรายสัปดาห์
    จะขึ้นเตือนทุกวันพุธเป็นต้นไปทั้งที่ทีมกรอกครบตามรอบของตัวเองแล้ว
    """
    spec = (cfg_all.get('sheet_source') or {}).get(task_id)
    if not spec:
        return None
    dates, src = sheet_dates(spec.get('from'))
    note = ''
    if not dates:
        dates, src = sheet_dates(spec.get('fallback'))
        if dates: note = ' (ค่าสำรอง)'
    if not dates:
        return ('รอทีมกรอกชีต — อ่านวันที่ของชีตไม่ได้', False, False)
    per = spec.get('per_platform') or {}
    parts, late, waiting = [], False, False
    for label, t in sorted(dates.items()):
        pcfg = per.get(label) or {}
        cad = pcfg.get('cadence') or spec.get('cadence')
        days = (now - t).days
        if cad == 'weekly_monday':
            exp = last_sunday(now)
            grace = pcfg.get('grace_days', spec.get('grace_days', 2))
            if t.date() >= exp:
                parts.append('%s %s ครบถึง %s' % (label, t.strftime('%d/%m'),
                                                  exp.strftime('%d/%m')))
            # ผ่อนผันได้เฉพาะรอบจันทร์ที่เพิ่งผ่านมา ถ้าข้อมูลเก่ากว่า 1 รอบ
            # (ข้ามจันทร์ไปแล้วอย่างน้อย 2 ครั้ง) ให้ขึ้นเตือนทันที ไม่ต้องรอพ้น grace
            elif (now.date() - exp).days <= grace and (exp - t.date()).days <= 7:
                waiting = True
                parts.append('%s %s — รอรอบกรอกวันจันทร์ (ควรถึง %s)'
                             % (label, t.strftime('%d/%m'), exp.strftime('%d/%m')))
            else:
                late = True
                parts.append('%s %s ⚠️ข้ามรอบจันทร์ (ควรถึง %s)'
                             % (label, t.strftime('%d/%m'), exp.strftime('%d/%m')))
            continue
        lim = pcfg.get('max_days', spec.get('max_days', 7))
        flag = ''
        if days > lim:
            late = True; flag = ' ⚠️เกิน %d วัน' % lim
        else:
            waiting = True
        parts.append('%s %s (%d วัน)%s' % (label, t.strftime('%d/%m'), days, flag))
    head = 'รอทีมกรอกชีต — ' if (late or waiting) else 'ชีตมาตามรอบแล้ว — '
    return (head + ' · '.join(parts) + note, late, not (late or waiting))


def self_paced_row(spec, cron, now, stale_days=None):
    """งานที่ Claude เก็บข้อมูลเองตามรอบของตัวเอง — ไม่ได้รอทีมกรอกชีต

    เกิดจริง 3 พ.ย. 69: "ชีตคอนเทนต์ ทุก 5 วัน 10:50" ขึ้น 📝 "รอทีมกรอกชีต"
    ทั้งที่ Claude เป็นคนเก็บตัวเลขคลิปเองทุก 5 วัน (วันที่ 1/6/11/16/21/26)
    ผู้ใช้อ่านแล้วเข้าใจผิดว่าต้องไปตามทีมให้กรอก -> ต้องบอกว่ารอรอบถัดไปวันไหนแทน
    """
    # บางงาน "รอรอบของงานอื่น" ไม่ใช่รอบของตัวเอง เช่น TikTok คอนเทนต์ (09:25/20:25)
    # อ่านชีต CONTENT ที่งาน "ชีตคอนเทนต์ ทุก 5 วัน 10:50" เป็นคนเก็บคลิปลงไป
    # ถ้าใช้ cron ของตัวเองจะบอกว่า "รอรอบถัดไปพรุ่งนี้ 09:25" ซึ่งไม่ใช่สิ่งที่รออยู่จริง
    use = spec.get('cron') or cron
    nxt = next_fire(use, now, now + timedelta(days=12)) if use else []
    # ⏳ ต้องมีวันหมดอายุ (30 พ.ย. 69): ก่อนหน้านี้กิ่งนี้ชนะทุกกรณีแบบไม่มีเงื่อนไข
    # "ชีตคอนเทนต์ ทุก 5 วัน" จึงขึ้น ⏳ "รอรอบถัดไป" ต่อเนื่อง ทั้งที่ exit 3 ติดกัน
    # 3 รอบ (21/24/26 พ.ย.) และชีตไม่ถูกเติมมา 14 วัน — ผู้ใช้อ่านแล้วเข้าใจว่าปกติ
    # stale_days = อายุผลงาน (งานที่มีผลงานปลายทาง) หรือจำนวนวันตั้งแต่รอบล่าสุดที่
    # ไม่มีขั้น ERROR (งาน kind none ที่เขียนลงชีตอย่างเดียว) · None = วัดไม่ได้ ปล่อย ⏳
    mx = spec.get('max_stale_days')
    if mx and stale_days is not None and stale_days > mx:
        return {'level': '⚠️', 'status': 'ข้ามรอบของตัวเอง %.0f วัน' % stale_days,
                'note': ('งานนี้เก็บข้อมูลเองทุก ~%s วัน แต่ไม่มีผลงานใหม่มา %.0f วัน '
                         '(เกณฑ์ %s) — ให้เปิดดูรายงานรอบล่าสุดว่าติดอะไร'
                         % (mx, stale_days, mx))}
    return {'level': '⏳',
            'status': '%s %s' % (spec.get('label') or 'รอรอบถัดไป',
                                 nxt[0].strftime('%d/%m') if nxt else '—'),
            'note': spec.get('note') or 'งานนี้เก็บข้อมูลเอง ไม่ได้รอทีมกรอกชีต'}



def stale_days_no_artifact(sess_list, now, allow, look=10):
    """จำนวนวันตั้งแต่ "รอบล่าสุดที่ทำงานจบโดยไม่มีขั้น ERROR" — สำหรับงาน kind none

    งานที่เขียนลงชีตอย่างเดียวไม่มีผลงานในเครื่องให้วัดอายุ จึงใช้ผลของรอบแทน:
    ถ้ารอบล่าสุดหลายรอบคืน status ERROR (เช่น content_sheet_update.py exit 3 ที่
    ด่าน --max-age-min) ตัวเลขนี้จะโตขึ้นเรื่อย ๆ ตามจำนวนวันที่ไม่มีรอบไหนสำเร็จ
    คืน None เมื่อไม่มีเซสชันให้ดูเลย (วัดไม่ได้ ห้ามเดาว่าค้าง)
    """
    oldest = None
    for s in reversed(sess_list[-look:]):
        ts = _ms(s.get('createdAt'))
        if ts and (oldest is None or ts < oldest):
            oldest = ts
        f = session_facts(s, now, allow)
        if f.get('has_error') or f.get('ended_with_text') is False:
            continue
        if ts:
            return (now - ts).total_seconds() / 86400
    # ไม่มีรอบไหนสำเร็จในช่วงที่ดู -> ค้างมาอย่างน้อยเท่าอายุของรอบที่เก่าสุดที่ดู
    return (now - oldest).total_seconds() / 86400 if oldest else None


def check_sleep_gaps(now, crons, starts, hours_back=26):
    """หาช่วงที่ไม่มีงานไหน 'เริ่ม' เลยนานผิดปกติ ทั้งที่มีรอบถึงกำหนดในช่วงนั้น

    ทำไมต้องมี (29 ต.ค. 69): ระหว่าง 13:01-19:46 ไม่มีงานไหนรันเลยทั้งสองฝั่ง แล้วพอถึง
    19:46:11 งานที่เลยกำหนด 3 ตัวยิงพร้อมกัน **วินาทีเดียวกัน** = พฤติกรรม "แอปปิดตอนถึง
    กำหนด แล้วรันตอนเปิดแอปครั้งถัดไป" ไม่ใช่เซสชันค้าง (ตัวตรวจรายงาน 'ไม่มีเซสชันค้าง'
    ซึ่งถูก แต่ไม่ได้บอกว่าหายไป 6 ชม.) รอบ HR 17:55/18:55 ที่พลาดไปไม่ย้อนกลับมาเอง
    """
    lo = now - timedelta(hours=hours_back)
    pts = sorted(t for t in starts if t and t >= lo)
    out = []
    edges = [lo] + pts + [now]
    for a, b in zip(edges, edges[1:]):
        gap = (b - a).total_seconds() / 3600
        if gap < GAP_HOURS:
            continue
        missed = []
        for name, cron in crons:
            if not cron:
                continue
            for t in next_fire(cron, a, b):
                # รอบที่ถึงกำหนดช่วงท้ายของช่องว่าง = รอบที่ยิงปิดช่องว่างนั้นเอง
                # ไม่ใช่รอบที่พลาด (เช่น ช่วงเงียบข้ามคืนแล้วรอบ 08:15 เริ่ม 08:18)
                if (b - t).total_seconds() / 60 <= NOT_STARTED_MIN:
                    continue
                missed.append('%s %s' % (t.strftime('%H:%M'), name))
        if missed:
            out.append({'from': a.strftime('%d %b %H:%M'), 'to': b.strftime('%d %b %H:%M'),
                        'hours': round(gap, 1), 'missed': sorted(set(missed))})
    return out


# ═════════════════════════════════════════════════════════════════════════════
# โหมด --refresh — ให้ "งานที่เพิ่งเขียนผลงานเสร็จ" เรียกต่อท้ายได้ (6 พ.ย. 69)
#
# ปัญหา: ตัวตรวจรันชั่วโมงละครั้ง (:12) การ์ดจึงค้างภาพเก่าได้นานถึง 1 ชม. หลังงานจบ
#   เกิดจริง 6 พ.ย. 69: sales-update อ่านชีตใหม่ได้ถึง 5/11 ตอน 09:34 แต่การ์ดยังขึ้น
#   "รอทีมกรอกชีต ค้าง 31/10" จนถึงรอบ 10:12
#
# ⚠️ ห้ามเขียนทับทั้งไฟล์จากในแซนด์บ็อกซ์ (งานฝั่ง local) — ฝั่งนั้นอ่านทะเบียนงานและ
#    ไฟล์เซสชันไม่ได้ ผลที่ได้จะเป็น "ตรวจไม่ได้" ทุกแถว แล้วทับสแนปช็อตที่ดีอยู่
#    จึงแยกเป็น 2 ชั้น:
#      · อ่านเซสชันได้ (เครื่อง Mac / ฝั่ง code) -> ตรวจใหม่ทั้งไฟล์ตามปกติ
#      · อ่านไม่ได้ (แซนด์บ็อกซ์) -> แก้เฉพาะ "ความสดของผลงาน" ซึ่งอ่านจากไฟล์ในรีโปได้
#        ห้ามเพิ่ม/ลบแถว ห้ามแตะแถว ⛔ และคง checked_at เดิมไว้ เพื่อให้ด่าน
#        "ตัวตรวจไม่ได้รัน" ของหน้าเว็บยังทำงาน
PATCHABLE = ('ข้อมูลค้าง', 'ตรวจผลงานไม่ได้')


def can_read_sessions():
    """รันอยู่ในที่ที่อ่านทะเบียนงาน + ไฟล์เซสชันได้ไหม (เครื่อง Mac จริง)"""
    if not glob.glob(REG_GLOB):
        return False
    by, _err = load_sessions(SESS_CODE)
    return bool(by)


def patch_artifacts(now, path=None):
    """แก้เฉพาะความสดของผลงานในไฟล์สถานะเดิม — ใช้เมื่ออ่านเซสชันไม่ได้"""
    p = Path(path) if path else (BASE / 'scripts' / 'ops' / 'task_health.json')
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
        cfg_all = json.loads(EXPECT.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return {'status': 'SKIP', 'why': 'อ่านไฟล์สถานะหรือกติกาไม่ได้ (%s)' % type(e).__name__}
    spec = {}
    for grp in ('local_tasks', 'code_tasks', 'extra_artifacts'):
        for tid, c in (cfg_all.get(grp) or {}).items():
            if tid.startswith('_') or not isinstance(c, dict):
                continue
            spec[tid] = (tid, c)
            spec[c.get('label') or tid] = (tid, c)
    changed = []
    for row in data.get('tasks') or []:
        tid, acfg = spec.get(row.get('name'), (None, None))
        if not acfg or row.get('level') == '⛔':
            continue
        age, when, _at = artifact_age(acfg, now)
        asof = sheet_asof_label(tid, cfg_all) or (when if age is not None else None)
        if asof and asof != row.get('data_asof'):
            row['data_asof'] = asof
            changed.append(row['name'])
        mx = acfg.get('max_age_hours')
        fresh = (mx is not None and age is not None and age <= mx)
        if fresh and row.get('status') in PATCHABLE:
            row.update(level='✅', status='ปกติ',
                       note='ผลงานออกแล้ว %s — รีเฟรชตอนงานเขียนผลเสร็จ %s '
                            '(เวลาตรวจเต็มยังเป็น %s)'
                            % (when, now.strftime('%H:%M'), data.get('checked_at', '—')))
            if row['name'] not in changed:
                changed.append(row['name'])
        elif row.get('level') in ('📝', '⚠️') and (cfg_all.get('sheet_source') or {}).get(tid):
            sw = sheet_wait_row(tid, cfg_all, now)
            if sw:
                lv, st = ('⚠️', 'ชีตค้างเกินกำหนด') if sw[1] else \
                         ('✅', 'ปกติ') if sw[2] else ('📝', 'รอทีมกรอกชีต')
                if (lv, st, sw[0]) != (row.get('level'), row.get('status'), row.get('note')):
                    row.update(level=lv, status=st, note=sw[0])
                    if row['name'] not in changed:
                        changed.append(row['name'])
    if changed:
        data['refreshed_at'] = now.strftime('%Y-%m-%d %H:%M')
        data['refreshed_rows'] = changed
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return {'status': 'PATCHED' if changed else 'NO_CHANGE', 'rows': changed,
            'why': 'อ่านไฟล์เซสชันไม่ได้ (แซนด์บ็อกซ์) — แก้เฉพาะความสดของผลงาน'}


def write_status_json(now, path=None):
    rows, unreadable, gaps = build_status(now)
    data = {
        'checked_at': now.strftime('%Y-%m-%d %H:%M'),
        'unreadable': unreadable,
        'gaps': gaps,
        'thresholds': {'not_started_min': NOT_STARTED_MIN, 'silent_min': SILENT_MIN,
                       'stale_hours': STALE_HOURS},
        'counts': {'stop': sum(1 for r in rows if r['level'] == '⛔'),
                   'warn': sum(1 for r in rows if r['level'] == '⚠️'),
                   'ok': sum(1 for r in rows if r['level'] == '✅'),
                   'sheet_wait': sum(1 for r in rows if r['level'] == '📝'),
                   # ℹ️ = รู้สาเหตุแล้วและไม่ใช่ปัญหา — นับแยกไว้ดู ไม่รวมใน warn/stop
                   'info': sum(1 for r in rows if r['level'] == 'ℹ️'),
                   'gaps': len(gaps),
                   'known_errors_skipped': sum(int(r.get('known_error_hits') or 0) for r in rows)},
        'tasks': [{k: r.get(k, '') for k in
                   ('name', 'side', 'last_round', 'level', 'status', 'data_asof',
                    'silent_min', 'note', 'desc_mismatch', 'known_error_hits',
                    'skill_drift')} for r in rows],
    }
    p = Path(path) if path else (BASE / 'scripts' / 'ops' / 'task_health.json')
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return data, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--grace-min', type=int, default=60,
                    help='รอบที่เลยเวลามาแล้วเกินกี่นาทีจึงถือว่า "ไม่ได้รัน"')
    ap.add_argument('--delay-min', type=int, default=20,
                    help='เริ่มช้ากว่าที่ตั้งไว้กี่นาทีจึงเตือน')
    ap.add_argument('--lock-min', type=int, default=30,
                    help='.git/*.lock ค้างเกินกี่นาทีจึงถือว่าเป็นปัญหา')
    ap.add_argument('--write-json', action='store_true',
                    help='เขียน scripts/ops/task_health.json ให้หน้า Dashboard อ่าน '
                         '(ต้องรันจากงานฝั่ง code เท่านั้น ฝั่ง local อ่านไฟล์เซสชันไม่ได้)')
    ap.add_argument('--refresh', action='store_true',
                    help='เรียกต่อท้ายหลังงานเขียนผลงานเสร็จ เพื่อให้การ์ดไม่ค้างภาพเก่า '
                         '· อยู่บนเครื่อง Mac = ตรวจใหม่ทั้งไฟล์ · ในแซนด์บ็อกซ์ = '
                         'แก้เฉพาะความสดของผลงาน · **คืน exit 0 เสมอ ไม่ทำให้รอบของงานล้ม**')
    ap.add_argument('--at', help='ทดสอบย้อนหลัง: สมมุติว่าตอนนี้คือเวลานี้ YYYY-MM-DDTHH:MM '
                                '(ใช้ตรวจเหตุการณ์ที่ผ่านมาแล้ว ไม่ใช้ในงานจริง)')
    a = ap.parse_args()
    now = datetime.fromisoformat(a.at) if a.at else _now()
    if a.refresh:
        # ห้ามคืนรหัสจบที่ไม่ใช่ 0 — งานที่เรียกต่อท้ายต้องไม่กลายเป็น "ล้ม" เพราะตัวตรวจ
        try:
            if can_read_sessions():
                data, _p = write_status_json(now)
                out = {'status': 'FULL', 'checked_at': data['checked_at'],
                       'counts': data['counts']}
            else:
                out = patch_artifacts(now)
        except Exception as e:                        # noqa: BLE001 — กันทุกกรณี
            out = {'status': 'SKIP', 'why': '%s: %s' % (type(e).__name__, str(e)[:120])}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if a.write_json:
        data, p = write_status_json(now)
        c = data['counts']
        print(json.dumps({'status': 'WROTE', 'file': p.name, 'checked_at': data['checked_at'],
                          'counts': c, 'unreadable': data['unreadable'],
                          'gaps': data['gaps']}, ensure_ascii=False))
        return 3 if (c['stop'] or data['unreadable']) else 0
    rows = (check_locks(now, a.lock_min) + check_skill_sync()
            + check_local(now, a.grace_min, a.delay_min) + check_code(now))
    bad = [r for r in rows if r['lv'] == '⛔']
    warn = [r for r in rows if r['lv'] == '⚠️']
    info = [r for r in rows if r['lv'] == 'ℹ️']
    if a.json:
        print(json.dumps({'checked_at': now.strftime('%Y-%m-%d %H:%M'),
                          'problems': len(bad), 'warnings': len(warn), 'rows': rows},
                         ensure_ascii=False, indent=1))
    else:
        for r in bad + warn + info:
            print(f'{r["lv"]} {r["task"]} — {r["msg"]}')
        if not bad and not warn and not info:
            print(f'✅ งานตั้งเวลาทุกตัวปกติ ({len(rows)} งาน)')
        elif not bad:
            print(f'(ไม่มีงานค้าง · {len(rows)} งาน)')
    return 3 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
