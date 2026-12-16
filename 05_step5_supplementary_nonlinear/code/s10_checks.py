"""Targeted synthetic compensation/native calibration integration before S10 fitting."""
from s10_governance import *
import numpy as np
import pandas as pd
import cloudpickle
from sklearn.base import clone
import s10_compensation as adapter

def fake_memberships(o,ids,y,u,layer):
 groups=[[],[],[]]
 for c in [0,1]:
  for j,i in enumerate([i for i in ids if y[i]==c]):groups[j%3].append(i)
 rr=[{'Fold_Zero_Based':j,'Parent_IDs':ids,'Train_IDs':[i for i in ids if i not in set(g)],'Validation_IDs':[i for i in ids if i in set(g)]} for j,g in enumerate(groups)];routes=[];stops=[];k=9 if layer=='FINAL' else int(layer.rsplit('_',1)[1])
 for z in [*rr,{'Fold_Zero_Based':9,'Train_IDs':ids}]:
  j=z['Fold_Zero_Based'];stage=(31 if j==9 else 30) if layer=='FINAL' else (21 if j==9 else 20);tr,va,_=o.R.stopping_split(z['Train_IDs'],y,o.R.stop_entropy(u['Source_Domain'],u['Source_Target'],100,stage,9,k,j),np);key=o.R.s4digest(sorted(z['Train_IDs']));sid='SYN_STOP_'+digest({'Parent':z['Train_IDs'],'Stage':stage,'k':k,'j':j});stops.append({'Stopping_ID':sid,'Parent_Set_SHA256_S4':key,'Pilot_Training_IDs':tr,'Stopping_Validation_IDs':va});routes.append({'Parent_Set_SHA256_S4':key,'Seed':o.R.model_seed(o.R.model_entropy(u['Family_Code'],u['Source_Domain'],u['Source_Target'],100,stage,9,k,j),np),'Stopping_ID':sid})
 return rr,routes,stops

