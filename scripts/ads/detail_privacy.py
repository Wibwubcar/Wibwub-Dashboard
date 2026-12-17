#!/usr/bin/env python3
"""ด่านความเป็นส่วนตัวของข้อมูลโฆษณาเชิงลึก — แทนชื่อครีเอเตอร์ + สแกนชื่อคนก่อน commit

**รีโปนี้เป็น public + GitHub Pages ทุกไฟล์ที่ commit คือเผยแพร่** (ดู wibwub-repo-is-public-pages)
ชื่อแอดของ TikTok ตั้งตามชื่อเล่นครีเอเตอร์จริง รูปแบบ `<วันที่>/<ชื่อเล่น>`
ถ้าปล่อยขึ้น `ads_detail_tk.json` = เปิดเผยว่าใครรับงานให้ร้าน วันไหน ได้ยอดเท่าไร

สองหน้าที่:
  1. `mask()` แทนชื่อคนด้วย `<วันที่>/ครีเอเตอร์ #NN` — **เลขคงที่ คนเดิมได้เลขเดิมทุกรอบ**
     ตารางจับคู่อยู่ที่ `data Ads/TikTok/creator_map_private.json` ซึ่ง .gitignore ครอบไว้
     เจอชื่อใหม่ออกเลขถัดไปเองอัตโนมัติ ไม่ต้องถาม (ผู้ใช้สั่งไว้ 5 พ.ย. 69)
  2. `scan()` ด่านก่อน commit — เจอชื่อคนที่ยังไม่ถูกแทนใน JSON ใด ๆ = **ห้าม commit**

⚠️ ห้ามเอาตารางจับคู่ขึ้น git และห้ามพิมพ์ชื่อจริงลงรายงานท้ายรอบ
   (ชื่อ KOL 335 รายเคยหลุดมาแล้ว 8 วัน)

ใช้:  python3 scripts/ads/detail_privacy.py scan "data Ads/ads_detail_tk.json" ...
exit: 0 = สะอาด · 2 = เจอชื่อคน (ผู้เรียกต้องไม่ commit)
"""
import sys, json, re, argparse
from pathlib import Path


def _find_base():
    p = Path(__file__).resolve()
    for d in (p, *p.parents):
        if (d / 'sw.js').is_file() and (d / '.git').exists():
            return d
    raise SystemExit('หาโฟลเดอร์ All ไม่เจอ — ห้ามเดาพาธ')


BASE = _find_base()
MAP_FILE = BASE / 'data Ads' / 'TikTok' / 'creator_map_private.json'

# คำนำหน้าที่บ่งชี้ "คน" ในชื่อแอด — เก็บเป็น raw string ทั้งหมด ห้ามใส่ชื่อจริงลงไฟล์นี้
PERSON_HINT = re.compile(
    r'(คุณ|พ่อ|แม่|น้อง|พี่|นาย|นาง|นางสาว|ครีเอเตอร์(?!\s*#)|creator(?!\s*#))',
    re.IGNORECASE)
# ของที่ห้ามหลุดเสมอ ไม่ว่าจะอยู่ฟิลด์ไหน
HARD = [
    (re.compile(r'(?<!\w)@[A-Za-z0-9._]{3,}'), 'มี @handle'),
    (re.compile(r'(?<!\d)0\d{8,9}(?!\d)'), 'มีเบอร์โทร'),
]
# ชื่อกลุ่ม/แคมเปญที่มีคำว่า creator แต่ไม่ระบุตัวบุคคล — ผู้ใช้ยืนยันให้ปล่อยได้ 5 พ.ย. 69
ALLOW = re.compile(r'^(C-Ads\s+TOP\s+CREATOR|Top\s+[Cc]reator\s+สินค้า\s+WIBWUB)', re.IGNORECASE)
# รูปแบบที่ mask() สร้าง ต้องไม่ถูกจับเป็นชื่อคนซ้ำ
MASKED = re.compile(r'ครีเอเตอร์\s*#\d+')

