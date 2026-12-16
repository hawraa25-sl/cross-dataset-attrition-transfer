"""Fresh-worker S11 entry point; analysis modes only, never predictive fitting."""
from s11_core import *

def process_identity(pid):
 try:return {'PID':pid,'Start_Ticks':Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()[19],'Boot_ID':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (OSError,IndexError):return None

def main(request_path):
 request=json.loads(Path(request_path).read_bytes());cfg=request['Configuration'];out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];out.mkdir(parents=True,exist_ok=True);lock=out/'S11_Exclusive_Worker_Lock.json';identity=process_identity(os.getpid());need(identity is not None,'Linux process identity unavailable');record={'Analysis_Label':LABEL,**identity,'Mode':request['Mode'],'Request':pin(request_path),'UTC':datetime.now(timezone.utc).isoformat()}
 if lock.exists():
  old=json.loads(lock.read_bytes());live=process_identity(old['PID']);need(live is None or any(old[k]!=live[k] for k in ['Start_Ticks','Boot_ID']),'An exact S11 worker is still running; do not launch another worker');immutable(out/'preserved_expired_locks'/(sha(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x',encoding='utf-8') as f:json.dump(record,f)
 owner=None;mode=request['Mode']
 try:
  need(json.loads(lock.read_bytes())==record,'Concurrent worker collision')
  for name,p in cfg['Code'].items():
   read(p);need(sha(Path(__file__).with_name(name).read_bytes())==p['SHA256'],'Actual executed module differs '+name)
  need(mode in ['select','prepare','bootstrap','package','status'],'Unregistered analysis mode; no fitting mode exists');owner=Audit(cfg);print('S11 exclusive audit worker',os.getpid(),mode,'| predictive fits:0',flush=True)
  if mode=='select':
   owner.check('S11_AUTHORITY',owner.authority);owner.check('S11_ENVIRONMENT',owner.runtime);owner.check('S11_BRANCH_SELECTION',owner.selection);owner.mark('S11_AUDIT_SCOPE','PASS',{'Scope':owner.scopepin,'Audit_Cells':len(owner.scope),'New_Predictive_Fits':0});result={'Selection':owner.selectionrows,'Scope':owner.scope,'Manifest':owner.selection_manifest};complete=True
  elif mode=='prepare':
   from s11_checks import prepare
   result=prepare(owner);complete=True
  elif mode=='bootstrap':
   from s11_checks import recover
   from s11_analysis import bootstrap
   recover(owner);limit=request.get('Max_New_Chunks');need(limit is None or type(limit)is int and limit>0,'Max_New_Chunks must be positive or None');result=bootstrap(owner,limit);complete=result['Complete']
   if complete:owner.mark('S11_BOOTSTRAP','PASS',result)
  elif mode=='package':
   from s11_delivery import package
   result=package(owner);complete=True
  else:
   from s11_delivery import status
   result=status(owner);complete=True
  save(request['Response'],{'Analysis_Label':LABEL,'Mode':mode,'Completed':complete,'Result':result,'New_Predictive_Fits':0,'S12':'NOT RUN'});return 0
 except BaseException as error:
  failure={'Analysis_Label':LABEL,'Mode':mode,'Status':'FAIL','Reason':str(error),'Traceback':traceback.format_exc(),'Completed_Work_Preserved':True,'S11_Complete':False,'New_Predictive_Fits':0,'S12':'NOT RUN'};save(Path(request['Response']).with_name('Failure.json'),failure);print('S11',mode,'FAIL',str(error),flush=True)
  if owner is not None:
   cid={'bootstrap':'S11_BOOTSTRAP','package':'S11_PACKAGES'}.get(mode)
   if cid:owner.mark(cid,'FAIL',failure,str(error))
  return 1
 finally:
  if lock.exists() and json.loads(lock.read_bytes())==record:lock.unlink()

if __name__=='__main__':sys.exit(main(sys.argv[1]))
