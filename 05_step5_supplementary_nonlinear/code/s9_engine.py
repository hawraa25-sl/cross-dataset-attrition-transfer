"""S9 saved-prediction comparisons only. Imports and execution never train predictive models."""
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from collections import Counter, defaultdict
import ast, csv, gzip, hashlib, importlib.util, io, json, os, sys, time, traceback, uuid, zipfile
import numpy as np
import pandas as pd
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
CHECKS=['S9_AUTHORITY','S9_ENVIRONMENT_CODE','S9_MATCHING_PREDICTIONS','S9_METRIC_RECONSTRUCTION','S9_ESTIMANDS','S9_BOOTSTRAP','S9_REPORTS','S9_PRESERVATION','S9_PACKAGES']
PROB=['AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope']
CLASS=['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate']
COUNTS=['TP','TN','FP','FN']
S8_CHECKS={'S8_AUTHORITY','S8_ENVIRONMENT_CODE','S8_MATRIX_MEMBERSHIPS','S8_INHERITED','S8_INTEGRATION','S8_UNIT_EXECUTION_COVERAGE','S8_OBSERVED_HELD_OUT_COVERAGE','S8_REGISTERED_SCOPE_ONLY','S8_REQUIRED_ARTIFACT_HASHES','S8_PACKAGES'}
LIMITATIONS=['Conditional employee-bootstrap uncertainty fixes the saved fitted procedures; it excludes retraining, selection and dataset-provenance uncertainty.','Fifteen source refits overlap: SD and range describe variation, not an independent-model confidence interval.','Full-source external results and mean-per-refit results are different estimands; no pooled repeated employees or probability ensemble.','Source inner AP and threshold-optimization OOF scores are not independent internal validation.','Comparisons involve family-specific preprocessing and possibly selected weighting, not an isolated nonlinearity effect.','LR raw probabilities use a separate saved raw estimator; nonlinear raw probabilities use the calibrated procedure base. Raw streams have no newly selected cutoff.','AP degradation also reflects prevalence and outcome-definition differences; differences do not identify causal feature effects.','Original Step5 sex/gender/age scope, HR supplementary counts-only decision and 74 unavailable Phase11 intervals remain unchanged.','G1/G2/G3 activation belongs to S10. S9 saves inputs only; S10 and fairness execution NOT RUN.']
def need(ok,why):
 if not ok: raise ValueError(why)
def jb(x): return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def digest(x): return sha(jb(x))
def pin(path):
 path=Path(path); h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''): h.update(b)
 return {'Path':str(path),'SHA256':h.hexdigest(),'Bytes':path.stat().st_size}
def slim(p): return {k:p[k] for k in ['Path','SHA256']}
def immutable(path,b):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists(): need(path.read_bytes()==b,'Existing immutable artifact differs: '+str(path));return pin(path)
 tmp=path.with_name('.tmp_'+uuid.uuid4().hex)
 with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(tmp.read_bytes()==b,'Temporary readback failure');os.replace(tmp,path);return pin(path)
def save(path,o): return immutable(path,jb(o))
def rows(blob):return list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
def csvbytes(rr):
 rr=list(rr);fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
def table(path,rr):return immutable(path,csvbytes([{'Analysis_Label':LABEL,**r} for r in rr]))
def load_module(path,name):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def close_value(a,b,why,atol=1e-10,rtol=1e-10):
 if b in ['', 'N/A','None','nan']:b=None
 if a is None or b is None:need(a is None and b is None,'Undefined-state mismatch '+why)
 else:need(np.isfinite(float(a)) and np.isfinite(float(b)) and np.isclose(float(a),float(b),atol=atol,rtol=rtol),'Metric/value mismatch '+why+': '+str(a)+' vs '+str(b))
def safe_member(name):
 p=PurePosixPath(name);return bool(name) and '\\' not in name and not p.is_absolute() and '..' not in p.parts and ':' not in name

def verify_archive(archive,hashes,hash_list_pin,required):
 with zipfile.ZipFile(archive) as z:
  names=z.namelist();expected={r['Member_Path'] for r in hashes}|{'S9_Payload_SHA256.json'}
  need(len(names)==len(set(names)) and set(names)==expected and all(safe_member(n) for n in names) and z.testzip() is None,'S9 archive member/path/CRC failure')
  need(set(required.values())<=set(names),'S9 archive required-role coverage failure')
  for r in hashes:
   b=z.read(r['Member_Path']);need(sha(b)==r['SHA256'] and len(b)==int(r['Bytes']),'S9 archive member hash failure '+r['Member_Path'])
  need(sha(z.read('S9_Payload_SHA256.json'))==hash_list_pin['SHA256'],'Hash-list archived bytes differ')
 return {'Status':'PASS','Members':len(names),'Required_Roles':len(required)}

def metric_reason(m,k):
 return m.get('Undefined_Metric_Reasons',{}).get(k,m.get('Calibration_Diagnostic_Reason','') if k.startswith('Calibration_') else 'Metric-specific undefined denominator')

