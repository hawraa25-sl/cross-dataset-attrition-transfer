"""S11 boundary/validity tests, orchestration and zero-fitting checks."""
from s11_core import *
from s11_analysis import *

def fixtures(o):
 observed=[]
 for pos,neg,expected in [(9,100,'COUNTS_ONLY'),(10,10,'STRONG_INSTABILITY_WARNING'),(19,20,'STRONG_INSTABILITY_WARNING'),(20,20,'EXPLORATORY_20_EACH'),(20,9,'COUNTS_ONLY')]:need(tier(pos,neg)==expected,'Support tier boundary mismatch');observed.append({'Test':'Support tier','Positive_N':pos,'Negative_N':neg,'Observed':expected})
 for age,label in [(18,'18-29'),(29,'18-29'),(30,'30-39'),(39,'30-39'),(40,'40-49'),(49,'40-49'),(50,'50+'),(67,'50+')]:need(age_check(age)==label,'Age boundary mismatch');observed.append({'Test':'Registered integer-age boundary','Age':age,'Observed':label})
 for bad in [17,29.5,float('nan')]:
  try:age_check(bad)
  except ValueError:pass
  else:raise ValueError('Ambiguous age silently assigned')
 need(choose([.5]*15,[.5]*15)[0]=='STRICT' and choose([0.]*15,[1e-12]*15)[0]=='STRICT' and choose([0.]*15,[float(np.nextafter(1e-12,np.inf))]*15)[0]=='EXPANDED','Source tie tolerance/boundary mismatch')
 try:choose([.3]*14,[.4]*15)
 except ValueError:pass
 else:raise ValueError('Missing source fold accepted')
 y=np.array([0,1]*20);p=np.array([.1,.8]*20);q=p>=.5;m=o.group_metrics(y,p,q);need(m['TPR']==1 and m['FPR']==0 and m['Precision']==1 and m['Specificity']==1 and m['AP']==1 and abs(m['Brier']-.025)<1e-12,'Metric reconstruction fixture mismatch');z=o.group_metrics(y,p,np.zeros(40,dtype=bool));need(z['Selection_Rate']==z['TPR']==z['FPR']==z['Precision']==0,'Zero-classification convention changed')
 # Original support retained; a one-class resample does not invalidate every metric.
 rr=[{'Row_ID':'SYN_'+str(i),'Y':i%2,'P':.2 if i%2==0 else .7,'Pred':0,'Sex_Gender_Category':'F' if i<40 else 'M','Age_Group':'30-39'} for i in range(80)];toy=types.SimpleNamespace(panels={'SYN_NL':{'Rows':rr,'Meta':{},'Domain':'HR'},'SYN_LR':{'Rows':rr,'Meta':{},'Domain':'HR'}},chosen=[('SYN_NL','SYN_LR')],U=o.U,group_metrics=o.group_metrics);s=Statistics(toy);v=s.values();need(v['DISPARITY|SYN_NL|Sex_Gender_Category|F|Selection_Rate_Ratio']['Value'] is None and 'Zero reference' in v['DISPARITY|SYN_NL|Sex_Gender_Category|F|Selection_Rate_Ratio']['Reason'],'Zero denominator not rejected');draw=s.values({'HR':['SYN_1']});need(draw['GROUP|SYN_NL|Sex_Gender_Category|F|Mean_Probability']['Value']==.7 and draw['GROUP|SYN_NL|Sex_Gender_Category|F|AP']['Value']==1 and draw['GROUP|SYN_NL|Sex_Gender_Category|F|FPR']['Value'] is None,'Invented per-resample support rejection')
 tiny=[r for r in rr if int(r['Row_ID'].split('_')[1])<8];s2=Statistics(types.SimpleNamespace(panels={'SYN':{'Rows':tiny,'Meta':{},'Domain':'HR'}},chosen=[],U=o.U,group_metrics=o.group_metrics));need(all(r['Value'] is None for k,r in s2.values().items()),'Counts-only suppression failed')
 signed=(-.2)-(-.1);need(abs(signed+.1)<1e-12 and abs(-.2)-abs(-.1)>0,'Signed/absolute disparity fixture failed');paired=[(.2+i/20000)-(.1+i/20000) for i in range(2000)];ci=o.U.interval(paired,.1);need(ci['Valid_Draws']==2000 and abs(ci['Lower_95']-.1)<1e-12 and abs(ci['Upper_95']-.1)<1e-12,'Paired interval wrongly uses marginal endpoints');need(o.U.interval([None]*101+[0.]*1899,0.)['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS' and o.U.interval([None]*100+[0.]*1900,0.)['Interval_Status']=='REPORTED','Minimum valid boundary differs')
 for name,pin_ in o.cfg['Code'].items():
  tree=ast.parse(read(pin_).decode('utf-8-sig'));need(not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ['fit','fit_transform','partial_fit'] for n in ast.walk(tree)),'Predictive fitting call present in S11 source '+name)
 need(not any(n in sys.modules for n in ['catboost','lightgbm']),'Predictive model package unexpectedly imported into audit worker')
 observed.append({'Test':'Ties, denominator, support, paired changes, no-redraw, no fitting','Observed':'PASS'});p=table(o.out/'S11_Observed_Fixture_Tests.csv',observed);return {'Executed_Fixtures':p,'Registered_Metric_Code':o.cfg['Fairness_Implementation'],'Original_Thresholds_Unchanged':True,'New_Predictive_Fits':0}

