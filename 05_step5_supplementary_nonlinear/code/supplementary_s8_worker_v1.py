"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Fresh-process worker. Hashes saved code/configuration before import or fitting.
"""
import os,sys,json,hashlib,traceback
from pathlib import Path
if __name__=='__main__':
 sys.dont_write_bytecode=True;p=Path(sys.argv[1]);b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=sys.argv[2]:raise ValueError('Launch request changed')
 q=json.loads(b);cfg=q['Configuration']
 for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
 for n,r in q['Code'].items():
  if hashlib.sha256(Path(r['Path']).read_bytes()).hexdigest()!=r['SHA256']:raise ValueError('Saved executable changed '+n)
 raw=Path(cfg['Configuration_Pin']['Path']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=cfg['Configuration_Pin']['SHA256']:raise ValueError('Saved configuration changed')
 core=json.loads(raw)
 if any(cfg.get(k)!=v for k,v in core.items()) or set(cfg)-set(core)-{'Configuration_Pin','Launcher_PID','Launch_Request'}:raise ValueError('Runtime scientific configuration changed')
 cfg['Launch_Request']={'Path':str(p),'SHA256':sys.argv[2]};sys.path.insert(0,str(Path(q['Code']['supplementary_s8_runner_v1.py']['Path']).parent));from supplementary_s8_runner_v1 import S8,FamilyLock,save
 mode=q['Mode'];unit=q.get('Unit_ID')
 if mode not in ['prepare','fit','evaluate','status','package']:raise ValueError('Unregistered execution mode')
 run=S8(cfg,q['Code'],mode,unit)
 try:
  if mode=='prepare':ok=run.prepare()
  elif mode=='fit':
   if not isinstance(unit,str):raise ValueError('Explicit single unit required')
   with FamilyLock(run.fitting/'worker_locks',unit,{'Code':q['Code'],'Configuration':cfg['Configuration_Pin']}):ok=run.fit_unit()
  elif mode=='evaluate':ok=run.evaluate_unit()
  elif mode=='status':run.last_status=run.status();ok=True
  else:ok=run.package()
 except Exception as e:save(run.invocation/(str(unit)+'_Unhandled_Worker_Failure.json' if unit else 'Unhandled_Worker_Failure.json'),{'Status':'FAIL','Mode':mode,'Unit_ID':unit,'Reason':str(e),'Traceback':traceback.format_exc(),'Completed_Work_Preserved':True,'S9':'NOT RUN'});traceback.print_exc();ok=False
 if q.get('Response_Path'):
  response=Path(q['Response_Path']);response.resolve().relative_to((run.verification/'launches').resolve());save(response,{'Success':ok,'Mode':mode,'Unit_ID':unit,'Status':getattr(run,'last_status',None),'Package':getattr(run,'last_delivery',None),'Invocation':str(run.invocation)})
 sys.exit(0 if ok else 2)
