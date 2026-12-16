"""Saved S10 prediction evaluation and paired conditional employee uncertainty only."""
from s10_governance import *
import numpy as np
import pandas as pd
PROB=['AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope','AP_skill']
CLASS=['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate']

def reason(m,k):return m.get('Undefined_Metric_Reasons',{}).get(k,m.get('Calibration_Diagnostic_Reason','') if k.startswith('Calibration_') else 'Undefined class denominator')
def calculate(owner,y,p,t):
 r=owner.K.metrics(y,p,t,owner.M.diagnostic);r['AP_skill']=r['AP']-r['Prevalence'];return r

def evaluate_unit(o,uid,fit,fitpin):
 done=o.result/'units'/uid/'S10_Unit_Completion.json'
 if done.exists():
  r=obj(pin(done));need(r['Status']=='PASS' and r['Binding']==o.binding,'Existing S10 completion binding differs');[read(p) for p in r['Required_Artifacts']];print(uid,'verified completed evaluation reused; no fitting',flush=True);return pin(done)
 lock=obj(fit['Prediction_Lock']);need(lock['External_Outcomes_Read'] is False and lock['Predictions']==fit['Predictions'],'Prediction lock not verified before label join');rr=rows(read(fit['Predictions']));need(len(rr)==2*len(o.XE),'Master prediction row count differs');t=o.external_target;f=pd.read_csv(io.BytesIO(o.get(o.inputs[o.external_domain+'_'+o.u['Configuration']],'EXTERNAL_OUTCOME_JOIN')),dtype=str,keep_default_na=False,usecols=['Row_ID',t['Target']]).set_index('Row_ID');y=f[t['Target']];y=y[y.ne('')].map(lambda v:int(float(v)));need(len(y)==int(t['Eligible_N']) and int(y.sum())==int(t['Positive_N']) and o.R.digest(sorted(y.items()))==t['Target_ID_Label_SHA256'],'External eligible target identity differs');ids=[i for i in o.XE.index if i in y.index];need(len(ids)==len(set(ids))==len(y),'External eligible IDs mismatch');yy=[int(y.loc[i]) for i in ids];cut=float(lock['Source_Selected_Threshold']);panel={};joined=[];metrics=[];reliability=[]
 for stream in ['RAW','CALIBRATED']:
  ss=[r for r in rr if r['Probability_Stream']==stream];need([r['Row_ID'] for r in ss]==list(o.XE.index),'Locked prediction order/unique keys differ');by={r['Row_ID']:r for r in ss};p=[float(by[i]['Probability']) for i in ids];need(all(float(r['Threshold'])==cut and int(r['Predicted_Class'])==int(float(r['Probability'])>=cut) for r in ss),'Transferred threshold changed');m=calculate(o,yy,p,cut if stream=='CALIBRATED' else None);ind=o.M.independent_core(yy,p,cut)
  for key in ['AP','ROC_AUC','Brier','Log_Loss']+(['TP','TN','FP','FN','MCC'] if stream=='CALIBRATED' else []):need((m[key] is None and ind[key] is None) or np.isclose(m[key],ind[key],rtol=1e-10,atol=1e-10),'Independent metric reconstruction differs '+key)
  for i in ids:joined.append({**by[i],'Outcome':int(y.loc[i]),'Population':'EXTERNAL_ELIGIBLE','Eligible':True,'Target_Register_SHA256':o.inputs['TARGET_REGISTER']['SHA256']})
  panel['NEW_'+stream]={'IDs':ids,'Y':yy,'P':p,'Threshold':cut,'Stream':stream,'Domain':o.external_domain,'Evidence':fit['Predictions']}
  for k in PROB+(CLASS+['TP','TN','FP','FN'] if stream=='CALIBRATED' else []):metrics.append({**o.common(),'Probability_Stream':stream,'Metric':k,'Value':m.get(k),'Undefined_Reason':reason(m,k) if m.get(k) is None else '','Eligible_N':len(ids),'Positive_N':sum(yy),'Prevalence':m['Prevalence'],'Transferred_Threshold':cut if stream=='CALIBRATED' else None,'Zero_Positive_Predictions':m.get('Zero_Positive_Predictions'),'Constant_Classification':m.get('Constant_Classification'),'Prediction_Evidence':fit['Predictions']})
  for b in o.M.reliability(yy,p):reliability.append({**o.common(),'Probability_Stream':stream,**b})
 # Reuse same-target source-rank parent predictions, never refit the parent.
 pp=o.parent['Fit']['Master_Predictions'];pr=rows(read(pp));parentcut=float(obj(o.parent['Fit']['Threshold'])['Source_Selected_Threshold'])
 for stream in ['RAW','CALIBRATED']:
  by={r['Row_ID']:r for r in pr if r['Probability_Stream']==stream};need(set(ids)<=set(by),'Parent prediction coverage missing');panel['PARENT_'+stream]={'IDs':ids,'Y':yy,'P':[float(by[i]['Probability']) for i in ids],'Threshold':parentcut,'Stream':stream,'Domain':o.external_domain,'Evidence':pp}
 # Primary LR sensitivity binding comes from the exact verified Phase9 aggregate rows and prediction pins.
 representation={'RAW_MONTHLY':'raw','TRANSDUCTIVE_PERCENTILE':'transductive'}[o.u['Compensation']];configuration={'STRICT':'Strict','EXPANDED':'Expanded'}[o.u['Configuration']]
 for stream,oldstream,col in [('RAW','RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability'),('CALIBRATED','CALIBRATED_PRINCIPAL','Calibrated_Probability')]:
  hits=[r for r in o.lrrows if r['Source_Domain']==o.u['Source_Domain'] and r['Configuration']==configuration and r['Representation']==representation and r['Stream']==oldstream and r['Fit_Scope']=='FULL_SOURCE'];need(len(hits)==1,'Missing/ambiguous registered LR sensitivity comparator '+uid+'/'+stream);r=hits[0];need(int(r['N'])==len(ids) and r['Source_Cohort']==('IBM' if o.u['Source_Domain']=='IBM' else 'HR_Primary'),'LR sensitivity target/cohort mismatch');ep={'Path':r['Saved_Predictions_Path'],'SHA256':r['Saved_Predictions_SHA256']};lr=rows(o.get(ep,'LR_SENSITIVITY_'+r['Procedure_ID']+'_'+stream));need(len(lr)==len(ids) and {z['External_Row_ID'] for z in lr}==set(ids),'LR employee coverage differs');by={z['External_Row_ID']:z for z in lr};need(all(int(float(by[i]['Observed_Target']))==int(y.loc[i]) for i in ids),'LR outcomes/employee identities differ');lrp=[float(by[i][col]) for i in ids];lrcut=float(r['Selected_Source_Threshold']);m=calculate(o,yy,lrp,lrcut if stream=='CALIBRATED' else None)
  for k in ['AP','ROC_AUC','Brier','Log_Loss']+(['MCC','TP','TN','FP','FN'] if stream=='CALIBRATED' else []):
   expected=r.get(k);need((m[k] is None and expected in ['',None]) or (m[k] is not None and np.isclose(m[k],float(expected),rtol=1e-10,atol=1e-10)),'Saved LR sensitivity metric mismatch '+k)
  panel['LR_'+stream]={'IDs':ids,'Y':yy,'P':lrp,'Threshold':lrcut,'Stream':stream,'Domain':o.external_domain,'Evidence':ep,'Procedure_ID':r['Procedure_ID']}
 j=table(o.predictions/uid/'Evaluation_Joined_Predictions.csv',joined);mp=table(o.result/'units'/uid/'S10_Unit_Metrics.csv',metrics);rp=table(o.result/'units'/uid/'S10_Unit_Reliability.csv',reliability);ppin=immutable(o.out/'private'/'evaluation'/(uid+'.json.gz'),gzip.compress(jb({'Analysis_Label':LABEL,'Unit':o.u,'Panels':panel,'Fitting_Receipt':fitpin,'Binding':o.binding}),mtime=0))
 checks={'FITTING_AND_STOPPING_ISOLATION':fit['Audit'],'PREDICTIONS_LOCKED_BEFORE_OUTCOMES':fit['Prediction_Lock'],'SOURCE_CALIBRATION_AND_MCC_THRESHOLD':fit['Threshold'],'METRIC_RECONSTRUCTION':mp,'PAIRED_PARENT_AND_LR_IDENTITIES':ppin,'CHECKPOINT_AND_RELOAD':'Verified during fitting; required artifacts pinned'}
 completion=save(done,{'Analysis_Label':LABEL,'Status':'PASS','Unit':o.u,'Binding':o.binding,'Fitting_Receipt':fitpin,'Metrics':mp,'Reliability':rp,'Paired_Evaluation':ppin,'Checks':checks,'Required_Artifacts':[fitpin,j,mp,rp,ppin],'Uncertainty':'PENDING_S10_PAIRED_BOOTSTRAP','New_Candidate_Searches':0});print(uid,'fitting and evaluation complete',json.dumps(completion),flush=True);return completion

