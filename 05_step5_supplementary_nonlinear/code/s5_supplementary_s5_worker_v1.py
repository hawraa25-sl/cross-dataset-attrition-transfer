"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S5 fresh-process entry point; no scientific fitting is authorized.
"""
from pathlib import Path
from datetime import datetime,timezone
import sys,os,json,hashlib,types,traceback
request=Path(sys.argv[1]);blob=request.read_bytes()
assert hashlib.sha256(blob).hexdigest()==sys.argv[2],'S5 launch request hash differs'
q=json.loads(blob)
assert os.getpid()!=q['Parent_PID'] and os.getppid()==q['Parent_PID'],'Not the fresh spawned S5 interpreter'
assert Path(sys.executable).resolve()==Path(q['Python_Executable']).resolve(),'S5 interpreter executable differs'
sources={}
for name,pin in q['Sources'].items():
    b=Path(pin['Path']).read_bytes()
    assert hashlib.sha256(b).hexdigest()==pin['SHA256'],'S5 code hash differs '+name
    sources[name]=b.decode('utf-8')
name='supplementary_s5_core_v1.py'
key='s5_core_'+hashlib.sha256(sources[name].encode()).hexdigest()[:16]
module=types.ModuleType(key);sys.modules[key]=module
sys.dont_write_bytecode=True
exec(compile(sources[name],name,'exec'),module.__dict__)
repair_name='supplementary_s5_csv_reader_repair_v1.py'
repair_key='s5_csv_reader_repair_'+hashlib.sha256(sources[repair_name].encode()).hexdigest()[:16]
repair=types.ModuleType(repair_key);sys.modules[repair_key]=repair
exec(compile(sources[repair_name],repair_name,'exec'),repair.__dict__)
run=repair.make_repaired_class(module)(q['Configuration'],sources)
if not run.completed:
    run.save(run.dirs['out']/'S5_Actual_Worker_Execution.json',{
        'Fresh_Interpreter_PID':os.getpid(),'Parent_PID':os.getppid(),'Python_Executable':sys.executable,
        'Started_UTC':datetime.now(timezone.utc).isoformat(),
        'Request':{'Path':str(request),'SHA256':hashlib.sha256(blob).hexdigest()},'Request_Content':q,
        'Code':run.code,'Execution_Scope':'Preparation only; fitting/prediction interfaces blocked by S5 environment guard'})
delivery=run.run()
sys.exit(0 if delivery['S5_Complete'] else 2)
