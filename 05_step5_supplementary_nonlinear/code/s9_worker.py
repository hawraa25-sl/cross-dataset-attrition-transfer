"""Fresh interpreter; saved-prediction evaluation only."""
import os,sys,json,hashlib,traceback
from pathlib import Path
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
request=json.loads(Path(sys.argv[1]).read_bytes());cfg=request['Configuration']
for name,p in cfg['Code'].items():
 raw=Path(p['Path']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=p['SHA256']:raise ValueError('Saved S9 code hash mismatch '+name)
sys.path.insert(0,str(Path(cfg['Code']['s9_engine.py']['Path']).parent))
from s9_engine import run,save
# An interrupted notebook launcher can leave its worker alive. Prevent a second
# preparation/bootstrap/package worker for the same run on this Colab VM.
lock_handle=None
if request['Mode']!='status':
 import fcntl,tempfile
 lock_path=Path(tempfile.gettempdir())/('s9_'+hashlib.sha256((cfg['Root']+'/'+cfg['Run_ID']).encode()).hexdigest()[:24]+'.lock')
 lock_handle=lock_path.open('a+')
 try:fcntl.flock(lock_handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise RuntimeError('Another S9 worker for this exact run is still active. Preserve its log and wait for it; do not start a concurrent worker.')
 print('Exclusive S9 execution lock acquired. Worker PID:',os.getpid(),flush=True)
failure_folder=Path(cfg['Root'])/'09_verification'/cfg['Run_ID']/'failures'
before_failures=set(failure_folder.glob('Failure_*.json'))
ok=run(cfg,request['Mode'],request.get('Max_New_Chunks'))
new_failures=set(failure_folder.glob('Failure_*.json'))-before_failures
failed=bool(new_failures) or (not ok and request['Mode']!='bootstrap')
result={'Mode':request['Mode'],'Completed':bool(ok),'New_Model_Fits':0,'S10':'NOT RUN','Fairness':'NOT RUN'}
save(Path(request['Response']),result)
sys.exit(0 if ok else 1 if failed else 2)
