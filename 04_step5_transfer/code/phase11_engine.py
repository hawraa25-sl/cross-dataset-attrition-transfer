"""Phase11 only:14 registered procedures and saved-prediction fairness."""
from phase7_common import *
from phase7_engine import MainTransfer
from phase10_engine import Phase10
from phase8_metrics import metrics,compare,PROB,CLASS
import sys,copy,traceback,gzip,base64
CHECKS={'P11_AUTHORITY': 'Frozen v5/current sources, verified prior1-10, actual environment, released implementations', 'P11_GOVERNANCE': 'Researcher allocation2026-11-11, versioned successors and evidence-reconciled P01-P04 statuses', 'P11_PREREGISTRATION': 'Exact14-role scope, schema/seed/membership checks and fairness support/reference preregistration', 'P11_COMPATIBILITY': 'Synthetic source rank, source-only preprocessing, pairing and bootstrap validity', 'P11_F_FITS': 'F01-F02 registered Strict blind fits', 'P11_A_FITS': 'A01-A04 registered Expanded block ablations', 'P11_B_FITS': 'B01-B04 fixed-C1 baselines; no source search', 'P11_Z_FITS': 'Z01-Z04 source seeds+10000; bootstrap seed unchanged', 'P11_EXECUTION_ISOLATION': 'Observed schemas, C/seed compliance, threshold/calibration isolation, warnings and checkpoints', 'P11_RESULTS': 'Saved metrics/paired comparisons; completed primary results reused without refitting', 'P11_FAIRNESS_POINTS': 'Protected ID/target joins, unique support, frozen categories, suppression and existing C5 reuse', 'P11_UNCERTAINTY': 'Registered employee draws, paired conditional estimates and minimum valid rules', 'P11_FAIRNESS_VERIFICATION': 'Frozen fairness scope/support; supplementary missing refs remain counts-only', 'P11_FIGURES': 'Saved evidence-linked robustness/fairness presentation', 'P11_PRESERVATION': 'Frozen inputs, original records, prior results and existing folds rehashed unchanged', 'P11_OUTPUT_READBACK': 'Required complete reports, counts and output identities; no deferred execution'}

