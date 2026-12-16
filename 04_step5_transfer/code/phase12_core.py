"""Read-only interpretation engine. Never imports or executes a fitting pipeline."""
from pathlib import Path
from datetime import datetime,timezone
import json,io,csv,gzip,hashlib,uuid,traceback,zipfile,sys,platform,importlib.metadata as metadata,copy,html
import numpy as np
import pandas as pd

def sha(b):return hashlib.sha256(b).hexdigest()
def digest(o):return sha(json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,default=str)+'\n').encode('utf-8')
def need(v,s):
 if not v:raise ValueError(s)
def number(s):return pd.to_numeric(s,errors='coerce')
def csvframe(b):return pd.read_csv(io.BytesIO(b),dtype=str,keep_default_na=False,encoding='utf-8-sig')
CHECKS={'P12_AUTHORITY':'Frozen v5, completed phases, current reporting decision, exact source identities','P12_INPUTS':'Corrected active inputs, targets, canonical mappings and recorded unknown policy','P12_SAVED_FITS':'Verified saved receipts and read-only states; no fitted checkpoint execution','P12_STEP3':'Historical evidence applicability and current descriptive replacements','P12_CATEGORIES':'Full-source/refit category coverage and actual saved encoder vocabulary','P12_COMPENSATION':'Saved range/saturation with labelled populations, endpoints and representation','P12_MEASUREMENT_TARGET':'Original variables, approved mappings, target/eligibility comparability','P12_MATCHED_RESULTS':'Matched source-heldout/external joins, saved calibration and uncertainty','P12_INTERPRETATION':'Evidence-linked observations, hypotheses and limitations; no causal attribution','P12_FIGURES_REPORT':'Readable report and labelled PNG/PDF figures','P12_PRESERVATION':'Inputs, predictions, intervals and historical sources unchanged','P12_READBACK':'Outputs, totals, evidence references and complete required coverage'}
CAT=['Sex_Gender','Marital_Status','Department_Common','Job_Role_Position_Common'];NUM=['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common'];CAN=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common']


# Target-register identity has its own recorded serialization contract.
# Keep digest() above unchanged: saved fitted states use compact JSON.
def registered_target_digest(value):
 return sha((json.dumps(value,sort_keys=True,ensure_ascii=False,indent=2,default=str,allow_nan=False)+'\n').encode('utf-8'))

def registered_target_check(owner,cohort,record,y):
 owner.read(owner.spec['Target_Identity_Repair']['Canonical_Source'],'VERIFIED_D0_TARGET_HASH_SERIALIZATION')
 ids=sorted(y.index.tolist());pairs=sorted((i,int(v)) for i,v in y.items())
 expected={'Eligible_N':int(record['Eligible_N']),'Positive_N':int(record['Positive_N']),'Eligible_ID_Set_SHA256':record['Eligible_ID_Set_SHA256'],'Target_ID_Label_SHA256':record['Target_ID_Label_SHA256']}
 observed={'Eligible_N':len(y),'Positive_N':int(y.sum()),'Eligible_ID_Set_SHA256':registered_target_digest(ids),'Target_ID_Label_SHA256':registered_target_digest(pairs)}
 checks={k:observed[k]==expected[k] for k in expected}
 evidence={'Cohort':cohort,'Expected_Recorded_Values':expected,'Observed_Values':observed,'Checks':checks,'Status':'PASS' if all(checks.values()) else 'FAIL','Serialization':'D0/Phase7: sorted keys, indent2, ensure_ascii=False, UTF-8, trailing newline','Canonical_Source':owner.spec['Target_Identity_Repair']['Canonical_Source'],'Target_Register':owner.spec['Pins']['TARGET_REGISTER'],'Old_Compact_Diagnostic_Only':{'Eligible_ID_Set_SHA256':digest(ids),'Target_ID_Label_SHA256':digest(pairs)},'Recorded_Hashes_Replaced':False,'Rows_Labels_Changed':False}
 owner.save('Target_Identity_Checks/'+cohort+'.json',jb(evidence),owner.out)
 failed={k:{'Expected':expected[k],'Observed':observed[k]} for k,v in checks.items() if not v}
 need(not failed,'Registered target identity differs '+cohort+': '+json.dumps(failed,sort_keys=True)+'; no bypass. See Target_Identity_Checks/'+cohort+'.json')