# ชื่อแคมเปญของแบรนด์เอง = ชื่อ "วัตถุประสงค์" ไม่ใช่ชื่อคน -> ปล่อยผ่านไม่ต้องแทนเป็นเลข
#
# ทำไมต้องมี (17 ธ.ค. 69): ตั้งแต่ 11 พ.ย. 69 `mask()`/`mask_ad()` แทน **ทุกชื่อ**
# ยกเว้นชื่อใน `_allow` แคมเปญที่ร้านยิงเอง (เพิ่มผู้ติดตาม / การเข้าถึง / ยอดวิว)
# จึงกลายเป็น `<วันที่>/ครีเอเตอร์ #NN` ไปด้วย — ข้อมูลไม่ได้หาย แต่ผู้ใช้หาแคมเปญ
# ของตัวเองในหน้า Ads ไม่เจอ เพราะทุกแถวดูเหมือนงานครีเอเตอร์หมด
#
# กติกา: เทียบ**ทั้งท่อน**หลัง `/` ตัวสุดท้าย (ไม่ใช่ substring) กับคำวัตถุประสงค์ล้วน ๆ
# ชื่อเล่นครีเอเตอร์เป็นคำเฉพาะตัว ไม่ใช่คำพวกนี้ จึงยังถูกแทนเหมือนเดิมทุกชื่อ
# ถ้าร้านตั้งชื่อแบบอื่นที่ไม่เข้าคำพวกนี้ ให้เติมใน `_allow` ของไฟล์นอก git เหมือนเดิม
# ⛔ ห้ามเติม "ชื่อเฉพาะ" ลงรายการนี้ — ไฟล์นี้ขึ้นรีโปสาธารณะ ใส่ได้เฉพาะคำทั่วไป
BRAND = re.compile(
    r'^(?:'
    r'followers?|follow|reach|traffic|engagement|profile|visits?|messages?|leads?|'
    r'conversions?|awareness|interest|purchases?|sales?|brand|boost|promote|retarget(?:ing)?|'
    r'video\s*views?|vv|views?|live|gmv(?:\s*max)?|shop\s*ads|product\s*ads|c-?ads|'
    r'top\s*creator|all|test|เพิ่มผู้ติดตาม|ผู้ติดตาม|ยอดวิว|วิว|การเข้าถึง|ไลฟ์|แบรนด์'
    r')\s*\d*$', re.IGNORECASE)


def is_brand(name):
    """ชื่อนี้เป็นแคมเปญของแบรนด์เอง (ชื่อวัตถุประสงค์) ไม่ใช่ชื่อบุคคลใช่ไหม"""
    s = re.sub(r'\s+', ' ', str(name or '')).strip()
    if not s:
        return False
    return bool(BRAND.match(s.split('/')[-1].strip()))


def _load_map():
    """คืน (ตารางชื่อ->เลข, รายชื่อที่เคลียร์แล้วว่าไม่ใช่คน)

    คีย์ `_allow` เก็บชื่อที่ผู้ใช้ตรวจแล้วว่าเป็นชื่อแบรนด์/สินค้า ไม่ใช่ชื่อบุคคล
    เก็บไว้ในไฟล์นอก git เหมือนกัน **ห้ามย้ายชื่อพวกนี้มาเขียนไว้ในซอร์สโค้ด**
    ไม่งั้นก็เท่ากับเอาชื่อขึ้นรีโปสาธารณะอยู่ดี
    """
    try:
        d = json.loads(MAP_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}, []
    allow = d.pop('_allow', [])
    return d, list(allow)


def _save_map(m, allow):
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    out = dict(m)
    if allow:
        out['_allow'] = allow
    tmp = MAP_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    tmp.replace(MAP_FILE)


def is_person(name):
    """ชื่อนี้ระบุตัวบุคคลไหม (ยังไม่ถูกแทน)"""
    if not name:
        return False
    s = str(name)
    if MASKED.search(s) or ALLOW.match(s.strip()) or is_brand(s):
        return False
    return bool(PERSON_HINT.search(s)) or any(rx.search(s) for rx, _ in HARD)