def compatibility(o):
 o.runtime();binding=o.basebinding;dest=o.out/'S10_Compatibility_Receipt.json'
 if dest.exists():
  r=obj(pin(dest));need(r['Status']=='PASS' and r['Binding']==binding,'Synthetic compatibility binding changed');[read(p) for p in r['Evidence']];print('Existing S10 synthetic compatibility reused',flush=True);return pin(dest)
 checks=[];native_total=0
 frames={};ys={}
 for domain in ['IBM','HR']:
  ids=['SYN_S10_'+domain+'_'+str(i) for i in range(132)];cats=list(dict(o.policy['Marital_Mappings'][domain]));frames[domain]=pd.DataFrame({'Age':[30.+i%20 for i in range(132)],'Sex_Gender':['M' if i%2 else 'F' for i in range(132)],'Marital_Status':[cats[i%len(cats)] for i in range(132)],'Compensation_Raw_Monthly':[(1000 if domain=='IBM' else 3200)+(i%17)*70. for i in range(132)],'Department_Common':['D'+str(i%3) for i in range(132)],'Job_Role_Position_Common':['R'+str(i%4) for i in range(132)],'Satisfaction_Common':[float(i%4) for i in range(132)],'Performance_Common':[float(i%3) for i in range(132)]},index=ids);ys[domain]=pd.Series([i%2 for i in range(132)],index=ids)
 references=tuple((d,tuple(zip(f.index,f.Compensation_Raw_Monthly))) for d,f in frames.items())
 for family in ['CB','LG']:
  for domain in ['IBM','HR']:
   external='HR' if domain=='IBM' else 'IBM'
   for rep in ['RAW_MONTHLY','TRANSDUCTIVE_PERCENTILE']:
    u=next(r for r in o.active.values() if r['Family_Code']==family and r['Source_Domain']==domain and r['Configuration']=='EXPANDED' and r['Compensation']==rep);feature=o.policy['EXPANDED'];X=frames[domain].iloc[:120][feature['Columns']].copy();X.attrs['Data_Role']='SOURCE';H=frames[domain].iloc[120:][feature['Columns']].copy();E=frames[external].iloc[:12][feature['Columns']].copy();E['Sex_Gender']='UNSEEN';E.iloc[-1,E.columns.get_loc('Age')]=np.nan;E=o.route(E,domain,external);y=ys[domain].iloc[:120];E.attrs['Data_Role']='EXTERNAL';H.attrs['Data_Role']='SOURCE_HELD_OUT';ad=adapter.configure(o.S4,o.prebytes,o.P4,rep,domain,references,{},True)
    # Strict and Expanded ordinary preprocessing, cloning, missing/unseen and row alignment.
    for conf in ['STRICT','EXPANDED']:
     f=o.policy[conf];A=X[f['Columns']].copy();V=E[f['Columns']].copy();est=o.S4.SourcePrepared(family,tuple(f['Columns']),tuple(f['Numeric_Columns']),tuple(tuple(p) for p in o.policy['Marital_Mappings'][domain]),domain)
     with o.S4.fitting_scope([list(A.index)],[*E.index,*H.index],y.to_dict(),'S10_SYN_PREPROCESS',u['Unit_ID'],synthetic=True):clone(est).fit(A,y);est.fit(A,y)
     before=digest(est.state());z=est.transform(V);zr=est.transform(V.iloc[::-1]);need(np.array_equal(z.index.to_numpy(),V.index.to_numpy()) and z.iloc[::-1].equals(zr) and digest(est.state())==before,'Representation shuffled alignment/source state changed');need(est.state()['Rank']['Representation']==rep and est.state()['Scaling']=='NONE','Wrong representation/scaling')
    o.binding={**binding,'Synthetic_Only':True,'Synthetic_Unit':u};o.scopes={family:(list(X.index),[],{})};o._calibrator=__import__('types').MethodType(o.legacy.S8._calibrator,o);o._fit_cal_context=__import__('types').MethodType(o.legacy.S8._fit_cal_context,o);row=o.catalogs[u['Catalog_ID']][0];folder=o.out/'synthetic'/u['Unit_ID'];journal=o.core.Journal(folder/'journals',o.session);graph=o.core.FitGraph(folder/'checkpoints',o.U,o.S4,o.binding,journal,'SYNTHETIC')
    with graph.intercept():
     for layer,ids,forbidden in [('FINAL',list(X.index),[*E.index,*H.index]),('THRESHOLD_0',list(X.index[:90]),[*E.index,*H.index,*X.index[90:]])]:
      rr,routes,stops=fake_memberships(o,ids,y.to_dict(),u,layer);model,mp,cp,reuse=o._fit_cal_context(graph,u,row,X.loc[ids],y.loc[ids],layer,rr,routes,stops,forbidden,True);p=model.predict_proba(E);raw=o.S4.raw_final_estimator(model);state=digest(raw.preprocess_.state());reload=cloudpickle.loads(read(mp));need(np.allclose(p,reload.predict_proba(E),atol=1e-10,rtol=1e-8) and np.allclose(p,model.predict_proba(E.iloc[::-1])[::-1],atol=1e-10,rtol=1e-8),'Compensation calibration reload/alignment differs');need(digest(raw.preprocess_.state())==state,'External transform changed fitted state');before=graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START'];o._fit_cal_context(graph,u,row,X.loc[ids],y.loc[ids],layer,rr,routes,stops,forbidden,True);need(graph.counts()['SYNTHETIC']['NATIVE_MODEL']['START']==before,'Checkpoint reuse refitted native model')
    native_total+=graph.counts()['SYNTHETIC']['NATIVE_MODEL']['SUCCESS'];ev=save(folder/'Observed_Compatibility_PASS.json',{'Analysis_Label':LABEL,'Status':'PASS','Family':family,'Source_Domain':domain,'Representation':rep,'Synthetic':True,'Registered_Protocol_Clone_Calibration_Margin_Adapter':'PASS','Final_And_Threshold_Held_Out_Integration':'PASS','State_And_Reload':'PASS','Source_Only_Except_Explicit_Reference_Exception':'PASS','No_Substantive_Fits':True,'Adapter':ad});checks.append(ev);print('S10 synthetic integration PASS',family,domain,rep,flush=True)
 # Direct routing: ties and boundaries use each domain's full reference. Unknown/ambiguous and altered values reject.
 adapter.configure(o.S4,o.prebytes,o.P4,'TRANSDUCTIVE_PERCENTILE','IBM',references,{},True);a=adapter.CompensationAdapter().fit(frames['IBM'].Compensation_Raw_Monthly.iloc[:120],list(frames['IBM'].index[:120]));series=pd.concat([frames['HR'].Compensation_Raw_Monthly.iloc[:6],frames['IBM'].Compensation_Raw_Monthly.iloc[-6:]]);expected=o.P4.validated_references(references,'SYNTHETIC_ONLY')[2];need(np.array_equal(a.transform(series),np.asarray([expected[i] for i in series.index])),'Domain-specific transductive routing/ties mismatch')
 for bad in [pd.Series([1000.],index=['UNKNOWN']),pd.Series([np.nan],index=[frames['IBM'].index[0]]),pd.Series([999999.],index=[frames['IBM'].index[0]])]:
  try:a.transform(bad)
  except ValueError:pass
  else:raise ValueError('Invalid/missing reference value accepted')
 try:o.P4.validated_references((references[0],('HR',references[0][1])),'SYNTHETIC_ONLY')
 except ValueError:pass
 else:raise ValueError('Ambiguous domain membership accepted')
 p=save(dest,{'Analysis_Label':LABEL,'Status':'PASS','Binding':binding,'Evidence':checks,'Synthetic_Native_Fits':native_total,'Substantive_Fits':0,'Direct_Domain_Routing_Ties_Missing_And_Unknown_Tests':'PASS','Source_Reference_Counts':'Synthetic132/domain only; production separately requires IBM1470/HR311'});return p