class Phase11(Phase10):
 def __init__(self,project,spec,modules,resume='',retry=(),fixture=False,path_map=None,force_new_pretraining=False):
  self.project=Path(project);self.delivery_spec=spec;self.modules=modules;self.fixture=fixture;self.path_map=path_map or {};self.retry=set(retry);self.originals={};self.sources={};self.rows={};self.public=[];self.private=set();self.receipts={};self.failed={};self.session_base_fits=0;self.session_reused_scopes=0;self.session_new_scopes=0;self.finished=False;self.reuse_receipts={};self.scopes=[];self.frames_data={}
  self.delivery_identity=digest(spec)
  for k,b in modules.items():need(hb(b)==spec['Modules'][k]['SHA256'],'Executing code hash conflict '+k)
  pointer=self.project/'02_transfer_governance/Step5_Phase11_Execution_Pointer_v1.json'
  root=Path(resume) if resume else Path(json.loads(pointer.read_bytes())['Run_Folder']) if pointer.is_file() else None
  if force_new_pretraining:
   need(not resume,'A preparation successor cannot also request resume')
   if root:
    prior=json.loads((root/'Run_Started.json').read_bytes());source=Path(prior['Folders']['source'])
    need(not (root/'Final_Receipt.json').exists() and not list(source.rglob('*')) and not list((root/'scopes').glob('*.json')) and not list((root/'reuse').glob('*.json')),'Preparation successor refused: existing fits/evaluations require separate recovery')
   root=None
  if root:
   need(root.resolve().is_relative_to((self.project/'14_step5_verification').resolve()),'Exact P11 resume must be within14_step5_verification')
   started=json.loads((root/'Run_Started.json').read_bytes());need(started['Specification_SHA256']==self.delivery_identity,'Incompatible Phase11 resume; preserve run and inspect differences, no auto restart');self.id=started['Run_ID'];self.paths={k:Path(v) for k,v in started['Folders'].items()}
  else:
   self.id='P11_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
   folders={'source':'05_source_model_refitting','result':'13_robustness_analysis','fairness':'11_fairness_transfer_audit','compensation':'04_compensation_transformations','calibration':'10_calibration_and_thresholds','verification':'14_step5_verification','governance':'02_transfer_governance'}
   self.paths={k:self.project/v/self.id for k,v in folders.items()}
   for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
   atomic(self.paths['verification']/'Run_Started.json',jb({'Run_ID':self.id,'Specification_SHA256':self.delivery_identity,'Folders':self.paths,'Fixture_Only':fixture,'Permitted_New_Fits':'F01-F02,A01-A04,B01-B04,Z01-Z04 full-source only'}));atomic(pointer,jb({'Run_Folder':str(self.paths['verification']),'Run_ID':self.id,'Specification_SHA256':self.delivery_identity}))
  self.out=self.paths['verification'];self.finished=(self.out/'Final_Receipt.json').is_file()
  for name,b in modules.items():self.put('code/'+name+'.py',b,public=True)
  self.put('code/Phase11_Specification.json',jb(spec),public=True);request=base64.b64decode(spec['Request_Base64']);need(hb(request)==spec['Request_SHA256'],'Request hash conflict');self.put('code/User_Phase11_Request.txt',request,public=True)
  fp=self.out/'Active_Scope_Failures.json';self.failed=json.loads(fp.read_bytes()) if fp.is_file() else {}
  if not self.finished:self.flush()
  print('Phase11 run:',self.out,'\nScope:14 registered full-source procedures plus saved-prediction fairness; no Phases12/13.',flush=True)

 def flush(self):
  rows=[]
  for k,title in CHECKS.items():
   r=self.rows.get(k,{});e=r.get('Evidence',{});rows.append({'Check_ID':k,'Domain':'PHASE11','Check':title,'Expected':'Observed frozen-method evidence; no prefilledPASS','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Status':r.get('Status','NOT_RUN'),'Evidence_File':e.get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_SHA256':e.get('SHA256','')})
  for k in ['PHASE12_INTERPRETATION','RPT_P01','RPT_P03','PHASE13_FINAL_VERIFICATION']:rows.append({'Check_ID':k,'Domain':'DEFERRED','Check':k,'Expected':'Separately authorized later execution','Observed':'Not executed by Phase11','Status':'NOT_RUN','Evidence_File':'','Comments':'Excluded from Phase11 completion','Evidence_SHA256':''})
  atomic(self.out/'Step5_Verification_Report.csv',csvbytes(rows))
 def authority(self):
  result=Phase10.authority(self)
  summary=json.loads(self.extra('P10_SUMMARY'));report=readcsv(self.extra('P10_REPORT'));need(summary['Phase10_Complete'] and summary['Run_ID']==self.delivery_spec['P10_Run'] and len([r for r in report if r['Domain']=='PHASE10_TARGET_SENSITIVITIES' and r['Status']=='PASS'])==12,'Completed Phase10 evidence conflict')
  self.prior_progress=self.extra('P10_PROGRESS');progress=readcsv(self.prior_progress);need(len(progress)==13 and all(r['Status'].startswith('COMPLETE') for r in progress[:10]),'Prior progress not complete1-10')
  self.prior_experiment_rows=readcsv(self.extra('P10_EXPERIMENT'));self.p10inventory=readcsv(self.extra('P10_INVENTORY'));self.frames_data={};self.reused={};self.scope_module=self.module(self.out/'code/phase11_scope.py','step5_p11_scope_'+self.delivery_spec['Modules']['phase11_scope']['SHA256'][:16]);self.rt=self.rank_rt;self._column_map={}
  for r in self.allroles:
   if r['Columns']:
    columns=json.loads(r['Columns']);key=r['Feature_Configuration'];need(key not in self._column_map or self._column_map[key]==columns,'Conflicting registered feature configurations');self._column_map[key]=columns
  self.put('Phase11_Verified_Authority.json',jb({'Prior_Phase10':self.delivery_spec['Extra_Controls']['P10_SUMMARY'],'Plan':self.spec['Controls']['FROZEN_PLAN'],'Frozen_Experiment_Register':self.spec['Controls']['EXPERIMENT_REGISTER'],'Current_Observed_Register':self.delivery_spec['Extra_Controls']['P10_EXPERIMENT'],'Phase_Allocation_Decision':self.delivery_spec['Decision'],'Methods_Changed':False,'Prior_Fits_To_Retrain':0}),public=True)
  return {**result,'Phase10':'Verified complete','Phase11_Allocation_Date':'2026-11-11','Decision_By':'Hawraa Slaiman','Scientific_Methods_Changed':False}
 def record_governance(self):
  self.decision_path=self.put('Step5_Phase11_Phase_Allocation_Clarification_20261111.json',jb(self.delivery_spec['Decision']),'governance',True);rows=copy.deepcopy(self.prior_experiment_rows);self.reconciliation=[]
  for r in rows:
   pid=r['Fit_ID']
   if pid in self.parents:
    verified=self.parents[pid];need(verified['Status']=='VERIFIED_COMPLETE' and all(verified['Technical_Checks'].values()),'Primary completion evidence is not verified');proof=self.parent_scopes[pid]['Parent_Receipt'];self.bound(proof['Path'],proof['SHA256'],'PRIMARY_COMPLETION_'+pid)
    evidence=[proof,verified['Procedure'],verified['External_Master'],verified['External_Evaluation'],verified['Metrics_File']]
    self.reconciliation.append({'Fit_ID':pid,'Prior_Observed_Status':r['Status'],'Reconciled_Status':'EXECUTED_VERIFIED_REUSED','Evidence':evidence,'Reason':'Reconcile stale register status with verified completed execution; no retraining','Actual_Completion_Date':'Preserved in original evidence; not reassigned to clarification date'})
    r.update(Historical_Observed_Status=r['Status'],Status='EXECUTED_VERIFIED_REUSED',Completion_Evidence_JSON=json.dumps(evidence),Execution_In_Phase11='REUSED_NO_FIT')
   if pid in self.delivery_spec['Decision']['Phase11_Fitting_Roles']:r.update(Allocated_Phase='11',Allocation_Decision_ID=self.delivery_spec['Decision']['Decision_ID'],Allocation_Decision_Date='2026-11-11',Allocation_Decision_By='Hawraa Slaiman')
   if pid in ['RPT_P01','RPT_P03']:r.update(Allocated_Phase='13',Execution_In_Phase11='DEFERRED_NOT_RUN')
  need(len(self.reconciliation)==4,'All four stale primary statuses must be reconciled');self.observed_rows=rows
  self.put('Step5_Experiment_Register_v13_Phase11_Preexecution.csv',csvbytes(rows),'governance',True);self.put('Step5_Primary_Status_Reconciliation_Phase11.json',jb(self.reconciliation),'governance',True)
  progress=readcsv(self.prior_progress);before=copy.deepcopy(progress);p=progress[10];p.update(Status='PREPARED_PHASE11_NOT_EXECUTED',Preparation_Status='Phase allocation clarified; primary execution statuses evidence-reconciled',Substantive_Model_Execution_Status='NOT_RUN',Work_Actually_Performed='Hawraa Slaiman allocated B01-B04 to Phase11 on2026-11-11;14roles registered; P01-P04 reused',Next_Action='Verify preregistered scope/memberships then execute only14Phase11 procedures and registered fairness',Evidence_Paths=str(self.decision_path),Evidence_Hashes=sha(self.decision_path));need(all(progress[i]==before[i] for i in range(13) if i!=10),'Unrelated progress phase changed');self.put('Step5_Phase_Progress_Register_v13_Phase11_Preexecution.csv',csvbytes(progress),'governance',True)
  self.put('Step5_Change_and_Deviation_Register_Phase11_Preexecution.json',jb({'Clarification':self.delivery_spec['Decision'],'Primary_Status_Reconciliation':self.reconciliation,'Recorded_UTC':self.stable_time('GOVERNANCE_RECORD'),'Record_Time_Is_Not_Decision_Time':True,'Originals_Changed':False,'Models_Retrained':0}),'governance',True)
  return {'Allocation_Decision':ref(self.decision_path),'Attributed_To':'Hawraa Slaiman','Actual_Decision_Date':'2026-11-11','Date_Precision':'DAY','Primary_Statuses_Reconciled':4,'Primary_Models_Retrained':0,'Frozen_Records_Changed':False}
 def source_data(self,cohort,config):
  X,y=MainTransfer.source_data(self,cohort,'Strict' if config.startswith('Strict') else 'Expanded');return X.loc[:,self._column_map[config]],y
 def external_features(self,s):return self.features(s['External_Domain'],'Strict' if s['Configuration'].startswith('Strict') else 'Expanded').loc[:,self._column_map[s['Configuration']]]
 def scope_matrix(self):
  chosen=self.delivery_spec['Decision']['Phase11_Fitting_Roles'];byid={r['Fit_ID']:r for r in self.allroles};self.scopes=[]
  for fid in chosen:
   r=byid[fid];domain='IBM' if r['Cohort']=='IBM' else 'HR';need(r['Cohort'] in ['IBM','HR_Primary'] and r['Representation']=='source_rank' and r['Scope']=='FULL_SOURCE','Unexpected Phase11 scientific role');base='Strict' if r['Feature_Configuration'].startswith('Strict') else 'Expanded';parents=[p for p in self.parent_scopes.values() if p['Source_Cohort']==r['Cohort'] and p['Configuration']==base];need(len(parents)==1,'Ambiguous primary comparator');parent=parents[0];columns=json.loads(r['Columns']);need(columns==self._column_map[r['Feature_Configuration']],'Column order mismatch')
   if fid.startswith('F'):need(columns==['Marital_Status','Compensation_Raw_Monthly'],'Blind removes jointly Age/Sex_Gender only')
   if fid.startswith('A'):
    removed=[c for c in self.canonical if c not in columns];need(removed in [['Department_Common','Job_Role_Position_Common'],['Satisfaction_Common','Performance_Common']],'Unregistered ablation block')
   offset=int(r['Alternative_Offset']);need(offset==(10000 if fid.startswith('Z') else 0) and r['s']=='100','Source seed schedule conflict');expected={'INNER':51100+offset,'LR_INITIALIZATION':53100+offset,'THRESHOLD':54100+offset,'FINAL_CALIBRATION':57100+offset,**{'THRESHOLD_CALIBRATION_'+str(k):57000+k+offset for k in range(4)}};registered={v['Component']:int(v['Seed']) for v in self.seeds if v['Fit_ID']==fid};need(registered==expected,'Registered seed values differ '+fid)
   members=self.members[r['Membership_Group']];root=next(v for v in members if v['Layer']=='INNER')['Parent_IDs'];X,y=self.source_data(r['Cohort'],r['Feature_Configuration']);need(set(root)==set(y.index) and set(root)==set(parent['Train_IDs']),'Registered source cohort/membership differs')
   for layer in self.layer_names:
    rows=sorted([v for v in members if v['Layer']==layer],key=lambda v:v['Fold_Zero_Based']);need(len(rows)==(4 if layer in ['INNER','THRESHOLD'] else 3),'Missing membership folds');pa=rows[0]['Parent_IDs'];seen=[]
    if layer.startswith('THRESHOLD_CALIBRATION_'):need(pa==next(v for v in members if v['Layer']=='THRESHOLD' and v['Fold_Zero_Based']==int(layer.rsplit('_',1)[1]))['Train_IDs'],'Threshold calibration nesting differs')
    else:need(pa==root,'Full-source parent order differs')
    for v in rows:
     tr,va=set(v['Train_IDs']),set(v['Validation_IDs']);need(v['Parent_IDs']==pa and v['Seed']==expected[layer] and v['Cohort']==r['Cohort'] and not v['Source_Held_Out_IDs'] and not tr&va and tr|va==set(pa) and set(pa)<=set(root),'Membership/seed/isolation differs');need(set(y.loc[v['Train_IDs']])=={0,1} and set(y.loc[v['Validation_IDs']])=={0,1},'Insufficient source fold class support');seen+=v['Validation_IDs']
    need(Counter(seen)==Counter(pa),'Validation coverage differs')
   if not fid.startswith('Z'):need(r['Membership_Group']==parent['Membership_Group'],'Matched nonalternate source partitions differ')
   need(r['C_Rule']==('FIXED_C_1' if fid.startswith('B') else 'SOURCE_ONLY_SEARCH'),'Registered C rule differs')
   if fid.startswith('B'):need(float(self.parents[parent['Procedure_ID']]['Selected_C'])!=1.,'Potential exact baseline reuse: verify full state equivalence before authorizing a duplicate fit')
   s={**parent,'Fit_Unit_ID':fid,'Procedure_ID':fid,'Evaluation_Role_ID':fid,'Parent_Procedure_ID':parent['Procedure_ID'],'Configuration':r['Feature_Configuration'],'Representation':'source_rank','C_Rule':r['C_Rule'],'Membership_Group':r['Membership_Group'],'Train_IDs':root,'Heldout_IDs':[],'LR_Seed':expected['LR_INITIALIZATION'],'Alternative_Offset':offset,'HR_Target':'HR_Primary','Prediction_Reuse_Status':'NEW_PHASE11_PROCEDURE','Fairness_Branch':'BLIND_JOINT_AGE_SEX' if fid.startswith('F') else 'AWARE'};self.scopes.append(s)
  need(len(self.scopes)==14 and not any(s['Procedure_ID'].startswith('RPT') for s in self.scopes),'Phase11 role count/deferred scope differs');self.put('Phase11_Required_Execution_Matrix.csv',csvbytes([self.public_scope(s) for s in self.scopes]),public=True)
  self.put('Phase11_Fairness_Preregistration.json',jb({'Registered_Aware_Primary':['P01','P02','P03','P04'],'Registered_Aware_Compensation':[f'C{i:02d}' for i in range(1,9)],'New_Blind':['F01','F02'],'Attributes_Primary_And_Blind':['Sex_Gender_Category','Age_Group'],'Attributes_Compensation':['Sex_Gender_Category'],'References':{'Sex_Gender_Category':'M','Age_Group':'30-39'},'Age_Bands':['18-29','30-39','40-49','50+'],'Support_Rule':'Either class<10:counts only;10-19 in either:strong instability;>=20each:exploratory','Bootstrap':{'Seed':542,'Draws':2000,'Minimum_Valid':1900,'Sampling':'Ordinary employees with shared multiplicities; no redraw'},'Supplementary_HR_Only':{'Fields':['RaceDesc','HispanicLatino','CitizenDesc'],'Reference_Decisions':'NOT_PROVIDED','Reporting':'COUNTS_ONLY; no invented reference or rate contrast'},'Not_Selected':['Expanded blind','Separate age-only/sex-only fits','A/B fairness extension','New ablation blocks','New nested sensitivity scopes'],'Prior_Result_Access':'Primary and C5 results already existed before this allocation clarification; no retrospective claim of pre-result decisions','Decision':self.delivery_spec['Decision'],'Preregistered_UTC':self.stable_time('PHASE11_PREREGISTRATION')}),'governance',True)
  self.identity=digest({'Delivery':self.delivery_identity,'Decision':self.delivery_spec['Decision'],'Inputs':self.originals,'Scopes':[self.public_scope(s) for s in self.scopes]});self.put('Pretraining_Phase11_Configuration.json',jb({'Identity':self.identity,'Scopes':[self.public_scope(s) for s in self.scopes],'LR':self.lrsettings,'Grids':self.grids,'Memberships':self.memberpin,'Planned_Base_Fits':474,'Planned_Component_Checkpoints':264,'Frozen_Experiment_Register':self.spec['Controls']['EXPERIMENT_REGISTER'],'Phase12_And_Repeats':'NOT_RUN'}),public=True)
  return {'Registered_Procedures':14,'Planned_Base_LR_Fits':474,'Checkpoint_Components':264,'Supplementary_References':'Explicitly missing; counts-only, not a blocking scientific choice','New_Nested_Scopes':0}
 def result_role(self,s):return 'fairness' if s['Procedure_ID'].startswith('F') else 'result'
 def prediction_records(self,s,*a,**kw):
  rows=Phase10.prediction_records(self,s,*a,**kw)
  for r in rows:r['Fairness_Branch']=s['Fairness_Branch']
  return rows
 def progress(self,s,stage):
  obj={'Procedure_ID':s['Procedure_ID'],'Configuration':s['Configuration'],'Stage':stage,'Completed_New_Procedures':len(self.receipts),'Required_New_Procedures':14};atomic(self.out/'Live_Progress.json',jb(obj));print(json.dumps(obj),flush=True)
 def execute(self,prefix):
  for s in [s for s in self.scopes if s['Procedure_ID'].startswith(prefix)]:
   try:
    if self.load_receipt(s):continue
    r=self.scope_module.SourceScope(self,s).run();self.commit_scope(s,r);self.session_new_scopes+=1
   except Exception as exc:
    self.failed[s['Procedure_ID']]=str(exc);atomic(self.out/'Active_Scope_Failures.json',jb(self.failed));atomic(self.out/'failures'/(s['Procedure_ID']+'_'+uuid.uuid4().hex[:6]+'.json'),jb({'Reason':str(exc),'Traceback':traceback.format_exc()}));raise
  required=[s for s in self.scopes if s['Procedure_ID'].startswith(prefix)];need(all(self.load_receipt(s) for s in required),'Required Phase11 procedures incomplete');return {'Family':prefix,'Completed':len(required),'Primary_Procedures_Retrained':0,'Session_Base_Fits':self.session_base_fits}
 def verify_execution(self):
  total=0
  for s in self.scopes:
   r=self.load_receipt(s);need(r and all(r['Technical_Checks'].values()),'Missing/failed procedure '+s['Procedure_ID']);expected=(0 if s['C_Rule']=='FIXED_C_1' else 4*len(self.grids[s['Source_Domain']]))+21;need(r['Base_Fits']==expected,'Unexpected fitting count');total+=expected
   index=json.loads(self.bound(r['Component_Index']['Path'],r['Component_Index']['SHA256'],'P11_INDEX'))
   for name,e in index.items():
    commit=json.loads(self.bound(str(Path(e['Attempt'])/'commit.json'),e['Commit_SHA256'],'P11_COMMIT'));pin=next(v for v in commit['Files'] if v['Path'].endswith('data.json.gz'));d=json.loads(gzip.decompress(self.bound(pin['Path'],pin['SHA256'],'P11_TRACE')));m=d['Meta'];need(m['Actual_LR']['Parameters']=={'C':float(m['C']),'random_state':s['LR_Seed'],**self.lrsettings},'Actual LR settings differ')
    if s['C_Rule']=='FIXED_C_1':need(m['C']==1. and not name.startswith('INNER_'),'Fixed-C baseline performed tuning')
    if not name.startswith('INNER_'):need(m['Converged'],'Selected procedure convergence failure')
    need(Counter(self.rt.digest(x) for x in m['Allowed'])==Counter(v['Train_Order_SHA256'] for v in d['Trace']),'Actual fit containment differs')
    for t in d['Trace']:need(set(t['Train_IDs'])<=set(s['Train_IDs']) and not set(t['Train_IDs'])&set(m['Validation_IDs']) and t['State']['Canonical_Input_Columns']==self._column_map[s['Configuration']],'Fitted schema/heldout isolation differs')
  need(total==474,'Total registered base-fit count differs');return {'Completed_Full_Source_Procedures':14,'Observed_Base_Fits':474,'Principal_Retraining':0,'Phase12_Executed':False,'RPT_P01_RPT_P03':'NOT_RUN'}
 def collect_results(self):
  self.analysis_scopes=list(self.parent_scopes.values())+self.scopes;rows=[]
  for s in self.analysis_scopes:
   pid=s['Procedure_ID'];r=self.parents[pid] if pid in self.parents else self.load_receipt(s);f=pd.read_csv(io.BytesIO(self.bound(r['External_Evaluation']['Path'],r['External_Evaluation']['SHA256'],'P11_EVALUATION_READBACK')),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');self.validate_evaluation(s,f,r);self.frames_data[(pid,'EXTERNAL')]=f
   for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
    m=metrics(f.Observed_Target.to_numpy(int),f[col].to_numpy(float),r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None,self.met.diagnostic);compare(m,next(v for v in r['Metrics'] if v['Stream']==stream and v['Evaluation_Scope']=='EXTERNAL'));rows.append({**self.public_scope(s),'Stream':stream,'Selected_C':r['Selected_C'],'Selected_Source_Threshold':r['Source_Threshold'],'Origin':'REUSED_VERIFIED_PRIMARY' if pid in self.parents else 'NEW_PHASE11','Predictions':r['External_Evaluation']['Path'],'Predictions_SHA256':r['External_Evaluation']['SHA256'],**m,'Undefined_Metric_Reasons':json.dumps(m['Undefined_Metric_Reasons'])})
  self.metrics_df=pd.DataFrame(rows);self.save_table('Step5_Phase11_Robustness_Results.csv',self.metrics_df,'result');contrasts=[]
  for s in self.scopes:
   pid=s['Procedure_ID'];parent=s['Parent_Procedure_ID'];a=self.frames_data[(pid,'EXTERNAL')].sort_index();b=self.frames_data[(parent,'EXTERNAL')].sort_index();need(a.index.equals(b.index) and a.Observed_Target.equals(b.Observed_Target),'Matched robustness employee/target identities differ')
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    x=self.metrics_df[self.metrics_df.Procedure_ID.eq(pid)&self.metrics_df.Stream.eq(stream)].iloc[0];y=self.metrics_df[self.metrics_df.Procedure_ID.eq(parent)&self.metrics_df.Stream.eq(stream)].iloc[0]
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):contrasts.append({'Procedure_ID':pid,'Parent_Procedure_ID':parent,'Stream':stream,'Metric':metric,'Alternative':x[metric],'Reference':y[metric],'Difference':float(x[metric]-y[metric]) if pd.notna(x[metric]) and pd.notna(y[metric]) else None,'Undefined_Reason':'' if pd.notna(x[metric]) and pd.notna(y[metric]) else 'Required metric undefined'})
  self.contrasts=pd.DataFrame(contrasts);self.save_table('Phase11_Matched_Robustness_Comparisons.csv',self.contrasts,'result');self.rawcal=[]
  for pid,g in self.metrics_df.groupby('Procedure_ID'):
   cal=g[g.Stream.eq('CALIBRATED_PRINCIPAL')].iloc[0];raw=g[g.Stream.eq('RAW_PROBABILITY_COMPARATOR')].iloc[0]
   for metric in PROB:self.rawcal.append({'Procedure_ID':pid,'Metric':metric,'Calibrated':cal[metric],'Uncalibrated':raw[metric],'Calibrated_Minus_Uncalibrated':float(cal[metric]-raw[metric]) if pd.notna(cal[metric]) and pd.notna(raw[metric]) else None})
  self.save_table('Phase11_Raw_Probability_Versus_Calibrated.csv',pd.DataFrame(self.rawcal),'calibration');return {'Reused_Primary':4,'New_Procedures':14,'Probability_Stream_Rows':len(rows),'Matched_Contrasts':len(contrasts),'Completed_Primary_Models_Retrained':0}
