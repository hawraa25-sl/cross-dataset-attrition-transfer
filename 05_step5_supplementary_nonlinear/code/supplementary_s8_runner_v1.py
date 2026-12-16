"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S8 base matrix only. Fitting is opt-in per registered unit; S9/conditional/fairness NOT RUN.
"""
from supplementary_s7_core_v1 import *
from supplementary_s7_runner_v1 import S7
from sklearn.base import clone
from sklearn.metrics import average_precision_score
from scipy.special import expit
import warnings,zipfile,inspect
PRECHECKS=['S8_AUTHORITY','S8_ENVIRONMENT_CODE','S8_MATRIX_MEMBERSHIPS','S8_INHERITED','S8_INTEGRATION']
CHECKS=['IDENTITY_ENVIRONMENT','FITTING_ISOLATION_SEEDS_STOPPING','LOCKED_PREDICTIONS_SCHEMA','COMPENSATION_CATEGORIES','CALIBRATION_THRESHOLD','LABEL_JOIN_ORDER','METRIC_RECONSTRUCTION','RELOAD','CHECKPOINTS_WARNINGS_WORKLOAD']
class S8(S7):
 def __init__(self,cfg,code,mode,unit=None):
  super().__init__(cfg,code,mode,None);self.unit_id=unit;self.selected_candidate_id='NOT_SELECTED'
 def authority(self):
  super().authority();self.s7=self.jget(self.cfg['S7_Completion'],'S7_COMPLETION');need(self.s7['S7_Complete'] is True and not self.s7['Blockers'],'S7 incomplete')
  for k in ['Final_Verification_Report','Review_ZIP','Packaging_Check','Artifact_Inventory','Progress_Successor','Prototype_Reuse_Register']:self.get(self.s7[k],'S7_'+k)
  need(all(r['Status']=='PASS' for r in rows(read(self.s7['Final_Verification_Report']))),'S7 verification not all PASS');root=Path(self.cfg['S7_Completion']['Path']).parents[2];p=root/'S7_External_Delivery_Receipt.json';d=json.loads(p.read_bytes());need(d['S7_Complete'] is True and d['Completion_Receipt']['Path']==self.cfg['S7_Completion']['Path'] and d['Completion_Receipt']['SHA256']==self.cfg['S7_Completion']['SHA256'],'S7 external receipt inconsistent');self.refs['S7_EXTERNAL_RECEIPT_OBSERVED']=pin(p)
  old=self.s7['Binding'];self.oldconfig=self.jget(old['Configuration'],'S7_CONFIG')
  for n,p in old['Runner_Code'].items():self.get(p,'S7_CODE_'+n)
  for k,v in {'Inputs':self.rolepins,'Inherited_Memberships':self.spec['Inherited_Memberships'],'Stopping_Memberships':self.spec['New_Stopping_Memberships'],'Seed_Manifest':self.spec['Planned_Seed_Assignments'],'Seed_Routes':self.spec['Per_Parent_Calibration_Seed_Routes'],'Frozen_Implementation_Specification':self.specpin}.items():need(old[k]==v,'Governing S7/S8 dependency differs '+k)
  self.prototypes={};self.s7_provenance_pins={}
  for f,p in self.s7['Prototype_Receipts'].items():
   r=self.jget(p,'S7_PROTO_'+f);need(r['Status']=='PASS' and all(c['Status']=='PASS' for c in r['Checks']),'S7 prototype failed')
   for c in r['Checks']:need(self.jget({'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']},'S7_CHECK_'+f+'_'+c['Check_ID'])['Status']=='PASS','S7 check evidence failed')
   fit=self.jget(r['Fitting_Receipt'],'S7_FITTING_'+f)
   for z in r['Required_Artifacts']+fit['Required_Artifacts']:self.get(z,'S7_DEP_'+f+'_'+sha(z['Path'].encode())[:12])
   isolation=next(c for c in r['Checks'] if c['Check_ID']=='FITTING_ISOLATION');e=json.loads(read({'Path':isolation['Evidence_Path'],'SHA256':isolation['Evidence_SHA256']}));self.s7_provenance_pins[r['Unit']['Unit_ID']]=e['Observed']['Source_Fitting_Provenance']
   self.prototypes[r['Unit']['Unit_ID']]=(p,r)
  need(set(self.prototypes)=={'CB01_FULL','LG01_FULL'},'Wrong inherited units')
  route=self.jget(pin(root/'S7_Domain_Marital_Routing_Binding.json'),'S7_MARITAL_ROUTING');need(route['IBM_Mapping']==self.policy['Marital_Mappings']['IBM'] and route['HR_Mapping']==self.policy['Marital_Mappings']['HR'],'Marital mappings differ')
  x=self.jget(pin(root/'S7_Source_Checkpoint_Derivation_Receipt.json'),'S7_SOURCE_DERIVATION');need(x['Status']=='PASS' and x['Predictive_Fits']==0,'S7 derivation failed')
  for z in (x['Checkpoints'] if self.mode in ['prepare','package'] else []):
   read(z['Original_Commit']);read(z['Derived_Commit']);self.U.AtomicCheckpoint(Path(z['Derived_Commit']['Path']).parents[1]).resume(Path(z['Derived_Commit']['Path']).parent.name,z['Derived_Identity'],z['Required'])
  for uid,(p,r) in self.prototypes.items():
   q=self.jget(self.s7_provenance_pins[uid],'S7_FIT_PROVENANCE_'+uid);need(q['Prediction_Routing']['SHA256']==self.refs['S7_MARITAL_ROUTING']['SHA256'] and q['Reuse_Crosswalk']['SHA256']==self.refs['S7_SOURCE_DERIVATION']['SHA256'],'S7 routing/source derivation provenance differs')
   if uid=='CB01_FULL':need(q['Current_Invocation_Fit_Starts']==0,'S7 recovered CB attributed new fitting')
  self.allcatalogs={k:rows(self.get(p,'CATALOG_'+k)) for k,p in self.spec['Catalogs'].items()};self.matrix={}
  for u in self.regs['Supplementary_Nonlinear_Experiment_Register_v1.csv']:
   if u['Procedure_ID'] in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04'] and u['Activation_Rule']=='ALWAYS' and u['Compensation']=='SOURCE_RANK' and u['Fit_Scope'] in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
    need(u['Unit_ID'] not in self.matrix,'Duplicate registered unit');self.matrix[u['Unit_ID']]=u
  self.validate_matrix();return {'Base_Units':128,'Outer_Units':120,'Full_Source':8,'S7_Reuse':2,'S9':'NOT RUN'}
 def validate_matrix(self):
  need(len(self.matrix)==128,'Base matrix must have 128 units')
  for p in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   rr=[u for u in self.matrix.values() if u['Procedure_ID']==p];oo=[u for u in rr if u['Fit_Scope']=='OUTER_SOURCE_REFIT'];ff=[u for u in rr if u['Fit_Scope']=='FULL_SOURCE'];need(len(oo)==15 and len(ff)==1 and {(int(u['Repetition']),int(u['Outer_Fold'])) for u in oo}=={(r,f) for r in [1,2,3] for f in [1,2,3,4,5]},'3x5/full scope mismatch '+p)
   ibm=int(p[-1]) in [1,2];conf='STRICT' if int(p[-1]) in [1,3] else 'EXPANDED'
   for u in rr:need(u['Unit_ID']==(p+'_FULL' if u['Fit_Scope']=='FULL_SOURCE' else p+'_R'+u['Repetition']+'_F'+u['Outer_Fold']) and u['LR_Primary_Parent_ID']=='P0'+p[-1] and u['Catalog_ID']==u['Family_Code']+'_'+u['Source_Domain'] and u['Source_Domain']==('IBM' if ibm else 'HR') and u['Source_Target']==('IBM' if ibm else 'HR_PRIMARY') and u['External_Target']==('HR_PRIMARY' if ibm else 'IBM') and u['Configuration']==conf and int(u['Candidate_Count'])==(32 if p.startswith('CB') else 40),'Registered role mismatch')
 def source_data(self,u):
  domain=u['Source_Domain'];conf=u['Configuration'];features=self.policy[conf];t=next(t for t in self.targets if t['Cohort']==('IBM' if domain=='IBM' else 'HR_Primary'));raw=pd.read_csv(io.BytesIO(self.get(self.rolepins[domain+'_'+conf],'SOURCE_'+domain+'_'+conf)),dtype=str,keep_default_na=False,usecols=['Row_ID',*features['Columns'],t['Target']]);need(raw.Row_ID.is_unique,'Duplicate source IDs');raw=raw.loc[raw[t['Target']].ne('')].copy();need(raw[t['Target']].isin(['0','1','0.0','1.0']).all(),'Source target orientation');y=raw.set_index('Row_ID')[t['Target']].map(lambda v:int(float(v)));need(len(y)==int(t['Eligible_N']) and int(y.sum())==int(t['Positive_N']) and self.R.digest(sorted(y.items()))==t['Target_ID_Label_SHA256'] and self.R.digest(sorted(y.index))==t['Eligible_ID_Set_SHA256'],'Source cohort identity');return clean_frame(raw,features['Columns'],features['Numeric_Columns']),y,t
 def route(self,X,source,external):
  sm=dict(self.policy['Marital_Mappings'][source]);em=dict(self.policy['Marital_Mappings'][external]);reverse={}
  for k,v in sorted(sm.items()):reverse.setdefault(v,k)
  need(set(em.values())<=set(reverse),'Registered external construct has no source equivalent; branch blocked');out=X.copy(deep=True);values=[]
  for v in X.Marital_Status:
   missing=pd.isna(v) or v=='';need(missing or v in em,'Unregistered external marital value '+repr(v));values.append(v if missing else reverse[em[v]])
  out['Marital_Status']=values;out.attrs=copy.deepcopy(X.attrs);need(frame_hash(out.drop(columns='Marital_Status'))==frame_hash(X.drop(columns='Marital_Status')) and list(out.index)==list(X.index),'Routing changed another value/order');return out
 def scope_for(self,u,X,y):
  fid=u['LR_Primary_Parent_ID'] if u['Fit_Scope']=='FULL_SOURCE' else u['LR_Primary_Parent_ID']+'_r'+u['Repetition']+'_f'+u['Outer_Fold'];rr=[r for r in self.fitindex if r['Fit_ID']==fid];need(len(rr)==1,'Missing exact fit '+fid);r=rr[0];scope=self.R.validate_scope(self.groups[r['Membership_Group']],'IBM' if u['Source_Domain']=='IBM' else 'HR_Primary',y.to_dict());root,held,layers=scope;need(self.R.digest(root)==r['Source_Train_Order_SHA256'] and self.R.digest(held)==r['Source_Held_Out_Order_SHA256'] and set(root).isdisjoint(held) and set(root)|set(held)==set(y.index),'Outer membership identity/coverage differs');s=int(u['Nested_Scope_s']);need(s==(100 if u['Fit_Scope']=='FULL_SOURCE' else (int(u['Repetition'])-1)*5+int(u['Outer_Fold'])-1),'Nested scope differs')
  for z in self.groups[r['Membership_Group']]:
   layer=z['Layer'];seed=51000+s if layer=='INNER' else 54000+s if layer=='THRESHOLD' else 57000+s if layer=='FINAL_CALIBRATION' else 56000+10*s+int(layer.rsplit('_',1)[1]);need(int(z['Seed'])==seed,'Auxiliary seed differs')
  manifest=[z for z in self.seed_manifest if z['Unit_ID']==u['Unit_ID']];need(len(manifest)==int(u['Candidate_Count'])*4+40,'Seed coverage differs')
  for z in manifest:
   ent=self.R.model_entropy(u['Family_Code'],u['Source_Domain'],u['Source_Target'],s,int(z['Stage']),int(z['i']),int(z['k']),int(z['j']),int(z['Base_Candidate_Ordinal']));need(json.loads(z['Entropy'])==ent and int(z['Model_Seed'])==self.R.model_seed(ent,np),'Model seed differs')
  for routes in [self.routes[u['Unit_ID']]['FINAL'],*self.routes[u['Unit_ID']]['THRESHOLD'].values()]:
   need(len(routes)==4,'Calibration route coverage differs')
   for z in routes:
    t=self.stopby[z['Stopping_ID']];need(t['Parent_Set_SHA256_S4']==z['Parent_Set_SHA256_S4'] and set(t['Pilot_Training_IDs']).isdisjoint(t['Stopping_Validation_IDs']) and set(t['Pilot_Training_IDs'])|set(t['Stopping_Validation_IDs'])==set(t['Parent_IDs']) and set(t['Parent_IDs'])<=set(root) and not set(t['Parent_IDs'])&set(held),'Stopping containment differs')
  return scope,r
 def load_inputs_memberships(self):
  self.fitindex=rows(self.get(self.rolepins['REGISTERED_FIT_INDEX'],'FIT_INDEX'));self.groups={}
  for b in gzip.decompress(self.membership_blob).splitlines():r=json.loads(b);self.groups.setdefault(r['Membership_Group'],[]).append(r)
  self.stops=[json.loads(b) for b in gzip.decompress(self.stopping_blob).splitlines()];self.stopby={r['Stopping_ID']:r for r in self.stops};self.basebinding={'Spec':self.specpin,'Plan':self.spec['Frozen_Plan_Composite'],'S6':self.cfg['S6_Release'],'S7':self.cfg['S7_Completion'],'Inputs':self.rolepins,'Catalogs':self.spec['Catalogs'],'Memberships':self.spec['Inherited_Memberships'],'Stopping':self.spec['New_Stopping_Memberships'],'Seeds':self.spec['Planned_Seed_Assignments'],'Routes':self.spec['Per_Parent_Calibration_Seed_Routes'],'Rank':self.spec['Tested_S4_Implementation']['Rank_Dependency'],'Code':self.code,'Configuration':self.cfg['Configuration_Pin'],'Environment':self.env_hash};immutable(self.fitting/'S8_Execution_Binding.json',jb(self.basebinding))
  if self.unit_id is None:return {'Base_Units':128}
  need(self.unit_id in self.matrix,'Unregistered/inactive unit');u=self.matrix[self.unit_id];X,y,self.source_target=self.source_data(u);scope,idx=self.scope_for(u,X,y);root,held,layers=scope;f=u['Family_Code'];self.active=u;self.family=f;self.units={f:u};self.scopes={f:scope};self.catalogs={f:self.allcatalogs[u['Catalog_ID']]};self.XS=X.loc[root].copy();self.yS=y.loc[root];self.XH=X.loc[held].copy();self.XH.attrs['Data_Role']='SOURCE_HELD_OUT';self.external_domain='HR' if u['Source_Domain']=='IBM' else 'IBM';features=self.policy[u['Configuration']];raw=pd.read_csv(io.BytesIO(self.get(self.rolepins[self.external_domain+'_'+u['Configuration']],'EXTERNAL_PREDICTORS_ONLY')),dtype=str,keep_default_na=False,usecols=['Row_ID',*features['Columns']]);need(raw.Row_ID.is_unique,'Duplicate external IDs');self.XEraw=clean_frame(raw,features['Columns'],features['Numeric_Columns']);self.XEraw.attrs['Data_Role']='EXTERNAL';self.XE=self.route(self.XEraw,u['Source_Domain'],self.external_domain);self.external_target=next(t for t in self.targets if t['Cohort']==('HR_Primary' if self.external_domain=='HR' else 'IBM'));need(len(self.XE)==(311 if self.external_domain=='HR' else 1470) and not set(self.XE.index)&set(X.index),'External master count/overlap differs')
  for A in [self.XS,self.XH,self.XE]:need(list(A.columns)==features['Columns'] and np.isfinite(A.Compensation_Raw_Monthly).all() and (A.Compensation_Raw_Monthly>0).all(),'Feature/compensation validity failure')
  self.binding={**self.basebinding,'Unit':u,'Source_Train_Order_SHA256':self.R.digest(root),'Held_Out_Order_SHA256':self.R.digest(held),'External_Order_SHA256':self.R.digest(list(self.XE.index))};immutable(self.fitting/self.unit_id/'Unit_Execution_Header.json',jb({'Binding':self.binding,'Train_N':len(root),'Held_Out_N':len(held),'External_N':len(self.XE),'External_Labels_Read':False}));return {'Train':len(root),'Held_Out':len(held),'External':len(self.XE)}
 def preflight(self):self.authority();self.environment();return self.load_inputs_memberships()
 def _common(self,u):
  full=u['Fit_Scope']=='FULL_SOURCE';return {'Analysis_Label':LABEL,'Run_ID':self.id,'Unit_ID':u['Unit_ID'],'Procedure_ID':u['Procedure_ID'],'Family':u['Family'],'Family_Code':u['Family_Code'],'Direction':u['Direction'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Source_Target_Version':u['Source_Target'],'External_Target_Version':u['External_Target'],'Configuration':u['Configuration'],'Compensation':'SOURCE_RANK','Compensation_Representation':'SOURCE_RANK','Fairness_Branch':'AWARE','Fit_Scope':u['Fit_Scope'],'Source_Repetition':'NOT_APPLICABLE' if full else int(u['Repetition']),'Source_Outer_Fold':'NOT_APPLICABLE' if full else int(u['Outer_Fold']),'Selected_Candidate_ID':self.selected_candidate_id}
 def _base_candidate(self,u,row,ids,seed,small=False):
  par=json.loads(row['Parameters_JSON']);par.pop('auto_class_weights',None);par.pop('class_weight',None)
  if small:par=copy.deepcopy(self.policy['Synthetic_Parameters'][u['Family_Code']])
  need(row['Family']==u['Family_Code'] and row['Source_Domain']==u['Source_Domain'],'Candidate belongs to another family/domain');features=self.policy[u['Configuration']];return self.routing.SeedRoutedProcedure(family=u['Family_Code'],columns=tuple(features['Columns']),numeric_columns=tuple(features['Numeric_Columns']),marital_mapping=tuple(tuple(p) for p in self.policy['Marital_Mappings'][u['Source_Domain']]),source_domain=u['Source_Domain'],fixed_params=tuple(self.policy['Fixed_Parameters'][u['Family_Code']].items()),parameters=tuple(par.items()),stopping_plan=(),seed_routes=((self.R.s4digest(sorted(ids)),int(seed)),),weighting=None if row['Weighting']=='None' else 'Balanced',fit_mode='CANDIDATE')
 def _calibrator(self,u,row,parent,layer,synthetic=None):
  if synthetic is None:
   rr=self.scopes[u['Family_Code']][2]['FINAL_CALIBRATION'] if layer=='FINAL' else self.scopes[u['Family_Code']][2]['THRESHOLD_CALIBRATION_'+layer.rsplit('_',1)[1]];routes=self.routes[u['Unit_ID']]['FINAL'] if layer=='FINAL' else self.routes[u['Unit_ID']]['THRESHOLD'][layer.rsplit('_',1)[1]];stops=[self.stopby[z['Stopping_ID']] for z in routes]
  else:rr,routes,stops=synthetic
  est=self.routing.build_registered_calibrator(u,row,list(parent),rr,routes,stops,self.policy);expected=json.loads(row['Parameters_JSON']);expected.pop('auto_class_weights',None);expected.pop('class_weight',None);need(dict(est.estimator.parameters)==expected,'Catalog plumbing differs')
  if synthetic is not None:est=clone(est);est.estimator.set_params(parameters=tuple(self.policy['Synthetic_Parameters'][u['Family_Code']].items()))
  return est,rr,routes,stops
 def _smoke_memberships(self,ids,y,u):
  groups=[[],[],[]]
  for c in [0,1]:
   for j,i in enumerate([i for i in ids if y[i]==c]):groups[j%3].append(i)
  rr=[{'Fold_Zero_Based':j,'Parent_IDs':ids,'Train_IDs':[i for i in ids if i not in set(g)],'Validation_IDs':[i for i in ids if i in set(g)]} for j,g in enumerate(groups)];routes=[];stops=[];s=int(u['Nested_Scope_s'])
  for z in [*rr,{'Fold_Zero_Based':9,'Train_IDs':ids}]:
   j=z['Fold_Zero_Based'];parent=z['Train_IDs'];stage=31 if j==9 else 30;ent=self.R.stop_entropy(u['Source_Domain'],u['Source_Target'],s,stage,9,9,j);a,b,_=self.R.stopping_split(parent,y,ent,np);key=self.R.s4digest(sorted(parent));sid='SYN_STOP_'+digest({'ids':parent,'entropy':ent});seed=self.R.model_seed(self.R.model_entropy(u['Family_Code'],u['Source_Domain'],u['Source_Target'],s,stage,9,9,j),np);stops.append({'Stopping_ID':sid,'Parent_Set_SHA256_S4':key,'Pilot_Training_IDs':a,'Stopping_Validation_IDs':b});routes.append({'Parent_Set_SHA256_S4':key,'Seed':seed,'Stopping_ID':sid})
  return rr,routes,stops
 def smoke(self):
  p=self.verification/'S8_Runner_Integration_PASS.json'
  if p.exists():
   r=json.loads(p.read_bytes());need(r['Status']=='PASS' and r['Binding']==self.basebinding,'Saved integration identity differs')
   for c in r['Checks']:read(c['Evidence'])
   return pin(p)
  checks=[];self.binding=self.basebinding
  for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
   u=next(u for u in self.matrix.values() if u['Procedure_ID']==proc and u['Fit_Scope']=='OUTER_SOURCE_REFIT');f=u['Family_Code'];domain=u['Source_Domain'];external='HR' if domain=='IBM' else 'IBM';features=self.policy[u['Configuration']];ids=['SYN_S8_'+str(i) for i in range(120)];y=pd.Series([i%2 for i in range(120)],index=ids);cats=list(dict(self.policy['Marital_Mappings'][domain]));X=pd.DataFrame({'Age':[30.+i%20 for i in range(120)],'Sex_Gender':['M' if i%2 else 'F' for i in range(120)],'Marital_Status':[cats[i%len(cats)] for i in range(120)],'Compensation_Raw_Monthly':[1000.+i%17*70 for i in range(120)],'Department_Common':['D'+str(i%3) for i in range(120)],'Job_Role_Position_Common':['R'+str(i%4) for i in range(120)],'Satisfaction_Common':[float(i%4) for i in range(120)],'Performance_Common':[float(i%3) for i in range(120)]},index=ids)[features['Columns']];X.attrs['Data_Role']='SOURCE';H=X.iloc[:12].copy();H.index=['SYN_HOLD_'+str(i) for i in range(12)];E=H.copy();E.index=['SYN_EXT_'+str(i) for i in range(12)];ecats=list(dict(self.policy['Marital_Mappings'][external]));E['Marital_Status']=[ecats[i%len(ecats)] for i in range(12)];E['Sex_Gender']='UNSEEN';E.iloc[-1,E.columns.get_loc('Sex_Gender')]='';E.iloc[-1,E.columns.get_loc('Marital_Status')]='';E.iloc[-1,E.columns.get_loc('Age')]=np.nan
   if u['Configuration']=='EXPANDED':E['Department_Common']='UNSEEN_DEPT';E['Job_Role_Position_Common']='UNSEEN_ROLE'
   E.attrs['Data_Role']='EXTERNAL';E=self.route(E,domain,external);folder=self.verification/'smoke'/proc;journal=Journal(folder/'journals',self.session);graph=FitGraph(folder/'checkpoints',self.U,self.S4,{**self.basebinding,'Synthetic_Procedure':proc},journal,'SYNTHETIC');row=self.allcatalogs[u['Catalog_ID']][0];rr,routes,stops=self._smoke_memberships(ids,y.to_dict(),u)
   with graph.intercept():
    model,mp,cp,reused=self._fit_cal_context(graph,u,row,X,y,'SYN_FINAL',rr,routes,stops,[*H.index,*E.index],True);before=graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START'];again,_,_,reuse=self._fit_cal_context(graph,u,row,X,y,'SYN_FINAL',rr,routes,stops,[*H.index,*E.index],True);need(reuse and graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START']==before,'Recovery repeated native fit')
   base=self.S4.raw_final_estimator(model);state=self.S4.digest(base.preprocess_.state());p1=model.predict_proba(E);p2=model.predict_proba(E.iloc[::-1]);h=model.predict_proba(H);reload=cloudpickle.loads(read(mp));need(np.allclose(p1,p2[::-1],atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(p1,reload.predict_proba(E),atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.isfinite(h).all() and self.S4.digest(base.preprocess_.state())==state,'Routing/heldout/reload/state test failed')
   tr=ids[:90];va=ids[90:];seed=self.R.model_seed(self.R.model_entropy(f,domain,u['Source_Target'],int(u['Nested_Scope_s']),10,0,9,9,int(row['Base_Candidate_Ordinal'])),np);candidate=self._base_candidate(u,row,tr,seed,True);task=self._task(u,'SYN_CANDIDATE',{self.R.s4digest(sorted(tr)):seed})
   with graph.intercept(),graph.scope(task),self.S4.fitting_scope([tr],[*E.index,*H.index],y.to_dict(),'S8_SYN_CANDIDATE',proc,synthetic=True):candidate.fit(X.loc[tr],y.loc[tr],eval_set=[(X.loc[va],y.loc[va])])
   need(candidate.actual_model_seed_==seed,'Native candidate seed route failed');bad=E.copy();bad.iloc[0,bad.columns.get_loc('Marital_Status')]='__UNREGISTERED__'
   try:self.route(bad,domain,external)
   except ValueError:pass
   else:raise ValueError('Unregistered raw marital label accepted')
   ev=save(folder/'Integration_PASS.json',{'Status':'PASS','Procedure':proc,'Domain':domain,'Configuration':u['Configuration'],'Routing_Missing_Unseen_And_Shuffled_Alignment':'PASS','Held_Out_N':len(H),'Source_State_Unchanged':True,'Reload':'PASS','Native_Candidate_Seed':seed,'Checkpoint_Reuse_Extra_Fits':0,'Actual_Synthetic_Counts':graph.counts(),'Model':mp,'Substantive_Fits':0});checks.append({'Procedure':proc,'Status':'PASS','Evidence':ev});print('S8 synthetic integration',proc,'PASS',flush=True)
  return save(p,{'Status':'PASS','Binding':self.basebinding,'Checks':checks,'Substantive_Fits':0})
 def inherited(self):
  records=[]
  for uid,(p,r) in self.prototypes.items():
   u=self.matrix[uid]
   for k in ['Unit_ID','Procedure_ID','Family_Code','Source_Domain','Source_Target','External_Target','Configuration','Compensation','Fit_Scope','Nested_Scope_s']:need(r['Unit'][k]==u[k],'Inherited role mismatch '+k)
   selection=json.loads(read(r['Selection']));need(selection['Catalog']==self.spec['Catalogs'][u['Catalog_ID']],'Inherited catalog mismatch');model=cloudpickle.loads(read(r['Final_Model']));base=self.S4.raw_final_estimator(model);state=base.preprocess_.state();need(list(base.columns)==self.policy['STRICT']['Columns'],'Inherited feature order mismatch');X,y,t=self.source_data(u);scope,idx=self.scope_for(u,X,y);need(not scope[1] and state['Training_IDs_SHA256']==self.S4.ids_hash(scope[0]),'Inherited source membership mismatch')
   z=save(self.evaluation/uid/'S8_Unit_Completion.json',{'Status':'PASS','Origin':'INHERITED_S7_VERIFIED','Unit':u,'Base_Binding':self.basebinding,'Source_Receipt':p,'Required_Artifacts':r['Required_Artifacts']+[r['Final_Model'],r['Selection'],r['Threshold'],r['Master_Predictions'],r['Fitting_Receipt']],'New_S8_Fits':0,'Schema_Equivalence':{'Source_Target_Version':'Source_Target','External_Target_Version':'External_Target','Compensation_Representation':'Compensation','Fairness_Branch':'AWARE','Full_Source_Repetition_Fold':'NOT_APPLICABLE','Probability_Columns':'Probability_Stream RAW/CALIBRATED plus Probability','Evaluation_Population':'S7 EXTERNAL_HR_PRIMARY_ELIGIBLE corresponds to S8 EXTERNAL with Eligible=True; both refer to the same 279 HR Primary employees'},'S9':'NOT RUN'});records.append({'Unit_ID':uid,'Receipt':z,'Source_Receipt':p,'Origin':'INHERITED_S7_VERIFIED','New_S8_Fits':0})
  return records
 def prepare(self):
  try:
   self.checkrow('S8_AUTHORITY','PASS',self.authority());self.checkrow('S8_ENVIRONMENT_CODE','PASS',self.environment());self.load_inputs_memberships();audit=[];cache={}
   for uid,u in self.matrix.items():
    key=(u['Source_Domain'],u['Configuration'])
    if key not in cache:cache[key]=self.source_data(u)
    X,y,t=cache[key];scope,idx=self.scope_for(u,X,y);audit.append({**u,'Source_Eligible_N':len(y),'Source_Training_N':len(scope[0]),'Source_Held_Out_N':len(scope[1]),'Training_Order_SHA256':self.R.digest(scope[0]),'Held_Out_Order_SHA256':self.R.digest(scope[1]),'Membership_Verification_Status':'PASS','Observed_Execution_Status':'NOT_RUN_DURING_PREPARATION'})
   mp=savecsv(self.verification/'S8_Execution_Matrix.csv',audit);self.checkrow('S8_MATRIX_MEMBERSHIPS','PASS',{'Matrix':mp,'Outer':120,'Full':8,'New_Expected':126});inherit=self.inherited();rp=savecsv(self.verification/'S8_Prototype_Reuse_Crosswalk.csv',inherit);self.checkrow('S8_INHERITED','PASS',{'Crosswalk':rp,'New_Fits':0});smoke=self.smoke();self.checkrow('S8_INTEGRATION','PASS',{'Evidence':smoke});p=self.verification/'S8_Preexecution_Release.json'
   if p.exists():old=json.loads(p.read_bytes());need(old['Status']=='PASS' and old['Base_Binding']==self.basebinding,'Saved preparation changed');receipt=pin(p)
   else:receipt=save(p,{'Status':'PASS','Base_Binding':self.basebinding,'Checks':self.checks,'Matrix':mp,'Reuse_Crosswalk':rp,'Integration':smoke,'Substantive_Fits':0,'S9':'NOT RUN'})
   save(self.root/'01_governance'/self.id/'S8_Implementation_Binding.json',{'Binding':self.basebinding,'Preparation':receipt,'Change':'Generalizes released S7 source-only executor to all registered domains/configurations and outer scopes; inherits construct-equivalent routing. No frozen scientific rule changed.','Fitting_Default':'EMPTY EXPLICIT LIST','S9':'NOT RUN'});print('S8 PREPARATION PASS',json.dumps(receipt),flush=True);return True
  except Exception as e:save(self.invocation/'S8_Preparation_Failure.json',{'Status':'FAIL','Reason':str(e),'Traceback':traceback.format_exc(),'Substantive_Fits':0});print('S8 PREPARATION FAIL',str(e),flush=True);return False
 def verify_prepared(self):
  r=self.jget(pin(self.verification/'S8_Preexecution_Release.json'),'S8_PREEXECUTION_RELEASE');need(r['Status']=='PASS' and r['Base_Binding']==self.basebinding and {z['Check_ID'] for z in r['Checks']}==set(PRECHECKS),'Preparation incomplete/changed')
  for z in r['Checks']:need(z['Status']=='PASS','Preparation check not PASS');read({'Path':z['Evidence_Path'],'SHA256':z['Evidence_SHA256']})
  self.get(r['Matrix'],'PREPARED_MATRIX');self.get(r['Integration'],'PREPARED_INTEGRATION');return r
 def save_heldout(self,model,base,cut,mp,u,folder):
  if not len(self.XH):return None
  raw=base.predict_proba(self.XH)[:,1];cal=model.predict_proba(self.XH)[:,1];rr=[]
  for stream,values in [('RAW',raw),('CALIBRATED',cal)]:
   for j,(i,p) in enumerate(zip(self.XH.index,values)):rr.append({**self._common(u),'Row_ID':i,'Population':'SOURCE_HELDOUT','Probability_Stream':stream,'Probability':float(p),'Uncalibrated_Probability':float(raw[j]),'Calibrated_Probability':float(cal[j]),'Threshold':cut,'Predicted_Class':int(p>=cut),'Model_State_SHA256':mp['SHA256'],'Decision_Role':'PRINCIPAL' if stream=='CALIBRATED' else 'RAW_PROBABILITY_DIAGNOSTIC_NOT_PRIMARY'})
  self.U.validate_rows('predictions',rr,list(self.XH.index));p=savecsv(folder/'Source_Outer_Held_Out_Predictions_Locked.csv',rr);lock=save(folder/'Source_Outer_Held_Out_Lock.json',{'Predictions':p,'Population':'SOURCE_HELDOUT','Employee_N':len(self.XH),'Source_Selected_Threshold':cut,'Model':mp,'Labels_Joined':False});return {'Predictions':p,'Lock':lock,'Employee_N':len(self.XH)}
 def _fit_cal_context(self,graph,u,row,X,y,layer,rr,routes,stopping,forbidden,synthetic=False):
   expected={r['Parent_Set_SHA256_S4']:int(r['Seed']) for r in routes};task=self._task(u,layer,expected,Selected_Candidate=row['Candidate_ID'],Weighting=row['Weighting'],Calibration_Memberships_SHA256=digest(rr),Stopping_Memberships_SHA256=digest(stopping),Forbidden_IDs_SHA256=digest(sorted(forbidden)))
   est,_,_,_=self._calibrator(u,row,list(X.index),layer,(rr,routes,stopping) if synthetic else None)
   details={'Source_X':frame_hash(X),'Source_y':labels_hash(y),'Parent_IDs':list(X.index),'Nested_Calibration_Memberships':rr,'Stopping_Memberships':stopping,'Candidate':row,'Forbidden_IDs':list(forbidden)}
   def compute():
    allowed=[r['Train_IDs'] for r in rr]+[list(X.index)]
    with warnings.catch_warnings(record=True) as cal_warnings, self.S4.fitting_scope(allowed,forbidden,y.to_dict(),'S8_'+layer,u['Unit_ID'],synthetic=synthetic):
     warnings.simplefilter('always');est.fit(X,y)
    need(est.ensemble is False and list(est.classes_)==[0,1] and len(est.calibrated_classifiers_)==1,'Calibrated procedure orientation/ensemble differs')
    blob=cloudpickle.dumps(est);return {'calibrated.pkl':blob,'context.json':jb({'Task':task,'Source_IDs':list(X.index),'Calibration_Memberships':rr,'Stopping_Memberships':stopping,'Forbidden_IDs':list(forbidden),'Model_State_SHA256':sha(blob),'Calibration_Warnings':[{'Category':w.category.__name__,'Message':str(w.message)} for w in cal_warnings]})}
   with graph.scope(task):
    folder,reused=graph.checkpoint('CALIBRATED_CONTEXT',details,compute,['calibrated.pkl','context.json'])
   fitted=cloudpickle.loads((folder/'calibrated.pkl').read_bytes());need(list(fitted.classes_)==[0,1] and fitted.ensemble is False,'Resumed calibrator metadata differs')
   return fitted,pin(folder/'calibrated.pkl'),pin(folder/'COMMIT.json'),reused
 def candidate_fold(self,graph,u,row,r):
   i=int(r['Fold_Zero_Based']);tr=r['Train_IDs'];va=r['Validation_IDs'];seed=self.R.model_seed(self.R.model_entropy(u['Family_Code'],u['Source_Domain'],u['Source_Target'],int(u['Nested_Scope_s']),10,i,9,9,int(row['Base_Candidate_Ordinal'])),np);A=self.XS.loc[tr];V=self.XS.loc[va];ya=self.yS.loc[tr];yv=self.yS.loc[va];need(set(tr).isdisjoint(va),'Candidate fold overlap')
   task=self._task(u,'CANDIDATE_'+row['Candidate_ID']+'_I'+str(i),{self.R.s4digest(sorted(tr)):seed},Candidate_ID=row['Candidate_ID'],Inner_Fold=i,Weighting=row['Weighting'])
   details={'Candidate':row,'Inner_Fold':i,'Seed':seed,'Train_IDs':tr,'Validation_IDs':va,'X_Train':frame_hash(A),'y_Train':labels_hash(ya),'X_Validation':frame_hash(V),'y_Validation':labels_hash(yv)}
   def compute():
    estimator=self._base_candidate(u,row,tr,seed)
    try:
     with self.S4.fitting_scope([tr],[*self.XE.index,*self.XH.index],pd.concat([ya,yv]).to_dict(),'S8_CANDIDATE_INNER',u['Unit_ID'],synthetic=False):estimator.fit(A,ya,eval_set=[(V,yv)])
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
 def fit_unit(self):
   need(self.unit_id not in ['CB01_FULL','LG01_FULL'],'Inherited S7 prototype must not be fitted by S8');self.preflight();self.verify_prepared();family=self.family;need(family in self.units,'Unregistered family');u=self.units[family];uid=u['Unit_ID'];folder=self.fitting/uid;folder.mkdir(exist_ok=True)
   done=folder/'Unit_Fitting_Complete.json'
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
     scorepin=savecsv(folder/'Candidate_Fold_Results.csv',[{**self._common(u),**r} for r in scores]);selection=self.U.select_source_candidate(self.catalogs[family],scores,'SOURCE_INNER');chosen=next(r for r in self.catalogs[family] if r['Candidate_ID']==selection['Candidate_ID']);self.selected_candidate_id=chosen['Candidate_ID'];selectionpin=save(folder/'Source_Only_Selected_Candidate.json',{'Unit':u,'Selected':chosen,'Selection':selection,'Catalog':self.spec['Catalogs'][family+'_'+u['Source_Domain']],'Interpretation':'Four-fold source tuning; external outcomes not read'})
     summary=[]
     for row in self.catalogs[family]:
      ss=sorted([r for r in scores if r['Candidate_ID']==row['Candidate_ID']],key=lambda r:r['Inner_Fold']);valid=all(r['Status']=='VALID' for r in ss);summary.append({**self._common(u),'Candidate_ID':row['Candidate_ID'],'Weighting':row['Weighting'],**{'Inner_AP_'+str(i):ss[i]['AP'] for i in range(4)},'Mean_Inner_AP':sum(r['AP'] for r in ss)/4 if valid else None,'Eligible':valid,'Selected':row['Candidate_ID']==chosen['Candidate_ID'],'Rejection_Reason':'; '.join(r['Reason'] for r in ss if r['Reason']),'Parameters_JSON':row['Parameters_JSON']})
     summarypin=savecsv(folder/'Candidate_Search_Comparison.csv',summary)
     threshold={};contexts=[]
     for r in sorted(self.scopes[family][2]['THRESHOLD'],key=lambda r:r['Fold_Zero_Based']):
      k=int(r['Fold_Zero_Based']);train=r['Train_IDs'];valid=r['Validation_IDs'];A=self.XS.loc[train];V=self.XS.loc[valid];rr=self.scopes[family][2]['THRESHOLD_CALIBRATION_'+str(k)];routes=self.routes[uid]['THRESHOLD'][str(k)];stops=[self.stopby[r['Stopping_ID']] for r in routes]
      print(uid,'threshold calibration parent',k,flush=True);model,modelpin,contextpin,reused=self._fit_cal_context(graph,u,chosen,A,self.yS.loc[train],'THRESHOLD_'+str(k),rr,routes,stops,[*self.XE.index,*self.XH.index,*valid])
      p=model.predict_proba(V)[:,1]
      for employee,prob in zip(valid,p):need(employee not in threshold,'Duplicate threshold OOF employee');threshold[employee]={'Probability':float(prob),'Threshold_Fold':k}
      contexts.append({'Layer':'THRESHOLD_'+str(k),'Model':modelpin,'Checkpoint':contextpin,'Context_Details':pin(Path(contextpin['Path']).parent/'context.json')})
     root=self.scopes[family][0];need(set(threshold)==set(root),'Threshold OOF cohort coverage differs');oof=np.array([threshold[i]['Probability'] for i in root]);ys=self.yS.loc[root];threshold_path=folder/'Source_Selected_Threshold.json'
     if threshold_path.exists():
      recorded=json.loads(threshold_path.read_bytes());need(recorded['Source_OOF_Probability_SHA256']==digest(oof.tolist()) and recorded['Source_y_SHA256']==labels_hash(ys) and recorded['Selected_Candidate_ID']==chosen['Candidate_ID'],'Saved threshold evidence identity differs');cut=recorded['Source_Selected_Threshold'];selected={'Selected':recorded['Selected'],'Candidates':recorded['Cutoff_Table']};cutpin=pin(threshold_path)
     else:
      selected=self.U.mcc_threshold(ys.to_numpy(),oof);cut=selected['Selected']['Threshold'];cutpin=save(threshold_path,{'Unit':u,'Source_Selected_Threshold':cut,'Selected':selected['Selected'],'Cutoff_Table':selected['Candidates'],'Source_OOF_Order_SHA256':self.R.digest(root),'Source_OOF_Probability_SHA256':digest(oof.tolist()),'Source_y_SHA256':labels_hash(ys),'Selected_Candidate_ID':chosen['Candidate_ID'],'Candidate_Selection_Design':'Parent-level source candidate selection retained; threshold optimization is not unbiased validation','External_Outcomes_Used':False})
     pp=self.predictions/uid;pp.mkdir(exist_ok=True);oofpin=savecsv(pp/'Source_Threshold_OOF_Predictions.csv',[{**self._common(u),'Row_ID':i,'Outcome':int(ys.loc[i]),'Probability_Stream':'CALIBRATED','Population':'SOURCE_THRESHOLD_OPTIMIZATION_OOF','Probability':threshold[i]['Probability'],'Threshold_Fold':threshold[i]['Threshold_Fold'],'Threshold':cut,'Predicted_Class':int(threshold[i]['Probability']>=cut),'Unbiased_Validation':False} for i in root])
     print(uid,'final permitted-source-training calibrated procedure',flush=True);model,modelpin,contextpin,reused=self._fit_cal_context(graph,u,chosen,self.XS.loc[root],ys,'FINAL',self.scopes[family][2]['FINAL_CALIBRATION'],self.routes[uid]['FINAL'],[self.stopby[r['Stopping_ID']] for r in self.routes[uid]['FINAL']],[*self.XE.index,*self.XH.index])
     contexts.append({'Layer':'FINAL','Model':modelpin,'Checkpoint':contextpin,'Context_Details':pin(Path(contextpin['Path']).parent/'context.json')});base=self.S4.raw_final_estimator(model);before=graph.counts();raw=base.predict_proba(self.XE)[:,1];cal=model.predict_proba(self.XE)[:,1];margin=base.decision_function(self.XE);need(graph.counts()==before,'Raw prediction caused fitting')
     need(np.isfinite(raw).all() and np.isfinite(cal).all() and ((raw>=0)&(raw<=1)).all() and ((cal>=0)&(cal<=1)).all() and np.allclose(raw,expit(margin),atol=1e-12,rtol=1e-10),'Final probability/orientation failed')
     reload=cloudpickle.loads(read(modelpin));need(np.allclose(reload.predict_proba(self.XE)[:,1],cal,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(self.S4.raw_final_estimator(reload).decision_function(self.XE),margin,atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Final reloaded probability/margin differs')
     need(np.allclose(model.predict_proba(self.XE.iloc[::-1])[:,1],cal[::-1],atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Shuffled external prediction alignment differs')
     state=base.preprocess_.state();statehash=self.S4.digest(state);perturb=self.XE.copy();perturb['Compensation_Raw_Monthly']*=100;model.predict_proba(perturb);need(self.S4.digest(base.preprocess_.state())==statehash,'External predictions changed source preprocessing')
     rows_master=[]
     for stream,values in [('RAW',raw),('CALIBRATED',cal)]:
      for j,(i,p) in enumerate(zip(self.XE.index,values)):rows_master.append({**self._common(u),'Row_ID':i,'Population':'EXTERNAL','Probability_Stream':stream,'Probability':float(p),'Uncalibrated_Probability':float(raw[j]),'Calibrated_Probability':float(cal[j]),'Threshold':cut,'Predicted_Class':int(p>=cut),'Decision_Role':'PRINCIPAL' if stream=='CALIBRATED' else 'RAW_DIAGNOSTIC_AT_UNCHANGED_CALIBRATED_CUTOFF_NOT_PRIMARY','Model_State_SHA256':modelpin['SHA256']})
     self.U.validate_rows('predictions',rows_master,list(self.XE.index));masterpin=savecsv(pp/'External_Master_Predictions_Locked.csv',rows_master)
     lockpath=pp/'External_Prediction_Lock_Receipt.json'
     if lockpath.exists():
      previous=json.loads(lockpath.read_bytes());need(previous['Predictions']==masterpin and previous['Model']==modelpin and previous['Source_Selected_Threshold']==cut and previous['External_Outcomes_Read'] is False,'Existing prediction lock identity differs');lockpin=pin(lockpath)
     else:
      lockpin=save(pp/'External_Prediction_Lock_Receipt.json',{'Unit':u,'Locked_UTC':datetime.now(timezone.utc).isoformat(),'Predictions':masterpin,'External_Master_N':len(self.XE),'Employee_Order_SHA256':self.R.digest(list(self.XE.index)),'Raw_And_Calibrated_Streams':True,'Source_Selected_Threshold':cut,'Model':modelpin,'Selected_Candidate':selectionpin,'Threshold_Evidence':cutpin,'External_Outcomes_Read':False,'External_Outcome_Columns_Saved':False,'Primary_Decisions':'CALIBRATED stream only; raw probability diagnostics do not replace principal decisions','Raw_Extra_Fits':0})
     journal.add('EXTERNAL_PREDICTIONS_LOCKED',Mode='SUBSTANTIVE',Unit_ID=uid,Lock=lockpin)
     hlock=self.save_heldout(model,base,cut,modelpin,u,pp)
     pay=self.XE['Compensation_Raw_Monthly'].to_numpy(float);knots=state['Rank']['Value_Knots'];ranks=base.preprocess_.rank_.transform(pay);comp=save(folder/'Final_Preprocessing_Compensation_Audit.json',{'Source_Training_N':state['Rank']['N_Source_Training'],'Source_Min':min(knots),'Source_Max':max(knots),'External_Master_N':len(pay),'Below_Source_Minimum_N':int((pay<min(knots)).sum()),'Above_Source_Maximum_N':int((pay>max(knots)).sum()),'At_Rank_Zero_N':int((ranks==0).sum()),'At_Rank_One_N':int((ranks==1).sum()),'External_Rank_Range':[float(ranks.min()),float(ranks.max())],'Source_Preprocessing_State':state,'Source_State_SHA256':statehash,'External_Refit':False,'Categories':{c:{'Unknown_External_N':int(sum(v not in state['Category_Seen'][c] for v in base.preprocess_.clean(self.XE)[c])),'Policy':state['Unknown_Policy']} for c in state['Category_Seen']}})
    # All aggregate artifacts below reference private employee/model checkpoints.
    records=journal.all();native=[r['Evidence'] for r in records if r['Event']=='NATIVE_EVIDENCE'];preps=[r['Evidence'] for r in records if r['Event']=='PREPROCESS_EVIDENCE'];raw_events={r['Evidence']['Event_ID']:r['Evidence'] for r in records if r['Event']=='FROZEN_FIT_EVENT'}
    auditpin=save(self.invocation/(uid+'_Actual_Fit_And_Stopping_Evidence.json'),{'Native':native,'Preprocessing':preps,'Fit_Events':list(raw_events.values()),'Context_Models':contexts,'Actual_Counts':graph.counts(),'Calibrator_Fit_Attempts':sum(bool(e.get('Calibrator_Fit_Attempt')) for e in raw_events.values()),'Calibrator_Fits_Completed':sum(bool(e.get('Calibrator_Fit_Completed')) for e in raw_events.values()),'External_Outcomes_Read':False})
    required=[scorepin,selectionpin,summarypin,cutpin,oofpin,modelpin,contextpin,masterpin,lockpin,comp,auditpin]+([hlock['Predictions'],hlock['Lock']] if hlock else [])
    fitreceipt=save(done,{'Status':'FITTING_AND_PREDICTION_LOCK_COMPLETE','Unit':u,'Binding':self.binding,'Required_Artifacts':required,'Search':summarypin,'Selection':selectionpin,'Threshold':cutpin,'Final_Model':modelpin,'Prediction_Lock':lockpin,'Master_Predictions':masterpin,'Source_Threshold_OOF':oofpin,'Preprocessing_Audit':comp,'Actual_Fit_Evidence':auditpin,'Final_Model_Context':contexts[-1],'Source_Held_Out_Lock':hlock,'External_Outcomes_Read':False,'Technical_Completion':'PENDING_EXTERNAL_EVALUATION_AND_VERIFICATION','S9':'NOT RUN'})
    print(uid,'source fitting and prediction lock complete',json.dumps(fitreceipt),flush=True);return True
   except Exception as e:
    save(self.invocation/(uid+'_Fitting_Failure.json'),{'Unit':u,'Status':'FAIL','Reason':str(e),'Traceback':traceback.format_exc(),'Counts':graph.counts(),'Valid_Checkpoints_Preserved':True,'Required_Remedy':'Resume same code/config/environment and unchanged inputs. Corrupted or mismatched committed checkpoints require explicit resolution; never overwrite them.'});print(uid,'FITTING FAIL',str(e),flush=True);return False
 def evaluate_unit(self):
  self.preflight();self.verify_prepared();uid=self.unit_id;u=self.active;folder=self.fitting/uid;done=folder/'Unit_Fitting_Complete.json';need(done.is_file(),'Missing saved fitting/prediction lock; evaluation cannot fit');fit=json.loads(done.read_bytes());need(fit['Binding']==self.binding,'Fitting binding differs')
  for p in fit['Required_Artifacts']:read(p)
  final=self.evaluation/uid/'S8_Unit_Completion.json'
  if final.exists():r=json.loads(final.read_bytes());need(r['Status']=='PASS' and r['Binding']==self.binding,'Existing completion differs');[read(p) for p in r['Required_Artifacts']];print(uid,'completed matching unit reused',flush=True);return True
  def deny(*a,**k):raise RuntimeError('S8_EVALUATION_MUST_NOT_FIT')
  self.S4.SourcePrepared.fit=deny;self.S4.train_tree=deny;self.S4._cal._SigmoidCalibration.fit=deny;checks=[];d=self.evaluation/uid/'attempts'/self.session;d.mkdir(parents=True,exist_ok=True)
  def check(cid,o):p=save(self.invocation/'checks'/uid/(cid+'.json'),{'Status':'PASS','Check_ID':cid,'Observed':o,'Binding':self.binding});checks.append({'Check_ID':cid,'Status':'PASS','Evidence_Path':p['Path'],'Evidence_SHA256':p['SHA256'],'Failure_Reason':''})
  try:
   check('IDENTITY_ENVIRONMENT',{'Header':pin(folder/'Unit_Execution_Header.json'),'Environment':self.envpin});ev=self.verify_fit_evidence(u,fit);check('FITTING_ISOLATION_SEEDS_STOPPING',ev)
   threshold=json.loads(read(fit['Threshold']));cut=threshold['Source_Selected_Threshold'];self.selected_candidate_id=json.loads(read(fit['Selection']))['Selected']['Candidate_ID'];need(self.selected_candidate_id==threshold['Selected_Candidate_ID'],'Selection/threshold differs');populations=[('EXTERNAL',fit['Master_Predictions'],list(self.XE.index))]
   if len(self.XH):populations.append(('SOURCE_HELDOUT',fit['Source_Held_Out_Lock']['Predictions'],list(self.XH.index)))
   allpred={};counts={}
   for pop,p,ids in populations:
    rr=rows(read(p));need(len(rr)==2*len(ids),'Prediction stream row counts');typed=[]
    for z in rr:typed.append({**z,'Probability':float(z['Probability']),'Threshold':float(z['Threshold']),'Predicted_Class':int(z['Predicted_Class'])})
    self.U.validate_rows('predictions',typed,ids)
    for stream in ['RAW','CALIBRATED']:
     ss=[z for z in rr if z['Probability_Stream']==stream];need([z['Row_ID'] for z in ss]==ids,'Prediction IDs/order differ')
     for z in ss:need(z['Population']==pop and z['Unit_ID']==uid and z['Selected_Candidate_ID']==self.selected_candidate_id and float(z['Threshold'])==cut and int(z['Predicted_Class'])==int(float(z['Probability'])>=cut),'Locked schema/threshold identity differs')
    need(not any(k in rr[0] for k in ['Outcome','Eligible','Attrition','Attrition_Primary']),'Outcome field in locked artifact');allpred[pop]=rr;counts[pop]=len(ids)
   check('LOCKED_PREDICTIONS_SCHEMA',{'Unique_Employee_Counts_By_Population':counts,'Streams':'RAW and CALIBRATED distinct','Full_Source_Repetition_Fold':'NOT_APPLICABLE'})
   comp=json.loads(read(fit['Preprocessing_Audit']));need(comp['Source_Training_N']==len(self.XS) and comp['External_Master_N']==len(self.XE),'Compensation state count differs');check('COMPENSATION_CATEGORIES',{'Final_State_Audit':fit['Preprocessing_Audit'],'All_Per_Fit_States':fit['Actual_Fit_Evidence'],'External_Fit':False})
   oof=rows(read(fit['Source_Threshold_OOF']));need([z['Row_ID'] for z in oof]==list(self.XS.index) and digest([float(z['Probability']) for z in oof])==threshold['Source_OOF_Probability_SHA256'],'Threshold OOF identity differs');model=cloudpickle.loads(read(fit['Final_Model']));need(model.ensemble is False and list(model.classes_)==[0,1],'Calibrator class/ensemble orientation');calpin=save(d/'Final_Calibration_Parameters.json',{'Method':'SIGMOID','Ensemble':False,'Source_Parent_N':len(self.XS),'Coefficients':[{'a':float(x.a_),'b':float(x.b_)} for x in model.calibrated_classifiers_[0].calibrators],'Model':fit['Final_Model']});check('CALIBRATION_THRESHOLD',{'Threshold':fit['Threshold'],'Calibration_Parameters':calpin,'Source_Threshold_Employee_N':len(oof),'Interpretation':'Threshold optimization retains parent-level candidate selection; not unbiased validation'})
   lock=json.loads(read(fit['Prediction_Lock']));need(lock['External_Outcomes_Read'] is False and lock['Source_Selected_Threshold']==cut,'Prediction lock invalid');order=save(d/'Evaluation_Order_Receipt.json',{'Event':'EXTERNAL_LABEL_READ_START','UTC':datetime.now(timezone.utc).isoformat(),'Preceding_Lock':fit['Prediction_Lock'],'Locked_UTC':lock['Locked_UTC'],'All_Fitting_Disabled':True});check('LABEL_JOIN_ORDER',{'Lock':fit['Prediction_Lock'],'Evaluation_Order':order})
   raw=pd.read_csv(io.BytesIO(self.get(self.rolepins[self.external_domain+'_'+u['Configuration']],'EXTERNAL_TARGET_EVALUATION_ONLY')),dtype=str,keep_default_na=False,usecols=['Row_ID',self.external_target['Target']]).set_index('Row_ID');need(raw[self.external_target['Target']].isin(['','0','1','0.0','1.0']).all(),'Invalid external binary target');yext={i:int(float(v)) for i,v in raw[self.external_target['Target']].items() if v!=''};need(len(yext)==int(self.external_target['Eligible_N']) and sum(yext.values())==int(self.external_target['Positive_N']) and self.R.digest(sorted(yext.items()))==self.external_target['Target_ID_Label_SHA256'],'External evaluation cohort differs');X,ys,t=self.source_data(u);metricrows=[];metricdict={};joined=[];reliability=[]
   for pop,rr in allpred.items():
    outcome=yext if pop=='EXTERNAL' else ys.loc[list(self.XH.index)].to_dict();ids=[z['Row_ID'] for z in rr if z['Probability_Stream']=='CALIBRATED' and z['Row_ID'] in outcome];need(len(ids)==(int(self.external_target['Eligible_N']) if pop=='EXTERNAL' else len(self.XH)),'Eligible evaluation count differs')
    for stream in ['RAW','CALIBRATED']:
     by={z['Row_ID']:z for z in rr if z['Probability_Stream']==stream};y=np.array([outcome[i] for i in ids]);p=np.array([float(by[i]['Probability']) for i in ids]);m=self.metrics.evaluate(y,p,cut if stream=='CALIBRATED' else None);ind=self.metrics.independent_core(y,p,cut);metricdict[pop+'|'+stream]=m
     for k in ['AP','ROC_AUC','Brier','Log_Loss']+(['TP','TN','FP','FN','MCC'] if stream=='CALIBRATED' else []):need((m[k] is None and ind[k] is None) or math.isclose(float(m[k]),float(ind[k]),rel_tol=1e-10,abs_tol=1e-10),'Independent metric differs '+k)
     for k in ['AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope']+(['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate'] if stream=='CALIBRATED' else []):
      value=m[k];reason=m.get('Calibration_Diagnostic_Reason','') if value is None and k.startswith('Calibration_') else 'No negative predictions' if value is None and k=='NPV' else 'Undefined denominator/single class' if value is None else 'Registered constant prediction/zero_division convention' if (k=='MCC' and m.get('Constant_Classification')) or (k in ['Precision','F1'] and m.get('Zero_Positive_Predictions')) else '';metricrows.append({**self._common(u),'Population':pop,'Probability_Stream':stream,'Metric':k,'Value':value,'Status':'UNDEFINED' if value is None else 'DEFINED','Reason':reason,'N':m['N'],'Positive_N':m['Positive_N'],'Prevalence':m['Prevalence']})
     joined += [{**by[i],'Outcome':outcome[i],'Eligible':True} for i in ids]
     for z in self.metrics.reliability(y,p):reliability.append({**self._common(u),'Population':pop,'Probability_Stream':stream,**z})
   jp=savecsv(self.predictions/uid/'Evaluation_Joined_Predictions.csv',joined);back=rows(read(jp))
   for key,m in metricdict.items():
    pop,stream=key.split('|');rr=[z for z in back if z['Population']==pop and z['Probability_Stream']==stream];b=self.metrics.independent_core(np.array([int(z['Outcome']) for z in rr]),np.array([float(z['Probability']) for z in rr]),cut)
    for k in ['AP','ROC_AUC','Brier','Log_Loss']+(['TP','TN','FP','FN','MCC'] if stream=='CALIBRATED' else []):need((m[k] is None and b[k] is None) or math.isclose(float(m[k]),float(b[k]),rel_tol=1e-10,abs_tol=1e-10),'Saved-file metric reconstruction differs')
   metrics=savecsv(d/'S8_Unit_Evaluation_Metrics.csv',metricrows);mj=save(d/'S8_Unit_Evaluation_Metrics.json',{'Unit':u,'Results':metricdict,'Raw_Threshold_Optimization':'NOT PERFORMED; raw probabilities diagnostic only','Comparisons_Uncertainty_Conditional':'NOT RUN'});rp=savecsv(d/'S8_Reliability_Bins.csv',reliability);check('METRIC_RECONSTRUCTION',{'Metric_Table':metrics,'Joined_Predictions':jp,'Independent_And_Saved_Readback':'PASS','Undefined_Reasons':'Retained'})
   for pop,A in [('EXTERNAL',self.XE),('SOURCE_HELDOUT',self.XH)]:
    if not len(A):continue
    rr=allpred[pop];expected=np.array([float(z['Probability']) for z in rr if z['Probability_Stream']=='CALIBRATED']);eraw=np.array([float(z['Probability']) for z in rr if z['Probability_Stream']=='RAW']);p=model.predict_proba(A)[:,1];raw=self.S4.raw_final_estimator(model).predict_proba(A)[:,1];need(np.allclose(p,expected,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.allclose(raw,eraw,atol=self.policy['ATOL'],rtol=self.policy['RTOL']) and np.array_equal(p>=cut,expected>=cut),'Fresh-process reload differs')
   check('RELOAD',{'Fresh_Evaluation_Process':True,'Probability_Margin_Tolerances':{'ATOL':self.policy['ATOL'],'RTOL':self.policy['RTOL']},'Classes':'EXACT'})
   commits=[];store=self.U.AtomicCheckpoint(folder/'checkpoints')
   for p in (folder/'checkpoints').glob('*/COMMIT.json'):c=json.loads(p.read_bytes());store.resume(p.parent.name,c['Identity'],c['Required']);commits.append(pin(p))
   actual=json.loads(read(fit['Actual_Fit_Evidence']));warn=[]
   for n in {n['Checkpoint']['Path']:n for n in actual['Native']}.values():
    for z in n['Warnings']:warn.append({'Phase':n['Phase'],'Level':z['Category'],'Message':z['Message'],'Disposition':'RECORDED'})
    for z in n['Native_Logs']:warn.append({'Phase':n['Phase'],'Level':z['Level'],'Message':z['Message'],'Disposition':n['Iteration_Audit']['Resolution']})
   for ctx in actual['Context_Models']:
    for z in json.loads(read(ctx['Context_Details'])).get('Calibration_Warnings',[]):warn.append({'Phase':ctx['Layer'],'Level':z['Category'],'Message':z['Message'],'Disposition':'CALIBRATION_WARNING_RETAINED'})
   wp=savecsv(d/'S8_Warnings_Iteration_Dispositions.csv',warn or [{'Level':'NONE','Message':'No warnings','Disposition':'OBSERVED'}]);check('CHECKPOINTS_WARNINGS_WORKLOAD',{'Verified_Commits':len(commits),'Actual_Counts':actual['Actual_Counts'],'Calibration_Attempts':actual['Calibrator_Fit_Attempts'],'Warnings':wp,'Origin':'NEW_S8_UNIT; inherited S7 fits separate','Native_Fit_Planned_Estimate':int(u['Candidate_Count'])*4+40})
   need({z['Check_ID'] for z in checks}==set(CHECKS),'Mandatory checks missing');report=savecsv(d/'S8_Unit_Verification_Report.csv',checks);required=[report,wp,metrics,mj,rp,jp,order,calpin,fit['Final_Model'],pin(done),*[{'Path':z['Evidence_Path'],'SHA256':z['Evidence_SHA256']} for z in checks]];receipt=save(final,{'Status':'PASS','Origin':'NEW_S8_EXECUTION','Unit':u,'Base_Binding':self.basebinding,'Binding':self.binding,'Checks':checks,'Fitting_Receipt':pin(done),'Model':fit['Final_Model'],'External_Predictions':fit['Master_Predictions'],'Source_Held_Out':fit.get('Source_Held_Out_Lock'),'Evaluation_Predictions':jp,'Metrics':metrics,'Metric_JSON':mj,'Verification_Report':report,'Calibration_Parameters':calpin,'Actual_Fit_Evidence':fit['Actual_Fit_Evidence'],'Warnings':wp,'Required_Artifacts':required,'S9':'NOT RUN'});print('S8 UNIT COMPLETE',uid,json.dumps(receipt),flush=True);return True
  except Exception as e:save(self.invocation/(uid+'_Evaluation_Failure.json'),{'Status':'FAIL','Unit_ID':uid,'Reason':str(e),'Traceback':traceback.format_exc(),'Completed_Fitting_Preserved':True});print(uid,'EVALUATION FAIL',str(e),flush=True);return False
 def status(self,write=True):
  self.preflight();self.verify_prepared();rr=[];byproc={};counts={'COMPLETE_NEW':0,'COMPLETE_INHERITED':0,'FAILED':0,'FITTED_PENDING_VERIFICATION':0,'NOT_STARTED':0};actual=[];references=[]
  for uid,u in self.matrix.items():
   p=self.evaluation/uid/'S8_Unit_Completion.json';state='NOT_STARTED';reason='';receipt=None
   if p.exists():
    r=json.loads(p.read_bytes());need(r['Base_Binding']==self.basebinding and r['Status']=='PASS','Completion binding/status conflict '+uid)
    for z in r['Required_Artifacts']:read(z)
    if r['Origin']=='INHERITED_S7_VERIFIED':state='COMPLETE_INHERITED';references.append({'Unit_ID':uid,'Role':'S7_COMPLETED_PROTOTYPE','Pin':r['Source_Receipt']})
    else:
     need({c['Check_ID'] for c in r['Checks']}==set(CHECKS) and all(c['Status']=='PASS' for c in r['Checks']),'Missing unit mandatory checks');state='COMPLETE_NEW';a=json.loads(read(r['Actual_Fit_Evidence']));actual.append({'Unit_ID':uid,'Family':u['Family_Code'],'Procedure_ID':u['Procedure_ID'],'Origin':'NEW_S8_UNIT','Observed_Counts':a['Actual_Counts'],'Calibration_Attempts':a['Calibrator_Fit_Attempts'],'Calibrator_Fits_Completed':a['Calibrator_Fits_Completed']});fit=json.loads(read(r['Fitting_Receipt']))
     for z in fit['Required_Artifacts']:read(z)
     for role in ['Model','External_Predictions','Evaluation_Predictions','Metrics','Metric_JSON','Actual_Fit_Evidence','Warnings','Fitting_Receipt']:references.append({'Unit_ID':uid,'Role':role,'Pin':r[role]})
     if r['Source_Held_Out']:references.append({'Unit_ID':uid,'Role':'SOURCE_HELDOUT','Pin':r['Source_Held_Out']['Predictions']})
    receipt=pin(p)
   else:
    failures=list((self.verification/'invocations').glob('*/'+uid+'_*Failure.json'))+list((self.verification/'invocations').glob('*/'+uid+'_*Failure*.json'))
    if failures:state='FAILED';reason='; '.join(sorted({json.loads(x.read_bytes()).get('Reason','See exact diagnostic '+str(x)) for x in failures}))
    elif (self.fitting/uid/'Unit_Fitting_Complete.json').exists():state='FITTED_PENDING_VERIFICATION'
   counts[state]+=1;byproc.setdefault(u['Procedure_ID'],{'Procedure_ID':u['Procedure_ID'],'Outer_Complete':0,'Outer_Required':15,'Full_Complete':0,'Full_Required':1,'New_Units':0,'Inherited_Units':0})
   if state.startswith('COMPLETE'):
    byproc[u['Procedure_ID']]['Outer_Complete' if u['Fit_Scope']=='OUTER_SOURCE_REFIT' else 'Full_Complete']+=1;byproc[u['Procedure_ID']]['Inherited_Units' if state=='COMPLETE_INHERITED' else 'New_Units']+=1
   rr.append({'Unit_ID':uid,'Procedure_ID':u['Procedure_ID'],'Family':u['Family_Code'],'Fit_Scope':u['Fit_Scope'],'Repetition':u['Repetition'] or 'NOT_APPLICABLE','Outer_Fold':u['Outer_Fold'] or 'NOT_APPLICABLE','Status':state,'Failure_Reason':reason,'Completion':receipt})
  active=[str(p) for p in (self.fitting/'worker_locks').glob('*_ACTIVE.json')];ready=counts['COMPLETE_NEW']==126 and counts['COMPLETE_INHERITED']==2 and not active;print('S8 observed unit counts:',json.dumps(counts),'Active worker locks:',active,flush=True)
  for r in byproc.values():print(json.dumps(r),flush=True)
  result={'Run_ID':self.id,'Counts':counts,'Units':rr,'By_Procedure':list(byproc.values()),'Actual_New_Workload':actual,'Artifact_References':references,'All_Execution_Checks_Complete':ready,'Active_Locks':active,'S8_Complete':False,'Delivery':'NOT YET VERIFIED BY THIS STATUS CALL','S9':'NOT RUN','Conditional_Analyses':'NOT RUN'}
  if write:
   observed=save(self.verification/'status_snapshots'/self.session/'S8_Status.json',result);savecsv(self.verification/'status_snapshots'/self.session/'S8_Unit_Status.csv',rr);previous=rows(read(self.s7['Progress_Successor']));updated=[]
   for r in previous:
    z=dict(r)
    if z['Phase']=='S8':z['Status']='EXECUTION_COMPLETE_DELIVERY_PENDING' if ready else 'IN_PROGRESS';z['Evidence']=json.dumps(observed)
    updated.append(z)
   savecsv(self.root/'01_governance'/self.id/'progress'/self.session/'S8_Observed_Progress.csv',updated)
  return result
 def package(self):
  status=self.status();need(not status['Active_Locks'],'Packaging blocked while a scientific worker is active; preserve work and run status only');release=self.verification/'S8_Preexecution_Release.json';prep=json.loads(release.read_bytes());folder=self.verification/'reviews'/self.session;payload=folder/'payload';payload.mkdir(parents=True,exist_ok=False);checks=[];blockers=[r['Unit_ID']+': '+r['Status']+(' '+r['Failure_Reason'] if r['Failure_Reason'] else '') for r in status['Units'] if not r['Status'].startswith('COMPLETE')]
  if status['Active_Locks']:blockers += ['Active workers: '+','.join(status['Active_Locks'])]
  def evidence(cid,state,observed,reason=''):
   p=save(self.invocation/'checks'/(cid+'.json'),{'Check_ID':cid,'Status':state,'Observed':observed,'Failure_Reason':reason,'Base_Binding':self.basebinding});checks.append({'Check_ID':cid,'Status':state,'Evidence_Path':p['Path'],'Evidence_SHA256':p['SHA256'],'Failure_Reason':reason})
  for c in prep['Checks']:read({'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']});checks.append({k:v for k,v in c.items() if k!='Observed'})
  evidence('S8_UNIT_EXECUTION_COVERAGE','PASS' if status['All_Execution_Checks_Complete'] else 'BLOCKED',{'Required_Outer':120,'Required_Full':8,'Observed':status['Counts'],'By_Procedure':status['By_Procedure']},'Remaining units or active workers' if blockers else '')
  # Assess observed held-out coverage only when every outer unit is verified.
  allouter=all(z['Status'].startswith('COMPLETE') for z in status['Units'] if z['Fit_Scope']=='OUTER_SOURCE_REFIT');coverage=[]
  if allouter:
   for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
    u=next(u for u in self.matrix.values() if u['Procedure_ID']==proc);X,y,t=self.source_data(u)
    for rep in [1,2,3]:
     seen=[]
     for unit in [v for v in self.matrix.values() if v['Procedure_ID']==proc and v['Fit_Scope']=='OUTER_SOURCE_REFIT' and int(v['Repetition'])==rep]:
      comp=json.loads((self.evaluation/unit['Unit_ID']/'S8_Unit_Completion.json').read_bytes());rr=rows(read(comp['Source_Held_Out']['Predictions']));ids=[r['Row_ID'] for r in rr if r['Probability_Stream']=='CALIBRATED'];scope,idx=self.scope_for(unit,X,y);need(ids==scope[1],'Actual held-out prediction membership differs');seen+=ids
     need(len(seen)==len(set(seen))==len(y) and set(seen)==set(y.index),'Held-out repetition coverage not exactly once');coverage.append({'Procedure_ID':proc,'Repetition':rep,'Folds':5,'Unique_Source_Employees':len(y),'Every_Employee_Exactly_Once':True,'Status':'PASS'})
  evidence('S8_OBSERVED_HELD_OUT_COVERAGE','PASS' if allouter else 'BLOCKED',coverage,'Outer units incomplete' if not allouter else '')
  headers=list(self.fitting.glob('*/Unit_Execution_Header.json'))
  for p in headers:r=json.loads(p.read_bytes());need(r['Binding']['Unit']['Unit_ID'] in self.matrix and r['Binding']['Unit']['Activation_Rule']=='ALWAYS','Unregistered/inactive unit executed')
  evidence('S8_REGISTERED_SCOPE_ONLY','PASS',{'Observed_New_Unit_Headers':len(headers),'Forbidden_Scope':'No conditional/fairness/repeat/model-family extension authorized','S7_Prototypes_New_S8_Fits':0})
  def copy(name,p):immutable(payload/name,read(p))
  copy('S8_Execution_Matrix.csv',prep['Matrix']);copy('S8_Prototype_Reuse_Crosswalk.csv',prep['Reuse_Crosswalk']);copy('S8_Preexecution_Release.json',pin(release));copy('S8_Execution_Binding.json',pin(self.fitting/'S8_Execution_Binding.json'));copy('S8_Configuration.json',self.cfg['Configuration_Pin'])
  for n,p in self.code.items():copy('code/'+n,p)
  for p in (self.fitting/'code/dependencies').glob('*.py'):copy('dependencies/'+p.name,pin(p))
  savecsv(payload/'S8_Unit_Status.csv',status['Units']);savecsv(payload/'S8_Procedure_Coverage.csv',status['By_Procedure']);savecsv(payload/'S8_Held_Out_Coverage.csv',coverage or [{'Status':'BLOCKED','Reason':'Outer execution incomplete'}]);save(payload/'S8_Actual_Workload.json',{'New_S8_Units':status['Actual_New_Workload'],'S7_Reuse_New_Fits':0,'Counts_Basis':'Actual attempt/success/failure/reuse journal events; procedure-level and native-fit counts are distinct','Planned_Matrix':'128 units: 120 outer and 8 full; 2 verified inherited, normally 126 new'});save(payload/'S8_Artifact_References.json',{'References':status['Artifact_References'],'Governing_References':self.refs,'Employee_Level_Artifacts_In_Review':False});save(payload/'S8_Prepackaging_Status.json',{'S8_Complete':False,'Execution_Ready':status['All_Execution_Checks_Complete'],'Archive_Readback':'PENDING','Blockers':blockers,'Limitations':['Full-source and refit results remain separate','Overlapping refits are not independent employees','Raw streams diagnostic; calibrated source cutoff principal','Parent-selected threshold OOF is optimization evidence','Weak performance does not fail technical execution','S9 comparisons/uncertainty and conditional/fairness remain NOT RUN']})
  for r in status['Units']:
   if r['Status']!='COMPLETE_NEW':continue
   uid=r['Unit_ID'];receipt=json.loads(read(r['Completion']));fit=json.loads(read(receipt['Fitting_Receipt']))
   for name,p in [('Search_Comparison.csv',fit['Search']),('Selected_Candidate.json',fit['Selection']),('Evaluation_Metrics.csv',receipt['Metrics']),('Warnings_Iterations.csv',receipt['Warnings']),('Verification_Report.csv',receipt['Verification_Report']),('Calibration_Parameters.json',receipt['Calibration_Parameters'])]:copy('units/'+uid+'/'+name,p)
   for c in receipt['Checks']:copy('units/'+uid+'/checks/'+c['Check_ID']+'.json',{'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']})
  report=savecsv(payload/'Supplementary_Nonlinear_S8_Verification_Report_Prep.csv',checks);inventory=[]
  for role,root in [('source_fitting',self.fitting),('predictions',self.predictions),('evaluation',self.evaluation),('verification',self.verification)]:
   for p in sorted(root.rglob('*')):
    if not p.is_file() or p.suffix.lower()=='.zip' or (role=='verification' and any(q in ['reviews','archives','deliveries','launches'] for q in p.relative_to(root).parts)):continue
    q=pin(p);inventory.append({'Role':role,**q,'Review_Treatment':'EXACT_REFERENCE; employee-level/model/checkpoint records remain on Drive'})
    if len(inventory)%200==0:print('S8 inventory files verified:',len(inventory),flush=True)
  for role,p in self.refs.items():inventory.append({'Role':role,**p,'Review_Treatment':'BOUND_REFERENCE_ONLY'})
  inv=savecsv(payload/'S8_Artifact_Inventory.csv',inventory)
  previous=rows(read(self.s7['Progress_Successor']));need(len([r for r in previous if r['Phase']=='S8'])==1,'Progress register lacks unique S8 row');pending=[]
  for r in previous:
   z=dict(r)
   if z['Phase']=='S8':z['Status']='EXECUTION_COMPLETE_DELIVERY_PENDING' if not blockers else 'IN_PROGRESS';z['Evidence']=json.dumps({'Report':report,'Inventory':inv,'Status':status['Counts']})
   pending.append(z)
  savecsv(payload/'S8_Progress_Pending_Delivery.csv',pending)
  hashrows=[{'Member_Path':p.relative_to(payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.rglob('*')) if p.is_file()];hashpin=save(payload/'S8_Payload_SHA256.json',{'Members':hashrows,'Excluded':'This hash list, archives and external post-packaging records'});archive=self.verification/'archives'/('S8_'+self.session+'_Review.zip');archive.parent.mkdir(exist_ok=True)
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
   for p in sorted(payload.rglob('*')):
    if p.is_file():need(not p.is_symlink(),'Symlink in payload');z.write(p,p.relative_to(payload).as_posix())
  with zipfile.ZipFile(archive) as z:
   expected={r['Member_Path'] for r in hashrows}|{'S8_Payload_SHA256.json'};need(len(z.namelist())==len(expected) and set(z.namelist())==expected and z.testzip() is None,'Archive member/CRC/duplicate mismatch')
   for r in hashrows:need(sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==r['Bytes'],'Archive payload hash mismatch')
  ar=pin(archive);out=self.verification/'deliveries'/self.session;pack=save(out/'S8_PACKAGES.json',{'Check_ID':'S8_PACKAGES','Status':'PASS','Archive':ar,'Members':len(expected),'Employee_Level_Records_Models_Checkpoints_In_Review':False});checks.append({'Check_ID':'S8_PACKAGES','Status':'PASS','Evidence_Path':pack['Path'],'Evidence_SHA256':pack['SHA256'],'Failure_Reason':''});complete=not blockers and all(c['Status']=='PASS' for c in checks);finalreport=savecsv(out/'Supplementary_Nonlinear_S8_Verification_Report.csv',checks);progress=[]
  for r in previous:
   z=dict(r)
   if z['Phase']=='S8':z['Status']='COMPLETE' if complete else 'IN_PROGRESS';z['Evidence']=json.dumps({'Report':finalreport,'Archive':ar,'Inventory':inv})
   progress.append(z)
  pg=savecsv(self.root/'01_governance'/self.id/'progress'/self.session/'Supplementary_Nonlinear_Phase_Progress_Register_S8.csv',progress);receipt=save(out/'Supplementary_Nonlinear_S8_Completion_Receipt.json',{'Run_ID':self.id,'S8_Complete':complete,'Mandatory_Checks':checks,'Counts':status['Counts'],'By_Procedure':status['By_Procedure'],'Blockers':blockers,'Base_Binding':self.basebinding,'Review_ZIP':ar,'Artifact_Inventory':inv,'Payload_Hash_List':hashpin,'Final_Verification_Report':finalreport,'Progress_Successor':pg,'Preparation':pin(release),'S7_Reuse':prep['Reuse_Crosswalk'],'S9':'NOT RUN','Conditional_Fairness_Analyses':'NOT RUN','Post_Packaging_Records':'This receipt, final verification, final progress and packaging check are outside the hashed payload; archive hash is external to itself'});delivery=save(out/'S8_External_Delivery_Receipt.json',{'Run_ID':self.id,'S8_Complete':complete,'Completion_Receipt':receipt,'Review_ZIP':ar,'Archive_Readback':'PASS','S9':'NOT RUN'});save(self.verification/'status_snapshots'/self.session/'S8_Packaging_Result.json',{'S8_Complete':complete,'Delivery':delivery,'Completion':receipt});print('S8 COMPLETE:',complete,'S9: NOT RUN',json.dumps({'Completion':receipt,'Delivery':delivery,'Archive':ar}),flush=True)
  for c in checks:print(c['Check_ID'],c['Status'],c.get('Failure_Reason',''),flush=True)
  for b in blockers:print('REMAINING:',b,flush=True)
  self.last_delivery={'S8_Complete':complete,'Completion':receipt,'Delivery':delivery,'Review_ZIP':ar,'Final_Verification_Report':finalreport,'Inventory':inv,'Progress':pg,'Counts':status['Counts'],'Blockers':blockers};return True

# New checkpoint namespace; numerical fitting still delegates unchanged to released S4.
_ReleasedFitGraph=FitGraph
class FitGraph(_ReleasedFitGraph):
 def identity(self,role,details):return {**super().identity(role,details),'Boundary':'S8_'+self.mode}
