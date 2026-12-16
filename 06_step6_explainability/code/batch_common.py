"""Read-only evidence helpers for the three-unit first post-freeze batch."""
import csv,gzip,hashlib,importlib.metadata as md,importlib.util,io,json,os,sys
from pathlib import Path
csv.field_size_limit(100000000)
sys.dont_write_bytecode=True
BASE=['P01', 'P02', 'P03', 'P04', 'CB01', 'CB03', 'CB04', 'LG01', 'LG04']
VARIANTS=['CB01_RM', 'CB01_TP', 'LG01_RM', 'LG01_TP']
ORDER=BASE+VARIANTS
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
    roots=[r['Parent_IDs'] for r in rows if r.get('Layer') in ['INNER','FINAL_CALIBRATION'] and r.get('Parent_IDs')];held=[r['Source_Held_Out_IDs'] for r in rows if 'Source_Held_Out_IDs' in r]
    shared(bool(roots) and all(a==roots[0] for a in roots),'Missing/conflicting source-training memberships')
    shared(not held or all(a==held[0] for a in held),'Conflicting source-heldout memberships');a=list(roots[0]);b=list(held[0]) if held else []
    shared(len(a)==len(set(a)) and len(b)==len(set(b)) and not set(a)&set(b),'Duplicated/overlapping membership IDs')
    shared(q['Fit_Scope']=='FULL_SOURCE' and not b,'Expected FULL_SOURCE with no held-out fold');return a,b


def selected_request(q):
    keys=['Unit_ID','Kind','Procedure_ID','Configuration','Direction','Fit_Scope','Repetition','Fold','Source_Domain','External_Domain','Source_Target','External_Target','Membership_Group','Memberships','Environment','Feature_Code','Rank_Code','Runtime_Code','Runtime_Module_Name','Feature_Module_Name','Routing_Code','Policy','Final_Context','Fitting_Receipt','Marital_Map','External','External_Eligible','Heldout','Targets','Compensation','Sensitivity','Adapter_Code','P4','Audit','Tolerance_Implementation']
    r={k:q[k] for k in keys if k in q};r['Inputs']={k:q['Inputs'][k] for k in ['IBM_'+q['Configuration'],'HR_'+q['Configuration'],'FEATURE_REGISTER']}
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
_GUARD_POLICY=None
_REGISTERED_CALIBRATED_COMPONENTS={}
_GUARD_AUDIT={'Allowed_Class_Metadata_Calls':0,'Blocked_Fitting_Calls':[]}
FITTING_ENTRY_POINTS={'fit','fit_transform','fit_predict','fit_resample','partial_fit','train','grid_search','randomized_search','_fit','_train','_partial_fit','_fit_and_score','_fit_calibrator'}

def initialize_inference_guard():
    """Identify exact pinned-library functions before enabling the profiler."""
    import inspect
    from sklearn.preprocessing import LabelEncoder
    from sklearn.calibration import _CalibratedClassifier
    global _GUARD_POLICY
    need(md.version('scikit-learn')=='1.6.1','Guard reviewed for frozen sklearn1.6.1 only; no version relaxation')
    _GUARD_POLICY={'Label_Type':LabelEncoder,'Label_Fit_Code':LabelEncoder.fit.__code__,'Calibrated_Type':_CalibratedClassifier,'Calibrated_Predict_Code':_CalibratedClassifier.predict_proba.__code__,'Source_Identities':{name:{'Path':inspect.getsourcefile(fn),'SHA256':sha(inspect.getsourcefile(fn))} for name,fn in [('LabelEncoder.fit',LabelEncoder.fit),('_CalibratedClassifier.predict_proba',_CalibratedClassifier.predict_proba)]}}
    _REGISTERED_CALIBRATED_COMPONENTS.clear();_GUARD_AUDIT['Allowed_Class_Metadata_Calls']=0;_GUARD_AUDIT['Blocked_Fitting_Calls'].clear()

def _binary_class_metadata(value):
    import numpy as np
    a=np.asarray(value)
    return a.shape==(2,) and bool(np.array_equal(a,np.array([0,1])))

def register_verified_calibration(cal):
    """Called only after the exact loaded container/state/classes are verified."""
    from sklearn.calibration import CalibratedClassifierCV
    need(_GUARD_POLICY is not None,'Initialize the reviewed inference guard first')
    need(isinstance(cal,CalibratedClassifierCV) and cal.ensemble is False and cal.method=='sigmoid' and len(cal.calibrated_classifiers_)==1,'Unregistered calibration structure')
    cc=cal.calibrated_classifiers_[0]
    need(type(cc) is _GUARD_POLICY['Calibrated_Type'] and _binary_class_metadata(cal.classes_) and _binary_class_metadata(cc.classes) and _binary_class_metadata(cc.estimator.classes_),'Calibration class metadata differs')
    _REGISTERED_CALIBRATED_COMPONENTS[id(cc)]={'Component':cc,'Owner':cal,'Class_Metadata':cc.classes}

def _allow_inference_class_encoding(frame):
    p=_GUARD_POLICY
    if p is None or frame.f_code is not p['Label_Fit_Code'] or type(frame.f_locals.get('self')) is not p['Label_Type']:return False
    caller=frame.f_back
    if caller is None or caller.f_code is not p['Calibrated_Predict_Code']:return False
    cc=caller.f_locals.get('self');entry=_REGISTERED_CALIBRATED_COMPONENTS.get(id(cc))
    if entry is None or entry['Component'] is not cc or type(cc) is not p['Calibrated_Type']:return False
    metadata=entry['Class_Metadata']
    # Object identity is essential: allow only the already recorded class list,
    # never an employee outcome vector, another encoder or another caller.
    if frame.f_locals.get('y') is not metadata or cc.classes is not metadata:return False
    return _binary_class_metadata(metadata) and _binary_class_metadata(entry['Owner'].classes_) and _binary_class_metadata(cc.estimator.classes_)

def fit_guard(frame,event,arg):
    if event=='call' and frame.f_code.co_name in FITTING_ENTRY_POINTS:
        if _allow_inference_class_encoding(frame):
            _GUARD_AUDIT['Allowed_Class_Metadata_Calls']+=1
            return fit_guard
        _GUARD_AUDIT['Blocked_Fitting_Calls'].append({'Function':frame.f_code.co_name,'File':frame.f_code.co_filename,'Line':frame.f_code.co_firstlineno})
        raise RuntimeError('FITTING_PROHIBITED: '+frame.f_code.co_name+' at '+frame.f_code.co_filename)
    return fit_guard

def guard_audit():
    return {'Policy':'GUARD_V2_EXACT_CALIBRATED_INFERENCE_CLASS_METADATA_ONLY','Allowed_Operation':'Exact sklearn1.6.1 LabelEncoder.fit, called directly by _CalibratedClassifier.predict_proba on the identical saved class-metadata object [0,1] of a registered verified loaded procedure','Standalone_LabelEncoder_Fitting_Allowed':False,'Predictive_Or_Preprocessing_Or_Calibration_Training_Allowed':False,'Allowed_Class_Metadata_Calls':_GUARD_AUDIT['Allowed_Class_Metadata_Calls'],'Blocked_Fitting_Calls':list(_GUARD_AUDIT['Blocked_Fitting_Calls']),'Reviewed_Library_Sources':_GUARD_POLICY['Source_Identities'] if _GUARD_POLICY else {}}
