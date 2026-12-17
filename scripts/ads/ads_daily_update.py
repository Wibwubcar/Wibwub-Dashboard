#!/usr/bin/env python3
"""WIBWUB ads daily — รวมผลจาก collect.js 4 ชุดเข้า data Ads/ads_daily.json

ใช้:
  python3 ads_daily_update.py state                       → บอกช่วงวันที่ที่ควรดึง (from/to)
                                                            + lz_gaps = วันที่ขาดคีย์ Lazada
                                                              ใน 14 วันล่าสุด (สูงสุด 3 วัน/รอบ)
  python3 ads_daily_update.py merge work/sh_real.json work/sh_ads.json work/tk_real.json work/tk_ads.json [--dry]
  python3 ads_daily_update.py camp work/tk_camp.json            → แคมเปญย่อย GMV Max รายเดือน → ads_tk_campaigns.json
  python3 ads_daily_update.py fbreal [path.xlsx] [--dry]  → ยอดขายจริง Facebook รายวันจากไฟล์ออเดอร์ Shipnity → คีย์ fb_real
  python3 ads_daily_update.py commit                      → sync ads_periods.json + bump sw.js + commit (เฉพาะไฟล์ที่เกี่ยวข้อง)
exit 10 = ไม่มีอะไรเปลี่ยน
"""
import json, os, sys, subprocess, datetime, re, shutil
HERE=os.path.dirname(os.path.abspath(__file__)); ALL=os.path.abspath(os.path.join(HERE,'..','..'))
DAILY=os.path.join(ALL,'data Ads','ads_daily.json')
REFETCH_DAYS=3   # ดึงซ้ำย้อนหลัง 3 วันเสมอ เพราะยอด "ยืนยันแล้ว" ของวันล่าสุดยังขยับได้
# ── เติมย้อนหลังช่องทางที่เป็นออปชัน (30 พ.ย. 69) ────────────────────────────
# ปัญหา: Lazada เป็นออปชัน (ดู opt ใน merge) รอบไหนที่ Lazada ล้ม — CAPTCHA, login หลุด,
# หรือรอบนั้นเลือกข้ามไปเอง — วันนั้นจะถูกเขียนลงไฟล์โดย **ไม่มีคีย์ lz_real/lz_ads**
# แล้วพอพ้นหน้าต่าง REFETCH_DAYS=3 ก็ไม่มีไฟล์ชุดไหนมีวันนั้นอีก = ขาดถาวรแบบไม่มี error
# ผลปลายทาง: ด่าน LZ_REV ของ marketing_update.py ตก exit 2 ทุกรอบ หน้า "การตลาด vs
# ยอดขาย" ค้างเงียบ ๆ (11 + 23 พ.ย. 69 ทำให้ค้างที่ asof 15 พ.ย. อยู่ 15 วัน)
# merge รับวันเก่าอยู่แล้ว (กิ่ง "Lazada อย่างเดียว: คง Shopee/TikTok เดิมไว้") สิ่งที่ขาด
# คือไม่มีใครบอกว่าต้องไปดึงวันไหน -> `state` จึงคืน `lz_gaps` ให้รอบไปดึงเพิ่ม
OPT_KEYS=('lz_real','lz_ads')   # ช่องทางที่ merge ยอมให้ขาดได้ ถ้าเพิ่มช่องทางใหม่ ใส่ที่นี่
BACKFILL_DAYS=14                # มองย้อนหลังแค่ 14 วัน (ไกลกว่านั้นให้ใช้ backfill.py fill-lz)
BACKFILL_MAX=3                  # ต่อรอบดึงเพิ่มได้ไม่เกินกี่วัน — Lazada ขึ้น CAPTCHA ถ้ายิงถี่


def opt_gaps(d, days_back=BACKFILL_DAYS):
    """วันที่มีอยู่ในไฟล์แล้วแต่ขาดคีย์ออปชัน ภายใน days_back วันล่าสุด (ไม่รวมวันนี้)"""
    y=bkk_today()-datetime.timedelta(days=1)
    lo=iso(y-datetime.timedelta(days=days_back-1))
    return sorted(dt for dt,v in d['days'].items()
                  if lo <= dt <= iso(y) and not all(k in v for k in OPT_KEYS))
