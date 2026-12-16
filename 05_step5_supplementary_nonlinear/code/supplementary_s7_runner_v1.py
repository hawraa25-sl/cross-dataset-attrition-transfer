"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Executable S7 prototypes. Mode-separated prepare/fit/evaluate/package entry points.
"""
from supplementary_s7_core_v1 import *
from contextlib import contextmanager
from sklearn.base import clone
from sklearn.metrics import average_precision_score
from scipy.special import expit
import importlib,threadpoolctl,platform,warnings,subprocess,xml.etree.ElementTree as ET

PRECHECKS=['S7_RELEASE_AUTHORITY','S7_EXECUTION_IDENTITIES','S7_ENVIRONMENT','S7_SCOPE_INPUTS_MEMBERSHIPS','S7_RUNNER_SMOKE']
UNITCHECKS=['SEARCH_COVERAGE_SELECTION','FITTING_ISOLATION','SEED_ROUTES','STOPPING_ITERATIONS','COMPENSATION_PREPROCESSING','CALIBRATION_THRESHOLD','PREDICTION_LOCK_ALIGNMENT','RELOAD_AGREEMENT','EXTERNAL_METRIC_READBACK','CHECKPOINT_RECOVERY','WARNINGS_WORKLOAD']
class S7:
 def __init__(self,cfg,code,mode,family=None):
  self.cfg=cfg;self.code=code;self.mode=mode;self.family=family;self.id=cfg['Run_ID'];self.root=Path(cfg['Root']);self.session=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
  self.fitting=self.root/'04_source_fitting'/self.id;self.predictions=self.root/'05_predictions'/self.id;self.evaluation=self.root/'06_evaluation'/self.id;self.verification=self.root/'09_verification'/self.id;self.reviews=self.root/'10_reports'/self.id
  for p in [self.fitting,self.predictions,self.evaluation,self.verification,self.reviews]:p.mkdir(parents=True,exist_ok=True)
  self.invocation=self.verification/'invocations'/self.session;self.invocation.mkdir(parents=True,exist_ok=False);self.refs={};self.artifacts=[];self.synthetic=False;self.checks=[]
  self.callpin=save(self.invocation/'Invocation.json',{'Mode':mode,'Family':family,'Configuration':cfg['Configuration_Pin'],'Code':code,'PID':os.getpid(),'Parent_PID':os.getppid(),'Launch_Request':cfg.get('Launch_Request'),'UTC':datetime.now(timezone.utc).isoformat(),'S8':'NOT RUN'})
 def get(self,p,role):
  b=read(p);self.refs[role]=p;return b
 def jget(self,p,role):return json.loads(self.get(p,role))
 def immutable_summary(self,path,o):return save(path,o)
 def checkrow(self,cid,status,observed=None,reason='',unit=None):
  ev=save(self.invocation/'checks'/((unit+'__') if unit else '')/(cid+'.json'),{'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Configuration':self.cfg['Configuration_Pin'],'Code':self.code})
  row={'Check_ID':cid,'Status':status,'Evidence_Path':ev['Path'],'Evidence_SHA256':ev['SHA256'],'Failure_Reason':reason,'Observed':observed};self.checks.append(row);print(cid,status,reason,flush=True);return row
 def authority(self):
  self.release=self.jget(self.cfg['S6_Release'],'S6_RELEASE');need(self.release['S6_Complete'] is True and self.release['Pretraining_Release']=='PASS' and not self.release['Blockers'],'S6 release not established')
  required={'S6_AUTHORITY','S6_ENVIRONMENT','S6_INPUTS','S6_MEMBERSHIPS','S6_CATALOGS_SEEDS','S6_FROZEN_COMPATIBILITY','S6_SEED_ROUTING','S6_THRESHOLD','S6_NESTED_ISOLATION','S6_CHECKPOINT_RECOVERY','S6_OUTPUT_SCHEMAS','S6_PRESERVATION','S6_PACKAGES'}
  rr=self.release['Mandatory_Checks'];need(len(rr)==len({r['Check_ID'] for r in rr}) and {r['Check_ID'] for r in rr}==required,'S6 mandatory check coverage differs')
  for r in rr:
   need(r['Status']=='PASS','S6 check not PASS');e=self.jget({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},r['Check_ID']);need(e['Status']=='PASS','S6 evidence not PASS')
  need(self.release['Implementation_Binding']['Path']==self.cfg['S6_Implementation']['Path'] and self.release['Implementation_Binding']['SHA256']==self.cfg['S6_Implementation']['SHA256'],'Wrong released implementation binding')
  self.implementation=self.jget(self.cfg['S6_Implementation'],'S6_IMPLEMENTATION');need(self.implementation['Compatibility_Result']=='PASS','Implementation compatibility not PASS')
  self.get(self.release['Archive'],'S6_ARCHIVE');self.s5=self.jget(self.release['Frozen_S5_Receipt'],'S5_EXTERNAL_DELIVERY');need(self.s5['S5_Complete'] is True,'S5 not complete')
  self.freeze=self.jget(self.s5['Issued_Freeze'],'S5_FREEZE');self.specpin=self.freeze['Execution_Specification'];self.spec=self.jget(self.specpin,'S5_EXECUTION_SPECIFICATION');self.sources=self.freeze['Consumed_Evidence']
  self.policy=self.jget(self.spec['Tested_S4_Implementation']['Policy'],'FROZEN_FAMILY_POLICY');self.sourcebindings=rows(self.get(self.sources['S3_REPORT_Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv'],'S3_ROLE_BINDINGS'))
  roles=['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','TARGET_REGISTER','FEATURE_REGISTER','REGISTERED_FIT_INDEX','MAPPING_Marital_Status_Mapping_Table_v1.csv'];self.rolepins={}
  for role in roles:
   opts={(r['Resolved_Current_Path'],r['Recorded_Expected_SHA256'],r['Observed_SHA256']) for r in self.sourcebindings if r['Logical_Role']==role};need(len(opts)==1,'Ambiguous/missing bound role '+role);path,expected,observed=next(iter(opts));need(expected==observed,'Unverified role '+role);p={'Path':path,'SHA256':expected};self.get(p,role);self.rolepins[role]=p
  self.diag=self.jget({'Path':str(Path(self.cfg['S6_Implementation']['Path']).parent/'S6_Input_Discrepancy_Diagnostic_Summary.json'),'SHA256':self._archive_member_sha('S6_Input_Discrepancy_Diagnostic_Summary.json')},'S6_INPUT_COMPARISON_DIAGNOSTIC')
  need(not self.diag['Blockers'] and self.diag['Policy_Is_New'] is False and self.diag['Input_Values_Replaced'] is False and self.diag['Outside_Registered_Comparison_N']==0,'S6 comparison repair not resolved')
  for role in ['HR_STRICT','HR_EXPANDED']:need(self.diag['References'][role]==self.rolepins[role],'S6 input comparison binds different HR data')
  self.get(self.diag['References']['Pair_Policy'],'REGISTERED_NUMERIC_COMPARISON_POLICY');need(self.diag['References']['Pair_Policy']['SHA256']=='f877ed9aea3c8e82c5dde2715bc5a4d3a7cf3f1b933fad0038e30a52851fc081','Registered numeric policy differs')
  self.regs={name:rows(self.get(p,'REGISTER_'+name)) for name,p in self.spec['Register_Successors'].items()}
  exps=self.regs['Supplementary_Nonlinear_Experiment_Register_v1.csv'];self.units={}
  for family in ['CB','LG']:
   selected=[r for r in exps if r['Family_Code']==family and r['Source_Domain']=='IBM' and r['Source_Target']=='IBM' and r['External_Target']=='HR_PRIMARY' and r['Configuration']=='STRICT' and r['Compensation']=='SOURCE_RANK' and r['Fit_Scope']=='FULL_SOURCE' and r['Activation_Rule']=='ALWAYS']
   need(len(selected)==1,'Ambiguous/missing registered full-source prototype '+family);u=selected[0];need('PROTOTYPE' in u['Prototype_Role'].upper(),'Full-source role not registered as prototype');need(int(u['Nested_Scope_s'])==100,'Prototype scope not full-source');self.units[family]=u
  need(len({u['Unit_ID'] for u in self.units.values()})==2,'Prototype identity collision')
  self.targets=rows(self.get(self.rolepins['TARGET_REGISTER'],'TARGET_ELIGIBILITY_REGISTER'))
  self.catalogs={f:rows(self.get(self.spec['Catalogs'][f+'_IBM'],'CATALOG_'+f+'_IBM')) for f in ['CB','LG']}
  for f,n in [('CB',32),('LG',40)]:need(len(self.catalogs[f])==n and len({r['Candidate_ID'] for r in self.catalogs[f]})==n,'Catalog coverage differs')
  self.membership_blob=self.get(self.spec['Inherited_Memberships'],'INHERITED_MEMBERSHIPS');self.stopping_blob=self.get(self.spec['New_Stopping_Memberships'],'FROZEN_STOPPING_MEMBERSHIPS');self.routes=self.jget(self.spec['Per_Parent_Calibration_Seed_Routes'],'FROZEN_SEED_ROUTES')['Routes'];self.seed_manifest=rows(self.get(self.spec['Planned_Seed_Assignments'],'SEED_MANIFEST'))
  s6modules=self.implementation['S6_Tested_Utilities'];self.utilitypin=s6modules['supplementary_s6_execution_utilities_v1.py'];self.U=load(self._dependency(self.utilitypin,'released_s6_utilities.py'),'s7_released_utilities')
  self.R=load(self._dependency(self.spec['S5_Execution_Code']['supplementary_s5_rules_v1.py'],'released_s5_rules.py'),'s7_frozen_rules')
  self.routing=load(self._dependency(self.spec['S5_Execution_Code']['supplementary_s5_seed_routing_v1.py'],'released_s5_routing.py'),'s7_frozen_seed_routing')
  pre=self.spec['Tested_S4_Implementation']['Modules']['supplementary_nonlinear_preprocessing_v1.py'];rank=self.spec['Tested_S4_Implementation']['Rank_Dependency'];prep_path=self._dependency(pre,'released_s4_preprocessing.py');rank_path=self._dependency(rank,'released_source_rank.py');self.S4=self.routing.configure_tested_s4(str(prep_path),pre['SHA256'],str(rank_path),rank['SHA256'])
  # The existing reviewed Step 5 metric implementation has no fitting-engine imports.
  self.metricpath=self._dependency(self.cfg['Metric_Implementation'],'registered_step5_metrics.py');self.metrics=load(self.metricpath,'s7_registered_metrics')
  self.plan=self.get(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'FROZEN_SCIENTIFIC_PLAN')
  return {'S6_Release':self.cfg['S6_Release'],'Implementation':self.cfg['S6_Implementation'],'Prototype_Units':self.units,'Registered_Comparison_Policy':'Preserved; no exact floating-point equality reintroduced','S8':'NOT RUN'}
 def _archive_member_sha(self,name):
  import zipfile
  with zipfile.ZipFile(self.release['Archive']['Path']) as z:
   m=json.loads(z.read('S6_Payload_SHA256.json'));rr=[r for r in m['Members'] if r['Member_Path']==name];need(len(rr)==1,'Missing/ambiguous released archive role '+name);need(sha(z.read(name))==rr[0]['SHA256'],'S6 archive member changed');return rr[0]['SHA256']
 def _dependency(self,p,name):
  b=self.get(p,'DEPENDENCY_'+name);dst=self.fitting/'code'/'dependencies'/name;immutable(dst,b);return dst
 def environment(self):
  expected=self.jget(self.spec['S5_Environment'],'FROZEN_ENVIRONMENT');versions={};locations={}
  for name,v in expected['Imported_Versions'].items():
   m=importlib.import_module('sklearn' if name=='scikit-learn' else name);versions[name]=m.__version__;locations[name]=m.__file__;need(versions[name]==v,'Exact registered package version differs '+name)
  need(sys.version.split()[0]==expected['Python'].split()[0],'Python version differs from frozen environment')
  for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:need(os.environ.get(key)=='1','Missing deterministic thread control '+key)
  self.thread_limit=threadpoolctl.threadpool_limits(1);pools=threadpoolctl.threadpool_info();need(all(p['num_threads']==1 for p in pools),'Threadpool not restricted to one')
  for name,p in self.code.items():self.get(p,'S7_EXECUTED_CODE_'+name)
  need(os.getppid()==self.cfg['Launcher_PID'],'Worker parent process differs from saved request')
  self.env={'Python':sys.version,'Platform':platform.platform(),'Machine':platform.machine(),'CPU':platform.processor(),'CPU_Count':os.cpu_count(),'Imported_Versions':versions,'Imported_Locations':locations,'Threadpools':pools,'Thread_Environment':{k:os.environ[k] for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']},'PID':os.getpid(),'Parent_PID':os.getppid(),'Executable':sys.executable}
  fingerprint={k:self.env[k] for k in ['Python','Platform','Machine','CPU','Imported_Versions','Imported_Locations','Thread_Environment']};fingerprint['Native_Libraries']=sorted([{k:p.get(k) for k in ['internal_api','version','threading_layer','architecture','num_threads']} for p in pools],key=lambda x:json.dumps(x,sort_keys=True))
  self.env_hash=digest(fingerprint);self.envpin=save(self.invocation/'Actual_Executing_Environment.json',self.env)
  return {'Environment':self.envpin,'Resume_Environment_SHA256':self.env_hash,'Versions':versions}
 def load_inputs_memberships(self):
  columns=self.policy['STRICT']['Columns'];numeric=self.policy['STRICT']['Numeric_Columns'];need(columns==['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly'],'Frozen Strict feature order changed')
  source_t=next(r for r in self.targets if r['Cohort']=='IBM');self.hr_target=next(r for r in self.targets if r['Cohort']=='HR_Primary')
  source=pd.read_csv(io.BytesIO(self.get(self.rolepins['IBM_STRICT'],'SOURCE_INPUT_FOR_FITTING')),dtype=str,keep_default_na=False,usecols=['Row_ID',*columns,source_t['Target']])
  self.XS=clean_frame(source,columns,numeric);rawy=source.set_index('Row_ID')[source_t['Target']];need(all(v in ['0','1','0.0','1.0'] for v in rawy),'Source target orientation differs');self.yS=rawy.map(lambda v:int(float(v)))
  need(len(self.XS)==int(source_t['Eligible_N'])==1470 and int(self.yS.sum())==int(source_t['Positive_N'])==237,'IBM source cohort/class counts differ')
  need(self.R.digest(sorted(self.yS.index))==source_t['Eligible_ID_Set_SHA256'] and self.R.digest(sorted((i,int(v)) for i,v in self.yS.items()))==source_t['Target_ID_Label_SHA256'],'Source target identity differs')
  # HR outcomes are not parsed here: only Row_ID and four predictors enter this process.
  external=pd.read_csv(io.BytesIO(self.get(self.rolepins['HR_STRICT'],'HR_PREDICTORS_ONLY')),dtype=str,keep_default_na=False,usecols=['Row_ID',*columns]);self.XE=clean_frame(external,columns,numeric);self.XE.attrs['Data_Role']='EXTERNAL';need(len(self.XE)==311 and not set(self.XE.index)&set(self.XS.index),'HR master prediction identity/count differs')
  need(not set(self.XS.columns)&{'Row_ID','Salary','Attrition','Attrition_Primary','Compensation_Source_Rank'},'Predictor exclusion failure')
  for X in [self.XS,self.XE]:need(np.isfinite(X['Compensation_Raw_Monthly']).all() and (X['Compensation_Raw_Monthly']>0).all(),'Invalid compensation; no imputation permitted')
  index=rows(self.get(self.rolepins['REGISTERED_FIT_INDEX'],'FIT_MEMBERSHIP_INDEX_CSV'));byfit={r['Fit_ID']:r for r in index};need(len(index)==len(byfit),'Duplicate fit index IDs');groups={}
  for line in gzip.decompress(self.membership_blob).splitlines():
   r=json.loads(line);groups.setdefault(r['Membership_Group'],[]).append(r)
  self.stops=[json.loads(line) for line in gzip.decompress(self.stopping_blob).splitlines()];self.stopby={r['Stopping_ID']:r for r in self.stops};self.scopes={}
  for family,u in self.units.items():
   f=byfit[u['LR_Primary_Parent_ID']];scope=self.R.validate_scope(groups[f['Membership_Group']],'IBM',self.yS.to_dict());root,held,layers=scope;need(not held and len(root)==1470,'Prototype is not full source')
   need(self.R.digest(root)==f['Source_Train_Order_SHA256'],'Full-source ordered membership differs');self.scopes[family]=scope
   for r in groups[f['Membership_Group']]:
    s=100;layer=r['Layer'];seed=51000+s if layer=='INNER' else 54000+s if layer=='THRESHOLD' else 57000+s if layer=='FINAL_CALIBRATION' else 56000+10*s+int(layer.rsplit('_',1)[1]);need(int(r['Seed'])==seed,'Registered auxiliary seed differs')
   manifest=[r for r in self.seed_manifest if r['Unit_ID']==u['Unit_ID']];need(len(manifest)==int(u['Candidate_Count'])*4+40,'Prototype seed assignment coverage differs')
   for r in manifest:
    ent=self.R.model_entropy(family,'IBM','IBM',100,int(r['Stage']),int(r['i']),int(r['k']),int(r['j']),int(r['Base_Candidate_Ordinal']));need(json.loads(r['Entropy'])==ent and int(r['Model_Seed'])==self.R.model_seed(ent,np),'Prototype model seed differs')
   for branch in [self.routes[u['Unit_ID']]['FINAL'],*self.routes[u['Unit_ID']]['THRESHOLD'].values()]:
    need(len(branch)==4,'Calibration route coverage differs')
    for route in branch:
     stop=self.stopby[route['Stopping_ID']];need(stop['Parent_Set_SHA256_S4']==route['Parent_Set_SHA256_S4'] and set(stop['Pilot_Training_IDs']).isdisjoint(stop['Stopping_Validation_IDs']) and set(stop['Pilot_Training_IDs'])|set(stop['Stopping_Validation_IDs'])==set(stop['Parent_IDs']),'Frozen stop containment differs')
  self.binding={'Frozen_Scientific_Plan':self.spec['Frozen_Plan_Composite'],'Frozen_Implementation_Specification':self.specpin,'S6_Release':self.cfg['S6_Release'],'S6_Implementation':self.cfg['S6_Implementation'],'Runner_Code':self.code,'Configuration':self.cfg['Configuration_Pin'],'Environment_Resume_SHA256':self.env_hash,'Inputs':self.rolepins,'Catalogs':self.spec['Catalogs'],'Inherited_Memberships':self.spec['Inherited_Memberships'],'Stopping_Memberships':self.spec['New_Stopping_Memberships'],'Seed_Manifest':self.spec['Planned_Seed_Assignments'],'Seed_Routes':self.spec['Per_Parent_Calibration_Seed_Routes'],'Feature_Order':columns,'Rank_Dependency':self.spec['Tested_S4_Implementation']['Rank_Dependency']}
  self.header={'Binding':self.binding,'Prototype_Units':self.units,'Counts':{'IBM_Source':1470,'IBM_Positive':237,'HR_Master_Predictors':311,'HR_Primary_Evaluation_Expected':int(self.hr_target['Eligible_N'])},'HR_Outcomes_Read':False}
  immutable(self.fitting/'Execution_Header.json',jb(self.header))
  return self.header['Counts']
 def preflight(self):
  self.authority();self.environment();self.load_inputs_memberships()
  return self.header
 def _task(self,u,branch,expected_seeds,**more):
  return {'Unit_ID':u['Unit_ID'],'Procedure_ID':u['Procedure_ID'],'Family':u['Family_Code'],'Direction':u['Direction'],'Configuration':u['Configuration'],'Compensation':u['Compensation'],'Fit_Scope':u['Fit_Scope'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Branch':branch,'Expected_Seeds':expected_seeds,**more}
 def _common(self,u):
  return {'Analysis_Label':LABEL,'Run_ID':self.id,'Unit_ID':u['Unit_ID'],'Procedure_ID':u['Procedure_ID'],'Family':u['Family_Code'],'Direction':u['Direction'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Configuration':u['Configuration'],'Compensation':u['Compensation'],'Fit_Scope':u['Fit_Scope']}
 def _base_candidate(self,u,row,ids,seed,synthetic=False):
  params=json.loads(row['Parameters_JSON']);params.pop('auto_class_weights',None);params.pop('class_weight',None)
  if synthetic:params=dict(self.policy['Synthetic_Parameters'][u['Family_Code']])
  return self.routing.SeedRoutedProcedure(family=u['Family_Code'],columns=tuple(self.policy['STRICT']['Columns']),numeric_columns=tuple(self.policy['STRICT']['Numeric_Columns']),marital_mapping=tuple(tuple(p) for p in self.policy['Marital_Mappings']['IBM']),source_domain='IBM',fixed_params=tuple(self.policy['Fixed_Parameters'][u['Family_Code']].items()),parameters=tuple(params.items()),stopping_plan=(),seed_routes=((self.R.s4digest(sorted(ids)),int(seed)),),weighting=None if row['Weighting']=='None' else 'Balanced',fit_mode='CANDIDATE')
 def _calibrator(self,u,row,parent,layer,synthetic=None):
  if synthetic is None:
   if layer=='FINAL':rr=self.scopes[u['Family_Code']][2]['FINAL_CALIBRATION'];routes=self.routes[u['Unit_ID']]['FINAL']
   else:
    k=int(layer.split('_')[-1]);rr=self.scopes[u['Family_Code']][2]['THRESHOLD_CALIBRATION_'+str(k)];routes=self.routes[u['Unit_ID']]['THRESHOLD'][str(k)]
   stopping=[self.stopby[r['Stopping_ID']] for r in routes]
  else:rr,routes,stopping=synthetic
  est=self.routing.build_registered_calibrator(u,row,list(parent),rr,routes,stopping,self.policy)
  expected=json.loads(row['Parameters_JSON']);expected.pop('auto_class_weights',None);expected.pop('class_weight',None);need(dict(est.estimator.parameters)==expected,'Frozen catalog-to-estimator parameter plumbing differs')
  if synthetic is not None:est=clone(est);est.estimator.set_params(parameters=tuple(self.policy['Synthetic_Parameters'][u['Family_Code']].items()))
  return est,rr,routes,stopping
 def _fit_cal_context(self,graph,u,row,X,y,layer,rr,routes,stopping,forbidden,synthetic=False):
  expected={r['Parent_Set_SHA256_S4']:int(r['Seed']) for r in routes};task=self._task(u,layer,expected,Selected_Candidate=row['Candidate_ID'],Weighting=row['Weighting'],Calibration_Memberships_SHA256=digest(rr),Stopping_Memberships_SHA256=digest(stopping),Forbidden_IDs_SHA256=digest(sorted(forbidden)))
  est,_,_,_=self._calibrator(u,row,list(X.index),layer,(rr,routes,stopping) if synthetic else None)
  details={'Source_X':frame_hash(X),'Source_y':labels_hash(y),'Parent_IDs':list(X.index),'Nested_Calibration_Memberships':rr,'Stopping_Memberships':stopping,'Candidate':row,'Forbidden_IDs':list(forbidden)}
  def compute():
   allowed=[r['Train_IDs'] for r in rr]+[list(X.index)]
   with warnings.catch_warnings(record=True) as cal_warnings, self.S4.fitting_scope(allowed,forbidden,y.to_dict(),'S7_'+layer,u['Unit_ID'],synthetic=synthetic):
    warnings.simplefilter('always');est.fit(X,y)
   need(est.ensemble is False and list(est.classes_)==[0,1] and len(est.calibrated_classifiers_)==1,'Calibrated procedure orientation/ensemble differs')
   blob=cloudpickle.dumps(est);return {'calibrated.pkl':blob,'context.json':jb({'Task':task,'Source_IDs':list(X.index),'Calibration_Memberships':rr,'Stopping_Memberships':stopping,'Forbidden_IDs':list(forbidden),'Model_State_SHA256':sha(blob),'Calibration_Warnings':[{'Category':w.category.__name__,'Message':str(w.message)} for w in cal_warnings]})}
  with graph.scope(task):
   folder,reused=graph.checkpoint('CALIBRATED_CONTEXT',details,compute,['calibrated.pkl','context.json'])
  fitted=cloudpickle.loads((folder/'calibrated.pkl').read_bytes());need(list(fitted.classes_)==[0,1] and fitted.ensemble is False,'Resumed calibrator metadata differs')
  return fitted,pin(folder/'calibrated.pkl'),pin(folder/'COMMIT.json'),reused
 def _smoke_memberships(self,ids,y,family):
  # Artificial fixture folds only. No production membership is generated.
  groups=[[],[],[]]
  for c in [0,1]:
   for j,i in enumerate([i for i in ids if y[i]==c]):groups[j%3].append(i)
  rr=[]
  for j,g in enumerate(groups):
   val=[i for i in ids if i in set(g)];rr.append({'Fold_Zero_Based':j,'Parent_IDs':ids,'Train_IDs':[i for i in ids if i not in set(g)],'Validation_IDs':val})
  routes=[];stops=[]
  for r in [*rr,{'Fold_Zero_Based':9,'Train_IDs':ids}]:
   j=r['Fold_Zero_Based'];parent=r['Train_IDs'];stage=31 if j==9 else 30;entropy=self.R.stop_entropy('IBM','IBM',100,stage,9,9,j);a,b,_=self.R.stopping_split(parent,y,entropy,np);key=self.R.s4digest(sorted(parent));stopid='SYN_STOP_'+digest({'ids':parent,'entropy':entropy});seed=self.R.model_seed(self.R.model_entropy(family,'IBM','IBM',100,stage,9,9,j),np)
   stops.append({'Stopping_ID':stopid,'Parent_Set_SHA256_S4':key,'Pilot_Training_IDs':a,'Stopping_Validation_IDs':b});routes.append({'Parent_Set_SHA256_S4':key,'Seed':seed,'Stage':stage,'j':j,'Stopping_ID':stopid})
  return rr,routes,stops
 def runner_smoke(self):
  integration=self.verification/'S7_Runner_Integration_Release.json'
  if integration.exists():
   old=json.loads(integration.read_bytes());need(old['Status']=='PASS' and old['Binding']==self.binding,'Saved runner integration identity differs');
   for r in old['Checks']:read(r['Evidence'])
   print('Reused verified runner integration; no synthetic fitting repeated.',flush=True);return pin(integration)
  results=[]
  for family in ['CB','LG']:
   previous=self.verification/'smoke'/family/'Smoke_Observed_PASS.json'
   if previous.exists():
    old=json.loads(previous.read_bytes());need(old['Status']=='PASS' and old['Binding']==self.binding,'Saved family smoke identity differs');read(old['Calibration_Model']);read(old['Fresh_Process_Reload']);results.append({'Family':family,'Status':'PASS','Evidence':pin(previous)});print('Reused successful family smoke:',family,flush=True);continue
   u=self.units[family];journal=Journal(self.verification/'smoke'/family/'journals',self.session);graph=FitGraph(self.verification/'smoke'/family/'checkpoints',self.U,self.S4,self.binding,journal,'SYNTHETIC')
   ids=['SYN_S7_'+str(i).zfill(4) for i in range(120)];y=pd.Series([i%2 for i in range(120)],index=ids,dtype=int)
   X=pd.DataFrame({'Age':[25+i%30 for i in range(120)],'Sex_Gender':['F' if i%3 else 'M' for i in range(120)],'Marital_Status':['Single' if i%2 else 'Married' for i in range(120)],'Compensation_Raw_Monthly':[1000.+(i%17)*80 for i in range(120)]},index=ids)[self.policy['STRICT']['Columns']];X.attrs['Data_Role']='SOURCE';E=X.iloc[:12].copy();E.index=['SYN_EXT_'+str(i) for i in range(12)];E['Sex_Gender']='UNSEEN';E.attrs['Data_Role']='EXTERNAL';row=self.catalogs[family][0]
   rr,routes,stops=self._smoke_memberships(ids,y.to_dict(),family)
   with graph.intercept():
    fitted,modelpin,commit,reused=self._fit_cal_context(graph,u,row,X,y,'SMOKE_FINAL',rr,routes,stops,list(E.index),True)
    counts_before=graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START'];again,_,_,reused=self._fit_cal_context(graph,u,row,X,y,'SMOKE_FINAL',rr,routes,stops,list(E.index),True);counts_after=graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START'];need(reused and counts_before==counts_after,'Runner checkpoint resume repeated a native fit')
   raw=self.S4.raw_final_estimator(fitted);p=fitted.predict_proba(E);q=again.predict_proba(E);m=raw.decision_function(E);need(np.allclose(p,q,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(raw.predict_proba(E)[:,1],expit(m),atol=1e-12,rtol=1e-10),'Runner reload/margin smoke differs')
   # Candidate early-stop path traverses the same new I/O hooks with a frozen seed.
   tr=ids[:90];va=ids[90:];seed=self.R.model_seed(self.R.model_entropy(family,'IBM','IBM',100,10,0,9,9,1),np);est=self._base_candidate(u,row,tr,seed,True);task=self._task(u,'SMOKE_CANDIDATE',{self.R.s4digest(sorted(tr)):seed},Candidate_ID=row['Candidate_ID'],Inner_Fold=0)
   with graph.intercept(),graph.scope(task),self.S4.fitting_scope([tr],list(E.index),y.to_dict(),'S7_SMOKE_CANDIDATE',u['Unit_ID'],synthetic=True):est.fit(X.loc[tr],y.loc[tr],eval_set=[(X.loc[va],y.loc[va])])
   # Independent metric reconstruction on a deterministic synthetic locked stream.
   toy_y=np.array([0,0,1,1]);toy_p=np.array([.1,.2,.7,.9]);metric=self.metrics.evaluate(toy_y,toy_p,.7);ind=self.metrics.independent_core(toy_y,toy_p,.7)
   for k,v in ind.items():need(metric[k] is not None and math.isclose(float(metric[k]),float(v),rel_tol=1e-10,abs_tol=1e-10),'Metric smoke readback differs '+k)
   # Mismatched complete identity must be rejected by the released store.
   try:graph.store.resume(Path(commit['Path']).parent.name,{'Deliberate':'wrong identity'},['calibrated.pkl','context.json'])
   except ValueError:pass
   else:raise ValueError('Runner recovery accepted mismatched identity')
   fixturepin=savecsv(self.verification/'smoke'/family/'Synthetic_Reload_X.csv',[{'Row_ID':i,**{c:E.loc[i,c] for c in E.columns}} for i in E.index]);expectedpin=save(self.verification/'smoke'/family/'Synthetic_Reload_Expected.json',{'Probability':p.tolist(),'Margin':m.tolist()})
   reload_output=self.verification/'smoke'/family/('Fresh_Process_Reload_'+self.session+'.json');reload_request={'Mode':'smoke_reload','Family':family,'Configuration':{**self.cfg,'Launcher_PID':os.getpid()},'Code':self.code,'Smoke_Reload':{'Model':modelpin,'Fixture':fixturepin,'Expected':expectedpin,'Output_Path':str(reload_output)}}
   # The child request excludes the current invocation's request pin; the worker binds its own.
   reload_request['Configuration'].pop('Launch_Request',None)
   requestpin=save(self.verification/'smoke'/family/('Fresh_Reload_Request_'+self.session+'.json'),reload_request);command=[sys.executable,'-u',self.code['supplementary_s7_worker_v1.py']['Path'],requestpin['Path'],requestpin['SHA256']]
   result=subprocess.run(command,capture_output=True,text=True);immutable(self.verification/'smoke'/family/('Fresh_Reload_Console_'+self.session+'.txt'),(result.stdout+'\n'+result.stderr).encode());need(result.returncode==0 and reload_output.is_file(),'Fresh-process synthetic reload failed; inspect saved smoke log');reload_result=json.loads(reload_output.read_bytes());need(reload_result['Status']=='PASS' and reload_result['Environment_SHA256']==self.env_hash,'Fresh reload environment/result differs')
   ev=save(self.verification/'smoke'/family/'Smoke_Observed_PASS.json',{'Status':'PASS','Binding':self.binding,'Counts':graph.counts(),'Calibration_Model':modelpin,'Scope':'Synthetic only','Resume_Extra_Native_Fits':counts_after-counts_before,'Raw_Margin_Adapter':'PASS','Native_Seed_Routes':'PASS','Metric_Independent_Reconstruction':'PASS','Checkpoint_Identity_Refusal':'PASS','Fresh_Process_Reload':pin(reload_output)})
   results.append({'Family':family,'Status':'PASS','Evidence':ev});print('S7 new-runner smoke',family,'PASS',flush=True)
  return save(integration,{'Status':'PASS','Binding':self.binding,'Checks':results,'Substantive_Fits':0,'Only_These_Prototypes_Released':[u['Unit_ID'] for u in self.units.values()],'S8':'NOT RUN'})
 def prepare(self):
  try:
   self.checkrow('S7_RELEASE_AUTHORITY','PASS',self.authority());self.checkrow('S7_ENVIRONMENT','PASS',self.environment());self.checkrow('S7_EXECUTION_IDENTITIES','PASS',{'Code':self.code,'Configuration':self.cfg['Configuration_Pin'],'Request':self.cfg.get('Launch_Request')});self.checkrow('S7_SCOPE_INPUTS_MEMBERSHIPS','PASS',self.load_inputs_memberships());smoke=self.runner_smoke();self.checkrow('S7_RUNNER_SMOKE','PASS',smoke)
   prepath=self.verification/'S7_Preprototype_Release.json'
   if prepath.exists():
    existing=json.loads(prepath.read_bytes());need(existing['Status']=='PASS' and existing['Binding']==self.binding,'Saved preprototype release identity differs')
    for r in existing['Checks']:read({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']})
    receipt=pin(prepath)
   else:receipt=save(prepath,{'Status':'PASS','Binding':self.binding,'Checks':self.checks,'Runner_Integration':smoke,'Substantive_Fits':0,'S8':'NOT RUN'})
   binding=save(self.root/'01_governance'/self.id/'S7_Runner_Implementation_Binding_v1.json',{'Run_ID':self.id,'Binding':self.binding,'Preprototype_Release':receipt,'Released_Components_Unchanged':True,'New_Implementation':'Identity-bound I/O checkpoints and audit journal around released numerical components','Synthetic_Integration':smoke,'Scope':[u['Unit_ID'] for u in self.units.values()],'S8':'NOT RUN'});print('S7_RUNNER_IMPLEMENTATION_BINDING',json.dumps(binding),flush=True)
   print('S7_PREPROTOTYPE_RELEASE',json.dumps(receipt),flush=True);return True
  except Exception as e:
   self.checkrow('S7_PREPROTOTYPE_RELEASE','FAIL',None,str(e));save(self.invocation/'Preparation_Failure.json',{'Status':'FAIL','Failure_Reason':str(e),'Traceback':traceback.format_exc(),'Substantive_Fits':0});return False
 def verify_prepared(self):
  p=self.cfg['Preprototype_Release'];r=self.jget(p,'S7_PREPROTOTYPE_RELEASE');need(r['Status']=='PASS' and r['Binding']==self.binding,'Preprototype release binding differs');
  for c in r['Checks']:
   need(c['Status']=='PASS','Runner precondition not PASS');self.get({'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']},'PREP_'+c['Check_ID'])
  integration=self.jget(r['Runner_Integration'],'RUNNER_INTEGRATION');need(integration['Status']=='PASS' and integration['Binding']==self.binding,'Runner smoke binding differs')
  ip=self.root/'01_governance'/self.id/'S7_Runner_Implementation_Binding_v1.json';implementation=self.jget(pin(ip),'S7_RUNNER_IMPLEMENTATION_BINDING');need(implementation['Binding']==self.binding and implementation['Preprototype_Release']==p,'S7 runner governance binding differs')
  return r
 def candidate_fold(self,graph,u,row,r):
  i=int(r['Fold_Zero_Based']);tr=r['Train_IDs'];va=r['Validation_IDs'];seed=self.R.model_seed(self.R.model_entropy(u['Family_Code'],'IBM','IBM',100,10,i,9,9,int(row['Base_Candidate_Ordinal'])),np);A=self.XS.loc[tr];V=self.XS.loc[va];ya=self.yS.loc[tr];yv=self.yS.loc[va];need(set(tr).isdisjoint(va),'Candidate fold overlap')
  task=self._task(u,'CANDIDATE_'+row['Candidate_ID']+'_I'+str(i),{self.R.s4digest(sorted(tr)):seed},Candidate_ID=row['Candidate_ID'],Inner_Fold=i,Weighting=row['Weighting'])
  details={'Candidate':row,'Inner_Fold':i,'Seed':seed,'Train_IDs':tr,'Validation_IDs':va,'X_Train':frame_hash(A),'y_Train':labels_hash(ya),'X_Validation':frame_hash(V),'y_Validation':labels_hash(yv)}
  def compute():
   estimator=self._base_candidate(u,row,tr,seed)
   try:
    with self.S4.fitting_scope([tr],list(self.XE.index),pd.concat([ya,yv]).to_dict(),'S7_CANDIDATE_INNER',u['Unit_ID'],synthetic=False):estimator.fit(A,ya,eval_set=[(V,yv)])
    p=estimator.predict_proba(V)[:,1];margin=estimator.decision_function(V);
    if not (len(p)==len(va) and np.isfinite(p).all() and ((p>=0)&(p<=1)).all()):raise NumericalCandidateError('Invalid candidate validation probabilities')
    ap=float(average_precision_score(yv,p));
    if not math.isfinite(ap):raise NumericalCandidateError('Invalid candidate AP')
    reload=cloudpickle.loads(cloudpickle.dumps(estimator));need(np.allclose(reload.predict_proba(V)[:,1],p,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(reload.decision_function(V),margin,atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Candidate save/reload agreement differs')
    result={'Candidate_ID':row['Candidate_ID'],'Inner_Fold':i,'AP':ap,'Status':'VALID','Reason':'','Population':'SOURCE_INNER','Probability_Stream':'UNCALIBRATED','Seed':seed,'Train_N':len(tr),'Validation_N':len(va),'Training_Order_SHA256':self.R.digest(tr),'Validation_Order_SHA256':self.R.digest(va),'Iteration_Audit':estimator.iteration_audit_,'Preprocessing_State_SHA256':self.S4.digest(estimator.preprocess_.state()),'Interpretation':'Source tuning evidence; not unbiased validation'}
    return {'result.json':jb(result),'source_validation_predictions.json':jb({'Row_ID':va,'Probability':p.tolist(),'Margin':margin.tolist(),'Outcome':yv.tolist()})}
   except (FloatingPointError,NumericalCandidateError,ValueError) as e:
    if isinstance(e,ValueError) and not isinstance(e,NumericalCandidateError) and not any(k in str(e) for k in ['INVALID_MARGIN','INVALID_PROBABILITIES','PROBABILITY_ROW_SUM']):raise
    result={'Candidate_ID':row['Candidate_ID'],'Inner_Fold':i,'AP':None,'Status':'INELIGIBLE','Reason':str(e),'Population':'SOURCE_INNER','Probability_Stream':'UNCALIBRATED','Seed':seed};return {'result.json':jb(result),'source_validation_predictions.json':jb({'Status':'INELIGIBLE','Reason':str(e)})}
  with graph.scope(task):folder,reused=graph.checkpoint('CANDIDATE_FOLD',details,compute,['result.json','source_validation_predictions.json'])
  result=json.loads((folder/'result.json').read_bytes());result['Checkpoint']=pin(folder/'COMMIT.json');return result
 def fit_prototype(self):
  self.preflight();self.verify_prepared();family=self.family;need(family in self.units,'Unregistered family');u=self.units[family];uid=u['Unit_ID'];folder=self.fitting/uid;folder.mkdir(exist_ok=True)
  done=folder/'Prototype_Fitting_Complete.json'
  if done.exists():
   receipt=json.loads(done.read_bytes());need(receipt['Binding']==self.binding and receipt['Unit']==u,'Completed prototype has mismatched identity')
   for p in receipt['Required_Artifacts']:read(p)
   print(uid,'COMPLETED MATCHING PROTOTYPE REUSED; no fitting repeated.',flush=True);return True
  journal=Journal(folder/'journals',self.session);graph=FitGraph(folder/'checkpoints',self.U,self.S4,self.binding,journal,'SUBSTANTIVE')
  try:
   with graph.intercept():
    scores=[];inner=sorted(self.scopes[family][2]['INNER'],key=lambda r:r['Fold_Zero_Based'])
    for index,row in enumerate(self.catalogs[family],1):
     print(uid,'candidate',index,'/',len(self.catalogs[family]),row['Candidate_ID'],flush=True)
     for split in inner:scores.append(self.candidate_fold(graph,u,row,split))
    scorepin=savecsv(folder/'Candidate_Fold_Results.csv',[{**self._common(u),**r} for r in scores]);selection=self.U.select_source_candidate(self.catalogs[family],scores,'SOURCE_INNER');chosen=next(r for r in self.catalogs[family] if r['Candidate_ID']==selection['Candidate_ID']);selectionpin=save(folder/'Source_Only_Selected_Candidate.json',{'Unit':u,'Selected':chosen,'Selection':selection,'Catalog':self.spec['Catalogs'][family+'_IBM'],'Interpretation':'Four-fold source tuning; external outcomes not read'})
    summary=[]
    for row in self.catalogs[family]:
     ss=sorted([r for r in scores if r['Candidate_ID']==row['Candidate_ID']],key=lambda r:r['Inner_Fold']);valid=all(r['Status']=='VALID' for r in ss);summary.append({**self._common(u),'Candidate_ID':row['Candidate_ID'],'Weighting':row['Weighting'],**{'Inner_AP_'+str(i):ss[i]['AP'] for i in range(4)},'Mean_Inner_AP':sum(r['AP'] for r in ss)/4 if valid else None,'Eligible':valid,'Selected':row['Candidate_ID']==chosen['Candidate_ID'],'Rejection_Reason':'; '.join(r['Reason'] for r in ss if r['Reason']),'Parameters_JSON':row['Parameters_JSON']})
    summarypin=savecsv(folder/'Candidate_Search_Comparison.csv',summary)
    threshold={};contexts=[]
    for r in sorted(self.scopes[family][2]['THRESHOLD'],key=lambda r:r['Fold_Zero_Based']):
     k=int(r['Fold_Zero_Based']);train=r['Train_IDs'];valid=r['Validation_IDs'];A=self.XS.loc[train];V=self.XS.loc[valid];rr=self.scopes[family][2]['THRESHOLD_CALIBRATION_'+str(k)];routes=self.routes[uid]['THRESHOLD'][str(k)];stops=[self.stopby[r['Stopping_ID']] for r in routes]
     print(uid,'threshold calibration parent',k,flush=True);model,modelpin,contextpin,reused=self._fit_cal_context(graph,u,chosen,A,self.yS.loc[train],'THRESHOLD_'+str(k),rr,routes,stops,[*self.XE.index,*valid])
     p=model.predict_proba(V)[:,1]
     for employee,prob in zip(valid,p):need(employee not in threshold,'Duplicate threshold OOF employee');threshold[employee]={'Probability':float(prob),'Threshold_Fold':k}
     contexts.append({'Layer':'THRESHOLD_'+str(k),'Model':modelpin,'Checkpoint':contextpin,'Context_Details':pin(Path(contextpin['Path']).parent/'context.json')})
    root=self.scopes[family][0];need(set(threshold)==set(root),'Threshold OOF cohort coverage differs');oof=np.array([threshold[i]['Probability'] for i in root]);ys=self.yS.loc[root];threshold_path=folder/'Source_Selected_Threshold.json'
    if threshold_path.exists():
     recorded=json.loads(threshold_path.read_bytes());need(recorded['Source_OOF_Probability_SHA256']==digest(oof.tolist()) and recorded['Source_y_SHA256']==labels_hash(ys) and recorded['Selected_Candidate_ID']==chosen['Candidate_ID'],'Saved threshold evidence identity differs');cut=recorded['Source_Selected_Threshold'];selected={'Selected':recorded['Selected'],'Candidates':recorded['Cutoff_Table']};cutpin=pin(threshold_path)
    else:
     selected=self.U.mcc_threshold(ys.to_numpy(),oof);cut=selected['Selected']['Threshold'];cutpin=save(threshold_path,{'Unit':u,'Source_Selected_Threshold':cut,'Selected':selected['Selected'],'Cutoff_Table':selected['Candidates'],'Source_OOF_Order_SHA256':self.R.digest(root),'Source_OOF_Probability_SHA256':digest(oof.tolist()),'Source_y_SHA256':labels_hash(ys),'Selected_Candidate_ID':chosen['Candidate_ID'],'Candidate_Selection_Design':'Parent-level source candidate selection retained; threshold optimization is not unbiased validation','External_Outcomes_Used':False})
    pp=self.predictions/uid;pp.mkdir(exist_ok=True);oofpin=savecsv(pp/'Source_Threshold_OOF_Predictions.csv',[{**self._common(u),'Row_ID':i,'Outcome':int(ys.loc[i]),'Probability_Stream':'CALIBRATED','Population':'SOURCE_THRESHOLD_OPTIMIZATION_OOF','Probability':threshold[i]['Probability'],'Threshold_Fold':threshold[i]['Threshold_Fold'],'Threshold':cut,'Predicted_Class':int(threshold[i]['Probability']>=cut),'Unbiased_Validation':False} for i in root])
    print(uid,'final full-source calibrated procedure',flush=True);model,modelpin,contextpin,reused=self._fit_cal_context(graph,u,chosen,self.XS.loc[root],ys,'FINAL',self.scopes[family][2]['FINAL_CALIBRATION'],self.routes[uid]['FINAL'],[self.stopby[r['Stopping_ID']] for r in self.routes[uid]['FINAL']],list(self.XE.index))
    contexts.append({'Layer':'FINAL','Model':modelpin,'Checkpoint':contextpin,'Context_Details':pin(Path(contextpin['Path']).parent/'context.json')});base=self.S4.raw_final_estimator(model);before=graph.counts();raw=base.predict_proba(self.XE)[:,1];cal=model.predict_proba(self.XE)[:,1];margin=base.decision_function(self.XE);need(graph.counts()==before,'Raw prediction caused fitting')
    need(np.isfinite(raw).all() and np.isfinite(cal).all() and ((raw>=0)&(raw<=1)).all() and ((cal>=0)&(cal<=1)).all() and np.allclose(raw,expit(margin),atol=1e-12,rtol=1e-10),'Final probability/orientation failed')
    reload=cloudpickle.loads(read(modelpin));need(np.allclose(reload.predict_proba(self.XE)[:,1],cal,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(self.S4.raw_final_estimator(reload).decision_function(self.XE),margin,atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Final reloaded probability/margin differs')
    need(np.allclose(model.predict_proba(self.XE.iloc[::-1])[:,1],cal[::-1],atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Shuffled external prediction alignment differs')
    state=base.preprocess_.state();statehash=self.S4.digest(state);perturb=self.XE.copy();perturb['Compensation_Raw_Monthly']*=100;model.predict_proba(perturb);need(self.S4.digest(base.preprocess_.state())==statehash,'External predictions changed source preprocessing')
    rows_master=[]
    for stream,values in [('RAW',raw),('CALIBRATED',cal)]:
     for i,p in zip(self.XE.index,values):rows_master.append({**self._common(u),'Row_ID':i,'Population':'EXTERNAL','Probability_Stream':stream,'Probability':float(p),'Threshold':cut,'Predicted_Class':int(p>=cut),'Decision_Role':'PRINCIPAL' if stream=='CALIBRATED' else 'RAW_DIAGNOSTIC_AT_UNCHANGED_CALIBRATED_CUTOFF_NOT_PRIMARY','Model_State_SHA256':modelpin['SHA256']})
    self.U.validate_rows('predictions',rows_master,list(self.XE.index));masterpin=savecsv(pp/'External_Master_Predictions_Locked.csv',rows_master)
    lockpin=save(pp/'External_Prediction_Lock_Receipt.json',{'Unit':u,'Locked_UTC':datetime.now(timezone.utc).isoformat(),'Predictions':masterpin,'HR_Master_N':len(self.XE),'Employee_Order_SHA256':self.R.digest(list(self.XE.index)),'Raw_And_Calibrated_Streams':True,'Source_Selected_Threshold':cut,'Model':modelpin,'Selected_Candidate':selectionpin,'Threshold_Evidence':cutpin,'HR_Outcomes_Read':False,'HR_Outcomes_Columns_Saved':False,'Primary_Decisions':'CALIBRATED stream only; raw probability diagnostics do not replace principal decisions','Raw_Extra_Fits':0});journal.add('EXTERNAL_PREDICTIONS_LOCKED',Mode='SUBSTANTIVE',Unit_ID=uid,Lock=lockpin)
    pay=self.XE['Compensation_Raw_Monthly'].to_numpy(float);knots=state['Rank']['Value_Knots'];ranks=base.preprocess_.rank_.transform(pay);comp=save(folder/'Final_Preprocessing_Compensation_Audit.json',{'Source_Training_N':state['Rank']['N_Source_Training'],'Source_Min':min(knots),'Source_Max':max(knots),'External_Master_N':len(pay),'Below_Source_Minimum_N':int((pay<min(knots)).sum()),'Above_Source_Maximum_N':int((pay>max(knots)).sum()),'At_Rank_Zero_N':int((ranks==0).sum()),'At_Rank_One_N':int((ranks==1).sum()),'External_Rank_Range':[float(ranks.min()),float(ranks.max())],'Source_Preprocessing_State':state,'Source_State_SHA256':statehash,'External_Refit':False,'Categories':{c:{'Unknown_External_N':int(sum(v not in state['Category_Seen'][c] for v in base.preprocess_.clean(self.XE)[c])),'Policy':state['Unknown_Policy']} for c in state['Category_Seen']}})
   # All aggregate artifacts below reference private employee/model checkpoints.
   records=journal.all();native=[r['Evidence'] for r in records if r['Event']=='NATIVE_EVIDENCE'];preps=[r['Evidence'] for r in records if r['Event']=='PREPROCESS_EVIDENCE'];raw_events={r['Evidence']['Event_ID']:r['Evidence'] for r in records if r['Event']=='FROZEN_FIT_EVENT'}
   auditpin=save(self.invocation/(uid+'_Actual_Fit_And_Stopping_Evidence.json'),{'Native':native,'Preprocessing':preps,'Fit_Events':list(raw_events.values()),'Context_Models':contexts,'Actual_Counts':graph.counts(),'Calibrator_Fit_Attempts':sum(bool(e.get('Calibrator_Fit_Attempt')) for e in raw_events.values()),'Calibrator_Fits_Completed':sum(bool(e.get('Calibrator_Fit_Completed')) for e in raw_events.values()),'HR_Outcomes_Read':False})
   required=[scorepin,selectionpin,summarypin,cutpin,oofpin,modelpin,contextpin,masterpin,lockpin,comp,auditpin]
   fitreceipt=save(done,{'Status':'FITTING_AND_PREDICTION_LOCK_COMPLETE','Unit':u,'Binding':self.binding,'Required_Artifacts':required,'Search':summarypin,'Selection':selectionpin,'Threshold':cutpin,'Final_Model':modelpin,'Prediction_Lock':lockpin,'Master_Predictions':masterpin,'Source_Threshold_OOF':oofpin,'Preprocessing_Audit':comp,'Actual_Fit_Evidence':auditpin,'Final_Model_Context':contexts[-1],'HR_Outcomes_Read':False,'Technical_Completion':'PENDING_EXTERNAL_EVALUATION_AND_VERIFICATION','S8':'NOT RUN'})
   print(uid,'source fitting and prediction lock complete',json.dumps(fitreceipt),flush=True);return True
  except Exception as e:
   save(self.invocation/(uid+'_Fitting_Failure.json'),{'Unit':u,'Status':'FAIL','Reason':str(e),'Traceback':traceback.format_exc(),'Counts':graph.counts(),'Valid_Checkpoints_Preserved':True,'Required_Remedy':'Resume same code/config/environment and unchanged inputs. Corrupted or mismatched committed checkpoints require explicit resolution; never overwrite them.'});print(uid,'FITTING FAIL',str(e),flush=True);return False
 def _unit_check(self,uid,cid,fn):
  try:observed=fn();status='PASS';reason=''
  except Exception as e:observed={'Traceback':traceback.format_exc()};status='FAIL';reason=str(e)
  return self.checkrow(cid,status,observed,reason,uid)
 def _decode_master(self,p,u,cut):
  rr=rows(read(p));need(len(rr)==622,'External master prediction row count differs');by={}
  for stream in ['RAW','CALIBRATED']:
   r=[x for x in rr if x['Probability_Stream']==stream];need([x['Row_ID'] for x in r]==list(self.XE.index) and len({x['Row_ID'] for x in r})==311,'External prediction IDs/order differ')
   for x in r:
    need(x['Unit_ID']==u['Unit_ID'] and x['Procedure_ID']==u['Procedure_ID'] and x['Fit_Scope']=='FULL_SOURCE' and x['Population']=='EXTERNAL','Prediction identity differs');pval=float(x['Probability']);need(math.isfinite(pval) and 0<=pval<=1 and float(x['Threshold'])==cut and int(x['Predicted_Class'])==int(pval>=cut),'Locked probability/threshold/classes differ')
   by[stream]=r
  need(not any(k in rr[0] for k in ['Outcome','Attrition','Attrition_Primary','Salary','Age','Sex_Gender']),'External outcomes/predictors present in locked prediction file')
  return by
 def _metric_rows(self,u,stream,m):
  required=['AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope']+(['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate'] if stream=='CALIBRATED' else [])
  rr=[]
  for metric in required+['AP_Skill']:
   value=m['AP']-m['Prevalence'] if metric=='AP_Skill' else m[metric];reason='';status='DEFINED'
   if value is None:
    status='N/A';reason=m.get('Calibration_Diagnostic_Reason','') if metric.startswith('Calibration_') else 'No negative predictions' if metric=='NPV' else 'Single-class outcome/undefined denominator'
   elif metric in ['Precision','F1'] and m.get('Zero_Positive_Predictions'):reason='Registered zero_division=0; zero positive predictions';status='DEFINED_ZERO_RULE'
   elif metric=='MCC' and m.get('Constant_Classification'):reason='Registered constant-prediction MCC=0';status='DEFINED_ZERO_RULE'
   rr.append({**self._common(u),'Population':'EXTERNAL_HR_PRIMARY','Probability_Stream':stream,'Metric':metric,'Value':value,'Status':status,'Undefined_Reason':reason,'Eligible_N':m['N'],'Positive_N':m['Positive_N'],'HR_Primary_Prevalence':m['Prevalence'],'Threshold':m.get('Threshold') if stream=='CALIBRATED' else None,'Interpretation':'External full-source prototype result; raw stream is probability diagnostic only'})
  return rr
 def verify_fit_evidence(self,u,fit):
  evidence=json.loads(read(fit['Actual_Fit_Evidence']));uid=u['Unit_ID'];family=u['Family_Code'];events=evidence['Fit_Events'];native=evidence['Native'];preps=evidence['Preprocessing'];labels=set(self.yS.index);external=set(self.XE.index);layers=self.scopes[family][2]
  def forbidden(task):
   f=set(external)
   if task['Branch'].startswith('THRESHOLD_'):
    k=int(task['Branch'].rsplit('_',1)[1]);f|=set(next(r for r in layers['THRESHOLD'] if int(r['Fold_Zero_Based'])==k)['Validation_IDs'])
   return f
  for e in events:
   task=e['Task'];need(task['Unit_ID']==uid and not set(e['Training_IDs'])&forbidden(task) and set(e['Training_IDs'])<=labels and e['Forbidden_Overlap_N']==0 and e['Synthetic'] is False,'Actual fit isolation failed')
   need(not set(e.get('Stopping_Validation_IDs',[]))&forbidden(task),'Stopping validation contains heldout/external employee')
  unique_native={n['Checkpoint']['Path']:n for n in native};expected=int(u['Candidate_Count'])*4+40
  candidate_scores=rows(read(next(p for p in fit['Required_Artifacts'] if Path(p['Path']).name=='Candidate_Fold_Results.csv')));need(len(candidate_scores)==int(u['Candidate_Count'])*4 and all(r['Status'] in ['VALID','INELIGIBLE'] for r in candidate_scores),'Missing intended candidate folds or operational failure')
  validfolds=sum(r['Status']=='VALID' for r in candidate_scores);post=[n for n in unique_native.values() if n['Phase']!='CANDIDATE_MODEL'];need(len(post)==40 and validfolds+40<=len(unique_native)<=expected,'Observed native checkpoint coverage is inconsistent with valid/ineligible candidate evidence')
  for n in unique_native.values():
   read(n['Checkpoint']);read(n['Model']);need(n['Seed']==n['Expected_Seed']==n['Task']['Expected_Seeds'][n['Parent_Set_SHA256_S4']],'Native seed audit failed');need(n['Forbidden_Overlap_N']==0,'Native forbidden overlap')
   audit=n['Iteration_Audit'];need(audit['Saved_Tree_Count']>0 and audit['Prediction_Iteration_Count']>0,'Missing native iteration state')
   if family=='CB':
    pilot=n['Phase']!='FIXED_REFIT_MODEL';need(audit['Use_Best_Model']==pilot,'CatBoost best-model flag differs')
    if pilot:need(audit['Actual_Iterations']==audit['Best_Iteration_Zero_Based']+1,'CatBoost best-iteration/tree relationship differs')
    else:need(audit['Actual_Iterations']==audit['Requested_Iterations'],'CatBoost fixed-refit tree count differs')
   elif n['Phase']=='FIXED_REFIT_MODEL' and audit['Actual_Iterations']<audit['Requested_Iterations']:
    need(audit['Resolution']=='EXPLAINED_NATIVE_NO_FURTHER_VALID_SPLIT_TERMINATION' and any('no more leaves that meet the split requirements' in r['Message'].lower() for r in n['Native_Logs']),'Unexplained LightGBM actual/requested iteration difference')
  unique_prep={r['Checkpoint']['Path']:r for r in preps}
  for p in unique_prep.values():
   state=json.loads(read(p['State']));rank=state['Rank'];need(rank['N_Source_Training']==p['Training_N'] and sum(rank['Counts'])==p['Training_N'],'Compensation fitted sample count differs');need(state['Training_IDs_SHA256']==p['Training_IDs_SHA256'],'Preprocessing training-ID hash differs')
   need(state['Scaling']=='NONE' and state['Unknown_Policy']==('NATIVE_STRINGS' if family=='CB' else 'SOURCE_MAP_UNKNOWN_NEGATIVE_ONE'),'Family preprocessing policy differs')
  return {'Event_Count':len(events),'Native_Valid_Checkpoints':len(unique_native),'Preprocessing_Valid_Checkpoints':len(unique_prep),'Seed_And_Forbidden_Overlap_Assertions':'PASS','Candidate_Selection_Limitation':'Parent-level selection retained; threshold OOF is not unbiased validation','Existing_Evidence':fit['Actual_Fit_Evidence']}
 def evaluate_prototypes(self):
  self.preflight();self.verify_prepared();need(not list((self.fitting/'worker_locks').glob('*_ACTIVE.json')),'A source worker is still active; do not evaluate concurrently')
  # Evaluation imports the frozen prediction objects but explicitly prohibits fitting.
  def deny(*a,**k):raise RuntimeError('EVALUATION_WORKER_MUST_NOT_FIT')
  self.S4.train_tree=deny;self.S4.SourcePrepared.fit=deny
  success=True
  for family,u in self.units.items():
   uid=u['Unit_ID'];folder=self.fitting/uid;done=folder/'Prototype_Fitting_Complete.json'
   if not done.exists():
    self.checkrow('S7_PROTOTYPE_READY','BLOCKED',None,'Missing completed fitting/prediction-lock receipt; source fitting was not restarted',uid);success=False;continue
   fit=json.loads(done.read_bytes());need(fit['Binding']==self.binding and fit['Unit']==u,'Prototype fitting binding differs')
   for p in fit['Required_Artifacts']:read(p)
   evaldir=self.evaluation/uid;evaldir.mkdir(exist_ok=True);final=evaldir/'Prototype_Technical_Completion.json'
   if final.exists():
    old=json.loads(final.read_bytes());need(old['Binding']==self.binding and old['Status']=='PASS','Existing evaluation receipt identity/status differs')
    for p in old['Required_Artifacts']:read(p)
    print(uid,'matching completed evaluation reused',flush=True);continue
   unitchecks=[]
   try:
    selection=json.loads(read(fit['Selection']));selected=selection['Selected'];th=json.loads(read(fit['Threshold']));cut=float(th['Source_Selected_Threshold']);lock=json.loads(read(fit['Prediction_Lock']));need(lock['HR_Outcomes_Read'] is False and lock['Source_Selected_Threshold']==cut and lock['Model']==fit['Final_Model'],'Prediction lock/model/threshold identity differs')
    master=self._decode_master(fit['Master_Predictions'],u,cut)
    unitchecks.append(self._unit_check(uid,'PREDICTION_LOCK_ALIGNMENT',lambda:{'N_Master':311,'Raw_Rows':len(master['RAW']),'Calibrated_Rows':len(master['CALIBRATED']),'Lock':fit['Prediction_Lock'],'HR_Labels_In_Lock':False}))
    evidence=self.verify_fit_evidence(u,fit)
    for cid in ['FITTING_ISOLATION','SEED_ROUTES','STOPPING_ITERATIONS','COMPENSATION_PREPROCESSING']:
     unitchecks.append(self._unit_check(uid,cid,lambda evidence=evidence:evidence))
    scores=rows(read(next(p for p in fit['Required_Artifacts'] if Path(p['Path']).name=='Candidate_Fold_Results.csv')));converted=[]
    for r in scores:converted.append({'Candidate_ID':r['Candidate_ID'],'Inner_Fold':int(r['Inner_Fold']),'AP':float(r['AP']) if r['AP'] else None,'Status':r['Status'],'Reason':r['Reason'],'Population':r['Population'],'Probability_Stream':r['Probability_Stream']})
    repeat_select=self.U.select_source_candidate(self.catalogs[family],converted,'SOURCE_INNER');need(repeat_select['Candidate_ID']==selected['Candidate_ID'],'Saved source candidate selection readback differs')
    unitchecks.append(self._unit_check(uid,'SEARCH_COVERAGE_SELECTION',lambda:{'Candidate_Count':len(self.catalogs[family]),'Intended_Inner_Folds':4,'Observed_Fold_Records':len(scores),'Selected_Candidate':selected['Candidate_ID'],'Weighting':selected['Weighting'],'Four_Valid_Folds_Required':True,'Interpretation':'Tuning only; no external outcomes used'}))
    oofrows=rows(read(fit['Source_Threshold_OOF']));root=self.scopes[family][0];need([r['Row_ID'] for r in oofrows]==root and all(float(r['Threshold'])==cut for r in oofrows),'Source threshold OOF identity/cutoff mismatch');need(digest([float(r['Probability']) for r in oofrows])==th['Source_OOF_Probability_SHA256'],'Threshold OOF probability identity differs')
    unitchecks.append(self._unit_check(uid,'CALIBRATION_THRESHOLD',lambda:{'Threshold':cut,'OOF_N':len(oofrows),'Cutoff_Construction':self.spec['Rules']['Threshold'],'Same_Source_Cutoff_Transferred':True,'Probability_Stream':'CALIBRATED principal','Raw_Diagnostics_Extra_Fits':0}))
    # No HR target column was parsed by source workers. First external label read occurs here.
    order=save(evaldir/'External_Evaluation_Order_Receipt.json',{'Unit':u,'Event':'HR_OUTCOME_READ_START','UTC':datetime.now(timezone.utc).isoformat(),'Verified_Preceding_Prediction_Lock':fit['Prediction_Lock'],'Locked_UTC':lock['Locked_UTC'],'Evaluation_Only':True,'No_Source_Fitting_In_This_Worker':True})
    raw=pd.read_csv(io.BytesIO(self.get(self.rolepins['HR_STRICT'],'HR_OUTCOMES_EVALUATION_ONLY')),dtype=str,keep_default_na=False,usecols=['Row_ID',self.hr_target['Target']]).set_index('Row_ID');ys={i:int(float(v)) for i,v in raw[self.hr_target['Target']].items() if v!=''}
    need(set(ys.values())=={0,1} and len(ys)==int(self.hr_target['Eligible_N'])==279 and sum(ys.values())==int(self.hr_target['Positive_N'])==72,'HR Primary evaluation cohort/count mismatch')
    need(self.R.digest(sorted(ys))==self.hr_target['Eligible_ID_Set_SHA256'] and self.R.digest(sorted(ys.items()))==self.hr_target['Target_ID_Label_SHA256'],'HR Primary ID/label identity differs')
    ids=[i for i in self.XE.index if i in ys];y=np.array([ys[i] for i in ids]);evaluated=[];metricrows=[];metrics={};reliability=[]
    for stream in ['RAW','CALIBRATED']:
     byid={r['Row_ID']:r for r in master[stream]};p=np.array([float(byid[i]['Probability']) for i in ids]);m=self.metrics.evaluate(y,p,cut if stream=='CALIBRATED' else None);ind=self.metrics.independent_core(y,p,cut)
     for key in ['AP','ROC_AUC','Brier','Log_Loss']+(['TP','FP','TN','FN','MCC'] if stream=='CALIBRATED' else []):
      need((m[key] is None and ind[key] is None) or (m[key] is not None and ind[key] is not None and math.isclose(float(m[key]),float(ind[key]),rel_tol=1e-10,abs_tol=1e-10)),'Independent saved metric reconstruction failed '+key)
     metrics[stream]=m;metricrows+=self._metric_rows(u,stream,m)
     for r in self.metrics.reliability(y,p):reliability.append({**self._common(u),'Probability_Stream':stream,**r})
     evaluated += [{**byid[i],'Outcome':ys[i],'Population':'EXTERNAL_HR_PRIMARY_ELIGIBLE'} for i in ids]
    # Reconstruct again from the saved evaluation CSV, retaining undefined reasons.
    evalpredpin=savecsv(self.predictions/uid/'External_Primary_Predictions_Evaluated.csv',evaluated);saved=rows(read(evalpredpin))
    for stream in ['RAW','CALIBRATED']:
     rr=[r for r in saved if r['Probability_Stream']==stream];need([r['Row_ID'] for r in rr]==ids,'Saved eligible prediction IDs/order differs');sy=np.array([int(r['Outcome']) for r in rr]);sp=np.array([float(r['Probability']) for r in rr]);back=self.metrics.independent_core(sy,sp,cut)
     for k in ['AP','ROC_AUC','Brier','Log_Loss']+(['TP','TN','FP','FN','MCC'] if stream=='CALIBRATED' else []):need(math.isclose(float(metrics[stream][k]),float(back[k]),rel_tol=1e-10,abs_tol=1e-10),'Saved-file metric reconstruction failed '+k)
    metricpin=savecsv(evaldir/'External_Performance_Results.csv',metricrows);metricjson=save(evaldir/'External_Performance_Results.json',{'Unit':u,'Results':metrics,'Predictions':evalpredpin,'Primary_Decisions':'CALIBRATED','Raw_Stream':'Probability diagnostics; no raw-specific threshold selected','Bootstrap':'NOT RUN','LR_Comparison':'NOT RUN; assigned later'});reliabilitypin=savecsv(evaldir/'External_Reliability_Bins.csv',reliability)
    unitchecks.append(self._unit_check(uid,'EXTERNAL_METRIC_READBACK',lambda:{'Metric_Module':self.cfg['Metric_Implementation'],'Source_N':1470,'Master_N':311,'Eligible_N':279,'Positive_N':72,'Independent_Reconstruction':'PASS','No_Failure_For_Poor_Performance':True,'Undefined_Metrics':[r for r in metricrows if r['Status']=='N/A']}))
    fitted=cloudpickle.loads(read(fit['Final_Model']));p=fitted.predict_proba(self.XE)[:,1];m=self.S4.raw_final_estimator(fitted).decision_function(self.XE);lockedp=np.array([float(r['Probability']) for r in master['CALIBRATED']]);lockedraw=np.array([float(r['Probability']) for r in master['RAW']]);need(np.allclose(p,lockedp,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(expit(m),lockedraw,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.array_equal(p>=cut,lockedp>=cut),'Cross-process model reload agreement differs')
    unitchecks.append(self._unit_check(uid,'RELOAD_AGREEMENT',lambda:{'Fresh_Evaluation_Process':True,'ATOL':self.policy['ATOL'],'RTOL':self.policy['RTOL'],'Class_Agreement':'EXACT','Extra_Predictive_Fits':0}))
    # Verify matching completed checkpoint nodes by identity/member readback without fitting.
    store=self.U.AtomicCheckpoint(folder/'checkpoints');commits=[]
    for p in sorted((folder/'checkpoints').glob('*/COMMIT.json')):
     c=json.loads(p.read_bytes());r=store.resume(p.parent.name,c['Identity'],c['Required']);commits.append(r['Commit'])
    unitchecks.append(self._unit_check(uid,'CHECKPOINT_RECOVERY',lambda:{'Verified_Committed_Nodes':len(commits),'Readback_Mode':'Resume identity and member hashes only','Predictive_Fits_In_Evaluation':0,'Successful_Work_Preserved':True}))
    actual=json.loads(read(fit['Actual_Fit_Evidence']));warn=[];nativeunique={r['Checkpoint']['Path']:r for r in actual['Native']}
    for n in nativeunique.values():
     for w in n['Warnings']:warn.append({'Phase':n['Phase'],'Severity':w['Category'],'Message':w['Message'],'Disposition':'RECORDED_NATIVE_WARNING'})
     for w in n['Native_Logs']:warn.append({'Phase':n['Phase'],'Severity':w['Level'],'Message':w['Message'],'Disposition':n['Iteration_Audit']['Resolution']})
    for context in actual['Context_Models']:
     cdata=json.loads(read(context['Context_Details']))
     for w in cdata.get('Calibration_Warnings',[]):warn.append({'Phase':context['Layer'],'Severity':w['Category'],'Message':w['Message'],'Disposition':'CALIBRATION_WARNING_RETAINED'})
    warnpin=savecsv(evaldir/'Warnings_and_Iteration_Dispositions.csv',warn or [{'Severity':'NONE','Message':'No warnings recorded','Disposition':'OBSERVED'}]);unitchecks.append(self._unit_check(uid,'WARNINGS_WORKLOAD',lambda:{'Actual_Counts':actual['Actual_Counts'],'Unique_Required_Native_Checkpoints':len(nativeunique),'Planned_Native_Fits':int(u['Candidate_Count'])*4+40,'Warnings_And_Native_Logs':len(warn),'All_LightGBM_Iteration_Differences':'Resolved by frozen native log/state rules; no inequality-only automatic decision'}))
    need({r['Check_ID'] for r in unitchecks}==set(UNITCHECKS) and all(r['Status']=='PASS' for r in unitchecks),'Prototype has missing/failed mandatory technical checks')
    reportpin=savecsv(evaldir/'Prototype_Technical_Verification_Report.csv',[{'Analysis_Label':LABEL,**{k:v for k,v in r.items() if k!='Observed'}} for r in unitchecks]);required=[metricpin,metricjson,reliabilitypin,evalpredpin,warnpin,reportpin,order,*[{'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']} for r in unitchecks]]
    receipt=save(final,{'Status':'PASS','Unit':u,'Binding':self.binding,'Fitting_Receipt':pin(done),'Checks':unitchecks,'Metrics':metricjson,'Performance_Table':metricpin,'Search_Table':fit['Search'],'Selection':fit['Selection'],'Threshold':fit['Threshold'],'Final_Model':fit['Final_Model'],'Master_Predictions':fit['Master_Predictions'],'Evaluation_Predictions':evalpredpin,'Actual_Fit_Evidence':fit['Actual_Fit_Evidence'],'Required_Artifacts':required,'Counts':{'Source':1470,'External_Master':311,'External_Eligible':279,'Positive':72},'S7_Overall':'PENDING_OTHER_PROTOTYPE_AND_DELIVERY','Predictive_Performance_Is_Not_Technical_Pass_Criterion':True,'S8':'NOT RUN'})
    print(uid,'prototype technical checks PASS',json.dumps(receipt),flush=True)
   except Exception as e:
    save(self.invocation/(uid+'_Evaluation_Verification_Failure.json'),{'Status':'FAIL','Reason':str(e),'Traceback':traceback.format_exc(),'Unit':u,'Completed_Fitting_Preserved':True,'No_Fitting_Restarted':True});print(uid,'EVALUATION/VERIFICATION FAIL',str(e),flush=True);success=False
  return success
 def package(self):
  self.preflight();self.verify_prepared();existing=self.verification/'S7_External_Delivery_Receipt.json'
  if existing.exists():
   old=json.loads(existing.read_bytes());need(old['S7_Complete'] is True and old['Binding']==self.binding,'Existing S7 delivery is not a matching completed run')
   for k in ['Completion_Receipt','Review_ZIP','Artifact_Inventory','Final_Verification_Report','Progress_Successor']:read(old[k])
   print('Existing completed S7 delivery verified; no packaging or fitting repeated.',flush=True);return True
  release_dir=self.verification/'reviews'/self.session;payload=release_dir/'payload';payload.mkdir(parents=True,exist_ok=False);unitreceipts={};blockers=[];unitrows=[]
  for family,u in self.units.items():
   path=self.evaluation/u['Unit_ID']/'Prototype_Technical_Completion.json'
   if not path.exists():blockers.append({'Unit_ID':u['Unit_ID'],'Reason':'Missing prototype technical completion receipt'});continue
   r=json.loads(path.read_bytes());need(r['Binding']==self.binding and r['Status']=='PASS','Prototype completion identity/status differs')
   need({x['Check_ID'] for x in r['Checks']}==set(UNITCHECKS) and all(x['Status']=='PASS' for x in r['Checks']),'Prototype mandatory checks incomplete')
   for p in r['Required_Artifacts']:read(p)
   unitreceipts[family]=(pin(path),r);unitrows += [{**self._common(u),**{k:v for k,v in row.items() if k!='Observed'}} for row in r['Checks']]
  public={};private=[]
  def copy_public(name,source):
   p=Path(source);b=p.read_bytes();public[name]=immutable(payload/name,b);return public[name]
  for p in sorted((self.fitting/'code').rglob('*')):
   if p.is_file() and p.suffix=='.py':copy_public('code/'+p.relative_to(self.fitting/'code').as_posix(),p)
  copy_public('S7_Execution_Configuration.json',Path(self.cfg['Configuration_Pin']['Path']))
  refs=save(payload/'S7_Required_Bindings.json',{'Scientific_And_Implementation_Bindings':self.binding,'Bound_References':self.refs,'Unit_Scope':self.units,'Input_Comparison':'Recorded S6 policy retained; no dataset values modified','Do_Not_Retrain_These_Units_In_S8':list(self.units.values())});public['S7_Required_Bindings.json']=refs
  globalrows=[]
  for cid in PRECHECKS:
   pre=self.jget(self.cfg['Preprototype_Release'],'PREPACKAGE_PREPROTOTYPE');r=next((r for r in pre['Checks'] if r['Check_ID']==cid),None);need(r is not None and r['Status']=='PASS','Missing preprototype gate '+cid);globalrows.append({**r,'Mandatory':True});read({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']})
  reports=[];reuse=[];htmlparts=['<!doctype html><html><head><meta charset="utf-8"><title>S7 supplementary nonlinear prototypes</title><style>body{font-family:Arial,sans-serif;max-width:1280px;margin:30px auto;color:#172033}h1,h2{color:#153958}table{border-collapse:collapse;margin:16px 0;max-width:100%;font-size:13px}th,td{padding:7px;border:1px solid #d7dfe7;text-align:left}th{background:#eef4f9}.note{background:#f5f8fb;padding:14px;border-left:4px solid #377caa}.scroll{overflow-x:auto}</style></head><body><h1>Phase S7 — Registered nonlinear prototypes</h1><p>'+LABEL+'</p><div class="note">Technical correctness is assessed separately from predictive performance. These two full-source prototypes do not determine an overall model-family winner. Inner AP is tuning evidence. Threshold OOF predictions retain parent-level candidate selection and are not unbiased validation. Source-held-out outer-refit results, LR comparisons, uncertainty and conditional analyses remain assigned to later phases.</div>']
  from html import escape
  for family,(receiptpin,r) in unitreceipts.items():
   u=r['Unit'];uid=u['Unit_ID'];selected=json.loads(read(r['Selection']))['Selected'];threshold=json.loads(read(r['Threshold']));metrics=json.loads(read(r['Metrics']))['Results'];fit=json.loads(read(r['Fitting_Receipt']));audit=json.loads(read(r['Actual_Fit_Evidence']));comp=json.loads(read(fit['Preprocessing_Audit']))
   for name,p in [('Candidate_Search_Comparison.csv',r['Search_Table']),('Selected_Candidate.json',r['Selection']),('External_Performance_Results.json',r['Metrics']),('External_Performance_Results.csv',r['Performance_Table'])]:copy_public(uid+'/'+name,Path(p['Path']))
   for name in ['Prototype_Technical_Verification_Report.csv','External_Reliability_Bins.csv','Warnings_and_Iteration_Dispositions.csv']:copy_public(uid+'/'+name,self.evaluation/uid/name)
   for c in r['Checks']:copy_public(uid+'/checks/'+c['Check_ID']+'.json',Path(c['Evidence_Path']))
   summary={'Unit':u,'Selected_Candidate':selected['Candidate_ID'],'Selected_Weighting':selected['Weighting'],'Selected_Parameters':json.loads(selected['Parameters_JSON']),'Source_Selected_Threshold':threshold['Source_Selected_Threshold'],'Source_Threshold_Optimization_MCC':threshold['Selected']['MCC'],'Source_Threshold_Score_Unbiased':False,'Counts':r['Counts'],'Final_Compensation':{k:v for k,v in comp.items() if k!='Source_Preprocessing_State'},'Actual_Workload':audit['Actual_Counts'],'Calibrator_Fit_Attempts':audit['Calibrator_Fit_Attempts'],'Calibrator_Fits_Completed':audit['Calibrator_Fits_Completed'],'Model':r['Final_Model'],'Prototype_Receipt':receiptpin,'Interpretation':'Full-source Strict IBM->HR Primary source-rank prototype; principal decisions use calibrated stream; optional weighting is part of procedure, not a pure nonlinearity effect'}
   public[uid+'/Prototype_Summary.json']=save(payload/uid/'Prototype_Summary.json',summary)
   reuse.append({'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Family':family,'Fit_Scope':'FULL_SOURCE','Counts_Within_Eight_Full_Source_Procedures':True,'Source_Receipt':receiptpin,'Final_Model':r['Final_Model'],'Selection':r['Selection'],'Threshold':r['Threshold'],'Status':'REUSE_VERIFIED_COMPLETED_PROTOTYPE_IN_S8; no duplicate scientific fit'})
   nativeunique={x['Checkpoint']['Path']:x for x in audit['Native']};iterations=[]
   for phase in ['CANDIDATE_MODEL','PILOT_MODEL','FIXED_REFIT_MODEL']:
    rr=[n for n in nativeunique.values() if n['Phase']==phase];iterations.append({'Phase':phase,'Valid_Native_Checkpoints':len(rr),'Requested_Min':min(n['Iteration_Audit']['Requested_Iterations'] for n in rr),'Requested_Max':max(n['Iteration_Audit']['Requested_Iterations'] for n in rr),'Actual_Min':min(n['Iteration_Audit']['Actual_Iterations'] for n in rr),'Actual_Max':max(n['Iteration_Audit']['Actual_Iterations'] for n in rr),'Shorter_Than_Requested_N':sum(n['Iteration_Audit']['Actual_Iterations']<n['Iteration_Audit']['Requested_Iterations'] for n in rr),'Detailed_Evidence':r['Actual_Fit_Evidence']})
   public[uid+'/Observed_Iteration_Summary.csv']=savecsv(payload/uid/'Observed_Iteration_Summary.csv',iterations)
   search=pd.DataFrame(rows(read(r['Search_Table'])));displaycols=['Candidate_ID','Weighting','Inner_AP_0','Inner_AP_1','Inner_AP_2','Inner_AP_3','Mean_Inner_AP','Eligible','Selected','Rejection_Reason'];mcal=metrics['CALIBRATED'];mraw=metrics['RAW']
   matrix=pd.DataFrame([[mcal['TN'],mcal['FP']],[mcal['FN'],mcal['TP']]],index=['Actual negative','Actual positive'],columns=['Predicted negative','Predicted positive'])
   perf=pd.DataFrame(rows(read(r['Performance_Table'])))[['Probability_Stream','Metric','Value','Status','Undefined_Reason','HR_Primary_Prevalence']]
   htmlparts += ['<h2>'+escape(uid+' — '+family+' | IBM → HR Primary | Strict | source-fitted rank')+'</h2>','<p>Source N=1470; HR master N=311; eligible HR Primary N=279, positives=72. Technical status: PASS.</p>','<p><b>Selected:</b> '+escape(selected['Candidate_ID'])+'; weighting '+escape(selected['Weighting'])+'; transferred source threshold <b>'+escape(repr(threshold['Source_Selected_Threshold']))+'</b>.</p>','<pre>'+escape(json.dumps(json.loads(selected['Parameters_JSON']),indent=2))+'</pre>','<h3>Source-only candidate search — tuning evidence</h3><div class="scroll">'+search[displaycols].to_html(index=False,escape=True)+'</div>','<h3>Observed iterations</h3>'+pd.DataFrame(iterations).drop(columns=['Detailed_Evidence']).to_html(index=False,escape=True),'<h3>External performance — HR Primary</h3>'+perf.to_html(index=False,escape=True),'<h3>Calibrated principal confusion matrix at transferred threshold</h3>'+matrix.to_html(escape=True),'<p>AP measures ranking and should be read beside HR prevalence. ROC-AUC measures positive/negative ordering. Brier and log loss assess probability quality. MCC and balanced accuracy assess transferred decisions. Calibration intercept/slope are evaluation diagnostics only; N/A reasons remain explicit. Precision/F1 zero-division conventions and constant-prediction flags are retained.</p>','<h3>Actual execution and recovery counts</h3><pre>'+escape(json.dumps(audit['Actual_Counts'],indent=2))+'</pre>','<p>Detailed warnings/iteration dispositions, seed/isolation audits, prediction locks and model identities are linked through the prototype receipt and artifact inventory.</p>']
  if blockers:htmlparts.append('<h2>Remaining blockers</h2><pre>'+escape(json.dumps(blockers,indent=2))+'</pre>')
  htmlparts.append('<p>Completed Step 5 LR findings remain primary. Benchmark-data and deployment limitations remain. HR supplementary attributes retain counts-only reporting; no original unavailable interval was modified. S8: NOT RUN.</p></body></html>')
  htmlpin=immutable(payload/'S7_Prototype_Results.html','\n'.join(htmlparts).encode());public['S7_Prototype_Results.html']=htmlpin
  reportrows=[{k:v for k,v in r.items() if k!='Observed'} for r in globalrows]+unitrows
  for b in blockers:reportrows.append({'Unit_ID':b['Unit_ID'],'Check_ID':'S7_PROTOTYPE_COMPLETE','Mandatory':True,'Status':'BLOCKED','Failure_Reason':b['Reason']})
  reportpin=savecsv(payload/'Supplementary_Nonlinear_S7_Verification_Report_v1.csv',reportrows);reusepin=savecsv(payload/'S7_Full_Source_Prototype_Reuse_Register.csv',reuse or [{'Status':'NOT_COMPLETE'}]);ready=not blockers and len(unitreceipts)==2 and all(r['Status']=='PASS' for r in reportrows)
  progress_source=self.release['Progress_Successor'];previous=rows(self.get(progress_source,'S6_PROGRESS_SUCCESSOR'));need(len([r for r in previous if r['Phase']=='S7'])==1,'S6 progress register lacks unique S7 row');pending=[]
  for r in previous:
   row=dict(r)
   if row['Phase']=='S7':row['Status']='TECHNICAL_CHECKS_COMPLETE_DELIVERY_PENDING' if ready else 'BLOCKED';row['Evidence']=json.dumps({'Verification':reportpin,'Prototype_Reuse_Register':reusepin})
   pending.append(row)
  progress_pending=savecsv(payload/'Supplementary_Nonlinear_Phase_Progress_Register_S7_Pending_Delivery.csv',pending)
  statuspin=save(payload/'S7_Prepackaging_Status.json',{'S7_Complete':False,'Prototype_Technical_Checks_Complete':ready,'Delivery':'PENDING_ARCHIVE_READBACK','Blockers':blockers,'Prototype_Receipts':{f:p for f,(p,_) in unitreceipts.items()},'S8':'NOT RUN'})
  # Inventory only this run's scientific artifacts and referenced dependencies;
  # never recursively copy old archives or employee/model records into review ZIP.
  inventory=[]
  for role,root in [('source_fitting',self.fitting),('predictions',self.predictions),('evaluation',self.evaluation),('verification',self.verification)]:
   for p in sorted(root.rglob('*')):
    if not p.is_file() or p.suffix=='.zip' or (role=='verification' and any(x in ['reviews','archives','deliveries','launches'] for x in p.relative_to(root).parts)):continue
    classification='PRIVATE_EMPLOYEE_MODEL_OR_EXECUTION_EVIDENCE'
    if p.suffix=='.py' or p.name in ['Candidate_Search_Comparison.csv','Source_Only_Selected_Candidate.json']:classification='CODE_OR_AGGREGATE'
    inventory.append({'Folder_Role':role,'Exact_Path':str(p),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size,'Review_Treatment':classification,'Status':'EXISTING_OBSERVED_ARTIFACT; historical failed/uncommitted attempts are not completion proof'})
    if len(inventory)%100==0:print('Inventory hashing this run’s observed files:',len(inventory),flush=True)
  for role,p in self.refs.items():inventory.append({'Folder_Role':'bound_reference','Exact_Path':p['Path'],'SHA256':p['SHA256'],'Bytes':Path(p['Path']).stat().st_size,'Review_Treatment':'EXACT_REFERENCE_ONLY','Status':role})
  invpin=savecsv(payload/'Supplementary_Nonlinear_S7_Artifact_Inventory_v1.csv',inventory)
  for p in payload.rglob('*'):
   if p.is_file():need(not p.is_symlink(),'Symlink prohibited in review payload')
  hashrows=[{'Member_Path':p.relative_to(payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.rglob('*')) if p.is_file()]
  hashpin=save(payload/'S7_Payload_SHA256.json',{'Members':hashrows,'Scope':'Excludes this hash list, archives and all external delivery records'})
  archive=self.verification/'archives'/('S7_'+self.session+'_Review.zip');archive.parent.mkdir(exist_ok=True);import zipfile
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
   for p in sorted(payload.rglob('*')):
    if p.is_file():z.write(p,p.relative_to(payload).as_posix())
  with zipfile.ZipFile(archive) as z:
   expected={r['Member_Path'] for r in hashrows}|{'S7_Payload_SHA256.json'};need(set(z.namelist())==expected and len(z.namelist())==len(expected) and z.testzip() is None,'S7 review archive count/member/CRC differs')
   for r in hashrows:need(sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==r['Bytes'],'Review archive member hash differs')
  archivepin=pin(archive);external=self.verification/'deliveries'/self.session;external.mkdir(parents=True,exist_ok=False)
  packpin=save(external/'S7_PACKAGES.json',{'Check_ID':'S7_PACKAGES','Status':'PASS','Archive':archivepin,'Member_Count':len(expected),'Employee_Predictions_Memberships_Models_In_Review':False,'Originals_Preserved':True})
  finalreport=savecsv(external/'Supplementary_Nonlinear_S7_Verification_Report_Final.csv',reportrows+[{'Check_ID':'S7_PACKAGES','Mandatory':True,'Status':'PASS','Evidence_Path':packpin['Path'],'Evidence_SHA256':packpin['SHA256'],'Failure_Reason':''}])
  completed=[]
  for row in previous:
   r=dict(row)
   if r['Phase']=='S7':r['Status']='COMPLETE_PROTOTYPES_AND_DELIVERY' if ready else 'BLOCKED';r['Evidence']=json.dumps({'Verification':finalreport,'Archive':archivepin,'Prototype_Reuse_Register':reusepin})
   completed.append(r)
  need([r for r in completed if r['Phase']!='S7']==[r for r in previous if r['Phase']!='S7'],'Another phase progress row changed')
  progresspin=savecsv(self.root/'01_governance'/self.id/'successors'/self.session/'Supplementary_Nonlinear_Phase_Progress_Register_S7_Final.csv',completed)
  receipt=save(external/'Supplementary_Nonlinear_S7_Completion_Receipt_v1.json',{'Run_ID':self.id,'Issued_UTC':datetime.now(timezone.utc).isoformat(),'S7_Complete':ready,'Prototype_Receipts':{f:p for f,(p,_) in unitreceipts.items()},'Blockers':blockers,'Binding':self.binding,'Final_Verification_Report':finalreport,'Artifact_Inventory':invpin,'Payload_Hash_List':hashpin,'Review_ZIP':archivepin,'Packaging_Check':packpin,'Progress_Successor':progresspin,'Prototype_Reuse_Register':reusepin,'Results_HTML':htmlpin,'Scopes_Not_Run':['120 outer units','remaining six full-source procedures','conditional compensation/target sensitivities','fairness','bootstrap and LR comparisons'],'S8':'NOT RUN','Completion_Rule':'Both registered prototype technical checks and completed archive readback; predictive performance is not a PASS criterion','Original_LR_Work':'Preserved as primary','Post_Packaging_Records':'Final report, final progress successor, packaging check and this receipt are external to the review payload; archive hash is external to itself'})
  delivery={'Run_ID':self.id,'S7_Complete':ready,'Binding':self.binding,'Completion_Receipt':receipt,'Review_ZIP':archivepin,'Artifact_Inventory':invpin,'Final_Verification_Report':finalreport,'Progress_Successor':progresspin,'Archive_Verification':'PASS','S8':'NOT RUN'}
  if ready:save(existing,delivery)
  else:save(external/'S7_Incomplete_Delivery_Receipt.json',delivery)
  save(self.invocation/'Packaging_Result.json',delivery);print('S7_COMPLETE',ready,'REVIEW_ZIP',json.dumps(archivepin),'COMPLETION_RECEIPT',json.dumps(receipt),flush=True);return ready
 def smoke_reload(self,request):
  self.authority();self.environment();record=request['Smoke_Reload'];base=self.verification/'smoke'
  for key in ['Model','Fixture','Expected']:
   need(Path(record[key]['Path']).resolve().is_relative_to(base.resolve()),'Smoke reload reference outside synthetic scope');read(record[key])
  raw=pd.read_csv(io.BytesIO(read(record['Fixture'])),dtype=str,keep_default_na=False);need(raw.Row_ID.str.startswith('SYN_').all(),'Smoke reload requires synthetic IDs');X=clean_frame(raw,self.policy['STRICT']['Columns'],self.policy['STRICT']['Numeric_Columns']);X.attrs['Data_Role']='EXTERNAL';model=cloudpickle.loads(read(record['Model']));expected=json.loads(read(record['Expected']));p=model.predict_proba(X);margin=self.S4.raw_final_estimator(model).decision_function(X)
  need(np.allclose(p,np.asarray(expected['Probability']),atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(margin,np.asarray(expected['Margin']),atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Fresh-process smoke reload differs')
  output=Path(record['Output_Path']);need(output.resolve().is_relative_to(base.resolve()),'Smoke output outside scope');save(output,{'Status':'PASS','PID':os.getpid(),'Parent_PID':os.getppid(),'Environment_SHA256':self.env_hash,'Model':record['Model'],'Fixture':record['Fixture'],'Synthetic_N':len(X),'Predictive_Fits':0,'ATOL':self.policy['ATOL'],'RTOL':self.policy['RTOL']});return True
