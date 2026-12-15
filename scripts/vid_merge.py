import zipfile, re, os, glob, sys, shutil, datetime
from collections import Counter
from datetime import date

_BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VID_DIR=os.path.join(_BASE,'Data Affiliate','วีดีโอ')+'/'
HTML=os.path.join(_BASE,'WIBWUB_Affiliate_Dashboard.html')
fpath=sorted(glob.glob(VID_DIR+'*.xlsx'), key=os.path.getmtime, reverse=True)[0]
print("Using:", os.path.basename(fpath))

row_pattern=re.compile(r'<row r="(\d+)"[^>]*>(.*?)</row>', re.DOTALL)
cell_pattern=re.compile(r'<c r="([A-Z]+)(\d+)"[^>]*>(?:<is><t[^>]*>(.*?)</t></is>|<v>(.*?)</v>)?</c>')
def col_to_idx(c):
    i=0
    for ch in c: i=i*26+(ord(ch)-64)
    return i-1
def parse_thb(s):
    if not s: return 0.0
    s=s.replace('฿','').replace(',','').strip()
    try: return float(s)
    except: return 0.0
def parse_int(s):
    if not s: return 0
    try: return int(float(str(s).replace(',','').strip()))
    except: return 0
def parse_pct(s):
    if not s: return 0.0
    try: return round(float(str(s).replace('%','').replace(',','').strip()),2)
    except: return 0.0

# ── หาคอลัมน์จาก "ชื่อหัวคอลัมน์" ไม่ใช่เลขคอลัมน์ (15 ธ.ค. 69) ───────────────
# ไฟล์ export เปลี่ยนโครงสร้างมาแล้วอย่างน้อย 3 แบบ:
#   มิ.ย. 69  15 คอลัมน์ ไม่มีตัวเลข engagement เลย · รหัสสินค้า/GMV อยู่ที่ 6/7
#   ก.ค. 69   24 คอลัมน์ หัวเป็นอังกฤษบางช่อง ('Creator name', 'Video link')
#   ส.ค. 69+  24 คอลัมน์ หัวไทยทั้งหมด ('ชื่อครีเอเตอร์', 'ลิงก์วิดีโอ')
# เลขคอลัมน์เดิม (1/4/5/6) บังเอิญถูกเฉพาะ ก.ค. เป็นต้นมา — ถ้าเอาไปอ่านไฟล์ มิ.ย.
# จะได้ชื่อสินค้าแทน GMV แบบเงียบ ๆ · ดู memory samp-sheet-columns-keep-moving
COLS={'vid':['รหัสวิดีโอ'],
      'creator':['ชื่อครีเอเตอร์','Creator name'],
      'product_id':['รหัสสินค้า'],
      'gmv':['GMV ที่มาจากวิดีโอของแอฟฟิลิเอต'],
      'views':['ยอดการดูวิดีโอ'],
      'likes':['ยอดการถูกใจ'],
      'comments':['ความคิดเห็น'],
      'shares':['แชร์'],
      'cr':['อัตราการดูจนจบ']}
STAT_KEYS=['views','likes','comments','shares','cr']