def bkk_today(): return (datetime.datetime.utcnow()+datetime.timedelta(hours=7)).date()
def load(): return json.load(open(DAILY,encoding='utf-8'))
def iso(d): return d.isoformat()
def state():
    d=load(); last=max(d['days']); y=bkk_today()-datetime.timedelta(days=1)
    frm=min(datetime.date.fromisoformat(last)+datetime.timedelta(days=1), y-datetime.timedelta(days=REFETCH_DAYS-1))
    gaps=opt_gaps(d)
    out={'last':last,'yesterday':iso(y),'from':iso(frm),'to':iso(y),'up_to_date': last>=iso(y)}
    if gaps:
        # เรียงจากใหม่ไปเก่า แล้วตัดที่ BACKFILL_MAX — วันใหม่กว่าสำคัญกว่า และยิง Lazada
        # เยอะในรอบเดียวเสี่ยง CAPTCHA (บันทึกไว้ในพรอมป์ ads_daily: 5 พ.ย. 69 ยิง 70 คำขอ
        # แล้วติดตั้งแต่วันที่ 2) ที่เหลือจะถูกหยิบต่อในรอบถัดไปเอง
        out['lz_gaps']=sorted(gaps[::-1][:BACKFILL_MAX])
        out['lz_gaps_total']=len(gaps)
        out['lz_gaps_note']=('ขาดคีย์ Lazada %d วันใน %d วันล่าสุด — ดึง lz_real/lz_ads '
                             'ของวันใน lz_gaps เพิ่ม (ไฟล์แยก) แล้ว merge อีกครั้ง'
                             % (len(gaps), BACKFILL_DAYS))
    print(json.dumps(out,ensure_ascii=False))
def readpart(p):
    o=json.load(open(p,encoding='utf-8')); return o['kind'],o['data']
