"""Read-only evidence helpers for the three-unit first post-freeze batch."""
import csv,gzip,hashlib,importlib.metadata as md,importlib.util,io,json,os,sys
from pathlib import Path
csv.field_size_limit(100000000)
sys.dont_write_bytecode=True
ORDER=['P01','CB01','LG01']
RECEIPT_SHA='a51f2f7dbbc991ffec127460312d847bf480c4b71581756c37fe52b3929e6ac7'
class SharedFailure(ValueError):pass
def need(ok,msg):
    if not ok:raise ValueError(msg)
def shared(ok,msg):
    if not ok:raise SharedFailure(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def jb(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False,default=lambda v:v.tolist() if hasattr(v,'tolist') else v.item() if hasattr(v,'item') else str(v)).encode()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def put(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(),'Refusing to overwrite existing output: '+str(p))
    p.write_bytes(json.dumps(x,indent=2,allow_nan=False,ensure_ascii=False,default=lambda v:v.tolist() if hasattr(v,'tolist') else v.item() if hasattr(v,'item') else str(v)).encode())
def checked(pin):
    p=Path(pin['Path']);need(p.is_file(),'Required exact file unavailable: '+str(p))
    b=p.read_bytes();need(digest(b)==pin['SHA256'],'Recorded identity mismatch: '+str(p)+'; expected '+pin['SHA256']+'; observed '+digest(b))
    return b
def obj(pin):
    b=checked(pin);return json.loads(gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b)
def refs(x):
    if isinstance(x,dict):
        if 'Path' in x and 'SHA256' in x:yield x
        else:
            for v in x.values():yield from refs(v)
    elif isinstance(x,list):
        for v in x:yield from refs(v)
def loadmodule(pin,name):
    checked(pin);spec=importlib.util.spec_from_file_location(name,pin['Path']);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def memberships(q):
    b=checked(q['Memberships']);b=gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
    rows=[json.loads(l) for l in b.splitlines() if l.strip()];rows=[r for r in rows if r.get('Membership_Group')==q['Membership_Group']]
    roots=[r['Parent_IDs'] for r in rows if r.get('Layer') in ['INNER','FINAL_CALIBRATION'] and r.get('Parent_IDs')]
    held=[r['Source_Held_Out_IDs'] for r in rows if 'Source_Held_Out_IDs' in r]
    shared(bool(roots) and bool(held),'Exact source-training/held-out membership evidence missing')
    shared(all(a==roots[0] for a in roots) and all(a==held[0] for a in held),'Conflicting membership order')
    a,b=list(roots[0]),list(held[0]);shared(len(a)==len(set(a)) and len(b)==len(set(b)) and not set(a)&set(b),'Duplicated/overlapping source memberships')
    return a,b
def selected_request(q):
    keys=['Unit_ID','Kind','Procedure_ID','Configuration','Direction','Fit_Scope','Repetition','Fold','Source_Domain','External_Domain','Source_Target','External_Target','Membership_Group','Memberships','Environment','Feature_Code','Rank_Code','Runtime_Code','Runtime_Module_Name','Feature_Module_Name','Routing_Code','Policy','Final_Context','Fitting_Receipt','Marital_Map','External','External_Eligible','Heldout','Targets']
    r={k:q[k] for k in keys if k in q};r['Inputs']={k:q['Inputs'][k] for k in ['IBM_STRICT','HR_STRICT','FEATURE_REGISTER']}
    name='FINAL_CALIBRATED' if q['Kind']=='LR' else 'CALIBRATED_WITH_FINAL_BASE';r['Component']=q['Components'][name];return r
def file_pin(p):return {'Path':str(p),'SHA256':sha(p),'Bytes':Path(p).stat().st_size}
def integrity(run):
    run=Path(run);binding=read(run/'reports/Input_Binding.json');shared(binding['Status']=='PASS','Shared input binding is not PASS')
    for p in binding['Required_Pins']:
        try:checked(p)
        except Exception as e:raise SharedFailure(str(e)) from e
    for r in read(run/'code/Execution_Source_Hashes.json')['Files']:shared(sha(run/'code'/r['File'])==r['SHA256'],'Batch code changed: '+r['File'])
    for r in binding['Frozen_Snapshot_Files']:shared(sha(run/'frozen_snapshot'/r['File'])==r['SHA256'],'Frozen snapshot changed: '+r['File'])
    return binding
def fit_guard(frame,event,arg):
    if event=='call' and frame.f_code.co_name in {'fit','fit_transform','partial_fit','train','grid_search','randomized_search','_fit_and_score','_fit_calibrator'}:
        raise RuntimeError('FITTING_PROHIBITED: '+frame.f_code.co_name+' at '+frame.f_code.co_filename)
    return fit_guard
