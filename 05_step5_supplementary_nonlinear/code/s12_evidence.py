"""S12 evidence-only finalization. No predictive-model fitting or bootstrap execution."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import Counter,deque
import ast,base64,csv,gzip,hashlib,io,json,math,os,re,shutil,subprocess,sys,time,traceback,uuid,zipfile
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
GATES=['S12_AUTHORITY','S12_REQUIREMENTS','S12_COVERAGE','S12_DEPENDENCIES','S12_PERSISTENCE','S12_METRIC_RECONSTRUCTION','S12_UNCERTAINTY','S12_REPORTS','S12_NOTEBOOK','S12_PACKAGES']
def need(v,m):
 if not v:raise ValueError(m)
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def hb(b):return hashlib.sha256(b).hexdigest()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 f=Path(p['Path']);need(f.is_file(),'Missing exact dependency: '+str(f));q=pin(f);need(q['SHA256']==p['SHA256'],'Changed bound dependency: '+str(f));return f.read_bytes()
def obj(p):return json.loads(read(p))
def put(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Preserve differing immutable S12 file: '+str(p));return pin(p)
 t=p.with_name('.pending_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Write/read-back differs');os.replace(t,p);return pin(p)
def save(p,v):return put(p,jb(v))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def table(p,rr):
 rr=[{'Analysis_Label':LABEL,**r} for r in rr];fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,ensure_ascii=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return put(p,s.getvalue().encode('utf-8-sig'))
def safe(s):return bool(s) and ':' not in s and '\\' not in s and not PurePosixPath(s).is_absolute() and '..' not in PurePosixPath(s).parts
def pins(v,role='ROOT'):
 if isinstance(v,dict):
  if isinstance(v.get('Path'),str) and re.fullmatch('[0-9a-fA-F]{64}',str(v.get('SHA256',''))):yield role,{'Path':v['Path'],'SHA256':v['SHA256'].lower()}
  if v.get('Evidence_Path') and v.get('Evidence_SHA256'):yield role+'/CHECK',{'Path':v['Evidence_Path'],'SHA256':v['Evidence_SHA256']}
  for k,x in v.items():
   if k not in ['Authority','Historical','Historical_Decisions','Predecessor','Preserved_Predecessor','Previous_Attempts','Failed_Attempts','Original_Configuration','Source_Register']:yield from pins(x,role+'/'+k)
 elif isinstance(v,list):
  for i,x in enumerate(v):yield from pins(x,role+'/'+str(i))
def loadmodule(p,name):
 import importlib.util
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
def normalized_s8_status(blob):
 rr=rows(blob);need(len(rr)==128,'S8 status must contain exactly128 rows')
 headers=set(rr[0]);columns=[k for k in ['Observed_Status','Status'] if k in headers]
 need(columns,'S8 status schema lacks an explicitly recognized status column')
 need({'Unit_ID','Completion'}<=headers,'S8 status missing unit/completion binding columns')
 need(len({r['Unit_ID'] for r in rr})==128 and all(r['Unit_ID'] for r in rr),'Duplicate/empty S8 status unit identities')
 out=[]
 for r in rr:
  values=[r[k] for k in columns];need(len(set(values))==1,'Conflicting S8 observed/status columns '+r['Unit_ID'])
  need(values[0] in ['COMPLETE_NEW','COMPLETE_INHERITED'],'Unfinished/unrecognized S8 status '+r['Unit_ID']+': '+repr(values[0]))
  p=json.loads(r['Completion']);need(isinstance(p,dict) and isinstance(p.get('Path'),str) and re.fullmatch('[0-9a-f]{64}',str(p.get('SHA256',''))),'Missing exact S8 completion identity '+r['Unit_ID'])
  out.append({**r,'Status':values[0]})
 return out,{'Original_Columns':list(rr[0]),'Accepted_Status_Columns':columns,'Normalized_Field':'Status','Policy':'Exact declared column identity; no status inference or missing-status defaults. Completion receipts and base identities are verified separately.','Counts':dict(Counter(r['Status'] for r in out)),'Original_CSV_SHA256':hb(blob),'Input_Bytes_Modified':False}

class Final:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.run=cfg['Run_ID'];need(self.run.startswith('S12_') and '/' not in self.run and '\\' not in self.run,'Invalid S12 ID');self.out=self.root/'09_verification'/self.run;self.rep=self.root/'10_reports'/self.run;self.out.mkdir(parents=True,exist_ok=True);self.rep.mkdir(parents=True,exist_ok=True);self.config=save(self.out/'S12_Configuration.json',cfg);start=self.out/'S12_Run_Start.json';self.started=obj(pin(start)) if start.exists() else {'Analysis_Label':LABEL,'UTC':datetime.now(timezone.utc).isoformat(),'Configuration':self.config};save(start,self.started);self.identity=hb(jb(cfg));self.refs={};self.archives={};self.roles={};self.roots={};self.checks={};p=self.out/'Current_Checks.json'
  if p.exists():self.checks=obj(pin(p))
 def mark(self,cid,status,observed,reason=''):
  r={'Analysis_Label':LABEL,'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Configuration':self.config,'New_Model_Fits':0,'Invocation_Request':getattr(self,'request_pin',None)};p=save(self.out/'checks'/cid/(hb(jb(r))+'.json'),r);self.checks[cid]=p;t=self.out/('.checks_'+uuid.uuid4().hex);t.write_bytes(jb(self.checks));os.replace(t,self.out/'Current_Checks.json');print(cid,status,reason,flush=True);return p
 def stage(self,cid,fn):
  try:r=fn();self.mark(cid,'PASS',r);return r
  except Exception as e:self.mark(cid,'FAIL',{'Traceback':traceback.format_exc()},str(e));raise
 def require(self,*ids):
  for cid in ids:need(cid in self.checks and obj(self.checks[cid])['Status']=='PASS','Prerequisite not PASS: '+cid)
 def get(self,p,role):self.refs[role]=p;return read(p)
 def jo(self,p,role):return json.loads(self.get(p,role))
 def receipt(self,p,phase,count):
  r=self.jo(p,phase+'_RECEIPT');need(r.get(phase+'_Complete') is True and not r.get('Blockers',[]),phase+' incomplete');cc=r['Mandatory_Checks'];need(len(cc)==count and len({c['Check_ID'] for c in cc})==count and all(c['Status']=='PASS' for c in cc),phase+' mandatory coverage differs')
  for c in cc:
   e=c.get('Evidence') or {'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};q=self.jo(e,phase+'_'+c['Check_ID']);need(q.get('Status')=='PASS',phase+' check evidence failed');self.roots[phase+'_'+c['Check_ID']]=e
  return r
 def archive(self,p,label):
  b=self.get(p,label+'_ARCHIVE');z=zipfile.ZipFile(io.BytesIO(b));names=z.namelist();need(len(names)==len(set(names)) and all(safe(n) for n in names) and z.testzip() is None,'Unsafe/corrupt '+label+' archive');hs=[n for n in names if n==label+'_Payload_SHA256.json'];need(len(hs)==1,'Ambiguous '+label+' archive hash list');h=json.loads(z.read(hs[0]));need(set(names)=={x['Member_Path'] for x in h['Members']}|{hs[0]},'Archive role/member coverage differs '+label)
  for x in h['Members']:need(hb(z.read(x['Member_Path']))==x['SHA256'] and len(z.read(x['Member_Path']))==int(x['Bytes']),'Archive bytes differ '+label+'/'+x['Member_Path'])
  self.archives[label]=z;return z
 def member(self,label,basename):
  z=self.archives[label];nn=[n for n in z.namelist() if PurePosixPath(n).name==basename];need(len(nn)==1,'Missing/ambiguous authoritative '+label+' role '+basename);b=z.read(nn[0]);p=put(self.out/'bound_aggregate_sources'/label/nn[0],b);self.roles[label+':'+basename]=p;return b
 def authority(self):
  self.s11=self.receipt(self.cfg['S11_Completion'],'S11',12);d=self.jo(self.cfg['S11_Delivery'],'S11_DELIVERY');need(d['S11_Complete'] and d['Archive_Readback']=='PASS' and d['Completion']['SHA256']==self.cfg['S11_Completion']['SHA256'] and d['Review_ZIP']['SHA256']==self.s11['Outputs']['Review_ZIP']['SHA256'],'S11 delivery mismatch');self.archive(d['Review_ZIP'],'S11');self.roots.update(S11=self.cfg['S11_Completion'],S11_DELIVERY=self.cfg['S11_Delivery'])
  self.s10=self.receipt(self.s11['Authority_S10'],'S10',10);self.archive(self.s10['Outputs']['Review_ZIP'],'S10');self.s9=self.receipt(self.s10['Original_S9'],'S9',9);self.archive(self.s9['Outputs']['Review_ZIP'],'S9');self.s8=self.receipt(self.s9['S8_Completion'],'S8',10);self.archive(self.s8['Review_ZIP'],'S8');self.base=self.s8['Original_S8_Binding'];self.spec=self.jo(self.base['Spec'],'FROZEN_SPEC');need(self.spec['Independent_Retraining_Repeats']==0,'Conflict: independent repeat exclusion differs');need(self.spec['Status']=='FROZEN_IMPLEMENTATION_S6_NOT_RUN','Unrecognized frozen implementation');self.plan=self.spec['Frozen_Plan_Composite'];self.roots.update(FROZEN_SPEC=self.base['Spec'],BASE_BINDING_CONFIG=self.base['Configuration'],S6=self.base['S6'],S7=self.base['S7']);self.s7=self.jo(self.base['S7'],'S7_COMPLETION');need(self.s7['S7_Complete'] and not self.s7['Blockers'],'S7 incomplete');self.s6=self.jo(self.base['S6'],'S6_RELEASE');need(self.s6['S6_Complete'] and self.s6['Pretraining_Release']=='PASS' and not self.s6['Blockers'],'S6 release incomplete');self.s5=self.jo(self.s6['Frozen_S5_Receipt'],'S5_DELIVERY');need(self.s5['S5_Complete'],'S5 delivery incomplete');self.s5cross=self.jo(self.spec['Authority_Crosswalk'],'FROZEN_AUTHORITY_CROSSWALK');self.s3=self.jo(self.s5cross['S3'],'S3_COMPLETION');self.s4=self.jo(self.s5cross['S4'],'S4_COMPLETION');need(self.s3['S3_Complete'] and not self.s3['Unresolved_Required_Identities'] and self.s4['S4_Complete'],'S3/S4 incomplete');need(len(self.s4['Mandatory_Checks'])==58 and all(r['Status']=='PASS' for r in self.s4['Mandatory_Checks']),'S4 required compatibility coverage differs')
  import xml.etree.ElementTree as E
  with zipfile.ZipFile(io.BytesIO(self.get(self.plan['Original_Plan_Unchanged'],'FROZEN_PLAN'))) as z:r=E.fromstring(z.read('word/document.xml'))
  self.paragraphs=[''.join(t.text or '' for t in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')) for p in r.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p')];need(any('No additional independent retraining repeats are included' in p for p in self.paragraphs),'Repeat exclusion not found in frozen plan');self.notebookclauses=[p for p in self.paragraphs if p.startswith(('The final supplementary notebook must','Save an immutable executed-notebook','Prepare a compact aggregate review ZIP'))];need(len(self.notebookclauses)==3 and 'traceable access-controlled dependencies' in self.notebookclauses[2],'Notebook/package authority conflict');need(any('versioned manuscript supplement retaining primary LR findings' in p for p in self.paragraphs),'Missing registered standalone manuscript-supplement deliverable; report a conflict before choosing an integrated successor');save(self.out/'S12_Governing_Deliverables.json',{'Analysis_Label':LABEL,'Plan':self.plan,'Exact_Clauses':self.notebookclauses,'Packaging_Choice':'Compact review plus reproducibility index archive with verified Drive-resident dependencies. Neither ZIP is self-contained. No access permissions are changed.','Independent_Training_Repeats':0})
  self.verplan=rows(self.get(self.spec['Register_Successors']['Supplementary_Nonlinear_Verification_Plan_v1.csv'],'FROZEN_VERIFICATION_PLAN'));self.register=rows(self.get(self.spec['Register_Successors']['Supplementary_Nonlinear_Experiment_Register_v1.csv'],'FROZEN_EXPERIMENT_REGISTER'));self.roots.update({k:p for k,p in self.spec['Register_Successors'].items()});self.roots.update({k:p for k,p in self.refs.items()});save(self.out/'S12_Authority_State.json',{'S11':self.s11,'S10':self.s10,'S9':self.s9,'S8':self.s8,'Base':self.base,'Spec':self.spec,'S7':self.s7,'S6':self.s6,'S5_Crosswalk':self.s5cross,'Roles':self.roles,'Roots':self.roots});return {'Observed_Phase_Receipts':'S8–S11 completed, with exact mandatory check evidence and ZIP read-back','Plan':self.plan,'Independent_Repeats':0,'Notebook_And_Package_Clauses':self.notebookclauses}
 def requirements(self):
  need({r['Check_ID'] for r in self.verplan if r['Phase']=='S12'}=={'S12_PERSISTENCE','S12_NOTEBOOK','S12_REPORTS','S12_PACKAGES'},'Frozen final requirement coverage conflict');mapping={'S3':'S12_AUTHORITY,S12_DEPENDENCIES','S4':'S12_AUTHORITY,S12_DEPENDENCIES,S12_PERSISTENCE','S5':'S12_AUTHORITY,S12_DEPENDENCIES','S6':'S12_AUTHORITY,S12_DEPENDENCIES,S12_PERSISTENCE','S7':'S12_COVERAGE,S12_PERSISTENCE','S8':'S12_COVERAGE,S12_DEPENDENCIES,S12_PERSISTENCE,S12_METRIC_RECONSTRUCTION','S9':'S12_METRIC_RECONSTRUCTION,S12_UNCERTAINTY','S10':'S12_COVERAGE,S12_METRIC_RECONSTRUCTION,S12_UNCERTAINTY','S11':'S12_COVERAGE,S12_METRIC_RECONSTRUCTION,S12_UNCERTAINTY','S12':'S12_PERSISTENCE,S12_NOTEBOOK,S12_REPORTS,S12_PACKAGES'}
  rr=[{'Registered_Check_ID':r['Check_ID'],'Phase':r['Phase'],'Required':r['Required'],'Activation_Rule':r['Activation_Rule'],'Requirement':r['Requirement'],'S12_Observed_Gates':mapping[r['Phase']],'Initial_Status':'NOT RUN','Evidence_Policy':'Exact current completed receipt plus byte-verified supporting records; inactive branches resolved in scope matrix'} for r in self.verplan];p=table(self.out/'S12_Requirement_Evidence_Crosswalk.csv',rr);save(self.out/'S12_Initial_Gates.json',{'Analysis_Label':LABEL,'Gates':{k:'NOT RUN' for k in GATES},'Source':self.spec['Register_Successors']['Supplementary_Nonlinear_Verification_Plan_v1.csv']});return {'Crosswalk':p,'Registered_Requirements':len(rr),'No_Repeat_Requirements_Added':True}
 def coverage(self):
  matrix=rows(self.member('S8','S8_Execution_Matrix.csv'));status,schema=normalized_s8_status(self.member('S8','S8_Unit_Status.csv'));need(len(matrix)==128 and len({r['Unit_ID'] for r in matrix})==128 and {r['Unit_ID'] for r in matrix}=={r['Unit_ID'] for r in status},'Base128 matrix/status identity coverage differs');need(schema['Counts']=={k:v for k,v in self.s8['Counts'].items() if v},'S8 status counts differ from verified completion receipt');schema.update(Source=self.roles['S8:S8_Unit_Status.csv'],Verified_S8_Review_ZIP=self.s8['Review_ZIP']);self.roles['S12:S8_Status_Schema_Audit']=table(self.out/'S12_S8_Status_Schema_Audit.csv',[schema]);by={r['Unit_ID']:r for r in status};self.units=[]
  for u in matrix:
   uid=u['Unit_ID'];r=by[uid];need(r['Status'] in ['COMPLETE_NEW','COMPLETE_INHERITED'],'Unfinished base unit '+uid);p=json.loads(r['Completion']);done=self.jo(p,'UNIT_'+uid);need(done['Status']=='PASS' and done['Unit']['Unit_ID']==uid and done['Base_Binding']==self.base,'Completed base binding differs '+uid);need(all(str(done['Unit'][k])==str(u[k]) for k in ['Procedure_ID','Family_Code','Source_Domain','Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']),'Base role identity mismatch '+uid);self.roots['UNIT_'+uid]=p;self.units.append({'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Phase':'S8','Fit_Scope':u['Fit_Scope'],'Repetition':u['Repetition'],'Outer_Fold':u['Outer_Fold'],'Status':r['Status'],'Evidence':p})
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   rr=[u for u in matrix if u['Procedure_ID']==proc];need(sum(r['Fit_Scope']=='FULL_SOURCE' for r in rr)==1 and {(int(r['Repetition']),int(r['Outer_Fold'])) for r in rr if r['Fit_Scope']=='OUTER_SOURCE_REFIT'}=={(r,f) for r in [1,2,3] for f in range(1,6)},'3x5/full-source coverage conflict '+proc)
  need({r['Unit_ID'] for r in self.units if r['Status']=='COMPLETE_INHERITED'}=={'CB01_FULL','LG01_FULL'},'Prototype double-count/reuse conflict');activation=rows(self.get(self.s10['Outputs']['Activation'],'S10_ACTIVATION'));manifest=rows(self.get(self.s10['Outputs']['Manifest'],'S10_MANIFEST'));need(len(manifest)==64 and {r['Unit_ID'] for r in manifest}=={r['Unit_ID'] for r in self.register if r['Phase']=='S10'},'Conditional matrix/frozen register64 roles differs');active=[r for r in manifest if r['Current_Activation_Status']=='TRIGGERED'];inactive=[r for r in manifest if r['Current_Activation_Status']=='NOT_TRIGGERED'];need(len(active)==16 and len(inactive)==48 and all(r['Fit_Scope']=='FULL_SOURCE' and r['Compensation'] in ['RAW_MONTHLY','TRANSDUCTIVE_PERCENTILE'] for r in active),'Conditional scope differs');need(all(self.s10['Families'][f]=={'G1':'NOT_TRIGGERED','G2':'NOT_TRIGGERED','G3':'TRIGGERED','Compensation':'TRIGGERED','Targets':'NOT_TRIGGERED'} for f in ['CB','LG']),'Recorded activation differs')
  observed=rows(self.get(self.s10['Outputs']['Observed_Execution_Manifest'],'S10_OBSERVED_MANIFEST'));self.conditional=[]
  for u in manifest:
   uid=u['Unit_ID'];entry={'Phase':'S10','Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Fit_Scope':u['Fit_Scope'],'Status':'NOT_ACTIVATED' if u['Current_Activation_Status']=='NOT_TRIGGERED' else 'UNRESOLVED','Activation':u['Current_Activation_Status']}
   if u['Current_Activation_Status']=='TRIGGERED':
    rr=[r for r in observed if r['Unit_ID']==uid];need(len(rr)==1,'Missing observed conditional unit '+uid);pp=[p for _,p in pins(rr[0]) if Path(p['Path']).name=='S10_Unit_Completion.json'];
    if not pp:
     for k,v in rr[0].items():
      if isinstance(v,str) and v.startswith('{'):
       try:pp.extend(p for _,p in pins(json.loads(v)) if Path(p['Path']).name=='S10_Unit_Completion.json')
       except json.JSONDecodeError:pass
    need(len({(p['Path'],p['SHA256']) for p in pp})==1,'Missing exact conditional completion binding '+uid);p=pp[0];d=self.jo(p,'CONDITIONAL_'+uid);need(d['Status']=='PASS' and d['Unit']['Unit_ID']==uid,'Conditional completion mismatch');self.roots['CONDITIONAL_'+uid]=p;panel=json.loads(gzip.decompress(read(d['Paired_Evaluation'])));self.roots.update({'CONDITIONAL_PANEL_'+uid+'_'+str(i):pp for i,(_,pp) in enumerate(pins(panel))});self.conditional.append(p);entry.update(Status='COMPLETE_NEW',Evidence=p)
   self.units.append(entry)
  selection=rows(self.get(self.s11['Outputs']['Supplementary_Nonlinear_S11_Branch_Selection.csv'],'S11_SELECTION'));scope=rows(self.get(self.s11['Outputs']['Supplementary_Nonlinear_S11_Audit_Scope.csv'],'S11_SCOPE'));need(len(selection)==4 and len(scope)==6 and {r['Procedure_ID'] for r in scope}=={'CB02','CB04','LG02','LG04','P02','P04'},'Observed S11 scope differs');need(all(r['Compensation']=='SOURCE_RANK' and r['Fit_Scope']=='FULL_SOURCE' for r in scope),'Unauthorized fairness branch');self.selection=selection;self.scope=scope;self.matrixpin=table(self.out/'S12_Consolidated_Experiment_Matrix.csv',self.units);self.roles['S10:Activation']=self.s10['Outputs']['Activation'];self.roles['S10:Compensation']=self.s10['Outputs']['Compensation_Results'];self.roles['S11:Fairness']=self.s11['Outputs']['Supplementary_Nonlinear_S11_Fairness_Results.csv'];self.roles['S11:Support']=self.s11['Outputs']['Supplementary_Nonlinear_S11_Subgroup_Support.csv'];return {'S8_Status_Schema_Audit':self.roles['S12:S8_Status_Schema_Audit'],'Matrix':self.matrixpin,'Base_Outer':120,'Base_Full':8,'Reused_Prototypes':2,'New_Compensation_Full':16,'Inactive_Target_Joint_Roles':48,'Fairness':scope}
 def prepare(self):
  self.stage('S12_AUTHORITY',self.authority);self.stage('S12_REQUIREMENTS',self.requirements);self.stage('S12_COVERAGE',self.coverage)
  for label,names in {'S9':['Supplementary_Model_Family_Comparison.csv','S9_Full_Source_Headlines.csv','S9_Per_Unit_Metrics.csv','S9_Refit_Mean_and_Descriptive_Variation.csv','S9_Transfer_Degradation.csv','S9_Strict_Expanded_Contrasts.csv','S9_External_Confusion_Matrices.csv','S9_Calibration_Comparisons.csv','Supplementary_Nonlinear_S9_Confidence_Intervals.csv','S9_Unavailable_Intervals.csv','S9_Metric_Reconstruction.csv','S9_Comparison_Source_Bindings.csv','S9_Comparison_State_Binding.json','S9_Private_Evidence_References.json','Bootstrap_Completion.json','Bootstrap_Configuration.json','S9_Estimand_Register.json'],'S10':['S10_Bootstrap_Completion.json'],'S11':['S11_Bootstrap_Completion.json','S11_Metric_Reconstruction.json','S11_Prepared_Audit.json','S11_HR_Supplementary_Counts_Only.csv','S11_Invalid_Draw_Reasons.csv']}.items():
   for name in names:self.member(label,name)
  self.roles.update({'S11:'+Path(p['Path']).name:p for k,p in self.s11['Outputs'].items() if isinstance(p,dict) and p.get('Path','').endswith('.csv') and k not in ['Artifact_Inventory','Progress_Successor']});self.roles.update({'S10:'+Path(p['Path']).name:p for k,p in self.s10['Outputs'].items() if k in ['Activation','Manifest','Observed_Execution_Manifest','Compensation_Results','Target_Results','Confidence_Intervals','Actual_Workload']})
  self.roots.update(self.roles);self.roots.update(self.refs);table(self.out/'S12_Finalization_Change_Log.csv',[{'Recorded_UTC':self.started['UTC'],'Change':'Versioned supplementary verification, reports, notebook snapshot and packages','Predecessor':self.cfg['S11_Completion'],'Scientific_Deviation_Introduced':False,'Primary_LR_Records_Changed':False,'New_Model_Fits':0,'Completed_Bootstrap_Calculations_Repeated':False,'Historical_Recovery_And_Limitations':'Retained through exact original evidence bindings'}]);save(self.out/'S12_Prepared_State.json',{'Analysis_Label':LABEL,'Configuration':self.config,'Roots':self.roots,'Roles':self.roles,'Matrix':self.matrixpin,'Selection':self.selection,'Scope':self.scope,'S11':self.s11,'S10':self.s10,'S9':self.s9,'S8':self.s8,'Base':self.base,'Spec':self.spec,'Verification_Plan':self.verplan,'Frozen_Plan_Clauses':self.notebookclauses,'Conditional_Completions':self.conditional});return {'Prepared':True,'Next':'Verify dependency closure; no fitting or bootstrap calculation'}
 def state(self):
  s=obj(pin(self.out/'S12_Prepared_State.json'));need(s['Configuration']==self.config,'Prepared S12 identity changed');self.s=s;self.roles=s['Roles'];self.roots=s['Roots'];self.s11=s['S11'];self.s10=s['S10'];self.s9=s['S9'];self.s8=s['S8'];self.spec=s['Spec'];self.base=s['Base'];return s