def merge(paths, dry=False):
    parts={}
    for p in paths:
        k,data=readpart(p); parts[k]=data
    need={'sh_real','sh_ads','tk_real','tk_ads'}; opt={'lz_real','lz_ads'}
    miss=need-set(parts)
    if miss: sys.exit('ขาดชุดบังคับ: %s'%sorted(miss))
    extra=set(parts)-need-opt
    if extra: sys.exit('ชุดที่ไม่รู้จัก: %s'%sorted(extra))
    # Lazada เป็นออปชัน แต่ถ้าให้มาต้องให้ครบคู่ (กันเขียนข้างเดียวแล้วตัวเลขไม่สอดคล้อง)
    has_lz = bool(opt & set(parts))
    if has_lz and not opt <= set(parts): sys.exit('ถ้าจะอัปเดต Lazada ต้องให้ทั้ง lz_real และ lz_ads')
    y=iso(bkk_today()-datetime.timedelta(days=1))
    dates=sorted(set(parts['sh_real'])&set(parts['sh_ads'])&set(parts['tk_real'])&set(parts['tk_ads']))
    missing=sorted((set().union(*[set(parts[k]) for k in need]))-set(dates))
    if missing: sys.exit('บางชุดขาดวันที่: %s — ห้ามเขียนข้อมูลไม่ครบ'%missing)
    lz_dates=sorted(set(parts['lz_real'])&set(parts['lz_ads'])) if has_lz else []
    d=load(); changed=[]; warn=[]
    def neg(e,dt):
        for sec in e.values():
            for v in (sec.values() if all(isinstance(x,dict) for x in sec.values()) else [sec]):
                if any((isinstance(x,(int,float)) and x<0) for x in v.values()): sys.exit('ค่าติดลบวันที่ %s'%dt)
    def lz_entry(dt):
        return ({'gmv':round(float(parts['lz_real'][dt]['gmv']),2),'orders':int(parts['lz_real'][dt]['orders'])},
                {f:(int(parts['lz_ads'][dt][f]) if f in ('orders','imp','clicks') else round(float(parts['lz_ads'][dt][f]),2))
                 for f in ('spend','revenue','orders','imp','clicks')})
    for dt in sorted(set(dates)|set(lz_dates)):
        if dt>y: warn.append('ข้าม %s (ยังไม่จบวัน)'%dt); continue
        old=d['days'].get(dt)
        if dt in dates:
            e={'sh_real':{'gmv':int(round(parts['sh_real'][dt]['gmv'])),'orders':int(parts['sh_real'][dt]['orders'])},
               'sh_ads':{k:{f:int(parts['sh_ads'][dt][k][f]) for f in ('gmv_broad','gmv_direct','spend','orders')} for k in ('product','search','live')},
               'tk_real':{'gmv':round(float(parts['tk_real'][dt]['gmv']),2),'orders':int(parts['tk_real'][dt]['orders'])},
               'tk_ads':{k:{'gmv':round(float(parts['tk_ads'][dt][k]['gmv']),2),'spend':round(float(parts['tk_ads'][dt][k]['spend']),2),'orders':int(parts['tk_ads'][dt][k]['orders'])} for k in ('product','live')}}
            if e['sh_real']['gmv']==0 or e['tk_real']['gmv']==0: warn.append('%s ยอดขายจริงเป็น 0 — ตรวจสอบ'%dt)
        elif old:
            e={k:old[k] for k in need if k in old}      # Lazada อย่างเดียว: คง Shopee/TikTok เดิมไว้
        else:
            warn.append('ข้าม %s (มีแต่ Lazada ยังไม่มี Shopee/TikTok ของวันนี้)'%dt); continue
        if dt in lz_dates:
            e['lz_real'],e['lz_ads']=lz_entry(dt)
        elif old:                                       # ไม่ได้ส่ง Lazada มา -> ห้ามลบของเดิม
            for k in opt:
                if k in old: e[k]=old[k]
        neg(e,dt)
        if old!=e: changed.append((dt, old, e)); d['days'][dt]=e
    def tot(e):
        return (e['sh_real']['gmv'], sum(x['spend'] for x in e['sh_ads'].values()), e['tk_real']['gmv'],
                sum(x['spend'] for x in e['tk_ads'].values()),
                (e.get('lz_real') or {}).get('gmv'), (e.get('lz_ads') or {}).get('spend'))
    rows=[]
    for dt,old,e in changed:
        a=tot(e); b=tot(old) if old else None
        row={'date':dt,'new':not old,'sh_real':a[0],'sh_spend':a[1],'tk_real':a[2],'tk_spend':round(a[3],2)}
        if a[4] is not None: row['lz_real']=a[4]; row['lz_spend']=a[5]
        row['prev']=None if not b else {'sh_real':b[0],'sh_spend':b[1],'tk_real':b[2],'tk_spend':round(b[3],2),'lz_real':b[4],'lz_spend':b[5]}
        rows.append(row)
    # เตือนถ้ายังมีวันที่ขาดคีย์ออปชันอยู่ — ไม่ทำให้รอบล้ม แต่ต้องขึ้นในรายงานทุกครั้ง
    # ไม่งั้นจะเงียบไปจนกว่า marketing_update.py จะตกด่าน LZ_REV ซึ่งอีกหลายวัน
    left=opt_gaps(d)
    if left:
        warn.append('ยังขาดคีย์ Lazada %d วันใน %d วันล่าสุด: %s%s — ให้ดึง lz_real/lz_ads '
                    'ของวันเหล่านี้เพิ่มแล้ว merge อีกครั้ง (หรือ backfill.py fill-lz)'
                    % (len(left), BACKFILL_DAYS, ','.join(left[:BACKFILL_MAX]),
                       ' ...' if len(left)>BACKFILL_MAX else ''))
    d['days']=dict(sorted(d['days'].items())); last=max(d['days'])
    cov=cov_of(d)              # รวม facebook_real ไว้ด้วย ไม่งั้น merge จะลบ coverage ของ FB ทิ้งทุกรอบ
    d['coverage']=cov
    m=last[:7]; ds=[v for k,v in d['days'].items() if k.startswith(m)]
    month={'month':m,'days':len(ds),'sh_real':sum(x['sh_real']['gmv'] for x in ds),'sh_spend':sum(sum(t['spend'] for t in x['sh_ads'].values()) for x in ds),
           'tk_real':round(sum(x['tk_real']['gmv'] for x in ds),2),'tk_spend':round(sum(sum(t['spend'] for t in x['tk_ads'].values()) for x in ds),2)}
    lzm=[x for x in ds if 'lz_real' in x]
    if lzm: month['lz_days']=len(lzm); month['lz_real']=round(sum(x['lz_real']['gmv'] for x in lzm),2); month['lz_spend']=round(sum(x['lz_ads']['spend'] for x in lzm),2)
    print(json.dumps({'changed':rows,'warnings':warn,'coverage':cov,'month_to_date':month},ensure_ascii=False,indent=1))
    if not changed: sys.exit(10)
    if not dry:
        shutil.copy2(DAILY, DAILY+'.bak')
        tmp=DAILY+'.tmp'; json.dump(d,open(tmp,'w',encoding='utf-8'),ensure_ascii=False,indent=1); os.replace(tmp,DAILY)
