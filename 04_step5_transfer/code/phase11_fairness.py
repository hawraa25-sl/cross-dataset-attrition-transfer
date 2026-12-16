from phase7_common import *
from phase8_metrics import metrics
GM=['Mean_Probability','Selection_Rate','TPR','FPR','Precision','Specificity','Brier','AP']
DM=['Selection_Rate_Difference','TPR_Difference','FPR_Difference','Selection_Rate_Ratio']
REF={'Sex_Gender_Category':'M','Age_Group':'30-39'}
LEVELS={'Sex_Gender_Category':['F','M'],'Age_Group':['18-29','30-39','40-49','50+']}
def group_metrics(y,p,pred):
 n=len(y)
 if not n:return {m:None for m in GM}
 r=metrics(y,p,None,lambda y,p:{'Intercept':None,'Slope':None,'Reason':'Not a subgroup diagnostic'});pos=int(sum(y));neg=n-pos;tp=int(sum((y==1)&pred));fp=int(sum((y==0)&pred));tn=neg-fp
 return {'Mean_Probability':float(np.mean(p)),'Selection_Rate':float(np.mean(pred)),'TPR':tp/pos if pos else None,'FPR':fp/neg if neg else None,'Precision':tp/(tp+fp) if tp+fp else 0.,'Specificity':tn/neg if neg else None,'Brier':r['Brier'],'AP':r['AP']}