def prepare(o):
 o.check('S11_AUTHORITY',o.authority);o.check('S11_ENVIRONMENT',o.runtime);o.check('S11_BRANCH_SELECTION',o.selection);o.mark('S11_AUDIT_SCOPE','PASS',{'Scope':o.scopepin,'Nonlinear_Cells':len(o.chosen),'Distinct_Matched_LR_Cells':len(o.scope)-len(o.chosen),'Source_Rank_Only':True});o.check('S11_ALIGNMENT',lambda:align(o));o.check('S11_FIXTURES',lambda:fixtures(o));r=o.check('S11_METRICS_SUPPORT',lambda:points(o));o.mark('S11_PAIRED_COMPARISONS','PASS',{'Point_Receipt':pin(o.out/'S11_Point_Analysis_Receipt.json'),'Same_Employees_Targets_Protected_And_Configurations':True,'Signed_Changes_Not_Absolute_Changes':True});p=save(o.out/'S11_Prepared_Audit.json',{'Analysis_Label':LABEL,'Status':'PASS','Binding':o.binding,'Selection_Manifest':o.selection_manifest,'Panels':o.panelpin,'Point_Receipt':pin(o.out/'S11_Point_Analysis_Receipt.json'),'New_Predictive_Fits':0});print('S11 PREPARATION PASS',json.dumps(p),flush=True);return p

def recover(o):
 o.restore();p=o.out/'S11_Prepared_Audit.json';need(p.is_file(),'Run preparation first');r=obj(pin(p));need(r['Status']=='PASS' and r['Binding']==o.binding,'Prepared audit identity differs');pnl=json.loads(gzip.decompress(o.get(r['Panels'],'PRIVATE_ALIGNED_PANELS')));need(pnl['Binding']==o.binding,'Private panel binding differs');o.panels=pnl['Panels'];o.panelpin=r['Panels']
 for pin_ in o.protectedpins.values():o.get(pin_,'PROTECTED_UNCHANGED')
 for scope in o.scope:o.get(scope['Predictions'],'PREDICTIONS_UNCHANGED')
 point=obj(r['Point_Receipt']);[o.get(point[k],'S11_FIXED_POINT_'+k) for k in ['Support','Fairness','Comparisons','Estimands']];o.stats=Statistics(o);o.estimands=o.stats.definitions();o.pointvalues=o.stats.values();need(rows(read(point['Estimands']))==rows(read(table(o.result/'S11_Estimand_Register.csv',o.estimands))),'Stored estimand identities changed');return o
