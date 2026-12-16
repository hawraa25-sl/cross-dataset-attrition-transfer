"""Exact inherited isolated-runtime helpers; scoped to the13 frozen full-source procedures by ORDER."""
import csv,hashlib,importlib.metadata as md,io,json,os,platform,subprocess,sys,time,uuid,venv,zipfile
from pathlib import Path
from stability_common import *

def child_env():
    e=os.environ.copy()
    for k in ['PYTHONPATH','PYTHONHOME','PIP_TARGET','PIP_PREFIX','PIP_USER']:e.pop(k,None)
    e.update(MPLBACKEND='Agg',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PIP_CONFIG_FILE=os.devnull);return e

def command(args,log):
    with Path(log).open('w',encoding='utf-8') as f:
        p=subprocess.Popen([str(a) for a in args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=child_env(),bufsize=1)
        for line in p.stdout:
            f.write(line);f.flush()
            if line.startswith(('STABILITY','BOOTSTRAP','BOUND','ENVIRONMENT')):print(line.rstrip(),flush=True)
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
        put(run/'environment/Actual_Environment.json',actual);result={'Status':'PASS','Python':str(py),'Mode':mode,'Actual':pin(run/'environment/Actual_Environment.json'),'Global_Installs':False}
    except Exception as ex:result={'Status':'FAIL','Reason':type(ex).__name__+': '+str(ex)}
    put(dest,result);print('ENVIRONMENT:',result['Status'],result.get('Reason',''),flush=True);return result
