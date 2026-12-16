"""Fresh interpreter, inference/interface verification only. All fits remain prohibited."""
import sys,os,json,hashlib,ast,copy,traceback,importlib.util
from pathlib import Path
sys.dont_write_bytecode=True
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def hb(b):return hashlib.sha256(b).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def interface(q,calibrated,raw,preprocessors):
 import numpy as np
 base=calibrated.calibrated_classifiers_[0].estimator;cc=calibrated.calibrated_classifiers_[0]
 need(len(calibrated.calibrated_classifiers_)==1 and list(calibrated.classes_)==[0,1],'Expected nonensemble positive-class calibrated component differs')
 params=[]
 for c in cc.calibrators:
  p={'Class':type(c).__module__+'.'+type(c).__name__}
  for k in ['a_','b_']:
   if hasattr(c,k):p[k]=float(np.asarray(getattr(c,k)).item())
  params.append(p)
 # This is the actual sklearn fitted calibrated component's scoring interface, not a SHAP choice.
 score='decision_function' if callable(getattr(base,'decision_function',None)) else 'predict_proba positive-class column'
 r=[{'Component_Role':'FINAL_BASE_INSIDE_CALIBRATED_PROCEDURE','Class':type(base).__module__+'.'+type(base).__name__,'Raw_Positive_Class_Margin':callable(getattr(base,'decision_function',None)),'Uncalibrated_Probability':callable(getattr(base,'predict_proba',None)),'Score_Input_To_Calibrator':score,'Feature_Order':list(getattr(base,'columns',getattr(base,'feature_names_in_',[]))),'Source':'Contained in exact calibrated model artifact'},
 {'Component_Role':'CALIBRATOR_AND_CALIBRATED_PROBABILITY','Class':type(calibrated).__module__+'.'+type(calibrated).__name__,'Calibrated_Probability':True,'Positive_Class':1,'Ensemble':calibrated.ensemble,'Fitted_Calibrator_Parameters':params,'Score_Input':score}]
 if q['Kind']=='LR':r.append({'Component_Role':'SEPARATELY_FITTED_RAW_DIAGNOSTIC_ESTIMATOR','Class':type(raw).__module__+'.'+type(raw).__name__,'Same_Identity_As_Calibrated_Base':raw is base,'Uncalibrated_Probability':callable(getattr(raw,'predict_proba',None)),'Raw_Positive_Class_Margin':callable(getattr(raw,'decision_function',None)),'Limitation':'Independent raw diagnostic fit; not the final base inside calibrated LR.'})
 else:r.append({'Component_Role':'RAW_DIAGNOSTIC_ALIAS_OF_FINAL_BASE','Additional_Raw_Fit':False,'Same_Identity_As_Calibrated_Base':raw is base})
 for name,pre in preprocessors.items():
  state=pre.state();r.append({'Component_Role':'FITTED_PREPROCESSING_'+name,'Class':type(pre).__module__+'.'+type(pre).__name__,'State_SHA256':hb(jb(state)),'Feature_Order':list(getattr(pre,'columns',getattr(pre,'columns_',[]))),'Fitted_Imputation_Scaling_Categories_Compensation':'Accessible through saved fitted preprocessing object; no fit or transform fitting performed','Reference_Metadata':state.get('Reference_Meta',state.get('Compensation_Representation',''))})
 return r