def read_video_file(path):
    """คืน (dict vid -> {creator,product_id,gmv,st}, has_stats) · st=None ถ้าไฟล์ไม่มีคอลัมน์ engagement"""
    content=zipfile.ZipFile(path).open('xl/worksheets/sheet1.xml').read().decode('utf-8',errors='replace')
    rows={}
    for rm in row_pattern.finditer(content):
        rnum=int(rm.group(1))
        rd={}
        for cm in cell_pattern.finditer(rm.group(2)):
            col,r,tv,nv=cm.groups(); idx=col_to_idx(col)
            val=tv if tv is not None else nv
            if val is not None:
                val=val.replace('&amp;','&').replace('&lt;','<').replace('&gt;','>').replace('&quot;','"').replace('&apos;',"'")
            rd[idx]=val
        if rd: rows[rnum]=rd
    hdr={(v or '').strip():i for i,v in rows.get(1,{}).items()}
    ci={}
    for key,names in COLS.items():
        for n in names:
            if n in hdr: ci[key]=hdr[n]; break
    for key in ('vid','creator','product_id','gmv'):
        if key not in ci:
            raise SystemExit("STOP: ไม่พบหัวคอลัมน์ %s ใน %s — หัวที่เจอ: %s"%(COLS[key],os.path.basename(path),list(hdr)))
    has_stats=all(k in ci for k in STAT_KEYS)
    out={}
    for rnum,r in rows.items():
        if rnum<3: continue
        vid=r.get(ci['vid'])
        if not vid: continue
        rec={'creator':r.get(ci['creator'],''),'product_id':r.get(ci['product_id'],''),
             'gmv':parse_thb(r.get(ci['gmv'])),'st':None}
        if has_stats:
            vals=[parse_int(r.get(ci['views'])),parse_int(r.get(ci['likes'])),
                  parse_int(r.get(ci['comments'])),parse_int(r.get(ci['shares'])),
                  parse_pct(r.get(ci['cr']))]
            # ใส่เฉพาะแถวที่มีตัวเลขจริง · ทุกค่าเป็น 0 = ไม่มีข้อมูล ไม่ใช่ "ศูนย์วิว"
            # ถ้าใส่ครบทุกแถว บล็อก VIDEOS (~16,000 คลิป) จะบวมขึ้นอีกหลาย MB
            if any(v for v in vals[:4]): rec['st']=vals
        out[vid]=rec
    return out,has_stats

new_data,cur_has_stats=read_video_file(fpath)
print("parsed video rows:", len(new_data), "| engagement columns:", "yes" if cur_has_stats else "NO")

html=open(HTML,encoding='utf-8').read()
m=re.search(r'const VIDEOS = \[(.*?)\n\];', html, re.DOTALL); block=m.group(1)
fm=re.search(r'monthly:\{([a-z:,\d.]+)\}', block)
schema_keys=re.findall(r'([a-z]+):', fm.group(1)) if fm else []
print("schema:", schema_keys)
MONTH_KEY={1:'jan',2:'feb',3:'mar',4:'apr',5:'may',6:'jun',7:'jul',8:'aug',9:'sep',10:'oct',11:'nov',12:'dec'}
THAI={'jan':'ม.ค.','feb':'ก.พ.','mar':'มี.ค.','apr':'เม.ย.','may':'พ.ค.','jun':'มิ.ย.','jul':'ก.ค.','aug':'ส.ค.','sep':'ก.ย.','oct':'ต.ค.','nov':'พ.ย.','dec':'ธ.ค.'}
_dm=re.search(r'(\d{8})-(\d{8})', os.path.basename(fpath))
if _dm:
    cur_key=MONTH_KEY[int(_dm.group(2)[4:6])]
    print("month key from filename:", cur_key)
else:
    cur_key=MONTH_KEY[date.today().month]
    print("WARNING: no date range in filename, falling back to today ->", cur_key)
if cur_key not in schema_keys:
    last=schema_keys[-1]
    block,n=re.subn(r"("+last+r":[\d.]+)\}", r"\1,"+cur_key+r":0}", block)
    print(f"extended {n} entries with '{cur_key}'"); schema_keys.append(cur_key)

# st:{mo:[views,likes,comments,shares,cr]} เป็น field ที่เพิ่ม 15 ธ.ค. 69 สำหรับคอลัมน์
# ยอดดู/ไลก์/คอมเมนต์/แชร์/อัตราดูจนจบ ในตาราง "รายการวีดีโอ" · optional เพราะคลิปที่
# ไม่มีตัวเลขจะไม่มี field นี้เลย (ประหยัดขนาดไฟล์) และรอบแรกก่อน backfill ก็ยังไม่มี
entry_re=re.compile(
 r"\{creator:'(?P<creator>[^']*)',product:'(?P<product>[^']*)',vid_id:'(?P<vid_id>[^']*)',"
 r"caption:'(?P<caption>[^']*)',gmv:(?P<gmv>[\d.]+),units:(?P<units>[\d.]+),date:'(?P<date>[^']*)',"
 r"monthly:\{"+",".join(f"{k}:(?P<{k}>[\\d.]+)" for k in schema_keys)+r"\}"
 r"(?:,st:\{(?P<st>[^{}]*)\})?\}")