# ---------------------------------------------------------------- Facebook ยอดขายจริง
# ยอดขายของ Facebook ไม่ได้เกิดบนแพลตฟอร์มโฆษณา (ปิดการขายในแชท) จึงไม่มีใน Ads Manager
# แหล่งเดียวที่มีคือไฟล์ออเดอร์ Shipnity: นับแถวที่ "ช่องทางติดต่อ" = facebook (ไม่สนตัวพิมพ์)
# ไฟล์เป็นรายบรรทัดสินค้า "ยอดขายออเดอร์" ซ้ำทุกบรรทัดของออเดอร์เดียวกัน -> ต้อง dedupe ด้วยเลขที่ออเดอร์
# เก็บแค่ยอดรวมรายวัน (gmv/orders) ห้ามเขียนชื่อ/เบอร์/ที่อยู่ลูกค้าลงไฟล์ใด ๆ
SHIP=os.path.join(ALL,'Data Shipnity')
def _ship_newest():
    import glob
    fs=glob.glob(os.path.join(SHIP,'Data_[0-9][0-9]-[0-9][0-9]-[0-9][0-9][0-9][0-9]*.xlsx'))
    if not fs: sys.exit('ไม่พบไฟล์ออเดอร์ Shipnity ใน %s'%SHIP)
    return max(fs,key=os.path.getmtime)
def _d2iso(v):
    if hasattr(v,'strftime'): return v.strftime('%Y-%m-%d')
    p=str(v).split(' ')[0].split('/')
    if len(p)!=3: return None
    return '%s-%s-%s'%(p[2],p[1].zfill(2),p[0].zfill(2))
def _fb_from_xlsx(path):
    """คืน (ยอดรายวันของ facebook, เซ็ตเดือนที่ไฟล์นี้ครอบคลุม, จำนวนออเดอร์ fb)"""
    try: import openpyxl
    except ImportError: sys.exit('ไม่มี openpyxl — ติดตั้งก่อน (ขั้นนี้ข้ามได้ ขั้นอื่นทำต่อ)')
    wb=openpyxl.load_workbook(path,read_only=True,data_only=True); ws=wb.active
    it=ws.iter_rows(values_only=True); h=list(next(it))
    try:
        iOrd=h.index('เลขที่ออเดอร์'); iAmt=h.index('ยอดขายออเดอร์')
        iCh=h.index('ช่องทางติดต่อ'); iDt=h.index('วันที่สร้าง')
    except ValueError:
        sys.exit('หัวคอลัมน์ไฟล์ออเดอร์เปลี่ยน ไม่พบคอลัมน์ที่ต้องใช้: %s'%h)
    seen={}; months=set()
    for r in it:
        ds=_d2iso(r[iDt]) if r[iDt] is not None else None
        if ds: months.add(ds[:7])
        if r[iOrd] is None or not ds: continue
        if (r[iCh] or '').strip().lower()!='facebook': continue
        try: amt=float(r[iAmt] or 0)
        except (TypeError,ValueError): amt=0.0
        seen[str(r[iOrd])]=(ds,amt)          # ออเดอร์เดียวนับครั้งเดียว
    wb.close()
    day={}
    for ds,amt in seen.values():
        a=day.setdefault(ds,[0.0,0]); a[0]+=amt; a[1]+=1
    return day, months, len(seen)
def cov_of(d):
    """coverage เดิม + facebook_real — ใช้ร่วมกันทั้ง merge() และ fbreal() ไม่ให้ทับกันหาย"""
    last=max(d['days']); cov={'shopee':last,'tiktok':last}
    lzd=[k for k,v in d['days'].items() if 'lz_real' in v]
    if lzd: cov['lazada']=max(lzd)
    fbd=[k for k,v in d['days'].items() if 'fb_real' in v]
    if fbd: cov['facebook_real']=max(fbd)
    return cov