def sensitivity(old,q,r):
 import numpy as np,pandas as pd,cloudpickle
 r['Environment']=old.envcheck(q['Environment'],'NL');old.configure_class_label_guard();sys.setprofile(old.guard)
 parent,held=old.memberships(q);need(not held and q['Fit_Scope']=='FULL_SOURCE','Sensitivity must retain registered full-source scope')
 runner_source=old.read(q['Tolerance_Implementation']).decode('utf-8-sig')
 routing_calls=[n for n in ast.walk(ast.parse(runner_source)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='load' and len(n.args)>1 and isinstance(n.args[1],ast.Constant) and n.args[1].value=='s10_released_routing']
 need(len(routing_calls)==1 and 'supplementary_s5_seed_routing_v1.py' in ast.get_source_segment(runner_source,routing_calls[0]),'Original S10 routing registration identity not established')
 routing=old.loadmodule(q['Routing_Code'],'s10_released_routing')
 r['Routing_Module_Registration']={'Module_Name':'s10_released_routing','Exact_Source':q['Routing_Code'],'Recorded_Runtime_Implementation':q['Tolerance_Implementation'],'Model_Bytes_Unchanged':True};source_bytes=old.read(q['Feature_Code']);s4=routing.configure_tested_s4(q['Feature_Code']['Path'],q['Feature_Code']['SHA256'],q['Rank_Code']['Path'],q['Rank_Code']['SHA256'])
 p4=old.loadmodule(q['P4']['Implementation'],'s10_released_compensation');adapter=old.loadmodule(q['Adapter_Code'],'s10_compensation');maps=[];reference_counts={}
 for domain,p in q['P4']['Registered_References'].items():
  frame=pd.read_csv(__import__('io').BytesIO(old.read(p)),dtype=str,keep_default_na=False,usecols=['Row_ID','Compensation_Raw_Monthly']);need(frame.Row_ID.is_unique,'Reference employee IDs duplicated');pairs=tuple((str(i),float(v)) for i,v in zip(frame.Row_ID,frame.Compensation_Raw_Monthly));maps.append((domain,pairs));reference_counts[domain]=len(pairs)
 adapter.configure(s4,source_bytes,p4,q['Compensation'],q['Source_Domain'],tuple(maps),q['P4']['Registered_References'])
 cal=cloudpickle.loads(old.read(q['Components']['CALIBRATED_WITH_FINAL_BASE']['Model']));base=s4.raw_final_estimator(cal);pre=base.preprocess_;state=pre.state();before=hb(jb(state))
 need(state['Training_IDs_SHA256']==s4.ids_hash(parent),'Sensitivity preprocessing source membership differs')
 audit=old.obj(q['Audit']);need(audit.get('Status')=='PASS' and audit.get('External_Outcomes_Used') is False,'Saved sensitivity fitting isolation audit not PASS')
 r['Interface']=interface(q,cal,base,{'FINAL_BASE':pre});r['Authorized_Unlabelled_Reference_Populations']=reference_counts if q['Compensation']=='TRANSDUCTIVE_PERCENTILE' else 'NOT_APPLICABLE_RAW_MONTHLY'
 if q['Mode']=='INTERFACE_ONLY':r.update(Status='PASS',Classification='VERIFIED_AVAILABLE',Reason='',Streams=[],New_Model_Fits=0);return
 policy=old.obj(q['Policy']);cfg=policy[q['Configuration'].upper()];x,_=old.frame(q,q['External_Domain'],list(base.columns),cfg['Numeric_Columns'],False,True);df=old.saved_frame(q['External']);need(set(df.Probability_Stream)=={'RAW','CALIBRATED'},'Sensitivity saved streams differ')
 ids=df.loc[df.Probability_Stream=='CALIBRATED','Row_ID'].astype(str).tolist();need(ids==list(x.index) and len(ids)==len(set(ids)),'Sensitivity employee alignment/master scope differs');need(list(x.columns)==list(base.columns),'Sensitivity feature order differs');c=q['Components']['CALIBRATED_WITH_FINAL_BASE']
 for stream,m in [('RAW',base),('CALIBRATED',cal)]:
  sub=df[df.Probability_Stream==stream];need(sub.Row_ID.astype(str).tolist()==ids,'Raw/calibrated ordering differs');actual=old.probability(m,x);r['Streams'].append(old.compare(actual,sub.Probability.to_numpy(float),c['ATOL'],c['RTOL'],'EXTERNAL_MASTER',stream))
  if stream=='CALIBRATED':old.check_threshold(sub,q['Threshold'],actual,'Threshold')
 need(before==hb(jb(pre.state())),'Inference altered sensitivity fitted preprocessing');need(all(v['Status']=='PASS' for v in r['Streams']),'Sensitivity prediction comparison failed or tolerance absent')
 r.update(Status='PASS',Classification='VERIFIED_AVAILABLE',Reason='',Threshold_Unchanged=True,Fitted_Preprocessing_Unchanged=True,No_Predictive_Fit_Calls=True,New_Model_Fits=0)
def main(path):
 q=json.loads(Path(path).read_bytes());out=Path(q['Output_Folder']);r={'Unit_ID':q['Unit_ID'],'Anchor':q['Anchor'],'Status':'BLOCKED','Streams':[],'New_Model_Fits':0}
 try:
  for p in q['Worker_Code'].values():need(hb(Path(p['Path']).read_bytes())==p['SHA256'],'Worker source identity differs')
  p=q['Worker_Code']['step6_s0_predict.py'];spec=importlib.util.spec_from_file_location('rs0_previous_inference',p['Path']);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old);old.verify_refs(q)
  if q.get('Sensitivity'):sensitivity(old,q,r)
  else:
   # Add a new interface-only branch to the exact prior verifier, preserving its old inference logic.
   tree=ast.parse(Path(p['Path']).read_text(encoding='utf-8'));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='run');idx=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='statebefore' for t in n.targets))
   hook=ast.parse("result['Interface']=interface(q,models['FINAL_CALIBRATED'] if q['Kind']=='LR' else calibrated,models['FINAL_RAW'] if q['Kind']=='LR' else base,pres)\nif q.get('Mode')=='INTERFACE_ONLY':\n result.update(Status='PASS',Classification='VERIFIED_AVAILABLE',Reason='',Streams=[],New_Model_Fits=0)\n return\n").body
   fn.body[idx:idx]=hook;module=ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[]));derived=ast.unparse(module);r['Derived_Interface_Wrapper_SHA256']=hb(derived.encode());old.__dict__['interface']=interface;exec(compile(module,'rs0_verified_inference_wrapper','exec'),old.__dict__);old.run(q,r)
 except Exception as e:
  sys.setprofile(None);environment=type(e).__name__ in ['EnvironmentGap','EnvironmentGap','ImportError','ModuleNotFoundError'];r.update(Status='BLOCKED' if environment or isinstance(e,(ValueError,FileNotFoundError,KeyError,AttributeError)) else 'FAIL',Classification='ENVIRONMENT_COMPATIBILITY_BLOCK' if environment else 'MISSING_REQUIRED_EVIDENCE',Reason=type(e).__name__+': '+str(e),Remedy='Use an isolated verification interpreter with the exact recorded Python/package versions; do not silently install, upgrade, substitute, refit or relax tolerances.' if environment else 'Resolve exact state/component/schema/membership evidence. Preserve original files; no retraining.');(out/'Private_Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
 finally:sys.setprofile(None)
 with (out/'Result.json').open('xb') as f:f.write(jb(r));f.flush();os.fsync(f.fileno())
 print(q['Unit_ID'],r['Status'],r.get('Reason',''),flush=True)
if __name__=='__main__':main(sys.argv[-1])