st_entry_re=re.compile(r"([a-z]+):\[([\d.,]*)\]")
existing=[]
for em in entry_re.finditer(block):
    d=em.groupdict()
    for k in ['gmv','units']+schema_keys: d[k]=float(d[k])
    st={}
    for sm in st_entry_re.finditer(d.get('st') or ''):
        parts=[x for x in sm.group(2).split(',') if x!='']
        if len(parts)==5:
            st[sm.group(1)]=[int(float(parts[0])),int(float(parts[1])),int(float(parts[2])),
                             int(float(parts[3])),round(float(parts[4]),2)]
    d['st']=st
    existing.append(d)
print("parsed existing VIDEOS entries:", len(existing))
if not existing:
    raise SystemExit("STOP: entry_re matched 0 — schema changed, not writing")

# สแนปช็อตก่อนแก้ ไว้ให้ด่านท้ายไฟล์เทียบ (29 ต.ค. 69)
before={e['vid_id']:{'gmv':e['gmv'],'date':e['date']} for e in existing}
before_total=sum(e['gmv'] for e in existing)

vid_to_product={e['vid_id']:e['product'] for e in existing}
existing_vids=set(vid_to_product)
pid_names={}
for vid,rec in new_data.items():
    if vid in vid_to_product:
        for pid in (rec.get('product_id') or '').split(','):
            pid=pid.strip()
            if pid: pid_names.setdefault(pid,Counter())[vid_to_product[vid]]+=1
pid_to_name={p:c.most_common(1)[0][0] for p,c in pid_names.items()}

def date_label(e):
    active=[k for k in schema_keys if e[k]>0]
    if not active: return ''
    if len(active)==1: return THAI[active[0]]
    # convention in VIDEOS is FIRST active month – LAST active month (not last-two)
    return f"{THAI[active[0]]}–{THAI[active[-1]]}"

# ── ย้อนเติม st ของเดือนเก่า (--backfill-stats) ───────────────────────────────
# ใช้ครั้งเดียวตอนเพิ่มคอลัมน์ 15 ธ.ค. 69 · รอบปกติไม่ต้องใส่ธงนี้ (อ่านไฟล์ 7 ก้อน ช้า)
# เลือก "ไฟล์ล่าสุดของแต่ละเดือน" = ไฟล์สะสมทั้งเดือน (start = วันที่ 1) ที่ **แถวเยอะสุด**
# ไม่ใช่ที่ end-date ล่าสุด: ไฟล์ 20260601-20260630 มี 67 แถว ส่วน -20260629 มี 452 แถว
# (export ขาด) ถ้าเลือกตาม end-date จะได้ของที่ไม่ครบ · จำนวนแถวโตขึ้นเรื่อย ๆ ในเดือนเดียวกัน
# จึงใช้แทนความครบถ้วนได้ตรง ๆ
if '--backfill-stats' in sys.argv:
    cands={}
    for f in glob.glob(VID_DIR+'*.xlsx'):
        dm=re.search(r'_(\d{8})-(\d{8})', os.path.basename(f))
        if not dm: continue
        st_,en_=dm.group(1),dm.group(2)
        if st_[6:8]!='01' or st_[:6]!=en_[:6]: continue
        cands.setdefault(st_[:6],[]).append((en_,f))
    by_vid={}
    for ym in sorted(cands):
        mo=MONTH_KEY[int(ym[4:6])]
        if mo not in schema_keys:
            print("  ข้าม %s: ไม่มีคีย์ '%s' ใน VIDEOS"%(ym,mo)); continue
        best=None
        for en_,f in cands[ym]:
            try:
                xml=zipfile.ZipFile(f).open('xl/worksheets/sheet1.xml').read().decode('utf-8','replace')
            except Exception as ex:
                print("  อ่านไม่ได้",os.path.basename(f),ex); continue
            nrow=xml.count('<row ')
            if best is None or (nrow,en_)>(best[0],best[1]): best=(nrow,en_,f)
        if not best: continue
        data,has=read_video_file(best[2])
        got=sum(1 for r in data.values() if r['st'])
        print("  %s -> %s (%d แถว) stats=%s got=%d"%(ym,os.path.basename(best[2]),best[0],has,got))
        if not has: continue
        for vid,rec in data.items():
            if rec['st']: by_vid.setdefault(vid,{})[mo]=rec['st']
    filled=0
    for e in existing:
        for mo,vals in (by_vid.get(e['vid_id']) or {}).items():
            if mo!=cur_key and e['st'].get(mo)!=vals:
                e['st'][mo]=vals; filled+=1
    print("backfilled st cells:",filled,"| clips touched:",sum(1 for e in existing if e['st']))

