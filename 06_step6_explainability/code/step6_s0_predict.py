"""Isolated inference-only worker. Never fits, installs, selects, or calculates SHAP."""
import sys
sys.dont_write_bytecode=True
import ast,csv,gzip,hashlib,importlib,importlib.metadata as md,importlib.util,io,json,os,platform,re,traceback
from pathlib import Path

class Gap(ValueError):pass
class EnvironmentGap(Gap):pass
def need(x,m):
 if not x:raise Gap(m)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def read(p):
 b=Path(p['Path']).read_bytes();need(sha(b)==p['SHA256'],'Changed recorded artifact '+p['Path']);return b
def obj(p):
 b=read(p);return json.loads(gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b)
def verify_refs(v):
 if isinstance(v,dict):
  if 'Path' in v and re.fullmatch('[0-9a-f]{64}',str(v.get('SHA256',''))):
   h=hashlib.sha256()
   with Path(v['Path']).open('rb') as f:
    for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
   need(h.hexdigest()==v['SHA256'],'Changed recorded artifact '+v['Path'])
  else:
   for a in v.values():verify_refs(a)
 elif isinstance(v,list):
  for a in v:verify_refs(a)
LABEL_ENCODER_CLASS=None
LABEL_ENCODER_FIT_CODE=None
CALIBRATED_CLASSIFIER_CLASS=None
CALIBRATED_PREDICT_CODE=None
CLASS_LABEL_ENCODING_EVENTS=0
def configure_class_label_guard():
 global LABEL_ENCODER_CLASS,LABEL_ENCODER_FIT_CODE,CALIBRATED_CLASSIFIER_CLASS,CALIBRATED_PREDICT_CODE
 from sklearn.preprocessing import LabelEncoder
 from sklearn.calibration import _CalibratedClassifier
 need(LabelEncoder.__module__=='sklearn.preprocessing._label' and _CalibratedClassifier.__module__=='sklearn.calibration','Unrecognized class-label encoding implementation')
 LABEL_ENCODER_CLASS=LabelEncoder;LABEL_ENCODER_FIT_CODE=LabelEncoder.fit.__code__
 CALIBRATED_CLASSIFIER_CLASS=_CalibratedClassifier;CALIBRATED_PREDICT_CODE=_CalibratedClassifier.predict_proba.__code__
def guard(frame,event,arg):
 global CLASS_LABEL_ENCODING_EVENTS
 if event=='call' and frame.f_code.co_name in {'fit','fit_transform','partial_fit','_fit_calibrator','_fit_and_score','train','grid_search','randomized_search'}:
  caller=frame.f_back
  if (LABEL_ENCODER_FIT_CODE is not None and frame.f_code is LABEL_ENCODER_FIT_CODE
      and caller is not None and caller.f_code is CALIBRATED_PREDICT_CODE
      and type(frame.f_locals.get('self')) is LABEL_ENCODER_CLASS
      and type(caller.f_locals.get('self')) is CALIBRATED_CLASSIFIER_CLASS):
   owner=caller.f_locals['self'];labels=frame.f_locals.get('y')
   if labels is owner.classes and getattr(labels,'ndim',1)==1 and len(labels)==2 and list(labels)==[0,1]:
    CLASS_LABEL_ENCODING_EVENTS+=1;return guard
  raise Gap('FITTING_PROHIBITED: '+frame.f_code.co_name+' in '+frame.f_code.co_filename)
 return guard
