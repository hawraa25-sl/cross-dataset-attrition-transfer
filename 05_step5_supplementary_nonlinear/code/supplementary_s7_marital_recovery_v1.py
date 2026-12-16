"""S7 domain-marital prediction routing and verified source-cache reuse.
Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
No frozen mapping or learned source state is altered.
"""
from supplementary_s7_runner_v1 import S7
from supplementary_s7_core_v1 import *

class S7Recovery(S7):
 def bridge(self,X):
  source=dict(self.policy['Marital_Mappings']['IBM']);external=dict(self.policy['Marital_Mappings']['HR']);reverse={}
  for key,value in sorted(source.items()):reverse.setdefault(value,key)
  need(set(external.values())<=set(reverse),'Registered external construct has no source-map equivalent; decision required')
  before=X.copy(deep=True);out=X.copy(deep=True);mapped=[];detail=[]
  for employee,value in X['Marital_Status'].items():
   missing=pd.isna(value) or value==''
   need(missing or value in external,'HR value absent from registered HR mapping: '+repr(value))
   canonical=None if missing else external[value];token=value if missing else reverse[canonical]
   need(missing or source[token]==canonical,'Bridge altered registered construct')
   mapped.append(token);detail.append({'Row_ID':employee,'Original_HR_Value':None if missing else value,'Registered_Construct':canonical,'IBM_Interface_Token':None if missing else token,'Changed_Raw_Interface_Token':not missing and value!=token,'Original_IBM_Guard_Accepts':missing or value in source})
  out['Marital_Status']=mapped;out.attrs=copy.deepcopy(X.attrs)
  need(frame_hash(before.drop(columns='Marital_Status'))==frame_hash(out.drop(columns='Marital_Status')) and list(out.index)==list(before.index),'Bridge changed another value or row order')
  need(frame_hash(X)==frame_hash(before),'Bridge mutated original frame')
  return out,detail
 def old_header(self):
  cfg=self.cfg['Source_Reuse'];old=json.loads(self.get(cfg['Execution_Header'],'PREDECESSOR_EXECUTION_HEADER'));self.oldbinding=old['Binding']
  allowed={'Runner_Code','Configuration'}
  need({k:v for k,v in self.binding.items() if k not in allowed}=={k:v for k,v in self.oldbinding.items() if k not in allowed},'Source scientific/input/environment/membership bindings changed; cache reuse prohibited')
  for name,p in self.oldbinding['Runner_Code'].items():self.get(p,'ORIGINAL_EXECUTED_CODE_'+name)
  for name,expected in cfg['Expected_Predecessor_Code_SHA256'].items():need(self.oldbinding['Runner_Code'][name]['SHA256']==expected,'Unreviewed predecessor source runner '+name)
  self.get(self.oldbinding['Configuration'],'ORIGINAL_CONFIGURATION');pre=self.jget(cfg['Preprototype_Release'],'ORIGINAL_PREPROTOTYPE_RELEASE');need(pre['Status']=='PASS' and pre['Binding']==self.oldbinding,'Predecessor preparation binding mismatch')
  for c in pre['Checks']:e=self.jget({'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']},'ORIGINAL_CHECK_'+c['Check_ID']);need(e['Status']=='PASS','Predecessor mandatory check failed')
  return old,pre
 def load_inputs_memberships(self):
  result=super().load_inputs_memberships();self.old_header();rawhash=frame_hash(self.XE);self.XE,detail=self.bridge(self.XE)
  diagnosis=savecsv(self.verification/'private_diagnostics/HR_Marital_Interface_Routing_By_Employee.csv',detail)
  groups={}
  for r in detail:
   key=(r['Original_HR_Value'],r['Registered_Construct'],r['IBM_Interface_Token'],r['Original_IBM_Guard_Accepts']);groups[key]=groups.get(key,0)+1
  aggregate=savecsv(self.verification/'HR_Marital_Routing_Diagnostic.csv',[{'Original_HR_Value':k[0],'Registered_Construct':k[1],'IBM_Interface_Token':k[2],'Original_IBM_Guard_Accepts':k[3],'Employees':n} for k,n in groups.items()])
  policy=save(self.verification/'S7_Domain_Marital_Routing_Binding.json',{'Status':'VERIFIED_REGISTERED_CONSTRUCT_EQUIVALENCE','Mapping_References':self.spec['Tested_S4_Implementation']['Policy'],'IBM_Mapping':self.policy['Marital_Mappings']['IBM'],'HR_Mapping':self.policy['Marital_Mappings']['HR'],'Input':self.rolepins['HR_STRICT'],'Raw_Frame_SHA256':rawhash,'Prediction_Interface_Frame_SHA256':frame_hash(self.XE),'Private_By_Employee_Diagnostic':diagnosis,'Aggregate':aggregate,'Rule':'HR raw label -> registered HR construct -> lexicographically first IBM raw token with the identical registered construct; original source cleaner then produces that same construct. Missing stays missing. Unknown unregistered values STOP. No learned state or dataset is changed.','Source_Refit':False,'Predictor_Order':list(self.XE.columns)})
  self.refs['S7_MARITAL_ROUTING_BINDING']=policy;self.refs['S7_MARITAL_DIAGNOSTIC']=aggregate;return result
 def reuse_source(self):
  cross=self.verification/'S7_Source_Checkpoint_Derivation_Receipt.json'
  if cross.exists():
   r=json.loads(cross.read_bytes());need(r['New_Binding']==self.binding and r['Predecessor_Binding']==self.oldbinding,'Source derivation binding changed')
   for item in r['Checkpoints']:read(item['Original_Commit']);read(item['Derived_Commit']);self.U.AtomicCheckpoint(Path(item['Derived_Commit']['Path']).parent.parent).resume(Path(item['Derived_Commit']['Path']).parent.name,item['Derived_Identity'],item['Required'])
   for item in r['Retained_Records']:read(item['Original']);read(item['Copy'])
   return pin(cross)
  cfg=self.cfg['Source_Reuse'];origin=Path(cfg['Fitting_Root']);items=[];retained=[]
  for family in cfg['Families']:
   u=self.units[family];uid=u['Unit_ID'];oldfolder=origin/uid;newfolder=self.fitting/uid;newfolder.mkdir(exist_ok=True)
   score=oldfolder/'Candidate_Fold_Results.csv';ss=rows(score.read_bytes());need(len(ss)==int(u['Candidate_Count'])*4 and all(r['Status'] in ['VALID','INELIGIBLE'] for r in ss),'Source candidate folds incomplete; no new source fitting authorized in recovery')
   selection=json.loads((oldfolder/'Source_Only_Selected_Candidate.json').read_bytes());selected=selection['Selected'];th=json.loads((oldfolder/'Source_Selected_Threshold.json').read_bytes());need(th['Selected_Candidate_ID']==selected['Candidate_ID'],'Predecessor threshold/selection conflict')
   commits=[]
   for p in sorted((oldfolder/'checkpoints').glob('*/COMMIT.json')):
    c=json.loads(p.read_bytes());i=c['Identity'];need(i['Boundary']=='S7_SUBSTANTIVE' and i['Bindings']==self.oldbinding and i['Task']['Unit_ID']==uid,'Predecessor checkpoint binds an incompatible execution')
    self.U.AtomicCheckpoint(oldfolder/'checkpoints').resume(p.parent.name,i,c['Required']);commits.append((p,c))
   contexts=[c for p,c in commits if c['Identity']['Role']=='CALIBRATED_CONTEXT'];need({c['Identity']['Task']['Branch'] for c in contexts}=={'FINAL','THRESHOLD_0','THRESHOLD_1','THRESHOLD_2','THRESHOLD_3'} and len(contexts)==5,'Source calibrated contexts incomplete; do not retrain automatically')
   folds=[c for p,c in commits if c['Identity']['Role']=='CANDIDATE_FOLD'];need(len(folds)==int(u['Candidate_Count'])*4,'Source candidate checkpoints incomplete')
   store=self.U.AtomicCheckpoint(newfolder/'checkpoints')
   for p,c in commits:
    derived=copy.deepcopy(c['Identity']);derived['Bindings']=self.binding;name=derived['Role']+'_'+digest(derived)[:32]
    data={n:(p.parent/n).read_bytes() for n in c['Members']};target=newfolder/'checkpoints'/name
    if target.exists():new=store.resume(name,derived,c['Required'])
    else:new=store.commit(name,derived,data,c['Required'])
    for n,b in data.items():need(sha((target/n).read_bytes())==sha(b),'Derived cache payload changed')
    items.append({'Family':family,'Original_Commit':pin(p),'Original_Execution_Code':self.oldbinding['Runner_Code'],'Derived_Commit':new['Commit'],'Derived_Identity':derived,'Required':c['Required'],'Payload_Hashes_Identical':True,'Meaning':'New commit is a verified cache-reuse binding, not evidence of a new fit. Original execution/model provenance remains the predecessor commit.'})
   for name in ['Source_Only_Selected_Candidate.json','Source_Selected_Threshold.json']:
    p=oldfolder/name;cp=immutable(newfolder/name,p.read_bytes());retained.append({'Original':pin(p),'Copy':cp})
   for p in sorted((oldfolder/'journals').glob('*.jsonl')):
    cp=immutable(newfolder/'journals'/('PREDECESSOR_'+p.name),p.read_bytes());retained.append({'Original':pin(p),'Copy':cp,'Role':'Historical actual-fitting events, not new successor fits'})
   need(any(r['Event']=='FROZEN_FIT_EVENT' for p in (oldfolder/'journals').glob('*.jsonl') for r in [json.loads(x) for x in p.read_bytes().splitlines() if x]),'Missing actual source fit journal')
  receipt=save(cross,{'Status':'PASS','New_Binding':self.binding,'Predecessor_Binding':self.oldbinding,'Checkpoints':items,'Retained_Records':retained,'Predictive_Fits':0,'Predecessor_Records_Modified':False,'Scope':'Byte-identical learned states, source search and source-selected threshold; only external marital raw-label interface changes by registered equivalent construct.'})
  print('Verified source checkpoints derived for reuse:',len(items),'No predictive fitting.',flush=True);return receipt
 def runner_smoke(self):
  integration=self.verification/'Runner_Integration_PASS.json'
  if integration.exists():
   old=json.loads(integration.read_bytes());need(old['Binding']==self.binding and old['Status']=='PASS','Recovery integration identity changed')
   for r in old['Checks']:read(r['Evidence'])
   self.reuse_source();return pin(integration)
  predecessor,pre=self.old_header();source_integration=self.jget(pre['Runner_Integration'],'ORIGINAL_RUNNER_INTEGRATION');need(source_integration['Status']=='PASS' and source_integration['Binding']==self.oldbinding,'Original integration mismatch');results=[]
  for row in source_integration['Checks']:
   observed=self.jget(row['Evidence'],'ORIGINAL_SMOKE_'+row['Family']);need(observed['Status']=='PASS' and observed['Binding']==self.oldbinding,'Original synthetic compatibility not verified');self.get(observed['Fresh_Process_Reload'],'ORIGINAL_FRESH_RELOAD_'+row['Family']);model=cloudpickle.loads(self.get(observed['Calibration_Model'],'ORIGINAL_SMOKE_MODEL_'+row['Family']));base=self.S4.raw_final_estimator(model)
   values=list(dict(self.policy['Marital_Mappings']['HR']))+[''];ids=['SYN_HR_ROUTE_'+str(i) for i in range(len(values))];X=pd.DataFrame({'Age':[30.]*len(values),'Sex_Gender':['F']*len(values),'Marital_Status':values,'Compensation_Raw_Monthly':[1200.]*len(values)},index=ids)[self.policy['STRICT']['Columns']];X.attrs['Data_Role']='EXTERNAL';routed,detail=self.bridge(X);before=self.S4.digest(base.preprocess_.state());clean=base.preprocess_.clean(routed)
   for i,r in zip(ids,detail):need(clean.loc[i,'Marital_Status']==(r['Registered_Construct'] if r['Registered_Construct'] is not None else '__MISSING__'),'Registered domain construct not preserved')
   p=model.predict_proba(routed);q=model.predict_proba(self.bridge(X.iloc[::-1])[0]);need(np.allclose(p,q[::-1],atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and self.S4.digest(base.preprocess_.state())==before,'Routing changed row alignment or fitted source state')
   need(frame_hash(self.bridge(routed)[0])==frame_hash(routed),'Interface bridge is not idempotent')
   bad=X.copy();bad.iloc[0,bad.columns.get_loc('Marital_Status')]='__UNREGISTERED__'
   try:self.bridge(bad)
   except ValueError:pass
   else:raise ValueError('Unregistered marital token accepted')
   conflict=copy.deepcopy(self.policy);self.policy=copy.deepcopy(conflict);self.policy['Marital_Mappings']['HR'].append(['SYN_NEW','SYN_UNREGISTERED_CONSTRUCT'])
   try:self.bridge(X)
   except ValueError:pass
   else:raise ValueError('Unrepresentable registered construct accepted')
   finally:self.policy=conflict
   ev=save(self.verification/'repair_checks'/(row['Family']+'_DOMAIN_MARITAL_ROUTING.json'),{'Status':'PASS','Family':row['Family'],'Original_Source_Compatibility':row['Evidence'],'Registered_HR_Values_Tested':values,'Missing_Unregistered_And_Unrepresentable_Tokens':'Tested; invalid values STOP','Shuffled_Alignment':'PASS','Source_Preprocessing_State_Unchanged':True,'Original_Input_Frame_Unchanged':True,'Native_Or_Calibrator_Fits':0,'Synthetic_Model_Reuse':observed['Calibration_Model']});results.append({'Family':row['Family'],'Status':'PASS','Evidence':ev})
  reuse=self.reuse_source();ev=save(self.verification/'repair_checks/SOURCE_CHECKPOINT_REUSE.json',{'Status':'PASS','Evidence':reuse,'Fits':0});results.append({'Family':'SOURCE_REUSE','Status':'PASS','Evidence':ev})
  return save(integration,{'Status':'PASS','Binding':self.binding,'Checks':results,'Substantive_Fits':0,'Source_Compatibility_Reused_From':pre['Runner_Integration'],'Only_These_Prototypes_Released':[u['Unit_ID'] for u in self.units.values()],'S8':'NOT RUN'})
 def verify_prepared(self):
  r=super().verify_prepared();reuse=self.reuse_source();self.refs['S7_SOURCE_REUSE_PROVENANCE']=reuse
  routing=pin(self.verification/'S7_Domain_Marital_Routing_Binding.json');self.refs['S7_MARITAL_ROUTING_BINDING']=routing
  return r
 def preflight(self):
  result=super().preflight()
  if self.mode=='fit' and self.family in self.cfg['Source_Reuse']['Families']:
   def nofit(*a,**k):raise RuntimeError('RECOVERED_SOURCE_FAMILY_MUST_NOT_FIT; missing required matching cache is a blocker')
   self.S4.SourcePrepared.fit=nofit;self.S4.train_tree=nofit;self.S4._cal._SigmoidCalibration.fit=nofit;print('New source/preprocessing/native fitting BLOCKED for recovered family',self.family,flush=True)
  return result
 def fit_prototype(self):
  ok=super().fit_prototype()
  if ok:
   uid=self.units[self.family]['Unit_ID'];done=json.loads((self.fitting/uid/'Prototype_Fitting_Complete.json').read_bytes());audit=json.loads(read(done['Actual_Fit_Evidence']));predecessor_events=[];current=[]
   for p in (self.fitting/uid/'journals').glob('*.jsonl'):
    rr=[json.loads(b) for b in p.read_bytes().splitlines() if b];(predecessor_events if p.name.startswith('PREDECESSOR_') else current).extend(rr)
   fits=[r for r in current if r['Event']=='START' and r.get('Role') in ['NATIVE_MODEL','PREPROCESS','CALIBRATED_CONTEXT']]
   if self.family in self.cfg['Source_Reuse']['Families']:need(not fits,'Recovered family unexpectedly performed a fit')
   ev=save(self.evaluation/uid/'Source_Fitting_Provenance_Clarification.json',{'Unit':self.units[self.family],'Original_Execution':self.cfg['Source_Reuse'],'Reuse_Crosswalk':pin(self.verification/'S7_Source_Checkpoint_Derivation_Receipt.json'),'Current_Invocation_Fit_Starts':len(fits),'Historical_Journal_Events_Retained':len(predecessor_events),'Actual_Counts_In_Standard_Report':'Cumulative across retained predecessor and successor journals; historical fits must not be described as new successor training.','Prediction_Routing':pin(self.verification/'S7_Domain_Marital_Routing_Binding.json'),'Predictive_Fits_Prohibited_For_This_Family':self.family in self.cfg['Source_Reuse']['Families']})
   print('Source fitting provenance:',json.dumps(ev),flush=True)
  return ok
 def verify_fit_evidence(self,u,fit):
  result=super().verify_fit_evidence(u,fit);p=self.evaluation/u['Unit_ID']/'Source_Fitting_Provenance_Clarification.json';v=self.jget(pin(p),'SOURCE_FITTING_PROVENANCE_'+u['Unit_ID']);
  if u['Family_Code'] in self.cfg['Source_Reuse']['Families']:need(v['Current_Invocation_Fit_Starts']==0,'New source fits found for recovered family')
  return {**result,'Source_Fitting_Provenance':pin(p),'External_Domain_Routing':pin(self.verification/'S7_Domain_Marital_Routing_Binding.json')}