updated=0; st_updated=0
for e in existing:
    v=e['vid_id']
    if v in new_data:
        ng=round(new_data[v]['gmv'])
        if ng!=e[cur_key]: updated+=1
        e[cur_key]=ng
        if new_data[v]['st']:
            if e['st'].get(cur_key)!=new_data[v]['st']: st_updated+=1
            e['st'][cur_key]=new_data[v]['st']
    e['gmv']=sum(e[k] for k in schema_keys)
    e['date']=date_label(e)
print("updated current-month(",cur_key,") values:",updated,"| st rows:",st_updated)

# A: เดิมเป็น min() ของทุกแถว พอมีแถว gmv 0 อยู่แม้แถวเดียว min_gmv จะเป็น 0 ตลอดไป
#    แล้ว cands ด้านล่างรับวีดีโอใหม่ทุกตัวจาก export (รอบ 28 ต.ค. 69 มี 8,408/9,670 แถว
#    ที่ gmv 0) จนตาราง VIDEOS มีแถวขยะ 11,243 จาก 14,002 แถว
min_gmv=min([e['gmv'] for e in existing if e['gmv']>0] or [1])
new_only=[v for v in new_data if v not in existing_vids]
cands=sorted(({**new_data[v],'vid_id':v} for v in new_only if new_data[v]['gmv']>=min_gmv), key=lambda x:-x['gmv'])
new_entries=[]
for c in cands:
    name=None
    for p in (c.get('product_id') or '').split(','):
        p=p.strip()
        if p in pid_to_name: name=pid_to_name[p]; break
    monthly={k:0.0 for k in schema_keys}; monthly[cur_key]=round(c['gmv'])
    ne={'creator':c['creator'],'product':name or 'Unknown','vid_id':c['vid_id'],
        'caption':'','gmv':round(c['gmv']),'units':0.0,'date':'',
        'st':({cur_key:c['st']} if c.get('st') else {}),**monthly}
    # B: เดิมใส่ THAI[cur_key] ตายตัว แถว gmv 0 เลยได้ป้าย 'ต.ค.' แล้วรอบถัดไป date_label()
    #    คำนวณใหม่ได้ '' กลายเป็น "ความเสียหาย" ปลอมที่ทำให้ทั้งรอบถูกย้อนทิ้ง
    ne['date']=date_label(ne)
    new_entries.append(ne)
print("new video entries added:", len(new_entries))

def esc(s): return s.replace('\\','\\\\').replace("'","\\'")
def fmt(e):
    ms=",".join(f"{k}:{round(e[k])}" for k in schema_keys)
    # เรียงเดือนตาม schema_keys เสมอ ไม่ใช่ลำดับที่ dict ถูกเติม — ไม่งั้น diff จะเด้ง
    # ทุกรอบทั้งที่ค่าเท่าเดิม แล้วด่าน NO_CHANGE (exit 10) จะไม่มีทางเป็นจริงอีกเลย
    st=e.get('st') or {}
    parts=["%s:[%d,%d,%d,%d,%s]"%(k,st[k][0],st[k][1],st[k][2],st[k][3],"%g"%round(st[k][4],2))
           for k in schema_keys if k in st]
    sts=",st:{%s}"%",".join(parts) if parts else ""
    return "  {creator:'%s',product:'%s',vid_id:'%s',caption:'%s',gmv:%d,units:%d,date:'%s',monthly:{%s}%s}"%(
        esc(e['creator']),esc(e['product']),e['vid_id'],esc(e['caption']),round(e['gmv']),round(e['units']),e['date'],ms,sts)