class Masker:
    """แทนชื่อครีเอเตอร์ด้วยเลขคงที่ · เขียนตารางกลับไฟล์ครั้งเดียวตอน save()"""

    def __init__(self):
        self.map, self.allow = _load_map()
        self.new = 0

    def mask_ad(self, name):
        """แทน **ทุกชื่อแอดของ TikTok** ไม่ว่าจะเดาได้ว่าเป็นชื่อคนหรือไม่

        ทำไมต้องแทนหมด (พบ 5 พ.ย. 69): ร้านตั้งชื่อแอดเป็น `<วันที่>/<ชื่อครีเอเตอร์>`
        และชื่อครีเอเตอร์จำนวนมาก **ไม่มีคำนำหน้าให้จับ** (เป็นชื่อภาษาอังกฤษล้วน
        ชื่อช่อง หรือฉายาที่ไม่ขึ้นต้นด้วยคำบ่งชี้บุคคล) — ถ้าใช้ `mask()` ที่เดาจากคำนำหน้า
        ชื่อพวกนี้จะหลุด
        ขึ้นรีโปสาธารณะทั้งที่ระบุตัวบุคคลได้ชัดเจน · การแทนหมดเสียแค่ความหมายของชื่อ
        แต่ยังแยกแอดออกจากกันได้ด้วยเลขที่คงที่
        """
        if not name:
            return name
        s = str(name).strip()
        # ชื่อที่ตรวจแล้วว่าเป็นแบรนด์/สินค้า ปล่อยไว้ให้อ่านรู้เรื่อง ไม่ต้องแปลงเป็นเลข
        tail = s.split('/')[-1].strip()
        if s in self.allow or tail in self.allow:
            return s
        # ชื่อวัตถุประสงค์ของแบรนด์เอง (Follower / Reach / Video view ฯลฯ) — ไม่ใช่ชื่อคน
        if is_brand(s):
            return s
        return self._assign(s)

    def mask(self, name):
        """ชื่อแคมเปญ/ชุดโฆษณาของ TikTok — **แทนทุกชื่อ เหมือนช่องชื่อแอด** (11 พ.ย. 69)

        เดิมแทนเมื่อ "เคยออกเลขให้ชื่อนั้นแล้ว หรือมีคำบ่งชี้บุคคล" (6 พ.ย. 69)
        ซึ่งยังรั่ว — รอบ 11:05 ของ 11 พ.ย. 69 ตกด่าน names() ที่ไฟล์ TikTok
        จากแคมเปญใหม่ 2 ตัวที่ตั้งชื่อตามครีเอเตอร์ ด้วยเหตุ 2 อย่างพร้อมกัน:

          · **ลำดับการประเมินอาร์กิวเมนต์** ในแถวระดับแอด `c=mask(...)` ถูกคิด
            ก่อน `a=mask_ad(...)` (ซ้ายไปขวา) แถว**แรก**ของแคมเปญใหม่จึงยังไม่มีชื่อนั้น
            ในตารางจับคู่ -> `tail in self.map` เป็นเท็จ -> ปล่อยผ่าน
          · **ชั้นกลุ่มผู้ชม/ตำแหน่งไม่มีช่องชื่อแอดเลย** ชื่อที่โผล่แค่ใน `c`/`g`
            จึงไม่มีจังหวะไหนที่ `mask_ad()` จะออกเลขให้

        และ `is_person()` ช่วยไม่ได้ เพราะชื่อเล่นครีเอเตอร์เป็นภาษาอังกฤษล้วน
        ไม่มีคำนำหน้าให้จับ -> **เลิกเดาในฟิลด์นี้** ใช้กฎเดียวกับ `mask_ad()`
        คือแทนหมด ยกเว้นชื่อที่อยู่ใน `_allow` (ชื่อแบรนด์/สินค้าที่ผู้ใช้เคลียร์แล้ว)

        เลขยังคงที่เหมือนเดิม ชื่อเดิมได้เลขเดิมทุกรอบ **แคมเปญจึงยังแยกกันออก**
        และตรวจกับข้อมูลจริงแล้ว 11 พ.ย. 69: ชื่อแคมเปญที่ยังไม่ถูกแทนมีแค่ 2 ชื่อ
        ซึ่งอยู่ในรายการ allow ทั้งคู่ ชั้นนี้จึงยังอ่านรู้เรื่องเหมือนเดิม

        **ด่าน scan()/names() ไม่ได้แก้** — ยังเข้มเท่าเดิม แก้แค่ตัวแทนชื่อ
        """
        return self.mask_ad(name)

    def _assign(self, s):
        # เก็บส่วนวันที่ข้างหน้าไว้ (`02.11.26/<ชื่อเล่น>` -> `02.11.26/ครีเอเตอร์ #7`)
        m = re.match(r'^\s*([\d./\-]{4,12})\s*/\s*(.+)$', s)
        head, who = (m.group(1), m.group(2).strip()) if m else ('', s)
        if who not in self.map:
            self.map[who] = max([0] + list(self.map.values())) + 1
            self.new += 1
        tag = 'ครีเอเตอร์ #%02d' % self.map[who]
        return f'{head}/{tag}' if head else tag

    def save(self):
        if self.new:
            _save_map(self.map, self.allow)
        return self.new


