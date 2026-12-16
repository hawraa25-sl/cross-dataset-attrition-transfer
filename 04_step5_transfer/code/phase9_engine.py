"""Frozen Phase9: four read-only parents and eight fixed-parent-C sensitivities."""
from phase7_common import *
import base64,sys,copy,platform,importlib.metadata as md,zipfile,traceback,types,importlib.util
from phase7_engine import MainTransfer
from phase8_engine import Phase8
from phase8_metrics import metrics,compare,PROB,CLASS

CHECKS={
'P9_AUTHORITY':'Frozen v5, completed Phase8, released relocation and Phase4/5, exact environment and inputs',
'P9_PARENTS_MATRIX':'Four verified full-source parents; eight registered matched-C/seed/membership roles',
'P9_COMPATIBILITY':'Synthetic domain routing, heldout covariates, ties, invalid identities and immutable source preprocessing',
'P9_EXECUTION':'Eight full-source sensitivity scopes; six atomic components and21 base fits each; no C search',
'P9_FIT_ISOLATION':'Observed training membership, threshold-heldout exclusion and permitted fixed transductive covariates',
'P9_PREDICTIONS_METRICS':'Own source thresholds, pre-label locks, twelve saved-result reconstructions and employee pairing',
'P9_UNCERTAINTY':'Released employee bootstrap, exact Phase8 draws, paired multiplicities and invalid-draw rules',
'P9_C5':'All eight unrounded calibrated comparisons, supported signed TPR-disparity changes and complete carry-forward scope',
'P9_PRESENTATION':'Saved result-linked twelve-combination tables and eight matched contrasts, threshold/confusion figures',
'P9_PRESERVATION':'Original parent, historical input, released code and membership hashes unchanged',
'P9_OUTPUT_READBACK':'Required versioned artifacts, receipts and hashes read back; no omitted branches'}

