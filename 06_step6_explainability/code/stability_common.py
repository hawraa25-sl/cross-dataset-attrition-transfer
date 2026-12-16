"""Read-only evidence helpers; immutable versioned stability outputs."""
from pathlib import Path
from datetime import datetime,timezone
import csv,gzip,hashlib,importlib.metadata as md,io,json,os,sys,uuid
csv.field_size_limit(100000000)
PROCEDURES=['P01','P02','P03','P04','CB01','CB03','CB04','LG01','LG04']
FREEZE_SHA='a51f2f7dbbc991ffec127460312d847bf480c4b71581756c37fe52b3929e6ac7'
FINAL_RUN='S6_FINAL_FULL_SOURCE_20261205T132624552933Z_3012b8e3'
FINAL_REPORT='TP_REPAIR_COVERAGE_20261205T134911248442Z_d15775a0'
OVERALL_SHA='669dbc4d8b64fab96c36280703f979a5349d4e9707ba7375ae016e749bcb0eb4'
FULL_SHA='6b644c76342206096eaebc59bd522e7cafa3757f529ab63789522e7902e6ea4e'
_CACHE={}
def need(ok,reason):
    if not ok:raise ValueError(reason)
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def jb(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False,default=lambda x:x.tolist() if hasattr(x,'tolist') else x.item() if hasattr(x,'item') else str(x)).encode()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def put(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);need(not p.exists(),'Refusing to overwrite '+str(p));p.write_bytes(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False,default=lambda x:x.tolist() if hasattr(x,'tolist') else x.item() if hasattr(x,'item') else str(x)).encode())
def pin(p):p=Path(p);return {'Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size}
def checked(ref):
    p=Path(ref['Path']);need(p.is_file(),'Required exact file unavailable: '+str(p));raw=p.read_bytes();need(digest(raw)==ref['SHA256'],'Recorded identity mismatch: '+str(p));return raw
def check_file(ref):
    p=Path(ref['Path']);need(p.is_file(),'Required exact file unavailable: '+str(p));sig=(p.stat().st_size,p.stat().st_mtime_ns);key=(str(p),ref['SHA256'])
    if _CACHE.get(key)!=sig:need(sha(p)==ref['SHA256'],'Recorded identity mismatch: '+str(p));_CACHE[key]=sig
    return p
def obj(ref):
    raw=checked(ref);return json.loads(gzip.decompress(raw) if raw[:2]==b'\x1f\x8b' else raw)
def refs(v):
    if isinstance(v,dict):
        if 'Path' in v and 'SHA256' in v:yield v
        else:
            for x in v.values():yield from refs(x)
    elif isinstance(v,list):
        for x in v:yield from refs(x)
def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def table(p,rows,fields=None):
    import pandas as pd
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);need(not p.exists(),'Refusing to overwrite '+str(p));pd.DataFrame(rows,columns=fields).to_csv(p,index=False,float_format='%.17g',na_rep='')
def integrity(run):
    run=Path(run);b=read(run/'reports/Input_Binding.json');need(b['Status']=='PASS','Input binding not PASS')
    for ref in b['Required_Pins']:check_file(ref)
    for rec in read(run/'code/Execution_Source_Hashes.json')['Files']:check_file({'Path':str(run/'code'/rec['File']),'SHA256':rec['SHA256']})
    for rec in b['Frozen_Snapshot_Files']:check_file({'Path':str(run/'frozen_snapshot'/rec['File']),'SHA256':rec['SHA256']})
    return b
def pass_checks(v):
    if isinstance(v,dict):
        if 'Status' in v:need(v['Status']=='PASS','Saved substantive check not PASS: '+str(v))
        for x in v.values():pass_checks(x)
    elif isinstance(v,list):
        for x in v:pass_checks(x)
