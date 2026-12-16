"""Saved-result bootstrap and prospective C5 decision. No predictive fits here."""
from phase7_common import *
from phase8_metrics import PROB,CLASS,metrics
from phase8_uncertainty import EvaluationUncertainty
import types

class CompensationUncertainty(EvaluationUncertainty):
 def __init__(self,owner):
  self.o=types.SimpleNamespace(out=owner.out,identity=owner.identity,u=owner.u,p5_binding=owner.p5_binding,save=owner.save,save_table=owner.save_table,private=owner.private,frozen_metrics=owner.met,spec={'Modules':{'phase8_metrics':owner.delivery_spec['Modules']['phase8_metrics']}})
  self.owner=owner;self.u=owner.u;self.cache={};self.draw=-1;self.panels={};self.estimands=[];self.callbacks={};self.masks={};self.callbacks_metric={}
  frames=json.loads(owner.extra('P8_FRAMES'));frames={d:tuple(v) for d,v in frames.items()};need(set(frames)=={'IBM','HR'},'Both original bootstrap employee frames required')
  raw=owner.extra('P8_DRAWS');z=np.load(io.BytesIO(raw),allow_pickle=False);indices={d:z[d].astype(int) for d in frames};z.close();expected=self.u.draw_plan(frames)
  for d,ids in frames.items():need(tuple(sorted(ids))==ids and indices[d].shape==(2000,len(ids)) and np.array_equal(indices[d],expected['Indices'][d]),'Incompatible saved Phase8 draw identities '+d)
  # Use the saved Phase8 arrays. Verification generation above is never substituted.
  self.plan={**expected,'Frames':frames,'Indices':indices};self.drawpin=owner.delivery_spec['Extra_Controls']['P8_DRAWS'];self.o.frames=frames
  owner.save('uncertainty/Phase8_Draw_Identity_Reuse.json',jb({'Frames':owner.delivery_spec['Extra_Controls']['P8_FRAMES'],'Indices':self.drawpin,'Seed':542,'Draws':2000,'Minimum_Valid':1900,'Paired_Multiplicities':'Shared exact saved employees for every comparison','Uncertainty':'Conditional on fixed full-source fits; no outer-refit variation estimated here'}))
  self.build_panels();self.build_estimands();self.point={eid:fn(frames) for eid,fn in self.callbacks.items()};need(len(self.estimands)==400,'Required12 absolute panels and8 matched contrasts,20 metrics per role/pair')
  owner.save('uncertainty/Estimand_Register.csv',csvbytes(self.estimands));owner.save('uncertainty/Point_Components.json.gz',gzip.compress(jb(self.point),mtime=0),private=True)
 def build_panels(self):
  u=self.u;adapter=self;parent=u.SavedPanel
  class CachedPanel(parent):
   def metric(self,fit,drawn_ids,callback):
    key=(self.panel_key,fit,adapter.draw)
    if key not in adapter.cache:
     def once(y,p,pred):
      t=self.rows[fit][next(iter(self.rows[fit]))][2] if self.stream=='CALIBRATED_PRINCIPAL' else None
      adapter.cache[key]=metrics(y,p,t,adapter.owner.met.diagnostic);return 0.
     _,reason=parent.metric(self,fit,drawn_ids,once)
     if key not in adapter.cache:adapter.cache[key]={'Undefined_Metric_Reasons':{callback.metric_name:reason},'_all_invalid':reason}
    r=adapter.cache[key];value=r.get(callback.metric_name)
    return (float(value),'') if value is not None else (None,r.get('_all_invalid') or r.get('Undefined_Metric_Reasons',{}).get(callback.metric_name,'Undefined required metric'))
  for s in self.owner.allscopes:
   pid=s['Procedure_ID'];f=self.owner.frames_data[(pid,'EXTERNAL')];domain=s['External_Domain'];need(set(f.index)==set(self.o.frames[domain]),'Saved bootstrap frame differs from evaluation cohort')
   for stream,column in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
    rows={'FULL_SOURCE':{str(i):(int(r.Observed_Target),float(getattr(r,column)),float(r.Selected_Source_Threshold)) for i,r in f.iterrows()}};key=(pid,'FULL_SOURCE','EXTERNAL',stream);targetkey=f.Evaluation_Target_Version.iloc[0]
    panel=CachedPanel(domain,self.o.frames[domain],('FULL_SOURCE',),rows,'external',targetkey);panel.panel_key=key;panel.stream=stream;self.panels[key]=panel
 def build_estimands(self):
  for s in self.owner.allscopes:
   pid=s['Procedure_ID']
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    p=self.panel(pid,'FULL_SOURCE','EXTERNAL',stream)
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):
     self.add('MEAN',pid,'FULL_SOURCE','EXTERNAL',stream,metric,p);self.estimands[-1].update(Configuration=s['Configuration'],Representation=s['Representation'],Parent_Procedure_ID=s['Parent_Procedure_ID'])
     if pid.startswith('C'):
      self.add('PAIRED',pid,'FULL_SOURCE','EXTERNAL',stream,metric,p,self.panel(s['Parent_Procedure_ID'],'FULL_SOURCE','EXTERNAL',stream),'Sensitivity minus '+s['Parent_Procedure_ID']);self.estimands[-1].update(Configuration=s['Configuration'],Representation=s['Representation'],Parent_Procedure_ID=s['Parent_Procedure_ID'])