def read_saved_prediction_frame(owner,receipt):
 # CSV strings remain unchanged on disk. Python float recovers the recorded
 # IEEE-754 doubles; pandas.to_numeric is not a round-trip decimal reader.
 pin=receipt['External_Evaluation'];frame=csvframe(owner.read(pin,'ROUND_TRIP_SAVED_PREDICTIONS'));scope=receipt['Scope'];fit=scope['Fit_Unit_ID'];threshold=float(receipt['Source_Threshold'])
 need(np.isfinite(threshold),'Nonfinite recorded receipt threshold '+fit)
 required=['Selected_Source_Threshold','Calibrated_Probability','Uncalibrated_Probability','Predicted_Class']
 need(all(c in frame for c in required),'Missing saved prediction columns '+fit)
 text=frame.Selected_Source_Threshold.copy();legacy=number(text).to_numpy(float)
 for col in required[:3]:
  try:values=np.array([float(v) for v in frame[col].tolist()],dtype=np.float64)
  except (ValueError,TypeError,OverflowError) as e:raise ValueError('Invalid saved numeric text '+fit+' '+col+': '+str(e))
  need(np.isfinite(values).all(),'Nonfinite saved value '+fit+' '+col)
  if col!='Selected_Source_Threshold':need(np.all((values>=0)&(values<=1)),'Saved probability outside0/1 '+fit+' '+col)
  frame[col]=values
 classes=np.array([float(v) for v in frame.Predicted_Class.tolist()],dtype=np.float64);need(np.isfinite(classes).all() and np.isin(classes,[0,1]).all(),'Invalid saved predicted class '+fit);frame['Predicted_Class']=classes.astype(int)
 actual=frame.Selected_Source_Threshold.to_numpy(float);same=actual==threshold;classification=(frame.Calibrated_Probability.to_numpy(float)>=threshold).astype(int);disagree=int(np.sum(classification!=frame.Predicted_Class.to_numpy(int)))
 diagnostic={'Fit_Unit_ID':fit,'Receipt':receipt.get('_Receipt',{}),'Predictions':pin,'Reader':'Python float: round-trip to the original saved IEEE-754 double','Recorded_Receipt_Threshold':threshold,'Recorded_Receipt_Threshold_Hex':threshold.hex(),'Saved_CSV_Threshold_Text':text.unique().tolist()[:10],'CSV_Threshold_Float_Hex':list(dict.fromkeys(float(v).hex() for v in actual))[:10],'Rows':len(frame),'Exact_Threshold_Mismatch_Rows':int(np.sum(~same)),'Frozen_GE_Classification_Mismatch_Rows':disagree,'Legacy_Pandas_Parse_Mismatch_Rows_Diagnostic_Only':int(np.sum(legacy!=threshold)),'Tolerance_Added':False,'Thresholds_Probabilities_Predictions_Rewritten':False,'Status':'PASS' if same.all() and disagree==0 else 'FAIL'}
 owner.save('Saved_Prediction_Read_Checks/'+fit+'.json',jb(diagnostic),owner.out)
 need(same.all(),'Actual threshold provenance conflict '+fit+': round-trip CSV does not equal receipt. See Saved_Prediction_Read_Checks/'+fit+'.json; no tolerance/bypass.')
 need(disagree==0,'Actual frozen >= classification conflict '+fit+': '+str(disagree)+' rows; no prediction or threshold changes allowed.')
 return frame

