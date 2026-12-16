"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Fresh-worker entry point; fitting requires the exact S6/S7 preprototype releases.
"""
import os,sys,json,hashlib,traceback
from pathlib import Path
if __name__=='__main__':
 sys.dont_write_bytecode=True
 p=Path(sys.argv[1]);b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=sys.argv[2]:raise ValueError('S7 launch request hash differs')
 q=json.loads(b)
 for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
 for n,r in q['Code'].items():
  if hashlib.sha256(Path(r['Path']).read_bytes()).hexdigest()!=r['SHA256']:raise ValueError('Saved executable changed '+n)
 cfg=q['Configuration'];cp=cfg['Configuration_Pin'];raw=Path(cp['Path']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=cp['SHA256']:raise ValueError('Saved S7 configuration hash differs')
 core=json.loads(raw)
 for k,v in core.items():
  if cfg.get(k)!=v:raise ValueError('Runtime configuration changed frozen setting '+k)
 allowed=set(core)|{'Configuration_Pin','Launcher_PID','Preprototype_Release','Launch_Request'}
 if set(cfg)-allowed:raise ValueError('Unregistered runtime configuration fields')
 cfg['Launch_Request']={'Path':str(p),'SHA256':sys.argv[2]}
 mode=q['Mode'];family=q.get('Family');allowed_modes=['prepare','fit','evaluate','package','smoke_reload']
 if mode not in allowed_modes or (mode=='fit' and family not in ['CB','LG']):raise ValueError('Unregistered S7 execution mode/family')
 sys.path.insert(0,str(Path(q['Code']['supplementary_s7_runner_v1.py']['Path']).parent))
 from supplementary_s7_runner_v1 import S7,FamilyLock,digest
 from supplementary_s7_marital_recovery_v1 import S7Recovery
 S7=S7Recovery
 run=S7(cfg,q['Code'],mode,family)
 try:
  if mode=='prepare':ok=run.prepare()
  elif mode=='fit':
   with FamilyLock(run.fitting/'worker_locks',family,{'Configuration':cfg['Configuration_Pin'],'Code':q['Code']}):ok=run.fit_prototype()
  elif mode=='evaluate':ok=run.evaluate_prototypes()
  elif mode=='package':ok=run.package()
  else:ok=run.smoke_reload(q)
 except Exception as e:
  from supplementary_s7_core_v1 import save
  save(run.invocation/'Unhandled_Worker_Failure.json',{'Status':'FAIL','Mode':mode,'Family':family,'Reason':str(e),'Traceback':traceback.format_exc(),'Successful_Work_Preserved':True,'S8':'NOT RUN'});traceback.print_exc();ok=False
 sys.exit(0 if ok else 2)
