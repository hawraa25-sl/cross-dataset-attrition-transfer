"""Revised Phase 0 only: bind saved evidence, inventory states, verify inference interfaces."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
import csv,io,json,gzip,hashlib,os,re,uuid,traceback,subprocess,zipfile,importlib.util,platform
import importlib.metadata as md
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def hb(b):return hashlib.sha256(b).hexdigest()
def need(x,m):
 if not x:raise ValueError(m)
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def put(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Issued file differs; preserve it and create a successor: '+str(p));return pin(p)
 tmp=p.with_name('.stage_'+uuid.uuid4().hex)
 with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(hb(tmp.read_bytes())==hb(b),'Write readback differs');os.replace(tmp,p);return pin(p)
def save(p,v):return put(p,jb(v))
def decode(v):
 if isinstance(v,str) and v.lstrip().startswith(('{','[')):
  try:return json.loads(v)
  except ValueError:pass
 return v
def refs(v):
 v=decode(v)
 if isinstance(v,dict):
  if isinstance(v.get('Path'),str) and re.fullmatch('[0-9a-f]{64}',str(v.get('SHA256',''))):yield {'Path':v['Path'],'SHA256':v['SHA256']}
  else:
   for x in v.values():yield from refs(x)
 elif isinstance(v,list):
  for x in v:yield from refs(x)
def table(p,rows,columns=()):
 columns=list(dict.fromkeys([*columns,*(k for r in rows for k in r)])) or ['Status','Reason'];f=io.StringIO(newline='');w=csv.DictWriter(f,fieldnames=columns,lineterminator='\n');w.writeheader()
 for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return put(p,f.getvalue().encode('utf-8-sig'))
def safe(v):return re.sub(r'\b(?:IBM|HR)_ROW_[A-Za-z0-9_]+\b','[PRIVATE_EMPLOYEE_ID]',str(v))
def env():
 pp={}
 for n in ['numpy','pandas','scipy','scikit-learn','joblib','cloudpickle','catboost','lightgbm','threadpoolctl']:
  try:pp[n]=md.version(n)
  except md.PackageNotFoundError:pp[n]=None
 return dict(Python=sys.version,Executable=sys.executable,Platform=platform.platform(),Machine=platform.machine(),Packages=pp)
FIELDS=['Scope_Group','Scope_Status','Procedure_ID','Fitting_Unit_ID','Model_Family','Direction_or_Internal_Cohort','Configuration','Target_Version','Compensation_Representation','Fit_Scope','Repetition','Outer_Fold','Component_Role','Artifact_Path','Recorded_SHA256','Observed_SHA256','Implementation_Reference','Environment_Reference','Membership_Reference','Prediction_Reference','Prior_Check_Reference','Verification_Mode','Observed_Status','Failure_or_Limitation_Reason']
class Audit:
 def __init__(self,cfg):
  self.c=cfg;self.out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];self.bind=Path(cfg['Root'])/'02_evidence_bindings'/cfg['Run_ID'];self.private=self.out/'private';self.private.mkdir(parents=True,exist_ok=True);self.statepath=self.private/'State.json'
  self.s=json.loads(self.statepath.read_bytes()) if self.statepath.exists() else {'Identity':hb(jb(cfg)),'Authorities':{},'Bindings':[],'Rows':[],'Requests':{},'Results':{},'Reuse':{},'Gaps':[],'Completed_Stages':[]}
  need(self.s['Identity']==hb(jb(cfg)),'Configuration changed; create a versioned successor')
  for p in cfg['Code'].values():need(pin(p['Path'])['SHA256']==p['SHA256'],'Execution code changed')
  spec=importlib.util.spec_from_file_location('rs0_prior_helpers',cfg['Code']['step6_s0_audit.py']['Path']);self.old=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.old)
  self.rd=self.old.Reader(self.s.get('Aliases',[]),self.s['Bindings']);self.now=env();self.envpin=save(self.out/'environment_probes'/(hb(jb(self.now))+'.json'),self.now)
 def flush(self):
  self.s['Aliases']=self.rd.aliases;t=self.statepath.with_name('.state_'+uuid.uuid4().hex);t.write_bytes(jb(self.s));os.replace(t,self.statepath)
 def gap(self,role,reason,group='',uid='',classification='MISSING_REQUIRED_EVIDENCE',required=True):
  r=dict(Role=role,Scope_Group=group,Fitting_Unit_ID=uid,Classification=classification,Required_For_Confirmed_Audit=required,Reason=safe(reason))
  if r not in self.s['Gaps']:self.s['Gaps'].append(r)
 def authority(self,name,p,flag=None):
  try:
   obj=self.rd.obj(p,'AUTHORITY_'+name)
   if flag:need(obj.get(flag) is True,'Required completion flag not true: '+flag)
   checks=obj.get('Mandatory_Checks',[]);checks=[{'Check_ID':k,**v} for k,v in checks.items()] if isinstance(checks,dict) else checks
   for check in checks:
    if isinstance(check,dict):
     need(check.get('Status')=='PASS','Mandatory predecessor gate not PASS')
     cp=check.get('Evidence') or ({'Path':check.get('Evidence_Path'),'SHA256':check.get('Evidence_SHA256')} if check.get('Evidence_Path') else None)
     if cp:need(self.rd.obj(cp,'AUTHORITY_CHECK_'+name).get('Status')=='PASS','Bound predecessor check not PASS')
   self.s['Authorities'][name]={'Status':'PASS','Receipt':p,'Verification_Mode':'REUSED_VERIFIED_EVIDENCE'};return obj
  except Exception as e:
   self.s['Authorities'][name]={'Status':'BLOCKED','Receipt':p,'Reason':safe(e)};self.gap(name,e);return None
 def authority_stage(self):
  self.cfgold=None;r=self.authority('PREVIOUS_PHASE0',self.c['Prior_Completion'],'S6_0_Audit_Executed')
  if not r:self.flush();return
  need(r.get('Archive_Readback')=='PASS' and r['Run_ID']==self.c['Prior_Run_ID'],'Prior receipt identity/packaging differs')
  need(r.get('Required_Evidence_Ready') is True,'Recorded prior base audit was not evidence-ready')
  for name,p in r['Required_Reports'].items():self.rd.read(p,'PREVIOUS_REPORT_'+name)
  for name in ['Final_Verification_Report','Final_Progress_Register','Payload_Inventory']:self.rd.read(r[name],'PREVIOUS_FINAL_'+name)
  cfg=self.rd.obj(r['Required_Reports']['S0_Configuration.json'],'PRIOR_CONFIGURATION');self.cfgold=cfg
  self.s['Prior_Config']=cfg;self.s['Prior_Receipt']=r
  for name,p in cfg['Code'].items():self.rd.read(p,'PRIOR_EXECUTED_CODE_'+name)
  s3=self.rd.obj(cfg['Anchors']['S3_Completion'],'S3');need(s3['S3_Complete'],'S3 incomplete')
  bindings=self.rd.csv(s3['Reports']['Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv'],'S3_BINDINGS');self.s['S3']=s3;self.s['S3_Bindings']=bindings
  for b in bindings:
   if b.get('Status')=='PASS' and b.get('Recorded_Expected_SHA256')==b.get('Observed_SHA256') and b.get('Historical_Recorded_Path')!=b.get('Resolved_Current_Path'):
    self.rd.aliases.append(dict(Recorded_Path=b['Historical_Recorded_Path'],Resolved_Path=b['Resolved_Current_Path'],SHA256=b['Recorded_Expected_SHA256'],Authority=s3['Reports']['Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv']))
  primary=self.authority('PRIMARY_STEP5',cfg['Anchors']['Primary_Completion'],'Step5_Complete');supp=self.authority('NONLINEAR_COMPLETION',cfg['Anchors']['Supplement_Completion'],'S12_Complete')
  if primary:
   for key in ['Final_Artifact_Inventory','Final_Artifact_Crosswalk','Final_Verification_Report']:self.rd.read(primary[key],'PRIMARY_'+key)
   self.s['Primary']=primary
  if supp:
   s11=self.rd.obj(supp['Authority'],'S11');s10=self.rd.obj(s11['Authority_S10'],'S10');s9=self.rd.obj(s10['Original_S9'],'S9');s8=self.rd.obj(s9['S8_Completion'],'S8')
   for obj,flag in [(s11,'S11_Complete'),(s10,'S10_Complete'),(s9,'S9_Complete'),(s8,'S8_Complete')]:need(obj[flag] is True,'Nonlinear authority chain incomplete '+flag)
   spec=self.rd.obj(s8['Original_S8_Binding']['Spec'],'FROZEN_NONLINEAR_SPEC');self.s.update(S11=s11,S10=s10,S9=s9,S8=s8,Spec=spec)
   for name,p in cfg['Anchors']['S3_Reports'].items():self.rd.read(p,'S3_REPORT_'+name)
  pf=self.authority('NONLINEAR_PUBLICATION_FREEZE',self.c['Publication_Freeze'],'Publication_Freeze_Complete')
  if pf:
   need(pf['Freeze_Run_ID']==self.c['Publication_Run_ID'],'Publication run differs')
   # Exact recorded top-level identities are checked. Never recurse through all historical checkpoint trees.
   for group in ['Configuration','Execution_Module','Reports','Predecessor']:
    for p in refs(pf.get(group,{})):self.rd.read(p,'PUBLICATION_'+group)
   for row in pf.get('Submitted_Word_Documents',[]):self.rd.read({'Path':row['Frozen_Copy_Path'],'SHA256':row['Observed_Copy_SHA256']},'PUBLICATION_SUBMITTED_WORD')
  self.s['Completed_Stages'].append('authority');self.flush();self.internal_authority()
 def internal_authority(self):
  try:
   sel=self.rd.csv(self.c['Step4_Selection'],'STEP4_FINAL_SELECTED_PROCEDURES');need({r['Hierarchy_Selected_Procedure'] for r in sel}=={'IBM_Extended_LR_PRIMARY','HR_Primary_Core_LR_PRIMARY'},'Selected internal procedures differ')
   smap=self.rd.csv(self.c['Step4_Source_Map'],'STEP4_RECORDED_ARTIFACT_INVENTORY');self.s['Step4_Selection']=sel;self.s['Step4_Map']=smap
   roots={str(PurePosixPath(r['Original_Source_Path']).parents[1]) for r in smap if PurePosixPath(r['Original_Source_Path']).name=='Step4_Statistical_Analysis_Plan_v3_Frozen.docx'}
   self.s['Step4_Project_Location']='; '.join(sorted(roots))
   # Follow exact governing references only; no directory scan or latest-file heuristic.
   seeds=[]
   if self.c.get('Step4_Completion'):seeds.append(self.c['Step4_Completion'])
   for r in self.s.get('S3_Bindings',[]):
    if r.get('Logical_Role') in ['FREEZE_RECEIPT','FREEZE_COMMIT','MAPPING_CORRECTION_REGISTRATION','REGISTERED_COMPENSATION_UNITS']:
     seeds.append({'Path':r['Resolved_Current_Path'],'SHA256':r['Recorded_Expected_SHA256']})
   seen=set();candidates=[];complete=None
   while seeds and len(seen)<80:
    p=seeds.pop(0);key=(p['Path'],p['SHA256'])
    if key in seen:continue
    seen.add(key)
    try:o=self.rd.obj(p,'STEP4_COMPLETION_NAVIGATION')
    except Exception:continue
    if isinstance(o,dict) and o.get('Step4_Complete') is True:complete=p;break
    for q in refs(o):
     name=PurePosixPath(q['Path']).name.lower()
     if q['Path'].endswith('.json') and any(k in name for k in ['receipt','assessment','completion','handoff','registration','gate','commit']):seeds.append(q)
    candidates.append(p)
   if complete:self.s['Authorities']['STEP4_COMPLETION']={'Status':'PASS','Receipt':complete,'Scope':'Saved completed Step4 record; scientific choices unchanged'}
   else:
    self.s['Authorities']['STEP4_COMPLETION']={'Status':'BLOCKED','Verified_Selection':self.c['Step4_Selection'],'Verified_Inventory':self.c['Step4_Source_Map'],'Navigation_References_Checked':len(seen),'Reason':'No exact later Step4_Complete=true record found in governing references. Earlier Phase15 packaging record is not final completion.'};self.gap('STEP4_COMPLETION','Supply exact later completion/integrated-assessment receipt and recorded SHA-256; do not substitute the provisional Phase15 record.','E')
  except Exception as e:self.s['Authorities']['STEP4_COMPLETION']={'Status':'BLOCKED','Reason':safe(e)};self.gap('STEP4_AUTHORITY',e,'E')
  self.flush()
 def helper(self):
  a=object.__new__(self.old.Audit);a.state={};a.rd=self.rd;a.anchors=self.s['Prior_Config']['Anchors'];a.cfg=self.s['Prior_Config']
  roles={}
  for b in self.s['S3_Bindings']:
   if b.get('Status')=='PASS':
    role=b['Logical_Role'];p={'Path':b['Resolved_Current_Path'],'SHA256':b['Recorded_Expected_SHA256']}
    if role in roles:need(roles[role]['SHA256']==p['SHA256'],'Conflicting recorded governing role '+role)
    else:roles[role]=p
  a.state.update(S3_Bindings=self.s['S3_Bindings'],Role_Pins=roles,Nonlinear_Spec=self.s['Spec'],Fit_Index=self.rd.csv(roles['REGISTERED_FIT_INDEX'],'FIT_INDEX'),P4=self.rd.obj(roles['P4_BINDING'],'P4_BINDING'),P7_Spec=self.rd.obj(roles['P7_SPEC'],'P7_SPEC'))
  return a
 def prior_request(self,row,prior_env,cfgpin):
  resultpin=decode(row['Prediction_Verification_Evidence']);result=self.rd.obj(resultpin,'PRIOR_RESULT_'+row['Unit_ID']);need(result['Status']=='PASS','Prior verification did not pass')
  # Request.json has no independent pin; authenticate it through the receipt-bound result anchor.
  path=Path(resultpin['Path']).with_name('Request.json');request=json.loads(path.read_bytes());q={k:v for k,v in request.items() if k not in ['Anchor','Output_Folder','S0_Code']}
  names={'numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl'}|({'cloudpickle','catboost','lightgbm'} if q['Kind']=='NL' else set())
  envkey=hb(jb({**{k:prior_env[k] for k in ['Python','Platform','Machine','Executable']},'Packages':{k:prior_env['Packages'][k] for k in sorted(names)}}))
  expected=hb(jb({'Request':q,'S0_Configuration':cfgpin['SHA256'],'Environment_Fingerprint':envkey}));need(expected==request['Anchor']==result['Anchor'],'Prior request/result anchor differs')
  for p in refs(q):self.rd.read(p,'REUSE_CURRENT_DEPENDENCY_'+q['Unit_ID'])
  return q,resultpin,result
 def add_request(self,q,group,pending=False,reuse=None):
  uid=q['Unit_ID'];q['Audit_Group']=group;q['Scope_Pending']=pending
  for p in refs(q):self.rd.read(p,'CURRENT_UNIT_DEPENDENCY_'+uid)
  self.s['Requests'][uid]=q
  if reuse:self.s['Reuse'][uid]={'Pin':reuse[0],'Result':reuse[1],'Meaning':'Existing prediction, alignment, class-orientation, threshold, fitted-preprocessing/isolation verification; current referenced bytes rechecked. New interface audit remains separate.'}
  for comp,v in q['Components'].items():
   mp=v['Model'];self.s['Rows'].append(dict(Scope_Group=group,Scope_Status='SCOPE_DECISION_PENDING' if pending else 'REQUESTED_AVAILABILITY_AUDIT_ONLY',Procedure_ID=q['Procedure_ID'],Fitting_Unit_ID=uid,Model_Family=q['Model_Family'],Direction_or_Internal_Cohort=q['Direction'],Configuration=q['Configuration'],Target_Version={'Source':q['Source_Target'],'External':q['External_Target']},Compensation_Representation=q['Compensation'],Fit_Scope=q['Fit_Scope'],Repetition=q['Repetition'],Outer_Fold=q['Fold'],Component_Role=comp,Artifact_Path=mp['Path'],Recorded_SHA256=mp['SHA256'],Observed_SHA256=mp['SHA256'],Implementation_Reference=[q[k] for k in ['Feature_Code','Rank_Code','Runtime_Code','Routing_Code','Adapter_Code'] if k in q],Environment_Reference=q['Environment'],Membership_Reference=[q.get('Memberships'),q.get('Final_Context',v.get('Metadata'))],Prediction_Reference=[q['External'],q.get('Heldout')],Prior_Check_Reference=reuse[0] if reuse else '',Verification_Mode='REUSED_VERIFIED_EVIDENCE' if reuse else 'NEWLY_EXECUTED_CHECK',Observed_Status='IDENTITY_VERIFIED_INTERFACE_PENDING',Failure_or_Limitation_Reason='Scope inclusion remains undecided' if pending else ''))
 def inventory(self):
  if self.s.get('Inventory_Done'):print('Saved inventory reused; no scope expansion or model loading.');return
  need('Prior_Receipt' in self.s and 'Spec' in self.s,'Authority prerequisites unavailable; package diagnostics instead')
  a=self.helper();self.s['Helper_Roles']=a.state['Role_Pins'];self.s['P4']=a.state['P4']
  receipt=self.s['Prior_Receipt'];reg=self.rd.csv(receipt['Required_Reports']['Step6_Model_State_Availability_Register_v1.csv'],'PREVIOUS_MODEL_REGISTER');previous_env=self.rd.obj(receipt['Required_Reports']['Step6_S0_Environment_Record_v1.json'],'PREVIOUS_RUNTIME');old={}
  for row in reg:
   if row.get('Verification_Status')=='PASS' and row.get('Prediction_Verification_Evidence') and row['Unit_ID'] not in old:
    try:old[row['Unit_ID']]=self.prior_request(row,previous_env,receipt['Required_Reports']['S0_Configuration.json'])
    except Exception as e:self.gap('PRIOR_REUSE_IDENTITY',e,uid=row['Unit_ID'])
  for uid,(q,p,res) in old.items():
   proc=q['Procedure_ID'];group='A' if proc in ['P01','P02','P03','P04'] else 'B' if proc in ['CB01','CB03','LG01','LG04'] else 'C' if proc in ['CB02','CB04'] else None
   if group:self.add_request(q,group,group=='C',(p,res))
  z=a.archive(self.s['S8']['Review_ZIP'],'S8_BASE_MATRIX_ARCHIVE');matrix=self.old.readcsv(a.member(z,'S8_Execution_Matrix.csv'));statuses={x['Unit_ID']:x for x in self.old.readcsv(a.member(z,'S8_Unit_Status.csv'))}
  for u in matrix:
   proc=u['Procedure_ID'];group='B' if proc in ['CB01','CB03','LG01','LG04'] else 'C' if proc in ['CB02','CB04'] else None
   if not group or u['Unit_ID'] in self.s['Requests']:continue
   try:q=a.nl_request(decode(statuses[u['Unit_ID']]['Completion']),u);self.add_request(q,group,group=='C')
   except Exception as e:self.missing(group,u['Procedure_ID'],u['Unit_ID'],u.get('Fit_Scope',''),u.get('Repetition',''),u.get('Outer_Fold',''),e)
  # All primary LR units are required; absence of a reusable prior result is not silent omission.
  for proc in ['P01','P02','P03','P04']:
   for uid in [proc]+[f'{proc}_r{r}_f{f}' for r in [1,2,3] for f in [1,2,3,4,5]]:
    if uid not in self.s['Requests']:self.missing('A',proc,uid,'FULL_SOURCE' if uid==proc else 'OUTER_SOURCE_REFIT','','','Prior successful exact request unavailable; recover authoritative model/prediction crosswalk before loading.')
  self.compensation(a);self.internal_inventory()
  for role,msg in [('NONLINEAR_AB','Target A/B branches were not activated or run.'),('NONLINEAR_BLIND','No nonlinear blind states are assumed.'),('STRICT_FAIRNESS','Existing nonlinear fairness selection does not automatically cover Strict branches.')]:self.gap(role,msg,classification='NOT_REGISTERED',required=False)
  self.gap('CATBOOST_EXPANDED_SELECTION','CB02 and CB04 inclusion remains undecided; no external or explanation performance is used to choose.','C',classification='SCOPE_DECISION_PENDING',required=False)
  self.gap('INTERNAL_REFIT_SCHEDULE','Whether Step6 explains 15 or 25 refits per internal reference remains undecided.','E_ADDITIONAL',classification='SCOPE_DECISION_PENDING',required=False)
  self.s['Inventory_Done']=True;self.s['Completed_Stages'].append('inventory');self.flush();print('Inventoried exact transfer requests:',len(self.s['Requests']),'No fitted states loaded.')
 def missing(self,group,proc,uid,scope,rep,fold,reason):
  self.s['Rows'].append(dict(Scope_Group=group,Scope_Status='SCOPE_DECISION_PENDING' if group in ['C','E_ADDITIONAL'] else 'REQUESTED_AVAILABILITY_AUDIT_ONLY',Procedure_ID=proc,Fitting_Unit_ID=uid,Fit_Scope=scope,Repetition=rep,Outer_Fold=fold,Component_Role='UNRESOLVED_STATE',Observed_Status='MISSING_REQUIRED_EVIDENCE',Failure_or_Limitation_Reason=safe(reason),Verification_Mode='NEWLY_EXECUTED_CHECK'))
  self.gap('FITTED_STATE_AVAILABILITY',reason,group,uid,required=group not in ['C','E_ADDITIONAL'])
 def compensation(self,a):
  observed=self.rd.csv(self.s['S10']['Outputs']['Observed_Execution_Manifest'],'S10_ACTUAL_UNIT_MANIFEST');found=set()
  for row in observed:
   pp={(p['Path'],p['SHA256']) for p in refs(row) if PurePosixPath(p['Path']).name=='S10_Unit_Completion.json'}
   for path,sha in pp:
    cp={'Path':path,'SHA256':sha}
    try:
     done=self.rd.obj(cp,'S10_UNIT_COMPLETION');u=done['Unit'];uid=u['Unit_ID'];required=uid in ['CB01_TP_FULL','CB01_RM_FULL','LG01_TP_FULL','LG01_RM_FULL'];group='D' if required else 'D_OPTIONAL'
     if not required:
      self.s['Rows'].append(dict(Scope_Group=group,Scope_Status='SEPARATELY_LABELLED_CANDIDATE',Procedure_ID=u['Procedure_ID'],Fitting_Unit_ID=uid,Fit_Scope=u['Fit_Scope'],Compensation_Representation=u['Compensation'],Prior_Check_Reference=cp,Observed_Status='VERIFIED_HISTORICAL_OR_OPTIONAL',Failure_or_Limitation_Reason='Outside requested compensation representatives; not added to required matrix.'));continue
     need(done['Status']=='PASS' and u['Fit_Scope']=='FULL_SOURCE','Compensation unit not a completed registered full-source procedure');fit=self.rd.obj(done['Fitting_Receipt'],'S10_FITTING');lock=self.rd.obj(fit['Prediction_Lock'],'S10_PREDICTION_LOCK');audit=self.rd.obj(fit['Audit'],'S10_FITTING_AUDIT')
     need(lock['External_Outcomes_Read'] is False and lock['Model']==fit['Model'] and lock['Predictions']==fit['Predictions'],'S10 model/prediction isolation/identity differs')
     parent=u['Parent_Procedure_ID'];template=self.s['Requests'][parent+'_FULL'];q={k:v for k,v in template.items() if k not in ['Audit_Group','Scope_Pending','Code_Config_Anchor','Fitting_Receipt','Final_Context','Components']};code=fit['Binding']['Code'];runner=code['s10_runner.py'];source=self.rd.read(runner,'S10_TOLERANCE_IMPLEMENTATION').decode('utf-8')
     import ast
     values=[]
     for node in ast.walk(ast.parse(source)):
      if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='allclose' and 'reload.predict_proba' in ast.get_source_segment(source,node):values.append({kw.arg:ast.literal_eval(kw.value) for kw in node.keywords if kw.arg in ['atol','rtol']})
     need(len(values)==1 and set(values[0])=={'atol','rtol'},'No exact registered S10 reload tolerance identified; no invented tolerance permitted')
     q.update(Unit_ID=uid,Procedure_ID=u['Procedure_ID'],Compensation=u['Compensation'],Fit_Scope=u['Fit_Scope'],Repetition='NOT_APPLICABLE',Fold='NOT_APPLICABLE',Sensitivity=True,Adapter_Code=code['s10_compensation.py'],P4=a.state['P4'],Fitting_Receipt=done['Fitting_Receipt'],Audit=fit['Audit'],External=fit['Predictions'],Heldout=None,Threshold=lock['Source_Selected_Threshold'],Threshold_Evidence=fit['Threshold'],Tolerance_Implementation=runner,Components={'CALIBRATED_WITH_FINAL_BASE':{'Model':fit['Model'],'Metadata':fit['Audit'],'Commit':cp,'ATOL':values[0]['atol'],'RTOL':values[0]['rtol']}})
     self.add_request(q,'D');found.add(uid)
    except Exception as e:
     uid=locals().get('uid',row.get('Unit_ID','UNRESOLVED'));self.missing('D',uid.split('_')[0],uid,'FULL_SOURCE','','',e)
  for uid in ['CB01_TP_FULL','CB01_RM_FULL','LG01_TP_FULL','LG01_RM_FULL']:
   if uid not in found and not any(r.get('Fitting_Unit_ID')==uid for r in self.s['Rows']):self.missing('D',uid.split('_')[0],uid,'FULL_SOURCE','','','Exact registered sensitivity completion/model crosswalk unavailable; no 15-refit sensitivity schedule is assumed.')
 def internal_inventory(self):
  smap=self.s.get('Step4_Map',[]);selected=self.s.get('Step4_Selection',[])
  for sel in selected:
   proc=sel['Hierarchy_Selected_Procedure'];cohort=sel['Cohort'];model_candidates=[r for r in smap if PurePosixPath(r['Original_Source_Path']).suffix.lower() in ['.joblib','.pkl','.pickle','.cloudpickle'] and proc in str(r)]
   # Exact saved evaluation rows provide true fit identities when available. No fabricated Round_IDs.
   for name,group in [('Step4_Primary_Outer_Fold_Results.csv','E_ORIGINAL'),('Step4_Shortlist_Stability_Results.csv','E_ADDITIONAL')]:
    candidates=[r for r in smap if PurePosixPath(r['Original_Source_Path']).name==name];units=[]
    if candidates:
     hs={r['Source_SHA256'] for r in candidates}
     try:
      need(len(hs)==1,'Multiple non-identical saved internal result roles need exact selection')
      available=[r for r in candidates if Path(r['Original_Source_Path']).is_file()];need(len(available)==1,'Missing/ambiguous exact internal result location')
      r=available[0];rp={'Path':r['Original_Source_Path'],'SHA256':r['Source_SHA256']};resultrows=self.rd.csv(rp,'STEP4_REGISTERED_EVALUATIONS_'+group)
      for rr in resultrows:
       if rr.get('Procedure_ID')!=proc:continue
       if group=='E_ADDITIONAL' and str(rr.get('Repetition',rr.get('Outer_Repetition',''))) not in ['4','5']:continue
       unit=next((rr[k] for k in ['Fitting_Unit_ID','Outer_Unit_ID','Round_ID','Fit_ID','Unit_ID'] if rr.get(k)),None)
       rep=rr.get('Repetition',rr.get('Outer_Repetition',''));fold=rr.get('Outer_Fold',rr.get('Fold',''))
       key=(unit or '',str(rep),str(fold))
       if key not in [x[0] for x in units]:units.append((key,rp))
     except Exception as e:self.gap('STEP4_EVALUATION_IDENTITIES',e,group,required=group=='E_ORIGINAL')
    if not units:
     for rep in ([1,2,3] if group=='E_ORIGINAL' else [4,5]):
      for fold in [1,2,3,4,5]:units.append((('',str(rep),str(fold)),self.c['Step4_Source_Map']))
    for (uid,rep,fold),evidence in units:
     reason='No recorded serialized selected-procedure state found in the verified Step4 inventory.' if not model_candidates else 'Serialized candidates exist, but no exact fit-component/loader/prediction crosswalk establishes this registered internal unit. Supply that crosswalk; do not infer a match or fit.'
     self.missing(group,proc,uid,'OUTER_REFIT',rep,fold,reason)
     self.s['Rows'][-1].update(Model_Family=sel['Model_Family'],Direction_or_Internal_Cohort=cohort,Configuration=sel['Configuration'],Target_Version='IBM' if cohort=='IBM' else 'HR Primary',Compensation_Representation='HISTORICAL_NATURAL_MONTHLYINCOME_OR_SALARY',Membership_Reference=evidence,Prediction_Reference='Exact Phase9/Phase11 saved predictions via verified Step4 source inventory',Internal_Candidate_States=model_candidates,Requested_Repetition_Fold_Slot=f'{proc}: repetition {rep}, fold {fold}; not an invented fitted-unit ID')
    full=[r for r in model_candidates if re.search('FULL[_ -]?SOURCE',str(r),re.I)]
    if not full:self.s['Rows'].append(dict(Scope_Group='E_FULL_SOURCE',Procedure_ID=proc,Scope_Status='NOT_APPLICABLE_UNLESS_REGISTERED',Fit_Scope='FULL_SOURCE',Observed_Status='NOT_REGISTERED',Failure_or_Limitation_Reason='No exact full-source selected-state reference found in recorded inventory. The internal nested procedure did not automatically require one. Absence is not a predecessor failure.'))
    for candidate in full:
     p={'Path':candidate['Original_Source_Path'],'SHA256':candidate['Source_SHA256']}
     try:self.rd.read(p,'STEP4_FULL_SOURCE_CANDIDATE');status='VERIFIED_HISTORICAL_OR_OPTIONAL'
     except Exception:status='MISSING_REQUIRED_EVIDENCE'
     self.s['Rows'].append(dict(Scope_Group='E_FULL_SOURCE',Procedure_ID=proc,Scope_Status='SEPARATELY_LABELLED_CANDIDATE',Fit_Scope='UNRESOLVED_CANDIDATE_SCOPE',Artifact_Path=p['Path'],Recorded_SHA256=p['SHA256'],Observed_Status=status,Failure_or_Limitation_Reason='Full-source-labelled inventory candidate only; exact model/component/scope provenance must be supplied before inclusion.'))
 def resolved(self,q):
  if isinstance(q,dict):
   if q.get('Path') and re.fullmatch('[0-9a-f]{64}',str(q.get('SHA256',''))):return self.rd.resolved_pin(q,'INFERENCE_DEPENDENCY')
   return {k:self.resolved(v) for k,v in q.items()}
  if isinstance(q,list):return [self.resolved(x) for x in q]
  return q
 def verify(self,limit=None):
  need(self.s.get('Inventory_Done'),'Inventory must execute before interface/prediction checks');need(limit is None or type(limit) is int and limit>0,'Limit must be None or positive integer');started=0;pending=[]
  for uid,q in self.s['Requests'].items():
   fingerprint=hb(jb({'Request':q,'Environment':self.now,'Code':self.c['Code']}));previous=self.s['Results'].get(uid)
   if previous and previous['Identity']==fingerprint:
    self.rd.read(previous['Result'],'CURRENT_SAVED_CHECK');continue
   if limit is not None and started>=limit:pending.append(uid);continue
   try:
    resolved=self.resolved(q);folder=self.private/'checks'/uid/fingerprint;folder.mkdir(parents=True,exist_ok=True)
    request={**resolved,'Mode':'INTERFACE_ONLY' if uid in self.s['Reuse'] else 'RECONSTRUCT','Output_Folder':str(folder),'Anchor':fingerprint,'Worker_Code':self.c['Code']}
    req=save(folder/'Request.json',request);log=folder/'Worker.log';print('Checking',uid,request['Mode'],'no fitting',flush=True)
    if (folder/'Result.json').exists():resultpin=pin(folder/'Result.json')
    else:
     with log.open('xb') as f:p=subprocess.run([sys.executable,self.c['Code']['rs0_predict.py']['Path'],req['Path']],stdout=f,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
     need((folder/'Result.json').is_file(),'Worker did not save a result; preserve log '+str(log));resultpin=pin(folder/'Result.json')
    result=self.rd.obj(resultpin,'NEW_INTERFACE_OR_PREDICTION_CHECK');need(result['Anchor']==fingerprint,'Worker identity differs');self.s['Results'][uid]={'Identity':fingerprint,'Result':resultpin,'Status':result['Status']}
   except Exception as e:
    resultpin=save(self.private/'identity_errors'/(uid+'_'+fingerprint+'.json'),{'Anchor':fingerprint,'Unit_ID':uid,'Status':'BLOCKED','Classification':'MISSING_REQUIRED_EVIDENCE','Reason':safe(e),'Streams':[],'New_Model_Fits':0});self.s['Results'][uid]={'Identity':fingerprint,'Result':resultpin,'Status':'BLOCKED'}
   started+=1;self.flush()
  self.s['Pending']=pending;self.s['Checks_Attempted']=not pending;self.flush();print('Remaining verification units:',len(pending),'Successful prior prediction checks were not repeated.')
 def reports(self,emit=True):
  reuse=[];streams=[];actual={}
  for uid,v in self.s['Results'].items():actual[uid]=self.rd.obj(v['Result'],'CURRENT_RESULT_FOR_REPORT')
  for uid,q in self.s['Requests'].items():
   r=actual.get(uid,{});prior=self.s['Reuse'].get(uid);resultpin=self.s['Results'].get(uid,{}).get('Result')
   if prior:
    rr=prior['Result'];reuse.append({'Fitting_Unit_ID':uid,'Prior_Check_Reference':prior['Pin'],'What_It_Demonstrated':prior['Meaning'],'Current_Dependencies_Hash_Rechecked':True,'Prediction_Verification_Mode':'REUSED_VERIFIED_EVIDENCE','Current_Interface_Status':r.get('Status','NOT_RUN'),'Current_Interface_Reference':resultpin})
    for x in rr.get('Streams',[]):streams.append({'Scope_Group':q['Audit_Group'],'Procedure_ID':q['Procedure_ID'],'Fitting_Unit_ID':uid,'Verification_Mode':'REUSED_VERIFIED_EVIDENCE','Check_Reference':prior['Pin'],**x})
   else:
    for x in r.get('Streams',[]):streams.append({'Scope_Group':q['Audit_Group'],'Procedure_ID':q['Procedure_ID'],'Fitting_Unit_ID':uid,'Verification_Mode':'NEWLY_EXECUTED_CHECK','Check_Reference':resultpin,**x})
   for row in self.s['Rows']:
    if row.get('Fitting_Unit_ID')!=uid:continue
    row.update(Observed_Status='VERIFIED_AVAILABLE' if r.get('Status')=='PASS' else r.get('Classification','NOT_RUN'),Failure_or_Limitation_Reason=safe(r.get('Reason','Check not executed' if not r else '')),Current_Interface_Check=resultpin,Explained_Component_Interface=r.get('Interface',[]),Current_Environment_Reference=self.envpin)
   if r.get('Status') not in ['PASS',None]:self.gap('MODEL_INTERFACE_OR_PREDICTION',r.get('Reason',''),q['Audit_Group'],uid,r.get('Classification','MISSING_REQUIRED_EVIDENCE'),not q['Scope_Pending'])
  for row in self.s['Rows']:
   for k in FIELDS:row.setdefault(k,'')
  mandatory=[r for r in self.s['Rows'] if r['Scope_Group'] in ['A','B','D','E_ORIGINAL']]
  executed=bool(self.s.get('Inventory_Done') and self.s.get('Checks_Attempted') and not self.s.get('Pending'))
  authority_ready=all(self.s['Authorities'].get(k,{}).get('Status')=='PASS' for k in ['PREVIOUS_PHASE0','PRIMARY_STEP5','NONLINEAR_COMPLETION','NONLINEAR_PUBLICATION_FREEZE','STEP4_COMPLETION'])
  ready=executed and authority_ready and bool(mandatory) and all(r['Observed_Status']=='VERIFIED_AVAILABLE' for r in mandatory)
  self.s['Flags']={'Revised_Scope_Audit_Executed':executed,'Confirmed_Scope_Evidence_Ready':ready,'Ready_For_Updated_Plan_Drafting':executed,'Ready_For_Explanation_Execution':False,'Scientific_Scope_Approved':False,'Step6_Plan_Frozen':False}
  if not emit:self.flush();print(json.dumps(self.s['Flags'],indent=2));self.status();return
  report=[{'Check_ID':'AUTHORITY_'+k,**v} for k,v in self.s['Authorities'].items()]+[{'Check_ID':k,'Status':str(v),'Meaning':'Availability audit only; explanation execution not released'} for k,v in self.s['Flags'].items()]
  payload=self.out/'payload';payload.mkdir(exist_ok=True)
  pins={}
  for name,rr,columns in [('Evidence_Bindings',self.s['Bindings'],()),('Model_Availability',self.s['Rows'],FIELDS),('Reuse_Crosswalk',reuse,('Fitting_Unit_ID','Prior_Check_Reference')),('Prediction_Verification',streams,('Fitting_Unit_ID','Population','Stream','N','Status')),('Gaps',self.s['Gaps'],()),('Verification_Report',report,('Check_ID','Status'))]:pins[name]=table(payload/f'Step6_Revised_Scope_{name}_v1.csv',rr,columns)
  pins['Environment']=save(payload/'Step6_Revised_Scope_Environment_v1.json',{'Final_Audit_Runtime':self.now,'Exact_Probe':self.envpin,'Per_Unit_Actual_Imported_Environments':'Referenced by private immutable result records; safe aggregate import versions only in interface results','Package_Installation_Performed':False})
  for p in self.c['Code'].values():put(payload/'code'/Path(p['Path']).name,Path(p['Path']).read_bytes())
  save(payload/'Configuration.json',self.c);self.s['Report_Pins']=pins;self.flush();print(json.dumps(self.s['Flags'],indent=2))
 def package(self):
  final=self.out/'external/Step6_Revised_Scope_Handoff_Receipt_v1.json'
  if final.exists():self.status();return
  if not self.s.get('Report_Pins'):self.reports()
  payload=self.out/'payload'
  if not self.s.get('Payload_Manifest'):
   members=sorted(p for p in payload.rglob('*') if p.is_file() and p.name not in ['Step6_Revised_Scope_Artifact_Inventory_v1.csv','Payload_SHA256.json']);inv=table(payload/'Step6_Revised_Scope_Artifact_Inventory_v1.csv',[{'Member_Path':str(p.relative_to(payload)).replace('\\','/'),**pin(p)} for p in members]);members=sorted(p for p in payload.rglob('*') if p.is_file() and p.name!='Payload_SHA256.json')
   manifest={'Scope':'Payload files finalized before hashing; inventory excludes itself; this hash list excluded from its own scope','Members':[{'Member_Path':str(p.relative_to(payload)).replace('\\','/'),'Bytes':p.stat().st_size,'SHA256':pin(p)['SHA256']} for p in members]};self.s['Payload_Manifest']=put(payload/'Payload_SHA256.json',jb(manifest));self.s['Payload_Inventory']=inv;self.flush()
  else:manifest=self.rd.obj(self.s['Payload_Manifest'],'SEALED_PAYLOAD_MANIFEST');inv=self.s['Payload_Inventory'];members=[payload/x['Member_Path'] for x in manifest['Members']]
  archive=self.out/'archives'/(self.c['Run_ID']+'_Review.zip');archive.parent.mkdir(exist_ok=True)
  if not archive.exists():
   temporary=archive.with_name('.pending_'+uuid.uuid4().hex+'.zip')
   with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as z:
    for p in members:z.write(p,str(p.relative_to(payload)).replace('\\','/'))
    z.write(payload/'Payload_SHA256.json','Payload_SHA256.json')
   os.replace(temporary,archive)
  with zipfile.ZipFile(archive) as z:
   need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ZIP CRC/duplicate failure');need(set(z.namelist())=={x['Member_Path'] for x in manifest['Members']}|{'Payload_SHA256.json'},'ZIP required member coverage differs')
   for x in manifest['Members']:
    pp=PurePosixPath(x['Member_Path']);need(not pp.is_absolute() and '..' not in pp.parts and '\\' not in str(pp),'Unsafe ZIP path');b=z.read(x['Member_Path']);need(len(b)==x['Bytes'] and hb(b)==x['SHA256'],'ZIP member readback differs')
  prev=self.s.get('Prior_Receipt',{}).get('Final_Progress_Register');progress=self.rd.csv(prev,'PRIOR_PROGRESS') if prev else []
  progress.append({'Phase':'S6-0 REVISED SCOPE','Run_ID':self.c['Run_ID'],'Status':'AUDIT_EXECUTED_WITH_GAPS' if self.s['Flags']['Revised_Scope_Audit_Executed'] and not self.s['Flags']['Confirmed_Scope_Evidence_Ready'] else 'AUDIT_EXECUTED' if self.s['Flags']['Revised_Scope_Audit_Executed'] else 'DIAGNOSTIC_INCOMPLETE','Explanation_Execution':False})
  pp=table(self.out/'external/Step6_Phase_Progress_Register_Revised_Scope_v1.csv',progress)
  receipt={'Run_ID':self.c['Run_ID'],**self.s['Flags'],'Authorities':self.s['Authorities'],'Reports':self.s['Report_Pins'],'Artifact_Inventory':inv,'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Progress_Successor':pp,'No_Model_Fits':True,'No_SHAP_or_Domain_Classifier':True,'Scope_Decisions_Pending':['CB02/CB04 inclusion','Internal 15 versus 25 refits','Detailed Step6 specification and explainer compatibility'],'Private_Evidence':'Models, predictions, inputs, employee IDs and private request/result files excluded from compact ZIP; exact restricted references retained in reports.'};rp=save(final,receipt)
  delivery=save(self.out/'external/Step6_Revised_Scope_External_Delivery_Receipt_v1.json',{'Run_ID':self.c['Run_ID'],'Receipt':rp,'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Ready_For_Explanation_Execution':False});save(self.bind/'Step6_Revised_Scope_Handoff_Pointer_v1.json',{'Receipt':rp,'Delivery':delivery});self.status()
 def status(self):
  print('AUTHORITATIVE PREDECESSORS');print(json.dumps(self.s.get('Authorities',{}),indent=2))
  print('EXPECTED / AVAILABLE UNITS BY SCOPE GROUP (components counted separately)')
  for group,expected in [('A',64),('B',64),('C',32),('D',4),('E_ORIGINAL',30),('E_ADDITIONAL',20)]:
   rows=[r for r in self.s['Rows'] if r.get('Scope_Group')==group];actual={r['Fitting_Unit_ID'] for r in rows if r.get('Fitting_Unit_ID') and r.get('Artifact_Path')};verified={r['Fitting_Unit_ID'] for r in rows if r.get('Fitting_Unit_ID') and r.get('Observed_Status')=='VERIFIED_AVAILABLE'}
   print(group,{'Expected_Availability_Slots':expected,'Recorded_Units_With_States':len(actual),'Verified_Units':len(verified),'Serialized_Components':sum(bool(r.get('Artifact_Path')) for r in rows),'Unique_Employees':'Separate saved N/ID-order hashes in prediction-verification table; never summed across refits.'})
  print('Reused prediction-check units:',len(self.s['Reuse']),'New isolated interface/reconstruction attempts:',len(self.s['Results']),'Pending:',len(self.s.get('Pending',[])))
  print('Gaps, blockers and scope decisions:',json.dumps(self.s['Gaps'],indent=2));print('FINAL FLAGS',json.dumps(self.s.get('Flags',{}),indent=2))
  for p in sorted((self.out/'external').glob('*')):print(json.dumps(pin(p)))
  for p in sorted((self.out/'archives').glob('*.zip')):print('REVIEW ZIP',json.dumps(pin(p)))
  print('Bindings:',str(self.bind),'Outputs:',str(self.out/'payload'));print('STOP after Phase 0. Do not run explanations, fit models, or freeze the revised plan.')
def main(request_path):
 r=json.loads(Path(request_path).read_bytes());cfg=r['Configuration'];out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];lock=out/'Active_Worker.lock';lock.parent.mkdir(parents=True,exist_ok=True)
 try:
  with lock.open('x') as f:f.write(json.dumps({'PID':os.getpid(),'Request':str(request_path)}))
 except FileExistsError:raise RuntimeError('Existing worker lock; inspect the recorded PID before any separate recovery. Never start simultaneous workers.')
 try:
  o=Audit(cfg);mode=r['Mode']
  if mode!='status':need(not (out/'external/Step6_Revised_Scope_Handoff_Receipt_v1.json').exists(),'Issued run is immutable; use status or a versioned successor')
  if o.s.get('Report_Pins') and mode in ['authority','inventory','verify','reports','review']:raise ValueError('Reports are sealed for delivery; resume package/status only, or create a successor.')
  getattr(o,{'authority':'authority_stage','inventory':'inventory','verify':'verify','reports':'reports','review':'reports','package':'package','status':'status'}[mode])(**({'limit':r.get('Max_New_Units')} if mode=='verify' else {'emit':False} if mode=='review' else {}));o.flush()
 except Exception as e:
  (out/'private').mkdir(exist_ok=True);save(out/'private'/('Launcher_Failure_'+uuid.uuid4().hex+'.json'),{'Reason':safe(e),'Traceback':traceback.format_exc()});print('STOP:',safe(e),flush=True);raise
 finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main(sys.argv[-1])
