"""Fresh S12 worker. Allowed modes contain no fitting or resampling API."""
from s12_evidence import *
def identity(pid):
 try:return {'PID':pid,'Start':Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()[19],'Boot':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (OSError,IndexError):return None
def main(request_path):
 request=obj(pin(request_path));cfg=request['Configuration'];mode=request['Mode'];need(mode in ['prepare','dependencies','checks','reports','notebook','package','status'],'Unregistered mode; no fitting/bootstrap/Step6 mode exists');out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];out.mkdir(parents=True,exist_ok=True);lock=out/'S12_Exclusive_Worker.json';who=identity(os.getpid());need(who,'Fresh Linux process identity unavailable');record={**who,'Mode':mode,'Request':pin(request_path)}
 if lock.exists():
  old=obj(pin(lock));live=identity(old['PID']);need(live is None or any(live[k]!=old[k] for k in ['Start','Boot']),'An S12 worker is still alive; do not launch a duplicate');put(out/'expired_locks'/(hb(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x') as f:json.dump(record,f)
 owner=None
 try:
  for name,p in cfg['Code'].items():read(p);need(hb(Path(__file__).with_name(name).read_bytes())==p['SHA256'],'Actual executing module differs '+name)
  owner=Final(cfg);owner.request_pin=pin(request_path);print('S12 verification worker',os.getpid(),mode,'| new model fits:0 | no bootstrap calculation',flush=True)
  if mode=='prepare':result=owner.prepare();complete=True
  elif mode=='dependencies':
   from s12_checks import graph
   limit=request.get('Max_Files');need(limit is None or type(limit) is int and limit>0,'Max_Files must be a positive integer or None');result=graph(owner,limit);complete=result['Complete']
  elif mode=='checks':
   from s12_checks import persistence,reconstruct,uncertainty
   result={};result['Persistence']=owner.stage('S12_PERSISTENCE',lambda:persistence(owner));result['Metrics']=owner.stage('S12_METRIC_RECONSTRUCTION',lambda:reconstruct(owner));result['Uncertainty']=owner.stage('S12_UNCERTAINTY',lambda:uncertainty(owner));complete=True
  elif mode=='reports':
   from s12_reports import reports
   result=owner.stage('S12_REPORTS',lambda:reports(owner));complete=True
  elif mode=='notebook':
   from s12_delivery import notebook
   result=owner.stage('S12_NOTEBOOK',lambda:notebook(owner,cfg['Notebook_Path'],cfg['Post_Snapshot_Suffix']));complete=True
  elif mode=='package':
   from s12_delivery import package
   result=package(owner);complete=True
  else:
   from s12_delivery import status
   result=status(owner);complete=True
  save(request['Response'],{'Analysis_Label':LABEL,'Mode':mode,'Completed':complete,'Result':result,'New_Model_Fits':0,'Step6':'NOT STARTED'});return 0
 except BaseException as e:
  r={'Analysis_Label':LABEL,'Status':'FAIL','Mode':mode,'Reason':str(e),'Traceback':traceback.format_exc(),'S12_Complete':False,'Supplementary_Nonlinear_Analysis_Complete':False,'New_Model_Fits':0,'Step6':'NOT STARTED'};save(Path(request['Response']).with_name('Failure.json'),r);print('S12',mode,'FAIL',str(e),flush=True)
  if owner and mode=='package':owner.mark('S12_PACKAGES','FAIL',r,str(e))
  return 1
 finally:
  if lock.exists() and obj(pin(lock))==record:lock.unlink()
if __name__=='__main__':sys.exit(main(sys.argv[1]))
