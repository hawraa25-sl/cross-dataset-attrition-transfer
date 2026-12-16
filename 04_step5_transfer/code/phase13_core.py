"""Phase13 authority, isolated repeat launch and evidence-linked final gate. No fit at import."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json,hashlib,csv,io,os,sys,uuid,zipfile,traceback,platform,subprocess,importlib.metadata as metadata,xml.etree.ElementTree as ET,html,gzip

def need(ok,why):
 if not ok:raise ValueError(why)
def hb(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def digest(o):return hb(jb(o))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rs):
 rs=list(rs);fields=list(dict.fromkeys(k for r in rs for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rs);return s.getvalue().encode('utf-8-sig')
def ref(p):return {'Path':str(p),'SHA256':sha(p)}
def immutable(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing evidence differs: '+str(p))
 else:
  with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 return ref(p)
def environment(pin):
 from sklearn import get_config
 actual={'Python':sys.version,'Platform':platform.platform(),'Packages':{k:metadata.version(k) for k in pin['Pinned_Packages']},'Sklearn_Config':get_config()}
 drift={k:{'Expected':a,'Observed':b} for k,a,b in [('Python',pin['Python'].split()[0],sys.version.split()[0]),('Platform',pin['Platform'],actual['Platform']),('Packages',pin['Pinned_Packages'],actual['Packages']),('Sklearn_Config',pin['Sklearn_Config'],actual['Sklearn_Config'])] if a!=b}
 return actual,drift

CHECKS={
 'P13_AUTHORITY':'Frozen v5, researcher decisions, Phase1-12 evidence, published reporting correction and mandatory scope',
 'P13_ENVIRONMENT':'Actual environment matches D0 pinned environment before either repeat',
 'P13_RPT_P01':'Independent full IBM-to-HR Primary Strict repeat and original-procedure comparison',
 'P13_RPT_P03':'Independent full HR Primary-to-IBM Strict repeat and original-procedure comparison',
 'P13_EXPERIMENT_COVERAGE':'All frozen principal, nested, sensitivity, robustness, reuse and repeat roles accounted for',
 'P13_METRIC_READBACK':'Independent reconstruction from saved predictions; exact employee/target/threshold alignment',
 'P13_UNCERTAINTY_FAIRNESS':'Verified conditional uncertainty, matched comparisons, support suppression and 74 unavailable intervals',
 'P13_LINEAGE_PRESERVATION':'Required fit, input, code, environment, membership, state and original evidence identities',
 'P13_REPORTS_REGISTERS':'Required artifact crosswalk, readable completion report and observed governance successors',
 'P13_MANUSCRIPT':'Exact updated IEEE manuscript with evidence-linked Step5 result provenance',
 'P13_EXECUTED_NOTEBOOK':'Exact executed notebook snapshot, saved Phase13 outputs and source/code provenance',
 'P13_PACKAGES':'Required submission and compact review ZIPs verified with member hashes and noncircular seals'}

class Phase13:
 def __init__(self,project,spec,code,resume=''):
  self.project=Path(project);self.spec=spec;self.code=Path(code);self.sources={};self.outputs={};self.index={};self.checks={};self.relocation=None;self.repeats={};self.receipts=[]
  self.id=Path(resume).name if resume else 'P13_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
  self.out=Path(resume) if resume else self.project/'14_step5_verification'/self.id;self.report=self.project/'15_paper_update'/self.id;self.gov=self.project/'02_transfer_governance'/self.id;self.change=self.project/'16_change_log'/self.id
  for p in [self.out,self.report,self.gov,self.change]:p.mkdir(parents=True,exist_ok=True)
  identity=digest({'Specification':spec,'Code':{p.name:sha(p) for p in sorted(self.code.glob('*.py'))}})
  immutable(self.out/'Run_Started.json',jb({'Run_ID':self.id,'Identity':identity,'Scope':'PHASE13_ONLY','Repeats_After_Previous_Result_Inspection':True}))
  for p in sorted(self.code.iterdir()):
   if p.is_file() and p.suffix in ['.py','.json','.txt']:self.save('code/'+p.name,p.read_bytes())
  self.save('Phase13_Specification.json',jb(spec))
  previous=self.out/'Step5_Verification_Report.csv'
  if previous.is_file():
   original=previous.read_bytes();self.save('report_history/'+hb(original)+'.csv',original)
   for r in rows(original):
    if r.get('Evidence_File') and r.get('Evidence_SHA256'):
     blob=Path(r['Evidence_File']).read_bytes();need(hb(blob)==r['Evidence_SHA256'],'Prior Phase13 check record changed');v=json.loads(blob);need(v['Check_ID']==r['Check_ID'] and v['Status']==r['Status'],'Prior Phase13 report/check disagreement');self.checks[r['Check_ID']]={'Status':v['Status'],'Observed':v['Observed'],'Evidence':{'Path':r['Evidence_File'],'SHA256':r['Evidence_SHA256']}}
     if r['Check_ID'] in ['P13_RPT_P01','P13_RPT_P03'] and v['Status']=='PASS':self.repeats[r['Check_ID'].removeprefix('P13_')]=v['Observed']
  self.flush()
  print('Phase13 run:',self.out,'\nNo earlier notebook cells are required. No fit at setup.')
 def physical(self,path):
  if self.relocation:
   old,new=self.relocation
   if path==old or path.startswith(old+'/'):path=new+path[len(old):]
  return Path(path)
 def read(self,pin,role='EVIDENCE'):
  path=pin.get('Path',pin.get('Exact_Path'));expected=pin.get('SHA256',pin.get('Recorded_SHA256'));need(isinstance(path,str) and isinstance(expected,str) and len(expected)==64,'Missing path/hash for '+role)
  p=self.physical(path);need(p.is_file(),'Missing exact '+role+': '+str(p)+' expected SHA256='+expected)
  b=p.read_bytes();need(hb(b)==expected,'Hash mismatch '+role+': '+str(p));self.sources[str(p)]={'Recorded_Path':path,'Path':str(p),'SHA256':expected,'Role':role};return b
 def control(self,key):return self.read(self.spec['Pins'][key],key)
 def lookup(self,path):need(path in self.index,'No recorded hash for exact path '+path);return {'Path':path,'SHA256':self.index[path]}
 def save(self,name,b,folder=None):
  pin=immutable((folder or self.out)/name,b);self.outputs[pin['Path']]=pin['SHA256'];return pin
 def stage(self,key,fn,requires=()):
  missing=[k for k in requires if self.checks.get(k,{}).get('Status')!='PASS'];status='BLOCKED' if missing else 'FAIL'
  try:need(not missing,'Prerequisites not PASS: '+','.join(missing));observed=fn() or {};status='PASS'
  except Exception as exc:observed={'Failure_Reason':str(exc),'Traceback':traceback.format_exc()}
  evidence=self.save('checks/'+key+'_'+uuid.uuid4().hex[:8]+'.json',jb({'Check_ID':key,'Status':status,'Observed':observed,'At_UTC':datetime.now(timezone.utc).isoformat()}));self.checks[key]={'Status':status,'Observed':observed,'Evidence':evidence};self.flush();print(key,status,observed.get('Failure_Reason',''));return status
 def flush(self):
  data=[]
  for key,title in CHECKS.items():
   r=self.checks.get(key,{});data.append({'Check_ID':key,'Domain':'PHASE13_FINAL','Check':title,'Expected':'Observed mandatory evidence passes','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Status':r.get('Status','NOT_RUN'),'Evidence_File':r.get('Evidence',{}).get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_SHA256':r.get('Evidence',{}).get('SHA256',''),'Check_Scope':'PHASE13_ONLY'})
  # This run-specific rolling report is not a historical report.
  (self.out/'Step5_Verification_Report.csv').write_bytes(cb(data))
 def bind_inventory(self,pin):
  rs=rows(self.read(pin,'RECORDED_ARTIFACT_INVENTORY'))
  for r in rs:
   p=r.get('Exact_Path',r.get('Path'));h=r.get('SHA256')
   if p and h:need(p not in self.index or self.index[p]==h,'Conflicting inventory identity '+p);self.index[p]=h
 def authority(self):
  activation=json.loads(self.control('RELOCATION_ACTIVATION'));need(activation['Status']=='VERIFIED_RELOCATION' and activation['Scientific_Methods_Changed'] is False,'Phase5 relocation is not released');record=json.loads(self.read(activation['Relocation_Record']));cfg=json.loads(self.read({'Path':activation['Active_Config_Path'],'SHA256':activation['Active_Config_SHA256']}));need(record['Old_Path']==cfg['Old_Root'] and record['New_Path']==cfg['New_Root'],'Relocation mapping conflict');self.relocation=(cfg['Old_Root'],cfg['New_Root']);need(all(r['Status']=='PASS' for r in rows(self.read(activation['Verification_Report']))),'Relocation verification incomplete')
  plan=self.control('FROZEN_PLAN');need(hb(plan)=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7','Not frozen v5');freeze=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'));need(freeze['Selected_Plan_SHA256']==hb(plan) and commit['Status']=='VERIFIED_RESEARCHER_FREEZE' and commit['Receipt']['SHA256']==self.spec['Pins']['FREEZE_RECEIPT']['SHA256'],'Freeze chain conflict')
  doc=ET.fromstring(zipfile.ZipFile(io.BytesIO(plan)).read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};paragraphs=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in doc.findall('.//w:p',ns)]
  coverage=[]
  for r in self.spec['Requirement_Extracts']:
   need(paragraphs[r['Paragraph_Index']]==r['Exact_Text'],'Requirement extraction differs from frozen plan');coverage.append({'Requirement_ID':'V5_P'+str(r['Paragraph_Index']),'Exact_Frozen_Text':r['Exact_Text'],'Source_Path':self.spec['Pins']['FROZEN_PLAN']['Path'],'Source_SHA256':hb(plan),'Status':'EXTRACTED_NOT_COMPLETED','Acceptance':'Use final mandatory-check report and required-artifact crosswalk; text extraction is not PASS'})
  self.save('Phase13_Frozen_Requirement_Coverage.csv',cb(coverage))
  self.reused=[]
  for n in range(2,12):
   pin=self.spec['Pins']['P'+str(n)+'_REPORT'];rs=rows(self.read(pin,'PRIOR_PHASE_REPORT'));active=[r for r in rs if r.get('Domain') not in ['LATER_SEPARATE','DEFERRED']];need(active and all(r['Status']=='PASS' for r in active),'Required Phase'+str(n)+' checks not PASS')
   for r in active:
    p=r.get('Evidence_File');h=r.get('Evidence_SHA256')
    need(p and h,'Prior PASS lacks exact evidence: '+str(n)+' '+r['Check_ID']);self.read({'Path':p,'SHA256':h},'REUSED_PRIOR_CHECK');self.reused.append({'Phase':n,'Check_ID':r['Check_ID'],'Mode':'REUSED_HASH_VERIFIED_OBSERVED_EVIDENCE','Evidence_File':p,'Evidence_SHA256':h,'Status':'PASS'})
  for k in ['INPUT_MANIFEST','FEATURE_REGISTER','EXPERIMENT_REGISTER','SEED_REGISTER','TARGET_REGISTER','COMPENSATION_REGISTER','CHANGE_REGISTER','D0_MODEL_CONFIG','D0_ENVIRONMENT','P4_BINDING','P5_BINDING']:self.control(k)
  self.decision=json.loads(self.control('REPORTING_DECISION'));need(self.decision['Attributed_To']=='Hawraa Slaiman' and self.decision['Decision_Date']=='2026-11-12' and self.decision['Selected_Reporting']=='COUNTS_ONLY' and self.decision['Supervisor_Approval'] is None,'Current counts-only decision conflict')
  pub=json.loads(self.read(self.spec['Publication_Receipt'],'PUBLISHED_P12_RECEIPT'));need(pub['Publication_Status']=='PASS' and pub['Published_Review_ZIP']['SHA256']==self.spec['Expected_Published_ZIP_SHA256'],'Published correction identity differs');self.read(pub['Published_Review_ZIP'],'PUBLISHED_CORRECTED_REVIEW_ZIP');inv=rows(self.read(pub['Publication_Inventory'],'PUBLISHED_P12_PATH_CROSSWALK'));self.pub={r['Archive_Member']:{'Path':r['Published_Path'],'SHA256':r['Expected_SHA256']} for r in inv}
  for r in inv:need(r['Status']=='PASS' and r['Expected_SHA256']==r['Observed_SHA256'],'Publication crosswalk mismatch')
  for name in ['Step5_Domain_Shift_Transfer_Interpretation.csv','Phase12_Interpretation_Report.md','Step5_Phase12_Domain_Shift_Interpretation_Report.html','Phase12_Phase10_Comparison_Identity_Audit.csv']:self.read(self.pub['interpretation/'+name],'CURRENT_P12_REPORTING')
  p12rows=rows(self.read(self.pub['verification/Step5_Verification_Report.csv']));need(all(r['Status']=='PASS' for r in p12rows if r['Domain']!='DEFERRED'),'Current P12 reporting checks incomplete');summary=json.loads(self.read(self.pub['verification/Phase12_Review_Summary.json']));need(summary['Phase12_Complete'] and summary['Report_Label_Correction']['Current_Comparison_Identity_Status']=='PASS','Phase12 not complete');self.progress=rows(self.read(self.pub['interpretation/Step5_Phase_Progress_Register_v16_Phase12.csv']));need(len(self.progress)==13 and all(r['Status'].startswith('COMPLETE') for r in self.progress[:12]),'Progress evidence does not complete Phases1-12')
  for k in ['P6_ARTIFACT_INVENTORY','P7_INVENTORY','P8_INVENTORY','P9_INVENTORY','P10_INVENTORY','P11_INVENTORY']:self.bind_inventory(self.spec['Pins'][k])
  for name,pin in self.spec['Original_Code'].items():need(sha(self.code/name)==pin['SHA256'],'Archived executable source differs '+name);self.read(pin,'ORIGINAL_EXECUTION_CODE')
  self.roles=rows(self.control('EXPERIMENT_REGISTER'));self.byrole={r['Fit_ID']:r for r in self.roles};need(len(self.byrole)==len(self.roles),'Duplicate frozen role IDs');need({r['Fit_ID'] for r in self.roles if r['Scope']=='TECHNICAL_REPEAT'}=={'RPT_P01','RPT_P03'},'Repeat scope conflict')
  current=[r for r in self.spec['Archive_Catalog']['P11'] if r['Path'].endswith('/Step5_Experiment_Register_v14_Phase11_Observed.csv')];need(len(current)==1,'Missing exact reviewed Phase11 experiment successor');self.current_roles=rows(self.read(current[0],'CURRENT_OBSERVED_EXPERIMENT_REGISTER'));need({r['Fit_ID'] for r in self.current_roles}==set(self.byrole),'Current/frozen role identities differ')
  for r in self.current_roles:
   original=self.byrole[r['Fit_ID']]
   for k in ['Procedure_ID','Cohort','Feature_Configuration','Columns','Representation','Fixed_C_Parent','C_Rule','Scope','s','Alternative_Offset','Membership_Group']:
    need(r.get(k,'')==original.get(k,''),'Current/frozen scientific method conflict '+r['Fit_ID']+' '+k)
  self.save('Reused_Phase1_12_Check_Evidence.csv',cb(self.reused));self.save('Observed_Request_Conflict_Check.json',jb({'Status':'PASS','Mandatory_Repeats':['RPT_P01','RPT_P03'],'Numerical_Tolerances':{'atol':1e-10,'rtol':1e-8},'Threshold_And_Classes':'EXACT','Result_Inspection_Timing':'AFTER earlier results inspected; disclosed','Frozen_Required_Manuscript_And_Executed_Notebook':'Mandatory final completion gates; no substitution by report generation'}))
  return {'Frozen_Plan':self.spec['Pins']['FROZEN_PLAN'],'Researcher_Decision':self.spec['Pins']['REPORTING_DECISION'],'Published_P12':self.spec['Publication_Receipt'],'Reused_Checks':len(self.reused),'Requirements_Extracted':len(coverage),'No_Fitting':True}
 def check_environment(self):
  actual,drift=environment(json.loads(self.control('D0_ENVIRONMENT')));pin=self.save('Actual_Phase13_Environment.json',jb({'Actual':actual,'Drift':drift,'Threads':{'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}}));need(not drift,'Pinned environment mismatch; no installation/substitution performed: '+json.dumps(drift,default=str));return {'Environment':pin,'Drift':drift,'Worker_Recheck_Before_Fitting':True}
 def start_repeat(self,repeat):
  need(repeat in ['RPT_P01','RPT_P03'],'Only two registered repeats authorized');need(self.checks.get('P13_AUTHORITY',{}).get('Status')=='PASS' and self.checks.get('P13_ENVIRONMENT',{}).get('Status')=='PASS','Authority/environment must PASS before fitting')
  root=self.out/'independent_repeats'/repeat
  if (root/'Repeat_Completed.json').is_file():
   done=json.loads((root/'Repeat_Completed.json').read_bytes())
   for p,h in done['Output_Hashes'].items():need(sha(p)==h,'Completed repeat output changed '+p)
   print(repeat,'existing independent repeat recovered; no fit restarted');return
  need(not root.exists(),'Incomplete repeat attempt preserved at '+str(root)+'. No automatic restart or checkpoint reuse; inspect diagnostics and create a new Phase13 run for a fresh complete repeat.')
  root.mkdir(parents=True);config={'Repeat_ID':repeat,'Phase13_Run':self.id,'Root':str(root),'Spec':self.spec,'Relocation':self.relocation,'Code':str(self.code),'Parent_PID':os.getpid(),'Parent_Process_Token':uuid.uuid4().hex,'After_Previous_Result_Inspection':True,'Original_Checkpoints_Allowed':False,'Repeated_Procedure_Checkpoint_Reuse':False}
  configpin=immutable(root/'Repeat_Configuration.json',jb(config));codepins={p.name:ref(p) for p in self.code.glob('*.py')};immutable(root/'Pre_Fit_Code_And_Config_Seal.json',jb({'Code':codepins,'Configuration':configpin,'Prepared_UTC':datetime.now(timezone.utc).isoformat()}))
  env=os.environ.copy();env.update(OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1')
  command=[sys.executable,'-B',str(self.code/'phase13_worker.py'),str(root/'Repeat_Configuration.json')];log=root/'Worker_Console.log'
  with log.open('x',encoding='utf-8') as out:
   p=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,env=env)
   for line in p.stdout:print(line,end='',flush=True);out.write(line);out.flush()
   code=p.wait()
  need(code==0 and (root/'Repeat_Completed.json').is_file(),'Independent worker failed; preserved logs: '+str(log))
  done=json.loads((root/'Repeat_Completed.json').read_bytes());need(done['Process']['PID']!=os.getpid() and done['Process']['Parent_PID']==os.getpid(),'Repeat did not execute in fresh child process');print(repeat,'independent fitting complete; comparison is a separate check.')