def c5_status(rows,expected=8):
 qualified=any(r.get('AP_Trigger') is True or r.get('Brier_Trigger') is True or r.get('Fairness_Trigger') is True for r in rows)
 if qualified:return 'TRIGGERED'
 if len(rows)!=expected or any(not r.get('AP_Brier_Complete') or r.get('Missing_Required_Evidence') for r in rows):return 'INDETERMINATE'
 return 'NOT_TRIGGERED'

def disparity(y,classes,groups):
 counts={};tpr={}
 for g in ['F','M']:
  mask=np.asarray(groups)==g;pos=int(sum(np.asarray(y)[mask]==1));neg=int(sum(np.asarray(y)[mask]==0));counts[g+'_Positive_N']=pos;counts[g+'_Negative_N']=neg
  tpr[g]=float(np.mean(np.asarray(classes)[mask&(np.asarray(y)==1)])) if pos else None
 supported=all(v>=20 for v in counts.values());signed=tpr['F']-tpr['M'] if supported else None
 return {**counts,'Female_TPR':tpr['F'],'Male_TPR':tpr['M'],'Signed_Female_Minus_Male_TPR':signed,'Support_Status':'SUPPORTED' if supported else 'NOT_ASSESSABLE_INSUFFICIENT_SUPPORT'}