class Phase9(MainTransfer):
 def __init__(self,project,spec,modules,resume='',retry=(),fixture=False,path_map=None):
  self.project=Path(project);self.delivery_spec=spec;self.modules=modules;self.fixture=fixture;self.path_map=path_map or {};self.retry=set(retry);self.originals={};self.sources={};self.rows={};self.public=[];self.private=set();self.receipts={};self.failed={};self.session_base_fits=0;self.session_reused_scopes=0;self.session_new_scopes=0;self.finished=False
  self.delivery_identity=digest(spec)
  for k,b in modules.items():need(hb(b)==spec['Modules'][k]['SHA256'],'Executing code hash conflict '+k)
  pointer=self.project/'02_transfer_governance/Step5_Phase9_Execution_Pointer_v1.json'
  root=Path(resume) if resume else Path(json.loads(pointer.read_bytes())['Run_Folder']) if pointer.is_file() else None
  if root:
   need(root.resolve().is_relative_to((self.project/'14_step5_verification').resolve()),'Exact P9 resume must be within14_step5_verification')
   started=json.loads((root/'Run_Started.json').read_bytes());need(started['Specification_SHA256']==self.delivery_identity,'Incompatible Phase9 resume; preserve run and inspect differences, no auto restart');self.id=started['Run_ID'];self.paths={k:Path(v) for k,v in started['Folders'].items()}
  else:
   self.id='P9_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
   folders={'source':'05_source_model_refitting','result':'08_compensation_sensitivity','compensation':'04_compensation_transformations','calibration':'10_calibration_and_thresholds','verification':'14_step5_verification','governance':'02_transfer_governance'}
   self.paths={k:self.project/v/self.id for k,v in folders.items()}
   for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
   atomic(self.paths['verification']/'Run_Started.json',jb({'Run_ID':self.id,'Specification_SHA256':self.delivery_identity,'Folders':self.paths,'Fixture_Only':fixture,'Permitted_New_Fits':'C01-C08 full-source only'}));atomic(pointer,jb({'Run_Folder':str(self.paths['verification']),'Run_ID':self.id,'Specification_SHA256':self.delivery_identity}))
  self.out=self.paths['verification'];self.finished=(self.out/'Final_Receipt.json').is_file()
  for name,b in modules.items():self.put('code/'+name+'.py',b,public=True)
  self.put('code/Phase9_Specification.json',jb(spec),public=True);request=base64.b64decode(spec['Request_Base64']);need(hb(request)==spec['Request_SHA256'],'Request hash conflict');self.put('code/User_Phase9_Request.txt',request,public=True)
  fp=self.out/'Active_Scope_Failures.json';self.failed=json.loads(fp.read_bytes()) if fp.is_file() else {}
  if not self.finished:self.flush()
  print('Phase9 run:',self.out,'\nScope:4 reused +8 full-source sensitivities; no outer sensitivities or Phase10.',flush=True)
 def path(self,p):
  p=str(p)
  if self.fixture:return Path(self.path_map.get(p,p))
  if hasattr(self,'relocation'):
   old,new=self.relocation
   if p.startswith(old+'/'):p=new+p[len(old):]
  return Path(p)
 def extra(self,role):p=self.delivery_spec['Extra_Controls'][role];return self.bound(p['Path'],p['SHA256'],role)
 def flush(self):
  rows=[]
  for k,title in CHECKS.items():
   r=self.rows.get(k,{});p=r.get('Evidence',{});rows.append({'Check_ID':k,'Domain':'PHASE9_COMPENSATION','Check':title,'Status':r.get('Status','NOT_RUN'),'Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Failure_Reason':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_File':p.get('Path',''),'Evidence_SHA256':p.get('SHA256','')})
  for k in ['PHASE10_TARGET_AB_EXTENSION','BROADER_FAIRNESS_AND_BLIND_FITS','ABLATIONS_OTHER_FAMILIES_REPEATS','FINAL_VERIFICATION']:
   rows.append({'Check_ID':k,'Domain':'LATER_SEPARATE','Check':k,'Status':'NOT_RUN','Observed':'Not executed by Phase9','Failure_Reason':'Excluded from Phase9 completion','Evidence_File':'','Evidence_SHA256':''})
  atomic(self.out/'Step5_Verification_Report.csv',csvbytes(rows))
 def authority(self):
  need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Mounted Google Colab required')
  # Reuse the audited read-only authority validator, in a NEW Phase9 evidence directory.
  a=Phase8.__new__(Phase8);a.root=self.project;a.spec=self.delivery_spec['Phase8_Authority_Specification'];a.fixture=self.fixture;a.path_map=self.path_map;a.inputs={};a.public=set();a.private=set();a.crosswalk=[];a.out=self.out/'authority';a.out.mkdir(exist_ok=True);a.paths={k:a.out for k in ['verification','governance','strict','expanded','calibration','reporting']}
  Phase8.authority(a);self.authority_reader=a;self.relocation=a.relocation;self.spec=a.p7spec;self.p5_binding=a.p5_binding;self.u=a.u;self.members=a.members;self.met=a.frozen_metrics;self.p7inventory=a.inv;self.originals.update({p:r['Observed_SHA256'] for p,r in a.inputs.items()});self.public.extend(a.public)
  self.p8summary=json.loads(self.extra('P8_SUMMARY'));report=readcsv(self.extra('P8_REPORT'));need(self.p8summary['Phase8_Complete'] and not self.p8summary['Phase9_Executed'] and len([r for r in report if r['Domain']=='PHASE8_EVALUATION' and r['Status']=='PASS'])==10,'Completed Phase8 evidence conflict')
  self.prior_progress=self.extra('P8_PROGRESS');progress=readcsv(self.prior_progress);need(len(progress)==13 and all(r['Status'].startswith('COMPLETE') for r in progress[:8]),'Progress not complete throughPhase8')
  p8inv=readcsv(self.extra('P8_INVENTORY'));self.p8inv={r['Exact_Path']:r for r in p8inv}
  for role in ['P8_FRAMES','P8_DRAWS']:
   p=self.delivery_spec['Extra_Controls'][role];need(self.p8inv[p['Path']]['SHA256']==p['SHA256'],'Phase8 draw inventory identity conflict');self.extra(role)
  self.p4=json.loads(self.control('P4_BINDING'));need(self.p4['Status']=='RELEASED_PHASE4_REPAIR','Historical failed compensation adapter cannot be used')
  for phase,count in [('P2',11),('P3',10),('P4',14),('P5',10)]:
   rs=readcsv(self.control(phase+'_REPORT'));need(len(rs)==count and all(r['Status']=='PASS' for r in rs),'Prior mandatory evidence incomplete '+phase)
  env=json.loads(self.control('D0_ENVIRONMENT'));actual={k:md.version(k) for k in env['Pinned_Packages']};drift={k:[v,actual[k]] for k,v in env['Pinned_Packages'].items() if actual[k]!=v}
  if sys.version.split()[0]!=env['Python'].split()[0]:drift['Python']=[env['Python'],sys.version]
  self.put('Actual_Phase9_Environment.json',jb({'Python':sys.version,'Platform':platform.platform(),'Packages':actual,'Drift':drift,'Synthetic_Fixture_Only_Exemption':self.fixture}),public=True);need(self.fixture or not drift,'Pinned environment differs; no fitting or silent installs: '+str(drift))
  cfg=json.loads(self.control('D0_MODEL_CONFIG'));self.lrsettings=cfg['LR'];self.grids=cfg['C_Grids'];need(self.lrsettings=={'penalty':'l2','solver':'lbfgs','max_iter':5000,'class_weight':None,'tol':1e-4,'fit_intercept':True},'Frozen LR settings conflict')
  need(cfg['Calibration']=={'method':'sigmoid','ensemble':False,'folds':3} and cfg['Threshold']=={'comparison':'>=','criterion':'MCC','folds':4,'ties':'higher cutoff'} and cfg['n_jobs']==cfg['threadpool_limit']==1,'Frozen calibration/threshold/compute conflict')
  self.inputs={r['Input_Role']:r for r in readcsv(self.control('INPUT_MANIFEST'))};self.target=a.targets;self.allroles=a.experiments;self.seeds=readcsv(self.control('SEED_REGISTER'));self.canonical=[r['Canonical input'] for r in readcsv(self.control('FEATURE_REGISTER'))];need(self.canonical==['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'],'Canonical input schema conflict')
  self.memberpin=self.p5_binding['Memberships'];self.layer_names={'INNER','THRESHOLD','FINAL_CALIBRATION'}|{'THRESHOLD_CALIBRATION_'+str(k) for k in range(4)};self.data_paths={}
  for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','Marital_Status_Mapping_Table_v1.csv','CORRECTION_REGISTRATION']:
   pin=self.inputs[role];self.bound(pin['Path'],pin['Recorded_SHA256'],role);self.data_paths[role]=self.path(pin['Path'])
  self.marital=readcsv(self.data_paths['Marital_Status_Mapping_Table_v1.csv'].read_bytes());self._features={};self._source={}
  implbytes=self.bound(self.p4['Implementation']['Path'],self.p4['Implementation']['SHA256'],'RELEASED_PHASE4_IMPLEMENTATION');p=self.put('code/Released_Phase4_Features.py',implbytes,public=True);self.impl=self.module(p,self.p4['Import_Module_Key'],'step5_p7_verified_features')
  self.reference_maps=self.impl.read_registered_reference_pairs(self.p4['Registered_References']) if not self.fixture else self.fixture_references()
  for d,meta in self.p4['Registered_References'].items():
   self.bound(meta['Path'],meta['SHA256'],'REFERENCE_'+d)
   for configuration in ['Strict','Expanded']:
    frame=self.features(d,configuration);reference=dict(dict(self.reference_maps)[d]);need(set(frame.index)==set(reference),'Active monthly-pay reference population differs '+d)
    np.testing.assert_allclose(frame.Compensation_Raw_Monthly.to_numpy(float),np.array([reference[i] for i in frame.index]),rtol=1e-12,atol=1e-12)
  self.rt=self.module(self.out/'code/phase9_runtime.py','step5_p9_runtime_'+self.delivery_spec['Modules']['phase9_runtime']['SHA256'][:16]);self.scope_module=self.module(self.out/'code/phase9_scope.py','step5_p9_scope_'+self.delivery_spec['Modules']['phase9_scope']['SHA256'][:16])
  self.put('Authority_Input_Identities.json',jb(self.sources),public=True)
  return {'Plan_SHA256':self.delivery_spec['Plan_SHA256'],'Relocation':self.relocation,'Phase8':'Verified completed exact run','Reference_N':{'IBM':1470,'HR':311},'Environment_Drift':drift,'Predictive_Fits':0}
 def fixture_references(self):
  # Synthetic test harness only; still use released hash/N/ID/pay validation.
  original=self.impl.Path
  class RedirectPath:
   def __new__(_,p):return self.path(p)
  self.impl.Path=RedirectPath
  try:return self.impl.read_registered_reference_pairs(self.p4['Registered_References'])
  finally:self.impl.Path=original
 def parents_matrix(self):
  a=self.authority_reader;self.parents={};self.frames_data={};self.scopes=[];full={s['Fit_Unit_ID']:s for s in a.scopes if s['Fit_Scope']=='FULL_SOURCE'};self.parent_scopes={}
  for pid in ['P01','P02','P03','P04']:
   scope=copy.deepcopy(full[pid]);p=self.delivery_spec['Phase8_Authority_Specification']['Project']+'/14_step5_verification/'+self.delivery_spec['Phase8_Authority_Specification']['P7_Run']+'/scopes/'+pid+'.json';r=json.loads(a.invbytes(p));self.originals[str(a.physical(p))]=sha(a.physical(p))
   need(r['Status']=='VERIFIED_COMPLETE' and r['Technical_Checks'] and all(r['Technical_Checks'].values()),'Parent incomplete '+pid)
   for k,v in scope.items():need(str(r['Scope'][k])==str(v),'Parent/matrix mismatch '+pid+' '+k)
   for key in ['Procedure','External_Master','External_Evaluation','Metrics_File','Component_Index','Lock']:
    if not r.get(key):continue
    pin=r[key];need(a.inv[pin['Path']]['SHA256']==pin['SHA256'],'Parent inventory conflict');self.bound(pin['Path'],pin['SHA256'],'PARENT_'+pid+'_'+key)
   if pid=='P01':
    pc=json.loads(self.control('P6_CONFIG'));selection=json.loads(self.control('P6_SELECTED_C'));need(pc['LR']==self.lrsettings and pc['LR_Seed']==int(scope['LR_Seed']) and selection['Selected_C']==r['Selected_C'] and pc['Memberships']==self.memberpin,'P01 actual settings evidence conflict')
    index=json.loads(self.control('P6_CHECKPOINT_INDEX'))
    for component in ['FINAL_RAW','FINAL_CALIBRATED']:
     ent=index[component];commit=json.loads(self.bound(str(Path(ent['Attempt'])/'Commit.json'),ent['Commit_SHA256'],'P01_COMMIT_'+component));pin=next(p for p in commit['Files'] if p['Path'].endswith('Unit_Metadata.json'));m=json.loads(self.bound(pin['Path'],pin['SHA256'],'P01_ACTUAL_PARAMETERS'));need(m['Actual_Final_Base_LR_State']['Parameters']=={'C':float(r['Selected_C']),'random_state':int(scope['LR_Seed']),**self.lrsettings},'Actual P01 fitted settings conflict')
   else:
    index=json.loads(self.bound(r['Component_Index']['Path'],r['Component_Index']['SHA256'],'PARENT_INDEX'))
    for component in ['FINAL_RAW','FINAL_CALIBRATED']:
     ent=index[component];commit=json.loads(self.bound(str(Path(ent['Attempt'])/'commit.json'),ent['Commit_SHA256'],'PARENT_COMMIT'));pin=next(p for p in commit['Files'] if p['Path'].endswith('data.json.gz'));m=json.loads(gzip.decompress(self.bound(pin['Path'],pin['SHA256'],'PARENT_ACTUAL_PARAMETERS')))['Meta'];need(m['Actual_LR']['Parameters']=={'C':float(r['Selected_C']),'random_state':int(scope['LR_Seed']),**self.lrsettings} and m['Converged'],'Parent fitted LR settings conflict')
   records=self.members[scope['Membership_Group']];train=next(v for v in records if v['Layer']=='INNER')['Parent_IDs'];scope.update(Train_IDs=train,Heldout_IDs=[],Train_N=len(train),Heldout_N=0,LR_Seed=int(scope['LR_Seed']),s=int(scope['s']),Representation='source_rank',Parent_Procedure_ID='',Parent_Receipt=ref(a.physical(p)))
   need(digest(sorted(train))==self.target[scope['Source_Cohort']]['Eligible_ID_Set_SHA256'],'Parent source membership cohort conflict');self.parent_scopes[pid]=scope;self.parents[pid]=r
   frame=pd.read_csv(io.BytesIO(self.bound(r['External_Evaluation']['Path'],r['External_Evaluation']['SHA256'],'PARENT_EVALUATION')),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');self.validate_evaluation(scope,frame,r);self.frames_data[(pid,'EXTERNAL')]=frame
  self.newroles=[r for r in self.allroles if r['Fit_ID'] in ['C'+str(i).zfill(2) for i in range(1,9)]];need(len(self.newroles)==8,'Exact C01-C08 register missing/duplicated')
  matrix=[]
  for r in sorted(self.newroles,key=lambda r:r['Fit_ID']):
   cid=r['Fit_ID'];pid='P'+str((int(cid[1:])+1)//2).zfill(2);rep='raw' if int(cid[1:])%2 else 'transductive';p=self.parent_scopes[pid];parent=self.parents[pid]
   need(r['Fixed_C_Parent']==pid and r['Representation']==rep and r['C_Rule']=='REUSE_SELECTED_PARENT' and r['Scope']=='FULL_SOURCE','Frozen compensation role conflict '+cid)
   need(r['Cohort']==p['Source_Cohort'] and r['Feature_Configuration']==p['Configuration'] and r['Membership_Group']==p['Membership_Group'] and int(r['s'])==100 and int(r['Alternative_Offset'])==0,'Parent/source/configuration/membership/seed mismatch '+cid)
   need(json.loads(r['Columns'])==(self.canonical[:4] if p['Configuration']=='Strict' else self.canonical),'Sensitivity feature order differs')
   expected={'INNER':51100,'THRESHOLD':54100,'FINAL_CALIBRATION':57100,**{'THRESHOLD_CALIBRATION_'+str(k):57000+k for k in range(4)},'LR_INITIALIZATION':53100};actual={v['Component']:int(v['Seed']) for v in self.seeds if v['Fit_ID']==cid};need(actual==expected,'Frozen seed schedule differs '+cid)
   rows=self.members[r['Membership_Group']];need(len(rows)==23,'Missing registered membership layer')
   for layer in self.layer_names:
    ls=sorted([v for v in rows if v['Layer']==layer],key=lambda v:v['Fold_Zero_Based']);need(len(ls)==(4 if layer in ['INNER','THRESHOLD'] else 3),'Layer fold count mismatch '+layer)
    pa=ls[0]['Parent_IDs'];seen=[]
    for v in ls:
     tr,va=set(v['Train_IDs']),set(v['Validation_IDs']);need(not tr&va and tr|va==set(pa) and set(pa)<=set(p['Train_IDs']) and v['Seed']==expected[layer] and not v['Source_Held_Out_IDs'],'Membership containment/coverage/seed conflict');seen+=v['Validation_IDs']
    need(Counter(seen)==Counter(pa),'Membership validation coverage differs')
   s=copy.deepcopy(p);s.update(Fit_Unit_ID=cid,Procedure_ID=cid,Representation=rep,Parent_Procedure_ID=pid,Fixed_C=float(parent['Selected_C']),Parent_Selected_Candidate_ID=parent['Selected_Candidate_ID']);self.scopes.append(s);matrix.append({**self.public_scope(s),'Seeds':json.dumps(actual),'Execution':'NEW_FULL_SOURCE_21_BASE_FITS_NO_SEARCH'})
  matrix=[{**self.public_scope(s),'Fixed_C':self.parents[pid]['Selected_C'],'Execution':'REUSE_VERIFIED_P7_NO_FIT'} for pid,s in self.parent_scopes.items()]+matrix
  self.put('Phase9_Execution_Matrix.csv',csvbytes(matrix),public=True);self.identity=digest({'Code':self.delivery_identity,'Inputs':self.originals,'Parents':self.parents,'Matrix':matrix});self.put('Pretraining_Phase9_Configuration.json',jb({'Identity':self.identity,'LR':self.lrsettings,'Matrix':matrix,'P4_Binding':self.spec['Controls']['P4_BINDING'],'Fixed_Reference_Maps':self.p4['Registered_References'],'Memberships':self.memberpin,'No_Search':True,'Scope':'8 full-source sensitivities only; no source-rank refitting','Raw_Monthly':'Active compensation unchanged; HR already Salary/12; no currency equivalence implied'}),public=True)
  return {'Reused_Parents':4,'New_Full_Source_Scopes':8,'Outer_Sensitivity_Refits':0,'Planned_Components':48,'Planned_Base_LR_Fits':168,'Configuration_Bound_Before_Fitting':True}
 def validate_evaluation(self,s,f,r):
  target=self.target[s['External_Cohort']];need(f.index.is_unique and len(f)==int(target['Eligible_N']) and set(f.Observed_Target)=={0,1},'Evaluation counts/IDs/labels differ')
  need(digest(sorted(f.index.tolist()))==target['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(y)) for i,y in f.Observed_Target.items()))==target['Target_ID_Label_SHA256'],'Evaluation employee/target identity differs')
  for col in ['Uncalibrated_Probability','Calibrated_Probability']:need(np.isfinite(f[col]).all() and f[col].between(0,1).all(),'Invalid saved probabilities')
  need(f.Selected_C.eq(r['Selected_C']).all() and f.Selected_Source_Threshold.eq(r['Source_Threshold']).all() and np.array_equal(f.Predicted_Class.to_numpy(int),(f.Calibrated_Probability>=r['Source_Threshold']).to_numpy(int)),'Source C/threshold/class transfer differs')
 def result_role(self,s):return 'result'
 def prediction_records(self,s,*args,**kwargs):
  rows=MainTransfer.prediction_records(self,s,*args,**kwargs)
  for r in rows:r.update(Parent_Procedure_ID=s['Parent_Procedure_ID'],Compensation_Representation=s['Representation'])
  return rows
 def progress(self,s,stage):
  obj={'Run_ID':self.id,'Procedure_ID':s['Procedure_ID'],'Parent':s['Parent_Procedure_ID'],'Representation':s['Representation'],'Stage':stage,'Completed_New_Scopes':len(self.receipts),'Required_New_Scopes':8,'Session_Base_Fits':self.session_base_fits};atomic(self.out/'Live_Progress.json',jb(obj));print(s['Fit_Unit_ID'],s['Representation'],stage,'| completed',len(self.receipts),'/8',flush=True)
 def execute_sensitivities(self):
  need(all(self.rows.get(k,{}).get('Status')=='PASS' for k in ['P9_AUTHORITY','P9_PARENTS_MATRIX','P9_COMPATIBILITY']),'Pretraining checks must pass')
  for s in self.scopes:
   try:
    if self.load_receipt(s):continue
    self.rt.REPRESENTATION=s['Representation'];self.rt.REFERENCE_MAPS=self.reference_maps if s['Representation']=='transductive' else ()
    result=self.scope_module.SourceScope(self,s).run();self.commit_scope(s,result);self.session_new_scopes+=1
   except Exception as exc:
    self.failed[s['Fit_Unit_ID']]=str(exc);atomic(self.out/'Active_Scope_Failures.json',jb(self.failed));atomic(self.out/'failures'/(s['Fit_Unit_ID']+'_'+uuid.uuid4().hex[:6]+'.json'),jb({'Reason':str(exc),'Traceback':traceback.format_exc()}));raise
  need(len(self.receipts)==8 and all(r['Base_Fits']==21 and r['Components']==6 for r in self.receipts.values()),'Missing sensitivity components/base fits')
  return {'Completed':8,'Reused_Primary':4,'Required_Base_Fits_In_Evidence':168,'Session_New_Base_Fits':self.session_base_fits,'C_Searches':0,'Source_Rank_Refits':0}
 def isolation(self):
  for s in self.scopes:
   r=self.load_receipt(s);need(r and r['Technical_Checks'] and all(r['Technical_Checks'].values()),'Missing/failed scope checks '+s['Fit_Unit_ID'])
   index=json.loads(self.bound(r['Component_Index']['Path'],r['Component_Index']['SHA256'],'P9_COMPONENT_INDEX'))
   need(set(index)=={'THRESHOLD_F'+str(k) for k in range(4)}|{'FINAL_RAW','FINAL_CALIBRATED'},'Unexpected C search or missing component')
   for name,ent in index.items():
    commit=json.loads(self.bound(str(Path(ent['Attempt'])/'commit.json'),ent['Commit_SHA256'],'P9_COMPONENT_COMMIT'));pin=next(p for p in commit['Files'] if p['Path'].endswith('data.json.gz'));data=json.loads(gzip.decompress(self.bound(pin['Path'],pin['SHA256'],'P9_COMPONENT_TRACE')));m=data['Meta']
    need(m['Converged'] and m['Actual_LR']['Parameters']=={'C':s['Fixed_C'],'random_state':s['LR_Seed'],**self.lrsettings},'Fixed C/settings/convergence differs')
    need(Counter(self.rt.digest(ids) for ids in m['Allowed'])==Counter(t['Train_Order_SHA256'] for t in data['Trace']),'Actual fit containment differs')
    for trace in data['Trace']:need(not set(trace['Train_IDs'])&set(m['Validation_IDs']) and set(trace['Train_IDs'])<=set(s['Train_IDs']) and trace['State']['Representation']==s['Representation'],'Threshold-heldout entered fitted source state')
  return {'Observed_Scopes':8,'Observed_Base_Fits':168,'Threshold_Heldout_In_Fitted_Preprocessing_Model_Or_Calibrator':0,'Transductive_Exception':'Only fixed own-domain unlabeled compensation maps; source-only downstream states'}
 def evaluate(self):
  result=[];self.allscopes=list(self.parent_scopes.values())+self.scopes
  for s in self.allscopes:
   pid=s['Procedure_ID'];r=self.parents[pid] if pid.startswith('P') else self.load_receipt(s)
   need(r is not None,'Missing sensitivity receipt '+pid)
   f=pd.read_csv(io.BytesIO(self.bound(r['External_Evaluation']['Path'],r['External_Evaluation']['SHA256'],'P9_SAVED_EVALUATION')),float_precision='round_trip',dtype={'External_Row_ID':str}).set_index('External_Row_ID');self.validate_evaluation(s,f,r);self.frames_data[(pid,'EXTERNAL')]=f
   if pid.startswith('C'):
    parent=self.frames_data[(s['Parent_Procedure_ID'],'EXTERNAL')];need(set(parent.index)==set(f.index) and parent.Observed_Target.sort_index().equals(f.Observed_Target.sort_index()),'Paired evaluation employees/targets differ')
    need(f.Parent_Procedure_ID.eq(s['Parent_Procedure_ID']).all() and f.Compensation_Representation.eq(s['Representation']).all(),'Sensitivity prediction provenance differs')
    lock=json.loads(self.bound(r['Lock']['Path'],r['Lock']['SHA256'],'SENSITIVITY_PREDICTION_LOCK'));need(lock['Procedure']==r['Procedure'] and lock['External_Master']==r['External_Master'] and not lock['External_Targets_Parsed'],'Label-free prediction lock differs')
   for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
    value=metrics(f.Observed_Target.to_numpy(int),f[col].to_numpy(float),r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None,self.met.diagnostic);saved=next(m for m in r['Metrics'] if m['Evaluation_Scope']=='EXTERNAL' and m['Stream']==stream);compare(value,saved);compare(value,self.met.evaluate(f.Observed_Target.to_numpy(int),f[col].to_numpy(float),r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None))
    result.append({**self.public_scope(s),'Origin':'REUSED_PHASE7_PARENT' if pid.startswith('P') else 'NEW_PHASE9_FIXED_PARENT_C','Stream':stream,'Selected_C':r['Selected_C'],'Selected_Source_Threshold':r['Source_Threshold'],'Saved_Predictions_Path':r['External_Evaluation']['Path'],'Saved_Predictions_SHA256':r['External_Evaluation']['SHA256'],**value,'Undefined_Metric_Reasons':json.dumps(value['Undefined_Metric_Reasons'])})
  need(len(result)==24,'Twelve combinations times two probability streams required');self.metrics_df=pd.DataFrame(result);self.save_table('Step5_Compensation_Sensitivity_Results.csv',self.metrics_df,'result')
  contrasts=[]
  for s in self.scopes:
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    aa=self.metrics_df[self.metrics_df.Procedure_ID.eq(s['Procedure_ID'])&self.metrics_df.Stream.eq(stream)].iloc[0];bb=self.metrics_df[self.metrics_df.Procedure_ID.eq(s['Parent_Procedure_ID'])&self.metrics_df.Stream.eq(stream)].iloc[0]
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):contrasts.append({'Procedure_ID':s['Procedure_ID'],'Parent_Procedure_ID':s['Parent_Procedure_ID'],'Representation':s['Representation'],'Configuration':s['Configuration'],'Direction':s['Direction'],'Stream':stream,'Metric':metric,'Sensitivity':aa[metric],'Source_Rank_Parent':bb[metric],'Difference':float(aa[metric]-bb[metric]) if pd.notna(aa[metric]) and pd.notna(bb[metric]) else None,'Undefined_Reason':'' if pd.notna(aa[metric]) and pd.notna(bb[metric]) else 'Required point component undefined','Comparison':'Sensitivity minus matched source-rank parent; fixed source fits'})
  self.contrasts=pd.DataFrame(contrasts);self.save_table('Phase9_Paired_Compensation_Comparisons.csv',self.contrasts,'result');return {'Combinations':12,'Streams':2,'Metric_Rows':24,'Paired_Metric_Contrasts':160,'Calibrated_Principal':True,'Principal_Representation_Changed':False}
 def save(self,relative,b,folder='verification',private=False):
  p=self.put(relative,b,folder,not private)
  if private:self.private.add(str(p))
  return p
 def save_table(self,name,df,folder='verification',logical=None):return self.save(name,df.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),folder)
 def preserve(self):
  for p,h in self.originals.items():need(Path(p).is_file() and sha(p)==h,'Prior evidence changed '+p)
  self.put('Preservation_Readback.json',jb({'Files':self.originals,'Unchanged':True,'No_Parent_Refitting':True,'Original_Folds_Regenerated':0}),public=True);return {'Files_Rehashed_Unchanged':len(self.originals),'Phase10_Executed':False}
