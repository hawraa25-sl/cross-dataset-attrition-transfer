"""Read-only verification/packaging of one existing Phase 7 run. No fitting imports."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import Counter,defaultdict
import csv,io,json,hashlib,os,uuid,zipfile,platform,sys,traceback,math

def sha(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode()
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(data,fields=None):
 data=list(data);fields=fields or list(dict.fromkeys(k for r in data for k in r)) or ['Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(data);return s.getvalue().encode('utf-8-sig')
def atomic(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.parent/(uuid.uuid4().hex+'.tmp')
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 os.replace(t,p)
def need(v,s):
 if not v:raise ValueError(s)
def utc():return datetime.now(timezone.utc).isoformat()

class ReviewExisting:
 def __init__(self,spec,code,resume='',path_map=None,fixture=False):
  self.spec=spec;self.code=code;self.fixture=fixture;self.map=path_map or {};self.run=spec['Run_ID'];self.base=spec['Project'];self.public=spec['Members'];self.checks={};self.observed={};self.payloads={};self.reports={};self.scope_rows=[]
  root=Path(self.map.get(spec['Review_Root'],spec['Review_Root']))
  if resume:
   self.out=Path(resume);need(self.out.is_relative_to(root),'Resume folder must be inside exact run reviews')
   old=json.loads((self.out/'Packaging_Configuration.json').read_bytes());need(old['Specification_SHA256']==sha(jb(spec)),'Packaging resume identity conflict')
  else:
   self.out=root/('PACKAGE_REVIEW_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]);self.out.mkdir(parents=True,exist_ok=False)
   atomic(self.out/'Packaging_Configuration.json',jb({'Run_ID':self.run,'Specification_SHA256':sha(jb(spec)),'Code_SHA256':sha(code),'Source_Review_ZIP':spec['Original_Review_ZIP'],'Predictive_Fitting':False,'Fixture_Only':fixture}))
  atomic(self.out/'review_existing.py',code);atomic(self.out/'Packaging_Specification.json',jb(spec));atomic(self.out/'Packaging_Environment.json',jb({'Python':sys.version,'Platform':platform.platform(),'Purpose':'Read-only packaging; not a replacement for the pinned model-fitting environment','At':utc()}))
  print('Review-only output:',self.out,'\nNo training, checkpoint loading, membership regeneration or Phase 8.',flush=True)
 def path(self,p):return Path(self.map.get(p,p))
 def safe(self,p):
  q=PurePosixPath(p);need(q.is_absolute() and '..' not in q.parts,'Invalid recorded absolute path: '+p)
  allowed=[self.base+'/'+folder+'/'+self.run+'/' for folder in self.spec['Run_Folders']]
  need(any(p.startswith(prefix) for prefix in allowed),'Path not bound to this exact run: '+p)
 def locate(self,pin,role,retain=False):
  p=pin.get('Exact_Path',pin.get('Path'));self.safe(p);expected=pin['SHA256'];key=(p,expected)
  if key in self.observed:return self.observed[key]
  r={'Role':role,'Exact_Path':p,'Recorded_SHA256':expected,'Observed_SHA256':'','Bytes':'','Status':'MISSING','Reason':'','Verified_UTC':utc()}
  try:
   path=self.path(p)
   if not path.is_file():raise FileNotFoundError('Required existing file not found; no substitute selected')
   h=hashlib.sha256();data=[];size=0
   with path.open('rb') as f:
    for b in iter(lambda:f.read(1024*1024),b''):h.update(b);size+=len(b);data.append(b) if retain else None
   r.update(Observed_SHA256=h.hexdigest(),Bytes=size,Status='MATCH' if h.hexdigest()==expected else 'HASH_MISMATCH')
   if 'Bytes' in pin and size!=int(pin['Bytes']):r.update(Status='SIZE_MISMATCH',Reason='Recorded byte count differs')
   if r['Status']=='MATCH' and retain:self.payloads[p]=b''.join(data)
   elif r['Status']!='MATCH':r['Reason']=r['Reason'] or 'Observed SHA-256 differs from recorded identity'
  except FileNotFoundError as e:r['Reason']=str(e)
  except Exception as e:r.update(Status='UNREADABLE',Reason=repr(e))
  self.observed[key]=r;return r
 def record(self,name,fn,depends=()):
  try:
   bad=[d for d in depends if self.checks.get(d,{}).get('Status')!='PASS'];need(not bad,'Required packaging checks not PASS: '+','.join(bad));value=fn();r={'Check_ID':name,'Status':'PASS','Observed':value,'At':utc()}
  except Exception as e:r={'Check_ID':name,'Status':'BLOCKED' if any(self.checks.get(d,{}).get('Status')!='PASS' for d in depends) else 'FAIL','Observed':{'Reason':str(e),'Traceback':traceback.format_exc()},'At':utc()}
  self.checks[name]=r;atomic(self.out/'checks'/(name+'.json'),jb(r));self.flush();print(name,r['Status'],r['Observed'].get('Reason',''),flush=True);return r
 def flush(self):
  atomic(self.out/'Phase7_Packaging_Verification.csv',cb([{'Check_ID':n,'Status':v['Status'],'Observed':json.dumps(v['Observed']),'Evidence_Path':str(self.out/'checks'/(n+'.json')),'Evidence_SHA256':sha(jb(v))} for n,v in self.checks.items()]))
  atomic(self.out/'Existing_Artifact_Identity_Checks.csv',cb(self.observed.values()))
 def one(self,suffix):
  found=[p for p in self.public if p['Archive_Path'].endswith('/'+suffix)];need(len(found)==1,'Ambiguous/missing registered public record: '+suffix);return found[0]
 def data(self,suffix):
  pin=self.one(suffix);r=self.locate(pin,suffix,True);need(r['Status']=='MATCH','Required control identity unavailable: '+suffix+' '+r['Status']);return self.payloads[pin['Exact_Path']]
 def controls(self):
  self.inventory=rows(self.data('Phase7_Artifact_Inventory.csv'));self.summary=json.loads(self.data('Phase7_Review_Summary.json'));self.original_report=rows(self.data('Step5_Verification_Report.csv'));self.matrix=rows(self.data('Phase7_Required_Execution_Matrix.csv'));self.progress=rows(self.data('Step5_Phase_Progress_Register_v9_Phase7.csv'))
  need(self.summary['Run_ID']==self.run,'Wrong run summary');need(len(self.matrix)==64,'Expected exact 64-role matrix');ids=[r['Fit_Unit_ID'] for r in self.matrix];need(len(set(ids))==64,'Duplicate matrix fit identity')
  outer=[r for r in self.matrix if r['Fit_Scope']=='OUTER_SOURCE_REFIT'];full=[r for r in self.matrix if r['Fit_Scope']=='FULL_SOURCE'];need(Counter(r['Procedure_ID'] for r in outer)==Counter({p:15 for p in ['P01','P02','P03','P04']}) and {r['Fit_Unit_ID'] for r in full}=={'P01','P02','P03','P04'},'Required scope matrix differs')
  self.inv={r['Exact_Path']:r for r in self.inventory};need(len(self.inv)==len(self.inventory),'Duplicate artifact inventory paths')
  for r in self.inventory:self.safe(r['Exact_Path']);need(len(r['SHA256'])==64,'Missing recorded inventory hash')
  self.original_pins={p['Exact_Path']:p['SHA256'] for p in self.public}
  for p,h in self.original_pins.items():
   if p in self.inv:need(self.inv[p]['SHA256']==h,'Public manifest versus inventory hash conflict: '+p)
  return {'Run_ID':self.run,'Inventory_Files':len(self.inventory),'Outer_Roles':len(outer),'Separate_Full_Source_Roles':len(full),'Original_Statuses_Preserved':True}
 def identities(self):
  need(hasattr(self,'inventory'),'Run control cell first');publicpaths={p['Exact_Path'] for p in self.public}
  unique={r['Exact_Path']:dict(r) for r in self.inventory}
  for p in self.public:
   if p['Exact_Path'] in unique:need(unique[p['Exact_Path']]['SHA256']==p['SHA256'],'Recorded hash conflict')
   else:unique[p['Exact_Path']]=dict(p)
  total=len(unique)
  for n,pin in enumerate(unique.values(),1):
   self.locate(pin,pin.get('Folder_Role','PUBLIC_RECORD'),pin['Exact_Path'] in publicpaths)
   if n%25==0 or n==total:
    stats=dict(Counter(r['Status'] for r in self.observed.values()));atomic(self.out/'Identity_Check_Progress.json',jb({'Checked':n,'Required':total,'Status_Counts':stats,'At':utc()}));print('Verified exact paths',n,'/',total,'statuses',stats,flush=True)
   if n%250==0 or n==total:self.flush()
  failures=[r for r in self.observed.values() if r['Status']!='MATCH'];atomic(self.out/'Missing_Or_Conflicting_Artifacts.csv',cb(failures,['Role','Exact_Path','Recorded_SHA256','Observed_SHA256','Bytes','Status','Reason','Verified_UTC']))
  need(not failures,str(len(failures))+' missing, changed or unreadable artifacts; see Missing_Or_Conflicting_Artifacts.csv. Completed fits are preserved; no retraining requested.')
  return {'Exact_Existing_Files_Hash_Checked':len(self.observed),'Missing_Changed_Unreadable':0,'Models_Deserialized':0,'Predictive_Fits':0}
 def read_verified(self,p):
  need(p in self.inv,'Required artifact absent from original inventory: '+p);r=self.locate(self.inv[p],'EXISTING_REQUIRED_ARTIFACT');need(r['Status']=='MATCH','Required file '+r['Status']+': '+p)
  return self.path(p).read_bytes()
 def scopes(self):
  need(hasattr(self,'matrix'),'Control bindings unavailable');root=self.base+'/14_step5_verification/'+self.run+'/scopes/';source=self.base+'/05_source_model_refitting/'+self.run+'/';counts=Counter();components=basefits=0;failures=[];entries=[]
  for s in self.matrix:
   fit=s['Fit_Unit_ID'];out={'Fit_Unit_ID':fit,'Procedure_ID':s['Procedure_ID'],'Fit_Scope':s['Fit_Scope'],'Status':'FAIL','Reason':''}
   try:
    r=json.loads(self.read_verified(root+fit+'.json'));need(r['Status']=='VERIFIED_COMPLETE' and set(r['Scope'])==set(s) and all(str(r['Scope'][k])==v for k,v in s.items()),'Scope receipt/status or matrix identity differs')
    need(r['Technical_Checks'] and all(v is True for v in r['Technical_Checks'].values()),'Existing scope has failed/undefined technical checks')
    for key in ['Procedure','External_Master','External_Evaluation','Source_Heldout','Metrics_File','Component_Index','Audit','Warnings','Lock']:
     if r.get(key):
      pin=r[key];need(pin['Path'] in self.inv and self.inv[pin['Path']]['SHA256']==pin['SHA256'],'Scope reference not pinned by inventory: '+key);need(self.locate(self.inv[pin['Path']],key)['Status']=='MATCH','Required scope artifact missing/changed: '+pin['Path'])
    if r.get('Lock'):
     lock=json.loads(self.read_verified(r['Lock']['Path']));need(lock['Procedure']==r['Procedure'] and lock['External_Master']==r['External_Master'],'Procedure/prediction lock bindings differ')
    else:need(fit=='P01' and r['Origin']=='VERIFIED_PHASE6_REUSE','Non-reused procedure missing prediction lock')
    if fit=='P01':need(r['Origin']=='VERIFIED_PHASE6_REUSE' and r['New_Base_Fits_This_Invocation']==0,'P01 was not recorded as verified reuse')
    else:
     index=json.loads(self.read_verified(r['Component_Index']['Path']));need(len(index)==(26 if s['Source_Domain']=='IBM' else 22),'Incorrect component count');components+=len(index);basefits+=int(r['Base_Fits'])
     for name,e in index.items():
      need(e['Status']=='COMMITTED','Incomplete existing checkpoint '+name);cp=e['Attempt']+'/commit.json';b=self.read_verified(cp);need(sha(b)==e['Commit_SHA256'],'Checkpoint commit identity changed');commit=json.loads(b)
      need(commit['Context']==e['Context'] and commit['Scope_Identity']==r['Scope_Identity'],'Checkpoint scope/context mismatch')
      for pin in commit['Files']:need(pin['Path'] in self.inv and self.inv[pin['Path']]['SHA256']==pin['SHA256'],'Component member hash binding conflict')
    out.update(Status='VERIFIED_EXISTING_COMPLETE',Origin=r['Origin'],Components=r['Components'],Base_Fits=r['Base_Fits'],Source_Heldout_N=r['Source_Heldout_N'],External_Master_N=r['External_Master_N'],External_Eligible_N=r['External_Eligible_N'],Receipt_Path=root+fit+'.json',Receipt_SHA256=self.inv[root+fit+'.json']['SHA256']);entries.append((s,r))
    if s['Fit_Scope']=='OUTER_SOURCE_REFIT':counts[s['Procedure_ID']]+=1
   except Exception as e:out['Reason']=str(e);failures.append(out)
   self.scope_rows.append(out);print(fit,out['Status'],out['Reason'],flush=True)
  atomic(self.out/'Existing_Scope_And_Checkpoint_Review.csv',cb(self.scope_rows));self.entries=entries
  need(not failures,str(len(failures))+' required scopes could not be verified; see scope report')
  need(counts==Counter({p:15 for p in ['P01','P02','P03','P04']}) and components==1510 and basefits==2455,'Required scope/component/base-fit totals differ')
  return {'Outer_Completed':dict(counts),'Separate_Full_Source_Completed':4,'Existing_New_P7_Components':components,'Existing_P7_Base_Fits':basefits,'New_Fits_During_Packaging':0,'P01_Reused':True,'Model_Reload_Tests':'Existing hash-verified checks reused; no new model deserialization'}
 def outputs(self):
  report={r['Check_ID']:r for r in self.original_report};mandatory=self.spec['Mandatory_Checks'];need(set(mandatory)<=set(report),'Original mandatory checks missing')
  original_bad={k:report[k]['Status'] for k in mandatory if report[k]['Status']!='PASS'};need(not original_bad,'Original check not PASS: '+str(original_bad))
  for k in mandatory:
   b=self.data(k+'.json');record=json.loads(b);need(record['Status']==report[k]['Status'],'Original report/check discrepancy '+k)
   ref=report[k];need(sha(b)==ref['Evidence_SHA256'],'Original check evidence hash discrepancy '+k)
  need(self.summary['Phase7_Complete'] is True and self.summary['Completed_Outer']==60 and self.summary['Phase8_Executed'] is False,'Original completion record not consistent')
  full=rows(self.data('Main_Full_Source_Results.csv'));outer=rows(self.data('Main_Individual_Outer_Results.csv'));held=rows(self.data('Main_Source_Heldout_Results.csv'));need(len(full)==8 and len(outer)==120 and len(held)==120,'Required saved metric tables incomplete')
  need(Counter((r['Procedure_ID'],r['Stream']) for r in outer)==Counter({(p,t):15 for p in ['P01','P02','P03','P04'] for t in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']}),'Outer saved results missing metric components')
  need(len(self.progress)==13 and self.progress[6]['Phase_Number']=='7' and self.progress[6]['Status']=='COMPLETE_MAIN_TRANSFER','Existing progress register disagrees')
  predictions=[];sourcecoverage=defaultdict(Counter);totals=Counter()
  required=['Run_ID','Procedure_ID','Fit_Unit_ID','Fit_Scope','Direction','Source_Target_Version','External_Target_Version','Configuration','Compensation_Representation','Fairness_Branch','Source_Repetition','Source_Outer_Fold','Uncalibrated_Probability','Calibrated_Probability','Selected_Source_Threshold','Predicted_Class','Selected_Candidate_ID','Selected_C']
  for s,r in self.entries:
   for key,expected,idcol in [('External_Master',r['External_Master_N'],'External_Row_ID'),('External_Evaluation',r['External_Eligible_N'],'External_Row_ID'),('Source_Heldout',r['Source_Heldout_N'],'Source_Row_ID')]:
    if not r.get(key):need(expected==0,'Missing required prediction reference');continue
    b=self.read_verified(r[key]['Path']);rs=rows(b);need(len(rs)==expected,'Prediction row count mismatch '+s['Fit_Unit_ID']+' '+key);need(rs and set(required+[idcol])<=set(rs[0]),'Prediction schema missing fields');need(len({x[idcol] for x in rs})==len(rs),'Duplicate prediction employee keys')
    for x in rs:
     need(x['Run_ID']==self.run and x['Fit_Unit_ID']==s['Fit_Unit_ID'] and x['Fit_Scope']==s['Fit_Scope'] and x['Procedure_ID']==s['Procedure_ID'],'Prediction provenance differs');raw=float(x['Uncalibrated_Probability']);cal=float(x['Calibrated_Probability']);t=float(x['Selected_Source_Threshold'])
     need(math.isfinite(raw) and math.isfinite(cal) and 0<=raw<=1 and 0<=cal<=1,'Nonfinite/out-of-range probability');need(t==r['Source_Threshold'] and int(x['Predicted_Class'])==int(cal>=t),'Transferred threshold/class changed')
     if key!='External_Master':need(x.get('Observed_Target') in ['0','1'],'Evaluation label missing/invalid')
     if key=='Source_Heldout':sourcecoverage[(s['Procedure_ID'],s['Source_Repetition'])][x[idcol]]+=1
    predictions.append({'Fit_Unit_ID':s['Fit_Unit_ID'],'Fit_Scope':s['Fit_Scope'],'Artifact':key,'Exact_Path':r[key]['Path'],'SHA256':r[key]['SHA256'],'Employees':len(rs),'Status':'HASH_SCHEMA_COUNTS_THRESHOLD_VERIFIED','Included_In_Compact_ZIP':False})
    if s['Fit_Scope']=='OUTER_SOURCE_REFIT':totals[{'External_Master':'Outer_External_Master','External_Evaluation':'Outer_External_Eligible','Source_Heldout':'Outer_Source_Heldout'}[key]]+=len(rs)
    elif key=='External_Evaluation':totals['Full_Source_External_Eligible']+=len(rs)
  for (p,rep),counts in sourcecoverage.items():need(set(counts.values())=={1} and len(counts)==(1470 if p in ['P01','P02'] else 279),'Source heldout employee coverage differs')
  need(len(sourcecoverage)==12 and dict(totals)==self.summary['Prediction_Counts'],'Prediction coverage totals differ')
  atomic(self.out/'Existing_Prediction_Locations_And_Verification.csv',cb(predictions))
  return {'Original_Mandatory_Checks':{k:report[k]['Status'] for k in mandatory},'Later_Checks':{k:v['Status'] for k,v in report.items() if k not in mandatory},'Full_Source_Result_Rows':len(full),'Outer_Result_Rows':len(outer),'Heldout_Result_Rows':len(held),'Prediction_Counts':dict(totals),'Metrics':'Existing hash-verified metric reconstruction checks reused; no new model execution','Original_Progress_Preserved':True}
 def package(self):
  self.flush();required=['CONTROL_BINDINGS','EXISTING_FILE_IDENTITIES','EXISTING_SCOPES_CHECKPOINTS','RESULTS_PREDICTIONS_REPORTS'];complete=all(self.checks.get(k,{}).get('Status')=='PASS' for k in required)
  fresh={};fresh_gaps=[]
  for pin in self.public:
   try:
    b=self.path(pin['Exact_Path']).read_bytes();need(sha(b)==pin['SHA256'],'Changed public artifact at packaging time');fresh[pin['Archive_Path']]=b
   except Exception as e:fresh_gaps.append({'Archive_Path':pin['Archive_Path'],'Exact_Path':pin['Exact_Path'],'Status':'UNAVAILABLE_OR_CHANGED_DURING_PACKAGING','Reason':str(e)})
  complete=complete and not fresh_gaps
  missing=[r for r in self.observed.values() if r['Status']!='MATCH'];notrun=[k for k in required if k not in self.checks];summary={'Run_ID':self.run,'Review_Packaging_Status':'VERIFIED_EXISTING_ARTIFACTS' if complete else 'INCOMPLETE_REVIEW_SEE_GAPS','Original_Phase7_Completion_Claim':getattr(self,'summary',{}).get('Phase7_Complete','UNAVAILABLE'),'Current_Packaging_Required_Checks':{k:self.checks.get(k,{}).get('Status','NOT_RUN') for k in required},'Missing_Or_Changed_Files':len(missing),'Unexecuted_Packaging_Checks':notrun,'New_Predictive_Fits':0,'Original_Artifacts_Overwritten':False,'Phase8_Executed':False,'Scope_Review_Rows':len(self.scope_rows),'Output_Folder':str(self.out),'Original_Review_ZIP':self.spec['Original_Review_ZIP'],'Review_Limits':'Integrity and required-output readback only. Original scientific execution checks are retained unchanged. No new model fitting, reload test, method modification or independent scientific reanalysis.'}
  summary['Missing_Or_Changed_Public_Members_At_Packaging']=fresh_gaps
  atomic(self.out/'Packaging_Review_Summary.json',jb(summary));included=[];gaps=list(fresh_gaps);names=set();package=self.out/(self.run+'_Existing_Artifacts_Review.zip');tmp=self.out/(uuid.uuid4().hex+'.tmp')
  with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
   for pin in self.public:
    n=pin['Archive_Path'];need(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts and n not in names,'Invalid or duplicate public archive name');names.add(n)
    if n not in fresh:continue
    b=fresh[n]
    z.writestr(n,b);included.append({'Archive_Path':n,'Original_Exact_Path':pin['Exact_Path'],'SHA256':sha(b),'Bytes':len(b),'Basis':'Existing registered artifact; original bytes preserved'})
   supplement={p.name:p.read_bytes() for p in self.out.iterdir() if p.is_file() and p.suffix in ['.csv','.json','.py']}
   for n,b in supplement.items():arc='packaging_review/'+n;z.writestr(arc,b);included.append({'Archive_Path':arc,'Original_Exact_Path':str(self.out/n),'SHA256':sha(b),'Bytes':len(b),'Basis':'New read-only packaging evidence'})
   for p in (self.out/'checks').glob('*.json'):
    b=p.read_bytes();arc='packaging_review/checks/'+p.name;z.writestr(arc,b);included.append({'Archive_Path':arc,'Original_Exact_Path':str(p),'SHA256':sha(b),'Bytes':len(b),'Basis':'New read-only packaging evidence'})
   manifest={'Run_ID':self.run,'Members':included,'Missing_Public_Members':gaps,'Private_Files_Excluded':'Employee-level predictions, source memberships/traces and fitted model checkpoints remain in Drive; exact hashes are in the original inventory and current verification CSV.','Original_Review_Member_Manifest':self.spec['Original_Review_Manifest'],'Self_Exclusion':'This manifest, review ZIP and final external receipt are not self-hashed.'};mb=jb(manifest);z.writestr('Assembled_Review_Member_Manifest.json',mb)
  os.replace(tmp,package)
  with zipfile.ZipFile(package) as z:
   need(z.testzip() is None,'Review ZIP CRC error')
   for p in included:need(sha(z.read(p['Archive_Path']))==p['SHA256'],'Assembled member hash discrepancy')
  if gaps:complete=False
  receipt={'Run_ID':self.run,'ZIP_Path':str(package),'ZIP_SHA256':sha(package.read_bytes()),'Verified_Packaging_Complete':complete,'Missing_Public_Members':gaps,'Summary_Path':str(self.out/'Packaging_Review_Summary.json'),'Summary_SHA256':sha((self.out/'Packaging_Review_Summary.json').read_bytes()),'Predictive_Fits':0,'Phase8_Executed':False};atomic(self.out/'Packaging_Receipt.json',jb(receipt))
  print('\nREVIEW PACKAGING:', 'VERIFIED' if complete else 'INCOMPLETE — existing results preserved; inspect gaps')
  print('Original completion claim:',summary['Original_Phase7_Completion_Claim'],'; packaging independently checks existing artifacts only.')
  if self.scope_rows:print('Verified existing outer units:',dict(Counter(r['Procedure_ID'] for r in self.scope_rows if r['Fit_Scope']=='OUTER_SOURCE_REFIT' and r['Status']=='VERIFIED_EXISTING_COMPLETE')))
  for k in required:print(k,self.checks.get(k,{}).get('Status','NOT_RUN'))
  for r in missing[:25]:print('GAP:',r['Status'],r['Exact_Path'],'expected SHA256:',r['Recorded_SHA256'])
  for pin in self.public:
   if any(pin['Archive_Path'].endswith('/'+n) for n in ['Step5_Verification_Report.csv','Step5_Phase_Progress_Register_v9_Phase7.csv','Main_Full_Source_Results.csv','Main_Individual_Outer_Results.csv']):print('EXISTING:',pin['Exact_Path'])
  print('All external prediction paths/hashes: original Phase7_Artifact_Inventory.csv; observed readback: Existing_Prediction_Locations_And_Verification.csv when completed.')
  print(json.dumps(receipt,indent=2));print('No retraining or Phase 8. Do not restart successful scopes to repair a packaging gap.');return package
