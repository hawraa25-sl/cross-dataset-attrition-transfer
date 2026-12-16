from phase7_common import *
from phase8_metrics import PROB,CLASS,metrics
from phase8_uncertainty import EvaluationUncertainty
from phase11_fairness import GM,DM,LEVELS,REF
import types

class Phase11Uncertainty(EvaluationUncertainty):
 def __init__(self,o):
  self.owner=o;self.o=types.SimpleNamespace(out=o.out,identity=o.identity,u=o.u,p5_binding=o.p5_binding,save=o.save,save_table=lambda name,df:o.save_table('Phase11_New_Confidence_Intervals.csv' if name=='Step5_Confidence_Intervals.csv' else name,df),private=o.private,frozen_metrics=o.met,spec={'Modules':{'phase8_metrics':o.delivery_spec['Modules']['phase8_metrics']}});self.u=o.u;self.cache={};self.draw=-1;self.panels={};self.estimands=[];self.callbacks={};self.callbacks_metric={};self.masks={}
  frames=json.loads(o.extra('P8_FRAMES'));frames={d:tuple(v) for d,v in frames.items()};z=np.load(io.BytesIO(o.extra('P8_DRAWS')),allow_pickle=False);expected=self.u.draw_plan(frames);self.plan=expected
  for d in frames:need(np.array_equal(z[d],expected['Indices'][d]),'Saved primary employee draws differ');self.plan['Indices'][d]=z[d].astype(int)
  z.close();self.drawpin=o.delivery_spec['Extra_Controls']['P8_DRAWS'];self.o.frames=frames;self.build_panels();self.build_estimands();self.build_fairness_estimands();need(len(self.estimands)==1264,'Registered uncertainty matrix incomplete');self.point={k:fn(frames) for k,fn in self.callbacks.items()};o.save('uncertainty/Estimand_Register.csv',csvbytes(self.estimands));o.save('uncertainty/Point_Components.json.gz',gzip.compress(jb(self.point),mtime=0),private=True);o.save('uncertainty/Draw_Identity_Reuse.json',jb({'Frames':o.delivery_spec['Extra_Controls']['P8_FRAMES'],'Indices':self.drawpin,'Seed':542,'Draws':2000,'Minimum_Valid':1900,'Group_Sampling':'Ordinary external employees; same branch/group multiplicities; no subgroup stratification or redraw','Source_Retraining_Uncertainty':False}))
 def build_panels(self):
  parent=self.u.SavedPanel;adapter=self
  class Cached(parent):
   def metric(self,fit,ids,callback):
    key=(self.panel_key,self.stream,adapter.draw)
    if key not in adapter.cache:
     def once(y,p,pred):
      t=self.rows[fit][next(iter(self.rows[fit]))][2] if self.stream=='CALIBRATED_PRINCIPAL' else None;adapter.cache[key]=metrics(y,p,t,adapter.owner.met.diagnostic);return 0.
     _,reason=parent.metric(self,fit,ids,once)
     if key not in adapter.cache:adapter.cache[key]={'Undefined_Metric_Reasons':{callback.metric_name:reason}}
    r=adapter.cache[key];value=r.get(callback.metric_name);return (float(value),'') if value is not None else (None,r.get('Undefined_Metric_Reasons',{}).get(callback.metric_name,'Undefined statistic'))
  for s in self.owner.analysis_scopes:
   pid=s['Procedure_ID'];f=self.owner.frames_data[(pid,'EXTERNAL')];domain=s['External_Domain'];need(set(f.index)==set(self.plan['Frames'][domain]),'Uncertainty employee cohort mismatch')
   for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
    rr={'FULL_SOURCE':{i:(int(r.Observed_Target),float(getattr(r,col)),float(r.Selected_Source_Threshold)) for i,r in f.iterrows()}};p=Cached(domain,self.plan['Frames'][domain],('FULL_SOURCE',),rr,'external',f.Evaluation_Target_Version.iloc[0]);p.panel_key=(pid,'FULL_SOURCE','EXTERNAL',stream);p.stream=stream;self.panels[p.panel_key]=p
 def build_estimands(self):
  for s in self.owner.scopes:
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    a=self.panel(s['Procedure_ID'],'FULL_SOURCE','EXTERNAL',stream);b=self.panel(s['Parent_Procedure_ID'],'FULL_SOURCE','EXTERNAL',stream)
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):
     self.add('MEAN',s['Procedure_ID'],'FULL_SOURCE','EXTERNAL',stream,metric,a);self.estimands[-1].update(Domain='ROBUSTNESS',Configuration=s['Configuration'])
     self.add('PAIRED',s['Procedure_ID'],'FULL_SOURCE','EXTERNAL',stream,metric,a,b,'Registered procedure minus matched primary '+s['Parent_Procedure_ID']);self.estimands[-1].update(Domain='ROBUSTNESS',Configuration=s['Configuration'])
 def fair_value(self,pid,attr,level,metric,ids,kind):
  f=self.owner.fair
  if f.draw!=self.draw:f.draw=self.draw;f.cache={}
  drawn=ids[f.scopes[pid]['External_Domain']]
  return (f.g(pid,attr,level,drawn) if kind=='GROUP' else f.disparity(pid,attr,level,drawn))[metric]
 def addfair(self,kind,pid,attr,level,metric,parent=None):
  eid='E'+str(len(self.estimands)).zfill(4);rawkind='GROUP' if kind in ['GROUP','BLIND_GROUP'] else 'DISPARITY'
  def fn(ids):
   a=self.fair_value(pid,attr,level,metric,ids,rawkind)
   if parent is None:return a
   b=self.fair_value(parent,attr,level,metric,ids,rawkind);return self.u.valid_estimate(None if a['Value'] is None or b['Value'] is None else a['Value']-b['Value'],{'Alternative':a,'Reference':b},a['Reason']+'; '+b['Reason'])
  self.callbacks[eid]=fn;self.estimands.append({'Estimand_ID':eid,'Kind':kind,'Domain':'FAIRNESS','Procedure_ID':pid,'Parent_Procedure_ID':parent or '', 'Fit_Scope':'FULL_SOURCE','Evaluation_Scope':'EXTERNAL','Stream':'CALIBRATED_PRINCIPAL','Attribute':attr,'Group':level,'Reference_Group':REF[attr],'Metric':metric,'Comparison':'Group value' if kind=='GROUP' else 'Group-minus-reference/selection ratio' if kind=='DISPARITY' else 'Blind minus aware' if kind.startswith('BLIND') else 'Compensation disparity minus source-rank disparity','Uncertainty':'Conditional on saved source fits; shared employee draws; original support suppression fixed'})
 def build_fairness_estimands(self):
  f=self.owner.fair
  for pid,attrs in f.attributes.items():
   for attr in attrs:
    for level in LEVELS[attr]:
     for metric in GM:self.addfair('GROUP',pid,attr,level,metric)
     if level!=REF[attr]:
      for metric in DM:self.addfair('DISPARITY',pid,attr,level,metric)
  for pid,parent in [('F01','P01'),('F02','P03')]:
   for attr in f.attributes[pid]:
    for level in LEVELS[attr]:
     for metric in GM:self.addfair('BLIND_GROUP',pid,attr,level,metric,parent)
     if level!=REF[attr]:
      for metric in DM:self.addfair('BLIND_DISPARITY',pid,attr,level,metric,parent)
  for pid in [f'C{i:02d}' for i in range(1,9)]:
   parent=f.scopes[pid]['Parent_Procedure_ID']
   for metric in DM:self.addfair('COMPENSATION_DISPARITY',pid,'Sex_Gender_Category','F',metric,parent)

