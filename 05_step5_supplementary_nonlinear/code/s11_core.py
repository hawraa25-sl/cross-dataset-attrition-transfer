"""S11 exact bindings and source-only selection. No predictive fitting imports."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import Counter,defaultdict
import json,csv,io,zipfile,hashlib,gzip,os,sys,uuid,ast,traceback,math,types
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
CHECKS=['S11_AUTHORITY','S11_ENVIRONMENT','S11_BRANCH_SELECTION','S11_AUDIT_SCOPE','S11_ALIGNMENT','S11_FIXTURES','S11_METRICS_SUPPORT','S11_PAIRED_COMPARISONS','S11_BOOTSTRAP','S11_PRESERVATION','S11_REPORTS','S11_PACKAGES']
def need(v,m):
 if not v:raise ValueError(m)
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(v):return sha(jb(v))
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 f=Path(p['Path']);need(f.is_file(),'Missing exact file: '+str(f));b=f.read_bytes();need(sha(b)==p['SHA256'],'SHA256 mismatch: '+str(f));return b
def obj(p):return json.loads(read(p))
def immutable(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing immutable artifact differs: '+str(p));return pin(p)
 t=p.with_name('.pending_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary write/readback failure');os.replace(t,p);return pin(p)
def save(p,v):return immutable(p,jb(v))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def table(p,rr):
 rr=[{'Analysis_Label':LABEL,**r} for r in rr];fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False) if isinstance(v,(list,dict,tuple)) else v for k,v in r.items()})
 return immutable(p,s.getvalue().encode('utf-8-sig'))
def safe(n):return bool(n) and ':' not in n and '\\' not in n and not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
def samepin(a,b):return all(a[k]==b[k] for k in ['Path','SHA256'])
def binary(v):need(str(v) in ['0','1','0.0','1.0'],'Invalid binary outcome '+str(v));return int(float(v))
def finite(v,name):v=float(v);need(math.isfinite(v),'Undefined/nonfinite '+name);return v

def choose(strict,expanded,tol=1e-12):
 need(len(strict)==len(expanded)==15 and all(math.isfinite(x) for x in strict+expanded),'INDETERMINATE: all15 finite calibrated source-heldout AP scores required for each configuration')
 a=sum(strict)/15;b=sum(expanded)/15;return ('STRICT' if b-a<=tol else 'EXPANDED'),a,b,abs(a-b)<=tol

class Audit:
 def __init__(self,cfg):
  self.cfg=cfg;self.root=Path(cfg['Root']);self.run=cfg['Run_ID'];need(self.run.startswith('S11_') and '/' not in self.run and '\\' not in self.run,'Invalid run ID');self.out=self.root/'09_verification'/self.run;self.result=self.root/'08_fairness'/self.run;self.rep=self.root/'10_reports'/self.run;self.refs={};self.cache={}
  for p in [self.out,self.result,self.rep]:p.mkdir(parents=True,exist_ok=True)
  self.config=save(self.out/'S11_Configuration.json',cfg);p=self.out/'S11_Run_Started.json';self.started=obj(pin(p)) if p.exists() else {'Analysis_Label':LABEL,'UTC':datetime.now(timezone.utc).isoformat(),'Configuration':self.config,'Prior_External_Results_Existed':True};save(p,self.started)
 def get(self,p,role):
  key=(p['Path'],p['SHA256']);self.refs[role+'|'+sha(p['Path'].encode())[:12]]=p
  if key not in self.cache:self.cache[key]=read(p)
  return self.cache[key]
 def jget(self,p,role):return json.loads(self.get(p,role))
 def check(self,cid,fn):
  try:return self.mark(cid,'PASS',fn())
  except Exception as e:self.mark(cid,'FAIL',{'Traceback':traceback.format_exc()},str(e));raise
 def mark(self,cid,status,observed,reason=''):
  r={'Analysis_Label':LABEL,'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Configuration':self.config,'Code':self.cfg['Code']};p=save(self.out/'checks'/cid/(digest(r)+'.json'),r);c=self.out/'Current_Checks.json';d=json.loads(c.read_bytes()) if c.exists() else {};d[cid]=p;t=c.with_name('.checks_'+uuid.uuid4().hex);t.write_bytes(jb(d));os.replace(t,c);print(cid,status,reason,flush=True);return p
 def validate_completion(self,p,phase,expected):
  r=self.jget(p,phase+'_COMPLETION');need(r[phase+'_Complete'] is True and not r['Blockers'],'Incomplete '+phase);cc=r['Mandatory_Checks'];need(len(cc)==len(expected) and {c['Check_ID'] for c in cc}==set(expected) and all(c['Status']=='PASS' for c in cc),'Required '+phase+' checks missing/failed')
  for c in cc:
   ep=c.get('Evidence') or {'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};e=self.jget(ep,phase+'_CHECK_'+c['Check_ID']);need(e['Check_ID']==c['Check_ID'] and e['Status']=='PASS','Supporting '+phase+' evidence failed '+c['Check_ID'])
  return r
 def member(self,name):
  rr=[r for r in self.s9inv if PurePosixPath(r['Member_Path']).name==name];need(len(rr)==1,'Missing/ambiguous exact S9 inventory role '+name);r=rr[0];return {'Path':r['Path'],'SHA256':r['SHA256'],'Bytes':int(r['Bytes'])}
 def authority(self):
  s10checks=['S10_AUTHORITY','S10_TRIGGER_ASSESSMENT','S10_ACTIVATED_MATRIX','S10_ENVIRONMENT','S10_COMPATIBILITY','S10_EXECUTION','S10_EVALUATION','S10_UNCERTAINTY','S10_PRESERVATION','S10_PACKAGES'];self.s10=self.validate_completion(self.cfg['S10_Completion'],'S10',s10checks);d=self.jget(self.cfg['S10_Delivery'],'S10_DELIVERY');need(d['S10_Complete'] and d['Archive_Readback']=='PASS' and samepin(d['Completion'],self.cfg['S10_Completion']) and samepin(d['Review_ZIP'],self.s10['Outputs']['Review_ZIP']),'S10 delivery lineage differs')
  self.get(self.s10['Outputs']['Verification_Report'],'S10_FINAL_EXTERNAL_REPORT');zb=self.get(d['Review_ZIP'],'S10_REVIEW_ZIP')
  with zipfile.ZipFile(io.BytesIO(zb)) as z:
   names=z.namelist();need(len(names)==len(set(names)) and all(safe(n) for n in names) and z.testzip() is None,'S10 archive unsafe/incomplete');h=json.loads(z.read('S10_Payload_SHA256.json'));need(set(names)=={r['Member_Path'] for r in h['Members']}|{'S10_Payload_SHA256.json'},'S10 payload member coverage differs')
   for r in h['Members']:need(sha(z.read(r['Member_Path']))==r['SHA256'],'S10 payload hash differs')
   self.s10binding=json.loads(z.read('verification/S10_Execution_Binding.json'))['Binding'];self.s10cfg=json.loads(z.read('verification/S10_Configuration.json'))
  self.s9=self.validate_completion(self.s10['Original_S9'],'S9',['S9_AUTHORITY','S9_ENVIRONMENT_CODE','S9_MATCHING_PREDICTIONS','S9_METRIC_RECONSTRUCTION','S9_ESTIMANDS','S9_BOOTSTRAP','S9_REPORTS','S9_PRESERVATION','S9_PACKAGES']);need(samepin(self.s10['Original_S9'],self.s10cfg['S9_Completion']),'S9 authority differs');self.s9inv=rows(self.get(self.s9['Outputs']['Artifact_Inventory'],'S9_INVENTORY'));self.s8=self.validate_completion(self.s9['S8_Completion'],'S8',['S8_AUTHORITY','S8_ENVIRONMENT_CODE','S8_MATRIX_MEMBERSHIPS','S8_INHERITED','S8_INTEGRATION','S8_UNIT_EXECUTION_COVERAGE','S8_OBSERVED_HELD_OUT_COVERAGE','S8_REGISTERED_SCOPE_ONLY','S8_REQUIRED_ARTIFACT_HASHES','S8_PACKAGES']);self.base=self.s8['Original_S8_Binding'];need(samepin(self.base['Spec'],self.s10binding['Frozen_Specification']),'S8/S10 frozen spec differs');self.spec=self.jget(self.base['Spec'],'FROZEN_SUPPLEMENTARY_SPEC')
  comp=self.spec['Frozen_Plan_Composite'];self.get(comp['Scientific_Decisions'],'ACCEPTED_RESEARCHER_DECISIONS');self.get(comp['Current_Implementation_Clarification'],'FROZEN_RNG_CLARIFICATION');self.get(self.cfg['Reporting_Decision'],'CURRENT_COUNTS_ONLY_REPORTING_DECISION');self.get(self.spec['Core_Method_Contract'],'FROZEN_METHOD_CONTRACT')
  import xml.etree.ElementTree as E
  with zipfile.ZipFile(io.BytesIO(self.get(comp['Original_Plan_Unchanged'],'FROZEN_PLAN'))) as z:root=E.fromstring(z.read('word/document.xml'))
  ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};pp=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in root.findall('.//w:p',ns)]
  clause=next((p for p in pp if p.startswith('ACCEPTED RESEARCHER CHOICE. Select a branch separately')),None);need(clause and 'fifteen calibrated source outer-held-out AP' in clause and '1e−12 prefer Strict' in clause and 'External metrics do not select' in clause,'Frozen branch-selection rule conflicts');scope=next(p for p in pp if p.startswith('ACCEPTED RESEARCHER CHOICES D03/D10. Audit'));need('matched same-configuration LR parent' in scope and 'No blind fits' in scope,'Frozen fairness scope differs');need('tolerance1e-12 preferStrict' in self.spec['Rules']['Fairness_Selection'],'Implementation tie rule differs');need(any('HR race, Hispanic/Latino identity and citizenship remain counts only' in p and '12 November 2026' in p for p in pp),'Counts-only authority absent')
  self.upstream_limits={'S9':self.s9.get('Limitations',[]),'S10':self.s10.get('Limitations',[])};save(self.out/'S11_Upstream_Limitations.json',{'Analysis_Label':LABEL,'Sources':{'S9':self.s10['Original_S9'],'S10':self.cfg['S10_Completion']},'Limitations_Unchanged':self.upstream_limits})
  self.register=rows(self.get(self.spec['Register_Successors']['Supplementary_Nonlinear_Experiment_Register_v1.csv'],'FROZEN_EXPERIMENT_REGISTER'));self.proc={p:next(r for r in self.register if r['Unit_ID']==p+'_FULL' and r['Activation_Rule']=='ALWAYS' and r['Compensation']=='SOURCE_RANK') for p in [f+s for f in ['CB','LG'] for s in ['01','02','03','04']]};self.metrics_pin=self.member('S9_Per_Unit_Metrics.csv');self.metrics=rows(self.get(self.metrics_pin,'S9_SAVED_PER_UNIT_METRICS'));self.inputs=self.base['Inputs'];self.targetrows=rows(self.get(self.inputs['TARGET_REGISTER'],'TARGET_REGISTER'));self.targets={};self.ids={}
  for domain,cohort in [('IBM','IBM'),('HR','HR_Primary')]:
   t=next(t for t in self.targetrows if t['Cohort']==cohort);rr=rows(self.get(self.inputs[domain+'_EXPANDED'],'TARGET_AND_AGE_INPUT_'+domain));need(len({r['Row_ID'] for r in rr})==len(rr),'Duplicate input IDs');y={r['Row_ID']:binary(r[t['Target']]) for r in rr if r[t['Target']]!=''};need(len(y)==int(t['Eligible_N']) and sum(y.values())==int(t['Positive_N']) and digest(sorted(y.items()))==t['Target_ID_Label_SHA256'] and digest(sorted(y))==t['Eligible_ID_Set_SHA256'],'Target identity differs '+domain);self.targets[domain]=y;self.ids[domain]=list(y)
  self.primary=self.jget(self.cfg['Primary_Fairness_Specification'],'PRIMARY_FAIRNESS_SPEC');self.protectedpins={d:self.primary['Extra_Controls'][d+'_PROTECTED'] for d in ['IBM','HR']};need(samepin(self.primary['Extra_Controls']['P8_FRAMES'],self.cfg['Employee_Frames']) and samepin(self.primary['Extra_Controls']['P8_DRAWS'],self.cfg['Employee_Draws']),'Original fairness draw lineage differs')
  self.env_expected=self.jget(self.spec['S5_Environment'],'FROZEN_ENVIRONMENT');self.get(self.cfg['Fairness_Implementation'],'RELEASED_FAIRNESS_IMPLEMENTATION');self.get(self.cfg['Fairness_Uncertainty_Implementation'],'RELEASED_FAIRNESS_UNCERTAINTY');self.get(self.cfg['Metric_Implementation'],'REGISTERED_METRICS');self.get(self.cfg['Uncertainty_Implementation'],'REGISTERED_EMPLOYEE_UNCERTAINTY');original=rows(self.get(self.cfg['Original_Fairness_Results'],'ORIGINAL_STEP5_FAIRNESS_RESULTS'));unavailable=[r for r in original if r['Interval_Status']!='REPORTED'];need(len(unavailable)==74 and all(r['Domain']=='FAIRNESS' for r in original),'Original fairness unavailable count/source differs');self.original74={'Source':self.cfg['Original_Fairness_Results'],'Unavailable_N':74,'Unavailable_Row_And_Reason_SHA256':digest(unavailable),'Changed':False}
  for n,p in self.cfg['Code'].items():self.get(p,'S11_CODE_'+n)
  self.protocol=save(self.out/'S11_Governing_Protocol_Excerpt.json',{'Analysis_Label':LABEL,'Frozen_Plan':comp,'Selection_Clause':clause,'Scope_Clause':scope,'Other_Exact_Clauses':[p for p in pp if p.startswith(('EXISTING STEP 5 METHOD. Use F/M','Report supported selection','Reuse Hawraa Slaiman’s current reporting decision'))],'Absolute_Disparity_Changes':'Not added: frozen targeted scope registers signed metric/disparity changes, not an additional absolute-change matrix','New_Predictive_Fits':0});return {'S10_Complete':True,'S9_Complete':True,'S8_Complete':True,'Frozen_Scope':self.protocol,'Registered_Full_Parents':len(self.proc),'S12':'NOT RUN'}
 def runtime(self):
  import numpy as np,platform,threadpoolctl
  need(np.__version__==self.env_expected['Imported_Versions']['numpy'],'NumPy differs from frozen analysis version');need(sys.version.split()[0]==self.env_expected['Python'].split()[0],'Python differs from frozen analysis version');need(threadpoolctl.__version__==self.env_expected['Imported_Versions']['threadpoolctl'],'Threadpoolctl differs from frozen version');self.np=np;self.threads=threadpoolctl.threadpool_limits(1);self.environment={'Analysis_Label':LABEL,'Python':sys.version,'NumPy':np.__version__,'NumPy_Module':np.__file__,'Platform':platform.platform(),'Threadpoolctl':threadpoolctl.__version__,'Native_Threads':1,'Analysis_Only':True,'Predictive_Model_Libraries_Imported':False};self.envhash=digest(self.environment);self.envpin=save(self.out/'S11_Analysis_Environment.json',self.environment)
  import importlib.util
  p=immutable(self.out/'dependencies'/'registered_metrics.py',self.get(self.cfg['Metric_Implementation'],'REGISTERED_METRICS'));s=importlib.util.spec_from_file_location('s11_registered_metrics',p['Path']);self.M=importlib.util.module_from_spec(s);s.loader.exec_module(self.M)
  p=immutable(self.out/'dependencies'/'registered_uncertainty.py',self.get(self.cfg['Uncertainty_Implementation'],'REGISTERED_UNCERTAINTY'));s=importlib.util.spec_from_file_location('s11_registered_uncertainty',p['Path']);self.U=importlib.util.module_from_spec(s);s.loader.exec_module(self.U);need((self.U.SEED,self.U.DRAWS,self.U.MIN_VALID)==(542,2000,1900),'Frozen bootstrap settings differ')
  original=self.get(self.cfg['Fairness_Implementation'],'REGISTERED_GROUP_METRICS');tree=ast.parse(original.decode('utf-8-sig'));constants={t.id:ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name) and t.id in ['REF','LEVELS','GM','DM']};need(constants['REF']=={'Sex_Gender_Category':'M','Age_Group':'30-39'} and constants['LEVELS']=={'Sex_Gender_Category':['F','M'],'Age_Group':['18-29','30-39','40-49','50+']} and constants['GM']==['Mean_Probability','Selection_Rate','TPR','FPR','Precision','Specificity','Brier','AP'] and constants['DM']==['Selection_Rate_Difference','TPR_Difference','FPR_Difference','Selection_Rate_Ratio'],'Registered fairness references/bands/metrics conflict');selected=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='group_metrics');pure=ast.get_source_segment(original.decode('utf-8-sig'),selected);scope={'np':np,'metrics':self.M.metrics,'GM':['Mean_Probability','Selection_Rate','TPR','FPR','Precision','Specificity','Brier','AP']};exec(compile(pure,'registered_group_metrics_extracted.py','exec'),scope);self.group_metrics=scope['group_metrics'];save(self.out/'S11_Pure_Function_Binding.json',{'Analysis_Label':LABEL,'Original_Fairness_Code':self.cfg['Fairness_Implementation'],'Registered_Constants':constants,'Precomputed_Protected_Age_Group_Retained':True,'Numeric_Age_Check':'Consistency validation only; no new bands or predictor mappings','Extracted_Function':'group_metrics','Extracted_Function_SHA256':sha(pure.encode()),'Predictive_Engine_Imported':False});return self.environment
 def metric_rows(self,proc,pop,scope,metric='AP'):
  return [r for r in self.metrics if r['Procedure_ID']==proc and r['Population']==pop and r['Fit_Scope']==scope and r['Metric']==metric and r['Probability_Stream']=='CALIBRATED']
 def selection(self):
  candidates={};proof=[]
  for proc,u in self.proc.items():
   rr=sorted(self.metric_rows(proc,'SOURCE_HELDOUT','OUTER_SOURCE_REFIT'),key=lambda r:(int(r['Repetition']),int(r['Outer_Fold'])));need(len(rr)==15 and {(int(r['Repetition']),int(r['Outer_Fold'])) for r in rr}=={(r,f) for r in [1,2,3] for f in [1,2,3,4,5]},'INDETERMINATE: missing/duplicate source scores '+proc);scores=[];coverage=defaultdict(list)
   for r in rr:
    need(r['Compensation']=='SOURCE_RANK' and r['Fairness_Branch']=='AWARE','Wrong selection representation/branch');ev=json.loads(r['Source_Evidence']);done=self.jget(ev['Completion'],'SOURCE_UNIT_COMPLETION_'+r['Unit_ID']);need(done['Status']=='PASS' and done['Unit']['Unit_ID']==r['Unit_ID'],'Source completion mismatch');fit=self.jget(ev['Fitting_Receipt'],'SOURCE_FITTING_RECEIPT_'+r['Unit_ID']);need(samepin(fit['Source_Held_Out_Lock']['Predictions'],done['Source_Held_Out']['Predictions']),'Source heldout lock differs');locked=rows(self.get(fit['Source_Held_Out_Lock']['Predictions'],'SOURCE_HELD_OUT_PREDICTIONS_'+r['Unit_ID']));joined=rows(self.get(ev['Prediction'],'SOURCE_EVALUATION_'+r['Unit_ID']));a=[x for x in joined if x['Population']=='SOURCE_HELDOUT' and x['Probability_Stream']=='CALIBRATED'];b=[x for x in locked if x['Probability_Stream']=='CALIBRATED'];need([x['Row_ID'] for x in a]==[x['Row_ID'] for x in b] and len(a)==len({x['Row_ID'] for x in a})==int(r['Unique_Employee_N']),'Source heldout alignment differs');domain=u['Source_Domain'];ids=[x['Row_ID'] for x in a];need(digest(ids)==ev['Source_Held_Out_Order_SHA256'],'Source heldout membership hash differs');y=[binary(x['Outcome']) for x in a];p=[finite(x['Probability'],'source probability') for x in a];need(all(self.targets[domain][i]==v for i,v in zip(ids,y)) and all(x['Unit_ID']==r['Unit_ID'] and x['Fit_Scope']=='OUTER_SOURCE_REFIT' and x['Probability']==z['Probability'] and x['Predicted_Class']==z['Predicted_Class'] and x['Threshold']==z['Threshold'] for x,z in zip(a,b)),'Source prediction identity/labels changed');v=self.M.metrics(y,p,None,lambda y,p:{'Intercept':None,'Slope':None,'Reason':'AP reconstruction only'})['AP'];recorded=finite(r['Estimate'],'source-heldout AP');need(abs(v-recorded)<=1e-10,'Source AP reconstruction differs '+r['Unit_ID']);scores.append(recorded);coverage[int(r['Repetition'])]+=ids;proof.append({'Unit_ID':r['Unit_ID'],'Procedure_ID':proc,'Repetition':r['Repetition'],'Outer_Fold':r['Outer_Fold'],'Calibrated_Source_Heldout_AP':recorded,'Reconstructed_AP':v,'Prediction':ev['Prediction'],'Locked_Source_Heldout':fit['Source_Held_Out_Lock']['Predictions'],'Completion':ev['Completion']})
   for rep,ids in coverage.items():need(len(ids)==len(set(ids))==len(self.targets[u['Source_Domain']]) and set(ids)==set(self.targets[u['Source_Domain']]),'Each source employee must appear once/repetition '+proc)
   candidates[proc]=scores;print('S11 source-heldout AP reconstruction:',proc,'15/15 verified',flush=True)
  result=[];self.chosen=[];scope=[]
  for family in ['CB','LG']:
   for strict,expanded in [('01','02'),('03','04')]:
    conf,a,b,tie=choose(candidates[family+strict],candidates[family+expanded]);proc=family+(strict if conf=='STRICT' else expanded);u=self.proc[proc];parent=u['LR_Primary_Parent_ID'];result.append({'Family':family,'Direction':u['Direction'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Strict_Procedure':family+strict,'Expanded_Procedure':family+expanded,'Strict_Mean_Source_Heldout_AP':a,'Expanded_Mean_Source_Heldout_AP':b,'Folds_Per_Configuration':15,'Tie_Tolerance':1e-12,'Tie_Rule':'Strict then earlier registered procedure ID','Tie_Applied':tie,'Chosen_Configuration':conf,'Selected_Procedure':proc,'Matched_LR':parent,'Compensation':'SOURCE_RANK','Source_Metric_Table':self.metrics_pin,'Selection_Executed_UTC':self.started['UTC'],'External_Metrics_Used_For_Selection':False,'Prior_External_Results_Already_Existed':True});self.chosen.append((proc,parent));scope.append(self.scope_row(proc,proc,parent,u))
    if not any(x['Procedure_ID']==parent for x in scope):scope.append(self.scope_row(parent,proc,parent,u))
  for row in scope:
   if row['Procedure_ID'].startswith('P'):row['Selected_For_Nonlinear']=[nl for nl,lr in self.chosen if lr==row['Procedure_ID']]
  self.selectionpin=table(self.result/'Supplementary_Nonlinear_S11_Branch_Selection.csv',result);self.scopepin=table(self.result/'Supplementary_Nonlinear_S11_Audit_Scope.csv',scope);self.selectionproof=table(self.result/'S11_Source_Heldout_AP_Reconstruction.csv',proof);self.scope=scope;self.selectionrows=result;self.binding={'Configuration':self.config,'Code':self.cfg['Code'],'Environment':self.envhash,'Frozen_Spec':self.base['Spec'],'S10':self.cfg['S10_Completion'],'Selection':self.selectionpin,'Scope':self.scopepin,'Metrics':self.metrics_pin,'Protected':self.protectedpins,'Targets':self.inputs['TARGET_REGISTER'],'Frames':self.cfg['Employee_Frames'],'Draws':self.cfg['Employee_Draws']};self.selection_manifest=save(self.out/'S11_Selection_Manifest.json',{'Analysis_Label':LABEL,'Binding':self.binding,'Selection_Executed_Now_Using_Prospectively_Registered_Source_Rule':True,'Before_New_Subgroup_Metrics':True,'Prior_External_Result_Access_Not_Denied':True,'Audit_Cells':len(scope),'New_Predictive_Fits':0});return {'Selection':self.selectionpin,'Scope':self.scopepin,'Proof':self.selectionproof,'Audit_Cells':len(scope),'Chosen':self.chosen}
 def scope_row(self,pid,nl,lr,u):
  rr=self.metric_rows(pid,'EXTERNAL','FULL_SOURCE');need(len(rr)==1,'Missing/ambiguous selected full-source evidence '+pid);r=rr[0];need(all(r[k]==u[k] for k in ['Direction','Source_Target','External_Target','Configuration','Compensation']),'Matched LR/full-source scope differs '+pid)
  return {'Procedure_ID':pid,'Family':r['Family'],'Direction':u['Direction'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Configuration':u['Configuration'],'Compensation':'SOURCE_RANK','Fit_Scope':'FULL_SOURCE','Probability_Stream':'CALIBRATED','Selected_Weighting':r['Selected_Weighting'],'Source_Selected_Threshold':finite(r['Transferred_Threshold'],'threshold'),'Selected_For_Nonlinear':nl,'Matched_LR':lr,'Predictions':json.loads(r['Source_Evidence'])['Prediction'],'Evidence':json.loads(r['Source_Evidence']),'External_N':int(r['Unique_Employee_N']),'Selection_Uses_External_Performance':False}
 def restore(self):self.authority();self.runtime();self.selection();return self