class Fairness:
 def __init__(self,o):
  self.o=o;self.u=o.u;self.frames={};self.scopes={};self.receipts={};self.protected={};self.support={};self.cache={};self.draw=-1;self.panels={};self.rows=[];self.references=[];self.supplementary=[];self.attributes={}
  o.put('Fairness_Result_Access_Record.json',jb({'First_New_Fairness_Analysis_UTC':o.stable_time('FAIRNESS_ACCESS'),'Preregistered_Scope':ref(o.paths['governance']/'Phase11_Fairness_Preregistration.json'),'Prior_C5_Result_Access':'Already existed; no claim of earlier subgroup blindness'}),public=True)
  for domain in ['IBM','HR']:
   f=pd.read_csv(io.BytesIO(o.extra(domain+'_PROTECTED')),dtype=str,keep_default_na=False,encoding='utf-8-sig');need(f.Row_ID.is_unique,'Protected Row_IDs not unique');self.protected[domain]=f.set_index('Row_ID')
  for pid in ['P01','P02','P03','P04']+[f'C{i:02d}' for i in range(1,9)]+['F01','F02']:
   if pid in o.parents:r=o.parents[pid];s=o.parent_scopes[pid]
   elif pid.startswith('C'):
    path=o.delivery_spec['Project']+'/14_step5_verification/'+o.delivery_spec['P9_Run']+'/scopes/'+pid+'.json';pin=o.p9inv[path];r=json.loads(o.bound(path,pin['SHA256'],'FAIRNESS_REUSED_C_RECEIPT'));s=r['Scope']
   else:s=next(s for s in o.scopes if s['Procedure_ID']==pid);r=o.load_receipt(s)
   need(r['Status']=='VERIFIED_COMPLETE' and all(r['Technical_Checks'].values()),'Fairness procedure not verified');pin=r['External_Evaluation'];f=pd.read_csv(io.BytesIO(o.bound(pin['Path'],pin['SHA256'],'FAIRNESS_SAVED_PREDICTIONS')),dtype={'External_Row_ID':str},float_precision='round_trip').set_index('External_Row_ID');o.validate_evaluation(s,f,r);domain=s['External_Domain'];p=self.protected[domain];need(set(f.index)<=set(p.index),'Missing protected records');p=p.loc[f.index];need(np.array_equal(pd.to_numeric(p.Attrition).to_numpy(int),f.Observed_Target.to_numpy(int)),'Protected target/ID join conflict')
   need(set(p.Sex_Gender_Category)<=set(LEVELS['Sex_Gender_Category']) and set(p.Age_Group)<=set(LEVELS['Age_Group']),'Protected categories differ from frozen definitions');self.frames[pid]=f;self.scopes[pid]=s;self.receipts[pid]=r;self.attributes[pid]=['Sex_Gender_Category'] if pid.startswith('C') else ['Sex_Gender_Category','Age_Group']
   rows={'FULL_SOURCE':{i:(int(v.Observed_Target),float(v.Calibrated_Probability),float(v.Selected_Source_Threshold)) for i,v in f.iterrows()}};self.panels[pid]=self.u.SavedPanel(domain,f.index,('FULL_SOURCE',),rows,'external',f.Evaluation_Target_Version.iloc[0])
   for attr in self.attributes[pid]:
    for level in LEVELS[attr]:
     ids=p.index[p[attr].eq(level)].tolist();y=f.loc[ids,'Observed_Target'].to_numpy(int);pos=int(y.sum());neg=len(y)-pos;tier='COUNTS_ONLY' if min(pos,neg)<10 else 'STRONG_INSTABILITY_WARNING' if min(pos,neg)<20 else 'EXPLORATORY_20_EACH';self.support[(pid,attr,level)]={'IDs':set(ids),'N':len(ids),'Positive_N':pos,'Negative_N':neg,'Support_Tier':tier,'Protected_Column':attr,'Category':level}
   if domain=='HR':
    for attr in ['RaceDesc','HispanicLatino','CitizenDesc']:
     need(attr in p.columns,'Missing registered supplementary HR attribute '+attr)
     for category,sub in p.groupby(attr,dropna=False,sort=True):
      ids=sub.index;pos=int(f.loc[ids,'Observed_Target'].sum());self.supplementary.append({'Procedure_ID':pid,'Attribute':attr,'Category':category if category else 'MISSING_RECORDED_CATEGORY','Unique_N':len(ids),'Positive_N':pos,'Negative_N':len(ids)-pos,'Reference_Group_Decision':'MISSING_NOT_INVENTED','Reporting':'COUNTS_ONLY_NO_RATE_OR_REFERENCE_CONTRAST','Reason':'Prespecified supplementary reference/support decision not supplied','Protected_Evidence':o.delivery_spec['Extra_Controls']['HR_PROTECTED']['Path'],'Protected_SHA256':o.delivery_spec['Extra_Controls']['HR_PROTECTED']['SHA256']})
  for key,support in self.support.items():
   pid,attr,level=key;values=self.g(pid,attr,level,list(self.frames[pid].index));self.rows.append({'Procedure_ID':pid,'Direction':self.scopes[pid]['Direction'],'Configuration':self.scopes[pid]['Configuration'],'Attribute':attr,'Group':level,'Reference_Group':REF[attr],**{k:v for k,v in support.items() if k!='IDs'},**{m:values[m]['Value'] for m in GM},'Suppression_Reason':'Original class support below10; metrics and intervals suppressed' if support['Support_Tier']=='COUNTS_ONLY' else 'Strong instability warning' if support['Support_Tier']=='STRONG_INSTABILITY_WARNING' else 'Exploratory only','Predictions_Path':self.receipts[pid]['External_Evaluation']['Path'],'Predictions_SHA256':self.receipts[pid]['External_Evaluation']['SHA256'],'Protected_Path':o.delivery_spec['Extra_Controls'][self.scopes[pid]['External_Domain']+'_PROTECTED']['Path'],'Protected_SHA256':o.delivery_spec['Extra_Controls'][self.scopes[pid]['External_Domain']+'_PROTECTED']['SHA256'],'Threshold':self.receipts[pid]['Source_Threshold']})
  for pid,attrs in self.attributes.items():
   for attr in attrs:
    for level in LEVELS[attr]:
     if level==REF[attr]:continue
     values=self.disparity(pid,attr,level,list(self.frames[pid].index));self.references.append({'Procedure_ID':pid,'Attribute':attr,'Group':level,'Reference_Group':REF[attr],**{m:values[m]['Value'] for m in DM},'Undefined_Reasons':json.dumps({m:values[m]['Reason'] for m in DM if values[m]['Value'] is None})})
  self.group_df=pd.DataFrame(self.rows);self.disparity_df=pd.DataFrame(self.references);o.save_table('Phase11_Subgroup_Point_Estimates.csv',self.group_df,'fairness');o.save_table('Phase11_Group_Reference_Point_Comparisons.csv',self.disparity_df,'fairness');o.save_table('Phase11_HR_Supplementary_Counts_And_Pending_References.csv',pd.DataFrame(self.supplementary),'fairness');self.check_c5()
 def g(self,pid,attr,level,drawn):
  key=(pid,attr,level,self.draw)
  if key in self.cache:return self.cache[key]
  support=self.support[(pid,attr,level)];empty={m:self.u.valid_estimate(None,reason='Original support below10 in either class; counts-only') for m in GM}
  if support['Support_Tier']=='COUNTS_ONLY':self.cache[key]=empty;return empty
  ids=[i for i in drawn if i in support['IDs']];bundle={}
  def once(y,p,pred):bundle.update(group_metrics(y,p,pred));return 0.
  _,reason=self.panels[pid].metric('FULL_SOURCE',ids,once)
  result={m:self.u.valid_estimate(bundle.get(m),reason=reason or 'Undefined subgroup denominator') for m in GM};self.cache[key]=result;return result
 def disparity(self,pid,attr,level,drawn):
  a=self.g(pid,attr,level,drawn);b=self.g(pid,attr,REF[attr],drawn);out={}
  for name,metric in [('Selection_Rate_Difference','Selection_Rate'),('TPR_Difference','TPR'),('FPR_Difference','FPR'),('Selection_Rate_Ratio','Selection_Rate')]:
   av,bv=a[metric]['Value'],b[metric]['Value'];value=None if av is None or bv is None or (name.endswith('Ratio') and bv==0) else av/bv if name.endswith('Ratio') else av-bv;reason='Zero reference selection rate' if name.endswith('Ratio') and bv==0 else a[metric]['Reason']+'; '+b[metric]['Reason'];out[name]=self.u.valid_estimate(value,{'Group':av,'Reference':bv},reason)
  return out
 def check_c5(self):
  gate=csvread=self.o.delivery_spec['Extra_Controls']['ACTIVATION_BINDING'];binding=json.loads(self.o.extra('ACTIVATION_BINDING'));gates=readcsv(self.o.bound(binding['C5_Gate']['Path'],binding['C5_Gate']['SHA256'],'REUSE_C5_POINT_QUANTITIES'));checks=[]
  for row in gates:
   pid=row['Procedure_ID'];parent=row['Parent_Procedure_ID'];need(pid in self.frames and parent in self.frames,'C5 identity missing');r=self.receipts[pid];p=self.receipts[parent];need(row['Sensitivity_Predictions_SHA256']==r['External_Evaluation']['SHA256'] and row['Parent_Predictions_SHA256']==p['External_Evaluation']['SHA256'],'C5 prediction identity differs')
   if row['Fairness_Assessability']=='SUPPORTED':
    a=self.disparity(pid,'Sex_Gender_Category','F',list(self.frames[pid].index))['TPR_Difference']['Value'];b=self.disparity(parent,'Sex_Gender_Category','F',list(self.frames[parent].index))['TPR_Difference']['Value'];need(a is not None and b is not None and np.isclose(a,float(row['Sensitivity_Signed_Female_Minus_Male_TPR']),rtol=0,atol=1e-12) and np.isclose(b,float(row['Parent_Signed_Female_Minus_Male_TPR']),rtol=0,atol=1e-12),'Verified C5 quantities do not reproduce')
   checks.append({'Procedure_ID':pid,'Parent_Procedure_ID':parent,'Existing_C5_Path':binding['C5_Gate']['Path'],'Existing_C5_SHA256':binding['C5_Gate']['SHA256'],'Identity_Checked':True,'Point_Quantities':'Verified compatible; reused as existing C5 evidence','Broader_Fairness_Already_Complete':False})
  self.o.save_table('Phase11_C5_Existing_Quantity_Reuse_Verification.csv',pd.DataFrame(checks),'fairness')
