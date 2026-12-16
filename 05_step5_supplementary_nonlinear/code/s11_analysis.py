"""Registered saved-prediction fairness statistics. No fitting APIs."""
from s11_core import *
import numpy as np
GM=['Mean_Probability','Selection_Rate','TPR','FPR','Precision','Specificity','Brier','AP']
DM=['Selection_Rate_Difference','TPR_Difference','FPR_Difference','Selection_Rate_Ratio']
LEVELS={'Sex_Gender_Category':['F','M'],'Age_Group':['18-29','30-39','40-49','50+']}
REF={'Sex_Gender_Category':'M','Age_Group':'30-39'}
def tier(pos,neg):return 'COUNTS_ONLY' if min(pos,neg)<10 else 'STRONG_INSTABILITY_WARNING' if min(pos,neg)<20 else 'EXPLORATORY_20_EACH'
def age_check(v):
 if str(v).strip()=='':return None
 x=float(v);need(math.isfinite(x) and x.is_integer() and x>=18,'Unregistered/noninteger/missing age handling requires documented resolution: '+str(v));return '18-29' if x<=29 else '30-39' if x<=39 else '40-49' if x<=49 else '50+'
def metric_reason(metric,pos,neg,n):
 if not n:return 'No drawn eligible heldout rows'
 if metric=='TPR' and not pos:return 'Undefined subgroup denominator: zero positive outcomes'
 if metric in ['FPR','Specificity'] and not neg:return 'Undefined subgroup denominator: zero negative outcomes'
 return 'Metric-specific undefined result'