def fbreal(path=None, dry=False):
    path=path or _ship_newest()
    day,months,nord=_fb_from_xlsx(path)
    if not nord:
        sys.exit('ไฟล์ %s ไม่มีออเดอร์ช่องทาง facebook เลย — ผิดปกติ ห้ามเขียนทับของเดิม'%os.path.basename(path))
    y=iso(bkk_today()-datetime.timedelta(days=1))
    d=load(); changed=[]; skipped=[]
    # เขียนทุกวันของเดือนที่ไฟล์ครอบคลุม (ถึงเมื่อวาน) วันที่ไม่มีออเดอร์ fb = 0 จริง ไม่ใช่ข้อมูลขาด
    for dt in sorted(d['days']):
        if dt[:7] not in months or dt>y: continue
        g,o=day.get(dt,[0.0,0]); new={'gmv':round(g,2),'orders':o}
        if d['days'][dt].get('fb_real')!=new:
            changed.append({'date':dt,'gmv':new['gmv'],'orders':o,'prev':d['days'][dt].get('fb_real')})
            d['days'][dt]['fb_real']=new
    for dt in sorted(day):
        if dt>y or dt in d['days']: continue
        skipped.append(dt)                  # ยังไม่มีวันนี้ใน ads_daily -> ห้ามสร้างวันใหม่เอง
    cov=cov_of(d); d['coverage']=cov
    mo=sorted(months)
    tot={'file':os.path.basename(path),'months':mo,'fb_orders_in_file':nord,
         'sum_gmv':round(sum(v[0] for k,v in day.items() if k<=y),2),
         'sum_orders':sum(v[1] for k,v in day.items() if k<=y)}
    print(json.dumps({'fb_real':tot,'changed_days':len(changed),'changed':changed[-5:],
                      'skipped_no_day_key':skipped,'coverage':cov},ensure_ascii=False,indent=1))
    if not changed: sys.exit(10)
    if not dry:
        shutil.copy2(DAILY, DAILY+'.bak')
        tmp=DAILY+'.tmp'; json.dump(d,open(tmp,'w',encoding='utf-8'),ensure_ascii=False,indent=1); os.replace(tmp,DAILY)
TKC=os.path.join(ALL,'data Ads','ads_tk_campaigns.json')
def camp(path):
    o=json.load(open(path,encoding='utf-8'))
    if o.get('kind')!='tk_camp': sys.exit('ไฟล์ไม่ใช่ tk_camp')
    d=json.load(open(TKC,encoding='utf-8')) if os.path.exists(TKC) else {'note':'','months':{}}
    rep=[]; changed=False
    for m,v in o['data'].items():
        for k in ('product','live'):
            s=round(sum(x['spend'] for x in v[k]),2); t=round(float(v.get(k+'_total',s)),2)
            if abs(s-t)>1: sys.exit('%s %s ผลรวมแคมเปญ %.2f ไม่ตรงยอดรวม %.2f'%(m,k,s,t))
        # แถวแคมเปญส่งต่อทั้งก้อน รวมฟิลด์ st/st_raw (สถานะเปิด/ปิด) ที่ collect.js เก็บมา
        # ตั้งแต่ 17 ธ.ค. 69 — ไฟล์เดือนเก่าไม่มีฟิลด์นี้ หน้าเว็บจะขึ้น "ไม่ทราบสถานะ" ให้เอง
        new={'from':v['from'],'to':v['to'],'product':v['product'],'live':v['live']}
        if d['months'].get(m)!=new: d['months'][m]=new; changed=True
        # นับสถานะที่เก็บมาได้ ให้เห็นในล็อกของรอบเก็บข้อมูลว่า collect.js อ่านฟิลด์สถานะเจอไหม
        # ถ้า st_none เท่ากับจำนวนแคมเปญทั้งหมดทุกรอบ แปลว่าชื่อฟิลด์ใน ST_Q ยังไม่ตรงกับที่ API คืน
        stc={'on':0,'off':0,'none':0}
        for k in ('product','live'):
            for x in v[k]: stc[x.get('st') or 'none']+=1
        rep.append({'month':m,'to':v['to'],'product_campaigns':len(v['product']),'product_spend':round(sum(x['spend'] for x in v['product']),2),'live_campaigns':len(v['live']),'live_spend':round(sum(x['spend'] for x in v['live']),2),'st':stc})
    print(json.dumps({'tk_camp':rep,'changed':changed},ensure_ascii=False))
    if not changed: sys.exit(10)
    tmp=TKC+'.tmp'; json.dump(d,open(tmp,'w',encoding='utf-8'),ensure_ascii=False,indent=1); os.replace(tmp,TKC)
