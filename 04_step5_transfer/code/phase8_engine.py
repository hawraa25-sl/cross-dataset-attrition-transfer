"""Phase8 evaluation of locked Phase7 results only. No model/pipeline imports."""
from phase8_common import *
import sys,base64,types,importlib.metadata as md,platform,copy,traceback,zipfile,gzip
from collections import defaultdict
from phase8_metrics import metrics,compare,classification,PROB,CLASS,ALL,direction
from phase8_uncertainty import EvaluationUncertainty,filehash

CHECKS={'P8_AUTHORITY':'Frozen v5/registers, released relocation/Phase5 implementation and completed exact Phase7 run',
'P8_PREDICTIONS':'All64 scope identities, employee targets/counts, memberships, thresholds and paired coverage',
'P8_METRIC_READBACK':'Independent numerical reconstruction agrees with saved Phase7 and frozen metric functions',
'P8_MATCHED_DEGRADATION':'Within-refit matching and exactly15 external-minus-heldout component differences',
'P8_BASELINES':'Source-training-only constant baselines; B01–B04 explicitly pending without new predictive fits',
'P8_UNCERTAINTY_ADAPTER':'Released employee resampling, pairing, aggregation and validity synthetic checks',
'P8_UNCERTAINTY':'Exactly2000 shared planned draws, recorded valid/invalid components and conditional intervals',
'P8_FIGURES_TABLES':'Saved figures/tables use verified data, frozen bins and separate evaluation scopes',
'P8_PRESERVATION':'Original artifacts/predictions/models retain recorded hashes; no fitting or threshold changes',
'P8_OUTPUT_READBACK':'Observed table/interval/figure readback and finalized artifact identities'}