class S9:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.run=cfg['Run_ID'];need(self.run.startswith('S9_') and '/' not in self.run and '\\' not in self.run,'Unsafe S9 run')
  self.out=self.root/'09_verification'/self.run;self.ev=self.root/'06_evaluation'/self.run;self.rep=self.root/'10_reports'/self.run
  self.refs={};self.memo={};self.blobs={};self.datasets={};self.unitrows=[];self.matchrows=[];self.reconstruction=[];self.reliability=[];self.private=set();self.checks={}
  for d in [self.out,self.ev,self.rep]:d.mkdir(parents=True,exist_ok=True)
  self.config_pin=immutable(self.out/'S9_Configuration.json',jb(cfg));self.dependencies=Path(cfg['Code']['s9_metrics.py']['Path']).parent
  pointer=self.out/'Current_Checks.json'
  if pointer.is_file():
   pointers=json.loads(pointer.read_bytes())
   for c,p in pointers.items():
    raw=Path(p['Path']).read_bytes();need(sha(raw)==p['SHA256'],'Current check identity differs');self.checks[c]={**json.loads(raw),'Evidence':p}
  else:
   for c in CHECKS:
    p=self.out/'checks'/(c+'.json')
    if p.is_file():self.checks[c]={**json.loads(p.read_bytes()),'Evidence':pin(p)}
 def get(self,p,role=None):
  need(isinstance(p,dict) and {'Path','SHA256'}<=set(p),'Malformed recorded pin '+str(role));key=(p['Path'],p['SHA256'])
  if key not in self.memo:
   path=Path(p['Path']);need(path.is_file(),'Missing exact file '+p['Path']);b=path.read_bytes();need(sha(b)==p['SHA256'],'SHA256 mismatch '+p['Path']);self.memo[key]=slim(p);self.blobs[key]=b
  if role:self.refs[role]=slim(p)
  return self.blobs[key]
 def obj(self,p,role=None):return json.loads(self.get(p,role))
 def checks_pass(self,rr,expected=None):
  need(rr and all(r['Status']=='PASS' for r in rr),'Required completed checks are not all PASS')
  if expected:need({r['Check_ID'] for r in rr}==set(expected),'Mandatory-check role coverage differs')
  for r in rr:
   if r.get('Evidence_Path') and r.get('Evidence_SHA256'):
    p={'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']};q=self.obj(p,'CHECK_'+digest(p)[:16]);need(q.get('Status')=='PASS','Supporting check record is not PASS')
 def record(self,cid,status,observed=None,reason=''):
  r={'Analysis_Label':LABEL,'Check_ID':cid,'Status':status,'Observed':observed or {},'Failure_Reason':reason,'Configuration':self.config_pin,'Code':self.cfg['Code']}
  p=self.out/'checks'/(cid+'.json')
  if p.exists() and json.loads(p.read_bytes())!=r:p=self.out/'checks'/(cid+'_attempt_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
  q=save(p,r);self.checks[cid]={**r,'Evidence':q}
  # Every observed check record is immutable; this convenience pointer alone is refreshed.
  pointers={k:v['Evidence'] for k,v in self.checks.items() if 'Evidence' in v};raw=jb(pointers);pointer=self.out/'Current_Checks.json';tmp=pointer.with_name('.pointer_'+uuid.uuid4().hex)
  tmp.write_bytes(raw);need(tmp.read_bytes()==raw,'Check pointer readback failed');os.replace(tmp,pointer)
  print(cid,status,reason,flush=True);return q
 def stage(self,cid,fn):
  try:r=fn();self.record(cid,'PASS',r);return True
  except Exception as e:self.record(cid,'FAIL',{'Traceback':traceback.format_exc()},str(e));return False
 def check_evidence(self,cid):
  need(cid in self.checks and self.checks[cid]['Status']=='PASS','Required check not PASS: '+cid)
  p=self.checks[cid].get('Evidence',pin(self.out/'checks'/(cid+'.json')));r=self.obj(p);need(r['Status']=='PASS' and r['Configuration']==self.config_pin,'Saved check/config identity differs '+cid);return p
 def authority(self):
  self.s8=self.obj(self.cfg['S8_Completion'],'S8_COMPLETION');s=self.s8
  need(s['S8_Complete'] is True and not s['Blockers'] and s['Counts']=={'BLOCKED':0,'COMPLETE_INHERITED':2,'COMPLETE_NEW':126},'S8 completion/counts differ')
  self.checks_pass(s['Mandatory_Checks'],S8_CHECKS);self.checks_pass(rows(self.get(s['Final_Verification_Report'],'S8_FINAL_REPORT')))
  self.get(s['Progress_Successor'],'S8_PROGRESS');self.get(s['Payload_Hash_List'],'S8_PAYLOAD_HASH_LIST')
  d=self.obj(self.cfg['S8_Delivery'],'S8_DELIVERY');need(d['S8_Complete'] is True and slim(d['Completion_Receipt'])==slim(self.cfg['S8_Completion']) and slim(d['Review_ZIP'])==slim(s['Review_ZIP']) and d['Archive_Readback']=='PASS','S8 external delivery mismatch')
  archive=self.get(s['Review_ZIP'],'S8_REVIEW_ARCHIVE')
  with zipfile.ZipFile(io.BytesIO(archive)) as z:
   names=z.namelist();need(len(names)==len(set(names)) and all(safe_member(n) for n in names) and z.testzip() is None,'Unsafe/corrupt S8 ZIP')
   h=json.loads(z.read('S8_Payload_SHA256.json'));need(sha(z.read('S8_Payload_SHA256.json'))==s['Payload_Hash_List']['SHA256'],'S8 payload list identity mismatch')
   need(set(names)=={r['Member_Path'] for r in h['Members']}|{'S8_Payload_SHA256.json'},'S8 package member coverage mismatch')
   for r in h['Members']:need(sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==int(r['Bytes']),'S8 member mismatch '+r['Member_Path'])
   self.status_rows=rows(z.read('S8_Unit_Status.csv'));need(len(self.status_rows)==128 and len({r['Unit_ID'] for r in self.status_rows})==128,'S8 status roles differ')
   self.matrix=rows(z.read('S8_Execution_Matrix.csv'));self.pre=json.loads(z.read('S8_Preexecution_Release.json'))
  self.unitcoverage=[]
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   rr=[r for r in self.matrix if r['Procedure_ID']==proc];outer=[r for r in rr if r['Fit_Scope']=='OUTER_SOURCE_REFIT'];full=[r for r in rr if r['Fit_Scope']=='FULL_SOURCE'];need(len(rr)==16 and len(full)==1 and len(outer)==15 and {(int(r['Repetition']),int(r['Outer_Fold'])) for r in outer}=={(r,f) for r in [1,2,3] for f in [1,2,3,4,5]},'Observed procedure3x5/full matrix differs '+proc)
   need(all(r['Activation_Rule']=='ALWAYS' and r['Compensation']=='SOURCE_RANK' and r['LR_Primary_Parent_ID']=='P'+proc[-2:] and r['Unit_ID']==(proc+'_FULL' if r['Fit_Scope']=='FULL_SOURCE' else proc+'_R'+r['Repetition']+'_F'+r['Outer_Fold']) for r in rr),'Registered base-only procedure identity differs')
   self.unitcoverage.append({'Procedure_ID':proc,'Family':rr[0]['Family'],'Direction':rr[0]['Direction'],'Configuration':rr[0]['Configuration'],'Compensation':'SOURCE_RANK','Outer_Complete':len(outer),'Full_Complete':len(full)})
  need(len({r['Unit_ID'] for r in self.matrix})==128,'Duplicate/missing exact unit IDs')
  self.binding=s['Original_S8_Binding'];need(self.pre['Base_Binding']==self.binding and self.pre['Status']=='PASS','S8 preparation binding differs')
  self.get(s['Preparation'],'S8_PREPARATION');self.get(self.pre['Matrix'],'S8_MATRIX');self.spec=self.obj(self.binding['Spec'],'S5_FROZEN_EXECUTION_SPEC');need(self.binding['Plan']==self.spec['Frozen_Plan_Composite'],'S8/frozen supplementary plan binding differs')
  need(self.spec['Status']=='FROZEN_IMPLEMENTATION_S6_NOT_RUN','Unexpected issued S5 specification status');self.get(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'SUPPLEMENTARY_PLAN')
  for k,p in self.spec['Register_Successors'].items():self.get(p,'FROZEN_REGISTER_'+k)
  decisions=self.spec['Frozen_Plan_Composite']['Scientific_Decisions']
  if isinstance(decisions,dict) and {'Path','SHA256'}<=set(decisions):self.get(decisions,'S2_ACCEPTED_DECISIONS')
  if 'Current_Implementation_Clarification' in self.spec['Frozen_Plan_Composite']:self.get(self.spec['Frozen_Plan_Composite']['Current_Implementation_Clarification'],'S5_IMPLEMENTATION_CLARIFICATION')
  # Read the frozen phase allocation itself. S9 cannot retrospectively assign trigger activation.
  import xml.etree.ElementTree as ET
  with zipfile.ZipFile(io.BytesIO(self.get(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged']))) as dz:
   ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};root=ET.fromstring(dz.read('word/document.xml'));pars=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in root.findall('.//w:p',ns)]
  hits=[i for i,t in enumerate(pars) if t.strip()=='S10 Conditional scope'];need(len(hits)==1 and 'G1/G2/G3' in pars[hits[0]+1],'Frozen S9/S10 allocation cannot be established; stop before calculations')
  save(self.out/'S9_S10_Scope_Allocation.json',{'Analysis_Label':LABEL,'Plan':self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'Exact_Paragraphs':pars[hits[0]-2:hits[0]+2],'S9':'Matched comparison and paired uncertainty; save trigger quantities only','S10':'Trigger assessment and authorized conditional execution NOT RUN'})
  for k,p in self.binding['Code'].items():self.get(p,'S8_EXECUTED_CODE_'+k)
  cfg=self.obj(self.binding['Configuration'],'S8_EXECUTED_CONFIGURATION');self.frozenmetrics=self.obj(self.binding['S6'],'S6_RELEASE');need(self.frozenmetrics['S6_Complete'] and self.frozenmetrics['Pretraining_Release']=='PASS' and not self.frozenmetrics['Blockers'],'S6 release incomplete')
  implementation=self.obj(cfg['S6_Implementation'],'S6_IMPLEMENTATION');need(implementation['Compatibility_Result']=='PASS' and slim(implementation['S5_Frozen_Specification'])==slim(self.binding['Spec']),'S6/S5 frozen implementation linkage differs')
  for key in ['Frozen_S5_Receipt','Implementation_Binding']:
   if key in self.frozenmetrics:self.get(self.frozenmetrics[key],'S6_'+key)
  self.get(self.spec['S5_Environment'],'FROZEN_S5_ENVIRONMENT')
  self.metric_pin=cfg['Metric_Implementation'];need(self.metric_pin['SHA256']=='2d3b77ecb73e26e8dfb6724e2a21207bbe061520daa0f3012b4ce8979460b956','Registered Step5 metric code changed')
  b=self.get(self.metric_pin,'FROZEN_STEP5_METRICS');p=immutable(self.out/'code'/'registered_step5_metrics.py',b);self.M=load_module(p['Path'],'s9_registered_step5_metrics')
  self.K=load_module(self.cfg['Code']['s9_metrics.py']['Path'],'s9_exact_metrics')
  self.s7=self.obj(self.binding['S7'],'S7_COMPLETION');need(self.s7['S7_Complete'] and not self.s7['Blockers'],'S7 prototypes incomplete');self.checks_pass(rows(self.get(self.s7['Final_Verification_Report'],'S7_REPORT')))
  self.bindrows=rows(self.get(self.cfg['S3_Bindings'],'S3_BINDINGS'));self.roles={r['Logical_Role']:{'Path':r['Resolved_Current_Path'],'SHA256':r['Observed_SHA256']} for r in self.bindrows if r['Status']=='PASS'}
  self.cross=rows(self.get(self.cfg['S3_LR_Crosswalk'],'S3_LR_CROSSWALK'));self.cross={r['Supplementary_Unit_ID']:r for r in self.cross if r['Status']=='PASS'};need(set(self.cross)=={u['Unit_ID'] for u in self.matrix},'S3/S8 base unit crosswalk differs')
  self.U=load_module(immutable(self.out/'code'/'released_uncertainty.py',self.get(self.roles['UNCERTAINTY_IMPLEMENTATION'],'FROZEN_UNCERTAINTY'))['Path'],'s9_released_uncertainty')
  need((self.U.SEED,self.U.DRAWS,self.U.MIN_VALID)==(542,2000,1900),'Frozen bootstrap constants differ')
  for p in self.cfg['Code'].values():self.get(p,'S9_CODE_'+Path(p['Path']).name)
  self.inputs=self.binding['Inputs'];self.targetrows=rows(self.get(self.inputs['TARGET_REGISTER'],'TARGET_REGISTER'));self.groups=defaultdict(list)
  for line in gzip.decompress(self.get(self.binding['Memberships'],'FROZEN_MEMBERSHIPS')).splitlines():r=json.loads(line);self.groups[r['Membership_Group']].append(r)
  self.index={r['Fit_ID']:r for r in rows(self.get(self.inputs['REGISTERED_FIT_INDEX'],'FROZEN_FIT_INDEX'))}
  self.data={};self.ys={};self.masterids={}
  for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:self.get(self.inputs[role],'ACTIVE_BOUND_'+role)
  for domain,co in [('IBM','IBM'),('HR','HR_Primary')]:
   f=pd.read_csv(io.BytesIO(self.get(self.inputs[domain+'_EXPANDED'],'ACTIVE_'+domain)),dtype=str,keep_default_na=False).set_index('Row_ID');need(f.index.is_unique,'Duplicate active Row_ID')
   t=next(t for t in self.targetrows if t['Cohort']==co);y=f[t['Target']];y=y[y.ne('')].map(lambda x:int(float(x)));need(set(y)<= {0,1} and len(y)==int(t['Eligible_N']) and int(y.sum())==int(t['Positive_N']),'Target cohort counts differ '+domain)
   need(digest(sorted(y.index))==t['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(v)) for i,v in y.items()))==t['Target_ID_Label_SHA256'],'Target identities differ '+domain)
   self.ys[domain]=y.to_dict();self.masterids[domain]=list(f.index);self.data[domain]=f
  self.frames=self.obj(self.roles['SAVED_EMPLOYEE_FRAMES'],'EMPLOYEE_FRAMES');self.drawpin=self.roles['SAVED_BOOTSTRAP_INDICES'];ix=self.get(self.drawpin,'SAVED_DRAW_INDICES')
  with np.load(io.BytesIO(ix),allow_pickle=False) as a:self.draws={d:a[d].copy() for d in ['IBM','HR']}
  planned=self.U.draw_plan(self.frames)
  for d in ['IBM','HR']:
   need(self.frames[d]==sorted(self.ys[d]) and np.array_equal(self.draws[d],planned['Indices'][d]),'Saved eligible frames/domain draw identities differ '+d)
  self.drawmeta={'Seed':542,'Draws':2000,'Minimum_Valid':1900,'RNG':planned['RNG'],'Sampling':planned['Sampling'],'Frames':self.roles['SAVED_EMPLOYEE_FRAMES'],'Indices':self.drawpin,'Quantiles':[.025,.975],'Quantile_Method':'linear','Invalid_Draws':'Retained, no redraw','Sampling_Unit':'Employee, same multiplicities across matched refits and procedures'}
  save(self.out/'Bootstrap_Configuration.json',{'Analysis_Label':LABEL,**self.drawmeta})
  return {'S8_Units':128,'Outer':120,'Full_Source':8,'Inherited':2,'S3_Matched_LR_Scopes':64,'S8_Archive_Readback':'PASS','S10_Trigger_Activation':'PENDING_S10','New_Fits':0,'Schema_Enum_Crosswalk':{'Nonlinear_STRICT':'LR_Strict','Nonlinear_EXPANDED':'LR_Expanded'},'Inherited_S7_Schema':'Original row fields plus exact S8 inherited-role receipt; no invented row columns'}
 def environment(self):
  import importlib.metadata as md,platform
  expect={'catboost':'1.2.8','lightgbm':'4.6.0','cloudpickle':'3.1.2','joblib':'1.6.0','numpy':'2.4.6','pandas':'2.2.3','scikit-learn':'1.6.1','scipy':'1.16.3','threadpoolctl':'3.7.0'}
  actual={k:md.version(k) for k in expect};need(actual==expect and platform.python_version()=='3.13.18','Registered environment mismatch; use setup cell, no substitutions')
  import importlib,threadpoolctl
  imported={}
  for distribution,name in [('numpy','numpy'),('pandas','pandas'),('scipy','scipy'),('scikit-learn','sklearn'),('threadpoolctl','threadpoolctl')]:
   m=importlib.import_module(name);need(m.__version__==expect[distribution],'Actual imported version differs '+distribution);imported[distribution]={'Version':m.__version__,'Module':pin(m.__file__)}
  pools=threadpoolctl.threadpool_info();need(all(p['num_threads']==1 for p in pools),'Evaluation native thread count differs from registered one-thread execution')
  return {'Python':platform.python_version(),'Packages':actual,'Actual_Imported_Evaluation_Modules':imported,'Native_Thread_Pools':pools,'CatBoost_And_LightGBM_Imported':False,'Code':self.cfg['Code'],'Configuration':self.config_pin,'Execution':'Fresh interpreter; one BLAS thread'}
 def scope(self,u):
  lr=self.cross[u['Unit_ID']]['LR_Fit_ID'];idx=self.index[lr];g=self.groups[idx['Membership_Group']];root=list(sorted([r for r in g if r['Layer']=='INNER'],key=lambda r:r['Fold_Zero_Based'])[0]['Parent_IDs']);held=list(g[0]['Source_Held_Out_IDs']);domain=u['Source_Domain']
  need(len(root)==len(set(root)) and not set(root)&set(held) and set(root)|set(held)==set(self.ys[domain]),'Source root/heldout scope differs '+lr)
  need(digest(root)==idx['Source_Train_Order_SHA256'] and digest(held)==idx['Source_Held_Out_Order_SHA256'],'Registered ordered membership hashes differ '+lr)
  need((not held)==(u['Fit_Scope']=='FULL_SOURCE'),'Full-source versus outer membership mismatch')
  return lr,root,held
 def meta(self,u):
  return {k:u[k] for k in ['Procedure_ID','Family','Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']}|{'Unit_ID':u['Unit_ID'],'Repetition':u['Repetition'] or 'NOT_APPLICABLE','Outer_Fold':u['Outer_Fold'] or 'NOT_APPLICABLE','Fairness_Branch':'AWARE'}
 def putdataset(self,u,procedure,pop,stream,domain,ids,yy,pp,cut,support,weight):
  need(len(ids)==len(set(ids))==len(yy)==len(pp),'Prediction grain/length mismatch '+procedure)
  need(set(ids)<=(set(self.ys[domain])) and [int(v) for v in yy]==[self.ys[domain][i] for i in ids],'Employee/outcome identity differs '+procedure)
  need(np.isfinite(pp).all() and np.all((np.asarray(pp)>=0)&(np.asarray(pp)<=1)),'Nonfinite/out-of-range probabilities')
  if pop=='EXTERNAL':need(set(ids)==set(self.ys[domain]),'Incomplete external eligible population')
  key='|'.join([procedure,u['Unit_ID'].split('_',1)[1],pop,stream]);record={'Key':key,'Meta':self.meta(u),'Procedure':procedure,'Population':pop,'Stream':stream,'Domain':domain,'IDs':ids,'Y':[int(v) for v in yy],'P':[float(v) for v in pp],'Cutoff':float(cut),'Selected_Weighting':weight,'Evidence':support}
  if key in self.datasets:need(self.datasets[key]==record,'Conflicting saved dataset '+key)
  else:self.datasets[key]=record
  return key
 def validate_saved_metric(self,m,saved,key):
  for k in PROB+(CLASS+COUNTS if 'MCC' in m else []):
   if k in saved:
    close_value(m.get(k),saved[k],key+'/'+k);self.reconstruction.append({'Dataset':key,'Metric':k,'Observed':m.get(k),'Saved':saved[k],'Status':'PASS','ATOL':1e-10,'RTOL':1e-10})
  need(all(k in saved for k in PROB),'Saved probability metric coverage incomplete '+key)
  if 'MCC' in m:need(all(k in saved for k in CLASS),'Saved classification metric coverage incomplete '+key)
 def normalized_nonlinear(self,u,completionpin):
  uid=u['Unit_ID'];r=self.obj(completionpin,'S8_UNIT_'+uid);need(r['Status']=='PASS' and r['Base_Binding']==self.binding,'S8 current unit binding differs '+uid)
  for k in ['Unit_ID','Procedure_ID','Configuration','Source_Domain','Source_Target','External_Target','Compensation','Fit_Scope']:need(r['Unit'][k]==u[k],'Unit role mismatch '+uid+'/'+k)
  inherited=r['Origin']=='INHERITED_S7_VERIFIED'
  if inherited:
   need(uid in ['CB01_FULL','LG01_FULL'] and r['New_S8_Fits']==0,'Unexpected inherited unit');r=self.obj(r['Source_Receipt'],'S7_PROTOTYPE_'+uid)
   need(r['Status']=='PASS' and any(slim(p)==slim(self.refs['S7_PROTOTYPE_'+uid]) for p in self.s7['Prototype_Receipts'].values()),'S7 inherited receipt differs');self.checks_pass(r['Checks'])
   fp=r['Fitting_Receipt'];metrics_json=self.obj(r['Metrics'],'NL_SAVED_METRICS_'+uid);ep=r['Evaluation_Predictions'];master=r['Master_Predictions'];saved={('EXTERNAL',s):metrics_json['Results'][s] for s in ['RAW','CALIBRATED']}
  else:
   need(r['Origin']=='NEW_S8_EXECUTION','Unknown S8 execution origin');self.checks_pass(r['Checks'],['IDENTITY_ENVIRONMENT','FITTING_ISOLATION_SEEDS_STOPPING','LOCKED_PREDICTIONS_SCHEMA','COMPENSATION_CATEGORIES','CALIBRATION_THRESHOLD','LABEL_JOIN_ORDER','METRIC_RECONSTRUCTION','RELOAD','CHECKPOINTS_WARNINGS_WORKLOAD'])
   fp=r['Fitting_Receipt'];metrics_json=self.obj(r['Metric_JSON'],'NL_SAVED_METRICS_'+uid);ep=r['Evaluation_Predictions'];master=r['External_Predictions'];saved={tuple(k.split('|')):v for k,v in metrics_json['Results'].items()}
  fit=self.obj(fp,'NL_FITTING_RECEIPT_'+uid);need(fit['Unit']['Unit_ID']==uid,'Fit receipt identity differs')
  need(fit.get('External_Outcomes_Read',fit.get('HR_Outcomes_Read',False)) is False,'External labels exposed during saved fitting')
  lr,root,held=self.scope(u)
  if not inherited:
   need(fit['Binding']['Source_Train_Order_SHA256']==digest(root) and fit['Binding']['Held_Out_Order_SHA256']==digest(held),'NL actual source root differs from bound LR membership')
  else:
   need(u['Source_Domain']=='IBM' and not held,'Inherited full-source scope differs')
  threshold=self.obj(fit['Threshold'],'NL_THRESHOLD_'+uid);need(threshold['Source_OOF_Order_SHA256']==digest(root),'Actual source threshold parent differs from matched LR source membership');cut=float(threshold['Source_Selected_Threshold']);sel=self.obj(fit['Selection'],'NL_SELECTION_'+uid);candidate=sel['Selected'];need(candidate['Candidate_ID']==threshold['Selected_Candidate_ID'],'Selected candidate/cutoff mismatch')
  lock=self.obj(fit['Prediction_Lock'],'NL_PREDICTION_LOCK_'+uid);need(lock.get('External_Outcomes_Read',lock.get('HR_Outcomes_Read')) is False and float(lock['Source_Selected_Threshold'])==cut and slim(lock['Predictions'])==slim(master),'Locked external prediction provenance differs')
  dom='HR' if u['Source_Domain']=='IBM' else 'IBM';raw=rows(self.get(master,'NL_MASTER_'+uid));evaluated=rows(self.get(ep,'NL_EVALUATED_'+uid))
  if inherited:
   need({x['Population'] for x in evaluated}=={'EXTERNAL_HR_PRIMARY_ELIGIBLE'},'Unexpected inherited evaluation population');ev=evaluated
  else:
   need({x['Population'] for x in evaluated}==({'EXTERNAL','SOURCE_HELDOUT'} if held else {'EXTERNAL'}),'Unexpected/missing joined evaluation population')
   ev=[x for x in evaluated if x['Population']=='EXTERNAL']
  sources=[('EXTERNAL',dom,ev,ep,self.masterids[dom])];locked={'EXTERNAL':raw}
  for stream in ['RAW','CALIBRATED']:
   rr=[x for x in raw if x['Probability_Stream']==stream];need([x['Row_ID'] for x in rr]==self.masterids[dom],'NL master row order/coverage differs '+uid)
  if held:
   hp=fit['Source_Held_Out_Lock']['Predictions'];locked['SOURCE_HELDOUT']=rows(self.get(hp,'NL_HELDOUT_'+uid));sources.append(('SOURCE_HELDOUT',u['Source_Domain'],[x for x in evaluated if x['Population']=='SOURCE_HELDOUT'],ep,held))
  keys=[]
  for pop,domain,rr,p,order in sources:
   need(len(rr)==2*(len(self.ys[domain]) if pop=='EXTERNAL' else len(held)),'NL eligible prediction grain differs '+uid)
   for stream in ['RAW','CALIBRATED']:
    ss=[x for x in rr if x['Probability_Stream']==stream];ids=[x['Row_ID'] for x in ss];expected=[i for i in order if i in self.ys[domain]];need(ids==expected,'NL eligible employee order differs '+uid)
    yy=[self.ys[domain][i] for i in ids];pp=[float(x['Probability']) for x in ss]
    for x,y in zip(ss,yy):
     need(x['Unit_ID']==uid and x['Procedure_ID']==u['Procedure_ID'] and x['Configuration']==u['Configuration'] and x['Fit_Scope']==u['Fit_Scope'],'NL prediction identity differs')
     if inherited:
      need(x['Compensation']=='SOURCE_RANK' and x['Source_Target']==u['Source_Target'] and x['External_Target']==u['External_Target'],'Inherited S7 registered schema identity differs')
      # S7 has no row-level version/aware columns: its exact S8 inherited-role crosswalk,
      # original Unit and passed feature/isolation checks bind the principal aware role.
     else:
      need(x['Compensation_Representation']=='SOURCE_RANK' and x['Fairness_Branch']=='AWARE' and x['Source_Target_Version']==u['Source_Target'] and x['External_Target_Version']==u['External_Target'],'S8 prediction target/branch/representation differs')
     need(float(x['Threshold'])==cut and int(x['Predicted_Class'])==int(float(x['Probability'])>=cut),'NL saved cutoff/operator classification differs')
     if 'Outcome' in x:need(int(float(x['Outcome']))==y,'NL joined outcome differs')
    mm={x['Row_ID']:x for x in locked[pop] if x['Probability_Stream']==stream}
    need(all(float(x['Probability'])==float(mm[x['Row_ID']]['Probability']) for x in ss),'NL evaluated probabilities differ from exact locked population')
    support={'Completion':completionpin,'Fitting_Receipt':fp,'Prediction':p,'Master':master,'Threshold':fit['Threshold'],'Selection':fit['Selection'],'Saved_Metrics':r['Metrics'] if inherited else r['Metric_JSON'],'Source_Train_Order_SHA256':digest(root),'Source_Held_Out_Order_SHA256':digest(held)}
    key=self.putdataset(u,u['Procedure_ID'],pop,stream,domain,ids,yy,pp,cut,support,candidate['Weighting']);keys.append(key)
    m=self.K.metrics(yy,pp,cut if stream=='CALIBRATED' else None,self.M.diagnostic);self.validate_saved_metric(m,saved[(pop,stream)],key)
  return keys
 def normalized_lr(self,u):
  uid=u['Unit_ID'];entry=self.cross[uid];lr,root,held=self.scope(u);ev=json.loads(entry['Evidence']);procedure=u['LR_Primary_Parent_ID']
  need(lr==entry['LR_Fit_ID'] and procedure in ['P01','P02','P03','P04'],'Wrong LR parent')
  for k in ['Source_Selected_Procedure','Selected_Parameters','Threshold_Evidence','Calibration_Records','Execution_Configuration','Verification_Identity']:self.get(ev[k],'LR_'+k+'_'+lr)
  proc=self.obj(ev['Source_Selected_Procedure'])
  if 'Source_Root_IDs_SHA256' in proc:need(proc['Source_Root_IDs_SHA256']==digest(root) and proc['No_External_Outcomes_Used'] is True,'LR actual fitting root/isolation differs '+lr)
  master=rows(self.get(ev['External_Master'],'LR_MASTER_'+lr));eligible=rows(self.get(ev['External_Eligible'],'LR_ELIGIBLE_'+lr));metrics=rows(self.get(ev['Saved_Metrics'],'LR_SAVED_METRICS_'+lr));domain='HR' if u['Source_Domain']=='IBM' else 'IBM'
  need([r['External_Row_ID'] for r in master]==self.masterids[domain],'LR master order/coverage differs '+lr)
  sources=[('EXTERNAL',domain,eligible,ev['External_Eligible'],'External_Row_ID')]
  if held:sources.append(('SOURCE_HELDOUT',u['Source_Domain'],rows(self.get(ev['Source_Heldout'],'LR_HELDOUT_'+lr)),ev['Source_Heldout'],'Source_Row_ID'))
  keys=[]
  for pop,dom,rr,p,idcol in sources:
   ids=[r[idcol] for r in rr];expected=[i for i in (self.masterids[dom] if pop=='EXTERNAL' else held) if i in self.ys[dom]];need(ids==expected,'LR eligible order differs '+lr)
   cutset={float(r['Selected_Source_Threshold']) for r in rr};need(len(cutset)==1,'LR cutoff varies by employee');cut=cutset.pop();yy=[int(float(r['Observed_Target'])) for r in rr]
   for r in rr:
    need(r['Fit_Unit_ID']==lr and r['Procedure_ID']==procedure and r['Configuration']=={'STRICT':'Strict','EXPANDED':'Expanded'}[u['Configuration']] and r['Compensation_Representation']=='source_rank' and r['Prediction_Comparison']=='>=','LR prediction role/operator differs '+lr)
    co='IBM' if dom=='IBM' else 'HR_Primary';target=next(t for t in self.targetrows if t['Cohort']==co);need(r['Evaluation_Target_Version']==co+'::'+target['Target']+'::'+self.inputs['TARGET_REGISTER']['SHA256'],'LR target version differs '+lr)
    need(r['Fit_Scope']==u['Fit_Scope'] and int(r['Predicted_Class'])==int(float(r['Calibrated_Probability'])>=cut),'LR class/scope differs')
   if pop=='EXTERNAL':
    mm={r['External_Row_ID']:r for r in master}
    need(all(all(r[c]==mm[r[idcol]][c] for c in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Source_Threshold','Predicted_Class']) for r in rr),'LR outcome join changed locked probabilities')
   for stream,col in [('RAW','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
    pp=[float(r[col]) for r in rr];support={'S3_Crosswalk':self.cfg['S3_LR_Crosswalk'],'Prediction':p,'Master':ev['External_Master'],'Selected_Procedure':ev['Source_Selected_Procedure'],'Threshold':ev['Threshold_Evidence'],'Calibration':ev['Calibration_Records'],'Saved_Metrics':ev['Saved_Metrics'],'Source_Train_Order_SHA256':digest(root),'Source_Held_Out_Order_SHA256':digest(held),'Bound_LR_Fit_ID':lr}
    key='|'.join([procedure,uid.split('_',1)[1],pop,stream])
    if key not in self.datasets:
     key=self.putdataset(u,procedure,pop,stream,dom,ids,yy,pp,cut,support,'None');self.datasets[key]['Meta']['Family']='Logistic Regression';self.datasets[key]['Meta']['Procedure_ID']=procedure;self.datasets[key]['Meta']['Unit_ID']=lr
     metricrows=[r for r in metrics if r['Evaluation_Scope']==('EXTERNAL' if pop=='EXTERNAL' else 'SOURCE_OUTER_HELD_OUT') and r['Stream']==('CALIBRATED_PRINCIPAL' if stream=='CALIBRATED' else 'RAW_PROBABILITY_COMPARATOR')]
     need(len(metricrows)==1,'Missing/ambiguous saved LR metric row '+key);m=self.K.metrics(yy,pp,cut if stream=='CALIBRATED' else None,self.M.diagnostic);self.validate_saved_metric(m,metricrows[0],key)
    keys.append(key)
  return keys
 def verify_saved_inputs(self):
  matrix={u['Unit_ID']:u for u in self.matrix};need(len(matrix)==128,'Duplicate matrix IDs')
  for n,s in enumerate(self.status_rows,1):
   uid=s['Unit_ID'];u=matrix[uid];match=self.cross[uid];need(match['LR_Fit_ID']==u['LR_Primary_Parent_ID']+('' if u['Fit_Scope']=='FULL_SOURCE' else '_r'+u['Repetition']+'_f'+u['Outer_Fold']),'Registered LR scope/parent differs '+uid)
   for f in ['Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']:need(match[f]==u[f],'S3/S8 procedure mismatch '+uid+'/'+f)
   nkeys=self.normalized_nonlinear(u,json.loads(s['Completion']));lkeys=self.normalized_lr(u);need(len(nkeys)==len(lkeys),'NL/LR stream coverage differs')
   for a,b in zip(nkeys,lkeys):
    x,y=self.datasets[a],self.datasets[b];need(x['Domain']==y['Domain'] and x['IDs']==y['IDs'] and x['Y']==y['Y'],'Paired employee order/labels differ '+uid)
    for f in ['Source_Train_Order_SHA256','Source_Held_Out_Order_SHA256']:need(x['Evidence'][f]==y['Evidence'][f],'Paired actual membership differs')
    self.matchrows.append({**self.meta(u),'NL_Dataset':a,'LR_Dataset':b,'Population':x['Population'],'Stream':x['Stream'],'Employee_N':len(x['IDs']),'Positive_N':sum(x['Y']),'Eligible_ID_Set_SHA256':digest(sorted(x['IDs'])),'Actual_Train_Order_SHA256':x['Evidence']['Source_Train_Order_SHA256'],'Held_Out_Order_SHA256':x['Evidence']['Source_Held_Out_Order_SHA256'],'Status':'PASS','NL_Evidence':x['Evidence'],'LR_Evidence':y['Evidence']})
   print('Verified saved S9 unit',n,'/128',uid,flush=True)
  need(len(self.datasets)==744 and len(self.matchrows)==496,'Expected 192 scopes /744 stream-population datasets /496 matched records')
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04','P01','P02','P03','P04']:
   for rep in [1,2,3]:
    ds=[d for d in self.datasets.values() if d['Procedure']==proc and d['Population']=='SOURCE_HELDOUT' and d['Stream']=='CALIBRATED' and d['Meta']['Repetition']==str(rep)]
    need(len(ds)==5 and Counter(i for d in ds for i in d['IDs'])==Counter(self.frames[ds[0]['Domain']]),'Heldout once-per-repetition coverage differs '+proc)
  self.state={'Analysis_Label':LABEL,'Run_ID':self.run,'Configuration':self.config_pin,'Datasets':self.datasets,'Matches':self.matchrows,'References':self.refs,'Bootstrap':self.drawmeta}
  self.statepin=immutable(self.out/'private'/'S9_Normalized_Saved_Predictions.json.gz',gzip.compress(jb(self.state),mtime=0));self.private.add(self.statepin['Path']);save(self.out/'S9_Comparison_State_Binding.json',{'State':self.statepin,'Source_Identity':digest(self.refs),'Training_Allowed':False})
  table(self.ev/'S9_Employee_Membership_Matching_Audit.csv',self.matchrows);table(self.ev/'S9_Metric_Reconstruction.csv',self.reconstruction);table(self.ev/'S9_Comparison_Source_Bindings.csv',[{'Role':r,**p} for r,p in self.refs.items()])
  return {'Paired_Unit_Population_Streams':496,'NL_Units':128,'LR_Scopes':64,'Normalized_Datasets':744,'External_IBM_N':1470,'External_HR_Primary_N':279,'Probability_Streams':'Separate RAW/CALIBRATED','New_Fits':0}
 def prepare(self):
  if not self.stage('S9_AUTHORITY',self.authority):return False
  if not self.stage('S9_ENVIRONMENT_CODE',self.environment):return False
  if not self.stage('S9_MATCHING_PREDICTIONS',self.verify_saved_inputs):return False
  self.record('S9_METRIC_RECONSTRUCTION','PASS',{'Report':pin(self.ev/'S9_Metric_Reconstruction.csv'),'Comparisons':len(self.reconstruction),'Tolerance':{'ATOL':1e-10,'RTOL':1e-10},'Saved_Results_Modified':False})
  return self.stage('S9_ESTIMANDS',self.make_estimands)
 def restore(self):
  self.authority();self.environment();p=self.obj({'Path':str(self.out/'S9_Comparison_State_Binding.json'),'SHA256':pin(self.out/'S9_Comparison_State_Binding.json')['SHA256']})
  self.state=json.loads(gzip.decompress(self.get(p['State'])));need(self.state['Configuration']==self.config_pin,'Normalized state code/config changed');self.datasets=self.state['Datasets'];self.matchrows=self.state['Matches'];self.statepin=p['State']
  for role,p in self.state['References'].items():self.get(p,role)
  self.estimands=self.obj(pin(self.out/'S9_Estimand_Register.json'))['Estimands'];need(self.estimands,'No registered estimands');return True
 def calculate(self,d,ids=None):
  if ids is None:y=np.asarray(d['Y'],int);p=np.asarray(d['P'],float)
  else:
   index={i:k for k,i in enumerate(d['IDs'])};selected=[index[i] for i in ids if i in index]
   if not selected:return {'Undefined_Metric_Reasons':{k:'No drawn eligible heldout rows' for k in PROB+CLASS+['AP_skill']}}
   y=np.asarray(d['Y'],int)[selected];p=np.asarray(d['P'],float)[selected]
  m=self.K.metrics(y,p,d['Cutoff'] if d['Stream']=='CALIBRATED' else None,self.M.diagnostic);m['AP_skill']=m['AP']-m['Prevalence'];return m
 def make_estimands(self):
  self.estimands=[];panels=defaultdict(list)
  for k,d in self.datasets.items():panels[(d['Procedure'],d['Meta']['Fit_Scope'],d['Population'],d['Stream'])].append(k)
  def ordered(keys):return sorted(keys,key=lambda k:(0 if self.datasets[k]['Meta']['Fit_Scope']=='FULL_SOURCE' else int(self.datasets[k]['Meta']['Repetition']),0 if self.datasets[k]['Meta']['Fit_Scope']=='FULL_SOURCE' else int(self.datasets[k]['Meta']['Outer_Fold'])))
  panels={k:ordered(v) for k,v in panels.items()}
  def add(kind,a,b=None,c=None,d=None):
   for keys in [a,b,c,d]:
    if keys is not None:need(len(keys) in [1,15],'Estimand requires1 or15 matched scopes')
   base=self.datasets[a[0]];stream=base['Stream'];metrics=PROB+['AP_skill']+(CLASS if stream=='CALIBRATED' else [])
   for metric in metrics:
    identity={'Kind':kind,'A':a,'B':b,'C':c,'D':d,'Metric':metric};self.estimands.append({'Estimand_ID':'E_'+digest(identity)[:20],**identity,'Procedure_ID':base['Procedure'],'Fit_Scope':base['Meta']['Fit_Scope'],'Population':base['Population'],'Stream':stream,'Domain':base['Domain'],'Direction':base['Meta']['Direction'],'Configuration':base['Meta']['Configuration'],'Source_Target':base['Meta']['Source_Target'],'External_Target':base['Meta']['External_Target'],'Compensation':'SOURCE_RANK','Fairness_Branch':'AWARE','Refits':len(a),'Reference_Procedure':self.datasets[b[0]]['Procedure'] if b else ''})
  for key,a in panels.items():
   proc,scope,pop,stream=key;add('ESTIMATE',a)
   if proc.startswith(('CB','LG')):add('FAMILY_DIFFERENCE',a,panels[('P'+proc[-2:],scope,pop,stream)])
   if scope=='OUTER_SOURCE_REFIT' and pop=='EXTERNAL':add('TRANSFER_DEGRADATION',a,panels[(proc,scope,'SOURCE_HELDOUT',stream)])
   if stream=='CALIBRATED':
    # Calibration benefit is raw minus calibrated: positive means lower error after calibration.
    raw=panels[(proc,scope,pop,'RAW')]
    for metric in ['Brier','Log_Loss']:
     identity={'Kind':'RAW_MINUS_CALIBRATED','A':raw,'B':a,'C':None,'D':None,'Metric':metric};self.estimands.append({'Estimand_ID':'E_'+digest(identity)[:20],**identity,'Procedure_ID':proc,'Fit_Scope':scope,'Population':pop,'Stream':'RAW_MINUS_CALIBRATED_DIAGNOSTIC','Domain':self.datasets[a[0]]['Domain'],'Direction':self.datasets[a[0]]['Meta']['Direction'],'Configuration':self.datasets[a[0]]['Meta']['Configuration'],'Refits':len(a),'Reference_Procedure':proc})
  for family in ['CB','LG','P']:
   for strict,expanded in [('01','02'),('03','04')]:
    for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
     for pop in (['EXTERNAL'] if scope=='FULL_SOURCE' else ['EXTERNAL','SOURCE_HELDOUT']):
      for stream in ['RAW','CALIBRATED']:
       a=panels[(family+expanded,scope,pop,stream)];b=panels[(family+strict,scope,pop,stream)];add('EXPANDED_MINUS_STRICT',a,b)
       if family!='P':add('BLOCK_CONTRAST_DIFFERENCE_VS_LR',a,b,panels[('P'+expanded,scope,pop,stream)],panels[('P'+strict,scope,pop,stream)])
  for e in self.estimands:
   for left,right in [('A','B'),('C','D')]:
    if e[right] is None:continue
    for a,b in zip(e[left],e[right]):
     x,y=self.datasets[a],self.datasets[b]
     if e['Kind']!='TRANSFER_DEGRADATION':need(x['Domain']==y['Domain'] and x['IDs']==y['IDs'] and x['Y']==y['Y'],'Estimand pairing differs')
     need(x['Evidence']['Source_Train_Order_SHA256']==y['Evidence']['Source_Train_Order_SHA256'],'Estimand source memberships differ')
  need(len({e['Estimand_ID'] for e in self.estimands})==len(self.estimands),'Duplicate estimands');save(self.out/'S9_Estimand_Register.json',{'Analysis_Label':LABEL,'Estimands':self.estimands,'Per_Unit_Intervals':'Not an additional registered estimand; conditional intervals for full-source and mean15, paired contrasts, degradation and block contrasts. Per-unit values/variation remain separate.'})
  self.pointmetrics={k:self.calculate(d) for k,d in self.datasets.items()};self.points={e['Estimand_ID']:self.estimate(e,self.pointmetrics) for e in self.estimands}
  save(self.ev/'S9_Point_Estimands.json',{'Analysis_Label':LABEL,'Points':self.points});self.save_unit_metrics();return {'Registered_Estimands':len(self.estimands),'Bootstrap_Draws':'NOT RUN','Aggregation':'Each metric/paired difference within each fixed refit, then mean15; invalid if any component undefined','New_Fits':0}
 def estimate(self,e,metrics):
  components=[];reasons=[]
  for i,a in enumerate(e['A']):
   pairs=[(1,a)]+([(-1,e['B'][i])] if e['B'] else [])+([(-1,e['C'][i]),(1,e['D'][i])] if e['C'] else [])
   vals=[]
   for sign,key in pairs:
    v=metrics[key].get(e['Metric']);vals.append(None if v is None else sign*float(v))
    if v is None:reasons.append(key+': '+metric_reason(metrics[key],e['Metric']))
   components.append(None if any(v is None for v in vals) else sum(vals))
  return {'Value':None if reasons else float(np.mean(components)),'Reason':'; '.join(reasons),'Components':components}
 def save_unit_metrics(self):
  rr=[];rel=[]
  for key,d in self.datasets.items():
   m=self.pointmetrics[key];base={**d['Meta'],'Procedure_ID':d['Procedure'],'Dataset_Key':key,'Population':d['Population'],'Probability_Stream':d['Stream'],'Unique_Employee_N':len(d['IDs']),'Positive_N':sum(d['Y']),'Prevalence':m['Prevalence'],'Transferred_Threshold':d['Cutoff'] if d['Stream']=='CALIBRATED' else None,'Selected_Weighting':d['Selected_Weighting'],'Source_Evidence':d['Evidence'],'Zero_Positive_Predictions':m.get('Zero_Positive_Predictions'),'Constant_Classification':m.get('Constant_Classification'),'Cutoff_Comparison':'>=' if d['Stream']=='CALIBRATED' else 'NOT_APPLICABLE_RAW_DIAGNOSTIC'}
   for name in PROB+['AP_skill']+(CLASS+COUNTS if d['Stream']=='CALIBRATED' else []):rr.append({**base,'Metric':name,'Estimate':m.get(name),'Undefined_Reason':metric_reason(m,name) if m.get(name) is None else ''})
   for binrow in self.M.reliability(d['Y'],d['P']):rel.append({**base,**binrow})
  table(self.ev/'S9_Per_Unit_Metrics.csv',rr);table(self.ev/'S9_Full_Source_Headlines.csv',[r for r in rr if r['Fit_Scope']=='FULL_SOURCE']);table(self.ev/'S9_External_Confusion_Matrices.csv',[r for r in rr if r['Population']=='EXTERNAL' and r['Metric'] in COUNTS]);table(self.ev/'S9_Reliability_Bins.csv',rel)
  table(self.ev/'S9_Undefined_Point_Metrics.csv',[r for r in rr if r['Estimate'] is None]);return rr
 def bootstrap(self,max_new_chunks=None):
  self.restore()
  for c in CHECKS[:5]:self.check_evidence(c)
  ident=digest({'State':self.statepin,'Draws':self.drawpin,'Frames':self.roles['SAVED_EMPLOYEE_FRAMES'],'Estimands':self.estimands,'Code':self.cfg['Code'],'Metric_Code':self.metric_pin,'Uncertainty':self.roles['UNCERTAINTY_IMPLEMENTATION']})
  chunks=[];new=0;startclock=time.monotonic()
  for start in range(0,2000,25):
   end=start+25;folder=self.out/'private'/'bootstrap';file=folder/('draws_%04d_%04d.json.gz'%(start,end-1));commit=folder/('draws_%04d_%04d_COMMIT.json'%(start,end-1))
   if commit.exists():
    c=json.loads(commit.read_bytes());need(c['Identity']==ident and c['Start']==start and c['End_Exclusive']==end,'Bootstrap checkpoint identity differs');data=json.loads(gzip.decompress(self.get(c['Data'])));need(data['Identity']==ident and [r['Draw'] for r in data['Draws']]==list(range(start,end)),'Saved draw coverage differs');print('Reused verified draws',start,'through',end-1,flush=True)
   else:
    if max_new_chunks is not None and new>=max_new_chunks:break
    need(not file.exists(),'Uncommitted bootstrap payload exists; verify/recover exact file, do not overwrite: '+str(file));records=[]
    for draw in range(start,end):
     begin=time.monotonic();drawn={d:tuple(self.frames[d][j] for j in self.draws[d][draw]) for d in self.frames};metrics={k:self.calculate(d,drawn[d['Domain']]) for k,d in self.datasets.items()};values={e['Estimand_ID']:self.estimate(e,metrics) for e in self.estimands}
     # Component values and reasons are retained, rather than inferred from interval endpoints.
     records.append({'Draw':draw,'Values':values});print('S9 paired employee bootstrap',draw+1,'/2000; %.1fs; no predictive fits'%(time.monotonic()-begin),flush=True)
    data={'Analysis_Label':LABEL,'Identity':ident,'Start':start,'End_Exclusive':end,'Draws':records};dp=immutable(file,gzip.compress(jb(data),mtime=0));save(commit,{'Identity':ident,'Start':start,'End_Exclusive':end,'Data':dp,'Status':'COMMITTED'});new+=1
   chunks.append(pin(commit))
  progress={'Analysis_Label':LABEL,'Identity':ident,'Completed_Draws':25*len(chunks),'Required_Draws':2000,'Chunks':chunks,'State':self.statepin,'Draws':self.drawpin,'New_Model_Fits':0,'No_Redraw':True};save(self.out/'bootstrap_progress'/('Progress_%04d.json'%(25*len(chunks))),progress)
  print('BOOTSTRAP',progress['Completed_Draws'],'/2000; elapsed %.1f min'%((time.monotonic()-startclock)/60),flush=True)
  if len(chunks)!=80:return {'Complete':False,**progress}
  self.summarize_bootstrap(progress);return {'Complete':True,'Completed_Draws':2000,'Estimands':len(self.estimands),'New_Fits':0}
 def summarize_bootstrap(self,progress):
  values={e['Estimand_ID']:[] for e in self.estimands};reasons=defaultdict(Counter)
  for p in progress['Chunks']:
   c=self.obj(p);data=json.loads(gzip.decompress(self.get(c['Data'])))
   for r in data['Draws']:
    need(set(r['Values'])==set(values),'Missing/extra draw estimands')
    for eid,v in r['Values'].items():values[eid].append(v['Value']);reasons[eid].update([v['Reason']] if v['Value'] is None else [])
  points=self.obj(pin(self.ev/'S9_Point_Estimands.json'))['Points'];rr=[];invalid=[]
  for e in self.estimands:
   eid=e['Estimand_ID'];out=self.U.interval(values[eid],points[eid]['Value']);need(out['Planned_Draws']==2000 and out['Valid_Draws']+out['Invalid_Draws']==2000,'Interval draw accounting differs')
   rr.append({**e,**out,'Point_Undefined_Reason':points[eid]['Reason'],'Interval_Unavailable_Reason':('Fewer than1900 valid of2000 planned draws; see invalid reasons' if out['Interval_Status']!='REPORTED' else ''),'Draws':self.drawpin,'Checkpoint_Progress':pin(self.out/'bootstrap_progress'/'Progress_2000.json')})
   for reason,n in reasons[eid].items():invalid.append({'Estimand_ID':eid,'Invalid_Draws':n,'Reason':reason})
  ci=table(self.ev/'Supplementary_Nonlinear_S9_Confidence_Intervals.csv',rr);ir=table(self.ev/'S9_Bootstrap_Invalid_Reasons.csv',invalid);save(self.out/'Bootstrap_Completion.json',{'Analysis_Label':LABEL,'Progress':pin(self.out/'bootstrap_progress'/'Progress_2000.json'),'Confidence_Intervals':ci,'Invalid_Reasons':ir,'Draws':2000,'Estimands':len(rr),'Unavailable_Intervals':sum(r['Interval_Status']!='REPORTED' for r in rr),'Model_Fits':0,'No_Redraw':True})
  self.record('S9_BOOTSTRAP','PASS',{'Draws':2000,'Confidence_Intervals':ci,'Invalid_Reasons':ir,'Unavailable_Intervals':sum(r['Interval_Status']!='REPORTED' for r in rr),'Completed_Under_Frozen_Validity_Rules':True})
 def reports(self):
  self.restore();self.check_evidence('S9_BOOTSTRAP');ci=rows(self.get(pin(self.ev/'Supplementary_Nonlinear_S9_Confidence_Intervals.csv')));interval={r['Estimand_ID']:r for r in ci};self.pointmetrics={k:self.calculate(d) for k,d in self.datasets.items()};points={e['Estimand_ID']:self.estimate(e,self.pointmetrics) for e in self.estimands};unit=self.save_unit_metrics();summary=[]
  for e in self.estimands:
   r=interval[e['Estimand_ID']];parts=points[e['Estimand_ID']]['Components'];defined=all(v is not None for v in parts)
   d=self.datasets[e['A'][0]];summary.append({**e,'Estimate':points[e['Estimand_ID']]['Value'],'Lower_95':r['Lower_95'],'Upper_95':r['Upper_95'],'Valid_Draws':r['Valid_Draws'],'Invalid_Draws':r['Invalid_Draws'],'Planned_Draws':2000,'Interval_Status':r['Interval_Status'],'Undefined_Reason':points[e['Estimand_ID']]['Reason'],'Interval_Unavailable_Reason':r['Interval_Unavailable_Reason'],'Mean_Per_Refit_Statistic':len(e['A'])==15,'Descriptive_SD_ddof1':float(np.std(parts,ddof=1)) if defined and len(parts)==15 else None,'Descriptive_Minimum':min(parts) if defined else None,'Descriptive_Maximum':max(parts) if defined else None,'External_Eligible_Employee_N':len(self.frames[d['Domain']]) if d['Population']=='EXTERNAL' else None,'Employee_N_Interpretation':'Same eligible employees per refit, never number of repeated prediction rows','Conditional_Uncertainty':True,'Supporting_Datasets':e['A']+(e['B'] or [])+(e['C'] or [])+(e['D'] or [])})
  table(self.ev/'S9_Aggregate_Estimands.csv',summary);table(self.ev/'S9_Refit_Mean_and_Descriptive_Variation.csv',[r for r in summary if r['Fit_Scope']=='OUTER_SOURCE_REFIT']);table(self.ev/'S9_Transfer_Degradation.csv',[r for r in summary if r['Kind']=='TRANSFER_DEGRADATION']);table(self.ev/'S9_Strict_Expanded_Contrasts.csv',[r for r in summary if r['Kind'] in ['EXPANDED_MINUS_STRICT','BLOCK_CONTRAST_DIFFERENCE_VS_LR']]);table(self.ev/'S9_Calibration_Comparisons.csv',[r for r in summary if r['Kind']=='RAW_MINUS_CALIBRATED'])
  lookup={(e['Kind'],tuple(e['A']),e['Metric']):e for e in self.estimands};comparison=[]
  # Per-unit results are descriptive. The registered CIs are full-source and mean15 estimands.
  for pair in self.matchrows:
   a,b=self.datasets[pair['NL_Dataset']],self.datasets[pair['LR_Dataset']];am,bm=self.pointmetrics[pair['NL_Dataset']],self.pointmetrics[pair['LR_Dataset']]
   for metric in PROB+['AP_skill']+(CLASS+COUNTS if pair['Stream']=='CALIBRATED' else []):
    av,bv=am.get(metric),bm.get(metric);delta=None if av is None or bv is None else av-bv
    base=dict(a['Meta']);base.update({'LR_Procedure_ID':b['Procedure'],'LR_Fit_ID':b['Evidence']['Bound_LR_Fit_ID'],'Population':a['Population'],'Probability_Stream':a['Stream'],'Metric':metric,'Units':'employees' if metric in COUNTS else 'metric units','Nonlinear_Estimate':av,'LR_Estimate':bv,'Delta_Family_Metric':delta,'Unique_Employee_N':len(a['IDs']),'Positive_N':sum(a['Y']),'Prevalence':float(np.mean(a['Y'])),'Transferred_Threshold':a['Cutoff'] if a['Stream']=='CALIBRATED' else None,'LR_Transferred_Threshold':b['Cutoff'] if a['Stream']=='CALIBRATED' else None,'Selected_Weighting':a['Selected_Weighting'],'NL_Evidence':a['Evidence'],'LR_Evidence':b['Evidence'],'Undefined_Reason':'; '.join(filter(None,[metric_reason(am,metric) if av is None else '',metric_reason(bm,metric) if bv is None else ''])),'Delta_Sign':'Nonlinear minus LR; positive Brier/log loss means greater error; threshold measures require individual interpretation','Interval_Status':'NOT_REGISTERED_PER_OUTER_UNIT' if a['Meta']['Fit_Scope']=='OUTER_SOURCE_REFIT' else 'DESCRIPTIVE_COUNT_NO_INTERVAL','Lower_95':None,'Upper_95':None,'Valid_Draws':None})
    if a['Meta']['Fit_Scope']=='FULL_SOURCE' and metric not in COUNTS:
     e=lookup[('FAMILY_DIFFERENCE',(pair['NL_Dataset'],),metric)];r=interval[e['Estimand_ID']];base.update({k:r[k] for k in ['Lower_95','Upper_95','Valid_Draws','Invalid_Draws','Interval_Status','Interval_Unavailable_Reason']});base['Estimand_ID']=e['Estimand_ID'];base['Interval_Estimand']='Paired nonlinear-minus-LR difference; not endpoint subtraction'
     for prefix,keys in [('NL',[pair['NL_Dataset']]),('LR',[pair['LR_Dataset']])]:
      ref=interval[lookup[('ESTIMATE',tuple(keys),metric)]['Estimand_ID']]
      for field in ['Lower_95','Upper_95','Valid_Draws','Invalid_Draws','Interval_Status']:base[prefix+'_'+field]=ref[field]
    base['Summary_Grain']='SINGLE_FULL_SOURCE' if a['Meta']['Fit_Scope']=='FULL_SOURCE' else 'SINGLE_OUTER_UNIT';comparison.append(base)
  for e in self.estimands:
   if e['Kind']!='FAMILY_DIFFERENCE' or e['Fit_Scope']!='OUTER_SOURCE_REFIT':continue
   a,b=self.datasets[e['A'][0]],self.datasets[e['B'][0]];metric=e['Metric'];ap=[self.pointmetrics[k].get(metric) for k in e['A']];bp=[self.pointmetrics[k].get(metric) for k in e['B']];r=interval[e['Estimand_ID']]
   comparison.append({**a['Meta'],'Unit_ID':'MEAN15_'+a['Procedure'],'Repetition':'ALL3','Outer_Fold':'ALL5','LR_Procedure_ID':b['Procedure'],'LR_Fit_ID':'MATCHED15','Population':a['Population'],'Probability_Stream':a['Stream'],'Summary_Grain':'MEAN_PER_REFIT_15','Metric':metric,'Units':'metric units','Nonlinear_Estimate':float(np.mean(ap)) if all(v is not None for v in ap) else None,'LR_Estimate':float(np.mean(bp)) if all(v is not None for v in bp) else None,'Delta_Family_Metric':points[e['Estimand_ID']]['Value'],'Unique_Employee_N':len(self.frames[a['Domain']]),'Mean_Per_Refit_Employee_N':float(np.mean([len(self.datasets[k]['IDs']) for k in e['A']])),'Employee_N_Interpretation':'External identical eligible frame; heldout estimand covers full source frame across folds, metrics computed per fold','Prevalence':float(np.mean([self.pointmetrics[k]['Prevalence'] for k in e['A']])),'Selected_Weighting':'PER_UNIT; see saved selection and per-unit table','Transferred_Threshold':'PER_UNIT_SOURCE_SELECTED','LR_Transferred_Threshold':'PER_UNIT_SOURCE_SELECTED','NL_Dataset_Keys':e['A'],'LR_Dataset_Keys':e['B'],'Estimand_ID':e['Estimand_ID'],'Undefined_Reason':points[e['Estimand_ID']]['Reason'],**{k:r[k] for k in ['Lower_95','Upper_95','Valid_Draws','Invalid_Draws','Interval_Status','Interval_Unavailable_Reason']}})
  for row in comparison:
   if row['Summary_Grain']=='MEAN_PER_REFIT_15':
    row['Interval_Estimand']='Mean of15 within-refit nonlinear-minus-LR differences; conditional paired bootstrap'
    for prefix,keys in [('NL',row['NL_Dataset_Keys']),('LR',row['LR_Dataset_Keys'])]:
     ref=interval[lookup[('ESTIMATE',tuple(keys),row['Metric'])]['Estimand_ID']]
     for field in ['Lower_95','Upper_95','Valid_Draws','Invalid_Draws','Interval_Status']:row[prefix+'_'+field]=ref[field]
  matchpin=pin(self.ev/'S9_Employee_Membership_Matching_Audit.csv') if (self.ev/'S9_Employee_Membership_Matching_Audit.csv').is_file() else None;unitpin=pin(self.ev/'S9_Per_Unit_Metrics.csv')
  for row in comparison:
   row['Matching_Audit']=matchpin
   row['Per_Unit_Metric_Evidence']=unitpin
  need(len(comparison)==6800,'Required tidy comparison metric/stream/scope coverage differs')
  main=table(self.ev/'Supplementary_Model_Family_Comparison.csv',comparison);table(self.ev/'S9_Unavailable_Intervals.csv',[r for r in summary if r['Interval_Status']!='REPORTED'])
  quantities=[]
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   def ext(p,s):return self.pointmetrics[p+'|FULL|EXTERNAL|'+s]
   lr='P'+proc[-2:];a=ext(proc,'CALIBRATED');b=ext(lr,'CALIBRATED');quantities.append({'Procedure_ID':proc,'LR_Parent':lr,'Direction':self.datasets[proc+'|FULL|EXTERNAL|CALIBRATED']['Meta']['Direction'],'Configuration':self.datasets[proc+'|FULL|EXTERNAL|CALIBRATED']['Meta']['Configuration'],'Delta_AP':a['AP']-b['AP'],'NL_Calibration_Brier_Benefit':ext(proc,'RAW')['Brier']-a['Brier'],'LR_Calibration_Brier_Benefit':ext(lr,'RAW')['Brier']-b['Brier'],'Calibration_Brier_Benefit_Difference':(ext(proc,'RAW')['Brier']-a['Brier'])-(ext(lr,'RAW')['Brier']-b['Brier']),'Activation_Status':'PENDING_S10','G3_Meaning':'Change in calibration-related Brier benefit, not every calibration failure','Comparison_Source':main})
  table(self.ev/'S9_S10_Trigger_Input_Quantities.csv',quantities)
  for family in ['CB','LG','P']:
   for strict,expanded in [('01','02'),('03','04')]:
    quantities.append({'Family':family,'Strict_Procedure':family+strict,'Expanded_Procedure':family+expanded,'Delta_AP_Expanded_minus_Strict':self.pointmetrics[family+expanded+'|FULL|EXTERNAL|CALIBRATED']['AP']-self.pointmetrics[family+strict+'|FULL|EXTERNAL|CALIBRATED']['AP'],'Activation_Status':'PENDING_S10'})
  table(self.ev/'S9_S10_All_Required_Quantities.csv',quantities)
  narratives=[]
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   key=proc+'|FULL|EXTERNAL|CALIBRATED';d=self.datasets[key];m=self.pointmetrics[key];raw=self.pointmetrics[proc+'|FULL|EXTERNAL|RAW'];lr=self.pointmetrics['P'+proc[-2:]+'|FULL|EXTERNAL|CALIBRATED'];row={'Procedure_ID':proc,'Direction':d['Meta']['Direction'],'Configuration':d['Meta']['Configuration'],'Selected_Weighting':d['Selected_Weighting'],'AP':m['AP'],'Prevalence':m['Prevalence'],'Delta_AP_vs_LR':m['AP']-lr['AP'],'Brier_raw':raw['Brier'],'Brier_calibrated':m['Brier'],'Selection_Rate':m['Selection_Rate'],'Threshold':d['Cutoff'],'N':m['N'],'TP':m['TP'],'TN':m['TN'],'FP':m['FP'],'FN':m['FN'],'All_Negative':bool(m['Zero_Positive_Predictions']),'All_Positive':bool(m['Selection_Rate']==1),'Evidence':d['Evidence']};narratives.append(row)
  table(self.rep/'S9_Interpretation_Statements.csv',narratives);self.figures(summary)
  import html
  text='# Supplementary nonlinear S9 — matched procedure comparisons\n\n'+LABEL+'\n\n'
  text+='Full-source headlines below are external evaluation of saved models. Source-heldout estimates and mean15 comparisons are in separate tables.\n\n'
  for r in narratives:text+=f"- {r['Procedure_ID']} | {r['Direction']} | HR Primary | {r['Configuration']} | source rank | calibrated: AP={r['AP']:.4f}, prevalence={r['Prevalence']:.4f}, nonlinear-minus-LR AP={r['Delta_AP_vs_LR']:.4f}; raw/calibrated Brier={r['Brier_raw']:.4f}/{r['Brier_calibrated']:.4f}; source threshold={r['Threshold']:.6g}; selected={r['Selection_Rate']:.3%}; N={r['N']}, TP/TN/FP/FN={r['TP']}/{r['TN']}/{r['FP']}/{r['FN']}. Weighting={r['Selected_Weighting']}.\n"
  text+='\nInterpret ranking, probability quality and threshold behavior separately. No overall winner or causal explanation is inferred. Calibration slope/intercept are evaluation-only diagnostics, never updated predictive calibration.\n\n'+'\n'.join('- '+x for x in LIMITATIONS)+'\n\nMain comparison: '+main['Path']+' SHA256 '+main['SHA256']+'\n'
  immutable(self.rep/'Supplementary_Nonlinear_S9_Report.md',text.encode());immutable(self.rep/'Supplementary_Nonlinear_S9_Report.html',('<!doctype html><meta charset="utf-8"><title>S9 comparison</title><style>body{font:16px/1.65 system-ui;max-width:1150px;margin:40px auto;padding:0 24px}pre{white-space:pre-wrap}img{max-width:100%}</style><pre>'+html.escape(text)+'</pre>'+''.join('<img src="figures/'+html.escape(p.name)+'">' for p in sorted((self.rep/'figures').glob('*.png')))).encode())
  return {'Comparison':main,'Registered_Estimands':len(self.estimands),'Figures':len(list((self.rep/'figures').glob('*.png'))),'S10':'NOT RUN; trigger quantities only','Fairness':'NOT RUN','New_Fits':0}
 def figures(self,summary):
  import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
  plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':110,'savefig.dpi':300});out=self.rep/'figures';out.mkdir(exist_ok=True)
  def label(proc):
   d=self.datasets[proc+'|FULL|EXTERNAL|CALIBRATED'];m=d['Meta'];return proc+' | '+m['Family']+' | '+m['Direction']+' | HR Primary | '+m['Configuration']+' | source rank'
  def emit(fig,name):
   fig.text(.015,.005,LABEL,fontsize=7,color='#444444');fig.tight_layout(rect=(0,.03,1,1))
   for ext in ['png','pdf','svg']:
    buf=io.BytesIO();fig.savefig(buf,format=ext,bbox_inches='tight',metadata={'Creator':'S9 saved predictions'})
    path=out/(name+'.'+ext)
    # Rendering metadata timestamps can differ on rerun; preserve the existing published rendering.
    if not path.exists():immutable(path,buf.getvalue())
   plt.close(fig)
  procs=['P01','CB01','LG01','P02','CB02','LG02','P03','CB03','LG03','P04','CB04','LG04']
  for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
   rr=[r for r in summary if r['Kind']=='ESTIMATE' and r['Fit_Scope']==scope and r['Population']=='EXTERNAL' and r['Stream']=='CALIBRATED' and r['Metric']=='AP'];by={r['Procedure_ID']:r for r in rr};fig,ax=plt.subplots(figsize=(13,9));y=np.arange(len(procs));vals=[by[p]['Estimate'] for p in procs];ax.barh(y,vals,color=['#707070' if p.startswith('P') else '#0072B2' if p.startswith('CB') else '#D55E00' for p in procs]);ax.scatter([np.mean(self.datasets[p+'|FULL|EXTERNAL|CALIBRATED']['Y']) for p in procs],y,marker='|',s=160,c='black',label='Eligible prevalence');ax.set_yticks(y,[label(p) for p in procs]);ax.invert_yaxis();ax.set_xlim(0,1);ax.set_xlabel('Average precision and eligible prevalence');ax.set_title(scope+' | external calibrated | '+('one saved full-source procedure' if scope=='FULL_SOURCE' else 'mean of15 per-refit APs; overlapping source refits'));ax.legend();emit(fig,'AP_'+scope)
   rr=[r for r in summary if r['Kind']=='FAMILY_DIFFERENCE' and r['Fit_Scope']==scope and r['Population']=='EXTERNAL' and r['Stream']=='CALIBRATED' and r['Metric']=='AP'];fig,ax=plt.subplots(figsize=(13,6))
   for i,r in enumerate(rr):
    ax.scatter(r['Estimate'],i,color='#0072B2');lo,hi=r['Lower_95'],r['Upper_95']
    if lo not in ['',None] and hi not in ['',None]:ax.plot([float(lo),float(hi)],[i,i],c='#0072B2')
    else:ax.annotate('CI unavailable',(r['Estimate'],i),xytext=(5,3),textcoords='offset points')
   ax.axvline(0,color='gray',lw=1);ax.set_yticks(range(len(rr)),[label(r['Procedure_ID']) for r in rr]);ax.set_xlabel('AP nonlinear minus matched LR; paired conditional95% CI');ax.set_title(scope+' | matched external family differences | calibrated');emit(fig,'Paired_AP_Differences_'+scope)
  for suffix in ['01','02','03','04']:
   fig,axes=plt.subplots(1,2,figsize=(13,5))
   for proc,color in [('P'+suffix,'#666666'),('CB'+suffix,'#0072B2'),('LG'+suffix,'#D55E00')]:
    for stream,style in [('RAW','--'),('CALIBRATED','-')]:
     d=self.datasets[proc+'|FULL|EXTERNAL|'+stream];bins=self.M.reliability(d['Y'],d['P']);axes[0].plot([b['Mean_Probability'] for b in bins],[b['Event_Rate'] for b in bins],style,marker='o',color=color,label=proc+' '+stream)
    d=self.datasets[proc+'|FULL|EXTERNAL|CALIBRATED'];axes[1].hist(d['P'],bins=np.linspace(0,1,21),histtype='step',color=color,label=proc+' calibrated; cutoff %.4g'%d['Cutoff']);axes[1].axvline(d['Cutoff'],color=color,linestyle=':')
   axes[0].plot([0,1],[0,1],':',color='gray');axes[0].set(xlabel='Mean saved probability, tied-merged five quantile bins',ylabel='Observed eligible event fraction',xlim=(0,1),ylim=(0,1));axes[0].legend(fontsize=9);axes[1].set(xlabel='Saved calibrated probability; dotted source thresholds',ylabel='Unique employees',xlim=(0,1.02));axes[1].legend(fontsize=8);fig.suptitle(label('CB'+suffix)+' | FULL_SOURCE external | RAW/CALIBRATED diagnostics');emit(fig,'Calibration_Probability_'+suffix)
  for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
   fig,axes=plt.subplots(1,2,figsize=(13,6));r=[r for r in summary if r['Kind']=='EXPANDED_MINUS_STRICT' and r['Population']=='EXTERNAL' and r['Stream']=='CALIBRATED' and r['Fit_Scope']==scope and r['Metric']=='AP']
   axes[0].barh(range(len(r)),[x['Estimate'] for x in r],color='#009E73');axes[0].set_yticks(range(len(r)),[label(x['Procedure_ID']) for x in r]);axes[0].axvline(0,c='gray');axes[0].set_xlabel('AP Expanded minus Strict (joint block; no individual attribution)')
   r=[r for r in summary if r['Kind']=='ESTIMATE' and r['Population']=='EXTERNAL' and r['Stream']=='CALIBRATED' and r['Fit_Scope']==scope and r['Metric']=='Selection_Rate'];by={x['Procedure_ID']:x for x in r};axes[1].barh(range(len(procs)),[by[p]['Estimate'] for p in procs],color='#0072B2');axes[1].set_yticks(range(len(procs)),procs);axes[1].set_xlim(0,1);axes[1].set_xlabel('External selection rate at unchanged source threshold');fig.suptitle(scope+' | external calibrated | Strict/Expanded and transferred decisions');emit(fig,'Blocks_Selection_'+scope)
 def preservation(self):
  counts=0
  for key,p in self.memo.items():
   observed=pin(p['Path']);need(observed['SHA256']==p['SHA256'],'Consumed evidence changed before release: '+p['Path']);counts+=1
   if counts%100==0:print('Verified unchanged S9 source identities',counts,flush=True)
  return {'Unchanged_Consumed_Files':counts,'Primary_And_S2_S8_Written':False,'New_Predictive_Fits':0,'Calibration_Threshold_Searches':0,'S10_And_Fairness':'NOT RUN'}
 def package(self):
  self.restore()
  for cid in CHECKS[:6]:self.check_evidence(cid)
  if not self.stage('S9_REPORTS',self.reports):return False
  if not self.stage('S9_PRESERVATION',self.preservation):return False
  release=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];folder=self.out/'releases'/release;payload=folder/'payload';payload.mkdir(parents=True,exist_ok=False);external=folder/'external';external.mkdir()
  rr=[]
  for cid in CHECKS[:-1]:
   c=self.checks[cid];need(c['Status']=='PASS','Mandatory preparation check not PASS '+cid);ep=self.check_evidence(cid);rr.append({'Check_ID':cid,'Status':c['Status'],'Evidence_Path':ep['Path'],'Evidence_SHA256':ep['SHA256'],'Failure_Reason':c['Failure_Reason']})
  table(payload/'S9_Verification_Prepackaging.csv',rr)
  allrefs={**self.state['References'],**self.refs};table(payload/'S9_Exact_Source_Artifact_References.csv',[{'Logical_Role':k,**p,'Included_In_Compact_Review_Bytes':False} for k,p in allrefs.items()]);save(payload/'S9_Governing_Limitations.json',{'Analysis_Label':LABEL,'Limitations':LIMITATIONS,'Primary_Results_Replaced':False,'Conditional_Trigger_Activation':'PENDING_S10','New_Fits':0})
  private_refs=[{'Role':'NORMALIZED_SAVED_PREDICTIONS','Reference':self.statepin},{'Role':'BOOTSTRAP_PROGRESS','Reference':pin(self.out/'bootstrap_progress'/'Progress_2000.json')}]
  progress=json.loads((self.out/'bootstrap_progress'/'Progress_2000.json').read_bytes())
  for c in progress['Chunks']:
   private_refs.append({'Role':'BOOTSTRAP_COMMIT','Reference':c});private_refs.append({'Role':'BOOTSTRAP_DRAW_DETAILS','Reference':self.obj(c)['Data']})
  save(payload/'S9_Private_Evidence_References.json',{'Analysis_Label':LABEL,'Private_Artifacts':private_refs,'Employee_Predictions_And_Bootstrap_Draw_Details_Excluded_From_Review':True,'Original_Employee_Predictions_And_Fitted_Checkpoints':'Exact references remain in consumed S8 receipt, unit receipts, S3 crosswalk and source artifact binding manifest; no checkpoint deserialization.'})
  # Copy only known generated directories and explicitly selected check/code/config files, never old ZIPs/runs.
  sources=[]
  for parent,label in [(self.ev,'evaluation'),(self.rep,'reports')]:
   sources += [(p,label+'/'+p.relative_to(parent).as_posix()) for p in sorted(parent.rglob('*')) if p.is_file() and p.suffix.lower() in ['.csv','.json','.md','.html','.png','.pdf','.svg']]
  sources += [(Path(p['Path']),'code/'+Path(p['Path']).name) for p in self.cfg['Code'].values()]
  sources += [(Path(self.metric_pin['Path']),'code/registered_step5_metrics.py'),(Path(self.roles['UNCERTAINTY_IMPLEMENTATION']['Path']),'code/released_uncertainty.py')]
  sources += [(self.out/name,'verification/'+name) for name in ['S9_Configuration.json','Bootstrap_Configuration.json','S9_Estimand_Register.json','Bootstrap_Completion.json','S9_Comparison_State_Binding.json','S9_S10_Scope_Allocation.json']]
  sources += [(Path(r['Evidence_Path']),'checks/'+r['Check_ID']+'.json') for r in rr]
  for src,name in sources:need(safe_member(name),'Unsafe selected payload path');immutable(payload/name,src.read_bytes())
  required={'family_comparison':'evaluation/Supplementary_Model_Family_Comparison.csv','unit_metrics':'evaluation/S9_Per_Unit_Metrics.csv','headlines':'evaluation/S9_Full_Source_Headlines.csv','refit_summaries':'evaluation/S9_Refit_Mean_and_Descriptive_Variation.csv','degradation':'evaluation/S9_Transfer_Degradation.csv','block_contrasts':'evaluation/S9_Strict_Expanded_Contrasts.csv','confidence_intervals':'evaluation/Supplementary_Nonlinear_S9_Confidence_Intervals.csv','undefined_metrics':'evaluation/S9_Undefined_Point_Metrics.csv','unavailable_intervals':'evaluation/S9_Unavailable_Intervals.csv','invalid_draws':'evaluation/S9_Bootstrap_Invalid_Reasons.csv','employee_membership_matching':'evaluation/S9_Employee_Membership_Matching_Audit.csv','reconstruction':'evaluation/S9_Metric_Reconstruction.csv','confusions':'evaluation/S9_External_Confusion_Matrices.csv','calibration':'evaluation/S9_Calibration_Comparisons.csv','reliability':'evaluation/S9_Reliability_Bins.csv','source_bindings':'evaluation/S9_Comparison_Source_Bindings.csv','report':'reports/Supplementary_Nonlinear_S9_Report.html','bootstrap_config':'verification/Bootstrap_Configuration.json','code':'code/s9_engine.py','config':'verification/S9_Configuration.json','private_references':'S9_Private_Evidence_References.json'}
  for role,path in required.items():need((payload/path).is_file(),'Missing required S9 package role '+role)
  table(payload/'S9_Required_Role_Coverage.csv',[{'Role':k,'Member_Path':v,'Status':'PASS','SHA256':pin(payload/v)['SHA256']} for k,v in required.items()])
  previous=rows(self.get(self.s8['Progress_Successor']));need(len([r for r in previous if r['Phase']=='S9'])==1,'Missing/ambiguous S9 progress row')
  pg=[]
  for r in previous:
   x=dict(r)
   if x['Phase']=='S9':x.update(Status='ANALYSIS_COMPLETE_DELIVERY_PENDING',Evidence=json.dumps({'Preparation_Checks':rr,'Model_Fits':0}))
   pg.append(x)
  table(payload/'Supplementary_Nonlinear_Phase_Progress_Register_S9_Pending_Delivery.csv',pg)
  # Finalize payload records before its hash list; final delivery checks/receipts remain external.
  inventory=[{'Member_Path':p.relative_to(payload).as_posix(),**pin(p)} for p in sorted(payload.rglob('*')) if p.is_file()];table(payload/'S9_Artifact_Inventory.csv',inventory)
  hashes=[{'Member_Path':p.relative_to(payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.rglob('*')) if p.is_file()];hp=save(payload/'S9_Payload_SHA256.json',{'Analysis_Label':LABEL,'Members':hashes,'Excludes':'This hash list, archive and subsequent external package/verification/progress/completion receipts'})
  dest=self.out/'archives'/('S9_'+release+'_Review.zip');dest.parent.mkdir(exist_ok=True)
  with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
   for p in sorted(payload.rglob('*')):
    if p.is_file():need(not p.is_symlink(),'Payload symlink prohibited');z.write(p,p.relative_to(payload).as_posix())
  verify_archive(dest,hashes,hp,required)
  ap=pin(dest);packagecheck=save(external/'S9_PACKAGES.json',{'Analysis_Label':LABEL,'Check_ID':'S9_PACKAGES','Status':'PASS','Archive':ap,'Readback':'PASS','Member_Count':len(hashes)+1,'Required_Roles':required,'Employee_Level_Records_In_Review':False,'Fitted_Checkpoints_In_Review':False,'Archive_Hash_Scope':'Recorded externally after archive closes'});self.record('S9_PACKAGES','PASS',{'Evidence':packagecheck,'Archive':ap});rr.append({'Check_ID':'S9_PACKAGES','Status':'PASS','Evidence_Path':packagecheck['Path'],'Evidence_SHA256':packagecheck['SHA256'],'Failure_Reason':''})
  report=table(external/'Supplementary_Nonlinear_S9_Verification_Report.csv',rr);complete=len(rr)==len(CHECKS) and all(r['Status']=='PASS' for r in rr)
  pg=[]
  for r in previous:
   x=dict(r)
   if x['Phase']=='S9':x.update(Status='COMPLETE' if complete else 'BLOCKED',Evidence=json.dumps({'Verification':report,'Archive':ap}),Next_Action='S10 requires separate authorization; no automatic execution')
   pg.append(x)
  progresspin=table(self.root/'01_governance'/self.run/release/'Supplementary_Nonlinear_Phase_Progress_Register_S9.csv',pg)
  outputs={'Comparison_CSV':pin(self.ev/'Supplementary_Model_Family_Comparison.csv'),'Report':pin(self.rep/'Supplementary_Nonlinear_S9_Report.html'),'Report_Markdown':pin(self.rep/'Supplementary_Nonlinear_S9_Report.md'),'Figures':[pin(p) for p in sorted((self.rep/'figures').glob('*'))],'Verification_Report':report,'Progress_Successor':progresspin,'Artifact_Inventory':pin(payload/'S9_Artifact_Inventory.csv'),'Payload_Hash_List':hp,'Review_ZIP':ap}
  bc=json.loads((self.out/'Bootstrap_Completion.json').read_bytes());receipt=save(external/'Supplementary_Nonlinear_S9_Completion_Receipt.json',{'Analysis_Label':LABEL,'Run_ID':self.run,'Recorded_UTC':datetime.now(timezone.utc).isoformat(),'S9_Complete':complete,'Mandatory_Checks':rr,'Blockers':[] if complete else ['Mandatory check incomplete'],'Coverage':{'Nonlinear_Units':128,'Full_Source':8,'Outer':120,'LR_Scopes':64,'Matched_Population_Stream_Records':len(self.matchrows),'By_Procedure':self.unitcoverage},'Bootstrap':bc,'S8_Completion':self.cfg['S8_Completion'],'Outputs':outputs,'Limitations':LIMITATIONS,'New_Model_Fits':0,'S10':'NOT RUN','Fairness':'NOT RUN','Primary_And_Previous_Records_Modified':False,'Packaging_Order':'Final payload tables/report/progress snapshot and inventory; external self-excluding hash list; archive readback; external final verification/progress/completion/delivery. No external receipt is required to be hashed into its own archive.'});delivery=save(external/'S9_External_Delivery_Receipt.json',{'Analysis_Label':LABEL,'Run_ID':self.run,'S9_Complete':complete,'Completion_Receipt':receipt,'Review_ZIP':ap,'Archive_Readback':'PASS','Outputs':outputs,'S10':'NOT RUN','Fairness':'NOT RUN'});save(self.out/'delivery_pointers'/('Delivery_'+release+'.json'),{'Completion':receipt,'Delivery':delivery,'Archive':ap})
  print('S9 COMPLETE:',complete,flush=True);print(json.dumps({'Completion':receipt,'Delivery':delivery,**outputs},indent=2),flush=True);return True
 def status(self):
  print('MANDATORY S9 CHECKS',flush=True)
  for cid in CHECKS:
   r=self.checks.get(cid,{});print(cid,r.get('Status','NOT RUN'),r.get('Failure_Reason',''),flush=True)
  pointers=sorted((self.out/'delivery_pointers').glob('Delivery_*.json')) if (self.out/'delivery_pointers').exists() else []
  if pointers:
   p=json.loads(pointers[-1].read_bytes());r=self.obj(p['Completion']);self.get(p['Delivery']);self.get(p['Archive']);print('S9 COMPLETE:',r['S9_Complete']);print('Blockers:',r['Blockers']);print('Coverage:',r['Coverage']);print('Bootstrap draws:',r['Bootstrap']['Draws'],'unavailable intervals:',r['Bootstrap']['Unavailable_Intervals']);print('LIMITATIONS:\n'+'\n'.join(r['Limitations']));print(json.dumps(p,indent=2));print(json.dumps(r['Outputs'],indent=2))
  else:
   print('S9 COMPLETE: False');print('Blockers:',[c+': '+self.checks.get(c,{}).get('Failure_Reason','NOT RUN') for c in CHECKS if self.checks.get(c,{}).get('Status')!='PASS']);print('Evidence folder:',self.out)
  p=self.ev/'Supplementary_Model_Family_Comparison.csv'
  if p.is_file():
   r=pd.read_csv(p);r=r[(r.Summary_Grain.isin(['SINGLE_FULL_SOURCE','MEAN_PER_REFIT_15']))&(r.Population=='EXTERNAL')&(r.Probability_Stream=='CALIBRATED')&(r.Metric.isin(['AP','ROC_AUC','Brier','MCC','Selection_Rate']))];print(r[['Procedure_ID','Fit_Scope','Metric','Nonlinear_Estimate','LR_Estimate','Delta_Family_Metric','Lower_95','Upper_95']].to_string(index=False))
  print('New predictive model fits: 0 | S10: NOT RUN | Fairness execution: NOT RUN',flush=True)

def run(cfg,mode,max_chunks=None):
 s=S9(cfg)
 try:
  if mode=='prepare':return s.prepare()
  if mode=='bootstrap':return s.bootstrap(max_chunks)['Complete']
  if mode=='package':return s.package()
  if mode=='status':s.status();return True
  raise ValueError('Unrecognized S9 mode')
 except Exception as e:
  save(s.out/'failures'/('Failure_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),{'Analysis_Label':LABEL,'Mode':mode,'Failure_Reason':str(e),'Traceback':traceback.format_exc(),'S9_Complete':False,'New_Fits':0});print('S9',mode,'FAIL:',str(e),flush=True);return False
