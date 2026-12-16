"""Phase10 only: registered HR A/B target sensitivities and activated C5 extension."""
from phase7_common import *
from phase7_engine import MainTransfer
from phase9_engine import Phase9
from phase8_metrics import metrics,compare,PROB,CLASS
import sys,copy,traceback,base64
CHECKS={'P10_AUTHORITY': 'Frozen v5, prior1-9, exact environment, released implementations and current v2 activation', 'P10_SCOPE_MEMBERSHIPS': 'Exact12new+12reuse matrix, target labels/counts and target-specific folds/seeds', 'P10_COMPATIBILITY': 'Synthetic source rank and domain routing; source-only learned states; bootstrap validity', 'P10_T_EXECUTION': 'Four source-rank target procedures with source-only four-C search', 'P10_I_EXECUTION': 'Eight currently activated fixed-T-parent-C compensation procedures', 'P10_REUSE_EVALUATIONS': 'Twelve IBM-source reuse evaluations; missing predictions only from verified existing fitted models', 'P10_FIT_ISOLATION': 'Actual fitting/calibration/threshold containment, LR settings, convergence and316basefits', 'P10_RESULTS': 'Twenty-four employee-aligned saved evaluations and frozen metric reconstruction', 'P10_UNCERTAINTY': 'Separate A/B frames,800estimands,2000draws,paired within-target comparisons only', 'P10_PRESENTATION': 'Readable Primary/A/B and compensation tables and figures', 'P10_PRESERVATION': 'Historical sources, parent predictions, frozen folds and activation unchanged', 'P10_OUTPUT_READBACK': 'Required counts, complete outputs, receipts and exact hash readback'}