def loadmodule(p,name):
 read(p);spec=importlib.util.spec_from_file_location(name,p['Path']);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def envcheck(p,kind):
 d=obj(p)
 # Accommodate the actual recorded probe envelopes, never infer versions from today's runtime.
 candidates=[d]+[d[k] for k in ['Observed','Environment','Runtime','Actual'] if isinstance(d.get(k),dict)]
 candidates=[v for v in candidates if any(isinstance(v.get(k),dict) for k in ['Imported_Versions','Pinned_Packages','Packages'])]
 need(len(candidates)==1,'Missing/ambiguous recorded imported environment schema')
 e=candidates[0];expected=e.get('Imported_Versions',e.get('Pinned_Packages',e.get('Packages')))
 aliases={'sklearn':'scikit-learn'};needed={'numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl'}|({'cloudpickle','catboost','lightgbm'} if kind=='NL' else set())
 versions={aliases.get(k,k):(v.get('Version') if isinstance(v,dict) else v) for k,v in expected.items()}
 need(needed<=set(versions) and all(isinstance(versions[k],str) for k in needed),'Missing recorded versions needed for this serialized procedure: '+','.join(sorted(needed-set(versions))))
 observed={};drift=[]
 for k in sorted(needed):
  try:observed[k]=md.version(k)
  except md.PackageNotFoundError:observed[k]=None
  if observed[k]!=versions[k]:drift.append({'Package':k,'Expected':versions[k],'Observed':observed[k]})
 py=e.get('Python',e.get('Python_Version',d.get('Python')))
 need(isinstance(py,str) and re.search(r'\d+\.\d+\.\d+',py),'Missing recorded Python identity')
 expectedpy=re.search(r'\d+\.\d+\.\d+',py).group()
 if platform.python_version()!=expectedpy:drift.append({'Python_Expected':expectedpy,'Python_Observed':platform.python_version()})
 if drift:raise EnvironmentGap('Recorded loading environment differs: '+json.dumps(drift))
 imports={}
 for k in sorted(needed):
  m=importlib.import_module('sklearn' if k=='scikit-learn' else k);v=str(getattr(m,'__version__',md.version(k)))
  if v!=versions[k]:raise EnvironmentGap('Actual imported version differs '+k)
  imports[k]={'Version':v,'Location':getattr(m,'__file__',None)}
 return {'Python':platform.python_version(),'Packages':imports,'Recorded_Environment':p,'No_Installation':True}
def memberships(q):
 raw=read(q['Memberships']);raw=gzip.decompress(raw) if raw[:2]==b'\x1f\x8b' else raw
 records=[json.loads(line) for line in raw.splitlines() if line.strip()]
 group=[r for r in records if r.get('Membership_Group')==q['Membership_Group']]
 need(group,'Exact registered membership group absent')
 roots=[r for r in group if r.get('Layer') in ['INNER','FINAL_CALIBRATION'] and r.get('Parent_IDs')]
 need(roots,'No registered source-parent membership')
 parent=roots[0]['Parent_IDs'];need(all(r['Parent_IDs']==parent for r in roots),'Conflicting source-parent orders')
 held=[r['Source_Held_Out_IDs'] for r in group if 'Source_Held_Out_IDs' in r]
 need(not held or all(a==held[0] for a in held),'Conflicting source-held-out memberships')
 held=held[0] if held else []
 need(len(parent)==len(set(parent)) and not set(parent)&set(held),'Membership duplication/isolation failure')
 return list(parent),list(held)
def frame(q,domain,columns,numeric,lr,external=False):
 import numpy as np,pandas as pd
 p=q['Inputs'][domain+'_'+q['Configuration'].upper()];raw=pd.read_csv(io.BytesIO(read(p)),dtype=str,keep_default_na=False)
 need('Row_ID' in raw and raw.Row_ID.is_unique and raw.Row_ID.map(lambda s:bool(s) and s==s.strip()).all(),'Invalid/duplicate input IDs')
 need(set(columns)<=set(raw),'Missing approved input feature')
 x=raw[['Row_ID',*columns]].set_index('Row_ID').copy()
 for c in columns:
  if c in numeric:x[c]=x[c].map(lambda v:float(v) if v!='' else np.nan).astype(float)
  else:x[c]=x[c].astype(object)
 if lr:
  rows=list(csv.DictReader(io.StringIO(read(q['Marital_Map']).decode('utf-8-sig'))));mapping={r['Source category']:r['Mapping B'] for r in rows if r['Source dataset']==domain}
  need(mapping,'Recorded domain marital mapping absent')
  x['Marital_Status']=x.Marital_Status.map(lambda v:'' if v=='' else mapping[v])
 elif external:
  policy=obj(q['Policy']);sm=dict(policy['Marital_Mappings'][q['Source_Domain']]);em=dict(policy['Marital_Mappings'][domain]);reverse={}
  for k,v in sorted(sm.items()):reverse.setdefault(v,k)
  x['Marital_Status']=x.Marital_Status.map(lambda v:'' if v=='' else reverse[em[v]])
 x.attrs['Data_Role']='EXTERNAL' if external else 'SOURCE_HELD_OUT'
 return x,raw