class Phase8:
 def __init__(self,project,spec,modules,resume='',fixture=False,path_map=None):
  self.root=Path(project);self.spec=spec;self.fixture=fixture;self.path_map=path_map or {};self.rows={};self.inputs={};self.public=set();self.private=set();self.crosswalk=[];self.scopes=[];self.frames_data={};self.finished=False;self.rng_settings={'Seed':542,'Draws':2000,'Minimum_Valid':1900}
  self.identity_spec=digest(spec);self.modules=modules
  for name,b in modules.items():need(hb(b)==spec['Modules'][name]['SHA256'],'Evaluation module identity conflict '+name)
  if resume:
   self.out=Path(resume);need(self.out.resolve().is_relative_to((self.root/'14_step5_verification').resolve()),'Resume must name the exact Phase8 run folder');started=json.loads((self.out/'Run_Started.json').read_bytes());need(started['Specification_SHA256']==self.identity_spec,'Incompatible evaluation resume; old run preserved');self.id=started['Run_ID'];self.paths={k:Path(v) for k,v in started['Folders'].items()}
  else:
   self.id='P8_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];folders={'strict':'06_primary_transfer_results','expanded':'07_expanded_transfer_results','calibration':'10_calibration_and_thresholds','verification':'14_step5_verification','reporting':'15_paper_update','governance':'02_transfer_governance'};self.paths={k:self.root/v/self.id for k,v in folders.items()}
   for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
   self.out=self.paths['verification'];atomic(self.out/'Run_Started.json',jb({'Run_ID':self.id,'Specification_SHA256':self.identity_spec,'Folders':self.paths,'Phase7_Run':spec['P7_Run'],'Fixture_Only':fixture,'Predictive_Fitting':False}))
  for name,b in modules.items():self.save('code/'+name+'.py',b)
  self.save('code/Phase8_Specification.json',jb(spec));self.save('code/User_Phase8_Request.txt',base64.b64decode(spec['Request_Base64']));self.flush();print('Phase8 run:',self.out,'\nNo predictive fitting, preprocessing fit, recalibration, C selection or threshold optimization.',flush=True)
 def physical(self,p):
  p=str(p)
  if self.fixture:return Path(self.path_map.get(p,p))
  if hasattr(self,'relocation'):
   old,new=self.relocation
   if p==old or p.startswith(old+'/'):p=new+p[len(old):]
  return Path(p)
 def bound(self,p,h,role):
  target=self.physical(p);need(target.is_file(),'Missing exact '+role+': '+str(target)+' recorded='+p+' SHA256='+h)
  key=str(target)
  if key in self.inputs:need(self.inputs[key]['Recorded_SHA256']==h,'Conflicting recorded hashes for '+p)
  else:
   observed=filehash(target);need(observed==h,'Hash mismatch '+role+' at '+str(target)+' expected='+h+' observed='+observed);self.inputs[key]={'Role':role,'Recorded_Path':p,'Resolved_Path':key,'Recorded_SHA256':h,'Observed_SHA256':observed,'Bytes':target.stat().st_size}
  return target.read_bytes()
 def control(self,key):p=self.spec['Controls'][key];return self.bound(p['Path'],p['SHA256'],key)
 def invbytes(self,p):
  need(p in self.inv,'Required path absent from recorded Phase7 inventory: '+p);return self.bound(p,self.inv[p]['SHA256'],'P7_ARTIFACT')
 def save(self,relative,b,folder='verification',private=False):
  p=immutable(self.paths[folder]/relative,b);(self.private if private else self.public).add(str(p));return p
 def save_table(self,name,df,folder='verification',logical=None):
  p=self.save(name,df.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),folder)
  # Crosswalks do not hash themselves; repeated stages retain one logical entry.
  if name!='Phase8_Artifact_Name_Crosswalk.csv' and not any(r['Actual_Path']==str(p) for r in self.crosswalk):self.crosswalk.append({'Logical_Artifact':logical or name,'Actual_Path':str(p),'SHA256':filehash(p),'Phase':'8','Role':'Observed evaluation of saved results'})
  return p
 def module(self,name,b):
  p=self.save('code/'+name+'.py',b);m=types.ModuleType(name+'_'+hb(b)[:12]);exec(compile(b,str(p),'exec'),m.__dict__);return m
 def stage(self,key,fn,depends=()):
  bad=[k for k in depends if self.rows.get(k,{}).get('Status')!='PASS']
  try:need(not bad,'Required checks not PASS: '+','.join(bad));r={'Check_ID':key,'Status':'PASS','Observed':fn() or {},'At':utc()}
  except Exception as e:r={'Check_ID':key,'Status':'BLOCKED' if bad else 'FAIL','Observed':{'Failure_Reason':str(e),'Traceback':traceback.format_exc()},'At':utc()}
  p=self.out/'checks'/(key+'.json');atomic(p,jb(r));r['Evidence']=ref(p);self.rows[key]=r;self.public.add(str(p));self.flush();print(key,r['Status'],r['Observed'].get('Failure_Reason',''),flush=True);return r
 def flush(self):
  rs=[]
  for k,title in CHECKS.items():
   r=self.rows.get(k,{});e=r.get('Evidence',{});rs.append({'Check_ID':k,'Domain':'PHASE8_EVALUATION','Check':title,'Expected':'Observed required evidence; no prefilled PASS','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'})),'Status':r.get('Status','NOT_RUN'),'Evidence_File':e.get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_SHA256':e.get('SHA256','')})
  for k in ['PHASE9_COMPENSATION','TARGET_SENSITIVITIES','FAIRNESS_ABLATIONS','FIXED_C_LR_REFERENCES','FINAL_VERIFICATION']:rs.append({'Check_ID':k,'Domain':'LATER_SEPARATE','Check':k,'Expected':'Later registered execution','Observed':'Not launched by Phase8','Status':'NOT_RUN','Evidence_File':'','Comments':'Not a Phase8 failure','Evidence_SHA256':''})
  atomic(self.out/'Step5_Verification_Report.csv',csvbytes(rs))
 def authority(self):
  activation=json.loads(self.control('RELOCATION_ACTIVATION'));need(activation['Status']=='VERIFIED_RELOCATION' and activation['Scientific_Methods_Changed'] is False,'Relocation not released')
  relocation=json.loads(self.bound(activation['Relocation_Record']['Path'],activation['Relocation_Record']['SHA256'],'RELOCATION_RECORD'));cfg=json.loads(self.bound(activation['Active_Config_Path'],activation['Active_Config_SHA256'],'RELOCATION_CONFIG'));report=readcsv(self.bound(activation['Verification_Report']['Path'],activation['Verification_Report']['SHA256'],'RELOCATION_REPORT'));need(report and all(r['Status']=='PASS' for r in report),'Relocation verification incomplete')
  need(cfg['Old_Root']==activation['Old_Root'] and cfg['New_Root']==activation['New_Root'] and relocation['Old_Path']==cfg['Old_Root'] and relocation['New_Path']==cfg['New_Root'],'Relocation record conflict');self.relocation=(cfg['Old_Root'],cfg['New_Root'])
  if not self.fixture:need(not Path(cfg['Old_Root']).exists() and Path(cfg['New_Root']).is_dir(),'Physical folder state conflicts with released relocation; no proposed rename assumed')
  self.save('Verified_Relocation_Binding.json',jb({'Activation':self.spec['Controls']['RELOCATION_ACTIVATION'],'Old':cfg['Old_Root'],'New':cfg['New_Root'],'Current_Physical_State_Checked':True}))
  p7spec=json.loads(self.control('P7_SPEC'));self.prior=p7spec['Controls'];self.p7spec=p7spec
  for role in ['FROZEN_PLAN','FREEZE_RECEIPT','FREEZE_COMMIT','EXPERIMENT_REGISTER','TARGET_REGISTER','SEED_REGISTER','INPUT_MANIFEST']:
   p=self.prior[role];b=self.bound(p['Path'],p['SHA256'],role)
   if role=='FROZEN_PLAN':need(hb(b)==self.spec['Plan_SHA256']==p7spec['Plan_SHA256'],'Frozen v5 plan conflict')
   elif role=='FREEZE_RECEIPT':need(json.loads(b)['Selected_Plan_SHA256']==self.spec['Plan_SHA256'],'Freeze receipt plan conflict')
   elif role=='EXPERIMENT_REGISTER':self.experiments=readcsv(b)
   elif role=='TARGET_REGISTER':self.targets={r['Cohort']:r for r in readcsv(b)}
  self.p5_binding=json.loads(self.control('P5_BINDING'));need(self.p5_binding['Status']=='VERIFIED_PHASE5_IMPLEMENTATION' and {k:self.p5_binding[k] for k in ['Draws','Minimum_Valid','Frozen_Seed']}=={'Draws':2000,'Minimum_Valid':1900,'Frozen_Seed':542},'Released uncertainty settings conflict')
  pin=self.p5_binding['Uncertainty_Code'];uncertainty=self.bound(pin['Path'],pin['SHA256'],'RELEASED_UNCERTAINTY_CODE');need(pin['SHA256']==self.spec['Uncertainty_SHA256'],'Uncertainty version conflict');self.u=self.module('Released_Phase5_Uncertainty',uncertainty)
  p5r=readcsv(self.control('P5_REPORT'));need(len(p5r)==10 and all(r['Status']=='PASS' for r in p5r),'Phase5 report not complete')
  env=json.loads(self.control('P7_ENV'));packages={k:md.version(k) for k in ['numpy','pandas','scipy','scikit-learn']};drift={k:{'Expected':env['Packages'][k],'Observed':v} for k,v in packages.items() if env['Packages'][k]!=v};self.save('Actual_Phase8_Environment.json',jb({'Python':sys.version,'Platform':platform.platform(),'Packages':packages,'Recorded_Phase7_Environment':self.spec['Controls']['P7_ENV'],'Drift':drift,'Fixture_Only_Exemption':self.fixture}));need(self.fixture or not drift,'Pinned numerical package conflict; no silent method/software substitution: '+str(drift))
  summary=json.loads(self.control('P7_SUMMARY'));need(summary['Run_ID']==self.spec['P7_Run'] and summary['Phase7_Complete'] and summary['Completed_Outer']==60 and all(summary['Full_Source_Completion'].values()),'Phase7 completion conflict');self.p7summary=summary
  p7r=readcsv(self.control('P7_REPORT'));need(len([r for r in p7r if r['Domain']=='PHASE7_MAIN_TRANSFER' and r['Status']=='PASS'])==12,'Phase7 mandatory checks incomplete')
  package=json.loads(self.control('P7_REVIEW_RECHECK'));need(package['Review_Packaging_Status']=='VERIFIED_EXISTING_ARTIFACTS' and package['Missing_Or_Changed_Files']==0 and all(v=='PASS' for v in package['Current_Packaging_Required_Checks'].values()),'Existing Phase7 artifact review has gaps')
  self.inventory=readcsv(self.control('P7_INVENTORY'));self.inv={r['Exact_Path']:r for r in self.inventory};need(len(self.inv)==len(self.inventory),'Duplicate inventory paths');self.scopes=readcsv(self.control('P7_MATRIX'));need(len(self.scopes)==64 and len({s['Fit_Unit_ID'] for s in self.scopes})==64,'Required scope matrix differs')
  outer=[s for s in self.scopes if s['Fit_Scope']=='OUTER_SOURCE_REFIT'];need(Counter(s['Procedure_ID'] for s in outer)==Counter({p:15 for p in ['P01','P02','P03','P04']}),'Expected exactly15 outer scopes per procedure');need({s['Fit_Unit_ID'] for s in self.scopes if s['Fit_Scope']=='FULL_SOURCE'}=={'P01','P02','P03','P04'},'Separate full-source roles missing')
  codepin=self.spec['Controls']['P7_METRICS'];frozen=self.bound(codepin['Path'],codepin['SHA256'],'P7_FROZEN_METRICS');need(codepin['SHA256']==p7spec['Metrics_SHA256'],'Saved metric implementation identity conflict');self.frozen_metrics=self.module('Phase7_Frozen_Metrics',frozen)
  self.members={};p=self.p5_binding['Memberships'];raw=self.bound(p['Path'],p['SHA256'],'EXACT_D0_MEMBERSHIPS')
  for line in gzip.decompress(raw).decode().splitlines():r=json.loads(line);self.members.setdefault(r['Membership_Group'],[]).append(r)
  self.prior_progress=self.control('P7_PROGRESS');progress=readcsv(self.prior_progress);need(len(progress)==13 and all(progress[i]['Status'].startswith('COMPLETE') for i in range(7)),'Prior phase progress not complete through7')
  self.save('Phase8_Evaluation_Configuration.json',jb({'Plan':self.prior['FROZEN_PLAN'],'P7_Run':self.spec['P7_Run'],'Procedures':['P01','P02','P03','P04'],'Probability_Streams':['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR'],'Uncertainty':self.p5_binding,'Reliability':'5 equal-frequency quantile bins; ties merged; frozen Phase7 function','Intervals_For':'Full-source external;15-refit external/source means;matched degradation;Strict/Expanded and calibrated/raw comparisons; metric-specific validity','Baseline_Intervals':'Constant baselines are descriptive point comparisons; no unregistered baseline inference added','No_Predictive_Fits':True,'No_Threshold_Or_Calibrator_Changes':True}))
  return {'Plan_SHA256':self.spec['Plan_SHA256'],'Phase7_Run':self.spec['P7_Run'],'Scopes':64,'Relocation':'Verified released record and physical state; old recorded paths preserved','Released_Uncertainty_Code_SHA256':pin['SHA256'],'Numerical_Environment_Drift':drift}
 def alias(self,s):return 'FULL_SOURCE' if s['Fit_Scope']=='FULL_SOURCE' else 'r'+str(s['Source_Repetition'])+'_f'+str(s['Source_Outer_Fold'])
 def predictions(self):
  # Fresh integrity of every recorded Phase7 artifact; progress remains explicit.
  for n,r in enumerate(self.inventory,1):
   self.invbytes(r['Exact_Path'])
   if n%100==0 or n==len(self.inventory):print('Bound existing Phase7 artifact hashes',n,'/',len(self.inventory),flush=True)
  self.receipts={};cohortlabels={};self.fit_members={};coverage=defaultdict(Counter);schema=['Run_ID','Procedure_ID','Fit_Unit_ID','Fit_Scope','Direction','Source_Target_Version','External_Target_Version','Configuration','Compensation_Representation','Fairness_Branch','Source_Repetition','Source_Outer_Fold','Uncalibrated_Probability','Calibrated_Probability','Selected_Source_Threshold','Predicted_Class','Selected_Candidate_ID','Selected_C'];counts=Counter()
  for s in self.scopes:
   fit=s['Fit_Unit_ID'];receiptpath=self.spec['Project']+'/14_step5_verification/'+self.spec['P7_Run']+'/scopes/'+fit+'.json';r=json.loads(self.invbytes(receiptpath));need(r['Status']=='VERIFIED_COMPLETE' and r['Technical_Checks'] and all(r['Technical_Checks'].values()),'Incomplete scope '+fit);need(all(str(r['Scope'][k])==v for k,v in s.items()),'Scope/matrix identity differs '+fit);self.receipts[fit]=r
   records=self.members[s['Membership_Group']];inner=next(a for a in records if a['Layer']=='INNER');train=inner['Parent_IDs'];held=inner['Source_Held_Out_IDs'];need(not set(train)&set(held) and len(train)==int(s['Train_N']) and len(held)==int(s['Heldout_N']),'Membership containment/counts differ '+fit);self.fit_members[fit]={'Train':train,'Heldout':held}
   if r.get('Lock'):
    lock=json.loads(self.invbytes(r['Lock']['Path']));need(lock['Procedure']==r['Procedure'] and lock['External_Master']==r['External_Master'],'Procedure/prediction lock differs')
   for key,evaluation,idcol,expected in [('External_Evaluation','EXTERNAL','External_Row_ID',r['External_Eligible_N']),('Source_Heldout','SOURCE_OUTER_HELD_OUT','Source_Row_ID',r['Source_Heldout_N'])]:
    if not expected:need(r.get(key) is None,'Unexpected heldout artifact');continue
    pin=r[key];need(self.inv[pin['Path']]['SHA256']==pin['SHA256'],'Receipt/inventory prediction hash conflict');f=pd.read_csv(io.BytesIO(self.invbytes(pin['Path'])),dtype={idcol:str},float_precision='round_trip');need(set(schema+[idcol,'Observed_Target'])<=set(f.columns),'Missing provenance columns '+fit);need(len(f)==expected and f[idcol].is_unique,'Prediction identity/counts differ '+fit)
    need(f.Run_ID.eq(self.spec['P7_Run']).all() and f.Procedure_ID.eq(s['Procedure_ID']).all() and f.Fit_Unit_ID.eq(fit).all() and f.Fit_Scope.eq(s['Fit_Scope']).all() and f.Configuration.eq(s['Configuration']).all() and f.Direction.eq(s['Direction']).all() and f.Compensation_Representation.eq('source_rank').all() and f.Fairness_Branch.eq('AWARE').all(),'Prediction procedure provenance differs '+fit)
    need(f.Source_Repetition.astype(str).eq(s['Source_Repetition']).all() and f.Source_Outer_Fold.astype(str).eq(s['Source_Outer_Fold']).all(),'Repetition/fold/scope fields differ '+fit)
    for column,cohort in [('Source_Target_Version',s['Source_Cohort']),('External_Target_Version',s['External_Cohort'])]:need(f[column].eq(cohort+'::'+self.targets[cohort]['Target']+'::'+self.prior['TARGET_REGISTER']['SHA256']).all(),'Target provenance version differs '+fit+' '+column)
    need(set(f.Observed_Target)<=set([0,1]) and np.isfinite(f[['Uncalibrated_Probability','Calibrated_Probability']]).all().all() and f[['Uncalibrated_Probability','Calibrated_Probability']].ge(0).all().all() and f[['Uncalibrated_Probability','Calibrated_Probability']].le(1).all().all(),'Invalid outcomes/probabilities')
    need(f.Selected_Source_Threshold.eq(r['Source_Threshold']).all() and f.Selected_C.eq(r['Selected_C']).all() and f.Selected_Candidate_ID.eq(r['Selected_Candidate_ID']).all(),'Source-selected values changed');need(np.array_equal(f.Predicted_Class.to_numpy(int),(f.Calibrated_Probability>=r['Source_Threshold']).to_numpy(int)),'Source threshold/class transfer differs')
    f=f.set_index(idcol);self.frames_data[(fit,evaluation)]=f
    domain=s['External_Domain'] if evaluation=='EXTERNAL' else s['Source_Domain'];target=s['External_Cohort'] if evaluation=='EXTERNAL' else s['Source_Cohort'];t=self.targets[target];version=target+'::'+t['Target']+'::'+self.prior['TARGET_REGISTER']['SHA256'];need(f['Evaluation_Target_Version'].eq(version).all(),'Target version differs')
    labels=dict(zip(f.index,f.Observed_Target.astype(int)))
    if domain not in cohortlabels:cohortlabels[domain]={}
    for i,y in labels.items():need(i not in cohortlabels[domain] or cohortlabels[domain][i]==y,'Employee outcomes differ across scopes');cohortlabels[domain][i]=y
    if evaluation=='EXTERNAL':
     need(len(f)==int(t['Eligible_N']) and int(f.Observed_Target.sum())==int(t['Positive_N']),'External eligibility target counts differ')
     need(digest(sorted(f.index.tolist()))==t['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(y)) for i,y in labels.items()))==t['Target_ID_Label_SHA256'],'External target/ID identities differ')
     counts['Full_Source_External_Eligible' if s['Fit_Scope']=='FULL_SOURCE' else 'Outer_External_Eligible']+=len(f)
    else:
     need(set(f.index)==set(held),'Heldout IDs differ from exact membership');counts['Outer_Source_Heldout']+=len(f)
     for i in f.index:coverage[(s['Procedure_ID'],s['Source_Repetition'])][i]+=1
   master=pd.read_csv(io.BytesIO(self.invbytes(r['External_Master']['Path'])),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');ev=self.frames_data[(fit,'EXTERNAL')];need(master.index.is_unique and len(master)==r['External_Master_N'] and set(ev.index)<=set(master.index),'Master-to-eligible identity mismatch')
   for col in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Source_Threshold','Predicted_Class']:need(np.array_equal(master.loc[ev.index,col].to_numpy(),ev[col].to_numpy()),'Eligible predictions changed from label-free master')
   if s['Fit_Scope']=='OUTER_SOURCE_REFIT':counts['Outer_External_Master']+=len(master)
  self.frames={d:tuple(sorted(ids)) for d,ids in cohortlabels.items()};self.labels={d:pd.Series(cohortlabels[d]).loc[list(self.frames[d])] for d in self.frames};self.target_versions={d:('IBM' if d=='IBM' else 'HR_Primary')+'::'+self.targets['IBM' if d=='IBM' else 'HR_Primary']['Target']+'::'+self.prior['TARGET_REGISTER']['SHA256'] for d in self.frames}
  need(set(self.frames)=={'IBM','HR'} and not set(self.frames['IBM'])&set(self.frames['HR']),'Employee domain frames overlap/missing')
  for s in self.scopes:
   fit=s['Fit_Unit_ID'];m=self.fit_members[fit];need(set(m['Train'])|set(m['Heldout'])==set(self.frames[s['Source_Domain']]),'Source cohort applicability differs');need(set(self.frames_data[(fit,'EXTERNAL')].index)==set(self.frames[s['External_Domain']]),'External frame differs')
  for (p,rep),c in coverage.items():need(set(c)==set(self.frames['IBM' if p in ['P01','P02'] else 'HR']) and set(c.values())=={1},'Heldout one employee per repetition violated')
  need(len(coverage)==12 and dict(counts)==self.p7summary['Prediction_Counts'],'Prediction total/repetition coverage mismatch')
  self.identity=digest({'Specification':self.identity_spec,'Input_Identities':self.inputs,'Matrix':self.scopes});self.save('Input_And_Code_Identities.json',jb({'Identity':self.identity,'Inputs':self.inputs}));self.save_table('Phase8_Experiment_And_Cohort_Summary.csv',pd.DataFrame([{**s,'Source_Eligible_N':len(self.frames[s['Source_Domain']]),'External_Eligible_N':len(self.frames[s['External_Domain']]),'External_Prevalence':float(self.labels[s['External_Domain']].mean())} for s in self.scopes]));self.prediction_counts=dict(counts)
  return {'Verified_Full_Source':4,'Verified_Outer':60,'Prediction_Counts':dict(counts),'Threshold_Optimization_Used_As_Validation':False,'Input_Identity':self.identity}
 def reconstruct(self):
  results=[];reliability=[];pairs=[]
  for s in self.scopes:
   fit=s['Fit_Unit_ID'];r=self.receipts[fit];saved=readcsv(self.invbytes(r['Metrics_File']['Path']))
   for evaluation in (['EXTERNAL'] if s['Fit_Scope']=='FULL_SOURCE' else ['EXTERNAL','SOURCE_OUTER_HELD_OUT']):
    f=self.frames_data[(fit,evaluation)];y=f.Observed_Target.to_numpy(int)
    for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
     p=f[col].to_numpy(float);t=r['Source_Threshold'] if stream=='CALIBRATED_PRINCIPAL' else None;m=metrics(y,p,t,self.frozen_metrics.diagnostic);reference=self.frozen_metrics.evaluate(y,p,t);compare(m,reference)
     old=[a for a in saved if a['Evaluation_Scope']==evaluation and a['Stream']==stream];need(len(old)==1,'Saved metric row missing/duplicate');compare(m,old[0]);results.append({**s,'Evaluation_Scope':evaluation,'Stream':stream,'Selected_C':r['Selected_C'],'Selected_Candidate_ID':r['Selected_Candidate_ID'],'Selected_Source_Threshold':r['Source_Threshold'],**m,'Undefined_Metric_Reasons':json.dumps(m['Undefined_Metric_Reasons']),'Metric_Source':'Independent reconstruction from saved probabilities; frozen diagnostic helper'})
     for b in self.frozen_metrics.reliability(y,p):reliability.append({'Fit_Unit_ID':fit,'Procedure_ID':s['Procedure_ID'],'Configuration':s['Configuration'],'Fit_Scope':s['Fit_Scope'],'Evaluation_Scope':evaluation,'Stream':stream,**b})
   if s['Fit_Scope']=='OUTER_SOURCE_REFIT':
    ex=self.frames_data[(fit,'EXTERNAL')];so=self.frames_data[(fit,'SOURCE_OUTER_HELD_OUT')]
    for col in ['Selected_C','Selected_Candidate_ID','Selected_Source_Threshold']:need(ex[col].nunique()==1 and so[col].nunique()==1 and ex[col].iloc[0]==so[col].iloc[0],'Unmatched fitted procedure '+fit)
    pairs.append({'Fit_Unit_ID':fit,'Procedure_ID':s['Procedure_ID'],'Configuration':s['Configuration'],'Source_Repetition':s['Source_Repetition'],'Source_Outer_Fold':s['Source_Outer_Fold'],'Membership_Group':s['Membership_Group'],'Source_Heldout_N':len(so),'External_N':len(ex),'Source_Prevalence':float(so.Observed_Target.mean()),'External_Prevalence':float(ex.Observed_Target.mean()),'Selected_C':r['Selected_C'],'Transferred_Threshold':r['Source_Threshold'],'Status':'SAME_SAVED_FITTED_PROCEDURE'})
  self.metrics_df=pd.DataFrame(results);self.reliability_df=pd.DataFrame(reliability);self.match_df=pd.DataFrame(pairs);self.save_table('Phase8_All_Scope_Metrics.csv',self.metrics_df);self.save_table('Phase8_Matched_Refit_Identity_Check.csv',self.match_df);self.save_table('Step5_External_Calibration_Results.csv',self.metrics_df[self.metrics_df.Evaluation_Scope.eq('EXTERNAL')][[c for c in self.metrics_df.columns if c not in ['TP','FP','TN','FN','MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate']]],'calibration');self.save_table('Phase8_Reliability_Bins.csv',self.reliability_df,'calibration')
  for config,folder,name in [('Strict','strict','Step5_Primary_Transfer_Results.csv'),('Expanded','expanded','Step5_Expanded_Transfer_Results.csv')]:self.save_table(name,self.metrics_df[self.metrics_df.Configuration.eq(config)],folder)
  self.save_table('Phase8_Full_Source_External_Results.csv',self.metrics_df[self.metrics_df.Fit_Scope.eq('FULL_SOURCE')]);self.save_table('Phase8_Individual_Outer_Results.csv',self.metrics_df[self.metrics_df.Fit_Scope.eq('OUTER_SOURCE_REFIT')]);conf=self.metrics_df[self.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].copy();self.save_table('Step5_External_Confusion_Matrices.csv',conf[conf.Evaluation_Scope.eq('EXTERNAL')][['Procedure_ID','Fit_Unit_ID','Fit_Scope','Configuration','Source_Repetition','Source_Outer_Fold','N','Positive_N','TP','FP','TN','FN','Selected_Source_Threshold','Selection_Rate','Constant_Classification','Zero_Positive_Predictions']],'calibration');self.save_table('Phase8_Source_Threshold_And_Selection_Rates.csv',conf[['Procedure_ID','Fit_Unit_ID','Fit_Scope','Configuration','Evaluation_Scope','Source_Repetition','Source_Outer_Fold','N','Selected_Source_Threshold','Selection_Rate','Constant_Classification']],'calibration')
  desc=[]
  for key,g in self.metrics_df[self.metrics_df.Fit_Scope.eq('OUTER_SOURCE_REFIT')].groupby(['Procedure_ID','Configuration','Evaluation_Scope','Stream'],sort=True):
   need(len(g)==15 and g.Fit_Unit_ID.nunique()==15,'Descriptive denominator not15')
   for metric in PROB+(CLASS if key[3]=='CALIBRATED_PRINCIPAL' else []):
    values=pd.to_numeric(g[metric],errors='coerce');defined=int(values.notna().sum());v=self.u.refit_variation(values.to_numpy(float)) if defined==15 else {'Mean':None,'SD':None,'Minimum':None,'Maximum':None}
    desc.append(dict(zip(['Procedure_ID','Configuration','Evaluation_Scope','Stream'],key))|{'Metric':metric,'Required_Refits':15,'Defined_Refits':defined,**v,'Undefined_Reason':'' if defined==15 else 'At least one required refit component undefined; no reduced-denominator summary','Interpretation':'Descriptive variation across overlapping fixed source refits; not independent-model confidence intervals'})
  self.desc_df=pd.DataFrame(desc);self.save_table('Phase8_15_Refit_Descriptive_Summary.csv',self.desc_df)
  # Synthetic equivalence includes ties, constants, zeros, clipping and one-class cases.
  tests=[(np.array([0,1,0,1,1,0]),np.array([0,.2,.2,.7,1,.4]),.5),(np.array([0,1,0,1]),np.array([.4]*4),np.nextafter(1.,np.inf)),(np.zeros(5,int),np.linspace(0,1,5),.5)]
  for y,p,t in tests:compare(metrics(y,p,t,self.frozen_metrics.diagnostic),self.frozen_metrics.evaluate(y,p,t))
  return {'Saved_And_Independent_Metric_Rows':len(results),'Frozen_Metric_Function_Agreement':True,'Reliability_Rows':len(reliability),'Synthetic_Equivalence_Cases':len(tests),'Raw_Class_Threshold_Introduced':False}
 def degradation(self):
  rows=[]
  for s in self.scopes:
   if s['Fit_Scope']!='OUTER_SOURCE_REFIT':continue
   fit=s['Fit_Unit_ID'];g=self.metrics_df[self.metrics_df.Fit_Unit_ID.eq(fit)]
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    e=g[g.Stream.eq(stream)&g.Evaluation_Scope.eq('EXTERNAL')].iloc[0];b=g[g.Stream.eq(stream)&g.Evaluation_Scope.eq('SOURCE_OUTER_HELD_OUT')].iloc[0]
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):
     a=e[metric];v=b[metric];defined=pd.notna(a) and pd.notna(v);d=float(a-v) if defined else None;relative=d/abs(v) if defined and abs(v)>1e-12 else None
     rows.append({**s,'Stream':stream,'Metric':metric,'External_Metric':a if pd.notna(a) else None,'Source_Heldout_Metric':v if pd.notna(v) else None,'External_Prevalence':e.Prevalence,'Source_Heldout_Prevalence':b.Prevalence,'Delta_External_Minus_Source':d,'Relative_Difference':relative,'Relative_Undefined_Reason':'' if relative is not None else 'Undefined component or abs(source metric)<=1e-12','Undefined_Reason':'' if defined else 'Required external or source metric undefined','Metric_Direction':direction(metric)})
  self.degrade_df=pd.DataFrame(rows);self.save_table('Phase8_Individual_Matched_Degradation.csv',self.degrade_df)
  summary=[]
  for key,g in self.degrade_df.groupby(['Procedure_ID','Configuration','Stream','Metric'],sort=True):
   need(len(g)==15 and g.Fit_Unit_ID.nunique()==15,'Matched degradation denominator not15');v=pd.to_numeric(g.Delta_External_Minus_Source,errors='coerce');ok=v.notna().all();summary.append(dict(zip(['Procedure_ID','Configuration','Stream','Metric'],key))|{'Required_Refits':15,'Defined_Refits':int(v.notna().sum()),'Delta_Point_Estimate':float(v.mean()) if ok else None,'SD_Across_Overlapping_Refit_Differences':float(v.std(ddof=1)) if ok else None,'Minimum':float(v.min()) if ok else None,'Maximum':float(v.max()) if ok else None,'Undefined_Reason':'' if ok else 'At least one matched refit difference undefined; no partial denominator','Interpretation':direction(key[3]),'Population_Caveat':'IBM/HR prevalence, cohort composition and target definitions differ; AP differences are not pure model deterioration'})
   summary[-1].update(External_Prevalence=float(g.External_Prevalence.iloc[0]),Mean_Source_Heldout_Prevalence=float(g.Source_Heldout_Prevalence.mean()),Source_Cohort_Prevalence=float(self.labels['IBM' if key[0] in ['P01','P02'] else 'HR'].mean()))
  self.degrade_summary=pd.DataFrame(summary);self.save_table('Phase8_Matched_Degradation_Point_Summary.csv',self.degrade_summary)
  # Strict/Expanded pairing is within direction, fixed outer membership/seed/target.
  for a,b in [('P01','P02'),('P03','P04')]:
   aa={self.alias(s):s for s in self.scopes if s['Procedure_ID']==a};bb={self.alias(s):s for s in self.scopes if s['Procedure_ID']==b};need(set(aa)==set(bb),'Strict/Expanded scope aliases differ')
   for alias in aa:
    sa,sb=aa[alias],bb[alias];need(self.fit_members[sa['Fit_Unit_ID']]==self.fit_members[sb['Fit_Unit_ID']] and sa['Outer_Seed']==sb['Outer_Seed'],'Unmatched source partitions for Strict/Expanded')
  return {'Matched_Refits':60,'Component_Differences':len(rows),'Aggregate':'Arithmetic mean of exactly15 within-refit differences','Full_Source_Matched_Internal_Comparator':'NONE; not fabricated from apparent training/Step4 scores'}
 def baselines(self):
  rows=[];contrasts=[];status=[];ties=[]
  for s in self.scopes:
   fit=s['Fit_Unit_ID'];ids=self.fit_members[fit]['Train'];y=self.labels[s['Source_Domain']].loc[ids].to_numpy(int);n=len(y);positive=int(y.sum());negative=n-positive;prob=positive/n;majority=1 if positive>negative else 0 if negative>positive else None
   if majority is None:ties.append({'Fit_Unit_ID':fit,'Source_Positive_N':positive,'Source_Negative_N':negative,'Issue':'Source-majority tie; no governing tie rule found. No invented class.'})
   for evaluation in (['EXTERNAL'] if s['Fit_Scope']=='FULL_SOURCE' else ['EXTERNAL','SOURCE_OUTER_HELD_OUT']):
    f=self.frames_data[(fit,evaluation)];target=f.Observed_Target.to_numpy(int);meta={**s,'Evaluation_Scope':evaluation,'Source_Training_N':n,'Source_Training_Positive_N':positive,'Source_Training_Prevalence':prob,'Source_Training_ID_SHA256':digest(ids),'Baseline_Information':'This exact registered source-training label partition only; evaluation labels are scoring-only'}
    if majority is not None:
     v=classification(target,np.full(len(target),bool(majority)));rows.append({**meta,'Baseline':'SOURCE_MAJORITY_CLASSIFIER','Constant_Class':majority,'Constant_Probability':None,'Classification_Threshold':'NOT_APPLICABLE_CONSTANT_CLASS',**v})
    v=metrics(target,np.full(len(target),prob),None,self.frozen_metrics.diagnostic);rows.append({**meta,'Baseline':'SOURCE_PREVALENCE_PROBABILITY','Constant_Class':None,'Constant_Probability':prob,'Classification_Threshold':'NONE_NO_CLASSIFICATION_INVENTED',**{k:v[k] for k in ['N','Positive_N','Negative_N','Prevalence']+PROB},'Calibration_Diagnostic_Reason':v['Calibration_Diagnostic_Reason']})
    if evaluation=='EXTERNAL':rows.append({**meta,'Baseline':'EXTERNAL_PREVALENCE_AP_REFERENCE','N':len(target),'Prevalence':float(target.mean()),'AP':float(target.mean()),'Baseline_Information':'Descriptive evaluation-only prevalence reference; not a source-trained predictor'})
   p='B0'+s['Procedure_ID'][-1]
   if s['Fit_Scope']=='FULL_SOURCE':
    registered=[r for r in self.experiments if r['Fit_ID']==p];need(len(registered)==1 and registered[0]['C_Rule']=='FIXED_C_1','Missing frozen fixed-C reference role');candidate=self.receipts[fit]['Selected_C'];status.append({'Reference_Role':p,'Matched_Primary_Role':s['Procedure_ID'],'Status':'PENDING_REGISTERED_LATER_STAGE','Registered_C':1.,'Primary_Selected_C':candidate,'Registered_Membership_Group':registered[0]['Membership_Group'],'Evidence':'Frozen register NOT_RUN; completed Phase7 inventory contains no separately executed baseline role','Potential_Exact_Reuse':candidate==1.,'Reason':'No verified baseline predictions/state-equivalence evidence available; no fitting launched in Phase8'})
  self.baselines_df=pd.DataFrame(rows);self.lr_status=pd.DataFrame(status);self.save_table('Phase8_Source_Only_Baseline_Results.csv',self.baselines_df);self.save_table('Phase8_Fixed_C_LR_Reference_Status.csv',self.lr_status)
  for _,r in self.baselines_df.iterrows():
   if r.Baseline=='EXTERNAL_PREVALENCE_AP_REFERENCE':continue
   model=self.metrics_df[self.metrics_df.Fit_Unit_ID.eq(r.Fit_Unit_ID)&self.metrics_df.Evaluation_Scope.eq(r.Evaluation_Scope)&self.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].iloc[0]
   for metric in (CLASS if r.Baseline=='SOURCE_MAJORITY_CLASSIFIER' else PROB):
    a=model.get(metric);b=r.get(metric);contrasts.append({'Fit_Unit_ID':r.Fit_Unit_ID,'Procedure_ID':r.Procedure_ID,'Fit_Scope':r.Fit_Scope,'Evaluation_Scope':r.Evaluation_Scope,'Baseline':r.Baseline,'Metric':metric,'Primary_Value':a,'Baseline_Value':b,'Primary_Minus_Baseline':float(a-b) if pd.notna(a) and pd.notna(b) else None,'Uncertainty':'Descriptive point comparison; no new baseline fitting or unregistered inference'})
  self.baseline_comparison_df=pd.DataFrame(contrasts);self.save_table('Phase8_Baseline_Comparisons.csv',self.baseline_comparison_df);self.save('Source_Majority_Tie_Issues.json',jb(ties));need(not ties,'Unresolved source-majority tie(s); see exact fit IDs and counts')
  return {'Source_Baseline_Rows':len(rows),'Source_Training_Scopes':64,'Fixed_C_Reference_Roles':status,'Baseline_Predictive_Fits':0,'External_Prevalence_Used_For_Fitting':False}
 def uncertainty_checks(self):
  u=self.u;f={'IBM':['ib0','ib1','ib2','ib3'],'HR':['hr0','hr1','hr2','hr3']};p=u.draw_plan(f);p2=u.draw_plan(f);need(all(np.array_equal(p['Indices'][d],p2['Indices'][d]) for d in f),'Released draw plan not reproducible');need(not np.array_equal(p['Indices']['IBM'],p['Indices']['HR']),'Independent domain streams not independent')
  def panel(domain,scope,offset=0):
   refs=tuple('r'+str(i) for i in range(15));rows={fit:{i:(j%2,min(.99,.15+.2*(j%2)+offset),.4) for j,i in enumerate(f[domain])} for fit in refs};return u.SavedPanel(domain,f[domain],refs,rows,scope,domain+'target')
  a=panel('IBM','external');same=panel('IBM','external');s=panel('HR','source_heldout');m=lambda y,pr,pred:float(np.mean((y-pr)**2));draw={d:tuple(f[d][j] for j in p['Indices'][d][0]) for d in f}
  need(u.paired_difference(a,same,draw,m)['Value']==0.,'Paired employee multiplicities differ');parts=[a.metric(fit,draw['IBM'],m)[0]-s.metric(fit,draw['HR'],m)[0] for fit in a.refits];need(np.isclose(u.degradation(a,s,draw,m)['Value'],np.mean(parts)),'Within-refit degradation aggregation differs')
  bad=panel('HR','source_heldout');first=bad.refits[0];bad.rows[first]={next(iter(bad.rows[first])):next(iter(bad.rows[first].values()))};missing={'IBM':f['IBM'],'HR':('hr3',)*4};need(u.degradation(a,bad,missing,m)['Value'] is None,'Undefined refit not propagated')
  need(u.interval([0.]*1900+[None]*100,0.)['Interval_Status']=='REPORTED' and u.interval([0.]*1899+[None]*101,0.)['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS','Valid-count threshold differs');need(p['Draws']==2000 and p['Seed']==542,'Frozen counts/seed conflict')
  self.ue=EvaluationUncertainty(self)
  # Validate cached SavedPanel adapter against unchanged parent extraction.
  for panel in list(self.ue.panels.values())[:8]:
   fit=panel.refits[0];callback=self.ue.metric_callback('Brier');v,reason=panel.metric(fit,self.ue.plan['Frames'][panel.domain],callback);w,_=u.SavedPanel.metric(panel,fit,self.ue.plan['Frames'][panel.domain],m);need(reason=='' and np.isclose(v,w),'Cache adapter changes released sampling/extraction')
  for meta in self.ue.estimands:
   if meta['Kind']=='DEGRADATION':
    row=self.degrade_summary[self.degrade_summary.Procedure_ID.eq(meta['Procedure_ID'])&self.degrade_summary.Stream.eq(meta['Stream'])&self.degrade_summary.Metric.eq(meta['Metric'])].iloc[0];value=self.ue.point[meta['Estimand_ID']]['Value'];need((value is None and pd.isna(row.Delta_Point_Estimate)) or (value is not None and np.isclose(value,row.Delta_Point_Estimate)),'Degradation point/readback differs')
  return {'Released_Code_Tested':True,'Shared_Paired_Draws':True,'Independent_Domain_Draws':True,'Any_Undefined_Component_Invalidates_15_Refit_Mean':True,'Minimum_Valid1900_Boundary_Tested':True,'Adapter_Exact_Parent_Extraction_Agreement':True,'Planned_Estimands':len(self.ue.estimands)}
 def bootstrap(self):
  if not hasattr(self,'ue'):self.ue=EvaluationUncertainty(self)
  from threadpoolctl import threadpool_limits
  with threadpool_limits(1):return self.ue.run()
 def assemble_comparisons(self):
  need(hasattr(self,'intervals'),'Uncertainty summaries missing');ci=self.intervals
  self.save_table('Step5_Strict_Expanded_Comparison.csv',ci[ci.Comparison.str.startswith('Expanded minus Strict')],'expanded');self.save_table('Phase8_Raw_Versus_Calibrated_Comparison.csv',ci[ci.Stream.eq('CALIBRATED_MINUS_RAW')],'calibration')
  delta=ci[ci.Kind.eq('DEGRADATION')].copy();delta['Interpretation']=delta.Metric.map(direction);delta['Population_Caveat']='Different prevalence/cohort composition/target definitions; AP differences are not pure model deterioration'
  for config,folder in [('Strict','strict'),('Expanded','expanded')]:
   self.save_table('Step5_Transfer_Degradation_Results.csv',delta[delta.Configuration.eq(config)],folder);self.save_table('Step5_Confidence_Intervals.csv',ci[ci.Configuration.eq(config)],folder)
  self.save_table('Phase8_All_Confidence_Intervals.csv',ci)
 def figures(self):
  self.assemble_comparisons()
  import matplotlib
  matplotlib.use('Agg')
  import matplotlib.pyplot as plt
  from sklearn.metrics import precision_recall_curve,roc_curve
  plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':120})
  checks=[]
  for proc in ['P01','P02','P03','P04']:
   for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
    ss=[s for s in self.scopes if s['Procedure_ID']==proc and s['Fit_Scope']==scope];fig,axs=plt.subplots(2,3,figsize=(13,8),constrained_layout=True);data=[];external_domain=ss[0]['External_Domain'];prev=float(self.labels[external_domain].mean());n=len(self.frames[external_domain]);isfull=scope=='FULL_SOURCE'
    for s in ss:
     fit=s['Fit_Unit_ID'];f=self.frames_data[(fit,'EXTERNAL')];y=f.Observed_Target.to_numpy(int);threshold=self.receipts[fit]['Source_Threshold']
     for stream,col,color in [('CALIBRATED_PRINCIPAL','Calibrated_Probability','#1769aa'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability','#c66b20')]:
      p=f[col].to_numpy(float);precision,recall,_=precision_recall_curve(y,p);tprx,fpry=None,None
      row=self.metrics_df[self.metrics_df.Fit_Unit_ID.eq(fit)&self.metrics_df.Evaluation_Scope.eq('EXTERNAL')&self.metrics_df.Stream.eq(stream)].iloc[0]
      need(np.isclose(float(-np.sum(np.diff(recall)*precision[:-1])),row.AP,rtol=1e-9,atol=1e-12),'PR curve/AP table disagreement')
      alpha=1. if isfull else .23;label=('Calibrated (primary)' if stream=='CALIBRATED_PRINCIPAL' else 'Raw comparator') if s==ss[0] else None
      axs[0,0].step(recall,precision,where='post',color=color,alpha=alpha,label=label)
      fpr,tpr,_=roc_curve(y,p);need(np.isclose(np.trapezoid(tpr,fpr),row.ROC_AUC,rtol=1e-9,atol=1e-12),'ROC curve/AUC table disagreement');axs[0,1].plot(fpr,tpr,color=color,alpha=alpha,label=label)
      bins=self.frozen_metrics.reliability(y,p);b=pd.DataFrame(bins);axs[0,2].plot(b.Mean_Probability,b.Event_Rate,'o-',ms=3,color=color,alpha=alpha,label=label)
      if isfull:
       for q in bins:axs[0,2].annotate(str(q['N']),(q['Mean_Probability'],q['Event_Rate']),fontsize=7,xytext=(2,-12 if stream=='CALIBRATED_PRINCIPAL' else 6),textcoords='offset points')
      heights,edges=np.histogram(p,bins=np.linspace(0,1,21),density=True);axs[1,0].stairs(heights,edges,color=color,alpha=alpha,label=label)
      if stream=='CALIBRATED_PRINCIPAL':axs[1,0].axvline(threshold,color='#a52222',alpha=.95 if isfull else .2,ls='--',label='Transferred calibrated cutoff' if s==ss[0] else None)
      data.append({'Fit_Unit_ID':fit,'Evaluation_Scope':'EXTERNAL','Stream':stream,'N_Unique_Employees_Per_Fit':n,'Precision':precision.tolist(),'Recall':recall.tolist(),'FPR':fpr.tolist(),'TPR':tpr.tolist(),'Reliability_Bins':bins,'Histogram_Density':heights.tolist(),'Histogram_Edges':edges.tolist(),'Transferred_Calibrated_Threshold':threshold,'Original_Prediction_Artifact':self.receipts[fit]['External_Evaluation']})
     principal=self.metrics_df[self.metrics_df.Fit_Unit_ID.eq(fit)&self.metrics_df.Evaluation_Scope.eq('EXTERNAL')&self.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].iloc[0]
     if isfull:
      cm=np.array([[principal.TN,principal.FP],[principal.FN,principal.TP]],int);axs[1,1].imshow(cm,cmap='Blues')
      for i in range(2):
       for j in range(2):axs[1,1].text(j,i,str(cm[i,j]),ha='center',va='center',fontsize=14)
      axs[1,1].set(xticks=[0,1],yticks=[0,1],xticklabels=['Predicted 0','Predicted 1'],yticklabels=['Observed 0','Observed 1'],title='Observed confusion counts: calibrated cutoff')
      axs[1,2].axis('off');notice=('All '+str(n)+' eligible employees classified negative.\n' if principal.Zero_Positive_Predictions else '')
      axs[1,2].text(0,1,notice+'AP: '+format(principal.AP,'.4f')+'  | prevalence: '+format(prev,'.4f')+'\nROC-AUC: '+format(principal.ROC_AUC,'.4f')+'\nBrier: '+format(principal.Brier,'.4f')+' | log loss: '+format(principal.Log_Loss,'.4f')+'\nSource cutoff: '+format(threshold,'.8g')+'\nSelection rate: '+format(principal.Selection_Rate,'.4f')+'\n\nTechnical completion does not establish\npredictive usefulness or deployment readiness.\nNo external retuning/recalibration.',va='top',fontsize=10)
     else:
      k=self.alias(s);j=len([x for x in ss if self.alias(x)<=k]);axs[1,1].scatter(j,principal.AP,color='#1769aa',s=18);axs[1,2].scatter(threshold,principal.Selection_Rate,color='#1769aa',s=18)
    axs[0,0].axhline(prev,color='#555555',ls=':',label='Eligible cohort prevalence');axs[0,0].set(xlabel='Recall',ylabel='Precision',title='Precision–recall: saved probabilities',xlim=(0,1),ylim=(0,1.03));axs[0,0].legend(fontsize=7)
    axs[0,1].plot([0,1],[0,1],color='#777777',ls=':');axs[0,1].set(xlabel='False-positive rate',ylabel='True-positive rate',title='ROC: saved probabilities',xlim=(0,1),ylim=(0,1.03))
    axs[0,2].plot([0,1],[0,1],color='#777777',ls=':');axs[0,2].set(xlabel='Mean predicted probability',ylabel='Observed event proportion',title='Reliability: five quantile bins, ties merged',xlim=(0,1),ylim=(0,1.03))
    axs[1,0].set(xlabel='Predicted probability',ylabel='Density within each fitted procedure',title='Probability distribution + source cutoff',xlim=(-.02,1.03));axs[1,0].legend(fontsize=7)
    if not isfull:
     axs[1,1].axhline(prev,ls=':',color='#777777');axs[1,1].set(xlabel='Fixed outer refit (1–15)',ylabel='AP',title='Individual refit AP; no pooled employee sample')
     axs[1,2].set(xlabel='Transferred source cutoff',ylabel='External selection rate',title='15 actual threshold/selection pairs')
    title=proc+' '+ss[0]['Direction']+' '+ss[0]['Configuration']+' | '+('FULL-SOURCE EXTERNAL' if isfull else '15 OUTER SOURCE REFITS: descriptive overlays')+'\n'+str(n)+' unique eligible external employees per fit; prevalence '+format(prev,'.3f')
    fig.suptitle(title,fontsize=12);stem=proc+'_'+scope;plotdata=self.save('figure_data/'+stem+'.json',jb(data));imagebuf=io.BytesIO();fig.savefig(imagebuf,format='png',bbox_inches='tight');path=self.save(stem+'.png',imagebuf.getvalue(),'reporting');pdfbuf=io.BytesIO();fig.savefig(pdfbuf,format='pdf',bbox_inches='tight',metadata={'CreationDate':None,'ModDate':None});pdf=self.save(stem+'.pdf',pdfbuf.getvalue(),'reporting');plt.close(fig);need(path.read_bytes().startswith(b'\x89PNG') and pdf.read_bytes().startswith(b'%PDF'),'Figure file readback failed');checks.append({'Figure':str(path),'Figure_SHA256':filehash(path),'PDF':str(pdf),'PDF_SHA256':filehash(pdf),'Source_Aggregate_Data':str(plotdata),'Source_Data_SHA256':filehash(plotdata),'Procedure_ID':proc,'Fit_Scope':scope,'Fits':len(ss),'Employees_Per_Fit':n,'PR_AP_And_ROC_AUC_Agreement':True,'Reliability_Rule':'Frozen quantiles/tied-boundary merges','Repeated_Rows_Pooled':False,'Status':'OBSERVED_TABLE_FIGURE_AGREEMENT'})
  self.figure_checks=pd.DataFrame(checks);self.save_table('Phase8_Figure_Verification.csv',self.figure_checks);return {'Figures':len(checks),'PDF_And_PNG_Readback':True,'PR_AP_ROC_AUC_Table_Agreement':True,'Refit_Figures':'Descriptive per-fit overlays, never pooled predictions or average confusion matrices'}
 def preservation(self):
  failures=[]
  for n,(p,r) in enumerate(self.inputs.items(),1):
   try:ok=filehash(p)==r['Recorded_SHA256']
   except Exception:ok=False
   if not ok:failures.append(p)
   if n%250==0:print('Preservation readback',n,'/',len(self.inputs),flush=True)
  self.save('preservation/Original_Artifact_Preservation_'+uuid.uuid4().hex[:8]+'.json',jb({'Checked_Original_Files':len(self.inputs),'Failures':failures,'Predictive_Fits':0,'Preprocessing_Refits':0,'Calibrator_Updates':0,'Threshold_Changes':0}));need(not failures,'Original input/artifact drift detected: '+str(failures));return {'Original_Files_Still_Hash_Identical':len(self.inputs),'Original_Phase6_7_Model_Artifacts':'Original inventory rehashed; no models deserialized or trained'}
 def readback(self):
  need(len(self.intervals)>0 and self.intervals.Planned_Draws.eq(2000).all() and (self.intervals.Valid_Draws+self.intervals.Invalid_Draws).eq(2000).all(),'Uncertainty draw-count readback differs');need(self.intervals.loc[self.intervals.Interval_Status.eq('REPORTED'),'Valid_Draws'].ge(1900).all(),'Insufficient valid draws reported as interval');need(len(self.figure_checks)==8,'Missing required full/refit figures')
  tablechecks=[]
  for pin in self.crosswalk:
   if Path(pin['Actual_Path']).name=='Phase8_Output_Table_Readback.csv':continue
   p=Path(pin['Actual_Path']);need(filehash(p)==pin['SHA256'],'Saved output table changed');df=pd.read_csv(p,keep_default_na=False);tablechecks.append({'Path':str(p),'SHA256':pin['SHA256'],'Rows':len(df),'Status':'READBACK_MATCH'})
  self.save_table('Phase8_Output_Table_Readback.csv',pd.DataFrame(tablechecks));return {'Tables_Readback_Verified':len(tablechecks),'Intervals':len(self.intervals),'Interval_Validity_Threshold':1900,'Required_Figure_Sets':8}
 def display(self):
  from IPython.display import display,Markdown,Image
  display(Markdown('## Phase 8 — saved-model performance, calibration and matched degradation\nTechnical verification is separate from predictive usefulness. AP is shown beside cohort prevalence. Full-source external headlines have no unbiased equally sized internal comparator. Source-held-out results use actual outer test folds; threshold-optimization/apparent source-fitting scores are excluded. IBM and HR differ in prevalence, population and target definition; AP differences are not pure deterioration. All intervals condition on the saved fitted models.'))
  if self.scopes and hasattr(self,'frames'):
   cohort=[]
   for proc in ['P01','P02','P03','P04']:
    ss=[s for s in self.scopes if s['Procedure_ID']==proc];s=ss[0];cohort.append({'Procedure_ID':proc,'Direction':s['Direction'],'Configuration':s['Configuration'],'Source_Cohort':s['Source_Cohort'],'Source_Eligible_Employees':len(self.frames[s['Source_Domain']]),'Source_Prevalence':float(self.labels[s['Source_Domain']].mean()),'External_Cohort':s['External_Cohort'],'External_Eligible_Employees':len(self.frames[s['External_Domain']]),'External_Prevalence':float(self.labels[s['External_Domain']].mean()),'Separate_Full_Source_Fits':sum(x['Fit_Scope']=='FULL_SOURCE' for x in ss),'Outer_Refits':sum(x['Fit_Scope']=='OUTER_SOURCE_REFIT' for x in ss)})
   display(Markdown('### Experiment and cohort summary — unique employees, separate full/outer scopes'));display(pd.DataFrame(cohort))
  for title,attribute,columns in [('Full-source external results','metrics_df',['Procedure_ID','Configuration','Stream','N','Prevalence','AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope','MCC','Selected_Source_Threshold','Selection_Rate','Constant_Classification']),('Individual outer internal/external results','metrics_df',['Procedure_ID','Fit_Unit_ID','Evaluation_Scope','Stream','N','Prevalence','AP','ROC_AUC','Brier','Log_Loss','MCC','Selected_Source_Threshold','Selection_Rate']),('Descriptive variation across15 overlapping source refits','desc_df',None),('Matched external-minus-source differences: mean of15','degrade_summary',None),('Conditional intervals and reportability','intervals',['Procedure_ID','Fit_Scope','Evaluation_Scope','Kind','Stream','Metric','Comparison','Point_Estimate','Valid_Draws','Invalid_Draws','Lower_95','Upper_95','Interval_Status','Point_Undefined_Reason']),('Source-only baseline quantities','baselines_df',['Procedure_ID','Fit_Unit_ID','Evaluation_Scope','Baseline','Source_Training_N','Source_Training_Prevalence','Prevalence','AP','ROC_AUC','Brier','Log_Loss','MCC','Selection_Rate']),('Registered fixed-C LR roles: later-stage execution','lr_status',None)]:
   if not hasattr(self,attribute):continue
   df=getattr(self,attribute)
   if title.startswith('Full-source'):df=df[df.Fit_Scope.eq('FULL_SOURCE')&df.Evaluation_Scope.eq('EXTERNAL')]
   elif title.startswith('Individual'):df=df[df.Fit_Scope.eq('OUTER_SOURCE_REFIT')]
   display(Markdown('### '+title));display(df[[c for c in columns if c in df]] if columns else df)
  if hasattr(self,'figure_checks'):
   if hasattr(self,'baseline_comparison_df'):
    display(Markdown('### Primary calibrated results minus source-only constant baselines — descriptive point comparisons'));display(self.baseline_comparison_df)
   for row in self.figure_checks.itertuples():display(Image(filename=row.Figure))
  display(pd.DataFrame([{'Check':k,'Status':self.rows.get(k,{}).get('Status','NOT_RUN')} for k in CHECKS]))
 def finish(self):
  self.flush();ok=all(self.rows.get(k,{}).get('Status')=='PASS' for k in CHECKS);issues=[{'Check_ID':k,'Status':self.rows.get(k,{}).get('Status','NOT_RUN'),'Reason':self.rows.get(k,{}).get('Observed',{}).get('Failure_Reason','Not run')} for k in CHECKS if self.rows.get(k,{}).get('Status')!='PASS'];rid='REVIEW_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];review=self.out/'reviews'/rid;review.mkdir(parents=True,exist_ok=False)
  self.public.add(str(self.out/'Step5_Verification_Report.csv'));self.save_table('Phase8_Artifact_Name_Crosswalk.csv',pd.DataFrame(self.crosswalk))
  progress=None
  if hasattr(self,'prior_progress'):
   old=readcsv(self.prior_progress);new=copy.deepcopy(old);row=new[7];need(row['Phase_Number']=='8','Wrong phase progress row');row.update(Status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_EVALUATION' if ok else 'INCOMPLETE_EVALUATION'),Preparation_Status='Saved inputs and methods verified' if ok else 'See observed verification report',Substantive_Model_Execution_Status='NO_NEW_PREDICTIVE_FITS_PHASE8_EVALUATION_ONLY',Work_Actually_Performed='Evaluated locked P01–P04 full/outer predictions, matched degradation, conditional employee bootstrap, source-only constant baselines and figures.' if ok else 'Partial Phase8 evaluation; exact checks/statuses retained.',Missing_Deliverables_Or_Review=json.dumps(issues),Next_Action='Review Phase8 outputs; Phase9 not automatically released.' if ok else 'Resolve exact missing/conflicting evidence; resume compatible bootstrap chunks without predictive fitting.',Review_Limits='Conditional saved-model intervals; source-refit spread descriptive. B01–B04 later-stage fits pending; no Phase9.',As_Of_Date=datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Beirut')).date().isoformat());refs=json.loads(row['Evidence_References_JSON']);refs.append({'Exact_Path':str(self.out/'Step5_Verification_Report.csv'),'SHA256':filehash(self.out/'Step5_Verification_Report.csv')});row['Evidence_References_JSON']=json.dumps(refs);need(new[:7]==old[:7] and new[8:]==old[8:],'Another phase progress row changed');progress=self.paths['governance']/('Step5_Phase_Progress_Register_v10_Phase8_'+rid+'.csv');atomic(progress,csvbytes(new,list(old[0])));self.public.add(str(progress))
  change=self.paths['governance']/('Step5_Change_and_Deviation_Register_Phase8_'+rid+'.csv');atomic(change,csvbytes([{'Run_ID':self.id,'Scope':'Saved-prediction evaluation only','Methods_Changed':False,'Predictive_Fits':0,'Recalibration_Or_Threshold_Changes':False,'Phase9_Executed':False,'Status':'COMPLETE' if ok else 'INCOMPLETE'}]));self.public.add(str(change));inventory=[]
  for role,folder in self.paths.items():
   for p in folder.rglob('*'):
    if p.is_file() and 'reviews' not in p.relative_to(folder).parts:inventory.append({'Folder_Role':role,'Exact_Path':str(p),'SHA256':filehash(p),'Bytes':p.stat().st_size,'Private_Large_Detail':str(p) in self.private or 'uncertainty/draws_' in p.as_posix() or p.name=='Checkpoint_Index.json'})
  inv=review/'Phase8_Artifact_Inventory.csv';atomic(inv,csvbytes(inventory));self.public.add(str(inv));package=review/(self.id+'_Review.zip');summary={'Run_ID':self.id,'Phase8_Complete':ok and not self.fixture,'Status':('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('EVALUATED_VERIFIED' if ok else 'INCOMPLETE_BLOCKED'),'Checks':{k:self.rows.get(k,{}).get('Status','NOT_RUN') for k in CHECKS},'Unresolved_Issues':issues,'Prediction_Counts':getattr(self,'prediction_counts',{}),'Interval_Reported':int(self.intervals.Interval_Status.eq('REPORTED').sum()) if hasattr(self,'intervals') else 0,'Interval_NA':int(self.intervals.Interval_Status.ne('REPORTED').sum()) if hasattr(self,'intervals') else 0,'Baselines_LR_References':self.lr_status.to_dict('records') if hasattr(self,'lr_status') else 'NOT_RUN','Outputs':{**{k:str(v) for k,v in self.paths.items()},'Verification_Report':str(self.out/'Step5_Verification_Report.csv'),'Artifact_Inventory':str(inv),'Progress_Register':str(progress),'Review_ZIP':str(package)},'Predictive_Fits':0,'Preprocessing_Refits':0,'Recalibration_Changes':0,'Threshold_Changes':0,'Phase9_Executed':False,'Interpretation':'Intervals conditional on fixed saved fitted models; source-refit variability descriptive; no independent-refit or causal/deployment claim'}
  sp=review/'Phase8_Review_Summary.json';atomic(sp,jb(summary));self.public.add(str(sp));pins=[]
  for name in sorted(self.public):
   p=Path(name)
   if not p.is_file() or str(p) in self.private or p.name=='Checkpoint_Index.json':continue
   role=next(k for k,v in self.paths.items() if p.resolve().is_relative_to(v.resolve()));pins.append({'Archive_Path':role+'/'+p.relative_to(self.paths[role]).as_posix(),'Exact_Path':str(p),'SHA256':filehash(p)})
  with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
   for p in pins:z.write(p['Exact_Path'],p['Archive_Path'])
   z.writestr('Review_Member_Manifest.json',jb({'Members':pins,'Excluded':'Employee-level original data/predictions, employee frame/draw indices, bootstrap draw/component chunks and point-detail files remain in Drive with inventory hashes.','Self_Exclusions':['Review ZIP','Final receipt']}))
  with zipfile.ZipFile(package) as z:
   need(z.testzip() is None,'Review ZIP CRC failed')
   for p in pins:need(hb(z.read(p['Archive_Path']))==p['SHA256'],'Review member hash mismatch')
  atomic(review/'Review_Receipt.json',jb({'ZIP':ref(package),'Summary':ref(sp),'Phase8_Complete':ok and not self.fixture}));atomic(self.out/'Latest_Review_Receipt.json',jb({'ZIP':ref(package),'Summary':ref(sp),'Phase8_Complete':ok and not self.fixture}))
  print(json.dumps(summary,indent=2))
  from IPython.display import display,Markdown
  if hasattr(self,'metrics_df'):
   display(Markdown('### Final Phase8 full-source external performance — AP beside prevalence'))
   cols=['Procedure_ID','Configuration','Stream','N','Prevalence','AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope','MCC','Selected_Source_Threshold','Selection_Rate','Constant_Classification'];df=self.metrics_df;display(df.loc[df.Fit_Scope.eq('FULL_SOURCE')&df.Evaluation_Scope.eq('EXTERNAL'),[c for c in cols if c in df]])
  if hasattr(self,'degrade_summary'):
   display(Markdown('### Final matched degradation — exactly15 external-minus-heldout differences; descriptive source-refit spread'))
   display(self.degrade_summary)
  if hasattr(self,'intervals'):
   display(Markdown('### Conditional interval reportability — complete estimand-level statuses are saved in Step5_Confidence_Intervals.csv'))
   display(self.intervals[['Estimand_ID','Procedure_ID','Kind','Fit_Scope','Evaluation_Scope','Stream','Metric','Point_Estimate','Valid_Draws','Invalid_Draws','Lower_95','Upper_95','Interval_Status']])
  if hasattr(self,'lr_status'):display(self.lr_status)
  print('STOP after Phase8. No predictive retraining, recalibration, threshold changes or Phase9.');return package