def align(o):
 # Selection manifest must already exist before any protected rows/new subgroup metrics.
 manifest=obj(o.selection_manifest);need(manifest['Before_New_Subgroup_Metrics'] is True,'Selection manifest missing');access=o.out/'S11_Subgroup_Result_Access.json';save(access,{'Analysis_Label':LABEL,'New_Audit_Start_UTC':o.started['UTC'],'Selection_Manifest':o.selection_manifest,'Earlier_External_Results_Already_Existed':True,'No_Retrospective_Claim_Of_Blindness':True});protected={};diagnostic=[];panels={};binding=[]
 for d,p in o.protectedpins.items():
  rr=rows(o.get(p,'PROTECTED_'+d));need(len(rr)==len({r['Row_ID'] for r in rr}),'Duplicate protected IDs '+d);by={r['Row_ID']:r for r in rr};need(set(o.targets[d])<=set(by),'Missing protected employee records '+d)
  for attr,levels in LEVELS.items():
   counts=Counter(by[i].get(attr,'') for i in o.targets[d]);unknown={k:v for k,v in counts.items() if k not in levels};diagnostic.append({'Domain':d,'Attribute':attr,'Eligible_Unique_N':len(o.targets[d]),'Missing_N':counts.get('',0),'Unknown_N':sum(v for k,v in unknown.items() if k),'Unknown_Values':unknown,'Protected':p})
  for i in o.targets[d]:
   r=by[i];need(binary(r['Attrition'])==o.targets[d][i],'Protected outcome/ID mismatch '+d);expected=age_check(r['Age']);need(expected==r['Age_Group'],'Registered precomputed Age_Group differs from integer-year approved bands; no correction performed')
  protected[d]=by
 dp=table(o.result/'S11_Protected_Missing_Unknown_Coverage.csv',diagnostic);need(not any(r['Missing_N'] or r['Unknown_N'] for r in diagnostic),'Missing/unregistered protected categories: see '+dp['Path']+'; supply governing handling or corrected binding. No employees dropped.')
 for scope in o.scope:
  proc=scope['Procedure_ID'];ev=scope['Evidence'];d='HR' if scope['External_Target']=='HR_PRIMARY' else 'IBM';rr=rows(o.get(scope['Predictions'],'SELECTED_EXTERNAL_PREDICTIONS_'+proc));cut=scope['Source_Selected_Threshold'];nl=proc.startswith(('CB','LG'))
  if nl:
   done=o.jget(ev['Completion'],'SELECTED_NL_COMPLETION_'+proc);need(done['Status']=='PASS','Selected NL incomplete');done=o.jget(done['Source_Receipt'],'SELECTED_INHERITED_NL_'+proc) if done['Origin']=='INHERITED_S7_VERIFIED' else done;need(done['Unit']['Unit_ID']==proc+'_FULL' and all(c['Status']=='PASS' for c in done['Checks']),'Selected NL technical identity failed');fit=o.jget(ev['Fitting_Receipt'],'SELECTED_NL_FITTING_'+proc);need(float(o.jget(ev['Threshold'],'SOURCE_THRESHOLD_'+proc)['Source_Selected_Threshold'])==cut,'Source cutoff provenance differs');lock=o.jget(fit['Prediction_Lock'],'PREDICTION_LOCK_'+proc);need(lock['External_Outcomes_Read'] is False,'NL original prediction lock invalid');master=rows(o.get(ev['Master'],'EXTERNAL_MASTER_'+proc));r=[x for x in rr if x.get('Probability_Stream')=='CALIBRATED' and x.get('Population') in ['EXTERNAL','EXTERNAL_HR_PRIMARY_ELIGIBLE']];mb={x['Row_ID']:x for x in master if x['Probability_Stream']=='CALIBRATED'};a=[]
   for x in r:
    i=x['Row_ID'];need(x['Procedure_ID']==proc and x['Unit_ID']==proc+'_FULL' and x['Configuration']==scope['Configuration'] and x['Fit_Scope']=='FULL_SOURCE' and x.get('Compensation')=='SOURCE_RANK','NL role identity differs '+proc);need(all(x.get(k)==scope[k] for k in ['Source_Target','External_Target']),'NL source/external target differs');
    if 'Fairness_Branch' in x:need(x['Fairness_Branch']=='AWARE' and x['Compensation_Representation']=='SOURCE_RANK' and x['Source_Target_Version']==scope['Source_Target'] and x['External_Target_Version']==scope['External_Target'],'S8 target-version/aware binding differs')
    need(i in mb and all(x[k]==mb[i][k] for k in ['Probability','Threshold','Predicted_Class']),'Joined NL predictions changed locked values');a.append((i,binary(x['Outcome']),finite(x['Probability'],'calibrated probability'),finite(x['Threshold'],'source threshold'),int(x['Predicted_Class'])))
  else:
   o.get(ev['Selected_Procedure'],'LR_SOURCE_SELECTED_PROCEDURE_'+proc);o.get(ev['Threshold'],'LR_THRESHOLD_EVIDENCE_'+proc);o.get(ev['Calibration'],'LR_CALIBRATION_EVIDENCE_'+proc);master=rows(o.get(ev['Master'],'LR_EXTERNAL_MASTER_'+proc));mb={x['External_Row_ID']:x for x in master};a=[]
   for x in rr:
    i=x['External_Row_ID'];co='IBM' if d=='IBM' else 'HR_Primary';t=next(t for t in o.targetrows if t['Cohort']==co);need(x['Evaluation_Target_Version']==co+'::'+t['Target']+'::'+o.inputs['TARGET_REGISTER']['SHA256'],'LR target-version mismatch');need(x['Procedure_ID']==proc and x['Fit_Unit_ID']==proc and x['Fit_Scope']=='FULL_SOURCE' and x['Configuration']=={'STRICT':'Strict','EXPANDED':'Expanded'}[scope['Configuration']] and x['Compensation_Representation']=='source_rank' and x['Prediction_Comparison']=='>=','LR role/stream/operator differs '+proc);need(i in mb and all(x[k]==mb[i][k] for k in ['Calibrated_Probability','Selected_Source_Threshold','Predicted_Class']),'LR join changed locked probabilities');a.append((i,binary(x['Observed_Target']),finite(x['Calibrated_Probability'],'calibrated LR probability'),finite(x['Selected_Source_Threshold'],'source cutoff'),int(x['Predicted_Class'])))
  ids=[r[0] for r in a];need(len(a)==len(set(ids))==len(o.targets[d])==scope['External_N'] and set(ids)==set(o.targets[d]),'Wrong eligible/duplicate employees '+proc);need(all(o.targets[d][i]==y and 0<=p<=1 and t==cut and c==int(p>=t) for i,y,p,t,c in a),'Outcome/positive-class/threshold reconstruction mismatch '+proc)
  a.sort(key=lambda r:r[0]);panels[proc]={'Meta':scope,'Domain':d,'Rows':[{'Row_ID':i,'Y':y,'P':p,'Pred':c,'Sex_Gender_Category':protected[d][i]['Sex_Gender_Category'],'Age_Group':protected[d][i]['Age_Group']} for i,y,p,t,c in a]};binding.append({'Procedure_ID':proc,'Unique_N':len(ids),'Positive_N':sum(y for _,y,_,_,_ in a),'Predicted_Positive_N':sum(c for _,_,_,_,c in a),'Threshold':cut,'Calibrated_Class_Orientation':1,'Prediction_Pin':scope['Predictions'],'Protected_Pin':o.protectedpins[d],'Target_Pin':o.inputs['TARGET_REGISTER'],'Eligible_ID_Set_SHA256':digest(sorted(ids))})
 for nl,lr in o.chosen:
  need(panels[nl]['Domain']==panels[lr]['Domain'] and all(a[k]==b[k] for a,b in zip(panels[nl]['Rows'],panels[lr]['Rows']) for k in ['Row_ID','Y','Sex_Gender_Category','Age_Group']),'Matched NL/LR employees or protected definitions differ');need(all(panels[nl]['Meta'][k]==panels[lr]['Meta'][k] for k in ['Configuration','Compensation','Source_Target','External_Target']),'Matched comparator scope differs')
 supp=[]
 for attr in ['RaceDesc','HispanicLatino','CitizenDesc']:
  need(all(attr in protected['HR'][i] for i in o.targets['HR']),'Missing supplementary HR attribute '+attr);counts=defaultdict(list)
  for i in o.targets['HR']:counts[protected['HR'][i][attr]].append(i)
  for raw,ids in sorted(counts.items()):supp.append({'Domain':'HR','HR_Target':'PRIMARY','Attribute':attr,'Recorded_Category':raw,'Display_Category':raw if raw else 'MISSING_RECORDED_CATEGORY','Unique_N':len(ids),'Positive_N':sum(o.targets['HR'][i] for i in ids),'Negative_N':sum(1-o.targets['HR'][i] for i in ids),'Reporting':'COUNTS_ONLY_NO_RATES_NO_REFERENCES','Decision':o.cfg['Reporting_Decision'],'Protected':o.protectedpins['HR']})
 table(o.result/'S11_HR_Supplementary_Counts_Only.csv',supp);alignment=table(o.result/'S11_Prediction_Protected_Alignment.csv',binding);data=immutable(o.out/'private'/'S11_Aligned_Panels.json.gz',gzip.compress(jb({'Binding':o.binding,'Panels':panels,'Chosen_Pairs':o.chosen}),mtime=0));o.panels=panels;o.panelpin=data;save(o.out/'S11_Alignment_Receipt.json',{'Analysis_Label':LABEL,'Status':'PASS','Binding':o.binding,'Panels':data,'Alignment':alignment,'Protected_Coverage':dp,'New_Predictive_Fits':0});return {'Panels':data,'Alignment':alignment,'Cells':len(panels),'Unique_Cohort_Employees':{d:len(y) for d,y in o.targets.items()},'No_Employees_Dropped':True}