lines=[fmt(e) for e in existing]+[fmt(e) for e in new_entries]
new_block="const VIDEOS = [\n"+",\n".join(lines)+",\n];"
html2,nsub=re.subn(r'const VIDEOS = \[.*?\n\];', lambda _: new_block, html, count=1, flags=re.DOTALL)
if nsub!=1:
    raise SystemExit("STOP: ไม่พบบล็อก VIDEOS — ไม่เขียนไฟล์")

# ── ด่านก่อนเขียน (29 ต.ค. 69) ───────────────────────────────────────────────
# ตีธงเฉพาะความเสียหายจริง · ยอดวีดีโอลดลงเป็นเรื่องปกติ (คืนเงิน/ยกเลิก/restate)
# ถ้าตีธงทุกแถวที่ยอดลด งานจะข้ามรอบจนหน้า VIDEOS ค้างเหมือนเดิม
after_ids={e['vid_id'] for e in existing}|{e['vid_id'] for e in new_entries}
lost_date=[e['vid_id'] for e in existing
           if before.get(e['vid_id'],{}).get('gmv',0)>0 and before[e['vid_id']]['date'] and not e['date']]
missing=[v for v,b in before.items() if b['gmv']>0 and v not in after_ids]
after_total=sum(e['gmv'] for e in existing)+sum(e['gmv'] for e in new_entries)
drop_pct=(before_total-after_total)/before_total*100 if before_total else 0.0
dropped=[(e['vid_id'],before[e['vid_id']]['gmv'],e['gmv']) for e in existing
         if before.get(e['vid_id'],{}).get('gmv',0)>e['gmv']]
blanked_zero=sum(1 for e in existing
                 if before.get(e['vid_id'],{}).get('gmv',0)==0 and before[e['vid_id']]['date'] and not e['date'])

print("--- ด่านตรวจ ---")
print("  gmv รวม %.0f -> %.0f (%+.1f%%)"%(before_total,after_total,-drop_pct))
print("  แถวที่ยอดลดลงแต่ยังอยู่ :",len(dropped),"| ยอดที่หายรวม %.0f"%sum(b-a for _,b,a in dropped))
print("  แถว gmv 0 ที่ถูกล้าง date (ปกติ) :",blanked_zero)
if lost_date or missing or drop_pct>20:
    print("REFUSED: ไม่เขียนไฟล์ เพราะจะทำข้อมูลจริงหาย")
    if lost_date: print("  แถว gmv>0 แต่ date หาย:",len(lost_date),lost_date[:10])
    if missing:   print("  แถว gmv>0 หายไปจากตาราง:",len(missing),missing[:10])
    if drop_pct>20: print("  gmv รวมลดเกิน 20%%: -%.1f%%"%drop_pct)
    print("  ข้ามเฉพาะขั้น VIDEOS — ข้อมูล affiliate ในไฟล์ยังอยู่ครบ commit ต่อได้")
    sys.exit(11)

if html2==html:
    print("NO_CHANGE: บล็อก VIDEOS เหมือนเดิมทุกตัวอักษร ไม่ได้เขียนไฟล์")
    sys.exit(10)

# .bak ทุกรอบที่จะเขียนจริง ไว้กู้ด้วยมือ (ไม่มีการคืนไฟล์อัตโนมัติแล้ว)
# หมุน 3 ช่องชื่อคงที่ ทับช่องเก่าสุด — ไฟล์ละ ~4 MB วันละ 2 รอบ ถ้าตั้งชื่อตามเวลา
# จะสะสมไม่จบ และงานฝั่ง local ลบไฟล์ไม่ได้ (เขียนทับทำได้)
# ชื่อ .bak-* ติด .gitignore บรรทัด 10 (*.bak*) แล้ว จึงไม่หลุดขึ้น repo สาธารณะ
_slots=[HTML+".bak-vidmerge-%d"%i for i in (1,2,3)]
_free=[p for p in _slots if not os.path.exists(p)]
bak=_free[0] if _free else min(_slots,key=os.path.getmtime)
shutil.copy2(HTML,bak)
print("backup:",os.path.basename(bak))
open(HTML,'w',encoding='utf-8').write(html2)
print("TOTAL VIDEOS written:",len(lines),"| updated:",updated,"| new:",len(new_entries))
