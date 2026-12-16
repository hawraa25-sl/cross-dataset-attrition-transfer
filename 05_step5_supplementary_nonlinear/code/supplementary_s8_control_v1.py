"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Notebook controller uses stdlib only. Default batch empty; each fit/evaluation is a fresh child.
"""
from pathlib import Path
import json,hashlib,os,sys,time,subprocess,uuid,csv,io
from datetime import datetime,timezone
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 if pin(p['Path'])['SHA256']!=p['SHA256']:raise ValueError('Recorded hash conflict '+p['Path'])
 return Path(p['Path']).read_bytes()
def save(p,o):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);b=jb({'Analysis_Label':LABEL,**o})
 if p.exists():
  if p.read_bytes()!=b:raise ValueError('Existing record differs; preserve '+str(p))
 else:
  t=p.with_name('.write_'+p.name+'_'+uuid.uuid4().hex)
  with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  os.replace(t,p)
 return pin(p)
class S8Control:
 def __init__(self,cfg,code,cp):self.cfg=cfg;self.code=code;self.cp=cp;self.root=Path(cfg['Root']);self.out=self.root/'09_verification'/cfg['Run_ID']
 def launch(self,mode,unit=None):
  cfg={**self.cfg,'Configuration_Pin':self.cp,'Launcher_PID':os.getpid()}
  for p in [self.cp,*self.code.values()]:read(p)
  if mode!='prepare':
   p=self.out/'S8_Preexecution_Release.json'
   if not p.is_file() or json.loads(p.read_bytes())['Status']!='PASS':raise ValueError('Complete S8 preparation before any other stage')
  tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];folder=self.out/'launches'/tag;folder.mkdir(parents=True,exist_ok=False);request=save(folder/'Request.json',{'Mode':mode,'Unit_ID':unit,'Configuration':cfg,'Code':self.code,'Response_Path':str(folder/'Response.json')});log=folder/'Worker.log';env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
  for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='1'
  print('NEW S8 worker:',mode,unit or '', '\nLog:',log,flush=True)
  with log.open('wb') as f:
   process=subprocess.Popen([sys.executable,'-u',self.code['supplementary_s8_worker_v1.py']['Path'],request['Path'],request['SHA256']],stdout=f,stderr=subprocess.STDOUT,env=env);save(folder/'Process.json',{'PID':process.pid,'Launcher_PID':os.getpid(),'Mode':mode,'Unit_ID':unit,'Request':request});pos=0;last=time.monotonic();start=last
   try:
    while True:
     with log.open('rb') as r:r.seek(pos);chunk=r.read();pos=r.tell()
     if chunk:print(chunk.decode('utf-8',errors='replace'),end='',flush=True);last=time.monotonic()
     rc=process.poll()
     if rc is not None:
      with log.open('rb') as r:r.seek(pos);chunk=r.read()
      if chunk:print(chunk.decode('utf-8',errors='replace'),end='',flush=True)
      break
     if time.monotonic()-last>=30:print('Worker active; elapsed %.1f min; matching completed checkpoints preserved'%((time.monotonic()-start)/60),flush=True);last=time.monotonic()
     time.sleep(2)
   except KeyboardInterrupt:print('Launcher interrupted; worker PID',process.pid,'may remain active. Do not launch a duplicate; inspect its exact log/lock.',flush=True);raise
  self.last_response_data=json.loads((folder/'Response.json').read_bytes()) if (folder/'Response.json').exists() else None;self.last_response=pin(folder/'Response.json') if (folder/'Response.json').exists() else None;result=save(folder/'Exit.json',{'Mode':mode,'Unit_ID':unit,'Return_Code':rc,'Log':pin(log),'Request':request,'Response':self.last_response});print('Worker exit:',json.dumps(result),flush=True);return rc==0
 def batch(self,unit_ids=(),stop_on_failure=True):
  if not isinstance(unit_ids,(list,tuple)) or any(not isinstance(u,str) for u in unit_ids):raise ValueError('Supply an explicit list of registered unit IDs')
  if not unit_ids:print('EMPTY BATCH: no substantive fitting launched.');return []
  if len(set(unit_ids))!=len(unit_ids):raise ValueError('Duplicate batch unit IDs')
  pre=json.loads((self.out/'S8_Preexecution_Release.json').read_bytes());matrix={r['Unit_ID']:r for r in csv.DictReader(io.StringIO(read(pre['Matrix']).decode('utf-8-sig')))}
  if any(u not in matrix for u in unit_ids):raise ValueError('Unregistered/inactive selected unit; no worker launched')
  tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];folder=self.out/'batches'/tag;manifest=save(folder/'S8_Batch_Manifest.json',{'Run_ID':self.cfg['Run_ID'],'Explicit_Units':[matrix[u] for u in unit_ids],'Code':self.code,'Configuration':self.cp,'Preparation':pin(self.out/'S8_Preexecution_Release.json'),'Substantive_Fitting_Authorized_Only_For_Selected_IDs':True,'S9':'NOT RUN'});print('Batch manifest saved BEFORE fitting:',json.dumps(manifest));result=[]
  for index,uid in enumerate(unit_ids,1):
   p=self.root/'06_evaluation'/self.cfg['Run_ID']/uid/'S8_Unit_Completion.json'
   if p.is_file():
    r=json.loads(p.read_bytes())
    if r['Status']!='PASS' or r['Base_Binding']['Configuration']!=self.cp or r['Base_Binding']['Code']!=self.code:raise ValueError('Existing completed unit identity changed '+uid)
    for z in r['Required_Artifacts']:read(z)
    state='REUSED_VERIFIED_COMPLETE';ok=True
   else:
    if uid in ['CB01_FULL','LG01_FULL']:raise ValueError('Missing inherited S7 completion; do not fit its replacement')
    ok=self.launch('fit',uid)
    if ok:ok=self.launch('evaluate',uid)
    state='COMPLETE_NEW' if ok else 'FAILED_PRESERVED'
   result.append({'Unit_ID':uid,'Status':state,'Receipt':pin(p) if p.exists() else None});save(folder/('Progress_%03d.json'%index),{'Batch_Manifest':manifest,'Observed_Results':result,'Remaining_Selected_Units':list(unit_ids[index:])});print('Batch progress',index,'/',len(unit_ids),uid,state,flush=True)
   if not self.launch('status'):print('STOP: status/identity verification failed; preserve logs. No further unit launched.');break
   if not ok and stop_on_failure:print('Stopped batch after failure; completed units preserved. Resume the same explicit IDs after resolving the exact failure.');break
  return result