# ทุกคำสั่ง git ต้องผ่าน gitw.py — มันรอ index.lock/HEAD.lock ให้สูงสุด 5 นาที
# และ unstage ของตัวเองคืนเมื่อล้มเหลว · stdout ส่งต่อตรงทุกไบต์ (ข้อความของ gitw ไป stderr)
#
# เดิมมี unlock() ที่ "เปลี่ยนชื่อ .git/*.lock ทิ้ง" แล้วเรียก 4 ครั้งต่อรอบ — ตัดออกแล้ว
# 5 พ.ย. 69: lock พวกนั้นเป็นของงานอื่นที่กำลัง commit อยู่ การยกเลิกทิ้งกลางคัน
# ทำให้ commit ของงานนั้นพังและทิ้ง lock ค้างต่อเป็นลูกโซ่ · กฎของผู้ใช้คือ
# **ห้ามลบ lock ของคนอื่นทุกกรณี** ถ้ารอแล้วยังไม่ได้ ให้รายงานว่ายังไม่ได้ commit
GITW = os.path.join(ALL, 'scripts', 'gitw.py')
def git(*a): return subprocess.run([sys.executable, GITW, *a],cwd=ALL,capture_output=True,text=True,env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
def commit():
    r=subprocess.run(['node',os.path.join(HERE,'sync_periods.js')],cwd=ALL,capture_output=True,text=True); print(r.stdout.strip()); 
    if r.returncode: sys.exit('sync_periods ล้มเหลว: '+r.stderr[-500:])
    files=['data Ads/ads_daily.json','data Ads/ads_periods.json','data Ads/ads_tk_campaigns.json']
    st=git('status','--porcelain','--',*files).stdout.strip()
    if not st: print('NO_CHANGE'); sys.exit(10)
    sw=os.path.join(ALL,'sw.js'); s=open(sw,encoding='utf-8').read(); mm=re.search(r'wibwub-v(\d+)',s)
    s=s.replace(mm.group(0),'wibwub-v%d'%(int(mm.group(1))+1),1); open(sw,'w',encoding='utf-8').write(s)
    d=load()
    for _ in range(3):   # โฟลเดอร์ Google Drive บางครั้งเขียน .git/index ไม่ทัน ("unable to write new_index file") ให้ลองใหม่
        r=git('add','--',*files,'sw.js')
        if r.returncode==0: break
        import time; time.sleep(3)
    else: sys.exit('git add ล้มเหลว: '+r.stderr[-300:])
    # ข้อความ commit ต้องบอกว่ารอบนี้ "เพิ่มข้อมูลรายวันจริงไหม" ไม่ใช่บอกวันสูงสุดที่มีอยู่แล้วในไฟล์
    # (27 ต.ค. 69: รอบ 08:35 merge ไม่ได้รันเพราะ TikTok Shop login หลุด แต่ขั้น commit ยังเขียน
    #  "ถึง 2026-10-25" จาก max(d['days']) เดิม = commit 67c564c ที่แตะแค่ ads_periods/ads_tk_campaigns/sw.js
    #  แต่ดูเหมือนรอบปกติทุกประการ ทำให้ไม่มีใครรู้ว่าวันที่ 26 หายไป)
    dirty={l[3:].strip().strip('"') for l in st.splitlines() if l.strip()}
    if 'data Ads/ads_daily.json' in dirty:
        msg='auto: ads daily (ยอดจริง vs Ads) ถึง %s'%max(d['days'])
    else:
        other=sorted(x.split('/')[-1] for x in dirty)
        msg='auto: ads daily — ไม่มีข้อมูลรายวันใหม่ (รายวันยังถึง %s) · อัปเดตเฉพาะ %s'%(max(d['days']),', '.join(other))
    r=git('-c','user.name=WIBWUB Bot','-c','user.email=marketingwibwub@gmail.com','commit','-m',msg,'--',*files,'sw.js')
    print(r.stdout.strip() or r.stderr.strip()); print(git('log','-1','--format=%h %s').stdout.strip())
if __name__=='__main__':
    a=sys.argv[1:]
    if not a: sys.exit(__doc__)
    if a[0]=='state': state()
    elif a[0]=='merge': merge([x for x in a[1:] if not x.startswith('--')], dry='--dry' in a)
    elif a[0]=='camp': camp(a[1])
    elif a[0]=='fbreal':
        rest=[x for x in a[1:] if not x.startswith('--')]
        fbreal(rest[0] if rest else None, dry='--dry' in a)
    elif a[0]=='commit': commit()
    else: sys.exit(__doc__)