def uncertainty(o,max_new_chunks=None):
 o.runtime();o.verify_release();units=[]
 for uid in o.active:
  p=o.result/'units'/uid/'S10_Unit_Completion.json';need(p.is_file(),'Activated unit not yet verified: '+uid);r=obj(pin(p));o.unit(uid);need(r['Status']=='PASS' and r['Binding']==o.binding,'Unit failed/stale '+uid);[read(z) for z in r['Required_Artifacts']];d=obj(r['Paired_Evaluation']) if not r['Paired_Evaluation']['Path'].endswith('.gz') else json.loads(gzip.decompress(read(r['Paired_Evaluation'])));units.append((uid,d,r,pin(p)))
 U=load(o.dependency(o.roles['UNCERTAINTY_IMPLEMENTATION'],'s10_released_uncertainty.py'),'s10_released_uncertainty');frames=o.jget(o.roles['SAVED_EMPLOYEE_FRAMES'],'SAVED_EMPLOYEE_FRAMES');ip=o.roles['SAVED_BOOTSTRAP_INDICES'];b=o.get(ip,'SAVED_BOOTSTRAP_INDICES')
 with np.load(io.BytesIO(b),allow_pickle=False) as archive:indices={d:archive[d].copy() for d in frames}
 for _,d,_,_ in units:
  for panel in d['Panels'].values():need(len(panel['IDs'])==len(frames[panel['Domain']]) and set(panel['IDs'])==set(frames[panel['Domain']]),'Exact paired employee frame differs')
 check=U.draw_plan(frames);need((U.SEED,U.DRAWS,U.MIN_VALID)==(542,2000,1900) and all(np.array_equal(indices[d],check['Indices'][d]) for d in frames),'Frozen draw identity mismatch');data={uid:d for uid,d,r,p in units};estimands=[]
 for uid,d,r,p in units:
  for stream in ['RAW','CALIBRATED']:
   for metric in PROB+(CLASS if stream=='CALIBRATED' else []):
    for kind in ['ESTIMATE','MINUS_SOURCE_RANK_PARENT','MINUS_MATCHED_LR_SENSITIVITY']:estimands.append({**{k:d['Unit'][k] for k in ['Procedure_ID','Family_Code','Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope','Parent_Procedure_ID']},'Estimand_ID':uid+'|'+stream+'|'+kind+'|'+metric,'Unit_ID':uid,'Stream':stream,'Kind':kind,'Metric':metric,'Unit_Evidence':p})
 points={};values={e['Estimand_ID']:[] for e in estimands};invalid=defaultdict(Counter)
 def evaluate_draw(draw=None):
  calculated={};answer={}
  for uid,d in data.items():
   for role,p in d['Panels'].items():
    mapping={i:j for j,i in enumerate(p['IDs'])};drawn=p['IDs'] if draw is None else [frames[p['Domain']][int(j)] for j in indices[p['Domain']][draw]];need(set(drawn)<=set(mapping),'Bootstrap pairing frame differs');ix=[mapping[i] for i in drawn];y=np.asarray(p['Y'],int)[ix];prob=np.asarray(p['P'],float)[ix];calculated[(uid,role)]=calculate(o,y,prob,p['Threshold'] if p['Stream']=='CALIBRATED' else None)
  for e in estimands:
   m=calculated[(e['Unit_ID'],'NEW_'+e['Stream'])];a=m.get(e['Metric']);b=None;why=reason(m,e['Metric']) if a is None else ''
   if e['Kind']!='ESTIMATE':
    role='PARENT_' if e['Kind']=='MINUS_SOURCE_RANK_PARENT' else 'LR_';ref=calculated[(e['Unit_ID'],role+e['Stream'])];b=ref.get(e['Metric']);why+='; '+reason(ref,e['Metric']) if b is None else ''
   v=None if a is None or (e['Kind']!='ESTIMATE' and b is None) else float(a if e['Kind']=='ESTIMATE' else a-b);answer[e['Estimand_ID']]={'Value':v,'Reason':why if v is None else ''}
  return answer
 points=evaluate_draw();identity=digest({'Units':[p for _,_,_,p in units],'Draws':ip,'Estimands':estimands,'S10_Config':o.config,'Code':o.cfg['Code']});chunks=[];new_chunks=0
 for start in range(0,2000,25):
  dest=o.out/'private'/'bootstrap'/('draws_%04d.json.gz'%start);cp=dest.with_name(dest.name+'_COMMIT.json')
  if cp.exists():
   c=obj(pin(cp));need(c['Identity']==identity and c['Start']==start,'Incompatible bootstrap checkpoint');records=json.loads(gzip.decompress(read(c['Data'])));need([r['Draw'] for r in records]==list(range(start,start+25)),'Draw range mismatch');print('Reused S10 bootstrap draws',start,'to',start+24,flush=True)
  else:
   if max_new_chunks is not None and new_chunks>=max_new_chunks:return {'Status':'INCOMPLETE','New_Chunks':new_chunks,'Next_Draw':start,'S10_Complete':False,'No_Fitting':True}
   need(not dest.exists(),'Uncommitted S10 bootstrap file exists; inspect and preserve exact file');records=[]
   for draw in range(start,start+25):records.append({'Draw':draw,'Values':evaluate_draw(draw)});print('S10 paired bootstrap',draw+1,'/2000; no refitting',flush=True)
   dp=immutable(dest,gzip.compress(jb(records),mtime=0));save(cp,{'Status':'COMMITTED','Identity':identity,'Start':start,'Data':dp});new_chunks+=1
  chunks.append(pin(cp))
  for row in records:
   need(set(row['Values'])==set(values),'Missing bootstrap estimand')
   for eid,r in row['Values'].items():values[eid].append(r['Value']);invalid[eid].update([r['Reason']] if r['Value'] is None else [])
 result=[];reasons=[]
 for e in estimands:
  eid=e['Estimand_ID'];result.append({**e,**U.interval(values[eid],points[eid]['Value']),'Point_Undefined_Reason':points[eid]['Reason'],'Delta_Definition':e['Kind'],'Uncertainty':'Employee bootstrap conditional on fixed source models; no retraining uncertainty','Draw_Identity':ip})
  reasons.extend({'Estimand_ID':eid,'Invalid_Draws':n,'Reason':why} for why,n in invalid[eid].items())
 ci=table(o.result/'Supplementary_Nonlinear_S10_Confidence_Intervals.csv',result);ir=table(o.result/'S10_Bootstrap_Invalid_Reasons.csv',reasons);complete=save(o.out/'S10_Bootstrap_Completion.json',{'Analysis_Label':LABEL,'Status':'PASS','Identity':identity,'Draws':2000,'Seed':542,'Minimum_Valid':1900,'Draw_Indices':ip,'Frames':o.roles['SAVED_EMPLOYEE_FRAMES'],'Confidence_Intervals':ci,'Invalid_Reasons':ir,'Chunks':chunks,'Unavailable_Intervals':sum(r['Interval_Status']!='REPORTED' for r in result),'New_Model_Fits':0,'No_Redraw':True});o.mark('S10_UNCERTAINTY','PASS',{'Completion':complete});return complete
