from phase13_core import *
import math,re

def undefined_reason(record,key):
 if key.startswith("Calibration_"):return str(record.get("Calibration_Diagnostic_Reason","")).strip()
 reasons=record.get("Undefined_Metric_Reasons",{})
 if isinstance(reasons,str):
  try:reasons=json.loads(reasons)
  except (ValueError,TypeError):return ""
 return str(reasons.get(key,"")).strip() if isinstance(reasons,dict) else ""


class Phase13(Phase13):
 def begin_part_b(self):
  # A fresh finalization successor supports missing-document/notebook repairs without refitting repeats.
  if not hasattr(self,'part_a_root'):
   self.part_a_root=self.out;self.part_a_outputs=dict(self.outputs)
  self.outputs=dict(self.part_a_outputs)
  for r in self.checks.values():
   if r.get('Evidence'):
    pin=r['Evidence'];self.outputs[pin['Path']]=pin['SHA256']
  for r in self.repeats.values():
   pin=r['Comparison'];self.outputs[pin['Path']]=pin['SHA256']
  self.checks={k:v for k,v in self.checks.items() if k in ['P13_AUTHORITY','P13_ENVIRONMENT','P13_RPT_P01','P13_RPT_P03']}
  tag='FINALIZATION_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6];self.out=self.part_a_root/'finalizations'/tag;self.report=self.project/'15_paper_update'/self.id/tag;self.gov=self.project/'02_transfer_governance'/self.id/tag;self.change=self.project/'16_change_log'/self.id/tag
  for p in [self.out,self.report,self.gov,self.change]:p.mkdir(parents=True,exist_ok=False)
  env=self.part_a_root/'Actual_Phase13_Environment.json'
  if env.is_file():self.save('Actual_Phase13_Environment.json',env.read_bytes())
  for repeat in ['RPT_P01','RPT_P03']:
   root=self.part_a_root/'independent_repeats'/repeat;completed=root/'Repeat_Completed.json'
   if completed.is_file():
    done=json.loads(completed.read_bytes())
    for name in ['Repeat_Configuration.json','Process_Identity.json','Actual_Independent_Environment.json','Pre_Fit_Code_And_Config_Seal.json','Pre_Fit_Resolved_Configuration.json','External_Outcome_Access_Events.json','Independent_Procedure_Receipt.json']:
     p=root/name;need(str(p) in done['Output_Hashes'] and sha(p)==done['Output_Hashes'][str(p)],'Independent repeat public evidence changed '+str(p));self.save('repeat_public_evidence/'+repeat+'/'+name,p.read_bytes())
  self.crosswalk=[];self.receipts=[];self.flush();print('NEW PART B SUCCESSOR:',self.out,'; completed repeats preserved, no fitting.');return str(self.out)
 def find_catalog(self,phase,suffix):
  found=[r for r in self.spec['Archive_Catalog'][phase] if r['Path'].endswith('/'+suffix)];need(len(found)==1,'Ambiguous/missing exact catalog role '+phase+' '+suffix);return {k:found[0][k] for k in ['Path','SHA256']}
 def comparison(self,repeat):
  import numpy as np,pandas as pd
  proc=repeat.removeprefix('RPT_');root=self.out/'independent_repeats'/repeat;done=json.loads((root/'Repeat_Completed.json').read_bytes());new=json.loads(self.read(done['Receipt'],'NEW_REPEAT_RECEIPT'));oldpin=self.lookup(str(self.project/'14_step5_verification'/self.spec['Prior']['P7_Run']/'scopes'/(proc+'.json')));old=json.loads(self.read(oldpin,'ORIGINAL_FULL_SOURCE_COMPARATOR'));observations=[]
  def exact(label,a,b):need(a==b,label+' differs');observations.append({'Quantity':label,'Rule':'EXACT','Status':'PASS','Maximum_Absolute_Difference':'0'})
  def numerical(label,a,b):
   x,y=np.asarray(a,float),np.asarray(b,float);need(x.shape==y.shape and np.isfinite(x).all() and np.isfinite(y).all(),label+' nonfinite/shape difference');delta=float(np.max(np.abs(x-y))) if x.size else 0.;need(np.allclose(x,y,atol=1e-10,rtol=1e-8),label+' exceeds frozen tolerances; max absolute difference='+str(delta));observations.append({'Quantity':label,'Rule':'atol=1e-10;rtol=1e-8','Status':'PASS','Maximum_Absolute_Difference':delta})
  exact('Fresh process and no original checkpoint reuse',done['Fresh_Full_Pipeline'] and not done['Original_Fitted_Checkpoints_Loaded'] and done['Reused_Component_Count']==0,True)
  for k in ['Procedure_ID','Source_Cohort','External_Cohort','Direction','Configuration','Membership_Group','Membership_Path','Membership_SHA256','Train_N','LR_Seed','s']:exact('Scope '+k,old['Scope'][k],new['Scope'][k])
  for k in ['Selected_C','Selected_Candidate_ID','Source_Threshold']:exact(k,old[k],new[k])
  # Ordered candidate validity is exact; score differences use recorded tolerances.
  oldcandpin=self.find_catalog('P6','P01_Inner_Search_Candidate_Results.json') if proc=='P01' else self.find_catalog('P7','P03/Source_Candidate_Summary.json');oc=json.loads(self.read(oldcandpin));nc=json.loads((root/'source'/repeat/'Source_Candidate_Summary.json').read_bytes());exact('Candidate count',len(oc),len(nc))
  for i,(a,b) in enumerate(zip(oc,nc)):
   for k in ['Candidate_ID','C','Eligible','Rejection_Reason']:exact('Candidate '+str(i)+' '+k,a[k],b[k])
   numerical('Candidate '+str(i)+' fold AP',a['Fold_APs'],b['Fold_APs']);numerical('Candidate '+str(i)+' mean AP',a.get('Mean_Inner_AP',a.get('Mean_Inner_Uncalibrated_AP')),b['Mean_Inner_AP'])
  for key in ['External_Master','External_Evaluation']:
   a=pd.read_csv(io.BytesIO(self.read(old[key])),dtype={'External_Row_ID':str},float_precision='round_trip',keep_default_na=False).set_index('External_Row_ID');b=pd.read_csv(new[key]['Path'],dtype={'External_Row_ID':str},float_precision='round_trip',keep_default_na=False).set_index('External_Row_ID');need(a.index.is_unique and b.index.is_unique,'Duplicate external employee');exact(key+' employee identity',sorted(a.index),sorted(b.index));b=b.loc[a.index];exact(key+' employee count',len(a),len(b))
   for k in ['Selected_C','Selected_Candidate_ID','Predicted_Class','Selected_Source_Threshold']+(['Observed_Target'] if key=='External_Evaluation' else []):exact(key+' '+k,a[k].tolist(),b[k].tolist())
   for k in ['Uncalibrated_Probability','Calibrated_Probability']:numerical(key+' '+k,a[k].to_numpy(float),b[k].to_numpy(float))
  # Verify every old/new component's actual training/calibration provenance as JSON, never load old fitted estimators.
  p6=proc=='P01';oi=json.loads(self.read(old['Original_P6_Checkpoint_Index'] if p6 else old['Component_Index']));ni=json.loads(Path(new['Component_Index']['Path']).read_bytes());expected_old={k.replace('INNER_','SEARCH_',1) if p6 and k.startswith('INNER_') else k for k in ni};exact('Complete component set',sorted(oi),sorted(expected_old));oldwarnings=[];newwarnings=[]
  for key,nentry in ni.items():
   okey=key.replace('INNER_','SEARCH_',1) if p6 and key.startswith('INNER_') else key;entry=oi[okey];commit=json.loads(self.read({'Path':entry['Attempt']+('/Commit.json' if p6 else '/commit.json'),'SHA256':entry['Commit_SHA256']}));name='Unit_Metadata.json' if p6 else 'data.json.gz';pin=next(p for p in commit['Files'] if p['Path'].replace(chr(92),'/').endswith('/'+name));blob=self.read(pin);om=json.loads(blob) if p6 else json.loads(gzip.decompress(blob))['Meta'];nm=json.loads(gzip.decompress((Path(nentry['Attempt'])/'data.json.gz').read_bytes()))['Meta']
   for k,ok in [('Parent_IDs','Parent_IDs'),('Validation_IDs','Evaluation_IDs' if p6 else 'Validation_IDs'),('Calibration_Layer','Calibration_Layer'),('Calibration_Splits','Calibration_Splits')]:exact(key+' actual '+k,om[ok],nm[k])
   exact(key+' convergence',om['Eligible_Converged'] if p6 else om['Converged'],nm['Converged']);oldwarnings.extend((w['Category'],bool(w.get('Convergence','Convergence' in w['Category']))) for w in om['Warnings']);newwarnings.extend((w['Category'],bool(w['Convergence'])) for w in nm['Warnings'])
  exact('Warning categories and convergence outcomes',sorted(oldwarnings),sorted(newwarnings))
  for am,bm in zip(old['Metrics'],new['Metrics']):
   exact('Metric stream',am['Stream'],bm['Stream']);exact('Metric evaluation scope',am['Evaluation_Scope'],bm['Evaluation_Scope'])
   for k in ['N','Positive_N','TP','FP','TN','FN','Zero_Positive_Predictions','Constant_Classification']:
    if k in am:exact('Metric '+am['Stream']+' '+k,am[k],bm[k])
   for k in ['AP','ROC_AUC','Brier','Log_Loss','MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate','Calibration_Intercept','Calibration_Slope']:
    if k not in am:continue
    av,bv=am[k],bm[k]
    if av is None or bv is None:
     exact('Undefined '+k,av,bv);exact('Undefined reason '+k,am.get('Calibration_Diagnostic_Reason') if k.startswith('Calibration_') else am.get('Undefined_Metric_Reasons'),bm.get('Calibration_Diagnostic_Reason') if k.startswith('Calibration_') else bm.get('Undefined_Metric_Reasons'));need(bool(undefined_reason(am,k)) and undefined_reason(am,k)==undefined_reason(bm,k),'Undefined metric lacks a matching explicit reason '+k)
    else:numerical('Metric '+am['Stream']+' '+k,av,bv)
  need(all(new['Technical_Checks'].values()),'Independent actual fit-isolation/preprocessing check failed');pin=self.save(repeat+'_Comparison.csv',cb(observations));result={'Status':'PASS','Original':oldpin,'Independent':done['Receipt'],'Comparison':pin,'Observed_Comparisons':len(observations),'Maximum_Absolute_Difference':max(float(r['Maximum_Absolute_Difference']) for r in observations),'Timing':'AFTER original results inspected; no claim of prospective result-blind repeat','Fresh_Process':done['Process'],'Original_States_Reused':False};self.repeats[repeat]=result;self.save(repeat+'_Comparison.json',jb(result));return result
 def experiment_coverage(self):
  for k in ['P7_INVENTORY','P9_INVENTORY','P10_INVENTORY','P11_INVENTORY']:self.bind_inventory(self.spec['Pins'][k])
  expected={r['Fit_ID'] for r in self.roles if r['Scope'] not in ['TECHNICAL_REPEAT','REUSE_EVALUATION']};need(len(expected)==98,'Frozen activated scientific scope count is not98');coverage=[];self.receipts=[]
  for phase,run,count in [('P7',self.spec['Prior']['P7_Run'],64),('P9',self.spec['Prior']['P9_Run'],8),('P10',self.spec['Prior']['P10_Run'],12),('P11',self.spec['Prior']['P11_Run'],14)]:
   pins=[{'Path':p,'SHA256':h} for p,h in self.index.items() if '/'+run+'/scopes/' in p and p.endswith('.json')];need(len(pins)==count,'Scientific receipt coverage differs '+phase)
   for pin in pins:
    r=json.loads(self.read(pin,'COMPLETED_SCIENTIFIC_SCOPE'));need(r['Status']=='VERIFIED_COMPLETE' and r['Technical_Checks'] and all(r['Technical_Checks'].values()),'Incomplete technical scope '+pin['Path']);fit=r['Scope']['Fit_Unit_ID'];need(fit in expected,'Unregistered scientific scope '+fit);r['_Receipt']=pin;self.receipts.append(r);coverage.append({'Fit_ID':fit,'Status':'EXECUTED_VERIFIED_REUSED','Historical_Frozen_Status':self.byrole[fit]['Status'],'Execution_Evidence':pin['Path'],'Execution_SHA256':pin['SHA256'],'Mode':'REUSED_NO_RETRAINING'})
  need({r['Fit_ID'] for r in coverage}==expected and len(coverage)==98,'Missing/duplicate scientific roles')
  active=json.loads(self.read(self.find_catalog('P10','Phase10_Current_Activation_Binding.json')));need(active['Activation_Status']=='TRIGGERED' and active['Activation_Control_Field']=='Activation_Status','C5 current activation conflict');self.read(active['Binding'],'CURRENT_ACTIVATION_AUTHORITY')
  for eid in ['E'+str(i).zfill(2) for i in range(1,13)]:
   path=str(self.project/'14_step5_verification'/self.spec['Prior']['P10_Run']/'reuse'/(eid+'.json'));pin=self.lookup(path);r=json.loads(self.read(pin,'REGISTERED_REUSE_EVALUATION'));need(r['Status']=='VERIFIED_COMPLETE','Reuse evaluation incomplete '+eid);r['_Receipt']=pin;r['_Evaluation_Role']=eid;self.receipts.append(r);coverage.append({'Fit_ID':eid,'Status':'REUSED_EVALUATED_VERIFIED','Historical_Frozen_Status':self.byrole[eid]['Status'],'Execution_Evidence':pin['Path'],'Execution_SHA256':pin['SHA256'],'Mode':'SAVED_PREDICTION_REUSE'})
  for repeat in ['RPT_P01','RPT_P03']:
   need(self.checks.get('P13_'+repeat,{}).get('Status')=='PASS','Independent repeat not PASS '+repeat);r=self.repeats[repeat];coverage.append({'Fit_ID':repeat,'Status':'INDEPENDENT_REPEAT_VERIFIED','Historical_Frozen_Status':self.byrole[repeat]['Status'],'Execution_Evidence':r['Comparison']['Path'],'Execution_SHA256':r['Comparison']['SHA256'],'Mode':'NEW_INDEPENDENT_FULL_PROCEDURE'})
  self.coverage=coverage;pin=self.save('Observed_Execution_Coverage.csv',cb(coverage));return {'Scientific_Scopes':98,'Principal_Outer':60,'Scientific_Full_Source':38,'Reuse_Evaluations':12,'Technical_Repeats':2,'Current_C5_Activation':'TRIGGERED','Coverage':pin,'Historical_NOT_RUN_Not_Used_To_Retrain':True}
 def metric_readback(self):
  import numpy as np,pandas as pd,importlib.util
  sys.path.insert(0,str(self.code));from phase7_metrics import evaluate,independent_core
  targets={r['Cohort']:r for r in rows(self.control('TARGET_REGISTER'))};audit=[]
  for number,r in enumerate(self.receipts,1):
   for key,evaluation in [('External_Evaluation','EXTERNAL'),('Source_Heldout','SOURCE_OUTER_HELD_OUT')]:
    if not r.get(key):continue
    f=pd.read_csv(io.BytesIO(self.read(r[key],'SAVED_EVALUATION_PREDICTIONS')),dtype={'External_Row_ID':str,'Source_Row_ID':str},float_precision='round_trip',keep_default_na=False);idcol='External_Row_ID' if key=='External_Evaluation' else 'Source_Row_ID';need(f[idcol].is_unique and f[idcol].ne('').all(),'Duplicate/empty employee IDs in '+r[key]['Path']);y=f.Observed_Target.to_numpy(int);t=float(r['Source_Threshold']);need(set(y)<={0,1},'Invalid evaluation target');need(np.all(f.Selected_Source_Threshold.to_numpy(float)==t),'Saved threshold provenance mismatch');need(np.array_equal(f.Predicted_Class.to_numpy(int),(f.Calibrated_Probability.to_numpy(float)>=t).astype(int)),'Transferred classes differ')
    if key=='External_Evaluation':
     co=r.get('Scope',{}).get('External_Cohort',r.get('Scope',{}).get('HR_Target'));co=r.get('Evaluation_Scope',{}).get('External_Cohort',co) if isinstance(r.get('Evaluation_Scope'),dict) else co
     if co not in targets:co=r.get('HR_Target')
     need(co in targets,'Cannot resolve exact external target cohort '+r['_Receipt']['Path']);target=targets[co];need(len(y)==int(target['Eligible_N']) and int(y.sum())==int(target['Positive_N']) and digest(sorted(f[idcol].tolist()))==target['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(v)) for i,v in zip(f[idcol],y)))==target['Target_ID_Label_SHA256'],'External cohort/label identity differs '+r['_Receipt']['Path'])
    for stream,column in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
     p=f[column].to_numpy(float);fresh=evaluate(y,p,t if stream=='CALIBRATED_PRINCIPAL' else None);saved=next(v for v in r['Metrics'] if v['Stream']==stream and v.get('Evaluation_Scope','EXTERNAL')==evaluation);maxdiff=0.
     for k,v in fresh.items():
      need(k in saved,'Saved metric key missing '+k)
      if v is None:need(saved[k] is None,'Undefined metric differs '+k);need(bool(undefined_reason(saved,k)),'Undefined reason missing '+k)
      elif isinstance(v,(bool,str)):need(v==saved[k],'Saved diagnostic/flag differs '+k)
      else:need(np.isclose(v,float(saved[k]),atol=1e-10,rtol=1e-8),'Saved metric differs '+k);maxdiff=max(maxdiff,abs(float(v)-float(saved[k])))
     if stream=='CALIBRATED_PRINCIPAL':
      for k,v in independent_core(y,p,t).items():need((v is None and saved[k] is None) or (v is not None and np.isclose(v,float(saved[k]),atol=1e-10,rtol=1e-8)),'Independent metric formula differs '+k)
     audit.append({'Receipt':r['_Receipt']['Path'],'Receipt_SHA256':r['_Receipt']['SHA256'],'Evaluation':evaluation,'Stream':stream,'Unique_Employees':len(y),'Prediction_Path':r[key]['Path'],'Prediction_SHA256':r[key]['SHA256'],'Maximum_Absolute_Metric_Difference':maxdiff,'Status':'PASS'})
   if number%10==0:print('Read-back verified',number,'/',len(self.receipts),flush=True)
  pin=self.save('Independent_Metric_Readback.csv',cb(audit));return {'Evaluation_Streams_Verified':len(audit),'Audit':pin,'Employee_Grain':'Unique within each registered fit/target; never stack refits as independent employees','New_Threshold_Optimization':False}
 def uncertainty_fairness(self):
  for key in ['P8_DRAWS','P8_FRAMES','HR_PROTECTED','IBM_PROTECTED','OUTER_VALIDATION','P7_SPEC','P9_SPEC','P10_SPEC']:self.control(key)
  uncertainty_files=[]
  for path,expected in self.index.items():
   if '/uncertainty/' in path or Path(path).name in ['Bootstrap_Invalid_Reasons.csv','Step5_Confidence_Intervals.csv']:
    p=self.physical(path);need(p.is_file() and sha(p)==expected,'Registered uncertainty artifact changed/missing: '+str(p));self.sources[str(p)]={'Path':str(p),'Recorded_Path':path,'SHA256':expected,'Role':'VERIFIED_SAVED_UNCERTAINTY_DEPENDENCY'};uncertainty_files.append({'Recorded_Path':path,'Actual_Path':str(p),'SHA256':expected,'Mode':'HASH_VERIFIED_NO_REESTIMATION'})
  need(uncertainty_files,'No recorded uncertainty dependency coverage');self.save('Verified_Uncertainty_Dependency_Identities.csv',cb(uncertainty_files))
  p11=self.find_catalog('P11','Step5_Confidence_Intervals.csv');f=rows(self.read(p11));bad=[r for r in f if r['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS'];need(len(f)==1344 and len(bad)==74,'Phase11 unavailable-interval identity/count differs');self.save('Preserved_74_Unavailable_Intervals.csv',cb(bad));self.intervals_pin=p11
  # Reuse exact evidence of bootstrap/sampling verification instead of re-estimating CIs.
  reused=[r for r in self.reused if r['Phase'] in [5,8,9,10,11]];need(reused,'No observed uncertainty/fairness evidence');self.save('Conditional_Uncertainty_And_Fairness_Evidence.csv',cb(reused));return {'Mode':'REUSED_HASH_VERIFIED_OBSERVED_CHECKS','Independent_Metric_Reconstruction':'Separate P13_METRIC_READBACK check','Phase11_Intervals':p11,'Unavailable_Intervals_Preserved':74,'Supplementary_Attributes':'COUNTS_ONLY; no new reference groups or directional comparisons','Decision':self.spec['Pins']['REPORTING_DECISION'],'Uncertainty':'Conditional on saved fits; overlapping15 refits descriptive, not independent samples; no recalculated intervals'}
 def lineage(self):
  def pins(obj):
   if isinstance(obj,dict):
    if isinstance(obj.get('Path'),str) and isinstance(obj.get('SHA256'),str):yield {'Path':obj['Path'],'SHA256':obj['SHA256']}
    for v in obj.values():yield from pins(v)
   elif isinstance(obj,list):
    for v in obj:yield from pins(v)
  for r in self.receipts:
   for pin in pins({k:v for k,v in r.items() if not k.startswith('_')}):self.read(pin,'SAVED_FIT_LINEAGE')
   indexpin=r.get('Component_Index',r.get('Original_P6_Checkpoint_Index'))
   if indexpin:
    index=json.loads(self.read(indexpin));p6='Original_P6_Checkpoint_Index' in r
    for entry in index.values():
     need(entry['Status']=='COMMITTED','Original component not committed');commit=json.loads(self.read({'Path':entry['Attempt']+('/Commit.json' if p6 else '/commit.json'),'SHA256':entry['Commit_SHA256']}))
     for pin in commit['Files']:
      # Hash fitted checkpoints without deserializing them.
      p=self.physical(pin['Path']);need(p.is_file() and sha(p)==pin['SHA256'],'Saved component artifact identity differs '+str(p));self.sources[str(p)]={'Path':str(p),'Recorded_Path':pin['Path'],'SHA256':pin['SHA256'],'Role':'SAVED_COMPONENT_HASH_ONLY'}
  for path,expected in self.index.items():
   name=Path(path).name
   if '/code/' in path or 'Environment' in name or 'Configuration' in name:
    p=self.physical(path);need(p.is_file() and sha(p)==expected,'Saved code/environment/configuration identity differs '+str(p));self.sources[str(p)]={'Path':str(p),'Recorded_Path':path,'SHA256':expected,'Role':'SAVED_CODE_ENVIRONMENT_CONFIGURATION_HASH'}
  for p,r in self.sources.items():need(sha(p)==r['SHA256'],'Consumed historical source changed '+p)
  pin=self.save('Consumed_Artifact_Path_Hash_Crosswalk.csv',cb(self.sources.values()));return {'Files_Rehashed_Unchanged':len(self.sources),'Crosswalk':pin,'Historical_Fitted_Estimators_Deserialized':False,'Original_Folds_And_74_Intervals_Changed':False}
 def reports(self):
  # Preserve saved aggregates; logical names map to exact approved versions.
  requested={'Step5_Primary_Transfer_Results.csv':'P8','Step5_Expanded_Transfer_Results.csv':'P8','Phase8_15_Refit_Descriptive_Summary.csv':'P8','Phase8_Source_Only_Baseline_Results.csv':'P8','Step5_Phase11_Robustness_Results.csv':'P11','Phase11_Matched_Robustness_Comparisons.csv':'P11','Step5_Transfer_Degradation_Results.csv':'P8','Step5_Strict_Expanded_Comparison.csv':'P8','Step5_Compensation_Sensitivity_Results.csv':'P9','Step5_HR_Target_Sensitivity_Results.csv':'P10','Step5_External_Calibration_Results.csv':'P8','Step5_External_Confusion_Matrices.csv':'P8','Step5_Transfer_Fairness_Results.csv':'P11','Step5_Confidence_Intervals.csv':'P11'}
  crosswalk=[];self.report_tables={}
  for logical,phase in requested.items():
   pin=self.spec['Pins']['P8_INTERVALS'] if logical=='Step5_Confidence_Intervals.csv' and phase=='P8' else self.find_catalog(phase,logical);blob=self.read(pin,'FINAL_REPORT_AGGREGATE');new=self.save('saved_results/'+phase+'_'+logical,blob,self.report);crosswalk.append({'Logical_Artifact':logical,'Actual_Path':new['Path'],'SHA256':new['SHA256'],'Mode':'REUSED_BYTE_IDENTICAL','Original_Path':pin['Path'],'Original_SHA256':pin['SHA256']});self.report_tables[logical]=rows(blob)
  # Keep each phase's conditional intervals byte-identical; do not invent a pooled CI table.
  for phase in ['P8','P9','P10']:
   pin=self.spec['Pins']['P8_INTERVALS'] if phase=='P8' else self.find_catalog(phase,'Step5_Confidence_Intervals.csv');new=self.save('saved_results/'+phase+'_Step5_Confidence_Intervals.csv',self.read(pin),self.report);crosswalk.append({'Logical_Artifact':'Step5_Confidence_Intervals.csv','Actual_Path':new['Path'],'SHA256':new['SHA256'],'Original_Path':pin['Path'],'Original_SHA256':pin['SHA256'],'Mode':'PHASE_SPECIFIC_INTERVAL_PARTITION_REUSED_BYTE_IDENTICAL','Phase':phase})
  for logical,key in [('Step5_Transfer_Analysis_Plan_v1.docx','FROZEN_PLAN'),('Step5_Input_Artifact_Manifest_v1.csv','INPUT_MANIFEST'),('Step5_Transfer_Feature_Register_v1.csv','FEATURE_REGISTER'),('Step5_Compensation_Transformation_Register_v1.csv','COMPENSATION_REGISTER'),('Step5_Target_Register_v1.csv','TARGET_REGISTER'),('Step5_Random_Seed_Register_v1.csv','SEED_REGISTER')]:
   pin=self.spec['Pins'][key];self.read(pin);crosswalk.append({'Logical_Artifact':logical,'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Mode':'VERIFIED_CURRENT_GOVERNING_VERSION'})
  for r in self.receipts:
   for logical,key in [('Step5_External_Predictions.csv','External_Evaluation'),('Step5_Source_Fitted_Compensation_Audit.csv','Audit')]:
    if r.get(key):pin=r[key];crosswalk.append({'Logical_Artifact':logical,'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Mode':'REGISTERED_PER_SCOPE_ARTIFACT','Fit_ID':r.get('_Evaluation_Role',r['Scope']['Fit_Unit_ID'])})
  self.read(self.spec['Pins']['P2_REPORT']);crosswalk.append({'Logical_Artifact':'Step5_Transfer_Input_Verification.csv','Actual_Path':self.spec['Pins']['P2_REPORT']['Path'],'SHA256':self.spec['Pins']['P2_REPORT']['SHA256'],'Mode':'PHASE2_VERIFIED_INPUT_CHECK_CROSSWALK'})
  # Use the corrected published CSV, never the superseded report.
  pin=self.pub['interpretation/Step5_Domain_Shift_Transfer_Interpretation.csv'];crosswalk.append({'Logical_Artifact':'Step5_Domain_Shift_Transfer_Interpretation.csv','Actual_Path':pin['Path'],'SHA256':pin['SHA256'],'Mode':'PUBLISHED_V4_REPORTING_SUCCESSOR'});self.save('saved_results/Step5_Domain_Shift_Transfer_Interpretation.csv',self.read(pin),self.report)
  self.crosswalk=crosswalk
  self.write_governance(False)
  self.write_narrative(False)
  return {'Required_Aggregate_Roles':len(requested),'Artifact_Crosswalk':self.save('Final_Artifact_Logical_Role_Crosswalk.csv',cb(self.crosswalk)),'Completion_Report':ref(self.report/'Step5_Transfer_Completion_Report.docx'),'Completion_Claim':'Pending all final gates, manuscript, notebook and packaging'}
 def write_governance(self,complete):
  covered={r['Fit_ID']:r for r in getattr(self,'coverage',[])};out=[]
  for original in getattr(self,'current_roles',getattr(self,'roles',[])):
   r=dict(original);fit=r['Fit_ID'];r['Historical_PrePhase13_Observed_Status']=r['Status'];r['Historical_Frozen_Status']=self.byrole[fit]['Status'] if hasattr(self,'byrole') else r['Status']
   if fit in covered:r['Status']=covered[fit]['Status'];r['Observed_Evidence_Path']=covered[fit]['Execution_Evidence'];r['Observed_Evidence_SHA256']=covered[fit]['Execution_SHA256']
   out.append(r)
  if out:
   p=self.gov/'Step5_Experiment_Register_Phase13_Observed.csv';p.write_bytes(cb(out));self.outputs[str(p)]=sha(p)
  if hasattr(self,'progress'):
   out=[dict(r) for r in self.progress];out[12]['Status']='COMPLETE_PHASE13_AND_STEP5' if complete else 'INCOMPLETE_PHASE13_FINAL_VERIFICATION';out[12]['Work_Actually_Performed']='Independent-repeat comparisons, final verification and reporting; see exact evidence-linked checks';out[12]['Substantive_Model_Execution_Status']='RPT_P01='+self.checks.get('P13_RPT_P01',{}).get('Status','NOT_RUN')+'; RPT_P03='+self.checks.get('P13_RPT_P03',{}).get('Status','NOT_RUN');out[12]['Missing_Deliverables']='; '.join(k for k in CHECKS if self.checks.get(k,{}).get('Status')!='PASS');out[12]['Next_Action']='Step6 remains outside this execution' if complete else 'Resolve exact non-PASS checks; do not rerun completed scientific procedures';out[12]['Phase13_Verification_Path']=str(self.out/'Step5_Verification_Report.csv');out[12]['Phase13_Verification_SHA256']=sha(self.out/'Step5_Verification_Report.csv');p=self.gov/'Step5_Phase_Progress_Register_Phase13_Observed.csv';p.write_bytes(cb(out));self.outputs[str(p)]=sha(p)
  changes=[{'Decision_Date':datetime.now(timezone.utc).date().isoformat(),'Record_Type':'OBSERVED_EXECUTION_NOT_NEW_METHOD_DECISION','Description':'Independent RPT_P01/RPT_P03 occurred after previous result inspection. No settings/tolerances changed. Original statuses retained as history. Published P12 v4 reporting correction retained.','Evidence_Path':str(self.out/'Step5_Verification_Report.csv'),'Evidence_SHA256':sha(self.out/'Step5_Verification_Report.csv'),'Researcher_Reporting_Decision_Date':'2026-11-12','Researcher':'Hawraa Slaiman','Supervisor_Approval_Inferred':False}];p=self.gov/'Step5_Change_and_Deviation_Register_Phase13.csv';p.write_bytes(cb(changes));self.outputs[str(p)]=sha(p);p=self.change/'Step5_Phase13_Change_Log.json';p.write_bytes(jb({'Changes':changes,'Step5_Complete':complete}));self.outputs[str(p)]=sha(p)
 def write_narrative(self,complete):
  limitations=['Supplementary HR race, Hispanic/Latino identity and citizenship are counts only by Hawraa Slaiman\'s 12 November 2026 decision, because subgroup support is limited and reference groups were not prespecified before result inspection; no supervisor approval is inferred.','The74 unavailable Phase11 confidence intervals retain their exact flags/reasons.','Bootstrap intervals condition on saved source fits and exclude source-retraining uncertainty.','The15 overlapping source refits are correlated; their spread is descriptive, not an independent-model confidence interval.','Domain differences and ablations do not prove causes of weak transfer. Measurement harmonization and HR target definitions limit comparability.','Source calibration and thresholds were transferred unchanged. Zero-positive classifications and undefined metric flags remain visible.','Technical PASS is not deployment readiness; poor prediction is not a technical implementation failure.','Both technical repeats were executed after earlier results had been inspected.','Step6 explainability and explanation-stability experiments remain outside scope.']
  lines=['Step5 Transfer Completion Report','Status: '+('COMPLETE' if complete else 'INCOMPLETE / FINAL GATES PENDING'),'Run: '+self.id,'Governing v5 SHA256: '+self.spec['Pins']['FROZEN_PLAN']['SHA256'],'Independent reproducibility']
  for repeat in ['RPT_P01','RPT_P03']:lines.append(repeat+': '+self.checks.get('P13_'+repeat,{}).get('Status','NOT_RUN')+'; '+json.dumps(self.repeats.get(repeat,{}),default=str))
  lines.append('Principal, sensitivity and fairness findings -- saved results, no new tuning')
  for name,table in getattr(self,'report_tables',{}).items():
   lines.append(name+' ('+str(len(table))+' saved rows; complete table provided beside this report)')
   if name in ['Step5_Primary_Transfer_Results.csv','Step5_Transfer_Degradation_Results.csv','Step5_Compensation_Sensitivity_Results.csv','Step5_HR_Target_Sensitivity_Results.csv','Step5_Expanded_Transfer_Results.csv','Step5_Phase11_Robustness_Results.csv','Phase11_Matched_Robustness_Comparisons.csv','Phase8_Source_Only_Baseline_Results.csv']:
    for r in table:
     if r.get('Fit_Scope','FULL_SOURCE') not in ['FULL_SOURCE','']:continue
     keep={k:v for k,v in r.items() if k in ['Procedure_ID','Evaluation_Role_ID','Direction','HR_Target','Configuration','Representation','Stream','Metric','AP','ROC_AUC','Brier','MCC','TP','FP','TN','FN','Selection_Rate','Selected_Source_Threshold','N','Positive_N','Difference','Alternative','Reference','Undefined_Metric_Reasons','Baseline','Baseline_Information','Classification_Threshold','Constant_Class','Constant_Probability','Parent_Procedure_ID','Alternative_Procedure_ID','Reference_Procedure_ID','Comparison_Parent_Evaluation_Role_ID','Fit_ID','Evaluation_Scope']};lines.append(' | '.join(k.replace('_',' ')+': '+str(v) for k,v in keep.items()))
  lines+=['Domain-shift interpretation','IBM -> HR:190/279 unseen department and60/279 unseen role categories; HR -> IBM:814/1470 unseen roles. HR -> IBM:508/1470 below source compensation minimum; IBM -> HR:1/279 above source maximum. These describe domain differences, not causal explanations. The exact published corrected interpretation is linked in the artifact crosswalk.','Limitations']+limitations+['Mandatory final checks']+[k+': '+self.checks.get(k,{}).get('Status','NOT_RUN')+' '+self.checks.get(k,{}).get('Observed',{}).get('Failure_Reason','') for k in CHECKS]
  text='\n\n'.join(lines);p=self.report/'Step5_Transfer_Completion_Report.md';p.write_text(text,encoding='utf-8');self.outputs[str(p)]=sha(p)
  h='<html><head><meta charset="utf-8"><title>Step5 completion</title><style>body{font:16px Arial;max-width:1100px;margin:32px auto;line-height:1.5;overflow-wrap:anywhere}pre{white-space:pre-wrap}</style></head><body><h1>Step5 Transfer Completion Report</h1><pre>'+html.escape(text)+'</pre></body></html>';p=self.report/'Step5_Transfer_Completion_Report.html';p.write_text(h,encoding='utf-8');self.outputs[str(p)]=sha(p)
  # Portable OOXML generation; the runtime verifies structure and content.
  doc='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join('<w:p><w:r><w:t xml:space="preserve">'+html.escape(t)+'</w:t></w:r></w:p>' for t in lines)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>'
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>');z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>');z.writestr('word/document.xml',doc)
  p=self.report/'Step5_Transfer_Completion_Report.docx';p.write_bytes(b.getvalue());self.outputs[str(p)]=sha(p)
  with zipfile.ZipFile(p) as z:need(z.testzip() is None,'Completion DOCX archive corrupt');ET.fromstring(z.read('word/document.xml'))
 def manuscript(self,pin,provenance):
  need(isinstance(pin,dict) and isinstance(provenance,dict),'Missing required updated IEEE manuscript. Supply its exact Path/SHA256 plus a provenance JSON Path/SHA256 linking frozen v5 and the saved Step5 results actually reported; no older manuscript is selected automatically.')
  blob=self.read(pin,'UPDATED_IEEE_MANUSCRIPT');z=zipfile.ZipFile(io.BytesIO(blob));ET.fromstring(z.read('word/document.xml'));p=json.loads(self.read(provenance,'MANUSCRIPT_RESULT_PROVENANCE'));need(p['Frozen_Plan']==self.spec['Pins']['FROZEN_PLAN'] and p['Contains_Step5_Results'] is True and p['Result_Sources'],'Manuscript provenance lacks exact frozen plan/results')
  allowed={(v['Path'],v['SHA256']) for group in self.spec['Prior']['Published_Aggregates'].values() for v in group}
  for source in p['Result_Sources']:
   need((source['Path'],source['SHA256']) in allowed,'Manuscript result source must be a recorded saved aggregate, not employee data or an unbound version');self.read(source,'MANUSCRIPT_REPORTED_RESULT')
  document=ET.fromstring(z.read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};text='\n'.join(''.join(t.text or '' for t in paragraph.findall('.//w:t',ns)) for paragraph in document.findall('.//w:p',ns));need(p.get('Claims'),'Missing manuscript Claims: exact Text, Source Path/SHA256, Row_Key, Column, Format and Rendered_Value are needed to verify reported values. A title/provenance boolean alone is insufficient.');verified=[];principal=set()
  for claim in p['Claims']:
   need(claim['Text'] in text,'Claim text is absent from manuscript: '+claim['Text']);need(claim['Source'] in p['Result_Sources'],'Claim source is not in the manuscript result-source list');table=rows(self.read(claim['Source'],'MANUSCRIPT_CLAIM_TABLE'));matched=[r for r in table if all(r.get(k)==str(v) for k,v in claim['Row_Key'].items())];need(len(matched)==1,'Manuscript claim has ambiguous/missing saved result row');value=matched[0][claim['Column']];rendered=format(float(value),claim['Format']);need(rendered==claim['Rendered_Value'] and rendered in claim['Text'],'Manuscript claim differs from saved result');proc=matched[0].get('Procedure_ID')
   if proc in ['P01','P02','P03','P04']:principal.add(proc)
   verified.append({'Claim_Text':claim['Text'],'Source':claim['Source'],'Row_Key':claim['Row_Key'],'Column':claim['Column'],'Saved_Value':value,'Rendered_Value':rendered,'Status':'PASS'})
  need(principal=={'P01','P02','P03','P04'},'Manuscript claim linkage must cover the four principal procedures');audit=self.save('Manuscript_Result_Claim_Verification.json',jb(verified));self.manuscript_pin=pin;self.manuscript_provenance=provenance;return {'Manuscript':pin,'Provenance':provenance,'Verified_Claims':len(verified),'Claim_Verification':audit,'Gate':'Existing updated manuscript with verified saved-result claims; no supervisor approval inferred'}
 def executed_notebook(self,path):
  p=Path(path);need(p.is_file(),'Missing exact executed Step5 notebook: '+str(p));blob=p.read_bytes();nb=json.loads(blob);need(nb.get('nbformat')==4,'Not a valid notebook');code=[c for c in nb['cells'] if c['cell_type']=='code'];executed=[c for c in code if c.get('execution_count') is not None];need(executed,'Notebook has no saved execution evidence');tokens={k:False for k in CHECKS if k not in ['P13_EXECUTED_NOTEBOOK','P13_PACKAGES']};need(all(self.checks.get(k,{}).get('Status')=='PASS' for k in tokens),'All scientific/document checks must PASS before the executed-notebook snapshot')
  for c in executed:
   text=''.join(''.join(v.get('text',[])) if isinstance(v.get('text',[]),list) else str(v.get('text','')) for v in c.get('outputs',[]))
   for k in tokens:
    if k+' PASS' in text:tokens[k]=True
  need(all(tokens.values()),'Save the current notebook after the independent-repeat comparisons and metric readback have executed, then rerun only Part B notebook/packaging cells. Missing saved outputs: '+str([k for k,v in tokens.items() if not v]));self.notebook_pin=self.save('Step5_Transfer_Development_Executed_Snapshot.ipynb',blob,self.report);return {'Snapshot':self.notebook_pin,'Original_Notebook':str(p),'Saved_Executed_Cells':len(executed),'Phase13_Observed_Output_Checks':tokens,'Earlier_Training_Not_Rerun':True}
 def packages(self):
  # Run even when an earlier mandatory check failed: preserve an explicitly incomplete package.
  other=[k for k in CHECKS if k!='P13_PACKAGES'];complete=all(self.checks.get(k,{}).get('Status')=='PASS' for k in other);self.flush();self.write_governance(complete);self.write_narrative(complete)
  for logical,path in [('Step5_Experiment_Register_v1.csv',self.gov/'Step5_Experiment_Register_Phase13_Observed.csv'),('Step5_Change_and_Deviation_Register_v1.csv',self.gov/'Step5_Change_and_Deviation_Register_Phase13.csv'),('Step5_Verification_Report.csv',self.out/'Step5_Verification_Report.csv'),('Step5_Transfer_Completion_Report.docx',self.report/'Step5_Transfer_Completion_Report.docx'),('Environment file',self.out/'Actual_Phase13_Environment.json')]:
   if path.is_file():self.crosswalk.append({'Logical_Artifact':logical,'Actual_Path':str(path),'SHA256':sha(path),'Mode':'PHASE13_VERSIONED_OUTPUT'})
  self.save('Final_Artifact_Logical_Role_Crosswalk.csv',cb(self.crosswalk));self.save('Phase13_Nonblocking_Limitations.json',jb({'Unavailable_Phase11_Intervals':74,'Counts_Only_Decision':self.spec['Pins']['REPORTING_DECISION'],'Bootstrap':'Conditional on saved fits; no source-retraining uncertainty','Overlapping_Refits':'Descriptive variation only','Repeats':'After earlier result inspection','Step6':'NOT_RUN'}))
  report=self.out/'Step5_Verification_Report.csv';self.outputs[str(report)]=sha(report);inventory=[{'Path':p,'SHA256':h,'Bytes':Path(p).stat().st_size,'Category':'PHASE13_OUTPUT'} for p,h in self.outputs.items() if Path(p).is_file()];inventory+= [{'Path':p,'SHA256':r['SHA256'],'Bytes':Path(p).stat().st_size,'Category':'EXTERNAL_DEPENDENCY_NOT_EMBEDDED'} for p,r in self.sources.items()];self.save('Final_Artifact_Inventory.csv',cb(inventory))
  stem=self.id+('_COMPLETE' if complete else '_INCOMPLETE');self.package_pins={}
  for label in ['Submission','Compact_Review']:
   candidates={p:h for p,h in self.outputs.items() if Path(p).suffix!='.zip' and not p.endswith('Executed_Snapshot.ipynb')}
   if label=='Submission' and hasattr(self,'notebook_pin'):candidates[self.notebook_pin['Path']]=self.notebook_pin['SHA256']
   # Explicitly include report aggregate files and code; exclude private per-employee repeat outputs/checkpoints.
   need(not any('/independent_repeats/' in p or p.endswith(('.joblib','.npz','.jsonl.gz')) for p in candidates),'Private repeat rows/checkpoints entered compact package')
   members=[];zp=self.out/(stem+'_'+label+'.zip')
   with zipfile.ZipFile(zp,'w',zipfile.ZIP_DEFLATED) as z:
    for p,h in sorted(candidates.items()):
     need(sha(p)==h,'Output changed before packaging '+p);base=self.report if Path(p).is_relative_to(self.report) else self.gov if Path(p).is_relative_to(self.gov) else self.change if Path(p).is_relative_to(self.change) else self.out;prefix='report/' if base==self.report else 'governance/' if base==self.gov else 'change/' if base==self.change else 'verification/';member=prefix+Path(p).relative_to(base).as_posix();z.write(p,member);members.append({'Member':member,'Original_Path':p,'SHA256':h})
    z.writestr('Review_Member_Manifest.json',jb({'Members':members,'Step5_Complete_Excluding_This_Package_Check':complete,'Package_Type':label,'Complete_Self_Contained_Reproducibility_Archive':False,'Separate_Full_Archive_Required_By_Frozen_v5':False,'Scope_Basis':'Appendix D3 requires final review package, executed notebook/environment and exact dependency identities; no separate full-data/checkpoint ZIP is mandated.','Excluded':'Employee-level inputs/predictions/protected records, fitted checkpoints, previous ZIPs and unrelated runs. Submission additionally includes the executed notebook when verified.'}))
   with zipfile.ZipFile(zp) as z:
    need(z.testzip() is None,'ZIP corrupt');manifest_sha=hb(z.read('Review_Member_Manifest.json'))
    for r in members:need(hb(z.read(r['Member']))==r['SHA256'],'Archive member hash mismatch '+r['Member'])
   self.package_pins[label]=ref(zp);self.save(zp.name+'.seal.json',jb({'Archive':ref(zp),'Member_Count':len(members),'Manifest_SHA256':manifest_sha,'Seal_Scope':'Archive SHA256 and independently verified member SHA256; seal excluded from its own archive'}))
  return {'Packages':self.package_pins,'Completion_Candidate':complete,'Compact_Review_Employee_Records_And_Checkpoints':False,'Prior_ZIPs_Embedded':False,'Original_Evidence_Modified':False}
 def finish(self):
  self.flush();complete=all(self.checks.get(k,{}).get('Status')=='PASS' for k in CHECKS);failures={k:v for k,v in self.checks.items() if v['Status']!='PASS'};notrun=[k for k in CHECKS if k not in self.checks];receipt={'Phase13_Complete':complete,'Step5_Complete':complete,'Mandatory_Checks':self.checks,'Not_Run':notrun,'Failures_And_Blockers':failures,'Repeat_Statuses':{r:self.checks.get('P13_'+r,{}).get('Status','NOT_RUN') for r in ['RPT_P01','RPT_P03']},'Packages':getattr(self,'final_packages',getattr(self,'package_pins',{})),'Verification_Report':ref(self.out/'Step5_Verification_Report.csv'),'Report':ref(self.report/'Step5_Transfer_Completion_Report.docx') if (self.report/'Step5_Transfer_Completion_Report.docx').is_file() else None,'Inventory':getattr(self,'final_inventory',ref(self.out/'Final_Artifact_Inventory.csv') if (self.out/'Final_Artifact_Inventory.csv').is_file() else None),'Step6_Executed':False,'Nonblocking_Limitations':{'Unavailable_Intervals':74,'Supplementary_Attributes':'COUNTS_ONLY','Conditional_Uncertainty':'Excludes source retraining','Source_Refits':'Overlapping, not independent','Repeat_Timing':'After earlier result inspection'},'Corrective_Action':'Resolve each failed check using its exact reason. Supply missing final deliverable bindings or save notebook outputs where requested. Preserve completed repeats; do not rerun successful training.' if not complete else 'Step5 verified complete; no Step6 execution authorized here.'};pin=self.save('Phase13_Final_Receipt_'+uuid.uuid4().hex[:8]+'.json',jb(receipt));print(json.dumps(receipt,indent=2,default=str));print('FINAL RECEIPT:',pin);print('STOP: Step6 NOT RUN.');return receipt
 def seal_final_delivery(self):
  """After package check is observed, snapshot the final report/check states and verify final archives."""
  complete=all(self.checks.get(k,{}).get('Status')=='PASS' for k in CHECKS)
  if not hasattr(self,'crosswalk'):self.crosswalk=[]
  # Preserve the already evidence-linked draft reports/registers in their original paths.
  previous_report=self.report;self.report=self.report/'final_release';self.gov=self.gov/'final_release';self.change=self.change/'final_release'
  for p in [self.report,self.gov,self.change]:p.mkdir(parents=True,exist_ok=False)
  if (previous_report/'saved_results').is_dir():
   for p in (previous_report/'saved_results').iterdir():
    if p.is_file():self.save('saved_results/'+p.name,p.read_bytes(),self.report)
  self.flush();self.write_governance(complete);self.write_narrative(complete)
  for p in list(self.outputs):
   if Path(p).is_file() and Path(p).suffix!='.zip':self.outputs[p]=sha(p)
  self.outputs[str(self.out/'Step5_Verification_Report.csv')]=sha(self.out/'Step5_Verification_Report.csv')
  current=[]
  for row in self.crosswalk:
   r=dict(row)
   if r.get('Actual_Path') in self.outputs:r['SHA256']=self.outputs[r['Actual_Path']]
   current.append(r)
  if hasattr(self,'manuscript_pin'):current.append({'Logical_Artifact':'Updated IEEE manuscript','Actual_Path':self.manuscript_pin['Path'],'SHA256':self.manuscript_pin['SHA256'],'Mode':'EXACT_UPDATED_RESULT_LINKED_MANUSCRIPT'})
  if hasattr(self,'notebook_pin'):current.append({'Logical_Artifact':'Executed Step5 notebook','Actual_Path':self.notebook_pin['Path'],'SHA256':self.notebook_pin['SHA256'],'Mode':'SAVED_EXECUTED_SNAPSHOT'})
  replacements={'Step5_Experiment_Register_v1.csv':self.gov/'Step5_Experiment_Register_Phase13_Observed.csv','Step5_Change_and_Deviation_Register_v1.csv':self.gov/'Step5_Change_and_Deviation_Register_Phase13.csv','Step5_Transfer_Completion_Report.docx':self.report/'Step5_Transfer_Completion_Report.docx','Step5_Verification_Report.csv':self.out/'Step5_Verification_Report.csv'}
  current=[r for r in current if r['Logical_Artifact'] not in replacements]
  current += [{'Logical_Artifact':logical,'Actual_Path':str(path),'SHA256':sha(path),'Mode':'FINAL_VERSIONED_RELEASE'} for logical,path in replacements.items() if path.is_file()]
  self.save('Final_Artifact_Logical_Role_Crosswalk_Final.csv',cb(current))
  coverage=[{'Requirement_ID':'V5_P'+str(r['Paragraph_Index']),'Exact_Frozen_Text':r['Exact_Text'],'Source_Path':r['Source']['Path'],'Source_SHA256':r['Source']['SHA256'],'Status':'ALL_MANDATORY_FINAL_CHECKS_PASS' if complete else 'FINAL_REQUIREMENT_COVERAGE_INCOMPLETE','Mandatory_Check_Report':str(self.out/'Step5_Verification_Report.csv'),'Mandatory_Check_Report_SHA256':sha(self.out/'Step5_Verification_Report.csv')} for r in self.spec['Requirement_Extracts']];self.save('Phase13_Requirement_Completion_Crosswalk.csv',cb(coverage))
  inventory=[{'Path':p,'SHA256':h,'Bytes':Path(p).stat().st_size,'Scope':'FINAL_OUTPUT'} for p,h in self.outputs.items() if Path(p).suffix!='.zip'];inventory+=[{'Path':p,'SHA256':r['SHA256'],'Bytes':Path(p).stat().st_size,'Scope':'EXTERNAL_DEPENDENCY_NOT_EMBEDDED'} for p,r in self.sources.items()];self.save('Final_Artifact_Inventory_Final.csv',cb(inventory));self.final_inventory=ref(self.out/'Final_Artifact_Inventory_Final.csv')
  self.final_packages={}
  for label in ['Submission','Compact_Review']:
   selected={p:h for p,h in self.outputs.items() if Path(p).suffix!='.zip' and not p.endswith('.seal.json') and not p.endswith('Executed_Snapshot.ipynb')}
   for k in ['FROZEN_PLAN','EXPERIMENT_REGISTER','INPUT_MANIFEST','FEATURE_REGISTER','COMPENSATION_REGISTER','TARGET_REGISTER','SEED_REGISTER','CHANGE_REGISTER','D0_ENVIRONMENT','D0_MODEL_CONFIG']:
    pin=self.spec['Pins'][k];physical=self.physical(pin['Path'])
    if physical.is_file() and sha(physical)==pin['SHA256']:selected[str(physical)]=pin['SHA256']
   if label=='Submission':
    if hasattr(self,'notebook_pin'):selected[self.notebook_pin['Path']]=self.notebook_pin['SHA256']
    if hasattr(self,'manuscript_pin'):selected[self.manuscript_pin['Path']]=self.manuscript_pin['SHA256']
   path=self.out/(self.id+('_COMPLETE' if complete else '_INCOMPLETE')+'_Final_'+label+'.zip');members=[]
   with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED) as z:
    for i,(p,h) in enumerate(sorted(selected.items())):
     need(sha(p)==h,'Final output/dependency changed before sealing '+p);name='files/'+str(i).zfill(4)+'_'+Path(p).name;z.write(p,name);members.append({'Member':name,'Original_Path':p,'SHA256':h})
    manifest=jb({'Members':members,'Package_Type':label,'Step5_Complete':complete,'Scope':'Curated submission/review with exact external dependency crosswalk; not a full-data/checkpoint reproducibility archive','Private_Employee_Artifacts_Embedded':False if label=='Compact_Review' else 'No employee data files; executed notebook may contain saved outputs','Previous_ZIPs_Embedded':False,'Final_Publication_Receipt_Is_External_To_Avoid_Circular_Hashes':True});z.writestr('Review_Member_Manifest.json',manifest)
   with zipfile.ZipFile(path) as z:
    need(z.testzip() is None,'Final ZIP corrupt')
    for r in members:need(hb(z.read(r['Member']))==r['SHA256'],'Final archive member differs '+r['Member'])
   seal=self.save(path.name+'.seal.json',jb({'Archive':ref(path),'Manifest_SHA256':hb(manifest),'Members_Verified':len(members),'Status':'PASS','Noncircular':True}));self.final_packages[label]={'Archive':ref(path),'Seal':seal}
  # Validate originals again, including the unavailable interval file.
  for p,r in self.sources.items():need(sha(p)==r['SHA256'],'Historical source changed before final release '+p)
  self.save('Final_Delivery_Binding.json',jb({'Final_Archives':self.final_packages,'Final_Inventory':self.final_inventory,'All_Checks_Pass':complete,'Final_Report':ref(self.report/'Step5_Transfer_Completion_Report.docx'),'Final_Verification_Report':ref(self.out/'Step5_Verification_Report.csv'),'Historical_Inputs_Unchanged':True}));return self.final_packages