def saved_frame(p):
 import pandas as pd
 b=read(p);b=gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
 return pd.read_csv(io.BytesIO(b),keep_default_na=False,float_precision='round_trip')
def probability(m,x):
 import numpy as np
 need(list(m.classes_)==[0,1],'Positive-class orientation is not [0,1]')
 p=np.asarray(m.predict_proba(x),float);need(p.shape==(len(x),2) and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid probability output')
 return p[:,1]
def compare(actual,expected,atol,rtol,pop,stream):
 import numpy as np
 a=np.asarray(actual,float);b=np.asarray(expected,float);need(a.shape==b.shape and a.ndim==1 and np.isfinite(a).all() and np.isfinite(b).all(),'Invalid saved/reconstructed stream')
 diff=np.abs(a-b);relative=np.divide(diff,np.abs(b),out=np.zeros_like(diff),where=b!=0);zero=int(((b==0)&(diff!=0)).sum())
 policy=isinstance(atol,(int,float)) and isinstance(rtol,(int,float)) and atol>=0 and rtol>=0
 return {'Population':pop,'Stream':stream,'N':len(a),'Maximum_Absolute_Difference':float(diff.max(initial=0)),'Maximum_Relative_Difference':float(relative.max(initial=0)),'Nonzero_Difference_With_Zero_Reference':zero,'ATOL':atol,'RTOL':rtol,'Status':('PASS' if np.allclose(a,b,atol=atol,rtol=rtol) else 'FAIL') if policy else 'BLOCKED','Comparison_Policy':'RECORDED' if policy else 'MISSING_RECORDED_TOLERANCE_DECISION'}
def check_threshold(df,cut,values,column):
 import numpy as np
 need(column in df and np.array_equal(df[column].to_numpy(float),np.full(len(df),cut)),'Saved transferred source threshold differs')
 if 'Predicted_Class' in df:need(np.array_equal(df.Predicted_Class.to_numpy(int),(values>=cut).astype(int)),'Reconstructed threshold decisions differ')
def run(q,result):
 import numpy as np
 result['Environment']=envcheck(q['Environment'],q['Kind']);configure_class_label_guard();sys.setprofile(guard)
 parent,held=memberships(q);need(bool(held)==bool(q.get('Heldout')),'Saved held-out evidence inconsistent with registered fit scope')
 if q['Kind']=='LR':
  features=loadmodule(q['Feature_Code'],q['Feature_Module_Name']);features.configure_verified_source_rank(q['Rank_Code']['Path'],q['Rank_Code']['SHA256'])
  sys.modules['step5_p01_verified_features' if q['Unit_ID']=='P01' else 'step5_p7_verified_features']=features
  runtime=loadmodule(q['Runtime_Code'],q['Runtime_Module_Name'])
  import joblib
  models={k:joblib.load(v['Model']['Path']) for k,v in q['Components'].items()}
  pres={k:runtime.fitted_preprocessor(v) for k,v in models.items()}
  base=models['FINAL_CALIBRATED'].calibrated_classifiers_[0].estimator
  columns=list(getattr(pres['FINAL_CALIBRATED'],'columns',getattr(pres['FINAL_CALIBRATED'],'columns_',[])))
  need(columns,'Loaded LR preprocessor has no recorded column order')
  definitions=list(csv.DictReader(io.StringIO(read(q['Inputs']['FEATURE_REGISTER']).decode('utf-8-sig'))));canonical=[r['Canonical input'] for r in definitions];expectedcolumns=canonical[:4] if q['Configuration'].upper()=='STRICT' else canonical
  need(columns==expectedcolumns and list(getattr(pres['FINAL_RAW'],'columns',[]))==columns,'Loaded LR feature order differs from governing feature register')
  numeric=[c for c in columns if c in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']]
  for key,c in q['Components'].items():
   meta=obj(c['Metadata']);meta=meta.get('Meta',meta);need(meta['Parent_IDs']==parent,'Final LR fitted parent/order differs from inherited source membership')
   expectedstate=meta.get('Final_State_SHA256',meta.get('Final_Preprocessor_State_SHA256'));need(expectedstate and runtime.digest(pres[key].state())==expectedstate,'Loaded LR fitted preprocessing differs from recorded fit state')
  streams={'RAW':models['FINAL_RAW'],'CALIBRATED':models['FINAL_CALIBRATED']}
 else:
  routing=loadmodule(q['Routing_Code'],'s7_frozen_seed_routing');s4=routing.configure_tested_s4(q['Feature_Code']['Path'],q['Feature_Code']['SHA256'],q['Rank_Code']['Path'],q['Rank_Code']['SHA256'])
  import cloudpickle
  calibrated=cloudpickle.loads(read(q['Components']['CALIBRATED_WITH_FINAL_BASE']['Model']));base=s4.raw_final_estimator(calibrated);pres={'FINAL_BASE':base.preprocess_};columns=list(base.columns);policy=obj(q['Policy']);cfg=policy[q['Configuration'].upper()]
  need(columns==cfg['Columns'],'Fitted nonlinear feature order differs from frozen specification');numeric=cfg['Numeric_Columns'];ctx=obj(q['Final_Context']);need(ctx['Source_IDs']==parent,'Final nonlinear fitted parent/order differs from inherited source membership')
  need(base.preprocess_.state()['Training_IDs_SHA256']==s4.ids_hash(parent),'Loaded nonlinear preprocessing training membership differs from registered source scope')
  fit=obj(q['Fitting_Receipt']);flags=[fit[k] for k in ['External_Outcomes_Read','HR_Outcomes_Read'] if k in fit];need(flags and all(v is False for v in flags),'No explicit source-only fitting/outcome-isolation evidence')
  streams={'RAW':base,'CALIBRATED':calibrated}
 statebefore={k:sha(jb(v.state())) for k,v in pres.items()}
 populations=[('EXTERNAL',q['External_Domain'],q['External'],True)]
 if q.get('Heldout'):populations.append(('SOURCE_HELDOUT',q['Source_Domain'],q['Heldout'],False))
 cut=q['Threshold'];need(isinstance(cut,(int,float)) and np.isfinite(cut),'Missing/nonfinite recorded source-selected threshold')
 for pop,domain,p,external in populations:
  x,raw=frame(q,domain,columns,numeric,q['Kind']=='LR',external);df=saved_frame(p)
  idcol=('External_Row_ID' if external else 'Source_Row_ID') if q['Kind']=='LR' else 'Row_ID';need(idcol in df,'Missing saved prediction employee-ID column '+idcol)
  if q['Kind']=='NL':
   need(set(df.Probability_Stream)=={'RAW','CALIBRATED'},'Saved nonlinear stream coverage differs');ids=df.loc[df.Probability_Stream=='CALIBRATED',idcol].astype(str).tolist()
  else:ids=df[idcol].astype(str).tolist()
  need(len(ids)==len(set(ids)) and all(i in x.index for i in ids),'Saved IDs missing/duplicated/incompatible')
  if external:need(ids==list(x.index),'External saved master row order/count differs from exact bound input')
  else:need(ids==held,'Source-held-out saved row order/count differs from inherited memberships')
  x=x.loc[ids].copy();need(list(x.columns)==columns and not set(parent)&set(held),'Feature order or membership isolation differs')
  result.setdefault('Feature_Schemas',[]).append({'Population':pop,'Columns':columns,'Dtypes':[str(t) for t in x.dtypes],'N':len(x),'ID_Order_SHA256':sha(jb(ids))})
  calvalues=None
  for stream,m in streams.items():
   actual=probability(m,x)
   c=q['Components']['FINAL_RAW' if stream=='RAW' else 'FINAL_CALIBRATED'] if q['Kind']=='LR' else q['Components']['CALIBRATED_WITH_FINAL_BASE']
   if q['Kind']=='NL':
    sub=df[df.Probability_Stream==stream];need(sub[idcol].astype(str).tolist()==ids,'Raw/calibrated saved employee order differs');expected=sub.Probability.to_numpy(float)
    for k in ['Model_State_SHA256']:
     if k in sub:need(set(sub[k])=={q['Components']['CALIBRATED_WITH_FINAL_BASE']['Model']['SHA256']},'Saved prediction/model identity differs')
   else:sub=df;expected=sub['Uncalibrated_Probability' if stream=='RAW' else 'Calibrated_Probability'].to_numpy(float)
   result['Streams'].append(compare(actual,expected,c['ATOL'],c['RTOL'],pop,stream))
   if stream=='CALIBRATED':calvalues=actual;check_threshold(sub,cut,actual,'Selected_Source_Threshold' if q['Kind']=='LR' else 'Threshold')
   if hasattr(m,'decision_function'):
    margin=np.asarray(m.decision_function(x),float);need(margin.shape==(len(x),) and np.isfinite(margin).all(),'Invalid reconstructed raw margins')
    margincol=next((k for k in ['Raw_Margin','Decision_Function','Margin'] if k in sub),None)
    if margincol:result['Streams'].append(compare(margin,sub[margincol].to_numpy(float),c['ATOL'],c['RTOL'],pop,stream+'_MARGIN'))
    else:result.setdefault('Limitations',[]).append(pop+'/'+stream+': no saved raw-margin reference; probabilities compared, reconstructed margins checked finite only.')
  # Verify final base inside calibrated LR separately; it is not the independent RAW comparator.
  if q['Kind']=='LR':probability(base,x)
  if external and q['Kind']=='LR':
   eligible=saved_frame(q['External_Eligible']);targetrows=list(csv.DictReader(io.StringIO(read(q['Targets']).decode('utf-8-sig'))));cohort='IBM' if domain=='IBM' else 'HR_Primary';tr=next(r for r in targetrows if r['Cohort']==cohort);expectedids=raw.loc[raw[tr['Target']]!='','Row_ID'].tolist();need(eligible[idcol].astype(str).tolist()==expectedids,'Saved eligible external order/count differs from target eligibility');positions=[ids.index(i) for i in expectedids]
   for stream,m in streams.items():
    c=q['Components']['FINAL_RAW' if stream=='RAW' else 'FINAL_CALIBRATED'];result['Streams'].append(compare(probability(m,x)[positions],eligible['Uncalibrated_Probability' if stream=='RAW' else 'Calibrated_Probability'].to_numpy(float),c['ATOL'],c['RTOL'],'EXTERNAL_ELIGIBLE',stream))
  need(statebefore=={k:sha(jb(v.state())) for k,v in pres.items()},'Prediction changed fitted preprocessing state')
 need(result['Streams'],'No prediction stream was compared')
 if any(r['Status']=='BLOCKED' for r in result['Streams']):raise Gap('Missing recorded comparison tolerance decision; observed differences saved without an invented PASS threshold')
 if any(r['Status']=='FAIL' for r in result['Streams']):raise ValueError('Reconstructed saved predictions differ within registered tolerances')
 result.update(Status='PASS',Classification='VERIFIED_AVAILABLE',Reason='',No_Predictive_Fit_Calls=True,Allowed_Binary_Class_Label_Encoding_Events=CLASS_LABEL_ENCODING_EVENTS,Threshold_Unchanged=True,Fitted_Preprocessing_Unchanged=True,Membership_Isolation='PASS')
def main(path):
 q=json.loads(Path(path).read_bytes());out=Path(q['Output_Folder']);r={'Unit_ID':q['Unit_ID'],'Anchor':q['Anchor'],'Status':'BLOCKED','Classification':'MISSING_REQUIRED_EVIDENCE','Reason':'','Streams':[],'New_Model_Fits':0}
 try:
  verify_refs(q);run(q,r)
 except Exception as e:
  sys.setprofile(None);r.update(Status='BLOCKED' if isinstance(e,(Gap,ImportError,FileNotFoundError,KeyError,AttributeError)) else 'FAIL',Classification='ENVIRONMENT_COMPATIBILITY_BLOCK' if isinstance(e,(EnvironmentGap,ImportError)) else 'MISSING_REQUIRED_EVIDENCE',Reason=type(e).__name__+': '+str(e),Remedy='Use an isolated interpreter matching the recorded Python/package versions for affected units; do not install/upgrade silently, fit or alter serialized state.' if isinstance(e,(EnvironmentGap,ImportError)) else 'Resolve this exact recorded schema, dependency or prediction discrepancy before reuse. Preserve all predecessor records; no new fitting.');(out/'Private_Failure_Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
 finally:sys.setprofile(None)
 with (out/'Result.json').open('xb') as f:f.write(jb(r));f.flush();os.fsync(f.fileno())
 print(r['Unit_ID'],r['Status'],r['Reason'],flush=True);return 0
if __name__=='__main__':sys.exit(main(sys.argv[-1]))
