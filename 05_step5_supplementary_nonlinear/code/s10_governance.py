"""S10 authority and current activation. No predictive fitting in this module."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import Counter,defaultdict
import csv,io,json,hashlib,gzip,os,uuid,zipfile,ast,sys,importlib.util,math,traceback
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
CHECKS=['S10_AUTHORITY','S10_TRIGGER_ASSESSMENT','S10_ACTIVATED_MATRIX','S10_ENVIRONMENT','S10_COMPATIBILITY','S10_EXECUTION','S10_EVALUATION','S10_UNCERTAINTY','S10_PRESERVATION','S10_PACKAGES']
def need(ok,msg):
 if not ok:raise ValueError(msg)
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(o):return sha(jb(o))
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 need(Path(p['Path']).is_file(),'Missing exact pinned file: '+p['Path']);b=Path(p['Path']).read_bytes();need(sha(b)==p['SHA256'],'SHA256 mismatch: '+p['Path']);return b
def obj(p):return json.loads(read(p))
def immutable(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing immutable file differs: '+str(p));return pin(p)
 t=p.with_name('.pending_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary readback failed');os.replace(t,p);return pin(p)
def save(p,o):return immutable(p,jb(o))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rr):
 rr=list(rr);fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
def table(p,rr):return immutable(p,cb([{'Analysis_Label':LABEL,**r} for r in rr]))
def load(p,name):
 s=importlib.util.spec_from_file_location(name,str(p));m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
def safe(n):return bool(n) and '\\' not in n and ':' not in n and not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts

def trigger_assess(metrics):
 assessments=[];states={}
 def difference(a,b):return a-b if a is not None and b is not None and math.isfinite(a) and math.isfinite(b) else None
 def absolute(a):return abs(a) if a is not None else None
 for family in ['CB','LG']:
  g1=[];g2=[];g3=[]
  for suffix in ['01','02','03','04']:
   proc=family+suffix;lr='P'+suffix;a=metrics[proc];b=metrics[lr]
   for trigger,quantity,threshold in [('G1',difference(a['CALIBRATED']['AP'],b['CALIBRATED']['AP']),.02),('G3',absolute(difference(difference(a['RAW']['Brier'],a['CALIBRATED']['Brier']),difference(b['RAW']['Brier'],b['CALIBRATED']['Brier']))),.01)]:
    valid=quantity is not None and math.isfinite(quantity);status='TRIGGERED' if valid and quantity>=threshold else 'NOT_TRIGGERED' if valid else 'UNASSESSABLE';(g1 if trigger=='G1' else g3).append(status);assessments.append({'Family':family,'Trigger_ID':trigger,'Parent_Procedure_IDs':[proc,lr],'Direction':'IBM -> HR' if suffix in ['01','02'] else 'HR -> IBM','Configuration':'STRICT' if suffix in ['01','03'] else 'EXPANDED','Comparison_Quantity':quantity,'Registered_Threshold':threshold,'Comparison_Operator':'>=','Triggered_Status':status,'Reason':'Unrounded matched full-source saved metrics; inclusive boundary; no epsilon or CI requirement','Probability_Stream':'CALIBRATED' if trigger=='G1' else 'RAW and CALIBRATED'})
  for strict,expanded in [('01','02'),('03','04')]:
   a=difference(metrics[family+expanded]['CALIBRATED']['AP'],metrics[family+strict]['CALIBRATED']['AP']);b=difference(metrics['P'+expanded]['CALIBRATED']['AP'],metrics['P'+strict]['CALIBRATED']['AP']);valid=a is not None and b is not None and math.isfinite(a) and math.isfinite(b);hit=valid and a*b<0 and abs(a)>=.01 and abs(b)>=.01;status='TRIGGERED' if hit else 'NOT_TRIGGERED' if valid else 'UNASSESSABLE';g2.append(status);assessments.append({'Family':family,'Trigger_ID':'G2','Parent_Procedure_IDs':[family+strict,family+expanded,'P'+strict,'P'+expanded],'Direction':'IBM -> HR' if strict=='01' else 'HR -> IBM','Configuration':'EXPANDED_MINUS_STRICT','Comparison_Quantity':a,'LR_Expanded_Minus_Strict':b,'Registered_Threshold':.01,'Comparison_Operator':'opposite signs AND abs(each)>=0.01','Triggered_Status':status,'Reason':'Frozen Expanded-minus-Strict orientation; four full-source parents only; no epsilon or CI requirement','Probability_Stream':'CALIBRATED'})
  def aggregate(ss):return 'TRIGGERED' if 'TRIGGERED' in ss else 'UNASSESSABLE' if 'UNASSESSABLE' in ss else 'NOT_TRIGGERED'
  states[family]={'G1':aggregate(g1),'G2':aggregate(g2),'G3':aggregate(g3),'Compensation':aggregate(g1+g2+g3),'Targets':aggregate(g1+g2)}
 return assessments,states

def verify_primary_lr_report(owner,report):
 required=['P9_AUTHORITY', 'P9_PARENTS_MATRIX', 'P9_COMPATIBILITY', 'P9_EXECUTION', 'P9_FIT_ISOLATION', 'P9_PREDICTIONS_METRICS', 'P9_UNCERTAINTY', 'P9_C5', 'P9_PRESENTATION', 'P9_PRESERVATION', 'P9_OUTPUT_READBACK']
 separate=['PHASE10_TARGET_AB_EXTENSION', 'BROADER_FAIRNESS_AND_BLIND_FITS', 'ABLATIONS_OTHER_FAMILIES_REPEATS', 'FINAL_VERIFICATION']
 need(report and len({r.get('Check_ID') for r in report})==len(report),'Missing/duplicate primary LR verification identities')
 ids={r.get('Check_ID') for r in report};need(ids==set(required)|set(separate),'Unexpected/missing primary LR report roles: missing='+str(sorted((set(required)|set(separate))-ids))+' extra='+str(sorted(ids-(set(required)|set(separate)))))
 audit=[]
 for row in report:
  cid=row['Check_ID'];r=dict(row)
  if cid in required:
   need(row['Domain']=='PHASE9_COMPENSATION' and row['Status']=='PASS' and not row['Failure_Reason'],'Mandatory primary LR check failed: '+cid+' status='+row['Status']+' reason='+row['Failure_Reason'])
   need(row['Evidence_File'] and len(row['Evidence_SHA256'])==64,'Missing supporting evidence pin for '+cid)
   ep={'Path':row['Evidence_File'],'SHA256':row['Evidence_SHA256']};e=owner.jget(ep,'PRIMARY_LR_CHECK_'+cid)
   need(e.get('Check_ID')==cid and e.get('Status')=='PASS','Supporting primary LR evidence identity/status differs '+cid)
   need(e.get('Observed')==json.loads(row['Observed']),'Supporting primary LR observed results differ '+cid)
   r.update(Required_For_Phase9_Completion=True,Reuse_Classification='VERIFIED_COMPLETED_PHASE9_CHECK',Supporting_Evidence_Verified=True)
  else:
   need(row['Domain']=='LATER_SEPARATE' and row['Status']=='NOT_RUN' and row['Failure_Reason']=='Excluded from Phase9 completion' and not row['Evidence_File'] and not row['Evidence_SHA256'],'Unexpected historical separate-scope record '+cid)
   r.update(Required_For_Phase9_Completion=False,Reuse_Classification='HISTORICAL_LATER_SCOPE_NOT_RUN_AT_PHASE9',Supporting_Evidence_Verified='NOT_APPLICABLE; no PASS claimed')
  r['Original_Record_Changed']=False;audit.append(r)
 return audit

class Context:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.id=cfg['Run_ID'];need(self.id.startswith('S10_') and '/' not in self.id and '\\' not in self.id,'Unsafe S10 run');self.out=self.root/'09_verification'/self.id;self.result=self.root/'07_conditional_sensitivities'/self.id;self.report=self.root/'10_reports'/self.id;self.refs={};self.cache={}
  for p in [self.out,self.result,self.report]:p.mkdir(parents=True,exist_ok=True)
  self.config=immutable(self.out/'S10_Configuration.json',jb(cfg));start=self.out/'Run_Started.json'
  self.started=obj(pin(start)) if start.exists() else {'Analysis_Label':LABEL,'Run_ID':self.id,'Recorded_UTC':datetime.now(timezone.utc).isoformat(),'Configuration':self.config,'New_Model_Fits':0}
  save(start,self.started)
 def get(self,p,role):
  key=(p['Path'],p['SHA256'])
  if key not in self.cache:self.cache[key]=read(p)
  self.refs[role+'|'+sha(p['Path'].encode())[:16]]=p;return self.cache[key]
 def jget(self,p,role):return json.loads(self.get(p,role))
 def mark(self,cid,status,observed,reason=''):
  r={'Analysis_Label':LABEL,'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Configuration':self.config,'Code':self.cfg['Code']};key=digest(r);p=save(self.out/'checks'/cid/(key+'.json'),r);pointer=self.out/'Current_Checks.json';current=json.loads(pointer.read_bytes()) if pointer.exists() else {};current[cid]=p;temporary=pointer.with_name('.checks_'+uuid.uuid4().hex);temporary.write_bytes(jb(current));os.replace(temporary,pointer);print(cid,status,reason,flush=True);return p
 def check(self,cid,fn):
  try:return self.mark(cid,'PASS',fn())
  except Exception as e:self.mark(cid,'FAIL',{'Traceback':traceback.format_exc()},str(e));raise
 def member(self,name):
  hits=[r for r in self.s9inventory if PurePosixPath(r['Member_Path']).name==name];need(len(hits)==1,'Missing/ambiguous registered S9 artifact '+name);r=hits[0];return {'Path':r['Path'],'SHA256':r['SHA256'],'Bytes':int(r['Bytes'])}
 def verify_pin_tree(self,value,role):
  if isinstance(value,dict):
   if isinstance(value.get('Path'),str) and isinstance(value.get('SHA256'),str):self.get(value,role)
   else:
    for key,item in value.items():self.verify_pin_tree(item,role+'/'+str(key))
  elif isinstance(value,list):
   for index,item in enumerate(value):self.verify_pin_tree(item,role+'/'+str(index))
 def authority(self):
  s=self.jget(self.cfg['S9_Completion'],'S9_COMPLETION');need(s['S9_Complete'] is True and not s['Blockers'] and len(s['Mandatory_Checks'])==9 and all(r['Status']=='PASS' for r in s['Mandatory_Checks']),'S9 is incomplete')
  for r in s['Mandatory_Checks']:need(self.jget({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},r['Check_ID'])['Status']=='PASS','S9 supporting check failed')
  delivery=self.jget(self.cfg['S9_Delivery'],'S9_DELIVERY');need(delivery['S9_Complete'] is True and all(delivery['Completion_Receipt'][k]==self.cfg['S9_Completion'][k] for k in ['Path','SHA256']) and delivery['Archive_Readback']=='PASS','S9 delivery lineage mismatch')
  self.s9=s;self.s9inventory=rows(self.get(s['Outputs']['Artifact_Inventory'],'S9_INVENTORY'));self.get(s['Outputs']['Comparison_CSV'],'S9_COMPARISON');need(self.member('Supplementary_Model_Family_Comparison.csv')['SHA256']==s['Outputs']['Comparison_CSV']['SHA256'],'S9 comparison inventory differs')
  self.s9sources={r['Logical_Role']:{'Path':r['Path'],'SHA256':r['SHA256']} for r in rows(self.get(self.member('S9_Exact_Source_Artifact_References.csv'),'S9_SOURCE_BINDINGS'))} if any(PurePosixPath(r['Member_Path']).name=='S9_Exact_Source_Artifact_References.csv' for r in self.s9inventory) else {}
  self.s8=self.jget(s['S8_Completion'],'S8_COMPLETION');need(self.s8['S8_Complete'] is True and not self.s8['Blockers'] and all(c['Status']=='PASS' for c in self.s8['Mandatory_Checks']),'S8 not complete');self.binding=self.s8['Original_S8_Binding'];self.spec=self.jget(self.binding['Spec'],'FROZEN_S5_SPEC');self.verify_pin_tree(self.spec['Frozen_Plan_Composite'],'FROZEN_PLAN_COMPOSITE');need(self.spec['Frozen_Plan_Composite']==self.binding['Plan'],'Frozen plan binding mismatch');self.get(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'FROZEN_PLAN')
  self.s8cfg=self.jget(self.binding['Configuration'],'S8_EXECUTION_CONFIGURATION');self.s6=self.jget(self.binding['S6'],'S6_RELEASE');need(self.s6['S6_Complete'] and self.s6['Pretraining_Release']=='PASS' and not self.s6['Blockers'],'S6 release not valid');self.freeze=self.jget(self.jget(self.s6['Frozen_S5_Receipt'],'S5_DELIVERY')['Issued_Freeze'],'S5_FREEZE')
  self.regs={k:rows(self.get(p,'FROZEN_REGISTER_'+k)) for k,p in self.spec['Register_Successors'].items()};self.experiment=self.regs['Supplementary_Nonlinear_Experiment_Register_v1.csv'];self.conditional=[r for r in self.experiment if r['Phase']=='S10'];need(len(self.conditional)==64 and sum(r['Execution_Kind']=='FIT' for r in self.conditional)==40 and sum(r['Execution_Kind']=='EVALUATE_REUSE' for r in self.conditional)==24,'Conditional scope limits differ')
  self.roles={r['Logical_Role']:{'Path':r['Resolved_Current_Path'],'SHA256':r['Observed_SHA256']} for r in rows(self.get(self.freeze['Consumed_Evidence']['S3_REPORT_Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv'],'S3_BOUND_ROLES')) if r['Status']=='PASS'}
  self.p4=self.jget(self.roles['P4_BINDING'],'RELEASED_COMPENSATION_BINDING');need(self.p4.get('Status')=='RELEASED_PHASE4_REPAIR' and self.p4.get('Implementation_Class')=='DomainAwarePreparedFeatures' and self.p4.get('Reference_Map_Mode')=='REGISTERED_COMPLETE_DOMAIN' and self.p4.get('No_Predictive_Fits') is True and self.p4.get('Frozen_Plan_SHA256')=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7' and {d:v.get('N') for d,v in (self.p4.get('Registered_References') or {}).items()}=={'IBM':1470,'HR':311},'Released Phase4 binding contract differs: '+json.dumps({k:self.p4.get(k) for k in ['Status','Implementation_Class','Reference_Map_Mode','No_Predictive_Fits','Frozen_Plan_SHA256','Training_Release']}));self.get(self.p4['Implementation'],'RELEASED_COMPENSATION_CODE')
  self.policy=self.jget(self.spec['Tested_S4_Implementation']['Policy'],'FAMILY_POLICY');self.inputs=self.binding['Inputs'];self.targets=rows(self.get(self.inputs['TARGET_REGISTER'],'TARGET_REGISTER'));self.catalogs={k:rows(self.get(p,'CATALOG_'+k)) for k,p in self.spec['Catalogs'].items()}
  import xml.etree.ElementTree as ET
  with zipfile.ZipFile(io.BytesIO(self.get(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'FROZEN_PLAN'))) as z:
   root=ET.fromstring(z.read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};self.paragraphs=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in root.findall('.//w:p',ns)]
  required=['Any parent has AP_family − AP_LR ≥0.02.','Any parent has |G_family−G_LR|≥0.01; G=Brier_raw−Brier_calibrated.']
  need(all(t in self.paragraphs for t in required),'Frozen trigger formulas differ from requested rules')
  need(any('D=AP_Expanded−AP_Strict' in t and '|D_family|≥0.01' in t for t in self.paragraphs),'Frozen G2 orientation/boundaries differ');need(any('triggered family activates all registered directions/configurations' in t.lower() for t in self.paragraphs),'Family closure rule missing');need(any('Use unrounded saved estimates' in t for t in self.paragraphs),'Unrounded comparison rule missing')
  need(any('status is INDETERMINATE' in t for t in self.paragraphs),'Indeterminate-state rule missing');self.allquant=rows(self.get(self.member('S9_S10_All_Required_Quantities.csv'),'S9_ALL_TRIGGER_INPUTS'));self.quant=rows(self.get(self.member('S9_S10_Trigger_Input_Quantities.csv'),'S9_TRIGGER_INPUTS'));self.get(self.member('S9_S10_Scope_Allocation.json'),'S9_S10_SCOPE')
  # Index sealed S8 unit completions directly from its verified review archive.
  zbytes=self.get(self.s8['Review_ZIP'],'S8_REVIEW_ZIP')
  with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
   self.parent_status={r['Unit_ID']:json.loads(r['Completion']) for r in rows(z.read('S8_Unit_Status.csv'))};h=json.loads(z.read('S8_Payload_SHA256.json'));need(all(sha(z.read(r['Member_Path']))==r['SHA256'] for r in h['Members']),'S8 archived payload identity mismatch')
  self.parentreceipts={};self.parents={}
  for family in ['CB','LG']:
   for suffix in ['01','02','03','04']:
    uid=family+suffix+'_FULL';r=self.jget(self.parent_status[uid],'PARENT_UNIT_'+uid);need(r['Status']=='PASS','Parent completion not PASS');r=self.jget(r['Source_Receipt'],'INHERITED_PARENT_'+uid) if r['Origin']=='INHERITED_S7_VERIFIED' else r;fit=self.jget(r['Fitting_Receipt'],'PARENT_FITTING_'+uid);selection=self.jget(fit['Selection'],'PARENT_PARAMETERS_'+uid);self.parentreceipts[uid]=r;self.parents[uid]={'Completion':self.parent_status[uid],'Fitting':r['Fitting_Receipt'],'Fit':fit,'Selection':fit['Selection'],'Selected':selection['Selected'],'Unit':r['Unit']}
  self.lrrows=rows(self.get(self.cfg['Primary_LR_Compensation_Results'],'PRIMARY_LR_SENSITIVITY_RESULTS'));lrreport=rows(self.get(self.cfg['Primary_LR_Verification'],'PRIMARY_LR_VERIFICATION'));self.lr_scope_audit=verify_primary_lr_report(self,lrreport);self.lr_scope_audit_pin=table(self.result/'S10_Primary_LR_Verification_Scope_Audit.csv',self.lr_scope_audit);self.get(self.roles['STEP5_COMPLETION'],'PRIMARY_STEP5_COMPLETION')
  for k,p in self.cfg['Code'].items():self.get(p,'S10_CODE_'+k)
  return {'S9_Complete':True,'S9_Comparison':s['Outputs']['Comparison_CSV'],'Frozen_Conditional_Roles':64,'Fitting_Maximum':40,'Reuse_Maximum':24,'Primary_LR_Mandatory_Checks_Verified':11,'Historical_Later_Scope_Rows':4,'Primary_LR_Scope_Audit':self.lr_scope_audit_pin,'S11':'NOT RUN'}
 def assess(self):
  comp=rows(self.get(self.s9['Outputs']['Comparison_CSV'],'S9_COMPARISON'));full=[r for r in comp if r['Summary_Grain']=='SINGLE_FULL_SOURCE' and r['Population']=='EXTERNAL'];metrics={};proof=[]
  for proc in [f+s for f in ['CB','LG'] for s in ['01','02','03','04']]:
   metrics[proc]={};lr='P'+proc[-2:];metrics.setdefault(lr,{})
   for stream in ['RAW','CALIBRATED']:
    metrics[proc][stream]={};metrics[lr].setdefault(stream,{})
    for metric in ['AP','Brier']:
     rr=[r for r in full if r['Procedure_ID']==proc and r['Probability_Stream']==stream and r['Metric']==metric];need(len(rr)==1,'Missing/ambiguous full-source metric '+proc+'/'+stream+'/'+metric);r=rr[0];need(r['LR_Procedure_ID']==lr and r['Fit_Scope']=='FULL_SOURCE' and r['Compensation']=='SOURCE_RANK' and r['Fairness_Branch']=='AWARE','Trigger parent role mismatch');a=float(r['Nonlinear_Estimate']);b=float(r['LR_Estimate']);need(math.isfinite(a) and math.isfinite(b),'Unassessable required trigger metric '+proc);metrics[proc][stream][metric]=a;need(metric not in metrics[lr][stream] or metrics[lr][stream][metric]==b,'Competing matched LR values');metrics[lr][stream][metric]=b;proof.append({'Procedure':proc,'LR':lr,'Stream':stream,'Metric':metric,'NL':a,'LR_Value':b,'Eligible_N':r['Unique_Employee_N'],'Source':self.s9['Outputs']['Comparison_CSV']})
  for proc in [f+s for f in ['CB','LG'] for s in ['01','02','03','04']]:
   r=next(r for r in self.quant if r['Procedure_ID']==proc);a=metrics[proc];b=metrics['P'+proc[-2:]];need(float(r['Delta_AP'])==a['CALIBRATED']['AP']-b['CALIBRATED']['AP'],'S9 G1 quantity reconstruction differs');benefit=a['RAW']['Brier']-a['CALIBRATED']['Brier'];lrbenefit=b['RAW']['Brier']-b['CALIBRATED']['Brier'];need(float(r['NL_Calibration_Brier_Benefit'])==benefit and float(r['LR_Calibration_Brier_Benefit'])==lrbenefit and float(r['Calibration_Brier_Benefit_Difference'])==benefit-lrbenefit,'S9 G3 reconstruction differs')
  for r in self.allquant:
   if r.get('Family'):
    f=r['Family'];a=r['Expanded_Procedure'];b=r['Strict_Procedure'];need(float(r['Delta_AP_Expanded_minus_Strict'])==metrics[a]['CALIBRATED']['AP']-metrics[b]['CALIBRATED']['AP'],'S9 G2 quantity reconstruction differs')
  self.assessments,self.states=trigger_assess(metrics);self.metrics=metrics;self.activation=[];self.manifest=[]
  for r in self.conditional:
   f=r['Family_Code'];rule=r['Activation_Rule'];st=self.states[f]
   if rule==f+': G1 OR G2 OR G3':state=st['Compensation']
   elif rule==f+': G1 OR G2':state=st['Targets']
   elif rule==f+': COMPENSATION_ACTIVE AND TARGET_ACTIVE':state='NOT_TRIGGERED' if 'NOT_TRIGGERED' in [st['Compensation'],st['Targets']] else 'UNASSESSABLE' if 'UNASSESSABLE' in [st['Compensation'],st['Targets']] else 'TRIGGERED'
   else:raise ValueError('Unregistered conditional rule syntax '+rule)
   row={**r,'Historical_Frozen_Activation_Status':r['Activation_Status'],'Current_Activation_Status':state,'Current_Execution_Status':'NOT_STARTED' if state=='TRIGGERED' else 'NOT_ACTIVATED' if state=='NOT_TRIGGERED' else 'BLOCKED_UNASSESSABLE','Assessment_Time_UTC':self.started['Recorded_UTC'],'Activation_Evidence':str(self.result/'Supplementary_Nonlinear_S10_Activation_Register.csv'),'Source_Memberships':'EXACT_MATCHED_PARENT' if r['Compensation']!='SOURCE_RANK' else 'DEFERRED_IF_INACTIVE','New_Search':r['Tuning_Rule']=='SOURCE_ONLY_INNER_AP','Representation_Fit_Required':r['Execution_Kind']=='FIT'};self.manifest.append(row)
  for r in self.assessments:
   f=r['Family'];active=[x['Unit_ID'] for x in self.manifest if x['Family_Code']==f and x['Current_Activation_Status']=='TRIGGERED'];inactive=[x['Unit_ID'] for x in self.manifest if x['Family_Code']==f and x['Current_Activation_Status']=='NOT_TRIGGERED'];self.activation.append({**r,'Activated_Role_IDs':active,'Not_Activated_Role_IDs':inactive,'Assessment_Time_UTC':self.started['Recorded_UTC'],'Supporting_Result_Paths':[self.s9['Outputs']['Comparison_CSV']['Path'],self.member('S9_S10_Trigger_Input_Quantities.csv')['Path']],'Supporting_Result_SHA256':[self.s9['Outputs']['Comparison_CSV']['SHA256'],self.member('S9_S10_Trigger_Input_Quantities.csv')['SHA256']],'Decision_Authority':'Application of researcher-accepted prospective protocol; no new approval invented'})
  self.assesspin=table(self.result/'Supplementary_Nonlinear_S10_Trigger_Assessment.csv',self.assessments);self.activationpin=table(self.result/'Supplementary_Nonlinear_S10_Activation_Register.csv',self.activation);self.manifestpin=table(self.result/'Supplementary_Nonlinear_S10_Execution_Manifest.csv',self.manifest);table(self.result/'S10_Trigger_Quantity_Reconstruction.csv',proof);save(self.out/'S10_Family_Activation.json',{'Analysis_Label':LABEL,'Families':self.states,'Frozen_Indeterminate_Status':'INDETERMINATE','Current_Equivalent_Status':'UNASSESSABLE','No_New_Fits':True});save(self.out/'S10_Assessment_Binding.json',{'Activation':self.activationpin,'Manifest':self.manifestpin,'Assessment':self.assesspin,'Configuration':self.config,'Source_S9':self.cfg['S9_Completion'],'Source_S5':self.binding['Spec']})
  # This exact pinned S9 release activates compensation only. A changed scope is a genuine conflict.
  active=[r for r in self.manifest if r['Current_Activation_Status']=='TRIGGERED'];need(len(active)==16 and all(r['Tuning_Rule']=='REUSE_PARENT_PARAMETERS_NO_SEARCH' and r['Execution_Kind']=='FIT' and r['Source_Target'] in ['IBM','HR_PRIMARY'] for r in active),'Pinned S9 scope differs from verified compensation-only closure; stop before fitting');need(all(s['Targets']=='NOT_TRIGGERED' for s in self.states.values()),'Unexpected target activation; report frozen evidence conflict before execution');self.active={r['Unit_ID']:r for r in active}
  for r in active:need(r['Parent_Procedure_ID']+'_FULL' in self.parents and r['Fit_Scope']=='FULL_SOURCE' and r['Candidate_Count']=='0','Unbound activated parent/fit kind')
  for f in ['CB','LG']:print(f,json.dumps(self.states[f]),flush=True)
  print('Activated new full-source fits:',len(active),'Inactive roles:',64-len(active),'Reuse evaluations:0; target memberships not generated.',flush=True)
  return {'Activation':self.activationpin,'Manifest':self.manifestpin,'Families':self.states,'Activated_Fits':16,'Inactive':48,'Reuse_Evaluations':0,'S11':'NOT RUN'}
 def restore(self):self.authority();self.assess();return self
