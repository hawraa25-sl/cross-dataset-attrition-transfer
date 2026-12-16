"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S8 packaging-only successor. Stdlib only: never imports a fitting engine or unpickles models.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import os,sys,json,hashlib,csv,io,gzip,uuid,zipfile
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
CHECKS={'IDENTITY_ENVIRONMENT','FITTING_ISOLATION_SEEDS_STOPPING','LOCKED_PREDICTIONS_SCHEMA','COMPENSATION_CATEGORIES','CALIBRATION_THRESHOLD','LABEL_JOIN_ORDER','METRIC_RECONSTRUCTION','RELOAD','CHECKPOINTS_WARNINGS_WORKLOAD'}
PRE={'S8_AUTHORITY','S8_ENVIRONMENT_CODE','S8_MATRIX_MEMBERSHIPS','S8_INHERITED','S8_INTEGRATION'}
def need(v,s):
 if not v:raise ValueError(s)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 path=Path(p['Path']);need(path.is_file(),'Missing exact required file: '+str(path));b=path.read_bytes();need(sha(b)==p['SHA256'],'Recorded SHA256 mismatch: '+str(path));return b
def write(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing successor artifact differs; preserve '+str(p));return pin(p)
 t=p.with_name('.write_'+p.name+'_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary artifact readback failed');os.replace(t,p);need(p.read_bytes()==b,'Published artifact readback failed');return pin(p)
def save(p,o):return write(p,jb({'Analysis_Label':LABEL,**o}))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def csvbytes(rr):
 rr=list(rr);fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Status'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,allow_nan=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
def safe_member(n):
 p=PurePosixPath(n);return not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n
class Pack:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.run=cfg['Run_ID'];self.fitting=self.root/'04_source_fitting'/self.run;self.evaluation=self.root/'06_evaluation'/self.run;self.ver=self.root/'09_verification'/self.run;self.out=self.ver/'packaging_successors'/cfg['Recovery_ID'];self.out.mkdir(parents=True,exist_ok=True);self.refs={};self.memo={};self.inventory={};self.units={};self.blockers=[];self.workers=int(cfg.get('Hash_Workers',8));need(1<=self.workers<=16,'Invalid hash concurrency');self.receipt=None
 def active(self):
  need(not list((self.fitting/'worker_locks').glob('*_ACTIVE.json')),'A scientific worker lock is active; no packaging release')
  proc=Path('/proc')
  if proc.is_dir():
   for d in proc.iterdir():
    if not d.name.isdigit() or int(d.name)==os.getpid():continue
    try:cmd=(d/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
    except (FileNotFoundError,PermissionError,ProcessLookupError):continue
    need(not (str(self.fitting/'code/supplementary_s8_worker_v1.py') in cmd),'Existing S8 worker is still alive; do not start a second package')
 def get(self,p,role):
  key=(p['Path'],p['SHA256'])
  if key not in self.memo:self.memo[key]=read(p)
  self.refs[role]=p;return self.memo[key]
 def obj(self,p,role):return json.loads(self.get(p,role))
 def anchor(self):
  self.active();self.prepin=self.cfg['Preparation'];self.pre=self.obj(self.prepin,'S8_PREEXECUTION_RELEASE');need(self.pre['Status']=='PASS' and {r['Check_ID'] for r in self.pre['Checks']}==PRE and all(r['Status']=='PASS' for r in self.pre['Checks']),'Preparation is not fully PASS');self.binding=self.pre['Base_Binding']
  for r in self.pre['Checks']:e=self.obj({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},r['Check_ID']);need(e['Status']=='PASS','Preparation supporting check failed')
  source_cfg=self.obj(self.binding['Configuration'],'ORIGINAL_S8_CONFIGURATION');need(source_cfg['Run_ID']==self.run and Path(source_cfg['Root']).resolve()==self.root.resolve(),'Wrong run/root');need(self.binding['S6']['SHA256']==self.cfg['S6_SHA256'] and self.binding['S7']['SHA256']==self.cfg['S7_SHA256'],'Governing receipts differ')
  for key in ['S6','S7','Spec','Memberships','Stopping','Seeds','Routes','Rank']:self.get(self.binding[key],key)
  for group in ['Code','Inputs']:
   for key,p in self.binding[group].items():self.get(p,group+'_'+key)
  self.s7=self.obj(self.binding['S7'],'S7_COMPLETION');need(self.s7['S7_Complete'] is True and not self.s7['Blockers'],'S7 completion invalid')
  for key in ['Artifact_Inventory','Review_ZIP','Final_Verification_Report','Prototype_Reuse_Register','Progress_Successor']:self.get(self.s7[key],'INHERITED_S7_'+key)
  self.spec=self.obj(self.binding['Spec'],'FROZEN_SPEC')
  self.dependencies={}
  implementation_pin=source_cfg['S6_Implementation'];s6=json.loads(self.get(self.binding['S6'],'S6'));need(implementation_pin['SHA256']==s6['Implementation_Binding']['SHA256'],'S6 implementation binding differs');implementation=self.obj(implementation_pin,'S6_IMPLEMENTATION')
  self.dependencies['released_s6_utilities.py']=implementation['S6_Tested_Utilities']['supplementary_s6_execution_utilities_v1.py'];self.dependencies['released_s5_rules.py']=self.spec['S5_Execution_Code']['supplementary_s5_rules_v1.py'];self.dependencies['released_s5_routing.py']=self.spec['S5_Execution_Code']['supplementary_s5_seed_routing_v1.py'];self.dependencies['released_s4_preprocessing.py']=self.spec['Tested_S4_Implementation']['Modules']['supplementary_nonlinear_preprocessing_v1.py'];self.dependencies['released_source_rank.py']=self.spec['Tested_S4_Implementation']['Rank_Dependency'];self.dependencies['registered_step5_metrics.py']=source_cfg['Metric_Implementation']
  for n,p in self.dependencies.items():self.get(p,'DEPENDENCY_'+n)
  for n,p in self.spec['Catalogs'].items():self.get(p,'CATALOG_'+n)
  for n,p in self.spec['Register_Successors'].items():self.get(p,'REGISTER_'+n)
  for n,p in {'FROZEN_FAMILY_POLICY':self.spec['Tested_S4_Implementation']['Policy'],'FROZEN_ENVIRONMENT':self.spec['S5_Environment'],'FROZEN_PLAN':self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged']}.items():self.get(p,n)
  self.matrix={r['Unit_ID']:r for r in rows(self.get(self.pre['Matrix'],'EXECUTION_MATRIX'))};need(len(self.matrix)==128,'Base matrix differs from 128 units');self.get(self.pre['Reuse_Crosswalk'],'S7_REUSE_CROSSWALK')
  self.groups={}
  for line in gzip.decompress(self.get(self.binding['Memberships'],'INHERITED_MEMBERSHIPS')).splitlines():r=json.loads(line);self.groups.setdefault(r['Membership_Group'],[]).append(r)
  self.fitindex={r['Fit_ID']:r for r in rows(self.get(self.binding['Inputs']['REGISTERED_FIT_INDEX'],'FIT_INDEX'))};self.targets=rows(self.get(self.binding['Inputs']['TARGET_REGISTER'],'TARGET_REGISTER'))
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   rr=[r for r in self.matrix.values() if r['Procedure_ID']==proc];oo=[r for r in rr if r['Fit_Scope']=='OUTER_SOURCE_REFIT'];ff=[r for r in rr if r['Fit_Scope']=='FULL_SOURCE'];need(len(oo)==15 and len(ff)==1 and {(int(r['Repetition']),int(r['Outer_Fold'])) for r in oo}=={(a,b) for a in [1,2,3] for b in [1,2,3,4,5]},'Incomplete registered 3x5/full matrix '+proc)
   for u in rr:need(u['Activation_Rule']=='ALWAYS' and u['Compensation']=='SOURCE_RANK','Out-of-scope registered unit')
  self.anchor_id=sha(jb({'Base_Binding':self.binding,'Recovery_Code':self.cfg['Code_Pin'],'Preparation':self.prepin,'Policy':'Observed SHA256 ledger; unchanged immutable completed files may reuse completed hash measurements when exact completion anchor and size/mtime_ns remain stable. Authority and completion anchors are freshly SHA256 checked each call.'}));p=save(self.out/'Packaging_Recovery_Binding.json',{'Original_S8_Binding':self.binding,'Recovery_Code':self.cfg['Code_Pin'],'Anchor_SHA256':self.anchor_id,'Scope':'Packaging only; numerical methods/code/outputs unchanged','Implementation_Change':'Required-artifact closure replaces recursive historical-file scan; bounded parallel hashing; durable 128-file inventory blocks; completed observed hash measurements reused only against unchanged anchor and file metadata','No_Training_Calibration_Threshold_Bootstrap_Or_Result_Recalculation':True});print('PACKAGING AUTHORITY PASS',json.dumps(p),flush=True);self.memo.clear();return p
 def stat(self,p):
  p=Path(p);need(p.is_file() and not p.is_symlink(),'Required file missing/unsafe: '+str(p));s=p.stat();return {'Bytes':s.st_size,'MTime_NS':s.st_mtime_ns}
 def verify_files(self,uid,expected):
  # expected = exact path -> pinned expected SHA256; every new measurement checks bytes.
  work=sorted(expected.items());signature=sha(jb({'Anchor':self.anchor_id,'Unit':uid,'Expected':work}));dest=self.out/'hash_progress'/uid/signature;dest.mkdir(parents=True,exist_ok=True);results=[];fresh=0;reused=0
  for start in range(0,len(work),128):
   part=work[start:start+128];cache=dest/('%05d.json'%(start//128));cached={}
   if cache.exists():
    c=json.loads(cache.read_bytes());need(c['Anchor']==self.anchor_id and c['Expected']==[list(p) for p in part],'Hash progress identity changed');cached={r['Path']:r for r in c['Measurements']}
   redo=[];kept=[]
   for path,expected_hash in part:
    old=cached.get(path);st=self.stat(path)
    if old and old['SHA256']==expected_hash and old['Source_Stat']==st:kept.append(old);reused+=1
    else:redo.append((path,expected_hash,st))
   def measure(item):
    path,h,st=item;p=pin(path);need(p['SHA256']==h,'Required artifact hash mismatch: '+path);need(self.stat(path)==st,'File changed while hashing: '+path);return {**p,'Source_Stat':st,'Observed_UTC':datetime.now(timezone.utc).isoformat(),'Measurement':'DIRECT_SHA256_OF_FILE_BYTES'}
   with ThreadPoolExecutor(max_workers=self.workers) as pool:new=list(pool.map(measure,redo))
   fresh+=len(new);combined={r['Path']:r for r in kept+new};measurements=[combined[p] for p,h in part]
   if not cache.exists():save(cache,{'Anchor':self.anchor_id,'Expected':[list(p) for p in part],'Measurements':measurements})
   elif redo:
    # Preserve the previous observation; write a versioned refreshed block plus pointer.
    refreshed=save(dest/('%05d_REFRESH_%s.json'%(start//128,uuid.uuid4().hex[:8])),{'Anchor':self.anchor_id,'Expected':[list(p) for p in part],'Measurements':measurements});save(self.out/'refresh_observations'/(uid+'_'+uuid.uuid4().hex[:8]+'.json'),{'Observation':refreshed})
   results+=measurements;print(uid,'hash progress',min(start+128,len(work)),'/',len(work),'fresh',fresh,'reused',reused,flush=True)
  for r in results:
   old=self.inventory.get(r['Path']);need(old is None or old['SHA256']==r['SHA256'],'Conflicting expected artifact hashes '+r['Path']);self.inventory[r['Path']]={**r,'Role':'REQUIRED_ARTIFACT_OR_CHECKPOINT','Hash_Basis':'OBSERVED_SHA256; durable observation reused only if immutable file metadata and completion anchor unchanged'}
  return results
 def unit(self,uid):
  u=self.matrix[uid];p=self.evaluation/uid/'S8_Unit_Completion.json';need(p.is_file(),'Missing unit completion: '+uid);cp=pin(p);r=self.obj(cp,'UNIT_COMPLETION_'+uid);need(r['Status']=='PASS' and r['Base_Binding']==self.binding,'Unit completion/binding mismatch '+uid);expected={};cprefs={}
  def add(pinrec):
   need(isinstance(pinrec,dict) and {'Path','SHA256'}<=set(pinrec),'Malformed required artifact reference');old=expected.get(pinrec['Path']);need(old is None or old==pinrec['SHA256'],'Conflicting artifact reference '+pinrec['Path']);expected[pinrec['Path']]=pinrec['SHA256']
  add(cp)
  for z in r['Required_Artifacts']:add(z)
  for key in ['Unit_ID','Procedure_ID','Family_Code','Source_Domain','Source_Target','External_Target','Configuration','Compensation','Fit_Scope','Nested_Scope_s']:need(r['Unit'][key]==u[key],'Unit role mismatch '+uid+' '+key)
  held=[];public=[];workload=None
  if r['Origin']=='INHERITED_S7_VERIFIED':
   need(uid in ['CB01_FULL','LG01_FULL'] and r['New_S8_Fits']==0,'Unapproved inherited unit');add(r['Source_Receipt']);s=json.loads(read(r['Source_Receipt']));need(s['Status']=='PASS' and all(c['Status']=='PASS' for c in s['Checks']),'Inherited S7 prototype failed')
   for z in s['Required_Artifacts']:add(z)
   for key in ['Final_Model','Selection','Threshold','Master_Predictions','Metrics','Performance_Table','Fitting_Receipt']:add(s[key])
   sf=json.loads(read(s['Fitting_Receipt']))
   for z in sf['Required_Artifacts']:add(z)
   public=[('Evaluation_Metrics.csv',s['Performance_Table']),('Selected_Candidate.json',s['Selection']),('Search_Comparison.csv',s['Search_Table'])];workload={'Unit_ID':uid,'Origin':'INHERITED_S7','New_S8_Fits':0};origin='COMPLETE_INHERITED'
  else:
   need(r['Origin']=='NEW_S8_EXECUTION' and uid not in ['CB01_FULL','LG01_FULL'] and {c['Check_ID'] for c in r['Checks']}==CHECKS and all(c['Status']=='PASS' for c in r['Checks']),'Unit mandatory checks incomplete '+uid)
   for c in r['Checks']:
    ep={'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};add(ep);record=json.loads(read(ep));need(record['Status']=='PASS','Unit check evidence is not PASS '+uid)
    def referenced(value):
     if isinstance(value,dict):
      if isinstance(value.get('Path'),str) and isinstance(value.get('SHA256'),str) and len(value['SHA256'])==64:add(value)
      for v in value.values():referenced(v)
     elif isinstance(value,list):
      for v in value:referenced(v)
    referenced(record.get('Observed',{}))
   fit=json.loads(read(r['Fitting_Receipt']));add(r['Fitting_Receipt']);need(fit['Binding']==r['Binding'],'Fitting/unit binding conflict')
   for z in fit['Required_Artifacts']:add(z)
   audit=json.loads(read(r['Actual_Fit_Evidence']));add(r['Actual_Fit_Evidence'])
   for category in ['Native','Preprocessing']:
    dedup={z['Checkpoint']['Path']:z for z in audit[category]}
    for z in dedup.values():cprefs[z['Checkpoint']['Path']]=z['Checkpoint']
   for z in audit['Context_Models']:cprefs[z['Checkpoint']['Path']]=z['Checkpoint'];add(z['Model']);add(z['Context_Details'])
   scores=rows(read(next(z for z in fit['Required_Artifacts'] if Path(z['Path']).name=='Candidate_Fold_Results.csv')))
   for z in scores:q=json.loads(z['Checkpoint']);cprefs[q['Path']]=q
   for q in cprefs.values():add(q)
   # Read only the bound checkpoint markers, in parallel; no recursive scan of old logs/temp runs.
   def commit(q):
    b=read(q);c=json.loads(b);i=c['Identity'];need(c['Status']=='COMMITTED' and c['Identity_SHA256']==sha(jb(i)) and i['Task']['Unit_ID']==uid and i['Bindings']==fit['Binding'],'Checkpoint identity mismatch '+q['Path']);need(set(c['Required'])<=set(c['Members']),'Checkpoint missing required member');members=[]
    for name,v in c['Members'].items():need(safe_member(name),'Unsafe checkpoint member');members.append({'Path':str(Path(q['Path']).parent/name),'SHA256':v['SHA256'],'Bytes':v['Bytes']})
    return members
   with ThreadPoolExecutor(max_workers=self.workers) as pool:
    for members in pool.map(commit,list(cprefs.values())):
     for q in members:add(q)
   if u['Fit_Scope']=='OUTER_SOURCE_REFIT':
    need(r['Source_Held_Out'] is not None,'Missing outer-heldout predictions');pp=r['Source_Held_Out']['Predictions'];add(pp);pred=rows(read(pp));held=[z['Row_ID'] for z in pred if z['Probability_Stream']=='CALIBRATED'];need(len(held)==len(set(held)),'Repeated heldout employee within unit')
   else:need(r['Source_Held_Out'] is None,'Full-source unit incorrectly has an outer-heldout population')
   workload={'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Family':u['Family_Code'],'Origin':'NEW_S8','Actual_Counts':audit['Actual_Counts'],'Calibration_Attempts':audit['Calibrator_Fit_Attempts'],'Calibrator_Fits_Completed':audit['Calibrator_Fits_Completed']};public=[('Evaluation_Metrics.csv',r['Metrics']),('Selected_Candidate.json',fit['Selection']),('Search_Comparison.csv',fit['Search']),('Calibration_Parameters.json',r['Calibration_Parameters']),('Verification_Report.csv',r['Verification_Report'])];origin='COMPLETE_NEW'
  # Closed journals are dependencies of actual attempt/reuse counts; inventory by this exact unit only.
  for jp in (self.fitting/uid/'journals').glob('*.jsonl'):q=pin(jp);add(q)
  measured=self.verify_files(uid,expected);result={'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Fit_Scope':u['Fit_Scope'],'Repetition':u['Repetition'] or 'NOT_APPLICABLE','Outer_Fold':u['Outer_Fold'] or 'NOT_APPLICABLE','Status':origin,'Completion':cp,'Public_Artifacts':public,'Workload':workload,'Required_File_Count':len(measured),'Verified_Checkpoint_Manifests':len(cprefs),'Held_Out_IDs':held};save(self.out/'unit_progress'/(uid+'.json'),{'Anchor':self.anchor_id,'Result':result});self.units[uid]=result;self.memo.clear();print('PACKAGING UNIT VERIFIED',uid,origin,'required files',len(measured),flush=True);return result
 def verify_units(self):
  self.anchor();self.units={};self.blockers=[]
  for index,uid in enumerate(self.matrix,1):
   try:self.unit(uid)
   except Exception as e:self.blockers.append({'Unit_ID':uid,'Reason':str(e)});save(self.out/'failures'/(uid+'_'+uuid.uuid4().hex[:8]+'.json'),{'Unit_ID':uid,'Status':'BLOCKED','Reason':str(e),'Models_Retrained':False});print('PACKAGING BLOCKER',uid,str(e),flush=True)
   print('Durable unit progress:',index,'/128; verified',len(self.units),'; blockers',len(self.blockers),flush=True)
  status=save(self.out/'Required_Artifact_Verification_Status.json',{'Anchor':self.anchor_id,'Verified_Unit_Count':len(self.units),'Blockers':self.blockers,'Observed_Hash_Ledger_Files':len(self.inventory),'Unit_Progress_Folder':str(self.out/'unit_progress'),'Models_Retrained':False,'S8_Complete':False});return status
 def coverage(self):
  result=[];byproc=[];ready=len(self.units)==128 and not self.blockers
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   required=[u for u in self.matrix.values() if u['Procedure_ID']==proc];observed=[self.units[u['Unit_ID']] for u in required if u['Unit_ID'] in self.units];outer=[r for r in observed if r['Fit_Scope']=='OUTER_SOURCE_REFIT'];full=[r for r in observed if r['Fit_Scope']=='FULL_SOURCE'];byproc.append({'Procedure_ID':proc,'Outer_Complete':len(outer),'Outer_Required':15,'Full_Complete':len(full),'Full_Required':1,'New_Units':sum(r['Status']=='COMPLETE_NEW' for r in observed),'Inherited_Units':sum(r['Status']=='COMPLETE_INHERITED' for r in observed)})
   if len(outer)!=15:continue
   exemplar=required[0];target=next(t for t in self.targets if t['Cohort']==('IBM' if exemplar['Source_Domain']=='IBM' else 'HR_Primary'))
   for rep in [1,2,3]:
    seen=[]
    for u in [r for r in required if r['Fit_Scope']=='OUTER_SOURCE_REFIT' and int(r['Repetition'])==rep]:
     fitid=u['LR_Primary_Parent_ID']+'_r'+u['Repetition']+'_f'+u['Outer_Fold'];idx=self.fitindex[fitid];records=self.groups[idx['Membership_Group']];expected=records[0]['Source_Held_Out_IDs'];actual=self.units[u['Unit_ID']]['Held_Out_IDs'];need(sha(jb(expected))==idx['Source_Held_Out_Order_SHA256'] and actual==expected,'Saved outer-heldout order differs '+u['Unit_ID']);seen+=actual
    need(len(seen)==len(set(seen))==int(target['Eligible_N']) and sha(jb(sorted(seen)))==target['Eligible_ID_Set_SHA256'],'Observed repetition coverage differs '+proc);result.append({'Procedure_ID':proc,'Repetition':rep,'Folds':5,'Unique_Employees':len(seen),'Every_Employee_Exactly_Once':True,'Status':'PASS'})
  return ready and len(result)==24,byproc,result
 def copy_public(self,payload,name,p):
  need(safe_member(name),'Unsafe payload name');return write(payload/name,read(p))
 def finalize(self):
  self.active();need(hasattr(self,'matrix'),'Run verification first');self.anchor();need(self.units,'No verified unit observations available');coverage_ok,byproc,coverage=self.coverage();new=sum(r['Status']=='COMPLETE_NEW' for r in self.units.values());inherited=sum(r['Status']=='COMPLETE_INHERITED' for r in self.units.values());ready=coverage_ok and new==126 and inherited==2 and not self.blockers
  # Freshly recheck completion anchors so cached observations cannot be attached to another execution.
  for r in self.units.values():read(r['Completion'])
  expected=set(self.matrix);top=[p for p in self.fitting.iterdir() if p.is_dir() and p.name not in ['code','worker_locks'] and not p.name.startswith('.')];need(all(p.name in expected for p in top),'Unregistered source-fitting unit directory exists; inspect before release')
  release=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];folder=self.out/'releases'/release;payload=folder/'payload';payload.mkdir(parents=True,exist_ok=False);checks=[]
  def check(cid,status,observed,reason=''):
   p=save(folder/'checks'/(cid+'.json'),{'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Anchor':self.anchor_id});checks.append({'Check_ID':cid,'Status':status,'Evidence_Path':p['Path'],'Evidence_SHA256':p['SHA256'],'Failure_Reason':reason})
  for c in self.pre['Checks']:read({'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']});checks.append({k:v for k,v in c.items() if k!='Observed'})
  check('S8_UNIT_EXECUTION_COVERAGE','PASS' if ready else 'BLOCKED',{'New':new,'Inherited':inherited,'Required':128,'By_Procedure':byproc},'Required unit evidence incomplete' if not ready else '')
  check('S8_OBSERVED_HELD_OUT_COVERAGE','PASS' if coverage_ok else 'BLOCKED',coverage,'Required outer evidence incomplete' if not coverage_ok else '')
  check('S8_REGISTERED_SCOPE_ONLY','PASS',{'Verified_Unit_IDs':list(self.units),'Observed_Fitting_Directories':len(top),'Conditional_Fairness_S9':'NOT RUN'})
  check('S8_REQUIRED_ARTIFACT_HASHES','PASS' if ready else 'BLOCKED',{'Observed_Or_Validly_Reused_Hash_Measurements':len(self.inventory),'Policy':'Every measurement originates in direct SHA256 file reading. Durable completed measurements are reused only under unchanged completion/authority anchor and size/mtime_ns for immutable files. Original observation timestamps remain recorded. All completion anchors freshly rechecked before release.','Hash_Progress_Folder':str(self.out/'hash_progress'),'Blockers':self.blockers},'Required unit evidence incomplete' if not ready else '')
  self.copy_public(payload,'S8_Preexecution_Release.json',self.prepin);self.copy_public(payload,'S8_Execution_Matrix.csv',self.pre['Matrix']);self.copy_public(payload,'S8_Prototype_Reuse_Crosswalk.csv',self.pre['Reuse_Crosswalk']);self.copy_public(payload,'Original_S8_Configuration.json',self.binding['Configuration']);self.copy_public(payload,'Packaging_Recovery_Code.py',self.cfg['Code_Pin'])
  for n,p in self.binding['Code'].items():self.copy_public(payload,'original_code/'+n,p)
  for n,p in getattr(self,'dependencies',{}).items():self.copy_public(payload,'dependencies/'+n,p)
  save(payload/'Packaging_Recovery_Policy.json',{'Original_Interrupted_Job':self.cfg['Original_Interrupted_Job'],'Original_Packaging_Completion':'UNCONFIRMED; records unavailable in diagnostic','Scientific_Methods_And_Code_Changed':False,'Recovery':'Required-artifact closure, bounded parallel hashing and durable incremental observations; no recursive scan of unrelated historical/temp files','Cache_Policy':'Prior directly observed SHA256 checks may be reused for unchanged immutable files under identical source-completion anchors and matching file size/mtime_ns; observation times remain explicit. Any mismatch requires fresh bytes and blocks on recorded-hash disagreement.','Required_Checkpoint_Payloads':'Included in exact reference inventory and verified by byte hashes; private bytes stay on Drive','S7_Inherited_States':'Use recorded completed S7 evidence and unchanged fitted model/prediction artifacts; not new S8 fitting','Model_Training_Probability_Threshold_Metric_Bootstrap_Recalculation':False})
  status=[]
  for uid,u in self.matrix.items():
   r=self.units.get(uid);status.append({'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Fit_Scope':u['Fit_Scope'],'Repetition':u['Repetition'] or 'NOT_APPLICABLE','Outer_Fold':u['Outer_Fold'] or 'NOT_APPLICABLE','Observed_Status':r['Status'] if r else 'BLOCKED_MISSING_VERIFIED_EVIDENCE','Completion':r['Completion'] if r else None})
  write(payload/'S8_Unit_Status.csv',csvbytes(status));write(payload/'S8_Procedure_Coverage.csv',csvbytes(byproc));write(payload/'S8_Observed_Held_Out_Coverage.csv',csvbytes(coverage or [{'Status':'BLOCKED'}]));save(payload/'S8_Actual_Workload.json',{'Units':[r['Workload'] for r in self.units.values()],'Inherited_S7_Fits_Are_New_S8_Fits':False});save(payload/'S8_Governing_References.json',{'References':self.refs,'Private_Artifact_Bytes_In_Review':False,'Required_Artifact_Closure':'All current completed-unit required outputs, fitting receipts/dependencies, referenced per-fit checkpoint manifests and their payloads, closed unit journals; dependencies not duplicated by recursive historical scans'})
  for uid,r in self.units.items():
   for name,p in r['Public_Artifacts']:self.copy_public(payload,'units/'+uid+'/'+name,p)
  # Include every known reference without claiming its hash was freshly observed here.
  inventory=[{**r,'Role':'VERIFIED_REQUIRED_ARTIFACT'} for r in self.inventory.values()]
  for role,p in self.refs.items():
   if p['Path'] not in self.inventory:inventory.append({**p,'Role':role,'Hash_Basis':'PINNED_REFERENCE_VERIFIED_DURING_AUTHORITY_OR_UNIT_REVIEW'})
  inv=write(payload/'S8_Artifact_Inventory.csv',csvbytes(inventory));report=write(payload/'S8_Verification_Report_Prepackaging.csv',csvbytes(checks));previous=rows(read(self.s7['Progress_Successor']));need(len([r for r in previous if r['Phase']=='S8'])==1,'Missing unique S8 progress row');pending=[]
  for row in previous:
   r=dict(row)
   if r['Phase']=='S8':r['Status']='EXECUTION_COMPLETE_DELIVERY_PENDING' if ready else 'BLOCKED';r['Evidence']=json.dumps({'Report':report,'Inventory':inv})
   pending.append(r)
  write(payload/'S8_Progress_Pending_Delivery.csv',csvbytes(pending));save(payload/'S8_Packaging_Status.json',{'S8_Complete':False,'Execution_And_Artifact_Ready':ready,'Delivery':'PENDING_ARCHIVE_READBACK','Blockers':self.blockers,'Limitations':['Full-source and refit scopes remain separate','Overlapping refits are not independent employees','Raw probability streams diagnostic','Threshold OOF is source optimization evidence','Supplementary procedure comparison does not replace primary LR findings','S9 comparisons/uncertainty, conditional and fairness analyses NOT RUN']})
  hashrows=[{'Member_Path':p.relative_to(payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.rglob('*')) if p.is_file()];hp=save(payload/'S8_Payload_SHA256.json',{'Members':hashrows,'Excluded':'This hash list and external archives/packaging/completion records'});archive=self.out/'archives'/('S8_PACKAGE_RECOVERY_'+release+'_Review.zip');archive.parent.mkdir(exist_ok=True)
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
   for p in sorted(payload.rglob('*')):
    if p.is_file():need(not p.is_symlink(),'Symlink in payload');z.write(p,p.relative_to(payload).as_posix())
  with zipfile.ZipFile(archive) as z:
   names=z.namelist();expected={r['Member_Path'] for r in hashrows}|{'S8_Payload_SHA256.json'};need(len(names)==len(set(names))==len(expected) and set(names)==expected and all(safe_member(n) for n in names) and z.testzip() is None,'Archive coverage/path/CRC failure')
   for r in hashrows:need(sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==r['Bytes'],'Archive member hash failure')
  ap=pin(archive);check('S8_PACKAGES','PASS',{'Archive':ap,'Member_Count':len(expected),'Review_Predictions_Memberships_Models_Checkpoint_Payloads':False,'Archive_Hash_Recorded_Externally':True});complete=ready and all(c['Status']=='PASS' for c in checks);external=folder/'external';final=write(external/'Supplementary_Nonlinear_S8_Verification_Report.csv',csvbytes(checks));progress=[]
  for row in previous:
   r=dict(row)
   if r['Phase']=='S8':r['Status']='COMPLETE' if complete else 'BLOCKED';r['Evidence']=json.dumps({'Verification':final,'Archive':ap,'Inventory':inv})
   progress.append(r)
  pg=write(self.root/'01_governance'/self.run/'packaging_successors'/self.cfg['Recovery_ID']/release/'Supplementary_Nonlinear_Phase_Progress_Register_S8.csv',csvbytes(progress));self.receipt=save(external/'Supplementary_Nonlinear_S8_Completion_Receipt.json',{'Run_ID':self.run,'Recovery_ID':self.cfg['Recovery_ID'],'S8_Complete':complete,'Counts':{'COMPLETE_NEW':new,'COMPLETE_INHERITED':inherited,'BLOCKED':128-len(self.units)},'By_Procedure':byproc,'Mandatory_Checks':checks,'Blockers':self.blockers,'Original_S8_Binding':self.binding,'Preparation':self.prepin,'Review_ZIP':ap,'Artifact_Inventory':inv,'Payload_Hash_List':hp,'Final_Verification_Report':final,'Progress_Successor':pg,'Hash_Progress':str(self.out/'hash_progress'),'Packaging_Recovery_Code':self.cfg['Code_Pin'],'Models_Retrained':False,'Probabilities_Calibration_Thresholds_Metrics_Intervals_Recalculated':False,'Original_Records_Modified':False,'S9':'NOT RUN','Conditional_Fairness_Analyses':'NOT RUN','Post_Packaging_Records':'Final report/progress, package check, completion and delivery receipts are external to the immutable payload. Hash list excludes itself. Archive hash is recorded externally.'});delivery=save(external/'S8_External_Delivery_Receipt.json',{'Run_ID':self.run,'S8_Complete':complete,'Completion_Receipt':self.receipt,'Review_ZIP':ap,'Archive_Readback':'PASS','S9':'NOT RUN'});pointer=save(self.out/'delivery_pointers'/('Delivery_'+release+'.json'),{'Completion':self.receipt,'Delivery':delivery,'Review_ZIP':ap,'S8_Complete':complete});self.delivery=delivery;print('S8 COMPLETE:',complete,flush=True)
  for c in checks:print(c['Check_ID'],c['Status'],c.get('Failure_Reason',''),flush=True)
  print(json.dumps({'Completion':self.receipt,'Delivery':delivery,'Archive':ap,'Final_Report':final,'Inventory':inv,'Progress':pg,'Pointer':pointer},indent=2),flush=True);return self.receipt