class Phase10(Phase9):
 def __init__(self,project,spec,modules,resume='',retry=(),fixture=False,path_map=None,force_new_pretraining=False):
  self.project=Path(project);self.delivery_spec=spec;self.modules=modules;self.fixture=fixture;self.path_map=path_map or {};self.retry=set(retry);self.originals={};self.sources={};self.rows={};self.public=[];self.private=set();self.receipts={};self.failed={};self.session_base_fits=0;self.session_reused_scopes=0;self.session_new_scopes=0;self.finished=False;self.reuse_receipts={};self.scopes=[];self.frames_data={}
  self.delivery_identity=digest(spec)
  for k,b in modules.items():need(hb(b)==spec['Modules'][k]['SHA256'],'Executing code hash conflict '+k)
  pointer=self.project/'02_transfer_governance/Step5_Phase10_Execution_Pointer_v1.json'
  root=Path(resume) if resume else Path(json.loads(pointer.read_bytes())['Run_Folder']) if pointer.is_file() else None
  if force_new_pretraining:
   need(not resume,'A preparation successor cannot also request resume')
   if root:
    prior=json.loads((root/'Run_Started.json').read_bytes());source=Path(prior['Folders']['source'])
    need(not (root/'Final_Receipt.json').exists() and not list(source.rglob('*')) and not list((root/'scopes').glob('*.json')) and not list((root/'reuse').glob('*.json')),'Preparation successor refused: existing fits/evaluations require separate recovery')
   root=None
  if root:
   need(root.resolve().is_relative_to((self.project/'14_step5_verification').resolve()),'Exact P10 resume must be within14_step5_verification')
   started=json.loads((root/'Run_Started.json').read_bytes());need(started['Specification_SHA256']==self.delivery_identity,'Incompatible Phase10 resume; preserve run and inspect differences, no auto restart');self.id=started['Run_ID'];self.paths={k:Path(v) for k,v in started['Folders'].items()}
  else:
   self.id='P10_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
   folders={'source':'05_source_model_refitting','result':'09_target_sensitivity','compensation':'04_compensation_transformations','calibration':'10_calibration_and_thresholds','verification':'14_step5_verification','governance':'02_transfer_governance'}
   self.paths={k:self.project/v/self.id for k,v in folders.items()}
   for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
   atomic(self.paths['verification']/'Run_Started.json',jb({'Run_ID':self.id,'Specification_SHA256':self.delivery_identity,'Folders':self.paths,'Fixture_Only':fixture,'Permitted_New_Fits':'T01-T04 + I01-I08 full-source only'}));atomic(pointer,jb({'Run_Folder':str(self.paths['verification']),'Run_ID':self.id,'Specification_SHA256':self.delivery_identity}))
  self.out=self.paths['verification'];self.finished=(self.out/'Final_Receipt.json').is_file()
  for name,b in modules.items():self.put('code/'+name+'.py',b,public=True)
  self.put('code/Phase10_Specification.json',jb(spec),public=True);request=base64.b64decode(spec['Request_Base64']);need(hb(request)==spec['Request_SHA256'],'Request hash conflict');self.put('code/User_Phase10_Request.txt',request,public=True)
  fp=self.out/'Active_Scope_Failures.json';self.failed=json.loads(fp.read_bytes()) if fp.is_file() else {}
  if not self.finished:self.flush()
  print('Phase10 run:',self.out,'\nScope:12 new procedures +12 reuse evaluations; no outer sensitivities or Phase11.',flush=True)

 def flush(self):
  rows=[]
  for k,title in CHECKS.items():
   r=self.rows.get(k,{});p=r.get('Evidence',{});rows.append({'Check_ID':k,'Domain':'PHASE10_TARGET_SENSITIVITIES','Check':title,'Status':r.get('Status','NOT_RUN'),'Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Failure_Reason':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_File':p.get('Path',''),'Evidence_SHA256':p.get('SHA256','')})
  for k in ['PHASE11_FAIRNESS_BLIND','FIXED_C_BASELINES','ABLATIONS_ALTERNATIVE_SEEDS','TECHNICAL_REPEATS','FINAL_VERIFICATION']:rows.append({'Check_ID':k,'Domain':'LATER_SEPARATE','Check':k,'Status':'NOT_RUN','Observed':'Not executed by Phase10','Failure_Reason':'Separate later scope'})
  atomic(self.out/'Step5_Verification_Report.csv',csvbytes(rows))
 def authority(self):
  a=Phase9.__new__(Phase9);a.project=self.project;a.delivery_spec=self.delivery_spec['Prior_Phase9_Specification'];a.delivery_identity=digest(a.delivery_spec);a.fixture=self.fixture;a.path_map=self.path_map;a.out=self.out/'prior_authority';a.out.mkdir(exist_ok=True);a.paths={k:a.out for k in ['verification','source','result','compensation','calibration','governance']};a.originals={};a.sources={};a.public=[];a.private=set()
  for n in a.delivery_spec['Modules']:a.put('code/'+n+'.py',self.modules[n],public=True)
  Phase9.authority(a);Phase9.parents_matrix(a)
  for key in ['spec','relocation','p5_binding','u','met','members','p4','inputs','target','allroles','seeds','canonical','memberpin','layer_names','data_paths','marital','_features','_source','impl','reference_maps','parents','parent_scopes','lrsettings','grids']:
   setattr(self,key,getattr(a,key))
  self.originals.update(a.originals);self.sources.update(a.sources);self.public.extend(a.public);self.prior_validator=a
  summary=json.loads(self.extra('P9_SUMMARY'));report=readcsv(self.extra('P9_REPORT'));need(summary['Phase9_Complete'] and summary['C5_Status']=='TRIGGERED' and not summary['Phase10_Executed'],'Phase9 completion/activation conflict');need(len([r for r in report if r['Domain']=='PHASE9_COMPENSATION' and r['Status']=='PASS'])==11,'Phase9 mandatory checks not all passed')
  self.prior_progress=self.extra('P9_PROGRESS');p=readcsv(self.prior_progress);need(len(p)==13 and all(r['Status'].startswith('COMPLETE') for r in p[:9]),'Prior progress incomplete through9')
  self.p9inv={r['Exact_Path']:r for r in readcsv(self.extra('P9_INVENTORY'))};self.prior_metrics=pd.read_csv(io.BytesIO(self.extra('P9_RESULTS')),float_precision='round_trip');self.prior_experiment_rows=readcsv(self.extra('P9_EXPERIMENT_CURRENT'))
  self.binding_pin=self.delivery_spec['Extra_Controls']['ACTIVATION_BINDING'];binding=json.loads(self.extra('ACTIVATION_BINDING'));receipt=json.loads(self.extra('ACTIVATION_RECEIPT'));need(receipt['Status']=='PASS' and receipt['Binding']==self.binding_pin and receipt['Successor']==binding['Successor_Register'],'Activation clarification receipt/binding conflict')
  for key in ['Original_Register','Successor_Register','C5_Gate','Phase9_Summary','Consumer_Code']:
   pin=binding[key];self.bound(pin['Path'],pin['SHA256'],'ACTIVATION_'+key)
  need(binding['Phase9_Summary']==self.delivery_spec['Extra_Controls']['P9_SUMMARY'],'Activation binding refers to another Phase9 review')
  code=self.put('code/Released_Phase10_Activation_v2.py',self.bound(binding['Consumer_Code']['Path'],binding['Consumer_Code']['SHA256'],'ACTIVATION_CONSUMER'),public=True);consumer=self.module(code,'step5_phase10_activation_v2_'+binding['Consumer_Code']['SHA256'][:16])
  if self.fixture:
   realpath=consumer.Path
   class Redirect:
    def __new__(_,p):return self.path(p)
   consumer.Path=Redirect
   try:self.activated=consumer.load_phase10_activated_scope(self.binding_pin['Path'],self.binding_pin['SHA256'])
   finally:consumer.Path=realpath
  else:self.activated=consumer.load_phase10_activated_scope(self.binding_pin['Path'],self.binding_pin['SHA256'])
  need(len(self.activated)==16 and all(r['Activation_Status']=='TRIGGERED' for r in self.activated),'Current activation must carry entire16-role extension');self.current_activation='TRIGGERED'
  rankpin=self.p4['Source_Rank_Code'];rp=self.put('code/Released_Source_Rank.py',self.bound(rankpin['Path'],rankpin['SHA256'],'SOURCE_RANK_CODE'),public=True);self.impl.configure_verified_source_rank(rp,rankpin['SHA256'])
  self.rank_rt=self.module(self.out/'code/phase10_rank_runtime.py','step5_p10_rank_runtime_'+self.delivery_spec['Modules']['phase10_rank_runtime']['SHA256'][:16]);self.comp_rt=self.module(self.out/'code/phase9_runtime.py','step5_p10_comp_runtime_'+self.delivery_spec['Modules']['phase9_runtime']['SHA256'][:16]);self.rt=self.rank_rt
  self.rank_scope=self.module(self.out/'code/phase10_rank_scope.py','step5_p10_rank_scope');self.comp_scope=self.module(self.out/'code/phase10_comp_scope.py','step5_p10_comp_scope');self.reuse_receipts={};self.frames_data={};self.parent_sources={}
  need(self.grids['HR']==[.001,.01,.1,1],'Frozen HR candidate grid conflict')
  self.put('Phase10_Current_Activation_Binding.json',jb({'Binding':self.binding_pin,'Activation_Control_Field':'Activation_Status','Activation_Status':'TRIGGERED','Historical_Field':'Historical_Frozen_Status','Conditional_Roles':[r['Fit_ID'] for r in self.activated]}),public=True)
  return {'Prior_Phases':'Verified1-9 exact records and released relocation','Current_Activation':'TRIGGERED','Scope_Control':'Activation_Status only; frozen status is historical','Phase9_Run':self.delivery_spec['P9_Run'],'No_Fits':True}
 def label_series(self,cohort):
  t=self.target[cohort];domain='IBM' if cohort=='IBM' else 'HR';f=pd.read_csv(self.data_paths[domain+'_EXPANDED'],dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID',t['Target']]).set_index('Row_ID')[t['Target']];need(f.index.is_unique,'Duplicate label Row_IDs');y=pd.to_numeric(f.loc[f.ne('')],errors='raise').astype(int)
  need(set(y)=={0,1} and len(y)==int(t['Eligible_N']) and int(y.sum())==int(t['Positive_N']),'Target counts conflict '+cohort);need(digest(sorted(y.index.tolist()))==t['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(v)) for i,v in y.items()))==t['Target_ID_Label_SHA256'],'Target identity conflict '+cohort);return y
 def scope_matrix(self):
  for co,(n,pos) in {'HR_A':(295,88),'HR_B':(311,104),'IBM':(1470,237)}.items():
   need(int(self.target[co]['Eligible_N'])==n and int(self.target[co]['Positive_N'])==pos,'Requested/frozen counts conflict '+co);self.label_series(co)
  frozen={r['Fit_ID']:r for r in self.allroles};activated={r['Fit_ID']:r for r in self.activated};self.scopes=[]
  for fit in [f'T{i:02d}' for i in range(1,5)]+[f'I{i:02d}' for i in range(1,9)]:
   r=frozen[fit];is_t=fit.startswith('T');need(r['Cohort'] in ['HR_A','HR_B'] and r['Feature_Configuration'] in ['Strict','Expanded'] and r['s']=='100' and r['Alternative_Offset']=='0','Unexpected registered source role '+fit)
   if not is_t:
    ar=activated[fit]
    for k,v in r.items():need(ar.get('Historical_Frozen_Status' if k=='Status' else k)==v,'Activation/frozen register scope conflict '+fit+'/'+k)
    need(ar['Activation_Status']=='TRIGGERED' and r['Fixed_C_Parent'] in frozen,'Extension not currently activated')
   need(r['Representation']==('source_rank' if is_t else r['Representation']) and r['C_Rule']==('SOURCE_ONLY_SEARCH' if is_t else 'REUSE_SELECTED_PARENT'),'Source tuning rule conflict')
   group=r['Membership_Group'];layers=self.members[group];need(len(layers)==23,'Missing target-specific membership records');root=next(v for v in layers if v['Layer']=='INNER')['Parent_IDs'];y=self.label_series(r['Cohort']);need(set(root)==set(y.index) and len(root)==len(y),'Membership source cohort differs')
   expected={'INNER':51100,'THRESHOLD':54100,'FINAL_CALIBRATION':57100,**{'THRESHOLD_CALIBRATION_'+str(k):57000+k for k in range(4)},'LR_INITIALIZATION':53100};seed={v['Component']:int(v['Seed']) for v in self.seeds if v['Fit_ID']==fit};need(seed==expected,'Frozen seed conflict '+fit)
   for layer in self.layer_names:
    ls=sorted([v for v in layers if v['Layer']==layer],key=lambda v:v['Fold_Zero_Based']);need(len(ls)==(4 if layer in ['INNER','THRESHOLD'] else 3),'Wrong fold count');parent=ls[0]['Parent_IDs'];seen=[]
    if layer.startswith('THRESHOLD_CALIBRATION_'):
     threshold=next(v for v in layers if v['Layer']=='THRESHOLD' and v['Fold_Zero_Based']==int(layer.rsplit('_',1)[1]));need(parent==threshold['Train_IDs'],'Threshold calibration parent nesting conflict')
    else:need(parent==root,'Unexpected full-source parent/order')
    for v in ls:
     tr,va,pa=map(set,[v['Train_IDs'],v['Validation_IDs'],v['Parent_IDs']]);need(v['Cohort']==r['Cohort'] and v['Seed']==seed[layer] and not v['Source_Held_Out_IDs'] and not tr&va and tr|va==pa and pa==set(parent) and pa<=set(root),'Membership seed/nesting/disjointness conflict');need(set(y.loc[v['Train_IDs']])=={0,1} and set(y.loc[v['Validation_IDs']])=={0,1},'Calibration/validation class support missing');seen+=v['Validation_IDs']
    need(Counter(seen)==Counter(parent),'Validation fold coverage conflict')
   columns=self.canonical[:4] if r['Feature_Configuration']=='Strict' else self.canonical;need(json.loads(r['Columns'])==columns,'Frozen feature order conflict')
   s={'Fit_Unit_ID':fit,'Procedure_ID':fit,'Evaluation_Role_ID':fit,'Parent_Procedure_ID':r['Fixed_C_Parent'],'Fit_Scope':'FULL_SOURCE','Source_Cohort':r['Cohort'],'HR_Target':r['Cohort'],'External_Cohort':'IBM','Source_Domain':'HR','External_Domain':'IBM','Direction':'HR -> IBM','Configuration':r['Feature_Configuration'],'Representation':r['Representation'],'Membership_Group':group,'Membership_Path':self.memberpin['Path'],'Membership_SHA256':self.memberpin['SHA256'],'Train_IDs':root,'Heldout_IDs':[],'Train_N':len(root),'Heldout_N':0,'Source_Repetition':'NOT_APPLICABLE','Source_Outer_Fold':'NOT_APPLICABLE','LR_Seed':seed['LR_INITIALIZATION'],'Outer_Seed':'NOT_APPLICABLE','s':100,'Prediction_Reuse_Status':'NEW_PHASE10_SOURCE_PROCEDURE','Parent_Receipt':None};self.scopes.append(s)
  self.evaluation_scopes=[]
  aliases={'HR A':('HR_A',None),'HR B':('HR_B',None),'HR A Strict':('HR_A','Strict'),'HR A Expanded':('HR_A','Expanded'),'HR B Strict':('HR_B','Strict'),'HR B Expanded':('HR_B','Expanded')}
  for eid in [f'E{i:02d}' for i in range(1,13)]:
   r=frozen[eid];need(r['Scope']=='REUSE_EVALUATION' and r['External_Cohort'] in aliases,'Unresolved frozen target mapping '+eid);co,config=aliases[r['External_Cohort']];pid=r['Procedure_ID'];pr=frozen[pid];need(pr['Cohort']=='IBM','Reuse procedure must have IBM source');need(config is None or config==pr['Feature_Configuration'],'Reuse feature configuration differs')
   if eid in activated:
    for k,v in r.items():need(activated[eid].get('Historical_Frozen_Status' if k=='Status' else k)==v,'Activated evaluation mapping conflict')
   s={'Evaluation_Role_ID':eid,'Fit_Unit_ID':pid,'Procedure_ID':pid,'Parent_Procedure_ID':pr['Fixed_C_Parent'],'Fit_Scope':'FULL_SOURCE','Source_Cohort':'IBM','HR_Target':co,'External_Cohort':co,'Source_Domain':'IBM','External_Domain':'HR','Direction':'IBM -> HR','Configuration':pr['Feature_Configuration'],'Representation':pr['Representation'],'Source_Repetition':'NOT_APPLICABLE','Source_Outer_Fold':'NOT_APPLICABLE','Prediction_Reuse_Status':'REUSED_SAVED_HR_MASTER'};self.evaluation_scopes.append(s)
  need(len(self.scopes)==12 and len(self.evaluation_scopes)==12,'Phase10 scope count conflict');self.allscopes=self.scopes+self.evaluation_scopes
  for s in self.allscopes:
   if s['Representation']!='source_rank':
    parents=[v for v in self.allscopes if v['Representation']=='source_rank' and all(v[k]==s[k] for k in ['HR_Target','Direction','Configuration'])];need(len(parents)==1,'Ambiguous matched comparison');s['Comparison_Parent_Evaluation_Role_ID']=parents[0]['Evaluation_Role_ID']
   else:s['Comparison_Parent_Evaluation_Role_ID']=''
  self.matrix=[self.public_scope(s) for s in self.allscopes];self.put('Phase10_Required_Execution_Matrix.csv',csvbytes(self.matrix),public=True)
  self.identity=digest({'Delivery':self.delivery_identity,'Authority':self.originals,'Matrix':self.matrix,'Activation':self.binding_pin});self.put('Pretraining_Phase10_Configuration.json',jb({'Identity':self.identity,'Matrix':self.matrix,'LR':self.lrsettings,'HR_C_Grid':self.grids['HR'],'Memberships':self.memberpin,'Released_Compensation':self.p4,'Activation':self.binding_pin,'Counts':{'New_T':4,'New_I':8,'Reuse_E':12,'External_Cells':24,'Nested_Sensitivity_Scopes':0,'Planned_Base_Fits':316},'Uncertainty':'Conditional employee bootstrap; within-target compensation pairing only; no cross-target inferential pairing'}),public=True)
  return {'New_T':4,'New_I':8,'Reuse_E':12,'External_Cells':24,'Planned_Base_LR_Fits':316,'Outer_Sensitivity_Refits':0,'HR_Master_Reference_N':311}
 def progress(self,s,stage):
  obj={'Evaluation_Role_ID':s['Evaluation_Role_ID'],'Procedure_ID':s['Procedure_ID'],'Target':s['HR_Target'],'Representation':s['Representation'],'Stage':stage,'New_Procedures_Complete':len(self.receipts),'Required_New_Procedures':12,'Reuse_Evaluations_Complete':len(getattr(self,'reuse_receipts',{}))};atomic(self.out/'Live_Progress.json',jb(obj));print(json.dumps(obj),flush=True)
 def prediction_records(self,s,*args,**kwargs):
  rows=MainTransfer.prediction_records(self,s,*args,**kwargs)
  for r in rows:r.update(Evaluation_Role_ID=s['Evaluation_Role_ID'],Parent_Procedure_ID=s['Parent_Procedure_ID'],Compensation_Representation=s['Representation'],Prediction_Reuse_Status=s['Prediction_Reuse_Status'],HR_Target=s['HR_Target'])
  return rows
 def execute_new(self,kind):
  for s in [s for s in self.scopes if s['Procedure_ID'].startswith(kind)]:
   try:
    if kind=='I':
     p=next(v for v in self.scopes if v['Procedure_ID']==s['Parent_Procedure_ID']);r=self.load_receipt(p);need(r and r['Status']=='VERIFIED_COMPLETE','Matching T parent not complete');need(p['Source_Cohort']==s['Source_Cohort'] and p['Configuration']==s['Configuration'] and p['Membership_Group']==s['Membership_Group'] and p['LR_Seed']==s['LR_Seed'],'T/I controlled comparison differs');s.update(Fixed_C=float(r['Selected_C']),Parent_Selected_Candidate_ID=r['Selected_Candidate_ID'],Parent_Receipt=ref(self.receipt_path(p['Procedure_ID'])))
    if self.load_receipt(s):continue
    self.rt=self.rank_rt if kind=='T' else self.comp_rt
    if kind=='I':self.rt.REPRESENTATION=s['Representation'];self.rt.REFERENCE_MAPS=self.reference_maps if s['Representation']=='transductive' else ()
    runner=(self.rank_scope if kind=='T' else self.comp_scope).SourceScope(self,s);r=runner.run();self.commit_scope(s,r);self.session_new_scopes+=1
   except Exception as exc:
    self.failed[s['Fit_Unit_ID']]=str(exc);atomic(self.out/'Active_Scope_Failures.json',jb(self.failed));atomic(self.out/'failures'/(s['Fit_Unit_ID']+'_'+uuid.uuid4().hex[:6]+'.json'),jb({'Failure_Reason':str(exc),'Traceback':traceback.format_exc()}));raise
  selected=[s for s in self.scopes if s['Procedure_ID'].startswith(kind)];need(all(self.load_receipt(s) for s in selected),'Incomplete required new procedures');return {'Kind':kind,'Complete':len(selected),'Session_New_Base_Fits':self.session_base_fits,'New_IBM_Training_Fits':0}
 def scope_isolation(self):
  for s in self.scopes:
   r=self.load_receipt(s);need(r and all(r['Technical_Checks'].values()),'Incomplete scope '+s['Procedure_ID']);expected=37 if s['Procedure_ID'].startswith('T') else 21;need(r['Base_Fits']==expected and r['Components']==(22 if expected==37 else 6),'Unexpected component/fit counts')
   idx=json.loads(self.bound(r['Component_Index']['Path'],r['Component_Index']['SHA256'],'PHASE10_COMPONENT_INDEX'))
   for name,ent in idx.items():
    commit=json.loads(self.bound(str(Path(ent['Attempt'])/'commit.json'),ent['Commit_SHA256'],'COMPONENT_COMMIT'));pin=next(v for v in commit['Files'] if v['Path'].endswith('data.json.gz'));d=json.loads(gzip.decompress(self.bound(pin['Path'],pin['SHA256'],'COMPONENT_TRACE')));meta=d['Meta'];need(meta['External_Outcomes_In_Fit_Interface'] is False,'External outcome leakage interface')
    if not name.startswith('INNER_'):need(meta['Converged'],'Selected component failed convergence')
    need(meta['Actual_LR']['Parameters']=={'C':float(meta['C']),'random_state':s['LR_Seed'],**self.lrsettings},'Actual LR parameter conflict')
    if s['Procedure_ID'].startswith('I'):need(float(meta['C'])==s['Fixed_C'] and not name.startswith('INNER_'),'Fixed T-parent C violated')
    need(Counter(self.rt.digest(ids) for ids in meta['Allowed'])==Counter(t['Train_Order_SHA256'] for t in d['Trace']),'Actual source fitting containment differs')
    for t in d['Trace']:need(set(t['Train_IDs'])<=set(s['Train_IDs']) and not set(t['Train_IDs'])&set(meta['Validation_IDs']) and t['State']['Representation']==s['Representation'],'Heldout/representation state conflict')
  return {'New_Procedures':12,'Base_Fits_Observed':316,'New_IBM_Fits':0,'Outer_Sensitivity_Fits':0,'Calibration_Threshold_Containment':'Observed recorded memberships and fit traces'}
 def existing_source(self,pid):
  if pid in self.parent_sources:return self.parent_sources[pid]
  if pid in self.parents:r=self.parents[pid]
  else:
   path=self.delivery_spec['Project']+'/14_step5_verification/'+self.delivery_spec['P9_Run']+'/scopes/'+pid+'.json';need(path in self.p9inv,'Missing recorded source receipt');r=json.loads(self.bound(path,self.p9inv[path]['SHA256'],'EXISTING_SOURCE_RECEIPT'))
  need(r['Status']=='VERIFIED_COMPLETE' and all(r['Technical_Checks'].values()) and r['Scope']['Source_Cohort']=='IBM' and r['Scope']['Fit_Scope']=='FULL_SOURCE','Required existing IBM source not verified')
  for key in ['Procedure','External_Master','External_Evaluation','Metrics_File','Component_Index','Lock']:
   if r.get(key):self.bound(r[key]['Path'],r[key]['SHA256'],'EXISTING_'+pid+'_'+key)
  self.parent_sources[pid]=r;return r
 def predict_missing_only(self,pid,r,ids):
  import joblib
  X=self.features('HR',r['Scope']['Configuration']).loc[ids];models=[];evidence=[]
  if pid=='P01':
   inv=readcsv(self.control('P6_ARTIFACT_INVENTORY'));rr=next(v for v in inv if v['Exact_Path'].endswith('/code/Prototype_Specification.json') or v['Exact_Path'].endswith('\\code\\Prototype_Specification.json'));ps=json.loads(self.bound(rr['Exact_Path'],rr['SHA256'],'ORIGINAL_P6_SPEC'))
   rb=base64.b64decode(ps['Runtime_Base64']);need(hb(rb)==ps['Runtime_SHA256'],'P6 runtime identity mismatch');sys.modules['step5_p01_verified_features']=self.impl;rt=self.module(self.put('code/Original_P6_Runtime.py',rb,public=True),'step5_p01_runtime_'+ps['Runtime_SHA256'][:16]);idx=json.loads(self.control('P6_CHECKPOINT_INDEX'));commitname='Commit.json'
  else:
   if pid.startswith('P'):
    ps=self.prior_validator.spec;rb=base64.b64decode(ps['Runtime_Base64']);need(hb(rb)==ps['Runtime_SHA256'],'P7 runtime identity mismatch');key='step5_p7_runtime_'+ps['Runtime_SHA256'][:16]
   else:
    ps=self.delivery_spec['Prior_Phase9_Specification'];rb=self.modules['phase9_runtime'];need(hb(rb)==ps['Modules']['phase9_runtime']['SHA256'],'P9 runtime identity mismatch');key='step5_p9_runtime_'+ps['Modules']['phase9_runtime']['SHA256'][:16]
   rt=self.module(self.put('code/Original_'+pid+'_Runtime.py',rb,public=True),key);idx=json.loads(self.bound(r['Component_Index']['Path'],r['Component_Index']['SHA256'],'ORIGINAL_COMPONENT_INDEX'));commitname='commit.json'
  for component in ['FINAL_RAW','FINAL_CALIBRATED']:
   entry=idx[component];need(entry['Status']=='COMMITTED','Original finalized procedure checkpoint incomplete');commit=json.loads(self.bound(str(Path(entry['Attempt'])/commitname),entry['Commit_SHA256'],'ORIGINAL_MODEL_COMMIT'));pin=next(p for p in commit['Files'] if p['Path'].endswith('.joblib'));self.bound(pin['Path'],pin['SHA256'],'ORIGINAL_FITTED_MODEL');model=joblib.load(self.path(pin['Path']));before=rt.fitted_preprocessor(model).state();actual=rt.base_lr_state(model)['Parameters'];need(actual=={'C':float(r['Selected_C']),'random_state':int(r['Scope']['LR_Seed']),**self.lrsettings},'Restored IBM procedure LR settings conflict');p=rt.positive_probability(model,X);need(before==rt.fitted_preprocessor(model).state(),'Missing-row prediction changed source state');models.append(p);evidence.append(pin)
  return models[0],models[1],evidence
 def reuse_evaluations(self):
  for s in self.evaluation_scopes:
   eid=s['Evaluation_Role_ID'];rp=self.out/'reuse'/ (eid+'.json')
   if rp.is_file():
    r=json.loads(rp.read_bytes());need(r['Execution_Identity']==self.identity and r['Scope']==self.public_scope(s),'Incompatible reuse evaluation checkpoint')
    for pin in [r['External_Master'],r['External_Evaluation'],r['Lock'],r['Metrics_File']]:self.bound(pin['Path'],pin['SHA256'],'REUSE_RECEIPT_MEMBER')
    self.reuse_receipts[eid]=r;continue
   pid=s['Procedure_ID'];prior=self.existing_source(pid);need(prior['Scope']['Configuration']==s['Configuration'],'Reused configuration differs');master=pd.read_csv(io.BytesIO(self.bound(prior['External_Master']['Path'],prior['External_Master']['SHA256'],'REUSED_HR_MASTER')),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');need(master.index.is_unique and 'Observed_Target' not in master,'Master must be unique/label-free')
   required=self.features('HR',s['Configuration']).index.tolist();need(set(master.index)<=set(required),'Unknown employee in existing HR master');need(master.Selected_C.eq(prior['Selected_C']).all() and master.Selected_Source_Threshold.eq(prior['Source_Threshold']).all() and np.array_equal(master.Predicted_Class.to_numpy(int),(master.Calibrated_Probability>=prior['Source_Threshold']).to_numpy(int)),'Original saved C/threshold/classes disagree; no silent repair');missing=[i for i in required if i not in master.index];generated=[]
   rows=self.prediction_records(s,master.index.tolist(),master.Uncalibrated_Probability,master.Calibrated_Probability,prior['Selected_C'],prior['Selected_Candidate_ID'],prior['Source_Threshold'],origin=prior['Origin_Run_ID'])
   for row in rows:row.update(Original_Prediction_Path=prior['External_Master']['Path'],Original_Prediction_SHA256=prior['External_Master']['SHA256'])
   if missing:
    raw,cal,proof=self.predict_missing_only(pid,prior,missing);new=self.prediction_records(s,missing,raw,cal,prior['Selected_C'],prior['Selected_Candidate_ID'],prior['Source_Threshold'],origin=prior['Origin_Run_ID'])
    for row in new:row.update(Prediction_Reuse_Status='NEW_PREDICTIONS_ONLY_EXISTING_FITTED_MODEL',Original_Prediction_Path=prior['External_Master']['Path'],Original_Prediction_SHA256=prior['External_Master']['SHA256'])
    rows+=new;generated=proof
   f=pd.DataFrame(rows).set_index('External_Row_ID').loc[required];need(len(f)==311 and f.index.is_unique,'Complete registered HR master missing employees');need(f.Selected_C.eq(prior['Selected_C']).all() and f.Selected_Source_Threshold.eq(prior['Source_Threshold']).all(),'Reused choices differ')
   base=eid+'/';mp=self.put(base+'HR_Master_Label_Free_Predictions.csv',f.reset_index().to_csv(index=False,lineterminator='\n').encode('utf-8-sig'),'result');lock=self.put(base+'Prediction_Lock.json',jb({'Execution_Identity':self.identity,'Procedure':prior['Procedure'],'External_Master':ref(mp),'Source_Threshold':prior['Source_Threshold'],'Target_Labels_Joined':False,'Original_Predictions':prior['External_Master'],'Generated_Missing_N':len(missing),'Existing_Model_Evidence':generated}),'result',True)
   # Target-specific labels are joined only after the new label-free lock exists.
   need(sha(mp)==json.loads(lock.read_bytes())['External_Master']['SHA256'],'Reuse prediction lock mismatch');y=self.label_series(s['External_Cohort']);ev=f.loc[y.index].copy();ev.index.name='External_Row_ID';ev['Observed_Target']=y;ev['Evaluation_Scope']='EXTERNAL';ep=self.put(base+'External_Evaluation_Predictions.csv',ev.reset_index().to_csv(index=False,lineterminator='\n').encode('utf-8-sig'),'result');ms=self.metric_records(s,ev.reset_index(),'EXTERNAL');metric=self.put(base+'Scope_Metrics.csv',csvbytes(ms),'result',True)
   r={'Status':'VERIFIED_COMPLETE','Execution_Identity':self.identity,'Scope':self.public_scope(s),'Procedure_ID':pid,'Evaluation_Role_ID':eid,'Origin_Run_ID':prior['Origin_Run_ID'],'Selected_C':prior['Selected_C'],'Selected_Candidate_ID':prior['Selected_Candidate_ID'],'Source_Threshold':prior['Source_Threshold'],'External_Master':ref(mp),'External_Evaluation':ref(ep),'Lock':ref(lock),'Metrics_File':ref(metric),'Metrics':ms,'Original_Procedure':prior['Procedure'],'Original_Predictions':prior['External_Master'],'Reused_Employee_N':len(master),'Generated_Missing_Prediction_N':len(missing),'New_Predictive_Fits':0};immutable(rp,jb(r));self.reuse_receipts[eid]=r;self.progress(s,'VERIFIED_REUSE_EVALUATION')
  need(len(self.reuse_receipts)==12,'Incomplete reuse evaluations');return {'Completed_Reuse_Evaluations':12,'New_IBM_Training_Fits':0,'Generated_Missing_Predictions':sum(r['Generated_Missing_Prediction_N'] for r in self.reuse_receipts.values())}
 def evaluate_all(self):
  rows=[];self.frames_data={}
  for s in self.allscopes:
   eid=s['Evaluation_Role_ID'];r=self.receipts.get(s['Fit_Unit_ID']) if eid.startswith(('T','I')) else self.reuse_receipts.get(eid);need(r is not None,'Missing evaluation '+eid);f=pd.read_csv(io.BytesIO(self.bound(r['External_Evaluation']['Path'],r['External_Evaluation']['SHA256'],'EVALUATION_READBACK')),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');self.validate_evaluation(s,f,r)
   need(f.Evaluation_Role_ID.eq(eid).all() and f.Procedure_ID.eq(s['Procedure_ID']).all() and f.Compensation_Representation.eq(s['Representation']).all() and f.Source_Repetition.eq('NOT_APPLICABLE').all() and f.Source_Outer_Fold.eq('NOT_APPLICABLE').all(),'Evaluation provenance differs '+eid);version=s['External_Cohort']+'::'+self.target[s['External_Cohort']]['Target']+'::'+self.spec['Controls']['TARGET_REGISTER']['SHA256'];need(f.Evaluation_Target_Version.eq(version).all(),'Target version differs '+eid);self.frames_data[(eid,'EXTERNAL')]=f
   for stream,column in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
    value=metrics(f.Observed_Target.to_numpy(int),f[column].to_numpy(float),r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None,self.met.diagnostic);compare(value,next(v for v in r['Metrics'] if v['Stream']==stream));compare(value,self.met.evaluate(f.Observed_Target.to_numpy(int),f[column].to_numpy(float),r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None));rows.append({**self.public_scope(s),'Stream':stream,'Selected_C':r['Selected_C'],'Selected_Source_Threshold':r['Source_Threshold'],'Saved_Predictions_Path':r['External_Evaluation']['Path'],'Saved_Predictions_SHA256':r['External_Evaluation']['SHA256'],**value,'Undefined_Metric_Reasons':json.dumps(value['Undefined_Metric_Reasons'])})
  self.metrics_df=pd.DataFrame(rows);need(len(rows)==48 and self.metrics_df.Evaluation_Role_ID.nunique()==24,'Required24 cells/2streams not complete');self.save_table('Step5_HR_Target_Sensitivity_Results.csv',self.metrics_df,'result');contrasts=[]
  for s in self.allscopes:
   parent=s['Comparison_Parent_Evaluation_Role_ID']
   if not parent:continue
   a=self.frames_data[(s['Evaluation_Role_ID'],'EXTERNAL')].sort_index();b=self.frames_data[(parent,'EXTERNAL')].sort_index();need(a.index.equals(b.index) and a.Observed_Target.equals(b.Observed_Target),'Within-target pairing differs')
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    x=self.metrics_df[self.metrics_df.Evaluation_Role_ID.eq(s['Evaluation_Role_ID'])&self.metrics_df.Stream.eq(stream)].iloc[0];y=self.metrics_df[self.metrics_df.Evaluation_Role_ID.eq(parent)&self.metrics_df.Stream.eq(stream)].iloc[0]
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):contrasts.append({'Evaluation_Role_ID':s['Evaluation_Role_ID'],'Parent_Evaluation_Role_ID':parent,'HR_Target':s['HR_Target'],'Direction':s['Direction'],'Configuration':s['Configuration'],'Representation':s['Representation'],'Stream':stream,'Metric':metric,'Alternative':x[metric],'Reference':y[metric],'Difference':float(x[metric]-y[metric]) if pd.notna(x[metric]) and pd.notna(y[metric]) else None,'Undefined_Reason':'' if pd.notna(x[metric]) and pd.notna(y[metric]) else 'Required metric undefined','Pairing':'Identical target and employees; sensitivity minus source-rank parent'})
  self.contrasts=pd.DataFrame(contrasts);need(len(contrasts)==320,'Required16 compensation pairs incomplete');self.save_table('Phase10_Within_Target_Compensation_Comparisons.csv',self.contrasts,'result')
  primary=self.prior_metrics.copy();primary['HR_Target']='HR_Primary';primary['Evaluation_Role_ID']=primary.Procedure_ID;combined=pd.concat([primary,self.metrics_df],ignore_index=True);self.target_comparison=combined;self.save_table('Phase10_Primary_A_B_Descriptive_Comparison.csv',combined,'result');self.save_table('Phase10_Observed_Execution_Matrix.csv',pd.DataFrame([self.public_scope(s) for s in self.allscopes]))
  return {'Evaluation_Cells':24,'Probability_Streams':2,'Rows':48,'Within_Target_Compensation_Pairs':16,'Cross_Target_Inferential_Pairing':False,'Primary_Target_Changed':False}
