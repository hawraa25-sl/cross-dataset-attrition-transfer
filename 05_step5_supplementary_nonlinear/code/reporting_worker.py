import sys,os,json,hashlib,importlib.util,tempfile,fcntl
from pathlib import Path
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
r=json.loads(Path(sys.argv[1]).read_bytes());p=r['Specification'];raw=Path(p['Path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==p['SHA256'],'Recovery specification hash mismatch';spec=json.loads(raw);spec['Specification_Pin']=p
code=spec['Repair_Code'];raw=Path(code['Path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==code['SHA256'],'Reporting repair code hash mismatch'
cfg=json.loads(Path(spec['Source_Configuration']['Path']).read_bytes());lock=None
if r['Mode']!='status':
 lock_path=Path(tempfile.gettempdir())/('s9_'+hashlib.sha256((cfg['Root']+'/'+cfg['Run_ID']).encode()).hexdigest()[:24]+'.lock');lock=lock_path.open('a+')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise RuntimeError('Another S9 worker is active; preserve its log and wait.')
 print('Exclusive S9 reporting lock acquired. PID:',os.getpid(),flush=True)
s=importlib.util.spec_from_file_location('s9_reporting_recovery',code['Path']);m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m);ok=m.run(spec,r['Mode']);response={'Mode':r['Mode'],'Completed':bool(ok),'New_Model_Fits':0,'Bootstrap_Recomputed':False};Path(r['Response']).write_text(json.dumps(response,indent=2),encoding='utf-8');sys.exit(0 if ok else 1)