class Statistics:
 def __init__(self,o):
  self.o=o;self.panels={pid:o.panels[pid] for pid in sorted(o.panels)};self.support={}
  for pid,panel in self.panels.items():
   for attr,levels in LEVELS.items():
    for level in levels:
     rr=[r for r in panel['Rows'] if r[attr]==level];pos=sum(r['Y'] for r in rr);neg=len(rr)-pos;self.support[(pid,attr,level)]={'Unique_N':len(rr),'Positive_N':pos,'Negative_N':neg,'Predicted_Positive_N':sum(r['Pred'] for r in rr),'TP':sum(r['Pred'] and r['Y']==1 for r in rr),'FP':sum(r['Pred'] and r['Y']==0 for r in rr),'TN':sum(not r['Pred'] and r['Y']==0 for r in rr),'FN':sum(not r['Pred'] and r['Y']==1 for r in rr),'Support_Tier':tier(pos,neg)}
 def values(self,draws=None):
  group={};disparity={}
  for pid,panel in self.panels.items():
   by={r['Row_ID']:r for r in panel['Rows']};drawn=list(by) if draws is None else draws[panel['Domain']];need(set(drawn)<=set(by),'Bootstrap employee frame mismatch')
   for attr,levels in LEVELS.items():
    for level in levels:
     key=(pid,attr,level);support=self.support[key];rr=[by[i] for i in drawn if by[i][attr]==level];n=len(rr);pos=sum(r['Y'] for r in rr);neg=n-pos
     if support['Support_Tier']=='COUNTS_ONLY':group[key]={m:self.o.U.valid_estimate(None,reason='Original support below10 in either class; counts-only') for m in GM};continue
     if not n:group[key]={m:self.o.U.valid_estimate(None,reason='No drawn eligible heldout rows') for m in GM};continue
     y=np.array([r['Y'] for r in rr]);p=np.array([r['P'] for r in rr]);pred=np.array([r['Pred'] for r in rr],bool);bundle=self.o.group_metrics(y,p,pred);group[key]={m:self.o.U.valid_estimate(bundle[m],reason=metric_reason(m,pos,neg,n)) for m in GM}
    for level in levels:
     if level==REF[attr]:continue
     a=group[(pid,attr,level)];b=group[(pid,attr,REF[attr])];dd={}
     for name,m in [('Selection_Rate_Difference','Selection_Rate'),('TPR_Difference','TPR'),('FPR_Difference','FPR'),('Selection_Rate_Ratio','Selection_Rate')]:
      av,bv=a[m]['Value'],b[m]['Value'];v=None if av is None or bv is None or (name.endswith('Ratio') and bv==0) else av/bv if name.endswith('Ratio') else av-bv;why='Zero reference selection rate' if name.endswith('Ratio') and bv==0 else a[m]['Reason']+'; '+b[m]['Reason'];dd[name]=self.o.U.valid_estimate(v,{'Group':av,'Reference':bv},why)
     disparity[(pid,attr,level)]=dd
  result={}
  for key,values in group.items():
   pid,attr,level=key
   for metric,value in values.items():result['|'.join(['GROUP',pid,attr,level,metric])]=value
  for key,values in disparity.items():
   pid,attr,level=key
   for metric,value in values.items():result['|'.join(['DISPARITY',pid,attr,level,metric])]=value
  for nl,lr in self.o.chosen:
   for kind,collection,metrics in [('GROUP',group,GM),('DISPARITY',disparity,DM)]:
    for attr,levels in LEVELS.items():
     for level in levels:
      if kind=='DISPARITY' and level==REF[attr]:continue
      for metric in metrics:
       a=collection[(nl,attr,level)][metric];b=collection[(lr,attr,level)][metric];v=None if a['Value'] is None or b['Value'] is None else a['Value']-b['Value'];result['|'.join(['PAIRED_'+kind,nl,attr,level,metric])]=self.o.U.valid_estimate(v,{'Nonlinear':a['Value'],'LR':b['Value']},a['Reason']+'; '+b['Reason'])
  return result
 def definitions(self):
  result=[]
  for eid in self.values():
   kind,pid,attr,level,metric=eid.split('|');meta=self.panels[pid]['Meta'];parent=next((lr for nl,lr in self.o.chosen if nl==pid),'') if kind.startswith('PAIRED') else '';s=self.support[(pid,attr,level)];ref=self.support[(pid,attr,REF[attr])];suppressed=s['Support_Tier']=='COUNTS_ONLY' or ('DISPARITY' in kind and ref['Support_Tier']=='COUNTS_ONLY');result.append({'Estimand_ID':eid,'Kind':kind,**{k:meta[k] for k in ['Procedure_ID','Family','Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope','Selected_Weighting']},'Matched_LR':parent,'Probability_Stream':'CALIBRATED','Attribute':attr,'Group':level,'Reference_Group':REF[attr],'Metric':metric,'Original_Group_Support':s['Support_Tier'],'Original_Reference_Support':ref['Support_Tier'],'Counts_Only_Suppressed':suppressed,'Strong_Instability_Warning':s['Support_Tier']=='STRONG_INSTABILITY_WARNING' or ('DISPARITY' in kind and ref['Support_Tier']=='STRONG_INSTABILITY_WARNING'),'Definition':'Nonlinear minus matched LR signed disparity; negative is not automatically reduced absolute disparity' if kind=='PAIRED_DISPARITY' and not metric.endswith('Ratio') else 'Nonlinear minus matched LR subgroup metric/ratio' if kind.startswith('PAIRED') else 'Subgroup minus reference; selection-rate ratio is subgroup/reference' if kind=='DISPARITY' else 'Subgroup metric','Equalized_Odds_Component':'TPR' if metric=='TPR_Difference' else 'FPR' if metric=='FPR_Difference' else '', 'Prediction':meta['Predictions'],'Protected':self.o.protectedpins[self.panels[pid]['Domain']]})
  return result