def _walk(obj, path=''):
    """ไล่ค่าทุกตัวที่เป็นสตริงใน JSON พร้อมพาธ"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f'{path}.{k}' if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f'{path}[{i}]')
    elif isinstance(obj, str):
        yield path, obj


def scan(paths):
    """คืนรายการ (ไฟล์, พาธในไฟล์, ค่า, เหตุผล) ที่ยังมีชื่อคน"""
    hits = []
    for p in paths:
        fp = Path(p) if Path(p).is_absolute() else BASE / p
        try:
            data = json.loads(fp.read_text(encoding='utf-8'))
        except OSError as e:
            hits.append((str(p), '-', '', f'อ่านไฟล์ไม่ได้: {e}'))
            continue
        except ValueError as e:
            hits.append((str(p), '-', '', f'JSON พัง: {e}'))
            continue
        for where, val in _walk(data):
            # `notes` เป็นข้อความที่เราเขียนเอง ไม่ได้มาจากแพลตฟอร์ม และต้องพูดถึงคำว่า
            # "ครีเอเตอร์" เพื่ออธิบายว่าชื่อถูกแทนแล้ว — ถ้าสแกนด้วยจะเตือนผิดทุกรอบ
            if where == 'notes' or where.startswith('notes['):
                continue
            for rx, why in HARD:
                if rx.search(val):
                    hits.append((fp.name, where, val[:60], why))
                    break
            else:
                if is_person(val):
                    hits.append((fp.name, where, val[:60], 'มีคำบ่งชี้ตัวบุคคล'))
    return hits


def names(paths):
    """ด่านที่สองของทุกไฟล์ที่จะขึ้นรีโป — เทียบกับ "ชื่อจริง" ทุกชื่อในตารางจับคู่

    ต่างจาก `scan()` ที่เดาจากคำนำหน้า: อันนี้รู้ชื่อจริงทั้งหมดอยู่แล้ว จึงจับได้ 100%
    และต้องใช้กับ **โค้ด คอมเมนต์ docstring และพรอมป์ .md ด้วย** ไม่ใช่แค่ JSON
    (5 พ.ย. 69: docstring ของไฟล์นี้เองเคยยกตัวอย่างชื่อเล่นจริงไว้ 6 ชื่อ
     ถ้า commit ไป ชื่อก็ขึ้นเว็บสาธารณะผ่านทางซอร์สโค้ดแทน — ผู้ใช้จับได้ก่อน)
    """
    m, allow = _load_map()
    # ชื่อวัตถุประสงค์ของแบรนด์ที่เคยถูกออกเลขไว้ก่อน 17 ธ.ค. 69 ยังค้างในตารางจับคู่
    # ถ้ายังนับเป็น "ชื่อจริง" ด่านนี้จะตีกลับไฟล์ที่ตั้งใจให้ชื่อผ่าน -> commit ไม่ได้เลย
    real = sorted([n for n in m if n not in allow and not is_brand(n)],
                  key=len, reverse=True)
    hits = []
    for p in paths:
        fp = Path(p) if Path(p).is_absolute() else BASE / p
        try:
            txt = fp.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue                      # ไฟล์ไบนารีหรืออ่านไม่ได้ ข้ามไป
        for n in real:
            if len(n) >= 3 and n in txt:
                ln = txt[:txt.index(n)].count('\n') + 1
                hits.append((fp.name, 'บรรทัด %d' % ln, '(ชื่อจริง)', 'ตรงกับตารางจับคู่'))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['scan', 'names'])
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    hits = names(a.files) if a.cmd == 'names' else scan(a.files)
    if not hits:
        print('✅ สะอาด — ไม่พบชื่อคนใน %d ไฟล์' % len(a.files))
        return 0
    print('⛔ พบชื่อคน %d จุด — ห้าม commit' % len(hits))
    for f, w, v, why in hits[:40]:
        print(f'  {f} | {w} | {v} <- {why}')
    if len(hits) > 40:
        print('  ... อีก %d จุด' % (len(hits) - 40))
    return 2


if __name__ == '__main__':
    sys.exit(main())
