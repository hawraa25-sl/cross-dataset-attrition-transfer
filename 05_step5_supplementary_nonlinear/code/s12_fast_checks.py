"""Schema-aware saved-evidence checks. No predictive fitting or resampling."""
from s12_evidence import *
from s12_checkpoint_history import current_records,entries as history_entries
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import OrderedDict
import threading

S7_CHECKS={'SEARCH_COVERAGE_SELECTION','FITTING_ISOLATION','SEED_ROUTES','STOPPING_ITERATIONS','COMPENSATION_PREPROCESSING','CALIBRATION_THRESHOLD','PREDICTION_LOCK_ALIGNMENT','RELOAD_AGREEMENT','EXTERNAL_METRIC_READBACK','CHECKPOINT_RECOVERY','WARNINGS_WORKLOAD'}
S8_CHECKS={'IDENTITY_ENVIRONMENT','FITTING_ISOLATION_SEEDS_STOPPING','LOCKED_PREDICTIONS_SCHEMA','COMPENSATION_CATEGORIES','CALIBRATION_THRESHOLD','LABEL_JOIN_ORDER','METRIC_RECONSTRUCTION','RELOAD','CHECKPOINTS_WARNINGS_WORKLOAD'}

def identity(pid):
 try:
  r=Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()
  return None if r[0]=='Z' else {'PID':pid,'Start':r[19],'Boot':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (FileNotFoundError,PermissionError,ProcessLookupError):return None

def read_once(p):
 f=Path(p['Path']);a=f.stat();h=hashlib.sha256();parts=[]
 with f.open('rb') as stream:
  for b in iter(lambda:stream.read(1024*1024),b''):h.update(b);parts.append(b)
 raw=b''.join(parts);z=f.stat();need(a.st_size==z.st_size==len(raw) and a.st_mtime_ns==z.st_mtime_ns,'Evidence changed while reading '+str(f))
 if p.get('SHA256'):need(h.hexdigest()==p['SHA256'],'Evidence SHA256 mismatch '+str(f))
 return raw,{'Path':str(f),'SHA256':h.hexdigest(),'Bytes':len(raw)}

class Reader:
 def __init__(self,workers=8):self.pool=ThreadPoolExecutor(max_workers=workers);self.lock=threading.Lock();self.cache=OrderedDict();self.limit=192
 def future(self,p):
  key=(p['Path'],p.get('SHA256'))
  with self.lock:
   if key not in self.cache:self.cache[key]=self.pool.submit(read_once,dict(p))
   self.cache.move_to_end(key);f=self.cache[key]
   while len(self.cache)>self.limit:self.cache.popitem(last=False)
   return f
 def raw(self,p):return self.future(p).result()[0]
 def obj(self,p):return json.loads(self.raw(p))
 def close(self):self.pool.shutdown(wait=True)

def require_false(value,key,label):
 need(key in value and value[key] is False,'Missing or non-false required '+key+' in '+label)
 for other in ['External_Outcomes_Read','HR_Outcomes_Read','External_Outcomes_Used']:
  if other in value:need(value[other] is False,'Conflicting outcome-read flag '+other+' in '+label)

def header(u,reader):
 uid=u['Unit_ID'];up=json.loads(u['Evidence']);d=reader.obj(up);need(d['Status']=='PASS' and d['Unit']['Unit_ID']==uid,'Unit completion identity/status differs '+uid);inherited=d.get('Origin')=='INHERITED_S7_VERIFIED'
 if inherited:
  need(uid in ['CB01_FULL','LG01_FULL'] and u['Phase']=='S8','Unregistered inherited procedure');d=reader.obj(d['Source_Receipt']);need(d['Status']=='PASS' and d['Unit']['Unit_ID']==uid,'S7 source completion differs')
 fp=d['Fitting_Receipt'];fit=reader.obj(fp);need(fit['Status']=='FITTING_AND_PREDICTION_LOCK_COMPLETE','Source fitting receipt incomplete '+uid);lp=fit['Prediction_Lock'];lock=reader.obj(lp)
 if inherited:
  require_false(fit,'HR_Outcomes_Read','S7 fitting receipt '+uid);require_false(lock,'HR_Outcomes_Read','S7 prediction lock '+uid);require_false(lock,'HR_Outcomes_Columns_Saved','S7 prediction lock '+uid);schema='S7_INHERITED_HR_LOCK';fitfield='HR_Outcomes_Read';auditfield='HR_Outcomes_Read';lockfield='HR_Outcomes_Read';columns='HR_Outcomes_Columns_Saved'
 elif u['Phase']=='S8':
  require_false(fit,'External_Outcomes_Read','S8 fitting receipt '+uid);require_false(lock,'External_Outcomes_Read','S8 prediction lock '+uid);require_false(lock,'External_Outcome_Columns_Saved','S8 prediction lock '+uid);schema='S8_EXTERNAL_LOCK';fitfield='External_Outcomes_Read';auditfield='External_Outcomes_Read';lockfield='External_Outcomes_Read';columns='External_Outcome_Columns_Saved'
 else:
  need(u['Phase']=='S10','Unexpected persistence phase');require_false(lock,'External_Outcomes_Read','S10 prediction lock '+uid);require_false(lock,'External_Outcome_Columns_In_Prediction_File','S10 prediction lock '+uid);schema='S10_EXPLICIT_AUDIT_AND_EXTERNAL_LOCK';fitfield='NOT_A_FIT_RECEIPT_FIELD_IN_REGISTERED_S10_SCHEMA';auditfield='External_Outcomes_Used';lockfield='External_Outcomes_Read';columns='External_Outcome_Columns_In_Prediction_File'
 model=fit['Final_Model'] if 'Final_Model' in fit else fit['Model'];pred=fit['Master_Predictions'] if 'Master_Predictions' in fit else fit['Predictions'];need(lock['Model']==model and lock['Predictions']==pred,'Prediction lock/model/prediction pins differ '+uid);ap=fit.get('Actual_Fit_Evidence') or fit.get('Audit');need(ap,'Missing actual fitting audit '+uid)
 return {'Unit':u,'Completion':up,'Source_Completion':d,'Fitting_Receipt':fp,'Fit':fit,'Lock_Pin':lp,'Lock':lock,'Audit_Pin':ap,'Inherited':inherited,'Schema':schema,'Fit_Read_Field':fitfield,'Audit_Read_Field':auditfield,'Lock_Read_Field':lockfield,'Columns_Field':columns}

def journal_summary(journal_paths,reader):
 counts={(m,r,e):0 for m in ['SYNTHETIC','SUBSTANTIVE'] for r in ['PREPROCESS','NATIVE_MODEL','CALIBRATED_CONTEXT','CANDIDATE_FOLD'] for e in ['START','SUCCESS','FAIL','REUSE']};phases=Counter();native={};prep={};events={};interrupted=0;pins_out=[]
 for start in range(0,len(journal_paths),8):
  group=journal_paths[start:start+8];futures=[reader.future({'Path':str(p)}) for p in group]
  for path,future in zip(group,futures):
   raw,p=future.result();pins_out.append(p)
   for line in raw.splitlines():
    try:r=json.loads(line)
    except (ValueError,UnicodeDecodeError):interrupted+=1;continue
    if r.get('Event')=='INTERRUPTED_JOURNAL_LINE':interrupted+=1
    ev=r.get('Event');mode=r.get('Mode');role=r.get('Role');key=(mode,role,ev)
    if key in counts:counts[key]+=1
    if role=='NATIVE_MODEL' and mode in ['SYNTHETIC','SUBSTANTIVE'] and ev in ['START','SUCCESS','FAIL','REUSE']:phases[(mode,r.get('Phase'),ev)]+=1
    if ev in ['NATIVE_EVIDENCE','PREPROCESS_EVIDENCE']:
     target=native if ev=='NATIVE_EVIDENCE' else prep;e=r['Evidence'];target[e['Checkpoint']['Path']]=e
    elif ev=='FROZEN_FIT_EVENT':events[r['Evidence']['Event_ID']]=r['Evidence']
 result={}
 for mode in ['SYNTHETIC','SUBSTANTIVE']:
  c={role:{ev:counts[(mode,role,ev)] for ev in ['START','SUCCESS','FAIL','REUSE']} for role in ['PREPROCESS','NATIVE_MODEL','CALIBRATED_CONTEXT','CANDIDATE_FOLD']};c['Native_By_Phase']={phase:{ev:phases[(mode,phase,ev)] for ev in ['START','SUCCESS','FAIL','REUSE']} for phase in ['CANDIDATE_MODEL','PILOT_MODEL','FIXED_REFIT_MODEL']};c['Interrupted_Journal_Lines']=interrupted;result[mode]=c
 return result,native,prep,events,pins_out

def verify_unit(o,h,reader,engine,root):
 u=h['Unit'];uid=u['Unit_ID'];anchor={'Configuration':o.config,'Dependency_Check':o.checks['S12_DEPENDENCIES'],'Unit_Completion':h['Completion'],'Verifier_Code':engine['Code']};saved=root/'units'/(uid+'.json')
 if saved.exists():
  r=obj(pin(saved));need(r['Anchor']==anchor and r['Status']=='PASS','Cached unit identity differs '+uid);return r,pin(saved)
 a=reader.obj(h['Audit_Pin']);require_false(a,h['Audit_Read_Field'],'actual fitting audit '+uid)
 if u['Phase']=='S10':need(a['Status']=='PASS' and a['Native_Roles']==40 and a['No_Search'] is True and a['External_Isolation']=='PASS','Conditional isolation/search audit failed '+uid)
 folder=Path(h['Fitting_Receipt']['Path']).parent/'journals';journals=sorted(folder.glob('*.jsonl'));need(journals,'No fitting journals '+uid);counts,native,prep,events,journalpins=journal_summary(journals,reader);need(counts==a.get('Actual_Counts',a.get('Counts')),'Journal/workload reconstruction differs '+uid)
 for observed,field in [(native,'Native'),(prep,'Preprocessing')]:
  bound={r['Checkpoint']['Path']:r for r in a.get(field,[])};need(observed and set(observed)==set(bound) and all(hb(jb(observed[k]))==hb(jb(bound[k])) for k in bound),'Full journal/audit event mismatch '+field+' '+uid)
 for event in a.get('Fit_Events',[]):need(event['Event_ID'] in events and hb(jb(events[event['Event_ID']]))==hb(jb(event)),'Bound frozen-fit event mismatch '+uid)
 technical=[]
 if u['Phase']=='S8':
  checks=h['Source_Completion']['Checks'];expected=S7_CHECKS if h['Inherited'] else S8_CHECKS;need({c['Check_ID'] for c in checks}==expected and len(checks)==len(expected) and all(c['Status']=='PASS' for c in checks),'Missing/failed registered technical checks '+uid)
  for c in checks:
   p={'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};q=reader.obj(p);need(q['Status']=='PASS','Technical evidence not PASS '+uid);technical.append(p)
 contexts={}
 for c in a.get('Context_Models',a.get('Contexts',[])):
  if c.get('Context_Details'):detail=reader.obj(c['Context_Details']);parent=detail['Source_IDs'];forbidden=detail['Forbidden_IDs']
  else:detail=reader.obj(c.get('Commit',c.get('Checkpoint')))['Identity']['Details'];parent=detail['Parent_IDs'];forbidden=detail['Forbidden_IDs']
  need(not set(parent)&set(forbidden),'Source/forbidden context overlap '+uid);contexts[c['Layer']]={'Parent':set(parent),'Forbidden':set(forbidden)}
 need(set(contexts)=={'FINAL','THRESHOLD_0','THRESHOLD_1','THRESHOLD_2','THRESHOLD_3'},'Missing actual calibrated context '+uid);source=contexts['FINAL']['Parent'];held=[source-contexts['THRESHOLD_'+str(i)]['Parent'] for i in range(4)];need(Counter(x for group in held for x in group)==Counter(source),'Threshold-heldout partition coverage differs '+uid)
 # Check actual journal fitting memberships too, including S10 events not duplicated inside its audit.
 for event in events.values():
  task=event['Task'];branch=task['Branch'];context=contexts.get(branch,contexts['FINAL']);need(task['Unit_ID']==uid and event['Synthetic'] is False and event['Forbidden_Overlap_N']==0 and set(event['Training_IDs'])<=source and not set(event['Training_IDs'])&context['Forbidden'] and not set(event.get('Stopping_Validation_IDs',[]))&context['Forbidden'],'Actual journal fitting/stopping isolation failed '+uid)
 records=list(current_records(o,a,h['Audit_Pin'],'Native'))
 for offset in range(0,len(records),24):
  group=records[offset:offset+24];futures=[reader.future(r['Checkpoint']) for r in group]
  for n,future in zip(group,futures):
   cp=json.loads(future.result()[0]);detail=cp['Identity']['Details'];context=contexts.get(n['Task']['Branch'],contexts['FINAL']);need(set(detail['Training_IDs'])<=source and not set(detail['Training_IDs'])&context['Forbidden'] and not set(detail.get('Stopping_IDs',[]))&context['Forbidden'],'Native checkpoint training/stopping isolation differs '+uid)
 for role in ['Native','Preprocessing']:
  for r in a.get(role,[]):
   need(r['Forbidden_Overlap_N']==0,'Recorded forbidden overlap '+uid)
   if role=='Native':need(r['Seed']==r['Expected_Seed'],'Native seed differs '+uid)
 if u['Phase']=='S10':need(len(native)==40 and not any(r['Phase']=='CANDIDATE_MODEL' for r in native.values()),'Conditional candidate-search scope differs '+uid)
 schema={'Unit_ID':uid,'Schema':h['Schema'],'Fit_Read_Field':h['Fit_Read_Field'],'Audit_Read_Field':h['Audit_Read_Field'],'Lock_Read_Field':h['Lock_Read_Field'],'Outcome_Columns_Field':h['Columns_Field'],'Audit_Read_Value':False,'Lock_Read_Value':False,'Outcome_Columns_Saved':False,'Fitting_Receipt':h['Fitting_Receipt'],'Prediction_Lock':h['Lock_Pin'],'Actual_Audit':h['Audit_Pin'],'Status':'OBSERVED_EXPLICIT_FALSE_FIELDS; NO_MISSING_FIELD_DEFAULTS'}
 auditrow={'Unit_ID':uid,'Status':'PASS','Evidence':h['Completion'],'Fitting_Receipt':h['Fitting_Receipt'],'Actual_Fit_Audit':h['Audit_Pin'],'Prediction_Lock':h['Lock_Pin'],'Prior_Reload_Checks_Reused':True,'State_Identity_Closure':'Existing passed S12_DEPENDENCIES; no rescan','No_Deserialization':True,'Schema':h['Schema'],'Verification_Engine':engine['Code']}
 workload={'Unit_ID':uid,'Phase':u['Phase'],'Current_Bound_Journal_Counts':counts,'Native_Start':counts['SUBSTANTIVE']['NATIVE_MODEL']['START'],'Native_Success':counts['SUBSTANTIVE']['NATIVE_MODEL']['SUCCESS'],'Native_Reuse':counts['SUBSTANTIVE']['NATIVE_MODEL']['REUSE'],'Native_Fail':counts['SUBSTANTIVE']['NATIVE_MODEL']['FAIL'],'Scope':'All bound journal events retained, including failures/reuses and historical recovery events. No new fitting or independent repeat.','Actual_Audit':h['Audit_Pin']}
 r={'Analysis_Label':LABEL,'Status':'PASS','Anchor':anchor,'Recorded_UTC':datetime.now(timezone.utc).isoformat(),'Audit_Row':auditrow,'Schema_Row':schema,'Workload_Row':workload,'Journal_Bindings':[{'Unit_ID':uid,'Authority_Actual_Audit':h['Audit_Pin'],'Derivation':'Single-pass journal counts and full event bodies match bound audit',**p} for p in journalpins],'Technical_Checks_Reused':technical};p=save(saved,r);return r,p

def persistence(o,engine,reader):
 s=o.state();o.require('S12_DEPENDENCIES');units=[r for r in rows(read(s['Matrix'])) if r['Status']!='NOT_ACTIVATED'];need(len(units)==144 and len({r['Unit_ID'] for r in units})==144,'Registered completed144-unit scope differs');root=Path(engine['Binding']['Path']).parent;history_entries(o)
 headers=[]
 print('Preflighting all144 completion/lock schemas before heavy persistence checks.',flush=True)
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i,future in enumerate(as_completed([pool.submit(header,u,reader) for u in units]),1):headers.append(future.result());print('S12 lock schema preflight',i,'/144',headers[-1]['Unit']['Unit_ID'],headers[-1]['Schema'],flush=True)
 results=[]
 with ThreadPoolExecutor(max_workers=2) as pool:
  for i,future in enumerate(as_completed([pool.submit(verify_unit,o,h,reader,engine,root) for h in headers]),1):r,p=future.result();results.append((r,p));print('S12 persistence unit',i,'/144',r['Audit_Row']['Unit_ID'],'PASS; checkpoint saved',flush=True)
 results.sort(key=lambda x:x[0]['Audit_Row']['Unit_ID']);ap=table(o.out/'S12_Execution_Identity_Isolation_Reload_Audit.csv',[r['Audit_Row'] for r,p in results]);table(o.out/'S12_Reconciled_Actual_Fit_Journal_Bindings.csv',[j for r,p in results for j in r['Journal_Bindings']]);table(o.out/'S12_Actual_Workload_And_Recovery_Summary.csv',[r['Workload_Row'] for r,p in results]);schema=table(root/'S12_Persistence_Schema_Crosswalk.csv',[r['Schema_Row'] for r,p in results]);index=table(root/'S12_Persistence_Unit_Checkpoint_Index.csv',[{'Unit_ID':r['Audit_Row']['Unit_ID'],'Status':'PASS','Observation':p} for r,p in results]);return {'Audit':ap,'Completed_Procedures':144,'No_Independent_Training_Repeat':True,'Previous_Warnings_And_Recovery_Records_Preserved':True,'Original_Training_Environment_Retained_In_Bindings':True,'Existing_Dependency_Gate_Reused':o.checks['S12_DEPENDENCIES'],'Verifier_Addendum':engine,'Schema_Crosswalk':schema,'Unit_Checkpoint_Index':index,'Missing_Outcome_Fields_Defaulted_To_False':False,'New_Model_Fits':0}

def main(request_path):
 request_path=Path(request_path);request=obj(pin(request_path));cfg=request['Configuration'];mode=request['Mode'];need(mode in ['checks','reports'],'Only checks/reports supported; no training/bootstrap/dependency-scan mode');out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];need(cfg['Run_ID']=='S12_FINAL_20261124_v7_phase5relocation','Exact saved v7 required');engine=request['Verifier_Addendum'];need(hb(Path(__file__).read_bytes())==engine['Code']['SHA256'],'Actual checks-reader code differs');binding=obj(engine['Binding']);need(binding['Code']==engine['Code'],'Checks-reader binding differs');who=identity(os.getpid());need(who,'Linux process identity unavailable');lock=out/'S12_Exclusive_Worker.json';record={**who,'Mode':mode,'Request':pin(request_path),'Verifier_Addendum':engine}
 if lock.exists():
  old=obj(pin(lock));live=identity(old['PID']);need(live is None or any(live[k]!=old[k] for k in ['Start','Boot']),'Existing verifier remains active; do not duplicate');put(out/'expired_locks'/('checks_'+hb(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x') as f:json.dump(record,f)
 reader=Reader(8)
 try:
  for name,p in cfg['Code'].items():read(p);need(hb(Path(__file__).with_name(name).read_bytes())==p['SHA256'],'Original v7 source changed '+name)
  o=Final(cfg);o.request_pin=pin(request_path);need(binding['Original_Configuration']==o.config,'Checks-reader original configuration mismatch');o.require('S12_DEPENDENCIES');need(obj(o.checks['S12_DEPENDENCIES'])['Observed']['Complete'] is True,'Dependency gate not completed')
  if mode=='checks':
   result={}
   if 'S12_PERSISTENCE' in o.checks and obj(o.checks['S12_PERSISTENCE'])['Status']=='PASS':result['Persistence']=obj(o.checks['S12_PERSISTENCE'])['Observed']
   else:result['Persistence']=o.stage('S12_PERSISTENCE',lambda:persistence(o,engine,reader))
   import s12_checks as original
   original.read=reader.raw;original.obj=reader.obj
   for name,fn in [('S12_METRIC_RECONSTRUCTION',original.reconstruct),('S12_UNCERTAINTY',original.uncertainty)]:
    if name in o.checks and obj(o.checks[name])['Status']=='PASS':r=obj(o.checks[name])['Observed']
    else:r=o.stage(name,lambda fn=fn:fn(o))
    result[name]=r
  else:
   import s12_reports as reportmodule
   original_save=reportmodule.save
   persisted=obj(o.checks['S12_PERSISTENCE'])['Observed'];extras={'Checks_Reader_Code':engine['Code'],'Checks_Reader_Binding':engine['Binding'],'Persistence_Schema_Crosswalk':persisted['Schema_Crosswalk'],'Persistence_Unit_Checkpoint_Index':persisted['Unit_Checkpoint_Index']}
   def save_with_evidence(path,v):return original_save(path,{**v,**extras} if Path(path).name=='S12_Report_Outputs.json' else v)
   reportmodule.save=save_with_evidence
   def reports_with_evidence():
    r=reportmodule.reports(o);r['Outputs'].update(extras);r['Checks_Reader_Addendum']=engine;return r
   result=o.stage('S12_REPORTS',reports_with_evidence)
  save(request['Response'],{'Analysis_Label':LABEL,'Mode':mode,'Completed':True,'Result':result,'New_Model_Fits':0,'Bootstrap_Calculations':0});return 0
 except BaseException as error:
  failure={'Analysis_Label':LABEL,'Status':'FAIL','Mode':mode,'Reason':str(error),'Traceback':traceback.format_exc(),'New_Model_Fits':0,'Bootstrap_Calculations':0};save(request_path.with_name('Failure.json'),failure);print('S12 checks-reader STOP:',str(error),flush=True);return 1
 finally:
  reader.close()
  if lock.exists() and obj(pin(lock))==record:lock.unlink()

if __name__=='__main__':sys.exit(main(sys.argv[1]))
