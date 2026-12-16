"""Step 6 phase 0 only. Targeted recorded evidence reads; no scientific execution."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import Counter
import ast,base64,csv,gzip,hashlib,io,json,os,platform,re,sys,time,traceback,uuid,zipfile
import importlib.metadata as md
LABEL='Step 6 Phase 0 evidence binding and handoff only'
PRIMARY_GATES={'P13_AUTHORITY','P13_ENVIRONMENT','P13_EXECUTED_NOTEBOOK','P13_EXPERIMENT_COVERAGE','P13_LINEAGE_PRESERVATION','P13_MANUSCRIPT','P13_METRIC_READBACK','P13_PACKAGES','P13_REPORTS_REGISTERS','P13_RPT_P01','P13_RPT_P03','P13_UNCERTAINTY_FAIRNESS'}
FINAL_GATES={'S12_'+s for s in ['AUTHORITY','REQUIREMENTS','COVERAGE','DEPENDENCIES','PERSISTENCE','METRIC_RECONSTRUCTION','UNCERTAINTY','REPORTS','NOTEBOOK','PACKAGES']}
GATES=['S0_INITIALIZATION','S0_PRIMARY_AUTHORITY','S0_SUPPLEMENT_AUTHORITY','S0_EVIDENCE_BINDINGS','S0_MODEL_INVENTORY','S0_PREDICTION_RECONSTRUCTION','S0_SCOPE_GAPS','S0_PACKAGES']
CLASSES=['VERIFIED_AVAILABLE','VERIFIED_HISTORICAL_OR_OPTIONAL','COVERED_BY_VERIFIED_EQUIVALENT','MISSING_REQUIRED_EVIDENCE','ENVIRONMENT_COMPATIBILITY_BLOCK','PROPOSED_SCOPE_EXTENSION','NOT_APPLICABLE']
class Blocked(ValueError):pass
def need(v,m):
 if not v:raise Blocked(m)
def utc():return datetime.now(timezone.utc).isoformat()
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def hb(b):return hashlib.sha256(b).hexdigest()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def put(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Preserve differing issued file '+str(p));return pin(p)
 t=p.with_name('.pending_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Write read-back differs');os.replace(t,p);return pin(p)
def save(p,v):return put(p,jb(v))
def readcsv(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def table(p,rr,fields=()):
 rr=list(rr);fields=list(dict.fromkeys([*fields,*(k for r in rr for k in r)])) or ['Status','Reason']
 s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,ensure_ascii=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return put(p,s.getvalue().encode('utf-8-sig'))
def decode(v):
 if isinstance(v,str) and v.lstrip().startswith(('{','[')):
  try:return json.loads(v)
  except ValueError:pass
 return v
def refs(v,role='ROOT'):
 v=decode(v)
 if isinstance(v,dict):
  if isinstance(v.get('Path'),str) and re.fullmatch('[0-9a-fA-F]{64}',str(v.get('SHA256',''))):yield role,{'Path':v['Path'],'SHA256':v['SHA256'].lower()}
  if v.get('Evidence_Path') and v.get('Evidence_SHA256'):yield role,{'Path':v['Evidence_Path'],'SHA256':v['Evidence_SHA256']}
  for k,a in v.items():
   if k not in ['Authority','Historical','Previous_Attempt','Failed_Attempts','Predecessor','Preserved_Predecessor']:yield from refs(a,role+'/'+k)
 elif isinstance(v,list):
  for i,a in enumerate(v):yield from refs(a,role+'/'+str(i))
def rowpin(r):
 for key in ['Resolved_Current_Path','Exact_Path','Path','Artifact_Path','File_Path','Recorded_Path']:
  if not r.get(key):continue
  for hk in ['Recorded_Expected_SHA256','Recorded_SHA256','SHA256','Observed_SHA256']:
   if re.fullmatch('[0-9a-fA-F]{64}',str(r.get(hk,''))):return {'Path':r[key],'SHA256':r[hk].lower()}
 return None
def environment():
 names=['numpy','pandas','scipy','scikit-learn','joblib','cloudpickle','threadpoolctl','catboost','lightgbm'];packages={}
 for n in names:
  try:packages[n]=md.version(n)
  except md.PackageNotFoundError:packages[n]=None
 return {'Python':sys.version,'Executable':sys.executable,'Platform':platform.platform(),'Machine':platform.machine(),'Packages':packages,'Recorded_UTC':utc(),'PID':os.getpid(),'No_Installation':True}
class Reader:
 def __init__(self,aliases=(),records=None):self.aliases=list(aliases);self.records=records if records is not None else [];self.cache={}
 def resolve(self,p):
  need(isinstance(p,dict) and re.fullmatch('[0-9a-fA-F]{64}',str(p.get('SHA256',''))),'No recorded expected SHA256 for dependency')
  a=Path(p['Path'])
  if a.is_file():return a,'EXACT_RECORDED_PATH'
  rr=[r for r in self.aliases if r['Recorded_Path']==p['Path'] and r['SHA256']==p['SHA256'] and Path(r['Resolved_Path']).is_file()]
  need(len({r['Resolved_Path'] for r in rr})==1,'Missing exact file or ambiguous documented alias: '+p['Path'])
  return Path(rr[0]['Resolved_Path']),'DOCUMENTED_HASH_VERIFIED_ALIAS'
 def read(self,p,role='DEPENDENCY'):
  path=None
  try:
   path,how=self.resolve(p);s=path.stat();key=(str(path),p['SHA256'],s.st_size,s.st_mtime_ns)
   if key in self.cache:return self.cache[key]
   binary=path.suffix.lower() in ['.joblib','.pkl','.pickle']
   raw=b'' if binary else path.read_bytes();after=path.stat();actual=pin(path)['SHA256'] if binary else hb(raw)
   if actual!=p['SHA256']:raise ValueError('SHA256 mismatch: '+p['Path'])
   need((s.st_size,s.st_mtime_ns)==(after.st_size,after.st_mtime_ns),'File changed during verification '+str(path))
   self.records.append({'Logical_Role':role,'Recorded_Path':p['Path'],'Resolved_Current_Path':str(path),'Recorded_Expected_SHA256':p['SHA256'],'Observed_SHA256':actual,'Hash_Origin':'RECORDED_BEFORE_S0','Verification_Status':'PASS','Classification':'COVERED_BY_VERIFIED_EQUIVALENT' if how!='EXACT_RECORDED_PATH' else 'VERIFIED_AVAILABLE','Resolution':how,'Bytes':s.st_size,'Failure_Reason':''})
   self.cache[key]=raw;return raw
  except Exception as e:
   self.records.append({'Logical_Role':role,'Recorded_Path':p.get('Path',''),'Resolved_Current_Path':str(path or ''),'Recorded_Expected_SHA256':p.get('SHA256',''),'Observed_SHA256':pin(path)['SHA256'] if path and path.is_file() else '', 'Hash_Origin':'RECORDED_BEFORE_S0','Verification_Status':'FAIL' if isinstance(e,ValueError) and not isinstance(e,Blocked) else 'BLOCKED','Classification':'MISSING_REQUIRED_EVIDENCE','Failure_Reason':str(e)})
   raise
 def obj(self,p,role='DEPENDENCY'):
  b=self.read(p,role);return json.loads(gzip.decompress(b) if str(p['Path']).endswith('.gz') else b)
 def csv(self,p,role='DEPENDENCY'):return readcsv(self.read(p,role))
 def resolved_pin(self,p,role='DEPENDENCY'):
  self.read(p,role);q,_=self.resolve(p);return {'Path':str(q),'SHA256':p['SHA256']}


def principal_lr_crosswalk(rows):
 expected={p+s for p in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04'] for s in ['_FULL']+['_R'+str(r)+'_F'+str(f) for r in [1,2,3] for f in [1,2,3,4,5]]}
 base=[];deferred=[]
 for row in rows:
  uid=row.get('Supplementary_Unit_ID','')
  if uid in expected:
   need(row.get('Status')=='PASS' and row.get('LR_Fit_ID'),'Required base LR binding not PASS or has no fit ID: '+uid)
   expectedfit='P0'+uid[3]+('' if uid.endswith('_FULL') else '_r'+uid.split('_R')[1].split('_F')[0]+'_f'+uid.rsplit('_F',1)[1])
   need(row['LR_Fit_ID']==expectedfit,'Base LR fit identity differs for '+uid)
   need(isinstance(decode(row.get('Evidence')),dict),'Base LR evidence missing '+uid);base.append(row)
  else:
   need(uid and row.get('Status')=='LATER_CONDITIONAL_BINDING_NOT_ACTIVATED' and not row.get('LR_Fit_ID') and not row.get('Evidence'),'Unrecognized or inconsistent non-base LR crosswalk row: '+uid)
   deferred.append(row)
 need(len(base)==128 and {r['Supplementary_Unit_ID'] for r in base}==expected,'Missing/duplicate registered base comparison rows')
 need(len({r['LR_Fit_ID'] for r in base})==64,'Expected exactly64 distinct primary LR fits')
 need(len(deferred)==64 and len({r['Supplementary_Unit_ID'] for r in deferred})==64,'Historical conditional placeholder coverage differs')
 return base,deferred

class Audit:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.out=self.root/'09_verification'/cfg['Run_ID'];self.bind=self.root/'02_evidence_bindings'/cfg['Run_ID'];self.payload=self.out/'payload';self.private=self.out/'private';self.statepath=self.private/'Audit_State.json'
  for p in [self.out,self.bind,self.payload,self.private]:p.mkdir(parents=True,exist_ok=True)
  self.identity=hb(jb(cfg));self.state=json.loads(self.statepath.read_bytes()) if self.statepath.exists() else {'Identity':self.identity,'Checks':{},'Records':[],'Aliases':[],'Models':[],'Requests':[],'Gaps':[],'Streams':[]}
  need(self.state['Identity']==self.identity,'Run identity differs; preserve this run and use a new successor ID')
  self.rd=Reader(self.state['Aliases'],self.state['Records']);self.anchors=cfg['Anchors']
 def flush(self):
  self.state['Aliases']=self.rd.aliases;t=self.statepath.with_name('.state_'+uuid.uuid4().hex);t.write_bytes(jb(self.state));os.replace(t,self.statepath)
 def mark(self,cid,status,observed,reason=''):
  rec={'Check_ID':cid,'Mandatory':True,'Status':status,'Observed_Result':observed,'Failure_Reason':reason,'Configuration_SHA256':self.identity,'New_Model_Fits':0}
  p=save(self.out/'checks'/cid/(hb(jb(rec))+'.json'),rec);self.state['Checks'][cid]={'Status':status,'Evidence':p,'Reason':reason};self.flush();print(cid,status,reason,flush=True);return observed
 def stage(self,cid,fn):
  try:return self.mark(cid,'PASS',fn())
  except Exception as e:
   status='BLOCKED' if isinstance(e,(Blocked,FileNotFoundError,KeyError)) else 'FAIL';self.mark(cid,status,{'Error_Type':type(e).__name__},str(e));save(self.private/(cid+'_Failure_'+uuid.uuid4().hex[:8]+'.json'),{'Reason':str(e),'Traceback':traceback.format_exc()});return None
 def required(self,*ids):need(all(self.state['Checks'].get(k,{}).get('Status')=='PASS' for k in ids),'Dependent verification blocked; prerequisite not PASS: '+','.join(ids))
 def role(self,name):
  rr=[r for r in self.state['S3_Bindings'] if r['Logical_Role']==name];pp={(r['Resolved_Current_Path'],r['Recorded_Expected_SHA256']) for r in rr};need(pp,'Missing recorded role '+name)
  need(len({h for p,h in pp})==1,'Conflicting recorded identities for role '+name)
  if len(pp)>1:
   pp={p for p in pp if Path(p[0]).is_file()};need(len(pp)==1,'Multiple documented equivalent locations need an exact selection: '+name)
  p,h=next(iter(pp));return {'Path':p,'SHA256':h}
 def check_receipt(self,p,expected,flag):
  r=self.rd.obj(p,'PREDECESSOR_'+flag);need(r.get(flag) is True and not r.get('Blockers',[]),'Predecessor is not complete '+flag)
  cc=r.get('Mandatory_Checks');need(isinstance(cc,(dict,list)),'Missing mandatory checks')
  rows=[{'Check_ID':k,**v} for k,v in cc.items()] if isinstance(cc,dict) else cc
  need({x.get('Check_ID') for x in rows}==set(expected),'Mandatory predecessor gate set differs '+flag)
  for c in rows:
   need(c.get('Status')=='PASS','Predecessor check not PASS '+c.get('Check_ID','UNKNOWN'));ep=c.get('Evidence') or {'Path':c.get('Evidence_Path'),'SHA256':c.get('Evidence_SHA256')};need(self.rd.obj(ep,'PREDECESSOR_CHECK_'+c['Check_ID']).get('Status')=='PASS','Supporting check not PASS '+c['Check_ID'])
  return r
 def initialize(self):
  for name in ['00_notebooks','02_evidence_bindings','09_verification']:need((self.root/name).is_dir(),'Missing existing Step6 folder '+name)
  for role,p in self.cfg['Code'].items():self.rd.read(p,'S0_EXECUTION_CODE_'+role)
  env=environment();ep=self.out/'environment_probes'/(hb(jb(env))+'.json');self.envpin=save(ep,env);self.state['Environment']=self.envpin
  need(Path(self.cfg['Notebook_Path']).is_file(),'Save the existing Step6 notebook at its configured Drive path; no previous notebook was changed')
  return {'Environment':self.envpin,'Existing_Folders':[p.name for p in self.root.iterdir() if p.is_dir()],'Scientific_Modes_Available':False}
 def primary(self):
  s3=self.rd.obj(self.anchors['S3_Completion'],'S3_BINDING_RECEIPT');need(s3['S3_Complete'] and not s3['Unresolved_Required_Identities'],'S3 binding incomplete')
  for k,p in self.anchors['S3_Reports'].items():need(s3['Reports'][k]==p,'Supplied S3 report identity disagrees with receipt '+k)
  rr=self.rd.csv(s3['Reports']['Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv'],'S3_EVIDENCE_BINDINGS');self.state['S3_Bindings']=rr
  for r in rr:
   if r.get('Status')=='PASS' and r.get('Recorded_Expected_SHA256')==r.get('Observed_SHA256') and r.get('Historical_Recorded_Path')!=r.get('Resolved_Current_Path'):
    self.rd.aliases.append({'Recorded_Path':r['Historical_Recorded_Path'],'Resolved_Path':r['Resolved_Current_Path'],'SHA256':r['Recorded_Expected_SHA256'],'Authority':s3['Reports']['Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv']})
  primarypin=self.role('STEP5_COMPLETION');need(primarypin==self.anchors['Primary_Completion'],'Primary authority anchor disagrees with verified S3 binding')
  r=self.check_receipt(primarypin,PRIMARY_GATES,'Step5_Complete');need(r.get('Phase13_Complete') is True,'Phase13 not complete')
  for name in ['Final_Verification_Report','Final_Artifact_Crosswalk','Final_Artifact_Inventory']:self.rd.read(r[name],'PRIMARY_'+name)
  self.state['Primary']=r;self.state['S3']=s3
  return {'Completion':primarypin,'Mandatory_Checks':len(PRIMARY_GATES),'Reexecuted':False}
 def archive(self,p,role):
  z=zipfile.ZipFile(io.BytesIO(self.rd.read(p,role)));nn=z.namelist();need(len(nn)==len(set(nn)) and all(n and not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts and '\\' not in n for n in nn),'Unsafe/duplicate archive members '+role)
  lists=[n for n in nn if PurePosixPath(n).name.endswith('_Payload_SHA256.json')];need(len(lists)==1,'Missing/ambiguous archive hash list '+role)
  manifest=json.loads(z.read(lists[0]));entries=manifest.get('Members',manifest.get('Entries'));need(isinstance(entries,list),'Unsupported archive manifest '+role)
  need(set(nn)=={e['Member_Path'] for e in entries}|{lists[0]},'Unexpected or missing archive members '+role)
  for e in entries:
   b=z.read(e['Member_Path']);need(hb(b)==e['SHA256'] and len(b)==int(e['Bytes']),'Archive payload mismatch '+role)
  return z
 def member(self,z,name):
  nn=[n for n in z.namelist() if PurePosixPath(n).name==name];need(len(nn)==1,'Missing/ambiguous required archive role '+name);return z.read(nn[0])
 def supplement(self):
  self.required('S0_PRIMARY_AUTHORITY');r=self.check_receipt(self.anchors['Supplement_Completion'],FINAL_GATES,'S12_Complete');need(r.get('Supplementary_Nonlinear_Analysis_Complete') is True,'Supplementary completion not true')
  delivery=self.rd.obj(self.anchors['Supplement_Delivery'],'S12_EXTERNAL_DELIVERY');ds={p['SHA256'] for _,p in refs(delivery)};need(self.anchors['Supplement_Completion']['SHA256'] in ds,'External delivery does not bind completion receipt')
  self.archive(r['Outputs']['Review_ZIP'],'S12_REVIEW_ZIP');self.archive(r['Outputs']['Reproducibility_Index_ZIP'],'S12_REPRODUCIBILITY_INDEX')
  self.state['Supplement']=r
  s11=self.rd.obj(r['Authority'],'S11_COMPLETION');need(s11['S11_Complete'],'S11 incomplete');s10=self.rd.obj(s11['Authority_S10'],'S10_COMPLETION');s9=self.rd.obj(s10['Original_S9'],'S9_COMPLETION');s8=self.rd.obj(s9['S8_Completion'],'S8_COMPLETION')
  for d,f in [(s10,'S10_Complete'),(s9,'S9_Complete'),(s8,'S8_Complete')]:need(d.get(f) is True and not d.get('Blockers',[]),f+' is not complete')
  self.state.update(S11=s11,S10=s10,S9=s9,S8=s8)
  sp=self.rd.obj(s8['Original_S8_Binding']['Spec'],'FROZEN_NONLINEAR_SPEC');need(sp['Independent_Retraining_Repeats']==0,'Frozen repeat exclusion differs');self.state['Nonlinear_Spec']=sp
  return {'Completion':self.anchors['Supplement_Completion'],'Delivery':self.anchors['Supplement_Delivery'],'Mandatory_Checks':10,'Review_And_Index_Readback':'PASS'}
 def bindings(self):
  self.required('S0_PRIMARY_AUTHORITY','S0_SUPPLEMENT_AUTHORITY');s=self.state
  selected={'FROZEN_V5','FREEZE_RECEIPT','FREEZE_COMMIT','INPUT_MANIFEST','FEATURE_REGISTER','COMPENSATION_REGISTER','TARGET_REGISTER','EXPERIMENT_REGISTER','SEED_REGISTER','CHANGE_REGISTER','P7_SPEC','PRIMARY_EXECUTION_ENVIRONMENT','P4_BINDING','P5_BINDING','REGISTERED_MEMBERSHIPS','REGISTERED_FIT_INDEX','D0_MODEL_CONFIG','REPORTING_DECISION','REGISTERED_CANONICAL_SCHEMA','REGISTERED_UNKNOWN_POLICY','IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED'}
  selected.update(r['Logical_Role'] for r in s['S3_Bindings'] if r['Logical_Role'].startswith('MAPPING_'))
  s['Role_Pins']={name:self.role(name) for name in sorted(selected)}
  for name,p in s['Role_Pins'].items():self.rd.read(p,'GOVERNING_'+name)
  s['P7_Spec']=self.rd.obj(s['Role_Pins']['P7_SPEC'],'P7_SPEC');s['P4']=self.rd.obj(s['Role_Pins']['P4_BINDING'],'RELEASED_LR_PREPROCESSOR_BINDING')
  sp=s['Nonlinear_Spec']
  for group in ['Register_Successors','Catalogs','S5_Execution_Code']:
   for name,p in sp[group].items():self.rd.read(p,'NONLINEAR_'+group+'/'+name)
  for name in ['Inherited_Memberships','New_Stopping_Memberships','Planned_Seed_Assignments','Per_Parent_Calibration_Seed_Routes','S5_Environment','Core_Method_Contract']:self.rd.read(sp[name],'NONLINEAR_'+name)
  s['Policy']=self.rd.obj(sp['Tested_S4_Implementation']['Policy'],'FROZEN_NONLINEAR_POLICY')
  s['LR_Crosswalk']=self.rd.csv(s['S3']['Reports']['Supplementary_Nonlinear_LR_Comparison_Crosswalk_v1.csv'],'LR_CROSSWALK')
  for name in ['Supplementary_Nonlinear_Input_Schema_Target_Audit_v1.csv','Supplementary_Nonlinear_Membership_Binding_Audit_v1.csv']:self.rd.read(s['S3']['Reports'][name],'RECORDED_'+name)
  s['LR_Inventory']=self.rd.csv(s['Primary']['Final_Artifact_Inventory'],'PRIMARY_REGISTERED_ARTIFACT_INVENTORY')
  s['Branches']=self.rd.csv(s['S11']['Outputs']['Supplementary_Nonlinear_S11_Branch_Selection.csv'],'REGISTERED_BRANCH_SELECTION');need(len(s['Branches'])==4 and all(r['External_Metrics_Used_For_Selection']=='False' for r in s['Branches']),'Source-selected branch record differs')
  for row in s['Branches']:
   a=float(row['Strict_Mean_Source_Heldout_AP']);b=float(row['Expanded_Mean_Source_Heldout_AP']);tol=float(row['Tie_Tolerance']);chosen=row['Expanded_Procedure'] if b>a+tol else row['Strict_Procedure'];need(chosen==row['Selected_Procedure'],'Recorded source-only branch selection does not reconstruct')
   self.rd.read(decode(row['Source_Metric_Table']),'SOURCE_ONLY_BRANCH_SELECTION_METRICS')
  self.archive(s['S9']['Outputs']['Review_ZIP'],'S9_SAVED_METRICS_CALIBRATION_THRESHOLD_REVIEW')
  for owner,names in [(s['S9'],['Comparison_CSV']),(s['S10'],['Activation','Manifest','Observed_Execution_Manifest','Compensation_Results','Confidence_Intervals']),(s['S11'],list(s['S11']['Outputs']))]:
   for name in names:
    pp=owner['Outputs'].get(name)
    need(pp is not None,'Missing required recorded results role '+name)
    if isinstance(pp,dict) and pp.get('Path') and not any(x in name for x in ['Inventory','Progress','Review_ZIP']):self.rd.read(pp,'SAVED_RESULTS_'+name)
  self.rd.read(s['S9']['Bootstrap']['Confidence_Intervals'],'NONLINEAR_SAVED_UNCERTAINTY')
  for role,p in refs(s['S9'].get('Outputs',{})):
   if any(k in role for k in ['Calibration','Threshold','Tables','Headlines','Refit','Degradation']):self.rd.read(p,'NONLINEAR_RESULT_'+role)
  s['Targets']=self.rd.csv(s['Role_Pins']['TARGET_REGISTER'],'TARGET_DEFINITIONS');s['Fit_Index']=self.rd.csv(s['Role_Pins']['REGISTERED_FIT_INDEX'],'EXACT_FIT_INDEX')
  need({r['Cohort'] for r in s['Targets']} >= {'IBM','HR_Primary','HR_A','HR_B'},'Missing registered target/eligibility roles')
  summaries=[]
  for r in s['Targets']:
   if r['Cohort'] not in {'IBM','HR_Primary','HR_A','HR_B'}:continue
   domain='IBM' if r['Cohort']=='IBM' else 'HR';rr=self.rd.csv(s['Role_Pins'][domain+'_EXPANDED'],'TARGET_ELIGIBILITY_INPUT_'+r['Cohort']);need(r['Target'] in rr[0],'Target column missing')
   eligible=[x for x in rr if x[r['Target']]!=''];pairs=sorted((x['Row_ID'],int(float(x[r['Target']]))) for x in eligible)
   need(len({x['Row_ID'] for x in rr})==len(rr) and all(v in [0,1] for _,v in pairs),'Invalid IDs/target orientation')
   need(hb(jb(sorted(i for i,v in pairs)))==r['Eligible_ID_Set_SHA256'] and hb(jb(pairs))==r['Target_ID_Label_SHA256'],'Target identity differs '+r['Cohort'])
   need(len(pairs)==int(r['Eligible_N']) and sum(v for _,v in pairs)==int(r['Positive_N']),'Target count differs')
   summaries.append({'Cohort':r['Cohort'],'Target':r['Target'],'N':len(pairs),'Positive_N':sum(v for _,v in pairs),'Eligible_ID_Set_SHA256':r['Eligible_ID_Set_SHA256'],'Status':'PASS'})
  s['Target_Summary']=summaries
  return {'Target_Summaries':summaries,'Registered_Input_Roles':len(s['Role_Pins']),'Nonlinear_Selections':s['Branches'],'Existing_Memberships_Only':True,'First_Observed_Hashes_Used_As_Authority':False}
 def one_inventory_pin(self,name,within=''):
  pp=[rowpin(r) for r in self.state['LR_Inventory']];pp=[p for p in pp if p and PurePosixPath(p['Path']).name==name and within in p['Path']];pp={(p['Path'],p['SHA256']) for p in pp};need(pp,'No recorded execution-file identity '+name)
  need(len({h for p,h in pp})==1,'Ambiguous execution code versions '+name)
  # Multiple byte-identical aliases are acceptable only with an explicit existing recorded location.
  p,h=sorted(pp)[0];self.rd.read({'Path':p,'SHA256':h},'REGISTERED_EXECUTION_CODE_'+name);return {'Path':p,'SHA256':h}
 def lr_request(self,fit,evidence,row):
  s=self.state;proc=fit.split('_')[0];idxpin=evidence['Calibration_Records'];idx=self.rd.obj(idxpin,'LR_CURRENT_COMPONENT_INDEX_'+fit);pr=self.rd.obj(evidence['Source_Selected_Procedure'],'LR_SELECTED_PROCEDURE_'+fit)
  roles={};membership=next((r for r in s['Fit_Index'] if r['Fit_ID']==fit),None);need(membership,'Missing exact membership index '+fit)
  for key in ['FINAL_CALIBRATED','FINAL_RAW']:
   entry=idx[key];need(entry['Status']=='COMMITTED','Final LR component not committed '+fit+'/'+key)
   cp={'Path':str(PurePosixPath(entry['Attempt'])/('Commit.json' if fit=='P01' else 'commit.json')),'SHA256':entry['Commit_SHA256']};commit=self.rd.obj(cp,'LR_FINAL_COMMIT_'+fit+'/'+key)
   models=[p for p in commit['Files'] if PurePosixPath(p['Path']).suffix=='.joblib'];meta=[p for p in commit['Files'] if PurePosixPath(p['Path']).name in ['Unit_Metadata.json','data.json.gz']];need(len(models)==len(meta)==1,'No unique recorded model/metadata '+fit+'/'+key)
   self.rd.read(models[0],'LR_MODEL_'+fit+'/'+key);self.rd.read(meta[0],'LR_FIT_METADATA_'+fit+'/'+key);roles[key]={'Model':models[0],'Metadata':meta[0],'Commit':cp,'RTOL':0.0,'ATOL':commit.get('Reload_Probability_Atol',commit.get('Reload_Atol'))}
   # Missing tolerance remains a decision gap; compatible inference may still
   # report observed differences, never invent an approved PASS threshold.
  p4=s['P4'];p7=s['P7_Spec'];runpart=next((p for p in PurePosixPath(idxpin['Path']).parts if p.startswith('P6_P01_')),'')
  runtime=self.one_inventory_pin('prototype_runtime.py',runpart) if fit=='P01' else self.role('EXECUTED_P7_CODE_Runtime')
  for p in [p4['Implementation'],p4['Source_Rank_Code'],runtime,evidence['External_Master'],evidence['External_Eligible'],*([evidence['Source_Heldout']] if evidence.get('Source_Heldout') else [])]:self.rd.read(p,'LR_REQUIRED_'+fit)
  return {'Kind':'LR','Unit_ID':fit,'Procedure_ID':proc,'Model_Family':'Logistic Regression','Source_Domain':'IBM' if proc in ['P01','P02'] else 'HR','External_Domain':'HR' if proc in ['P01','P02'] else 'IBM','Source_Target':row['Source_Target'],'External_Target':row['External_Target'],'Direction':row['Direction'],'Configuration':row['Configuration'],'Compensation':'SOURCE_RANK','Fit_Scope':row['Fit_Scope'],'Repetition':fit.split('_r')[1].split('_f')[0] if '_r' in fit else 'NOT_APPLICABLE','Fold':fit.rsplit('_f',1)[1] if '_f' in fit else 'NOT_APPLICABLE','Components':roles,'Source_Procedure':evidence['Source_Selected_Procedure'],'Threshold':pr.get('Source_Threshold',pr.get('Threshold')),'External':evidence['External_Master'],'External_Eligible':evidence['External_Eligible'],'Heldout':evidence.get('Source_Heldout'),'Feature_Code':p4['Implementation'],'Feature_Module_Name':p4['Import_Module_Key'],'Rank_Code':p4['Source_Rank_Code'],'Runtime_Code':runtime,'Runtime_Module_Name':('step5_p01_runtime_' if fit=='P01' else 'step5_p7_runtime_')+runtime['SHA256'][:16],'Environment':s['Role_Pins']['PRIMARY_EXECUTION_ENVIRONMENT'],'Membership_Group':membership['Membership_Group'],'Memberships':s['Role_Pins']['REGISTERED_MEMBERSHIPS'],'Inputs':s['Role_Pins'],'Targets':s['Role_Pins']['TARGET_REGISTER'],'Marital_Map':self.role('MAPPING_Marital_Status_Mapping_Table_v1.csv')}
 def nl_request(self,p,u):
  s=self.state;d=self.rd.obj(p,'NL_UNIT_COMPLETION_'+u['Unit_ID']);need(d['Status']=='PASS' and d['Unit']['Unit_ID']==u['Unit_ID'],'Nonlinear unit identity differs')
  if d.get('Origin')=='INHERITED_S7_VERIFIED':d=self.rd.obj(d['Source_Receipt'],'INHERITED_S7_COMPLETION_'+u['Unit_ID']);need(d['Unit']['Unit_ID']==u['Unit_ID'] and d['Status']=='PASS','Inherited unit differs')
  fit=self.rd.obj(d['Fitting_Receipt'],'NL_FITTING_RECEIPT_'+u['Unit_ID']);mp=fit.get('Final_Model',fit.get('Model'));need(mp,'Missing model reference');self.rd.read(mp,'NL_MODEL_'+u['Unit_ID'])
  lock=self.rd.obj(fit['Prediction_Lock'],'NL_PREDICTION_LOCK_'+u['Unit_ID']);need(lock['Model']==mp,'Locked model identity differs')
  pred=fit.get('Master_Predictions',fit.get('Predictions'));need(lock['Predictions']==pred,'Locked predictions differ');self.rd.read(pred,'NL_LOCKED_PREDICTIONS_'+u['Unit_ID'])
  threshold=self.rd.obj(fit['Threshold'],'NL_THRESHOLD_'+u['Unit_ID']);cut=threshold['Source_Selected_Threshold'];need(lock['Source_Selected_Threshold']==cut,'Transferred cutoff changed')
  checks={x['Check_ID']:x for x in d['Checks']};reload_id='RELOAD' if 'RELOAD' in checks else 'RELOAD_AGREEMENT';c=checks[reload_id];cp=c.get('Evidence') or {'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};observed=self.rd.obj(cp,'NL_REGISTERED_RELOAD_POLICY')['Observed'];tol=observed.get('Probability_Margin_Tolerances',observed)
  ctx=fit.get('Final_Model_Context');need(ctx and ctx.get('Context_Details'),'Missing exact final model training context');self.rd.read(ctx['Context_Details'],'NL_FINAL_TRAINING_CONTEXT')
  sp=s['Nonlinear_Spec'];membership=next((r for r in s['Fit_Index'] if r['Fit_ID']==(u['LR_Primary_Parent_ID'] if u['Fit_Scope']=='FULL_SOURCE' else u['LR_Primary_Parent_ID']+'_r'+u['Repetition']+'_f'+u['Outer_Fold'])),None);need(membership,'No bound LR-matched membership scope')
  pre=sp['Tested_S4_Implementation']['Modules']['supplementary_nonlinear_preprocessing_v1.py'];route=sp['S5_Execution_Code']['supplementary_s5_seed_routing_v1.py'];rank=sp['Tested_S4_Implementation']['Rank_Dependency']
  held=fit.get('Source_Held_Out_Lock');held=held.get('Predictions') if held else None
  for dep in [pre,route,rank,sp['S5_Environment'],sp['Tested_S4_Implementation']['Policy'],*([held] if held else [])]:self.rd.read(dep,'NL_REQUIRED_'+u['Unit_ID'])
  return {'Kind':'NL','Unit_ID':u['Unit_ID'],'Procedure_ID':u['Procedure_ID'],'Model_Family':u['Family'],'Source_Domain':u['Source_Domain'],'External_Domain':'HR' if u['Source_Domain']=='IBM' else 'IBM','Direction':u['Direction'],'Configuration':u['Configuration'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Compensation':u['Compensation'],'Fit_Scope':u['Fit_Scope'],'Repetition':u['Repetition'],'Fold':u['Outer_Fold'],'Components':{'CALIBRATED_WITH_FINAL_BASE':{'Model':mp,'Metadata':ctx['Context_Details'],'Commit':ctx['Checkpoint'],'RTOL':tol.get('RTOL'),'ATOL':tol.get('ATOL')}},'Final_Context':ctx['Context_Details'],'Fitting_Receipt':d['Fitting_Receipt'],'Threshold':cut,'Threshold_Evidence':fit['Threshold'],'External':pred,'Heldout':held,'Feature_Code':pre,'Rank_Code':rank,'Routing_Code':route,'Environment':sp['S5_Environment'],'Policy':sp['Tested_S4_Implementation']['Policy'],'Membership_Group':membership['Membership_Group'],'Memberships':sp['Inherited_Memberships'],'Inputs':s['Role_Pins'],'Targets':s['Role_Pins']['TARGET_REGISTER']}
 def register_row(self,request,component,required=True):
  c=request['Components'][component];mp=c['Model'];current=self.rd.resolved_pin(mp,'AVAILABLE_MODEL');row={k:request.get(k,'') for k in ['Procedure_ID','Unit_ID','Model_Family','Direction','Configuration','Source_Target','External_Target','Fit_Scope']}
  return {**row,'Compensation_Representation':request['Compensation'],'Source_Repetition':request['Repetition'],'Source_Outer_Fold':request['Fold'],'Model_Component':component,'Model_Path':current['Path'],'Recorded_Model_SHA256':mp['SHA256'],'Observed_Model_SHA256':mp['SHA256'],'Preprocessing_Reference':{'Contained_In':mp,'Implementation':request['Feature_Code']},'Calibrator_Reference':{'Contained_In':mp,'Final_Base_Inside_Calibrator':component!='FINAL_RAW'} if component!='FINAL_RAW' else 'NOT_APPLICABLE_SEPARATE_RAW_FIT','Implementation_Reference':[request[k] for k in ['Feature_Code','Rank_Code','Runtime_Code','Routing_Code'] if k in request],'Environment_Reference':request['Environment'],'Training_Membership_Reference':[c['Metadata'],request['Memberships']],'Saved_Predictions_Reference':[request['External'],*([request['Heldout']] if request.get('Heldout') else [])],'Availability_Status':'VERIFIED_AVAILABLE','Verification_Status':'NOT RUN','Classification':'VERIFIED_AVAILABLE','Required_For_Proposed_Base_Availability_Audit':required,'Failure_Reason':'','Raw_Stream_Definition':'Separate fitted FINAL_RAW comparator' if component=='FINAL_RAW' else 'Final base inside calibrated procedure; no duplicate nonlinear raw fit'}
 def inventory(self):
  self.required('S0_EVIDENCE_BINDINGS');s=self.state;s['Models']=[];s['Requests']=[];s['Inventory_Errors']=[]
  by={}
  base_rows,deferred_rows=principal_lr_crosswalk(s['LR_Crosswalk']);s['Historical_Conditional_Crosswalk_Rows']=deferred_rows
  save(self.out/'S0_LR_Crosswalk_Scope_Diagnostic.json',{'Base_PASS_Rows':len(base_rows),'Unique_Principal_LR_Fits':len({r['LR_Fit_ID'] for r in base_rows}),'Historical_S3_Deferred_Rows':deferred_rows,'Interpretation':'S3 placeholders are historical scope records, not current S10 activation decisions. Current conditional evidence remains bound separately from S10. Original rows are unchanged.'})
  for r in base_rows:
   f=r['LR_Fit_ID'];e=decode(r['Evidence']);need(r['Status']=='PASS','LR base crosswalk not PASS '+f)
   if f in by:need(by[f][0]==e,'Conflicting matched LR bindings '+f)
   by[f]=(e,r)
  need(len(by)==64,'Expected 64 distinct principal LR units')
  s8z=self.archive(s['S8']['Review_ZIP'],'S8_REGISTERED_REVIEW');matrix=readcsv(self.member(s8z,'S8_Execution_Matrix.csv'));status=readcsv(self.member(s8z,'S8_Unit_Status.csv'));need(len(matrix)==len(status)==128,'Base matrix coverage differs');by_status={r['Unit_ID']:r for r in status}
  selected={r['Selected_Procedure'] for r in s['Branches']};need(len(selected)==4,'Source-selected nonlinear branch count differs')
  required_units=[('LR',fit,e,r) for fit,(e,r) in sorted(by.items())]
  required_units += [('NL',u['Unit_ID'],None,u) for u in matrix if u['Procedure_ID'] in selected]
  need(len(required_units)==128,'Proposed explanation availability scope should contain 128 units')
  for kind,uid,e,u in required_units:
   try:
    if kind=='LR':request=self.lr_request(uid,e,u)
    else:
     st=by_status[uid];values=[st[k] for k in ['Observed_Status','Status'] if k in st];need(values and len(set(values))==1 and values[0] in ['COMPLETE_INHERITED','COMPLETE_NEW'],'Recorded base completion status missing/conflicting '+uid)
     request=self.nl_request(decode(st['Completion']),u)
    request['Code_Config_Anchor']=self.identity;s['Requests'].append(request)
    for comp in request['Components']:s['Models'].append(self.register_row(request,comp))
   except Exception as exc:
    s['Inventory_Errors'].append({'Unit_ID':uid,'Reason':str(exc),'Kind':kind})
    pred=None
    try:
     if kind=='LR':pred=e.get('External_Master')
     else:
      dd=self.rd.obj(decode(by_status[uid]['Completion']),'PREDICTIONS_ONLY_COMPLETION')
      if dd.get('Source_Receipt'):dd=self.rd.obj(dd['Source_Receipt'],'PREDICTIONS_ONLY_INHERITED')
      pred=dd.get('External_Predictions',dd.get('Master_Predictions'))
     if pred:self.rd.read(pred,'PREDICTIONS_ONLY_'+uid)
    except Exception:pred=None
    s['Models'].append({'Unit_ID':uid,'Procedure_ID':uid.split('_')[0],'Model_Family':'Logistic Regression' if kind=='LR' else u.get('Family'),'Direction':u.get('Direction'),'Configuration':u.get('Configuration'),'Fit_Scope':u.get('Fit_Scope'),'Saved_Predictions_Reference':pred,'Availability_Status':'PREDICTIONS_ONLY_STATE_OR_LOADER_UNRESOLVED' if pred else 'MISSING_REQUIRED_EVIDENCE','Classification':'MISSING_REQUIRED_EVIDENCE','Verification_Status':'BLOCKED','Required_For_Proposed_Base_Availability_Audit':True,'Failure_Reason':str(exc)})
   print('S0 model inventory',len({r['Unit_ID'] for r in s['Models']}),'/128',uid,flush=True)
  # Activated nonlinear sensitivities are audited separately; this does not approve explanation scope.
  observed=self.rd.csv(s['S10']['Outputs']['Observed_Execution_Manifest'],'S10_ACTUAL_SENSITIVITY_STATES');conditional=[]
  for row in observed:
   try:
    pp=[p for _,p in refs(row) if PurePosixPath(p['Path']).name=='S10_Unit_Completion.json'];unique={(p['Path'],p['SHA256']) for p in pp}
    if not unique:continue
    need(len(unique)==1,'Ambiguous conditional state completion');path,sha=next(iter(unique));done=self.rd.obj({'Path':path,'SHA256':sha},'CONDITIONAL_COMPLETION');fit=self.rd.obj(done['Fitting_Receipt'],'CONDITIONAL_FITTING_RECEIPT');u=done['Unit'];mp=fit.get('Model',fit.get('Final_Model'));self.rd.read(mp,'CONDITIONAL_MODEL');conditional.append(u['Unit_ID'])
    s['Models'].append({'Procedure_ID':u['Procedure_ID'],'Unit_ID':u['Unit_ID'],'Model_Family':u.get('Family',u.get('Family_Code')),'Direction':u['Direction'],'Configuration':u['Configuration'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Compensation_Representation':u['Compensation'],'Fit_Scope':u['Fit_Scope'],'Source_Repetition':'NOT_APPLICABLE','Source_Outer_Fold':'NOT_APPLICABLE','Model_Component':'CALIBRATED_WITH_FINAL_BASE','Model_Path':self.rd.resolved_pin(mp)['Path'],'Recorded_Model_SHA256':mp['SHA256'],'Observed_Model_SHA256':mp['SHA256'],'Preprocessing_Reference':fit.get('Audit'),'Calibrator_Reference':mp,'Implementation_Reference':fit.get('Binding',{}).get('Code'),'Environment_Reference':fit.get('Binding',{}).get('Environment'),'Training_Membership_Reference':fit.get('Audit'),'Saved_Predictions_Reference':fit.get('Predictions'),'Availability_Status':'VERIFIED_HISTORICAL_OR_OPTIONAL','Classification':'VERIFIED_HISTORICAL_OR_OPTIONAL','Verification_Status':'NOT APPLICABLE','Required_For_Proposed_Base_Availability_Audit':False,'Failure_Reason':'Optional sensitivity state identity verified; prediction reconstruction is not part of the proposed base availability audit.'})
   except Exception as exc:s['Gaps'].append({'Role':'OPTIONAL_NONLINEAR_SENSITIVITY_STATE','Unit_ID':row.get('Unit_ID','UNRESOLVED'),'Classification':'MISSING_REQUIRED_EVIDENCE','Required':False,'Reason':str(exc),'Remedy':'Recover the exact recorded sensitivity state before proposing reuse. Base model checks remain separate; do not fit.'})
  s['Conditional_State_Count']=len(set(conditional))
  # Inspect only recorded final-state model entries, never enumerate checkpoint trees.
  principal={v['Model']['SHA256'] for q in s['Requests'] for v in q['Components'].values()};optional=[]
  for inv in s['LR_Inventory']:
   mp=rowpin(inv)
   if not mp or not mp['Path'].lower().endswith(('.joblib','.pkl')) or not re.search(r'/FINAL_(RAW|CALIBRATED)(/|_)',mp['Path'],re.I) or mp['SHA256'] in principal:continue
   try:
    self.rd.read(mp,'RECORDED_ADDITIONAL_LR_FINAL_STATE');optional.append(mp)
    s['Models'].append({'Procedure_ID':inv.get('Procedure_ID','UNRESOLVED_METADATA'),'Unit_ID':inv.get('Fit_ID',inv.get('Unit_ID','UNRESOLVED_METADATA')),'Model_Family':'Logistic Regression','Direction':inv.get('Direction','UNRESOLVED_METADATA'),'Configuration':inv.get('Configuration','UNRESOLVED_METADATA'),'Compensation_Representation':inv.get('Representation','UNRESOLVED_METADATA'),'Fit_Scope':inv.get('Fit_Scope','UNRESOLVED_METADATA'),'Model_Path':mp['Path'],'Recorded_Model_SHA256':mp['SHA256'],'Observed_Model_SHA256':mp['SHA256'],'Availability_Status':'VERIFIED_HISTORICAL_OR_OPTIONAL','Classification':'VERIFIED_HISTORICAL_OR_OPTIONAL','Verification_Status':'BLOCKED','Required_For_Proposed_Base_Availability_Audit':False,'Failure_Reason':'Recorded final-state bytes exist; exact sensitivity unit, loader and prediction crosswalk must be resolved before reuse. No raw/current attempt inferred from folder date.'})
   except Exception as exc:s['Gaps'].append({'Role':'OPTIONAL_LR_STATE','Classification':'VERIFIED_HISTORICAL_OR_OPTIONAL','Required':False,'Reason':str(exc),'Remedy':'Resolve the exact sensitivity completion and model/prediction identities before proposing reuse.'})
  s['Additional_LR_State_Candidates']=len(optional);self.flush()
  return {'Expected_Base_Units':128,'Registered_Serialized_Components':sum(bool(r.get('Model_Path')) and r.get('Required_For_Proposed_Base_Availability_Audit') for r in s['Models']),'Base_Units_With_Complete_Requests':len(s['Requests']),'Inventory_Blockers':s['Inventory_Errors'],'Conditional_States_Identified':s['Conditional_State_Count'],'No_Blind_Or_Inactive_Target_States_Assumed':True}
 def resolve_request(self,v):
  if isinstance(v,dict):
   if isinstance(v.get('Path'),str) and re.fullmatch('[0-9a-fA-F]{64}',str(v.get('SHA256',''))):return self.rd.resolved_pin(v,'RECONSTRUCTION_DEPENDENCY')
   return {k:self.resolve_request(a) for k,a in v.items()}
  if isinstance(v,list):return [self.resolve_request(a) for a in v]
  return v
 def model_checks(self,limit=None):
  self.required('S0_MODEL_INVENTORY');need(limit is None or type(limit) is int and limit>0,'Max_Units must be positive or None')
  import subprocess
  s=self.state;s.setdefault('Unit_Results',{});env=environment();new=0;pending=[]
  for original in s['Requests']:
   uid=original['Unit_ID'];old=s['Unit_Results'].get(uid)
   try:
    needed={'numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl'}|({'cloudpickle','catboost','lightgbm'} if original.get('Kind')=='NL' else set());envkey=hb(jb({**{k:env[k] for k in ['Python','Platform','Machine','Executable']},'Packages':{k:env['Packages'][k] for k in sorted(needed)}}))
    resolved=self.resolve_request(original);anchor=hb(jb({'Request':resolved,'S0_Configuration':self.identity,'Environment_Fingerprint':envkey}));previous=self.rd.obj(old,'S0_COMMITTED_RECONSTRUCTION') if old else None
    if previous and previous['Anchor']==anchor:
     print('S0 reused matching',uid,previous['Status'],flush=True);continue
    if limit is not None and new>=limit:pending.append(uid);continue
    base=self.private/'prediction_checks'/uid/anchor/uuid.uuid4().hex[:12];req={**resolved,'Output_Folder':str(base),'Anchor':anchor,'S0_Code':self.cfg['Code']};rp=save(base/'Request.json',req)
    log=base/'Worker.log';worker=Path(self.cfg['Code']['step6_s0_predict.py']['Path']);self.rd.read(self.cfg['Code']['step6_s0_predict.py'],'S0_PREDICTION_WORKER_CODE')
    childenv={**os.environ,**{k:'1' for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']},'PYTHONDONTWRITEBYTECODE':'1'}
    print('S0 load and prediction check',uid,'no fitting',flush=True)
    with log.open('xb') as out:ret=subprocess.run([sys.executable,str(worker),'--request',rp['Path']],stdout=out,stderr=subprocess.STDOUT,env=childenv)
    need((base/'Result.json').is_file(),'Worker exited without a result '+uid+'; inspect '+str(log));result=json.loads((base/'Result.json').read_bytes());need(result['Anchor']==anchor,'Worker result anchor differs')
    s['Unit_Results'][uid]=pin(base/'Result.json');new+=1;self.flush();print(uid,result['Status'],result.get('Reason',''),flush=True)
   except Exception as exc:
    result={'Unit_ID':uid,'Status':'BLOCKED' if isinstance(exc,(Blocked,FileNotFoundError)) else 'FAIL','Classification':'MISSING_REQUIRED_EVIDENCE','Anchor':hb(jb(original)),'Reason':str(exc),'Streams':[],'New_Model_Fits':0};s['Unit_Results'][uid]=save(self.private/'prediction_checks'/uid/('Identity_Failure_'+uuid.uuid4().hex+'.json'),result);self.flush()
  results=[self.rd.obj(p,'S0_UNIT_RESULT') for p in s['Unit_Results'].values()];s['Streams']=[{'Unit_ID':r['Unit_ID'],**a} for r in results for a in r.get('Streams',[])];s['Pending_Prediction_Units']=pending
  for row in s['Models']:
   if not row.get('Required_For_Proposed_Base_Availability_Audit'):continue
   got=next((r for r in results if r['Unit_ID']==row['Unit_ID']),None)
   if got:row.update(Verification_Status=got['Status'],Classification=got.get('Classification','VERIFIED_AVAILABLE'),Failure_Reason=got.get('Reason',''),Verification_Limitations=got.get('Limitations',[]),Prediction_Verification_Evidence=s['Unit_Results'][row['Unit_ID']])
  good=sum(r['Status']=='PASS' for r in results);complete=not pending and len(results)==len(s['Requests']);self.flush()
  observed={'Attempted_Base_Units':len(results),'Reconstructed_Base_Units':good,'Pending_Units':pending,'Inventory_Missing_Units':s.get('Inventory_Errors',[]),'Complete_Attempts':complete,'No_Fitting':True}
  self.mark('S0_PREDICTION_RECONSTRUCTION','PASS' if good==128 and complete else 'BLOCKED',observed,'Some states are missing, incompatible, unresolved or pending' if good!=128 else '')
  return observed
 def scope_gaps(self):
  s=self.state;gaps=[r for r in s.get('Gaps',[]) if r.get('Role') in ['OPTIONAL_LR_STATE','OPTIONAL_NONLINEAR_SENSITIVITY_STATE']]
  for e in s.get('Inventory_Errors',[]):gaps.append({'Role':e['Unit_ID'],'Classification':'MISSING_REQUIRED_EVIDENCE','Required':True,'Reason':e['Reason'],'Remedy':'Supply the exact missing recorded state/metadata/code/receipt or approve a separate recovery decision. Do not fit.'})
  for uid,p in s.get('Unit_Results',{}).items():
   r=self.rd.obj(p,'S0_SCOPE_GAP_UNIT_RESULT')
   if r['Status']!='PASS':gaps.append({'Role':uid,'Classification':r.get('Classification','MISSING_REQUIRED_EVIDENCE'),'Required':True,'Reason':r.get('Reason',''),'Remedy':r.get('Remedy','Resolve the exact identity, schema or environment gap and rerun only this matching audit unit; no fitting.')})
  for cid in GATES[:-2]:
   c=s['Checks'].get(cid)
   if (not c or c['Status']!='PASS') and cid!='S0_PREDICTION_RECONSTRUCTION':gaps.append({'Role':cid,'Classification':'MISSING_REQUIRED_EVIDENCE','Required':True,'Reason':c['Reason'] if c else 'Mandatory check NOT RUN','Remedy':'Resolve the diagnostic in this check evidence. Dependent verification remains blocked; predecessor files are preserved.'})
  if 'S0_PREDICTION_RECONSTRUCTION' not in s['Checks']:gaps.append({'Role':'S0_PREDICTION_RECONSTRUCTION','Classification':'MISSING_REQUIRED_EVIDENCE','Required':True,'Reason':'Prediction reconstruction NOT RUN','Remedy':'Complete authority and inventory, then attempt the exact bound state checks in cell 5.'})
  gaps += [
   {'Role':'NONLINEAR_HR_A_B_TARGETS','Classification':'NOT_APPLICABLE','Required':False,'Reason':'Target-definition nonlinear procedures were not activated or run in the pinned completed supplement. This is not predecessor failure.','Remedy':'Any requested A/B nonlinear model explanation needs a separately documented scope and explicit recovery/new-fitting decision; no states assumed.'},
   {'Role':'NONLINEAR_FAIRNESS_SELECTION','Classification':'VERIFIED_HISTORICAL_OR_OPTIONAL','Required':False,'Reason':'Existing nonlinear fairness covers source-selected Expanded branches, not every Strict procedure.','Remedy':'Preserve the recorded selections and their source-only rule; no external reselection.'},
   {'Role':'BROADER_STRICT_NONLINEAR_FAIRNESS','Classification':'PROPOSED_SCOPE_EXTENSION','Required':False,'Reason':'A broader Strict audit is not an existing completed fairness deliverable.','Remedy':'Document an evaluation-only extension using exact existing predictions and support rules before running it.'},
   {'Role':'NONLINEAR_BLIND_MODELS','Classification':'PROPOSED_SCOPE_EXTENSION','Required':False,'Reason':'No nonlinear blind models are assumed to exist.','Remedy':'Obtain exact verified artifacts or a separate scope/recovery decision. No blind fitting in Phase 0.'},
   {'Role':'LR_SENSITIVITY_REUSE','Classification':'VERIFIED_HISTORICAL_OR_OPTIONAL','Required':False,'Reason':'LR sensitivity states require a current completion-to-model-to-prediction crosswalk. Optional model candidates in this register are not approved for reuse.','Remedy':'Resolve each exact sensitivity state and its environment before including it in the detailed plan.'},
   {'Role':'DETAILED_STEP6_SPECIFICATION','Classification':'PROPOSED_SCOPE_EXTENSION','Required':False,'Reason':'This audit does not approve or freeze the Step 6 matrix or explanation methods.','Remedy':'Draft and review the detailed specification using this availability register and explicit gaps.'}]
  s['Gaps']=gaps;self.flush();return {'Required_Gaps':sum(bool(g['Required']) for g in gaps),'Optional_And_Proposed':sum(not g['Required'] for g in gaps),'Explanation_Execution_Authorized':False}
 def reports(self):
  s=self.state;out={};pre=[]
  for name,cid,p in [('Primary LR','S0_PRIMARY_AUTHORITY',self.anchors['Primary_Completion']),('Nonlinear supplement','S0_SUPPLEMENT_AUTHORITY',self.anchors['Supplement_Completion'])]:
   c=s['Checks'].get(cid,{});pre.append({'Predecessor':name,'Status':c.get('Status','NOT RUN'),'Recorded_Completion':p,'Verification_Evidence':c.get('Evidence'),'Failure_Reason':c.get('Reason','Not evaluated')})
  finalstatuses=self.flags();progress=[{'Phase':'S6-0','Status':'AUDIT_EXECUTED_DELIVERY_PENDING' if finalstatuses['S6_0_Audit_Executed'] else 'INCOMPLETE_AUDIT','Detailed_Plan_Frozen':False,'Explanation_Execution_Approved':False,**finalstatuses}]
  verification=[{'Check_ID':cid,'Mandatory':True,'Status':s['Checks'].get(cid,{}).get('Status','NOT RUN'),'Observed_Result':self.rd.obj(s['Checks'][cid]['Evidence']).get('Observed_Result') if cid in s['Checks'] else 'Not executed','Evidence':s['Checks'].get(cid,{}).get('Evidence'),'Failure_Reason':s['Checks'].get(cid,{}).get('Reason','')} for cid in GATES if cid!='S0_PACKAGES']
  items=[('Step6_Predecessor_Status_and_Handoff_v1.csv',pre,()),('Step6_Evidence_Bindings_v1.csv',s['Records'],('Logical_Role','Recorded_Path','Recorded_Expected_SHA256','Observed_SHA256','Verification_Status','Failure_Reason')),('Step6_Model_State_Availability_Register_v1.csv',s['Models'],('Procedure_ID','Unit_ID','Model_Family','Direction','Configuration','Source_Target','External_Target','Compensation_Representation','Fit_Scope','Source_Repetition','Source_Outer_Fold','Model_Path','Recorded_Model_SHA256','Observed_Model_SHA256','Preprocessing_Reference','Calibrator_Reference','Implementation_Reference','Environment_Reference','Training_Membership_Reference','Saved_Predictions_Reference','Availability_Status','Verification_Status','Failure_Reason')),('Step6_Scope_Gaps_v1.csv',s['Gaps'],('Role','Classification','Required','Reason','Remedy')),('Step6_Handoff_Verification_Report_Prearchive.csv',verification,()),('Step6_Phase_Progress_Register_Prearchive.csv',progress,()),('Step6_Prediction_Stream_Reconstruction_v1.csv',s['Streams'],('Unit_ID','Population','Stream','N','Maximum_Absolute_Difference','Maximum_Relative_Difference','Status'))]
  for name,rr,fields in items:out[name]=table(self.payload/name,rr,fields)
  counts=[]
  for kind,families in [('LR principal',{'Logistic Regression'}),('Source selected nonlinear',{'CatBoost','LightGBM','CB','LG'})]:
   rr=[r for r in s['Models'] if r.get('Required_For_Proposed_Base_Availability_Audit') and r.get('Model_Family') in families]
   counts.append({'Group':kind,'Expected_Fitting_Units':64,'Expected_Serialized_Final_Components':128 if kind=='LR principal' else 64,'Units_With_Verified_Model_Bytes':len({r['Unit_ID'] for r in rr if r.get('Model_Path')}),'Components_With_Verified_Bytes':sum(bool(r.get('Model_Path')) for r in rr),'Units_With_Predictions_Reconstructed':len({r['Unit_ID'] for r in rr if r['Verification_Status']=='PASS'})})
  out['Step6_Model_State_Count_Summary_v1.csv']=table(self.payload/'Step6_Model_State_Count_Summary_v1.csv',counts)
  out['Step6_Target_Eligibility_Summary_v1.csv']=table(self.payload/'Step6_Target_Eligibility_Summary_v1.csv',s.get('Target_Summary',[]))
  summaries=[self.rd.obj(p,'S0_AGGREGATE_VERIFICATION_SUMMARY') for p in s.get('Unit_Results',{}).values()]
  out['Step6_Unit_Prediction_Verification_Summary_v1.json']=save(self.payload/'Step6_Unit_Prediction_Verification_Summary_v1.json',{'Units':summaries,'Employee_Level_Rows_Included':False,'Raw_Margins':'Compared only where a saved margin reference exists; otherwise explicitly recorded as finite-only diagnostics.'})
  return out
 def flags(self):
  s=self.state;authority=all(s['Checks'].get(k,{}).get('Status')=='PASS' for k in ['S0_INITIALIZATION','S0_PRIMARY_AUTHORITY','S0_SUPPLEMENT_AUTHORITY','S0_EVIDENCE_BINDINGS']);inventory=s['Checks'].get('S0_MODEL_INVENTORY',{}).get('Status')=='PASS';attempts=len(s.get('Unit_Results',{}))==len(s.get('Requests',[])) and not s.get('Pending_Prediction_Units',[])
  executed=authority and inventory and attempts and 'S0_SCOPE_GAPS' in s['Checks'];ready=executed and not any(g.get('Required') for g in s.get('Gaps',[])) and s['Checks'].get('S0_PREDICTION_RECONSTRUCTION',{}).get('Status')=='PASS'
  return {'S6_0_Audit_Executed':executed,'Required_Evidence_Ready':ready,'Ready_For_Detailed_Plan_Drafting':executed,'Ready_For_Explanation_Execution':False,'Audit_Executed_Meaning':'True means all discoverable proposed units were inventoried and each load/reconstruction was attempted or explicitly blocked; false means the audit itself remains incomplete. Gaps are retained.','Drafting_Meaning':'True permits drafting a conditional plan from the executed audit, retaining unresolved state/environment gaps as prerequisites. False means the handoff audit is incomplete. Neither value grants scientific scope approval.','Execution_Meaning':'Always false in Phase 0. No reviewed/frozen Step 6 explanation specification or execution gate is issued.'}
 def package(self):
  need(not self.state.get('Pending_Prediction_Units',[]),'Prediction checks remain pending. Resume cell 5; do not issue an incomplete delivery inadvertently.')
  if not self.state.get('Environment'):self.state['Environment']=save(self.out/'environment_probes'/'Blocked_Audit_Environment.json',environment())
  self.stage('S0_SCOPE_GAPS',self.scope_gaps);files=self.reports();env=self.state.get('Environment')
  if env:files['Step6_S0_Environment_Record_v1.json']=put(self.payload/'Step6_S0_Environment_Record_v1.json',Path(env['Path']).read_bytes())
  files['S0_Configuration.json']=save(self.payload/'S0_Configuration.json',self.cfg)
  for name,p in self.cfg['Code'].items():self.rd.read(p,'S0_FINAL_CODE');put(self.payload/'code'/name,Path(p['Path']).read_bytes())
  manifestfiles=[p for p in sorted(self.payload.rglob('*')) if p.is_file()]
  inv=table(self.payload/'Step6_S0_Artifact_Inventory_v1.csv',[{'Member_Path':p.relative_to(self.payload).as_posix(),**pin(p),'Scope':'S0_REPORTS_CODE_CONFIG_ONLY'} for p in manifestfiles]);entries=[{'Member_Path':p.relative_to(self.payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(self.payload.rglob('*')) if p.is_file()]
  need(all(not e['Member_Path'].lower().endswith(('.pkl','.joblib','.parquet','.npz','.gz','.zip','.ipynb')) for e in entries),'Private or nested artifact in compact payload')
  hp=save(self.out/'hashlists'/'S0_Payload_SHA256.json',{'Members':entries,'Excludes':'This list itself; ZIPs; post-write packaging and completion records'});archive=self.out/'archives'/(self.cfg['Run_ID']+'_Review.zip');archive.parent.mkdir(exist_ok=True)
  need(not archive.exists(),'This run already has an archive. Display the existing delivery or use a new successor; do not mutate issued payload.')
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
   for e in entries:z.write(self.payload/e['Member_Path'],e['Member_Path'])
   z.write(hp['Path'],'S0_Payload_SHA256.json')
  with zipfile.ZipFile(archive) as z:
   need(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())=={e['Member_Path'] for e in entries}|{'S0_Payload_SHA256.json'},'Review member coverage differs')
   need(z.testzip() is None and hb(z.read('S0_Payload_SHA256.json'))==hp['SHA256'],'Archive integrity differs')
   for e in entries:need(hb(z.read(e['Member_Path']))==e['SHA256'] and len(z.read(e['Member_Path']))==e['Bytes'],'Review member hash mismatch')
  required={'Step6_Predecessor_Status_and_Handoff_v1.csv','Step6_Evidence_Bindings_v1.csv','Step6_Model_State_Availability_Register_v1.csv','Step6_Scope_Gaps_v1.csv','Step6_S0_Artifact_Inventory_v1.csv','S0_Configuration.json'};need(required<={e['Member_Path'] for e in entries},'Required compact review roles missing')
  self.mark('S0_PACKAGES','PASS',{'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Payload_Hash_List':hp,'Private_Records_Excluded':True})
  external=self.out/'external';external.mkdir(exist_ok=True);flags=self.flags();ready=flags['Required_Evidence_Ready'];complete=flags['S6_0_Audit_Executed']
  finalreport=table(external/'Step6_Handoff_Verification_Report_v1.csv',[{'Check_ID':cid,'Mandatory':True,'Status':self.state['Checks'].get(cid,{}).get('Status','NOT RUN'),'Observed_Result':self.rd.obj(self.state['Checks'][cid]['Evidence']).get('Observed_Result') if cid in self.state['Checks'] else 'Not executed','Evidence':self.state['Checks'].get(cid,{}).get('Evidence'),'Failure_Reason':self.state['Checks'].get(cid,{}).get('Reason','')} for cid in GATES]);progress=table(external/'Step6_Phase_Progress_Register_v1.csv',[{'Phase':'S6-0','Status':'COMPLETE_AUDIT_READY' if ready else 'COMPLETE_AUDIT_WITH_BLOCKERS' if complete else 'INCOMPLETE_AUDIT',**flags,'Plan_Frozen':False}])
  completion=save(external/'Step6_S0_Completion_Receipt_v1.json',{'Run_ID':self.cfg['Run_ID'],**flags,'Archive_Readback':'PASS','Review_ZIP':pin(archive),'Final_Verification_Report':finalreport,'Final_Progress_Register':progress,'Payload_Inventory':inv,'Required_Reports':files,'Blockers':[g for g in self.state['Gaps'] if g['Required']],'Proposed_Extensions':[g for g in self.state['Gaps'] if g['Classification']=='PROPOSED_SCOPE_EXTENSION'],'Payload_Records':'Prearchive report/progress are historical delivery-pending snapshots. Final packaging/report/progress/receipts are external and are not inside their own payload hash scope.','New_Model_Fits':0,'Substantive_SHAP':False,'Plan_Frozen':False})
  delivery=save(external/'Step6_S0_External_Delivery_Receipt_v1.json',{'Run_ID':self.cfg['Run_ID'],'Completion':completion,'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Payload_Hash_List':hp,'Final_Verification_Report':finalreport,'Final_Progress_Register':progress,'Scientific_Readiness':flags})
  save(self.bind/'Step6_S0_Handoff_Pointer_v1.json',{'Completion':completion,'Delivery':delivery,'Reports':files,'Final_Report':finalreport,'Progress':progress,'No_Predecessor_File_Changed':True});return {'Completion':completion,'Delivery':delivery,'Review_ZIP':pin(archive),'Final_Report':finalreport,'Progress':progress,**flags}

def main(request_path):
 request=json.loads(Path(request_path).read_bytes());lock=None
 # Runtime-local OS lock is released even if the interpreter dies. Never delete
 # a predecessor ledger or treat an unrelated PID as proof of completion.
 if os.name=='posix':
  import fcntl,tempfile
  lock=open(Path(tempfile.gettempdir())/('step6_s0_'+hb(jb(request['Configuration']))+'.lock'),'a+')
  try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:
   print('Another exact S0 worker is active in this runtime. Do not launch a second worker.',flush=True);return 1
 o=Audit(request['Configuration']);mode=request['Mode']
 try:
  need(mode in ['status','package'] or not (o.out/'external'/'Step6_S0_External_Delivery_Receipt_v1.json').exists(),'Issued run is immutable. Display it, or create an explicitly versioned successor for further checks.')
  if mode=='bind':
   o.stage('S0_INITIALIZATION',o.initialize);o.stage('S0_PRIMARY_AUTHORITY',o.primary);o.stage('S0_SUPPLEMENT_AUTHORITY',o.supplement);o.stage('S0_EVIDENCE_BINDINGS',o.bindings);result={'Checks':o.state['Checks']}
  elif mode=='inventory':result=o.stage('S0_MODEL_INVENTORY',o.inventory)
  elif mode=='models':result=o.model_checks(request.get('Max_Units'))
  elif mode=='package':
   existing=o.out/'external'/'Step6_S0_External_Delivery_Receipt_v1.json'
   if existing.exists():
    d=json.loads(existing.read_bytes());o.rd.read(d['Completion'],'ISSUED_COMPLETION');o.archive(d['Review_ZIP'],'ISSUED_REVIEW');result=d
   else:result=o.package()
  elif mode=='status':result={'Checks':o.state['Checks'],'Flags':o.flags(),'Unit_Counts':dict(Counter(r.get('Verification_Status','NOT RUN') for r in o.state['Models'])),'Streams':o.state['Streams'],'Model_States':o.state['Models'],'Gaps':o.state['Gaps'],'Environment':o.state.get('Environment'),'Run_ID':o.cfg['Run_ID']}
  else:raise ValueError('Unknown S0 mode; no scientific mode exists')
  o.flush();save(request['Response'],{'Mode':mode,'Completed':True,'Result':result,'New_Model_Fits':0});return 0
 except Exception as exc:
  o.flush();save(Path(request_path).with_name('Failure.json'),{'Mode':mode,'Reason':str(exc),'Traceback':traceback.format_exc(),'New_Model_Fits':0});print('S0 STOP',str(exc),flush=True);return 1
if __name__=='__main__':sys.exit(main(sys.argv[1]))
