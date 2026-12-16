"""Exact inherited isolated-runtime helpers; scoped to the13 frozen full-source procedures by ORDER."""
import csv,hashlib,importlib.metadata as md,io,json,os,platform,subprocess,sys,time,uuid,venv,zipfile
from pathlib import Path
from batch_common import *

def child_env():
    e=os.environ.copy()
    for k in ['PYTHONPATH','PYTHONHOME','PIP_TARGET','PIP_PREFIX','PIP_USER']:e.pop(k,None)
    e.update(MPLBACKEND='Agg',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PIP_CONFIG_FILE=os.devnull);return e

def command(args,log):
    with Path(log).open('w',encoding='utf-8') as f:
        p=subprocess.Popen([str(a) for a in args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=child_env(),bufsize=1)
        for line in p.stdout:
            f.write(line);f.flush()
            if line.startswith(('P0','CB0','LG0','SHARED','GUARD')):print(line.rstrip(),flush=True)
        p.wait()
    if p.returncode:raise RuntimeError('Worker failed; inspect '+str(log)+'\n'+'\n'.join(Path(log).read_text(errors='replace').splitlines()[-12:]))

def environment(run):
    run=Path(run);dest=run/'environment/Environment_Receipt.json'
    if dest.exists():return read(dest)
    result={'Status':'FAIL'}
    try:
        integrity(run);expected=read(run/'method/Accepted_Environment.json');py=Path(read(run/'method/Recorded_Worker.json')['Worker_Python']);mode='REUSED_RECORDED_ISOLATED_SYNTHETIC_ENVIRONMENT'
        if not py.is_file():
            need(sys.version_info[:2]==(3,13),'Use a Python3.13 Colab runtime; keep study-model environments unchanged')
            root=Path('/content')/('s6_batch_env_'+run.name);need(not root.exists(),'Unreceipted environment already exists; create a new run')
            venv.EnvBuilder(with_pip=False).create(root);py=root/'bin/python';wheels=root/'wheels';wheels.mkdir();driver=[sys.executable,'-I','-m','pip','--python',py];lock=run/'method/Requirements_With_Hashes.txt'
            command(driver+['download','--require-hashes','--only-binary=:all:','-r',lock,'--dest',wheels],run/'environment/Download.log')
            command(driver+['install','--require-hashes','--no-index','--find-links',wheels,'-r',lock,'--report',run/'environment/Install.json'],run/'environment/Install.log')
            command(driver+['check'],run/'environment/Pip_Check.log');mode='RESTORED_NEW_ISOLATED_ENVIRONMENT_FROM_FROZEN_HASH_LOCK'
        probe="import importlib.metadata as m,json,platform,sys;print(json.dumps({'Python':platform.python_version(),'Prefix':sys.prefix,'Base_Prefix':sys.base_prefix,'Packages':{d.metadata['Name'].lower().replace('_','-'):{'Version':d.version,'Location':str(d.locate_file(''))} for d in m.distributions() if d.metadata.get('Name')}}))"
        actual=json.loads(subprocess.check_output([str(py),'-I','-c',probe],text=True,env=child_env()));need(actual['Prefix']!=actual['Base_Prefix'],'Worker is not isolated')
        need(actual['Python']==expected['Python'],'Frozen tested Python differs: expected '+expected['Python']+', observed '+actual['Python']+'; select compatible runtime; no tolerance or version relaxation')
        for k,v in expected['Packages'].items():need(actual['Packages'].get(k,{}).get('Version')==v['Version'],'Frozen explainer package differs: '+k)
        for k in expected['Packages']:need(Path(actual['Packages'][k]['Location']).resolve().is_relative_to(Path(actual['Prefix']).resolve()),'Imported dependency escapes isolated environment: '+k)
        for proc,u in read(run/'private/Unit_Bindings.json').items():
            recorded=u['Phase0_Result']['Environment'];need(actual['Python']==recorded['Python'],'Serialized-state Python differs: '+proc)
            for k,v in recorded['Packages'].items():need(actual['Packages'].get(k,{}).get('Version')==v['Version'],'Serialized-state package differs: '+proc+'/'+k)
        put(run/'environment/Actual_Environment.json',actual);result={'Status':'PASS','Python':str(py),'Mode':mode,'Actual':file_pin(run/'environment/Actual_Environment.json'),'Global_Installs':False}
    except Exception as ex:result={'Status':'FAIL','Reason':type(ex).__name__+': '+str(ex)}
    put(dest,result);print('ENVIRONMENT:',result['Status'],result.get('Reason',''),flush=True);return result

def execute(run,stage):
    run=Path(run);need(stage in ['GUARD_SELF_TEST','SHARED',*ORDER],'Out-of-batch stage prohibited')
    if (run/'reports/Batch_Stop.json').exists():print('BATCH STOPPED:',read(run/'reports/Batch_Stop.json'));return
    if read(run/'reports/Input_Binding.json')['Status']!='PASS' or not (run/'environment/Environment_Receipt.json').exists() or read(run/'environment/Environment_Receipt.json')['Status']!='PASS':print(stage,'NOT RUN: input/environment binding is not PASS');return
    if stage!='GUARD_SELF_TEST' and (not (run/'reports/Fitting_Guard_SelfTest.json').exists() or read(run/'reports/Fitting_Guard_SelfTest.json')['Status']!='PASS'):
        print(stage,'NOT RUN: fitting-guard self-test must PASS first');return
    if stage not in ['GUARD_SELF_TEST','SHARED']:
        if not (run/'private/Shared_Receipt.json').exists() or read(run/'private/Shared_Receipt.json')['Status']!='PASS':print(stage,'NOT RUN: shared membership/eligibility check not PASS');return
        earlier=ORDER[:ORDER.index(stage)]
        if any(not (run/'families'/p/'Verification_Receipt.json').exists() for p in earlier):print('Run earlier requested family cells first:',earlier);return
    dest=run/'reports/Fitting_Guard_SelfTest.json' if stage=='GUARD_SELF_TEST' else run/'private/Shared_Receipt.json' if stage=='SHARED' else run/'families'/stage/'Verification_Receipt.json'
    if dest.exists():print('Existing stage preserved:',dest);return read(dest)
    try:
        integrity(run);py=read(run/'environment/Environment_Receipt.json')['Python'];print('RUNNING',stage,'-- outputs saved before proceeding',flush=True)
        # -I excludes cwd, so bootstrap only the explicitly pinned code directory.
        bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')"
        command([py,'-I','-c',bootstrap,run/'code',run/'code/batch_worker.py','--run',run,'--stage',stage],run/'reports'/(stage+'_Worker.log'))
        result=read(dest);print(stage,result['Status'],result.get('Reason',''),flush=True);return result
    except Exception as ex:
        if not dest.exists():put(dest,{'Status':'FAIL','Reason':str(ex),'Observed_Runtime_Seconds':None,'Unit':stage,'Verified_Outputs':False})
        if isinstance(ex,SharedFailure) and not (run/'reports/Batch_Stop.json').exists():put(run/'reports/Batch_Stop.json',{'Reason':str(ex),'Scope':'SHARED_INPUT_IDENTITY'})
        print(stage,'FAILED; preserved logs:',ex,flush=True);return read(dest)
