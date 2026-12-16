"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Fresh-interpreter S4 worker. Only registered synthetic compatibility actions are allowed.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,sys,os,hashlib,importlib.util,traceback,time
def h(b):return hashlib.sha256(b).hexdigest()
request_path=Path(sys.argv[1]);request_bytes=request_path.read_bytes()
assert h(request_bytes)==sys.argv[2],'Worker request hash differs'
q=json.loads(request_bytes)
assert q['Action'] in ['PREPARE','GROUP','FINALIZE'],'Unregistered S4 action'
assert os.getpid()!=q['Parent_PID'] and os.getppid()==q['Parent_PID'],'Worker is not the spawned child'
assert Path(sys.executable).resolve()==Path(q['Python_Executable']).resolve(),'Worker Python executable differs'
sources={}
for name,pin in q['Sources'].items():
    b=Path(pin['Path']).read_bytes();assert h(b)==pin['SHA256'],'Worker code hash differs '+name
    sources[name]=b.decode('utf-8')
assert q['Code_Identities']=={n:h(v.encode()) for n,v in sources.items()},'Code set differs'
key='supp_s4_controller_'+q['Code_Identities']['supplementary_s4_run_v1.py'][:16]
spec=importlib.util.spec_from_file_location(key,q['Sources']['supplementary_s4_run_v1.py']['Path'])
m=importlib.util.module_from_spec(spec);sys.modules[key]=m
sys.dont_write_bytecode=True;spec.loader.exec_module(m)
r=m.S4Run(q['Configuration'],sources)
assert r.id==q['Run_ID']
def worker_summary(delivery):
    state=json.loads(Path(delivery['Completion_Receipt']['Path']).read_bytes())
    for check in state['Mandatory_Checks']:
        print(check['Check_ID'],check['Status'],check.get('Failure_Reason',''),flush=True)
    print('S4 COMPLETE:',state['S4_Complete'],'| Freeze PENDING | substantive training NOT RUN',flush=True)
    print('EXTERNAL DELIVERY:',json.dumps(delivery),flush=True)
r.display_receipt=worker_summary  # Child emits text; notebook displays the saved tables after read-back.
spawn=Path(q['Spawn_Receipt_Path'])
for _ in range(100):
    if spawn.is_file():break
    time.sleep(.1)
assert spawn.is_file(),'Missing exact parent spawn receipt'
sp=json.loads(spawn.read_bytes())
assert sp['Worker_PID']==os.getpid() and sp['Request_SHA256']==h(request_bytes),'Spawn receipt identity differs'
assert sp['Nonce']==q['Nonce'],'Spawn nonce differs'
identity=m._s4_process_identity()
launch=datetime.fromisoformat(q['Parent_Launch_UTC'])
assert abs(identity['Start_Epoch_Seconds']-launch.timestamp())<30,'Worker birth not consistent with this launch'
if r.completed:
    r.finish()
    sys.exit(0 if r.completed_receipt['S4_Complete'] else 2)
r.unique_save(r.out/'worker_execution','Verified_Worker',{
    'Request':{'Path':str(request_path),'SHA256':h(request_bytes)},
    'Spawn_Receipt':{'Path':str(spawn),'SHA256':h(spawn.read_bytes())},
    'Actual_Process':identity,'Parent_PID':os.getppid(),'Action':q['Action'],
    'Worker_Only_Execution':True,'Scientific_Methods_Changed':False,
    'Request_Content':q,'Spawn_Content':sp
})
if r.completed:
    r.finish()
    sys.exit(0 if r.completed_receipt['S4_Complete'] else 2)
authority=r.one_global('S4_AUTHORITY',r.authority)
env=r.one_global('S4_ENVIRONMENT',r.environment) if authority=='PASS' else 'BLOCKED'
# Preserve the original installation evidence as part of the source-identity audit.
for pin in q['Preserved_Installation_Evidence']:
    assert Path(pin['Path']).is_file() and m.filehash(pin['Path'])==pin['SHA256'],'Preserved installation evidence changed'
    r.bound['ORIGINAL_INSTALL_'+pin['SHA256'][:16]]=pin
if q['Action']=='PREPARE':
    print('FRESH WORKER PREPARATION:',authority,env,flush=True)
    sys.exit(0 if authority==env=='PASS' else 2)
if q['Action']=='GROUP':
    if authority==env=='PASS':
        r.run_group(q['Family'],q['Feature_Configuration'])
        selected=[v for v in r.suite.checks if v['Family']==q['Family'] and v['Configuration']==q['Feature_Configuration']]
        expected=[v for v in r.required_tests() if v[:2]==(q['Family'],q['Feature_Configuration'])]
        ok=len(selected)==len(expected) and all(v['Status']=='PASS' for v in selected)
        print('FRESH WORKER GROUP:',q['Family'],q['Feature_Configuration'],'PASS' if ok else 'FAIL',flush=True)
        sys.exit(0 if ok else 2)
    sys.exit(2)
if authority==env=='PASS':
    try:r.prepare_suite()
    except Exception as exc:
        r.one_global('S4_FINAL_RECOVERY',lambda:m.need(False,str(exc)))
r.finish()
sys.exit(0 if r.completed_receipt['S4_Complete'] else 2)
