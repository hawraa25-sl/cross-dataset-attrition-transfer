"""S9 reporting/delivery successor only; never bootstrap, fit, tune or select thresholds."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import csv,io,json,hashlib,importlib.util,sys,os,uuid,gzip
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
BASE_HASHES={'s9_engine.py':'36eb44a90e29dac41eefd095bb0c4ae2c0a98a379b63502e046a6b700b20760e','s9_metrics.py':'d8ceb1a97c848f34feedefd73c6bb1a67b6638d8893866a898e6fd20517d448d','s9_worker.py':'38ee9a322d9f08dcef4915cc147390a2c4af722f6cdf327fa434545be159c168'}
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 path=Path(p['Path']);need(path.is_file(),'Missing exact file '+str(path));b=path.read_bytes();need(sha(b)==p['SHA256'],'SHA256 mismatch '+str(path));return b
def write(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing reporting successor differs: '+str(p));return pin(p)
 t=p.with_name('.report_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary reporting file readback failed');os.replace(t,p);return pin(p)
def save(p,o):return write(p,jb(o))
def csvdata(b):
 r=csv.DictReader(io.StringIO(b.decode('utf-8-sig')));cols=r.fieldnames or [];need(len(cols)==len(set(cols)),'Duplicate CSV headers');rr=list(r);need(all(None not in x and set(x)==set(cols) and all(v is not None for v in x.values()) for x in rr),'Malformed CSV row');return cols,rr

def compare_csv(original,candidate):
 oc,oo=csvdata(original);nc,nn=csvdata(candidate);result={'Columns_Original':oc,'Columns_Candidate':nc,'Rows_Original':len(oo),'Rows_Candidate':len(nn),'Column_Set_Matches':set(oc)==set(nc),'Exact_Original_SHA256':sha(original),'Exact_Candidate_SHA256':sha(candidate),'Status':'FAIL','Cell_Values_Changed':None}
 if set(oc)!=set(nc):result['Reason']='Column sets differ';return result
 cols=sorted(oc)
 for key in [('Dataset_Key','Metric'),('Dataset_Key','Bin')]:
  if set(key)<=set(cols):
   for title,rr in [('original',oo),('candidate',nn)]:
    identities=[tuple(r[k] for k in key) for r in rr]
    if len(identities)!=len(set(identities)):result['Reason']='Duplicate natural key in '+title;return result
   break
 ordered_old=[tuple(r[k] for k in cols) for r in oo];ordered_new=[tuple(r[k] for k in cols) for r in nn]
 a,b=Counter(ordered_old),Counter(ordered_new)
 if a!=b:
  result['Reason']='Cell contents or row multiplicities differ; no tolerance/rounding normalization applied';result['Original_Only_Rows']=[dict(zip(cols,r)) for r in (a-b).keys()][:10];result['Candidate_Only_Rows']=[dict(zip(cols,r)) for r in (b-a).keys()][:10];return result
 result.update(Status='PASS',Reason='All string cells and row multiplicities match exactly after matching column names and ignoring row order only',Cell_Values_Changed=0,Column_Order_Changed=oc!=nc,Row_Order_Changed=ordered_old!=ordered_new)
 return result

def load_base(p):
 b=read(p);need(sha(b)==BASE_HASHES['s9_engine.py'],'Unexpected predecessor engine');sp=importlib.util.spec_from_file_location('s9_original_reporting_base',p['Path']);m=importlib.util.module_from_spec(sp);sys.modules[sp.name]=m;sp.loader.exec_module(m);return m

def session(spec):
 source=Path(spec['Source_Verification']);root=Path(spec['Root']);recovery=spec['Recovery_ID'];need('/' not in recovery and '\\' not in recovery,'Unsafe recovery ID')
 old_config_pin=spec['Source_Configuration'];cfg=json.loads(read(old_config_pin));need(cfg['Root']==str(root) and cfg['Run_ID']==source.name,'Source configuration/root mismatch')
 need({k:p['SHA256'] for k,p in cfg['Code'].items()}==BASE_HASHES,'Unexpected source code version')
 for p in cfg['Code'].values():read(p)
 E=load_base(cfg['Code']['s9_engine.py']);base_table=E.table;base_archive_verify=E.verify_archive;diagnostics=[]
 effective=source/'reporting_successors'/recovery;new_ev=root/'06_evaluation'/source.name/'reporting_successors'/recovery;new_rep=root/'10_reports'/source.name/'reporting_successors'/recovery
 orig_ev=root/'06_evaluation'/source.name;original_manifest=[]
 # Checks/outputs from the completed preparation and bootstrap must already be pinned.
 current_pin=spec['Source_Current_Checks'];current=json.loads(read(current_pin));required=E.CHECKS[:6];checks={}
 for cid in required:
  need(cid in current,'Missing completed mandatory check '+cid);r=json.loads(read(current[cid]));need(r['Status']=='PASS' and r['Check_ID']==cid and r['Configuration']==old_config_pin,'Saved completed check/config differs '+cid);checks[cid]={**r,'Evidence':current[cid]}
 failure=json.loads(read(current['S9_REPORTS']));need(failure['Check_ID']=='S9_REPORTS' and failure['Configuration']==old_config_pin and failure['Status']=='FAIL' and 'Existing immutable artifact differs:' in failure['Failure_Reason'] and failure['Failure_Reason'].endswith('S9_Per_Unit_Metrics.csv'),'Reporting failure does not match the reviewed defect')
 bc_pin=spec['Bootstrap_Completion'];bc=json.loads(read(bc_pin));need(bc['Draws']==2000 and bc['Model_Fits']==0 and bc['No_Redraw'] is True,'Bootstrap completion rules differ');progress=json.loads(read(bc['Progress']));need(progress['Completed_Draws']==2000 and progress['Required_Draws']==2000 and len(progress['Chunks'])==80,'Bootstrap progress incomplete')
 intervals=bc['Confidence_Intervals'];invalid=bc['Invalid_Reasons'];need(intervals==checks['S9_BOOTSTRAP']['Observed']['Confidence_Intervals'] and invalid==checks['S9_BOOTSTRAP']['Observed']['Invalid_Reasons'],'Bootstrap check/output identity linkage differs');ci_rows=csvdata(read(intervals))[1];read(invalid)
 need(len(ci_rows)==int(bc['Estimands']) and len({r['Estimand_ID'] for r in ci_rows})==len(ci_rows),'CI estimand coverage differs')
 for r in ci_rows:
  v=int(r['Valid_Draws']);i=int(r['Invalid_Draws']);need(v+i==2000 and int(r['Planned_Draws'])==2000 and 0<=v<=2000,'Invalid draw accounting');need(r['Interval_Status']==('REPORTED' if v>=1900 else 'N/A_INSUFFICIENT_VALID_DRAWS'),'Interval reporting threshold differs')
 for n,p in enumerate(progress['Chunks']):
  c=json.loads(read(p));need(c['Identity']==progress['Identity'] and c['Start']==25*n and c['End_Exclusive']==25*(n+1) and c['Status']=='COMMITTED','Bootstrap chunk identity/order differs');read(c['Data'])
  if (n+1)%10==0:print('Verified existing bootstrap chunks',n+1,'/80; no recomputation',flush=True)
 # Exact metadata copies reference original chunk/state paths; do not copy or reinterpret employee payloads.
 for name in ['S9_Configuration.json','Bootstrap_Configuration.json','S9_Estimand_Register.json','Bootstrap_Completion.json','S9_Comparison_State_Binding.json','S9_S10_Scope_Allocation.json']:
  p=source/name;original_manifest.append({'Role':'SAVED_METADATA','Original':pin(p),'Successor':write(effective/name,p.read_bytes())})
 write(effective/'bootstrap_progress'/'Progress_2000.json',read(bc['Progress']))
 # Bounded top-level aggregate output copy, never recursive historical/model/prediction scans.
 for p in sorted(orig_ev.iterdir()):
  if p.is_file() and p.suffix in ['.csv','.json']:
   original_manifest.append({'Role':'SAVED_AGGREGATE_RESULT','Original':pin(p),'Successor':write(new_ev/p.name,p.read_bytes())})
 reused_checks={c:current[c] for c in required};save(effective/'S9_Reused_Completed_Check_Identities.json',{'Analysis_Label':LABEL,'Checks':reused_checks,'Bootstrap_Completion':bc_pin,'Original_Current_Checks':current_pin,'No_Bootstrap_Or_Training_Executed':True})
 save(effective/'S9_Reporting_Source_Copy_Inventory.json',{'Analysis_Label':LABEL,'Members':original_manifest,'Source_Config':old_config_pin,'Source_Report_Failure':current['S9_REPORTS']})

 class ReportingSuccessor(E.S9):
  def __init__(self):
   super().__init__(cfg);self.source_out=self.out;self.original_ev=self.ev;self.out=effective;self.ev=new_ev;self.rep=new_rep;self.rep.mkdir(parents=True,exist_ok=True);self.checks.update(checks)
   pointer=self.out/'Current_Checks.json'
   if pointer.exists():
    for cid,p in json.loads(pointer.read_bytes()).items():self.checks[cid]={**json.loads(read(p)),'Evidence':p}
  def restore(self):
   self.out=self.source_out
   try:result=super().restore()
   finally:self.out=effective;self.ev=new_ev;self.rep=new_rep
   self.get(spec['Repair_Code'],'S9_ACTUAL_REPORTING_REPAIR_CODE');self.get(spec['Specification_Pin'],'S9_REPORTING_RECOVERY_SPECIFICATION');return result
  def check_evidence(self,cid):
   need(cid in self.checks and self.checks[cid]['Status']=='PASS','Required check not PASS: '+cid)
   p=self.checks[cid].get('Evidence')
   if p is None:p=pin(self.out/'checks'/(cid+'.json'))
   r=self.obj(p);need(r['Status']=='PASS' and r['Configuration']==self.config_pin,'Reused check/config identity differs '+cid);return p
  def record(self,cid,status,observed=None,reason=''):
   return super().record(cid,status,{**(observed or {}),'Reporting_Repair_Implementation':spec['Repair_Code'],'Reporting_Recovery_Specification':spec['Specification_Pin'],'Original_Scientific_Code_Unchanged':True},reason)
  def bootstrap(self,*a,**k):raise RuntimeError('Reporting-only recovery must not execute bootstrap')
  def prepare(self,*a,**k):raise RuntimeError('Reporting-only recovery must reuse completed preparation')
  def reports(self):
   result=super().reports()
   for r in original_manifest:need(pin(r['Original']['Path'])['SHA256']==r['Original']['SHA256'],'Original result changed during reporting: '+r['Original']['Path'])
   save(self.rep/'S9_Reporting_Ordering_Diagnostic.json',{'Analysis_Label':LABEL,'Comparisons':diagnostics,'Rule':'Ignore column/row ordering only; exact values and row multiplicity must match','Actual_Values_Changed':False,'Bootstrap_Recomputed':False})
   implementation={'Analysis_Label':LABEL,'Original_Execution_Configuration':old_config_pin,'Original_Execution_Code':cfg['Code'],'Reporting_Repair_Code':spec['Repair_Code'],'Reporting_Repair_Code_UTF8':read(spec['Repair_Code']).decode('utf-8'),'Recovery_Specification':spec['Specification_Pin'],'Recovery_Specification_Content':{k:v for k,v in spec.items() if k!='Specification_Pin'},'Scope':'Only exact-value CSV reuse after an order-insensitive comparison; original code/data/predictions/bootstrap preserved','New_Model_Fits':0,'Bootstrap_Recomputed':False,'Point_Metrics_Reconstructed_For_Exact_Content_Verification':True}
   save(self.rep/'S9_Reporting_Repair_Implementation.json',implementation)
   E.table(self.rep/'S9_Reporting_Repair_Required_Role_Coverage.csv',[{'Role':'ORDERING_DIAGNOSTIC','Evidence':pin(self.rep/'S9_Reporting_Ordering_Diagnostic.json'),'Status':'PASS'},{'Role':'ACTUAL_REPORTING_CODE_AND_PROVENANCE','Evidence':pin(self.rep/'S9_Reporting_Repair_Implementation.json'),'Status':'PASS'}])
   return {**result,'Ordering_Diagnostics':pin(self.rep/'S9_Reporting_Ordering_Diagnostic.json'),'Actual_Reporting_Implementation':spec['Repair_Code']}
 def ordered_reuse_table(path,rr):
  path=Path(path);rr=list(rr)
  if path.parent==new_ev and path.exists():
   candidate=E.csvbytes([{'Analysis_Label':LABEL,**r} for r in rr]);old=path.read_bytes()
   if candidate!=old:
    proof=compare_csv(old,candidate);proof.update(Analysis_Label=LABEL,Existing=pin(path));candidate_pin=write(effective/'diagnostics'/(path.stem+'_'+sha(candidate)[:16]+'_Candidate.csv'),candidate);proof['Candidate']=candidate_pin;proof_pin=save(effective/'diagnostics'/(path.stem+'_'+sha(candidate)[:16]+'_Comparison.json'),proof)
    need(proof['Status']=='PASS','GENUINE TABLE CONTENT CONFLICT; original preserved; inspect '+proof_pin['Path']);diagnostics.append({**proof,'Comparison_Evidence':proof_pin});print('Verified order-only difference; reusing exact saved bytes:',path.name,flush=True);return pin(path)
  return base_table(path,rr)
 def verify_with_reporting_roles(archive,hashes,hash_list_pin,required):
  roles={**required,'actual_reporting_implementation':'reports/S9_Reporting_Repair_Implementation.json','exact_value_ordering_diagnostic':'reports/S9_Reporting_Ordering_Diagnostic.json','reporting_role_coverage':'reports/S9_Reporting_Repair_Required_Role_Coverage.csv'}
  return base_archive_verify(archive,hashes,hash_list_pin,roles)
 E.table=ordered_reuse_table;E.verify_archive=verify_with_reporting_roles
 return E,ReportingSuccessor(),effective

def run(spec,mode):
 E,s,out=session(spec)
 try:
  if mode=='package':
   ok=s.package();need(ok,'S9 report/package checks did not all pass; inspect reporting-successor checks')
   pointers=sorted((out/'delivery_pointers').glob('Delivery_*.json'));need(pointers,'Missing delivered successor');pointer=json.loads(pointers[-1].read_bytes());receipt=json.loads(read(pointer['Completion']));read(pointer['Delivery']);read(pointer['Archive']);need(receipt['S9_Complete'] is True,'Successor completion is false')
   import zipfile
   with zipfile.ZipFile(pointer['Archive']['Path']) as z:need({'reports/S9_Reporting_Ordering_Diagnostic.json','reports/S9_Reporting_Repair_Implementation.json'}<=set(z.namelist()),'Reporting code/provenance missing from review ZIP')
   external=Path(pointer['Completion']['Path']).parent;addon=save(external/'S9_Reporting_Recovery_Receipt.json',{'Analysis_Label':LABEL,'Source_Run':spec['Source_Verification'],'Reporting_Recovery':out.as_posix(),'S9_Complete':True,'Original_Completion_And_Bootstrap_Preserved':True,'Reporting_Repair_Code':spec['Repair_Code'],'Specification':spec['Specification_Pin'],'Completion':pointer['Completion'],'Delivery':pointer['Delivery'],'Review_ZIP':pointer['Archive'],'Ordering_Diagnostic':pin(s.rep/'S9_Reporting_Ordering_Diagnostic.json'),'Bootstrap_Recomputed':False,'New_Model_Fits':0,'S10':'NOT RUN','Fairness':'NOT RUN'});print('REPORTING RECOVERY RECEIPT',json.dumps(addon),flush=True)
  elif mode=='status':s.status();return True
  else:raise ValueError('Only package/status allowed by this repair')
  s.status();return True
 except Exception as e:
  import traceback
  save(out/'failures'/('Reporting_Failure_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),{'Analysis_Label':LABEL,'Failure_Reason':str(e),'Traceback':traceback.format_exc(),'S9_Complete':False,'New_Model_Fits':0,'Bootstrap_Recomputed':False});print('S9 REPORTING RECOVERY FAIL:',str(e),flush=True);return False