def bootstrap(o):
 runner=Phase11Uncertainty(o);observed=runner.run();o.uncertainty=runner;o.new_intervals=runner.results
 original=pd.read_csv(io.BytesIO(o.extra('P8_INTERVALS')),float_precision='round_trip');subset=original[original.Kind.eq('MEAN')&original.Fit_Scope.eq('FULL_SOURCE')&original.Evaluation_Scope.eq('EXTERNAL')&original.Procedure_ID.isin(['P01','P02','P03','P04'])&original.Stream.isin(['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR'])].copy();need(len(subset)==80,'Verified primary headline interval coverage differs');o.save_table('Phase11_Reused_Primary_Intervals.csv',subset);subset['Origin']='REUSED_VERIFIED_PHASE8';new=runner.results.copy();new['Origin']='PHASE11_CONDITIONAL_EMPLOYEE_BOOTSTRAP';o.intervals=pd.concat([subset,new],ignore_index=True);o.save_table('Step5_Confidence_Intervals.csv',o.intervals)
 fair=runner.results[runner.results.Domain.eq('FAIRNESS')].copy();support=[]
 for row in fair.itertuples():
  a=o.fair.support[(row.Procedure_ID,row.Attribute,row.Group)];b=o.fair.support[(row.Procedure_ID,row.Attribute,row.Reference_Group)];receipt=o.fair.receipts[row.Procedure_ID]
  support.append({'Unique_Group_N':a['N'],'Group_Positive_N':a['Positive_N'],'Group_Negative_N':a['Negative_N'],'Group_Support_Tier':a['Support_Tier'],'Reference_Unique_N':b['N'],'Reference_Positive_N':b['Positive_N'],'Reference_Negative_N':b['Negative_N'],'Reference_Support_Tier':b['Support_Tier'],'Predictions_Path':receipt['External_Evaluation']['Path'],'Predictions_SHA256':receipt['External_Evaluation']['SHA256'],'Transferred_Source_Threshold':receipt['Source_Threshold']})
 fair=pd.concat([fair.reset_index(drop=True),pd.DataFrame(support)],axis=1);fair['Supporting_Subgroup_Table']=str(o.paths['fairness']/'Phase11_Subgroup_Point_Estimates.csv');fair['Supporting_Subgroup_SHA256']=sha(o.paths['fairness']/'Phase11_Subgroup_Point_Estimates.csv');o.save_table('Step5_Transfer_Fairness_Results.csv',fair,'fairness');o.save_table('Phase11_Robustness_Confidence_Intervals.csv',runner.results[runner.results.Domain.eq('ROBUSTNESS')],'result')
 return {**observed,'New_Estimands':1264,'Reused_Primary_Intervals':80,'Fairness_Estimands':704,'Conditional_Intervals_Only':True,'Supplementary_References':'Missing, explicitly counts-only; no invented rate contrasts'}
