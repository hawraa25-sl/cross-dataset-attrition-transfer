"""Fresh-interpreter S10 worker. Only mode fit starts scientific fitting."""
from s10_governance import *
import time

def process_identity(pid):
 try:return {'PID':pid,'Start_Ticks':Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()[19],'Boot_ID':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (OSError,IndexError):return None

def main(requestpath):
 request=json.loads(Path(requestpath).read_bytes());cfg=request['Configuration'];out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];out.mkdir(parents=True,exist_ok=True);lock=out/'Exclusive_Worker_Lock.json';identity=process_identity(os.getpid());need(identity is not None,'Linux process identity unavailable');lockdata={'Analysis_Label':LABEL,**identity,'Request':pin(requestpath),'Mode':request['Mode'],'Unit_ID':request.get('Unit_ID'),'Created_UTC':datetime.now(timezone.utc).isoformat()}
 if lock.exists():
  old=json.loads(lock.read_bytes());live=process_identity(old['PID']);need(live is None or any(old[k]!=live[k] for k in ['Start_Ticks','Boot_ID']),'An identity-matching S10 worker is active; do not start another worker');immutable(out/'preserved_expired_locks'/(sha(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x',encoding='utf-8') as f:json.dump(lockdata,f)
 owner=None;mode=request['Mode']
 try:
  need(json.loads(lock.read_bytes())==lockdata,'Concurrent S10 worker collision')
  for p in cfg['Code'].values():read(p)
  need(mode in ['assessment','prepare','fit','status','uncertainty','package'],'Unregistered S10 worker mode');print('Exclusive S10 worker acquired',os.getpid(),mode,flush=True)
  if mode=='assessment':
   owner=Context(cfg);owner.check('S10_AUTHORITY',owner.authority);owner.check('S10_TRIGGER_ASSESSMENT',owner.assess);result={'Activation':owner.activationpin,'Manifest':owner.manifestpin,'Families':owner.states,'Actual_Activated_IDs':list(owner.active),'New_Fits':0};owner.mark('S10_ACTIVATED_MATRIX','PASS',{'Manifest':owner.manifestpin,'Activated_Fits':len(owner.active),'Inactive':64-len(owner.active),'Reuse_Evaluations':0});completed=True
  else:
   from s10_runner import Runner
   owner=Runner(cfg)
   if mode=='prepare':
    from s10_checks import prepare
    result=prepare(owner);completed=True
   elif mode=='fit':
    need(isinstance(request.get('Unit_ID'),str),'Exact registered Unit_ID required');result=owner.fit(request['Unit_ID']);completed=True
   elif mode=='status':
    from s10_delivery import status
    result={'Units':status(owner),'Families':owner.states,'Activation':owner.activationpin,'Manifest':owner.manifestpin};completed=True
   elif mode=='uncertainty':
    from s10_evaluation import uncertainty
    limit=request.get('Max_New_Chunks');need(limit is None or type(limit)is int and limit>0,'Max_New_Chunks must be positive or None');result=uncertainty(owner,limit);completed=result.get('Status')!='INCOMPLETE'
   else:
    from s10_delivery import package
    result=package(owner);completed=True
  save(Path(request['Response']),{'Analysis_Label':LABEL,'Mode':mode,'Completed':completed,'Result':result,'Models_Fitted_By_This_Mode':mode=='fit','S11':'NOT RUN'});return 0
 except BaseException as e:
  failure={'Analysis_Label':LABEL,'Mode':mode,'Unit_ID':request.get('Unit_ID'),'Status':'FAIL','Reason':str(e),'Traceback':traceback.format_exc(),'Completed_Work_Preserved':True,'S10_Complete':False,'S11':'NOT RUN'};save(Path(request['Response']).with_name('Failure.json'),failure)
  if owner is not None:
   cid={'assessment':'S10_TRIGGER_ASSESSMENT','prepare':'S10_COMPATIBILITY','fit':'S10_EXECUTION','uncertainty':'S10_UNCERTAINTY','package':'S10_PACKAGES'}.get(mode)
   if cid:owner.mark(cid,'FAIL',failure,str(e))
  print('S10',mode,'FAIL',str(e),flush=True);return 1
 finally:
  if lock.exists() and json.loads(lock.read_bytes())==lockdata:lock.unlink()

if __name__=='__main__':sys.exit(main(sys.argv[1]))