def prepare(o):
 o.check('S10_AUTHORITY',o.authority);o.check('S10_TRIGGER_ASSESSMENT',o.assess)
 try:o.runtime()
 except Exception as error:o.mark('S10_ENVIRONMENT','FAIL',{'Traceback':traceback.format_exc()},str(error));raise
 existing=o.out/'S10_Pretraining_Release.json'
 if existing.exists():
  release=obj(pin(existing));need(release['Status']=='PASS' and release['Binding']==o.basebinding,'Existing release identity differs; preserve and diagnose');compatibility(o);o.runtime();current=obj(pin(o.out/'Current_Checks.json'))
  for p in release['Checks']:
   c=obj(p);need(c['Status']=='PASS' and c['Code']==o.cfg['Code'] and c['Configuration']==o.config,'Saved pretraining check stale');current[c['Check_ID']]=p
  temp=o.out/('.current_'+uuid.uuid4().hex);temp.write_bytes(jb(current));os.replace(temp,o.out/'Current_Checks.json');o.verify_release();print('Existing identity-matching pretraining release reused; actual imports verified in this fresh worker.',flush=True);return pin(existing)
 for uid in o.active:o.unit(uid)
 a=o.mark('S10_AUTHORITY','PASS',{'S9':o.cfg['S9_Completion'],'Spec':o.s8binding['Spec']});b=o.mark('S10_TRIGGER_ASSESSMENT','PASS',{'Activation':o.activationpin,'States':o.states});c=o.mark('S10_ACTIVATED_MATRIX','PASS',{'Manifest':o.manifestpin,'New_Fits':len(o.active),'Reuse':0,'Inactive':48});e=o.mark('S10_ENVIRONMENT','PASS',{'Environment':o.envpin});comp=compatibility(o);o.runtime();f=o.mark('S10_COMPATIBILITY','PASS',{'Observed_Compatibility':comp});p=save(o.out/'S10_Pretraining_Release.json',{'Analysis_Label':LABEL,'Status':'PASS','Binding':o.basebinding,'Checks':[a,b,c,e,f],'Scientific_Fits':0,'Activation_Authorizes_Registered_Work':True});print('S10 PRETRAINING RELEASE PASS',json.dumps(p),flush=True);return p