def points(o):
 stats=Statistics(o);est=stats.values();defs=stats.definitions();support=[]
 for (pid,attr,level),s in stats.support.items():
  need(s['TP']+s['FN']==s['Positive_N'] and s['TN']+s['FP']==s['Negative_N'] and s['TP']+s['FP']==s['Predicted_Positive_N'] and sum(s[k] for k in ['TP','TN','FP','FN'])==s['Unique_N'],'Subgroup confusion reconstruction failed');support.append({**o.panels[pid]['Meta'],'Attribute':attr,'Group':level,'Reference_Group':REF[attr],**s,'Warning':'Counts only; no group metrics or intervals' if s['Support_Tier']=='COUNTS_ONLY' else 'Strong instability; not certification' if s['Support_Tier']=='STRONG_INSTABILITY_WARNING' else 'Exploratory estimates only; not certification'})
 for pid,panel in o.panels.items():
  for attr in LEVELS:need(sum(s['Unique_N'] for (p,a,l),s in stats.support.items() if p==pid and a==attr)==len(panel['Rows']),'Groups do not partition employees')
 # Independent scalar/count reconstruction, including tied-score AP and paired signed changes.
 reconstructed={}
 for (pid,attr,level),support_ in stats.support.items():
  rr=[r for r in o.panels[pid]['Rows'] if r[attr]==level];n=len(rr);pos=support_['Positive_N'];neg=support_['Negative_N'];tp=support_['TP'];fp_=support_['FP'];predpos=support_['Predicted_Positive_N']
  if support_['Support_Tier']=='COUNTS_ONLY':vv={m:None for m in GM}
  else:
   ap=0.
   for score in sorted({r['P'] for r in rr},reverse=True):
    at=sum(r['Y'] for r in rr if r['P']==score);selected=[r for r in rr if r['P']>=score];ap+=(at/pos if pos else 0.)*(sum(r['Y'] for r in selected)/len(selected))
   vv={'Mean_Probability':sum(r['P'] for r in rr)/n,'Selection_Rate':predpos/n,'TPR':tp/pos if pos else None,'FPR':fp_/neg if neg else None,'Precision':tp/predpos if predpos else 0.,'Specificity':support_['TN']/neg if neg else None,'Brier':sum((r['P']-r['Y'])**2 for r in rr)/n,'AP':ap}
  for metric,value in vv.items():reconstructed['|'.join(['GROUP',pid,attr,level,metric])]=value
 for eid in est:
  kind,pid,attr,level,metric=eid.split('|')
  if kind=='DISPARITY':
   gm='Selection_Rate' if metric.startswith('Selection_Rate') else metric.split('_')[0];a=reconstructed['|'.join(['GROUP',pid,attr,level,gm])];b=reconstructed['|'.join(['GROUP',pid,attr,REF[attr],gm])];reconstructed[eid]=None if a is None or b is None or metric.endswith('Ratio') and b==0 else a/b if metric.endswith('Ratio') else a-b
 for eid in est:
  kind,pid,attr,level,metric=eid.split('|')
  if kind.startswith('PAIRED_'):
   lr=next(lr for nl,lr in o.chosen if nl==pid);base=kind.removeprefix('PAIRED_');a=reconstructed['|'.join([base,pid,attr,level,metric])];b=reconstructed['|'.join([base,lr,attr,level,metric])];reconstructed[eid]=None if a is None or b is None else a-b
 for eid,value in reconstructed.items():need((value is None and est[eid]['Value'] is None) or value is not None and est[eid]['Value'] is not None and abs(value-est[eid]['Value'])<=1e-12,'Independent metric/disparity reconstruction differs '+eid)
 reconstruction=save(o.out/'S11_Metric_Reconstruction.json',{'Analysis_Label':LABEL,'Checked_Estimands':len(reconstructed),'Tolerance':1e-12,'Tied_AP_And_Scalar_Count_Formula_Reconstruction':True,'Status':'PASS','Binding':o.binding})
 allrows=[{**d,'Point_Estimate':est[d['Estimand_ID']]['Value'],'Undefined_Reason':est[d['Estimand_ID']]['Reason']} for d in defs];sp=table(o.result/'Supplementary_Nonlinear_S11_Subgroup_Support.csv',support);fp=table(o.result/'Supplementary_Nonlinear_S11_Fairness_Results.csv',[r for r in allrows if not r['Kind'].startswith('PAIRED')]);cp=table(o.result/'Supplementary_Nonlinear_S11_Disparity_Comparisons.csv',[r for r in allrows if r['Kind'].startswith('PAIRED')]);ep=table(o.result/'S11_Estimand_Register.csv',defs);o.stats=stats;o.estimands=defs;o.pointvalues=est;save(o.out/'S11_Point_Analysis_Receipt.json',{'Analysis_Label':LABEL,'Status':'PASS','Binding':o.binding,'Panels':o.panelpin,'Support':sp,'Fairness':fp,'Comparisons':cp,'Estimands':ep,'New_Predictive_Fits':0});return {'Support':sp,'Fairness':fp,'Comparisons':cp,'Estimands':ep,'Reconstruction':reconstruction,'Registered_Estimand_N':len(defs),'Absolute_Change_Matrix_Added':False}

