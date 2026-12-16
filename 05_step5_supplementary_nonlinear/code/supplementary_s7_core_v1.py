"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S7 runner support. Imports never fit. Only registered CB/LG IBM->HR Strict prototypes.
"""
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime,timezone
from collections import Counter
import json,hashlib,os,uuid,csv,io,sys,importlib.util,math,traceback,time,copy,gzip
import numpy as np
import pandas as pd
import cloudpickle
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok,why):
 if not ok:raise ValueError(why)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(x):return sha(jb(x))
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 need(Path(p['Path']).is_file(),'Missing exact file: '+p['Path']);need(pin(p['Path'])['SHA256']==p['SHA256'],'Recorded SHA256 mismatch: '+p['Path']);return Path(p['Path']).read_bytes()
def obj(p):return json.loads(read(p))
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rr):
 rr=list(rr);fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True,allow_nan=False) if isinstance(v,(dict,list,tuple)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
def immutable(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Existing artifact changed; preserve and resolve: '+str(p));return pin(p)
 t=p.with_name('.write_'+p.name+'_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary file readback failed');os.replace(t,p);return pin(p)
def save(p,o):return immutable(p,jb({'Analysis_Label':LABEL,**o}))
def savecsv(p,rr):return immutable(p,cb([{'Analysis_Label':LABEL,**r} for r in rr]))
def load(p,name):
 sp=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(sp);sys.modules[name]=m;sp.loader.exec_module(m);return m

def frame_hash(X):
 def enc(v):
  if pd.isna(v):return ['MISSING']
  if isinstance(v,(float,np.floating)):return ['FLOAT',float(v).hex()]
  if isinstance(v,(int,np.integer)):return ['INT',int(v)]
  return ['STR',str(v)]
 return digest({'Columns':list(X.columns),'Dtypes':[str(x) for x in X.dtypes],'IDs':list(X.index),'Rows':[[enc(v) for v in r] for r in X.itertuples(index=False,name=None)]})
def labels_hash(y):return digest([(str(i),int(v)) for i,v in y.items()])
def clean_frame(raw,columns,numeric):
 f=raw.loc[:,['Row_ID',*columns]].copy();need(f.Row_ID.is_unique and f.Row_ID.notna().all(),'Duplicate/empty Row_ID');f=f.set_index('Row_ID');need(all(i and i==i.strip() for i in f.index),'Invalid Row_ID')
 for c in columns:
  if c in numeric:f[c]=f[c].map(lambda v:float(v) if v!='' else np.nan).astype(float)
  else:f[c]=f[c].astype(object)
 f.attrs['Data_Role']='SOURCE';return f

class NumericalCandidateError(ValueError):pass
class Journal:
 def __init__(self,folder,session):
  self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True);self.path=self.folder/(session+'.jsonl');self.path.touch(exist_ok=False)
 def add(self,event,**kw):
  record={'Analysis_Label':LABEL,'UTC':datetime.now(timezone.utc).isoformat(),'Event':event,**kw}
  with self.path.open('ab') as f:f.write(jb(record).replace(b'\n',b'')+b'\n');f.flush();os.fsync(f.fileno())
  return record
 def all(self):
  rr=[]
  for p in sorted(self.folder.glob('*.jsonl')):
   for n,line in enumerate(p.read_bytes().splitlines(),1):
    try:r=json.loads(line)
    except Exception:
     rr.append({'Event':'INTERRUPTED_JOURNAL_LINE','Journal_Path':str(p),'Line':n,'Status':'NOT_COMPLETE'});continue
    rr.append(r)
  return rr

class FitGraph:
 """I/O-only interception: numerical operations delegate unchanged to frozen S4.
 Each preprocessor/native estimator and aggregate context has an atomic checkpoint.
 """
 def __init__(self,root,U,S4,binding,journal,mode='SUBSTANTIVE'):
  self.root=Path(root);self.U=U;self.S4=S4;self.binding=binding;self.journal=journal;self.mode=mode;self.store=U.AtomicCheckpoint(self.root);self.task=None;self.native_records=[];self.prep_records=[];self.raw_events=[]
 def identity(self,role,details):return {'Boundary':'S7_'+self.mode,'Bindings':self.binding,'Role':role,'Task':self.task,'Details':details}
 def checkpoint(self,role,details,compute,required):
  identity=json.loads(json.dumps(self.identity(role,details),allow_nan=False));node=role+'_'+digest(identity)[:32];target=self.root/node
  if target.exists():
   receipt=self.store.resume(node,identity,required);self.journal.add('REUSE',Mode=self.mode,Role=role,Phase=details.get('Phase',role),Node=node,Identity_SHA256=digest(identity),Commit=receipt['Commit'],Task=self.task)
   return target,True
  pending=list(self.root.glob('.pending_'+node+'_*'))
  if pending:self.journal.add('PRESERVED_UNCOMMITTED_ATTEMPTS',Mode=self.mode,Role=role,Node=node,Paths=[str(p) for p in pending],Action='Retry uncommitted missing canonical node only; no valid commit replaced')
  attempt=uuid.uuid4().hex;self.journal.add('START',Mode=self.mode,Role=role,Phase=details.get('Phase',role),Node=node,Attempt=attempt,Identity_SHA256=digest(identity),Task=self.task)
  try:
   blobs=compute();need(set(required)<=set(blobs),'Incomplete computed node payload');receipt=self.store.commit(node,identity,blobs,required)
   self.journal.add('SUCCESS',Mode=self.mode,Role=role,Phase=details.get('Phase',role),Node=node,Attempt=attempt,Identity_SHA256=digest(identity),Commit=receipt['Commit'],Task=self.task)
  except Exception as e:
   failure=self.store.failed(node,str(e));self.journal.add('FAIL',Mode=self.mode,Role=role,Phase=details.get('Phase',role),Node=node,Attempt=attempt,Reason=repr(e),Failure_Record=failure,Task=self.task);raise
  return target,False
 @contextmanager
 def scope(self,task):
  old=self.task;self.task=json.loads(json.dumps(task));
  try:yield
  finally:self.task=old
 @contextmanager
 def intercept(self):
  S4=self.S4;original_prep=S4.SourcePrepared.fit;original_native=S4.train_tree;old_sink=S4.EVENT_SINK;graph=self
  def prepfit(est,X,y=None,parent_ids=None,phase='SOURCE_PREPROCESS'):
   need(graph.task is not None,'S7 fit task missing');ids=list(X.index);ctx,parent=S4.guard(X,parent_ids)
   need(not set(ids)&set(ctx['Forbidden']),'Forbidden preprocessing employee');need(list(X.columns)==list(est.columns),'Predictor order mismatch')
   details={'Family':est.family,'Source_Domain':est.source_domain,'Columns':list(est.columns),'Numeric':list(est.numeric_columns),'Marital_Mapping':est.marital_mapping,'Data':frame_hash(X),'Parent_Order':list(parent),'Phase':phase}
   def compute():
    original_prep(est,X,y,parent_ids=parent_ids,phase=phase)
    blob=cloudpickle.dumps(est);state=est.state();need(state['Training_IDs_SHA256']==S4.ids_hash(ids),'Preprocessing training membership state differs')
    return {'preprocessor.pkl':blob,'state.json':jb(state),'membership.json':jb({'Training_IDs':ids,'Parent_IDs':list(parent),'Forbidden_IDs':list(ctx['Forbidden']),'Mode':graph.mode})}
   folder,reused=graph.checkpoint('PREPROCESS',details,compute,['preprocessor.pkl','state.json','membership.json'])
   if reused:
    restored=cloudpickle.loads((folder/'preprocessor.pkl').read_bytes());est.__dict__.update(restored.__dict__)
    need(est.training_ids_hash_==S4.ids_hash(ids),'Resumed preprocessor membership differs')
   record={'Compensation_Training_N':est.rank_.state()['N_Source_Training'],'Compensation_Source_Min':min(est.rank_.state()['Value_Knots']),'Compensation_Source_Max':max(est.rank_.state()['Value_Knots']),'Task':graph.task,'Phase':phase,'Family':est.family,'Training_N':len(ids),'Parent_N':len(parent),'Training_IDs_SHA256':S4.ids_hash(ids),'State_SHA256':S4.digest(est.state()),'State':pin(folder/'state.json'),'Checkpoint':pin(folder/'COMMIT.json'),'Mode':'REUSED' if reused else 'FITTED','Forbidden_Overlap_N':0}
   graph.prep_records.append(record);graph.journal.add('PREPROCESS_EVIDENCE',Mode=graph.mode,Role='PREPROCESS',Evidence=record)
   return est
  def native(family,params,Z,y,cat_indices,phase,seed,weighting,validation=None):
   need(graph.task is not None,'Native task missing');ctx,parent=S4.guard(Z,parent_ids=Z.attrs.get('Permitted_Parent_IDs',list(Z.index)),y=y)
   key=S4.digest(sorted(parent));routes=graph.task['Expected_Seeds'];need(key in routes and int(seed)==int(routes[key]),'Native model seed differs from registered actual-parent route')
   stopids=[] if validation is None else list(validation[0].index);need(not set(stopids)&ctx['Forbidden'],'Forbidden stopping-validation employee')
   details={'Family':family,'Native_Parameters':params,'Model_Seed':int(seed),'Weighting':weighting,'Phase':phase,'Feature_Order':list(Z.columns),'Categorical_Indices':list(cat_indices),'Transformed_X':frame_hash(Z),'Source_y':digest(np.asarray(y,int).tolist()),'Parent_IDs':list(parent),'Training_IDs':list(Z.index),'Stopping_IDs':stopids,'Validation_X':None if validation is None else frame_hash(validation[0]),'Validation_y':None if validation is None else digest(np.asarray(validation[1],int).tolist())}
   def compute():
    result=original_native(family,params,Z,y,cat_indices,phase,seed,weighting,validation);model,audit,event=result
    need(int(model.get_params()['random_seed' if family=='CB' else 'random_state'])==int(seed),'Native seed plumbing differs')
    return {'model.pkl':cloudpickle.dumps(model),'audit.json':jb(audit),'event.json':jb(event)}
   folder,reused=graph.checkpoint('NATIVE_MODEL',details,compute,['model.pkl','audit.json','event.json']);model=cloudpickle.loads((folder/'model.pkl').read_bytes());audit=json.loads((folder/'audit.json').read_bytes());event=json.loads((folder/'event.json').read_bytes())
   need(int(model.get_params()['random_seed' if family=='CB' else 'random_state'])==int(seed),'Reloaded native seed differs')
   record={'Native_Iteration_Interfaces':({'tree_count_':int(model.tree_count_),'get_best_iteration':model.get_best_iteration()} if family=='CB' else {'n_iter_':int(model.n_iter_),'n_estimators_':int(model.n_estimators_),'best_iteration_':int(model.best_iteration_ or 0),'Booster_current_iteration':int(model.booster_.current_iteration()),'Booster_num_trees':int(model.booster_.num_trees())}),'Task':graph.task,'Phase':phase,'Family':family,'Seed':int(seed),'Expected_Seed':int(routes[key]),'Parent_Set_SHA256_S4':key,'Training_N':len(Z),'Training_IDs_SHA256':S4.ids_hash(list(Z.index)),'Stopping_Validation_N':len(stopids),'Forbidden_Overlap_N':0,'Iteration_Audit':audit,'Checkpoint':pin(folder/'COMMIT.json'),'Model':pin(folder/'model.pkl'),'Mode':'REUSED' if reused else 'FITTED','Warnings':event.get('Warnings',[]),'Native_Logs':event.get('Native_Logs',[])}
   graph.native_records.append(record);graph.journal.add('NATIVE_EVIDENCE',Mode=graph.mode,Role='NATIVE_MODEL',Evidence=record)
   return model,audit,event
  def sink(e):
   need(graph.task is not None,'Unscoped fit event');need(e['Forbidden_Overlap_N']==0,'Forbidden employee in fit event')
   if graph.mode=='SYNTHETIC':need(e['Synthetic'] is True,'Synthetic smoke scope mismatch')
   else:need(e['Synthetic'] is False,'Substantive context incorrectly labeled synthetic')
   r=copy.deepcopy(e);r['Task']=graph.task;graph.raw_events.append(r);graph.journal.add('FROZEN_FIT_EVENT',Mode=graph.mode,Evidence=r)
  S4.SourcePrepared.fit=prepfit;S4.train_tree=native;S4.EVENT_SINK=sink
  try:yield
  finally:S4.SourcePrepared.fit=original_prep;S4.train_tree=original_native;S4.EVENT_SINK=old_sink
 def counts(self):
  allrows=self.journal.all();result={}
  for mode in ['SYNTHETIC','SUBSTANTIVE']:
   rr=[r for r in allrows if r.get('Mode')==mode];d={}
   for role in ['PREPROCESS','NATIVE_MODEL','CALIBRATED_CONTEXT','CANDIDATE_FOLD']:
    d[role]={e:sum(r.get('Role')==role and r['Event']==e for r in rr) for e in ['START','SUCCESS','FAIL','REUSE']}
   d['Native_By_Phase']={phase:{event:sum(r.get('Role')=='NATIVE_MODEL' and r.get('Phase')==phase and r['Event']==event for r in rr) for event in ['START','SUCCESS','FAIL','REUSE']} for phase in ['CANDIDATE_MODEL','PILOT_MODEL','FIXED_REFIT_MODEL']}
   d['Interrupted_Journal_Lines']=sum(r['Event']=='INTERRUPTED_JOURNAL_LINE' for r in allrows)
   result[mode]=d
  return result

class FamilyLock:
 """Reject concurrent workers; preserve a defunct lock before recovery."""
 def __init__(self,folder,family,identity):self.folder=Path(folder);self.family=family;self.identity=identity
 def _process_identity(self,pid):
  try:
   boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();stat=Path('/proc/'+str(pid)+'/stat').read_text();return {'Boot_ID':boot,'Start_Ticks':stat[stat.rfind(')')+2:].split()[19]}
  except FileNotFoundError:return None
 def __enter__(self):
  self.folder.mkdir(parents=True,exist_ok=True);self.path=self.folder/(self.family+'_ACTIVE.json');self.token=uuid.uuid4().hex
  if self.path.exists():
   old=json.loads(self.path.read_bytes());current=self._process_identity(int(old['PID']));need(current!=old.get('Process_Identity'),'Another matching family worker is still active; inspect its log and do not start duplicate fitting')
   preserve=self.folder/'stale_locks'/(old['Token']+'.json');immutable(preserve,self.path.read_bytes());need(pin(preserve)['SHA256']==pin(self.path)['SHA256'],'Stale lock preservation failed');self.path.unlink()
  record={'PID':os.getpid(),'Process_Identity':self._process_identity(os.getpid()),'Token':self.token,'Identity':self.identity,'UTC':datetime.now(timezone.utc).isoformat()}
  fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
  with os.fdopen(fd,'wb') as f:f.write(jb(record));f.flush();os.fsync(f.fileno())
  return self
 def __exit__(self,*exc):
  if self.path.exists():
   r=json.loads(self.path.read_bytes());need(r['Token']==self.token,'Worker lock ownership changed');save(self.folder/'closed_locks'/(self.token+'.json'),{'Lock':r,'Outcome':'FAILED' if exc[0] else 'WORKER_FINISHED'});self.path.unlink()