def run_c5(o):
 rows=[];accesspath=o.out/'C5_Result_Access_Record.json'
 if not accesspath.is_file():atomic(accesspath,jb({'First_C5_Result_Access_UTC':utc(),'Frozen_Trigger_Preexisting':True,'Plan_SHA256':o.delivery_spec['Plan_SHA256'],'No_New_Decision_From_Observed_Results':True}))
 access=json.loads(accesspath.read_bytes());o.public.append(str(accesspath));protected={}
 for domain in ['IBM','HR']:
  raw=o.extra(domain+'_PROTECTED');f=pd.read_csv(io.BytesIO(raw),dtype=str,keep_default_na=False,encoding='utf-8-sig');need({'Row_ID','Sex_Gender_Category','Attrition'}<=set(f.columns) and f.Row_ID.is_unique,'Protected record schema/IDs invalid '+domain);protected[domain]=f.set_index('Row_ID')
 for s in o.scopes:
  cid=s['Procedure_ID'];pid=s['Parent_Procedure_ID'];a=o.frames_data[(cid,'EXTERNAL')].sort_index();b=o.frames_data[(pid,'EXTERNAL')].loc[a.index];p=protected[s['External_Domain']];need(set(a.index)<=set(p.index),'Missing protected employees forC5 '+cid);p=p.loc[a.index]
  need(set(p.Sex_Gender_Category)=={'F','M'} and np.array_equal(pd.to_numeric(p.Attrition).to_numpy(int),a.Observed_Target.to_numpy(int)),'Protected join labels/categories conflict '+cid)
  aa=disparity(a.Observed_Target.to_numpy(int),a.Predicted_Class.to_numpy(int),p.Sex_Gender_Category.to_numpy());bb=disparity(b.Observed_Target.to_numpy(int),b.Predicted_Class.to_numpy(int),p.Sex_Gender_Category.to_numpy())
  am=o.metrics_df[o.metrics_df.Procedure_ID.eq(cid)&o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].iloc[0];bm=o.metrics_df[o.metrics_df.Procedure_ID.eq(pid)&o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].iloc[0]
  ap=float(am.AP-bm.AP);brier=float(am.Brier-bm.Brier);valid=bool(np.isfinite([ap,brier]).all());supported=aa['Support_Status']=='SUPPORTED';delta=float(aa['Signed_Female_Minus_Male_TPR']-bb['Signed_Female_Minus_Male_TPR']) if supported else None
  ar=o.receipts[cid];br=o.parents[pid];row={'Procedure_ID':cid,'Parent_Procedure_ID':pid,'Direction':s['Direction'],'Configuration':s['Configuration'],'Representation':s['Representation'],'N':len(a),'Paired_Employee_IDs_SHA256':digest(a.index.tolist()),'Pair_Label_SHA256':digest(sorted((i,int(y)) for i,y in a.Observed_Target.items())),
   'Sensitivity_AP':float(am.AP),'Parent_AP':float(bm.AP),'Signed_AP_Change':ap,'Absolute_AP_Change':abs(ap),'AP_Trigger':bool(abs(ap)>=.02) if valid else None,'Sensitivity_Brier':float(am.Brier),'Parent_Brier':float(bm.Brier),'Signed_Brier_Change':brier,'Absolute_Brier_Change':abs(brier),'Brier_Trigger':bool(abs(brier)>=.01) if valid else None,'AP_Brier_Complete':valid,
   'Parent_Signed_Female_Minus_Male_TPR':bb['Signed_Female_Minus_Male_TPR'],'Sensitivity_Signed_Female_Minus_Male_TPR':aa['Signed_Female_Minus_Male_TPR'],'Signed_Disparity_Change':delta,'Absolute_Disparity_Change':abs(delta) if supported else None,'Fairness_Trigger':bool(abs(delta)>=.05) if supported else None,'Fairness_Assessability':aa['Support_Status'],**{k:v for k,v in aa.items() if k not in ['Signed_Female_Minus_Male_TPR','Support_Status']},'Sensitivity_Threshold':ar['Source_Threshold'],'Parent_Threshold':br['Source_Threshold'],
   'Sensitivity_Predictions_Path':ar['External_Evaluation']['Path'],'Sensitivity_Predictions_SHA256':ar['External_Evaluation']['SHA256'],'Parent_Predictions_Path':br['External_Evaluation']['Path'],'Parent_Predictions_SHA256':br['External_Evaluation']['SHA256'],'Protected_Path':o.delivery_spec['Extra_Controls'][s['External_Domain']+'_PROTECTED']['Path'],'Protected_SHA256':o.delivery_spec['Extra_Controls'][s['External_Domain']+'_PROTECTED']['SHA256'],'Missing_Required_Evidence':'',**access}
  row['Trigger_Reasons']=';'.join(k for k in ['AP_Trigger','Brier_Trigger','Fairness_Trigger'] if row[k] is True);rows.append(row)
 overall=c5_status(rows);o.gate_status=overall
 for row in rows:row['Overall_C5_Status']=overall;row['Interpretation']='Prospective practical screen only; not significance, equivalence or fairness pass/fail'
 o.gate_df=pd.DataFrame(rows);o.save_table('Step5_Conditional_Extension_Gate.csv',o.gate_df,'result')
 extension=[copyrow for copyrow in o.allroles if copyrow['Fit_ID'] in ['I'+str(i).zfill(2) for i in range(1,9)]+['E'+str(i).zfill(2) for i in range(5,13)]];need(len(extension)==16,'Complete registeredI01-I08/E05-E12 carry-forward missing')
 o.extension=[{**r,'Activation_Status':overall,'Phase9_Execution':'NOT_RUN','Next_Phase':'10','Required_If_Triggered':True,'Extension_Rule':'Any qualifying pair activates entire predefined16-role scope;8newHRsource fits+8IBMprediction reuse evaluations'} for r in extension];o.save_table('Phase10_Conditional_Extension_Carry_Forward.csv',pd.DataFrame(o.extension),'governance')
 need(overall!='INDETERMINATE','C5 required evidence is incomplete; no silent no-trigger')
 return {'Pairs_Assessed':len(rows),'Overall_Status':overall,'Supported_Fairness_Pairs':sum(r['Fairness_Assessability']=='SUPPORTED' for r in rows),'Unsupported_Fairness_Explicit':sum(r['Fairness_Assessability']!='SUPPORTED' for r in rows),'Carried_Registered_Roles':16,'Extension_Executed':False}