def bootstrap(o,limit=None):
 frame=o.jget(o.cfg['Employee_Frames'],'SAVED_EMPLOYEE_FRAMES');b=o.get(o.cfg['Employee_Draws'],'SAVED_EMPLOYEE_DRAWS')
 with np.load(io.BytesIO(b),allow_pickle=False) as z:indices={d:z[d].copy() for d in frame}
 expected=o.U.draw_plan(frame);need(all(np.array_equal(indices[d],expected['Indices'][d]) for d in frame),'Frozen employee draw identities differ');frame={d:list(v) for d,v in expected['Frames'].items()}
 for pid,p in o.panels.items():need(set(frame[p['Domain']])=={r['Row_ID'] for r in p['Rows']},'Fairness bootstrap frame differs '+pid)
 identity=digest({'Binding':o.binding,'Panels':o.panelpin,'Estimands':o.estimands,'Environment':o.envhash,'Indices':o.cfg['Employee_Draws']});allvalues={e['Estimand_ID']:[] for e in o.estimands};invalid=defaultdict(Counter);new=0;chunks=[]
 for start in range(0,2000,25):
  dest=o.out/'private'/'bootstrap'/('draws_%04d.json.gz'%start);commit=dest.with_name(dest.name+'_COMMIT.json')
  if commit.exists():
   c=obj(pin(commit));need(c['Identity']==identity and c['Start']==start,'Incompatible bootstrap checkpoint');records=json.loads(gzip.decompress(read(c['Data'])));need([r['Draw'] for r in records]==list(range(start,start+25)),'Checkpoint draw indices differ');print('Reused S11 fairness draws',start,'to',start+24,flush=True)
  else:
   if limit is not None and new>=limit:return {'Complete':False,'Committed_Through_Draw':start,'New_Chunks':new,'Next_Action':'Rerun same bootstrap cell; no predictive fitting'}
   need(not dest.exists(),'Uncommitted draw payload exists; preserve and diagnose '+str(dest));records=[]
   for draw in range(start,start+25):
    ids={d:[frame[d][int(j)] for j in indices[d][draw]] for d in frame};v=o.stats.values(ids);records.append({'Draw':draw,'Values':{eid:{'Value':r['Value'],'Reason':r['Reason']} for eid,r in v.items()}})
   dp=immutable(dest,gzip.compress(jb(records),mtime=0));save(commit,{'Analysis_Label':LABEL,'Status':'COMMITTED','Identity':identity,'Start':start,'Data':dp});new+=1;print('S11 fairness bootstrap committed',start+25,'/2000; zero predictive fits',flush=True)
  chunks.append(pin(commit))
  for r in records:
   need(set(r['Values'])==set(allvalues),'Bootstrap estimand coverage mismatch')
   for eid,x in r['Values'].items():allvalues[eid].append(x['Value']);invalid[eid].update([x['Reason']] if x['Value'] is None else [])
 result=[];reasons=[]
 for e in o.estimands:
  eid=e['Estimand_ID'];summary=o.U.interval(allvalues[eid],o.pointvalues[eid]['Value']);summary['Registered_Interval_Status']=summary['Interval_Status']
  if e['Counts_Only_Suppressed']:need(summary['Valid_Draws']==0 and summary['Point_Estimate'] is None,'Counts-only suppression violated');summary['Interval_Status']='SUPPRESSED_COUNTS_ONLY'
  result.append({**e,**summary,'Point_Undefined_Reason':o.pointvalues[eid]['Reason'],'Original_Sample_Support_Fixed':True,'Resample_Support_Threshold_Added':False});reasons.extend({'Estimand_ID':eid,'Invalid_Draws':n,'Reason':why} for why,n in invalid[eid].items())
 ci=table(o.result/'Supplementary_Nonlinear_S11_Confidence_Intervals.csv',result);na=[r for r in result if r['Interval_Status']!='REPORTED'];npin=table(o.result/'Supplementary_Nonlinear_S11_Unavailable_Intervals.csv',na);rp=table(o.result/'S11_Invalid_Draw_Reasons.csv',reasons);done=save(o.out/'S11_Bootstrap_Completion.json',{'Analysis_Label':LABEL,'Status':'PASS','Identity':identity,'Binding':o.binding,'Seed':542,'Draws':2000,'Minimum_Valid':1900,'No_Redraw':True,'Frames':o.cfg['Employee_Frames'],'Draw_Indices':o.cfg['Employee_Draws'],'Chunks':chunks,'Intervals':ci,'Unavailable':npin,'Invalid_Reasons':rp,'Available_N':len(result)-len(na),'Unavailable_N':len(na),'Original_Step5_Unavailable':74,'Original_74_Changed':False,'New_Predictive_Fits':0});return {'Complete':True,'Completion':done,'Available_N':len(result)-len(na),'Unavailable_N':len(na)}