class Phase12:
 def __init__(self,project,spec,code,resume='',path_map=None):
  self.project=Path(project);self.spec=spec;self.code=code;self.path_map=path_map or {};self.rows={};self.gaps=[];self.originals={};self.cache={};self.inv={};self.outputs={};self.limits=[];self.receipts=[];self.traces={};self.matrices={};self.figures=[];self.relocation=None
  identity=digest({'Spec':spec,'Code':{k:sha(v) for k,v in code.items()}})
  self.id='P12_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6] if not resume else Path(resume).name
  self.out=Path(resume) if resume else self.project/'14_step5_verification'/self.id;self.result=self.project/'12_domain_shift_interpretation'/self.id;self.gov=self.project/'02_transfer_governance'/self.id
  for p in [self.out,self.result,self.gov]:p.mkdir(parents=True,exist_ok=True)
  start=self.out/'Run_Started.json'
  self.completed_record=self.out/'Phase12_Final_Receipt.json'
  if start.exists():need(json.loads(start.read_bytes())['Identity']==identity,'Resume code/spec conflict; original run preserved')
  else:start.write_bytes(jb({'Run_ID':self.id,'Identity':identity,'Scope':'PHASE12_ONLY_READ_ONLY_INTERPRETATION','Created_UTC':datetime.now(timezone.utc).isoformat(),'Predictive_Fitting':False}))
  self.save('Phase12_Specification.json',jb(spec),self.out)
  import base64
  request=base64.b64decode(spec['Request_Base64']);need(sha(request)==spec['Request_SHA256'],'Exact Phase12 request hash differs');self.save('User_Phase12_Request.txt',request,self.out)
  for n,b in code.items():self.save('code/'+n+'.py',b,self.out)
  self.save('Actual_Phase12_Environment.json',jb({'Python':sys.version,'Platform':platform.platform(),'Packages':{k:metadata.version(k) for k in ['numpy','pandas','matplotlib']},'Scope':'Descriptive/reporting environment; no predictive/calibration method executed'}),self.out)
  print('Phase 12:',self.result,'\nRead-only saved evidence; no Phase 13 or explanation experiments.')
 def physical(self,path):
  if path in self.path_map:return Path(self.path_map[path])
  if self.relocation:
   old,new=self.relocation
   if path==old or path.startswith(old+'/'):path=new+path[len(old):]
  return Path(path)
 def read(self,pin,role='EVIDENCE'):
  p=pin.get('Path',pin.get('Exact_Path'));h=pin.get('SHA256',pin.get('Recorded_SHA256'));need(isinstance(p,str) and isinstance(h,str) and len(h)==64,'Missing exact path/hash for '+role)
  key=(p,h)
  if key in self.cache:return self.cache[key]
  actual=self.physical(p);need(actual.is_file(),'Missing exact '+role+': '+str(actual)+' | recorded='+p+' | SHA256='+h)
  b=actual.read_bytes();need(sha(b)==h,'Hash mismatch '+role+': '+str(actual)+' expected='+h+' observed='+sha(b));self.originals[str(actual)]=h;self.cache[key]=b
  return b
 def control(self,role):return self.read(self.spec['Pins'][role],role)
 def frame(self,pin,role='TABLE'):return csvframe(self.read(pin,role))
 def js(self,pin,role='JSON'):return json.loads(self.read(pin,role))
 def pin(self,path):need(path in self.inv,'No recorded hash association for exact file '+path);return {'Path':path,'SHA256':self.inv[path]}
 def bind_inventory(self,pin):
  f=self.frame(pin,'ARTIFACT_INVENTORY');col='Exact_Path' if 'Exact_Path' in f else 'Path'
  for r in f.to_dict('records'):
   path=r[col];h=r['SHA256'];need(path not in self.inv or self.inv[path]==h,'Conflicting recorded identity for '+path);self.inv[path]=h
 def find(self,phase,name):
  if phase=='P8' and name=='Step5_Confidence_Intervals.csv':return self.spec['Pins']['P8_INTERVALS']
  matches=[p for p in self.spec['Published_Aggregates'][phase] if p['Path'].endswith('/'+name)];need(len(matches)==1,'Ambiguous/missing recorded '+phase+' aggregate '+name);return matches[0]
 def save(self,name,b,folder=None):
  p=(folder or self.result)/name;p.parent.mkdir(parents=True,exist_ok=True)
  if p.exists():need(p.read_bytes()==b,'Versioned output differs; preserve run and start a new interpretation successor: '+str(p))
  else:p.write_bytes(b)
  self.outputs[str(p)]=sha(b);return {'Path':str(p),'SHA256':sha(b)}
 def table(self,name,df,mode='NEW_DESCRIPTIVE',evidence=None):
  pin=self.save(name,df.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'));self.matrices[name]=df
  self.save(name+'.provenance.json',jb({'Output':pin,'Mode':mode,'Sources':evidence or [],'Training':False,'Metrics_Or_Intervals_Reestimated':False}));return pin
 def reused(self,phase,name,output=None):
  pin=self.find(phase,name);b=self.read(pin,phase+'_'+name);dest=self.save(output or 'reused/'+phase+'_'+name,b);self.save((output or 'reused/'+phase+'_'+name)+'.provenance.json',jb({'Mode':'REUSED_BYTE_IDENTICAL','Source':pin,'Output':dest}));return csvframe(b)
 def flush(self):
  rs=[]
  for k,v in CHECKS.items():
   r=self.rows.get(k,{});e=r.get('Evidence',{});rs.append({'Check_ID':k,'Domain':'PHASE12_INTERPRETATION','Check':v,'Expected':'Observed required evidence and checks','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),ensure_ascii=False),'Status':r.get('Status','NOT_RUN'),'Evidence_File':e.get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_SHA256':e.get('SHA256','')})
  for k in ['RPT_P01','RPT_P03','PHASE13_FINAL_VERIFICATION','STEP6_EXPLAINABILITY']:rs.append({'Check_ID':k,'Domain':'DEFERRED','Check':k,'Expected':'Separate later authorization','Observed':'Not executed','Status':'NOT_RUN','Evidence_File':'','Comments':'Not a Phase12 completion requirement','Evidence_SHA256':''})
  p=self.out/'Step5_Verification_Report.csv';p.write_bytes(pd.DataFrame(rs).to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))
 def stage(self,k,fn,prereq=()):
  if self.completed_record.exists():print(k,'ALREADY_COMPLETE; read-only final verification will run');return
  missing=[x for x in prereq if self.rows.get(x,{}).get('Status')!='PASS'];status='BLOCKED' if missing else 'FAIL'
  try:need(not missing,'Prerequisites not PASS: '+','.join(missing));observed=fn() or {};status='PASS'
  except Exception as e:observed={'Failure_Reason':str(e),'Traceback':traceback.format_exc()};self.gaps.append({'Check_ID':k,'Status':status,'Specific_Gap':str(e)})
  p=self.out/'checks'/(k+'.json');p.parent.mkdir(exist_ok=True);p.write_bytes(jb({'Check_ID':k,'Status':status,'Observed':observed}));self.rows[k]={'Status':status,'Observed':observed,'Evidence':{'Path':str(p),'SHA256':sha(p.read_bytes())}};self.flush();print(k,status,observed.get('Failure_Reason',''))
 def authority(self):
  a=json.loads(self.control('RELOCATION_ACTIVATION'));need(a['Status']=='VERIFIED_RELOCATION' and a['Scientific_Methods_Changed'] is False,'Relocation authority conflict');r=self.js(a['Relocation_Record']);c=json.loads(self.read({'Path':a['Active_Config_Path'],'SHA256':a['Active_Config_SHA256']}));vr=self.frame(a['Verification_Report']);need(vr.Status.eq('PASS').all() and r['Old_Path']==c['Old_Root'] and r['New_Path']==c['New_Root'],'Relocation release conflict');self.relocation=(c['Old_Root'],c['New_Root'])
  plan=self.control('FROZEN_PLAN');need(sha(plan)==self.spec['Frozen_Plan_SHA256'],'Frozen v5 identity differs');freeze=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'));need(freeze['Selected_Plan_SHA256']==sha(plan) and commit['Status']=='VERIFIED_RESEARCHER_FREEZE','Researcher freeze evidence differs')
  for role in ['INPUT_MANIFEST','FEATURE_REGISTER','EXPERIMENT_REGISTER','SEED_REGISTER','TARGET_REGISTER','COMPENSATION_REGISTER','P4_BINDING','P5_BINDING']:self.control(role)
  for phase in range(2,12):
   key='P'+str(phase)+'_REPORT';f=csvframe(self.control(key));active=f[~f.Domain.isin(['LATER_SEPARATE','DEFERRED'])] if 'Domain' in f else f
   need(len(active)>0 and active.Status.eq('PASS').all(),'Required prior report not fully PASS: '+key)
  p11=json.loads(self.control('P11_SUMMARY'));need(p11['Phase11_Complete'] and p11['New_Procedures_Completed']==14 and all(v=='PASS' for v in p11['Mandatory_Checks'].values()),'Phase11 completion conflict')
  self.decision=json.loads(self.control('REPORTING_DECISION'));need(self.decision['Attributed_To']=='Hawraa Slaiman' and self.decision['Decision_Date']=='2026-11-12' and self.decision['Selected_Reporting']=='COUNTS_ONLY' and self.decision['Supervisor_Approval'] is None,'Current reporting-scope authority conflict')
  self.progress=csvframe(self.control('CURRENT_PROGRESS'));need(len(self.progress)==13 and self.progress.iloc[:11].Status.str.startswith('COMPLETE').all(),'Phases1-11 not verified complete in current progress successor')
  for key in ['P6_ARTIFACT_INVENTORY','P7_INVENTORY','P8_INVENTORY','P9_INVENTORY','P10_INVENTORY','P11_INVENTORY']:self.bind_inventory(self.spec['Pins'][key])
  self.p11_intervals=self.find('P11','Step5_Confidence_Intervals.csv');intervals=self.frame(self.p11_intervals);need(len(intervals)==1344 and intervals.Interval_Status.eq('N/A_INSUFFICIENT_VALID_DRAWS').sum()==74,'Expected74 unavailable Phase11 intervals differ; no rewrite allowed');self.original_intervals=sha(self.read(self.p11_intervals))
  self.limits=['Supplementary HR race, Hispanic/Latino identity and citizenship remain counts only by Hawraa Slaiman’s current 12 November 2026 decision; no new reference groups or directional rate comparisons.','The 74 unavailable Phase11 intervals retain their original flags/reasons; this interpretation does not repair them.','Saved technical PASS verifies implementation, not predictive utility.','Conditional bootstrap intervals condition on saved fits; overlapping source-refit variation is descriptive, not independent-model inference.','Associations between shift and transfer do not establish causation; block ablations do not isolate individual feature effects.','No SHAP, permutation importance or explanation-stability experiment is included; those remain Step6.']
  return {'Frozen_Plan':self.spec['Pins']['FROZEN_PLAN'],'Completed_Prior_Phases':'1-11 evidence verified','Current_Decision':self.spec['Pins']['REPORTING_DECISION'],'Phase11_Unavailable_Intervals_Preserved':74}
 def inputs(self):
  self.input_rows={r['Input_Role']:r for r in csvframe(self.control('INPUT_MANIFEST')).to_dict('records')};self.targets={r['Cohort']:r for r in csvframe(self.control('TARGET_REGISTER')).to_dict('records')};self.roles={r['Fit_ID']:r for r in csvframe(self.control('EXPERIMENT_REGISTER')).to_dict('records')};self.features=csvframe(self.control('FEATURE_REGISTER'));need(self.features['Canonical input'].tolist()==CAN,'Frozen canonical order differs')
  self.active={};self.activepins={}
  for domain in ['IBM','HR']:
   for cfg in ['STRICT','EXPANDED']:
    rr=self.input_rows[domain+'_'+cfg];pin={'Path':rr['Path'],'SHA256':rr['Recorded_SHA256']};f=self.frame(pin).set_index('Row_ID');need(f.index.is_unique and all(f.index),'Invalid input Row_ID');self.active[(domain,cfg)]=f;self.activepins[(domain,cfg)]=pin
  self.mapping={}
  for role in ['FEATURE_DICTIONARY','Scale_Harmonization_Table_v1.csv','Marital_Status_Mapping_Table_v1.csv','CORRECTION_REGISTRATION']:
   rr=self.input_rows[role];pin={'Path':rr['Path'],'SHA256':rr['Recorded_SHA256']};self.read(pin,role);self.mapping[role]=pin
  self.dictionary=self.frame(self.mapping['FEATURE_DICTIONARY']);self.scales=self.frame(self.mapping['Scale_Harmonization_Table_v1.csv']);marital=self.frame(self.mapping['Marital_Status_Mapping_Table_v1.csv']);self.X={};self.y={}
  for role,rr in self.input_rows.items():
   if role.endswith('_Mapping_Table_v1.csv') and role not in self.mapping:
    pin={'Path':rr['Path'],'SHA256':rr['Recorded_SHA256']};self.read(pin,role);self.mapping[role]=pin
  for co,t in self.targets.items():
   d='IBM' if co=='IBM' else 'HR';f=self.active[(d,'EXPANDED')];target=f[t['Target']];ids=target.index[target.ne('')];y=number(target.loc[ids]).astype(int);registered_target_check(self,co,t,y);self.y[co]=y
   for cfg in ['Strict','Expanded']:
    cols=CAN[:4] if cfg=='Strict' else CAN;x=self.active[(d,cfg.upper())].loc[ids,cols].copy();m=marital[marital['Source dataset'].eq(d)].set_index('Source category')['Mapping B'].to_dict();need(not set(x.Marital_Status)-set(m)-{''},'Unknown marital input category');x.Marital_Status=x.Marital_Status.map(lambda v:m[v] if v else '')
    for col in [c for c in NUM if c in cols]:x[col]=pd.to_numeric(x[col].replace('',np.nan),errors='raise');need(not np.isinf(x[col].to_numpy(float)).any(),'Infinite predictor '+col)
    need(np.isfinite(x.Compensation_Raw_Monthly).all(),'Invalid compensation; no imputation');self.X[(co,cfg)]=x
  perf=self.X[('IBM','Expanded')].Performance_Common;need(set(perf.dropna())=={0.,1.},'Corrected IBM performance must be0/1; do not silently remap');self.save('Current_Input_Identity_Binding.json',jb({'Active':{d+'_'+c:p for (d,c),p in self.activepins.items()},'Mapping':self.mapping,'Target_Register':self.spec['Pins']['TARGET_REGISTER'],'IBM_Performance_Values':sorted(perf.unique().tolist()),'Unknown_Category_Policy':'OneHotEncoder handle_unknown=ignore; source-only auto categories; missing token __MISSING__; no refitting'}))
  self.p5=json.loads(self.control('P5_BINDING'));raw=self.read(self.p5['Memberships']);self.members={}
  policy=json.loads(self.control('P3_UNKNOWN_POLICY'));need(policy['Encoder_Fits']==0 and 'source-only' in policy['Encoder'],'Registered Phase3 unknown policy differs');self.save('reused/Phase3_Unknown_Category_Policy.json',self.control('P3_UNKNOWN_POLICY'));self.save('reused/Phase3_Category_Coverage.csv',self.control('P3_CATEGORY_COVERAGE'));p4=json.loads(self.control('P4_BINDING'));impl=self.read(p4['Implementation'],'RELEASED_PHASE4_CODE').decode();need("handle_unknown='ignore'" in impl and "sparse_output=True" in impl and "__MISSING__" in impl,'Released preprocessing policy differs; no code executed')
  for line in gzip.decompress(raw).decode().splitlines():
   r=json.loads(line);self.members.setdefault(r['Membership_Group'],[]).append(r)
  return {'Cohort_N':{k:len(v) for k,v in self.y.items()},'Corrected_IBM_Performance':'Observed0/1','No_Mappings_Changed':True,'No_Encoders_Fitted':True}
 def cohort(self,r):return r['Scope']['Source_Cohort'],r['Scope']['External_Cohort']
 def view(self,r):
  s=r['Scope'];co,ext=self.cohort(r);cfg='Strict' if s['Configuration'].startswith('Strict') else 'Expanded';records=self.members[s['Membership_Group']];train=next(v['Parent_IDs'] for v in records if v['Layer']=='INNER');cols=json.loads(self.roles[s['Fit_Unit_ID']]['Columns']) if s['Fit_Unit_ID'] in self.roles else (CAN[:4] if cfg=='Strict' else CAN)
  return self.X[(co,cfg)].loc[train,cols],self.X[(ext,cfg)].loc[:,cols],self.y[co].loc[train],self.y[ext]
 def scope_label(self,r):
  s=r['Scope'];return {'Procedure_ID':s['Procedure_ID'],'Fit_Unit_ID':s['Fit_Unit_ID'],'Direction':s['Direction'],'HR_Target':s.get('HR_Target',s['Source_Cohort'] if s['Source_Cohort'].startswith('HR') else s['External_Cohort']),'Configuration':s['Configuration'],'Representation':s.get('Representation','source_rank'),'Fit_Scope':s['Fit_Scope']}
 def saved_fits(self):
  selected=[]
  for path in self.inv:
   if '/scopes/' in path and path.endswith('.json') and any('/'+run+'/' in path for run in [self.spec['P7_Run'],self.spec['P9_Run'],self.spec['P11_Run']]):selected.append(self.pin(path))
  for pin in selected:
   r=self.js(pin,'SAVED_COMPLETED_SCOPE');need(r.get('Status')=='VERIFIED_COMPLETE' and all(r['Technical_Checks'].values()),'Incomplete saved procedure '+pin['Path']);r['_Receipt']=pin;self.receipts.append(r)
  p7=[r for r in self.receipts if '/'+self.spec['P7_Run']+'/' in r['_Receipt']['Path']];p9=[r for r in self.receipts if '/'+self.spec['P9_Run']+'/' in r['_Receipt']['Path']];p11=[r for r in self.receipts if '/'+self.spec['P11_Run']+'/' in r['_Receipt']['Path']];need(len(p7)==64 and len(p9)==8 and len(p11)==14,'Required saved receipt coverage differs: principal64, compensation8, robustness14; no omitted scope allowed')
  self.principal=p7
  for i,r in enumerate(self.receipts):
   train,external,y,ey=self.view(r);s=r['Scope'];need(set(train.index)<=set(self.y[s['Source_Cohort']].index),'Source membership not in current cohort');prediction=read_saved_prediction_frame(self,r);need(prediction.External_Row_ID.is_unique and set(prediction.External_Row_ID)==set(ey.index),'External prediction employee denominator differs');pred=prediction.set_index('External_Row_ID').loc[ey.index];need(np.array_equal(number(pred.Observed_Target).to_numpy(int),ey.to_numpy(int)),'External targets differ');need(np.allclose(number(pred.Selected_Source_Threshold),r['Source_Threshold'],rtol=0,atol=0),'Threshold provenance differs');need(np.array_equal(number(pred.Predicted_Class).to_numpy(int),(number(pred.Calibrated_Probability)>=r['Source_Threshold']).to_numpy(int)),'Saved classification/threshold mismatch');r['_Prediction']=pred
   for m in r['Metrics']:
    if m['Evaluation_Scope']=='EXTERNAL':need(int(m['N'])==len(ey) and int(m['Positive_N'])==int(ey.sum()) and np.isclose(float(m['Prevalence']),ey.mean()),'Saved metric/current external cohort support differs')
   self.traces[s['Fit_Unit_ID']]=self.state_records(r)
   if (i+1)%10==0:print('Verified saved receipt/state',i+1,'/',len(self.receipts),flush=True)
  return {'Principal_Scopes':len(p7),'Compensation_Scopes':len(p9),'Phase11_Scopes':len(p11),'State_Access':'Hash-verified JSON only; no joblib/model import/fit','Prediction_Target_Threshold_Joins':'Verified'}
 def state_records(self,r):
  out=[];pin=r.get('Component_Index',r.get('Original_P6_Checkpoint_Index'));need(pin,'Missing saved state index '+str(r.get('Fit_Unit_ID')));index=self.js(pin,'SAVED_COMPONENT_INDEX')
  for component in ['FINAL_RAW','FINAL_CALIBRATED']:
   e=index[component];need(e['Status']=='COMMITTED','Incomplete final component '+component);old='Original_P6_Checkpoint_Index' in r;commit=self.js({'Path':e['Attempt']+('/Commit.json' if old else '/commit.json'),'SHA256':e['Commit_SHA256']},'SAVED_COMMIT');name='Actual_Fit_Trace.json' if old else 'data.json.gz';pin=next((v for v in commit['Files'] if v['Path'].endswith('/'+name)),None);need(pin,'No exact recorded state trace for '+component);b=self.read(pin,'SAVED_FITTED_TRACE');traces=json.loads(b) if old else json.loads(gzip.decompress(b))['Trace']
   for j,t in enumerate(traces):
    state=t['State'];need(digest(state)==t['State_SHA256'],'Saved preprocessor-state checksum differs');need(set(state['Train_IDs'])<=set(self.view(r)[0].index),'State trained outside current source partition');out.append({'Component':component,'Base_Fit':j,'Trace':t,'Pin':pin})
  return out
