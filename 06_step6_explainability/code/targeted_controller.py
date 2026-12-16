"""Read-only predecessor binding and versioned targeted diagnostic orchestration."""
import ast,csv,hashlib,importlib.metadata as md,json,os,platform,shutil,subprocess,sys,traceback,uuid,venv,zipfile
from pathlib import Path
from datetime import datetime,timezone
EXPECTED_RUN='S6_PREFREEZE_SYNTHETIC_20261203T163917441363Z_70a8f7b8'
EXPECTED_INVENTORY='39387ea8be6226533b8a8b125c66d4bf9c789b95edcd25f1b2ae12f0e2bf31e3'
EXPECTED_WORKER='f0de3f6ab8effd713055412d53059f9385ed4b6eab1f961903d4cc87034f7ec4'
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def packages():return {d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions() if d.metadata.get('Name')}
def env():
    e=os.environ.copy()
    for k in ['PYTHONPATH','PYTHONHOME','PIP_TARGET','PIP_PREFIX','PIP_USER']:e.pop(k,None)
    e.update(MPLBACKEND='Agg',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PIP_CONFIG_FILE=os.devnull)
    return e
def command(args,log,timeout=1200):
    log=Path(log);log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('w',encoding='utf-8') as f:r=subprocess.run([str(a) for a in args],stdout=f,stderr=subprocess.STDOUT,env=env(),timeout=timeout)
    if r.returncode:raise RuntimeError(f'Command failed ({r.returncode}). Full log: {log}\n'+'\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[-12:]))
def create(old):
    old=Path(old)
    if old.name!=EXPECTED_RUN or not old.is_dir():raise FileNotFoundError(f'Exact original run missing or differs: {old}; no broad scan attempted')
    run=old.parent/('S6_TARGETED_EXPLAINER_DIAGNOSTICS_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);run.mkdir(exist_ok=False)
    for n in ['code','snapshot','environment','reports','results']:(run/n).mkdir()
    put(run/'Configuration.json',{'Original_Run':str(old),'Scope':'CATBOOST_AND_LIGHTGBM_SYNTHETIC_DIAGNOSTICS_ONLY','Original_LR_Pass_Reused_Not_Rerun':True,'No_Workaround_Adoption':True,'No_Freeze':True,'No_Employee_Data':True,'No_Attrition_Model_Training':True,'Child_MPLBACKEND':'Agg','Created_UTC':datetime.now(timezone.utc).isoformat()})
    put(run/'environment/Kernel_Before.json',{'Python':platform.python_version(),'Packages':packages()})
    print('NEW TARGETED RUN:',run,flush=True);return run
def verify_old(old):
    old=Path(old);p=old/'reports/Synthetic_Run_Artifact_Inventory_and_Hashes.json'
    if sha(p)!=EXPECTED_INVENTORY:raise ValueError('Exact predecessor inventory SHA-256 differs; do not select another run or override this check')
    records=read(p)['Files'];errors=[]
    for r in records:
        path=(old/r['File']).resolve()
        if not path.is_relative_to(old.resolve()):raise ValueError('Unsafe recorded predecessor path')
        if not path.is_file() or path.stat().st_size!=r['Bytes'] or sha(path)!=r['SHA256']:errors.append(r['File'])
    if errors:raise ValueError('Original recorded artifacts missing/changed: '+', '.join(errors))
    if sha(old/'code/synthetic_explainer_tests.py')!=EXPECTED_WORKER:raise ValueError('Executed synthetic worker identity differs')
    if read(old/'results/LR/Synthetic_Results_LR.json')['Status']!='PASS':raise ValueError('Original LR PASS is not present')
    return records
def bind(run):
    run=Path(run);old=Path(read(run/'Configuration.json')['Original_Run'])
    try:
        records=verify_old(old);copied=[]
        for r in records:
            name=r['File']
            selected=name.startswith(('code/','environment/')) and '__pycache__' not in name or name.endswith('traceback.txt') or name in ['results/LR/Synthetic_Results_LR.json','results/CATBOOST/Synthetic_Results_CATBOOST.json','results/LIGHTGBM/Synthetic_Results_LIGHTGBM.json'] or name.endswith('Worker.log')
            if selected:
                dst=run/'snapshot'/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old/name,dst);copied.append(r)
        inv=old/'reports/Synthetic_Run_Artifact_Inventory_and_Hashes.json';shutil.copyfile(inv,run/'snapshot/Original_Inventory.json')
        source=(old/'code/synthetic_explainer_tests.py').read_text(encoding='utf-8');tree=ast.parse(source)
        calls=[]
        for n in ast.walk(tree):
            if isinstance(n,ast.Call) and (isinstance(n.func,ast.Name) and n.func.id=='Pool' or isinstance(n.func,ast.Attribute) and n.func.attr in ['get_feature_importance','TreeExplainer','predict']):
                calls.append({'Original_Line':n.lineno,'Code':ast.get_source_segment(source,n)})
        (run/'reports/Exact_Saved_Source_Numbered.txt').write_text('\n'.join(f'{i+1}: {line}' for i,line in enumerate(source.splitlines())),encoding='utf-8')
        actual=read(old/'environment/Actual_Isolated_Environment.json');setup=read(old/'environment/Setup_Result.json');spec=read(old/'code/Test_Specification.json')
        assert setup['Status']=='PASS' and float(spec['SHAP_ATOL'])==1e-6 and float(spec['SHAP_RTOL'])==1e-6
        assert spec['Methods']['CATBOOST']=='CatBoost native ShapValues with explicit reference_data' and spec['Methods']['LIGHTGBM']=='TreeExplainer interventional, model_output=raw'
        report={'Status':'PASS','Original_Run':str(old),'Original_Inventory_SHA256':EXPECTED_INVENTORY,'Original_Worker_SHA256':EXPECTED_WORKER,'Original_Recorded_Files_Verified':len(records),'Original_Python':actual['Python'],'Original_Packages':{k:v['Version'] for k,v in actual['Packages'].items()},'Exact_Saved_Calls':sorted(calls,key=lambda r:r['Original_Line']),'Full_Tracebacks_Copied':[r['File'] for r in copied if r['File'].endswith('traceback.txt')],'LR_Status':'PASS — preserved original result; not rerun','Copied_Snapshot_Files':copied,'No_Registered_Method_Changed':True}
    except Exception as e:report={'Status':'FAIL','Error':str(e),'No_Tests_Authorized_By_Binding':True}
    put(run/'reports/Original_Run_Inspection.json',report);print('ORIGINAL RUN INSPECTION:',report['Status'],flush=True)
    if report['Status']=='PASS':print('Python',report['Original_Python'],'CatBoost',report['Original_Packages']['catboost'],'LightGBM',report['Original_Packages']['lightgbm'],'SHAP',report['Original_Packages']['shap'],'; LR PASS preserved',flush=True)
    else:print(report['Error'],flush=True)
    return report
def setup(run,recreate=True):
    run=Path(run);result_path=run/'environment/Diagnostic_Environment.json'
    if result_path.exists():return read(result_path)
    result={'Status':'NOT RUN','Reason':'Original-run binding is not PASS'}
    if read(run/'reports/Original_Run_Inspection.json')['Status']=='PASS':
        try:
            expected=read(run/'snapshot/environment/Actual_Isolated_Environment.json');original=read(run/'snapshot/environment/Setup_Result.json');py=Path(original['Worker_Python'])
            if not py.is_file():
                if not recreate:raise FileNotFoundError('Original isolated environment is gone; no testing. Set RECREATE_ENV_IF_MISSING=True to create a new isolated environment from its exact saved hash lock')
                if sys.version_info[:2]!=(3,13):raise RuntimeError('Use Python3.13 for the saved Linux/3.13 wheel lock. Do not upgrade the kernel or relax package identities')
                local=Path('/content')/('s6_targeted_env_'+run.name)
                if local.exists():raise FileExistsError(f'Unreceipted local environment already exists: {local}; use a new diagnostic run')
                venv.EnvBuilder(with_pip=False,system_site_packages=False).create(local);py=local/'bin/python'
                driver=[sys.executable,'-I','-m','pip','--python',str(py)];wheels=local/'wheels';wheels.mkdir()
                lock=run/'snapshot/environment/Resolved_Requirements_With_Hashes.txt'
                assert sha(lock)==original['Requirements_Lock_SHA256'],'Recorded environment lock changed'
                command(driver+['download','--only-binary=:all:','--require-hashes','-r',lock,'--dest',wheels],run/'environment/Download.log')
                command(driver+['install','--no-index','--find-links',wheels,'--require-hashes','-r',lock,'--report',run/'environment/Install_Report.json'],run/'environment/Install.log')
                command(driver+['check'],run/'environment/Pip_Check.log')
                mode='NEW_ISOLATED_ENVIRONMENT_FROM_ORIGINAL_HASH_LOCK'
            else:mode='REUSED_ORIGINAL_ISOLATED_TEST_ENVIRONMENT_WITHOUT_INSTALLING'
            probe="import importlib.metadata as m,json,platform,sys;print(json.dumps({'Python':platform.python_version(),'Prefix':sys.prefix,'Base_Prefix':sys.base_prefix,'Packages':{d.metadata['Name'].lower().replace('_','-'):{'Version':d.version,'Location':str(d.locate_file(''))} for d in m.distributions() if d.metadata.get('Name')}}))"
            actual=json.loads(subprocess.check_output([str(py),'-I','-c',probe],text=True,env=env()))
            mismatch=[k for k,v in expected['Packages'].items() if actual['Packages'].get(k,{}).get('Version')!=v['Version']]
            if mismatch:raise ValueError('Observed package versions differ from original run: '+', '.join(mismatch))
            assert actual['Prefix']!=actual['Base_Prefix'],'Worker is not isolated'
            assert all(Path(actual['Packages'][k]['Location']).resolve().is_relative_to(Path(actual['Prefix']).resolve()) for k in expected['Packages']),'A dependency is outside the isolated environment'
            assert actual['Python'].split('.')[:2]==['3','13'],'Worker Python minor differs from intended profile'
            put(run/'environment/Actual_Diagnostic_Environment.json',actual)
            result={'Status':'PASS','Worker_Python':str(py),'Mode':mode,'All_Original_Package_Versions_Match':True,'Original_Python':expected['Python'],'Actual_Python':actual['Python'],'Patch_Matches':actual['Python']==expected['Python'],'Child_MPLBACKEND':'Agg','Ensurepip_Invoked':False,'Kernel_Packages_Installed':False}
        except Exception as e:result={'Status':'FAIL','Reason':str(e)};(run/'environment/Setup_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    put(result_path,result);print('DIAGNOSTIC ENVIRONMENT:',result['Status'],result.get('Reason',''),flush=True);return result
def execute(run,family):
    run=Path(run);dest=run/'results'/family;dest.mkdir(parents=True,exist_ok=True);receipt=dest/'Execution_Receipt.json'
    if receipt.exists():print('Existing diagnostic preserved for',family);return read(receipt)
    environment=read(run/'environment/Diagnostic_Environment.json')
    result={'Family':family,'Status':'NOT RUN','Reason':'Required inspection/environment did not pass'}
    if environment['Status']=='PASS':
        try:
            verify_old(read(run/'Configuration.json')['Original_Run'])
            for r in read(run/'code/Diagnostic_Source_Hashes.json')['Files']:
                assert sha(run/'code'/r['File'])==r['SHA256'],'New diagnostic source changed'
            command([environment['Worker_Python'],'-I',run/'code/targeted_worker.py','--run',run,'--family',family],dest/'Worker.log')
            result={'Family':family,'Status':'PASS','Meaning':'Diagnostic probes completed; not a registered-method PASS or workaround adoption','Evidence':str(dest/'Family_Diagnostics.json')}
            data=read(dest/'Family_Diagnostics.json')
            for f in data['Fixtures']:print(family,f['Fixture'],f.get('Observed_Label_Requirement',f.get('Attribution')),flush=True)
        except Exception as e:result={'Family':family,'Status':'FAIL','Reason':str(e)};print(str(e),flush=True)
    put(receipt,result);return result
def finish(run):
    run=Path(run)
    prior=run.with_name(run.name+'_Review.zip');seal=prior.with_name(prior.name+'.seal.json')
    if prior.exists():
        if not seal.is_file() or read(seal).get('SHA256')!=sha(prior):raise RuntimeError('Previous ZIP finalization incomplete or changed; preserve this run and inspect it')
        print('Existing sealed diagnostic preserved:',prior);return read(run/'reports/Targeted_Diagnostic_Summary.json')
    old=Path(read(run/'Configuration.json')['Original_Run']);integrity='PASS';errors=[]
    try:verify_old(old)
    except Exception as e:integrity='FAIL';errors.append(str(e))
    before=read(run/'environment/Kernel_Before.json');unchanged=before['Packages']==packages()
    put(run/'environment/Kernel_Preservation.json',{'Status':'PASS' if unchanged else 'FAIL','Version_Manifest_Unchanged':unchanged,'Worker_Backend_Override':'Agg; does not change explainer method or tolerance'})
    families={};flat=[]
    for family in ['CATBOOST','LIGHTGBM']:
        p=run/'results'/family/'Family_Diagnostics.json'
        if p.exists():
            d=read(p);families[family]={'Diagnostic_Execution_Status':d['Diagnostic_Execution_Status'],'Fixtures':[]}
            for f in d['Fixtures']:
                row={k:f[k] for k in ['Fixture','Registered_No_Label_Retest','Reference_Labels_Alone_Resolve','Placeholder_Invariance','Observed_Label_Requirement','Registered_Native_Retest','Numeric_Control','Attribution','Toy_State_Unchanged'] if k in f}
                families[family]['Fixtures'].append(row)
                for r in f['Checks']:flat.append({'Family':family,'Fixture':f['Fixture'],**r})
        else:families[family]={'Diagnostic_Execution_Status':'NOT RUN' if not(run/'results'/family/'Execution_Receipt.json').exists() else read(run/'results'/family/'Execution_Receipt.json')['Status']}
    options=[{'Option':'CatBoost source-reference labels or label-invariant placeholders','Status':'FOR_REVIEW_ONLY','Condition':'Use observed label-location and invariance results. Placeholder success is not proof of invariance for all models/rows and is not adopted automatically.'},
      {'Option':'Model-agnostic exact or permutation explainer','Status':'NOT RUN — FOR_REVIEW_ONLY','Condition':'Retain the same source background and class1 raw-margin callable; specify native-category-safe masking, computational budget and stability; test before adopting.'},
      {'Option':'Native library contributions without explicit source background','Status':'NOT RUN — FOR_REVIEW_ONLY','Condition':'A separately labelled estimand/background convention; not interchangeable with registered interventional explanations.'},
      {'Option':'Documented scope decision','Status':'FOR_REVIEW_ONLY','Condition':'Retain original failures, update successor scope/registers explicitly; no automatic exclusion.'}]
    summary={'Original_Run':str(old),'New_Diagnostic_Run':str(run),'Original_LR_Status':'PASS — preserved; not rerun','Original_Record_Integrity_After_Diagnostics':integrity,'Errors':errors,'Kernel_Versions_Preserved':unchanged,'Families':families,'Review_Options':options,'Registered_Methods_Changed':False,'Workaround_Adopted':False,'Ready_For_Freeze_Review':False,'Reason':'Targeted diagnostics provide findings for a method/support disposition; they do not amend accepted v5 or close existing family failures.','Plan_Frozen':False,'Employee_Explanations':'NOT RUN','Domain_Classifier':'NOT RUN','Attrition_Model_Training':'NOT RUN'}
    put(run/'reports/Targeted_Diagnostic_Summary.json',summary)
    fields=['Family','Fixture','Check','Status','Observed','Error','Error_Type']
    with (run/'reports/Targeted_Checks.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader()
        for r in flat:w.writerow({**r,'Observed':json.dumps(r.get('Observed'),ensure_ascii=False)})
    files=sorted(p for p in run.rglob('*') if p.is_file());inventory=run/'reports/Inventory_and_Hashes.json'
    put(inventory,{'Files':[{'File':p.relative_to(run).as_posix(),'Bytes':p.stat().st_size,'SHA256':sha(p)} for p in files],'Self_Excluded':True});files.append(inventory)
    archive=run.with_name(run.name+'_Review.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,p.relative_to(run).as_posix())
    with zipfile.ZipFile(archive) as z:
        for p in files:assert hashlib.sha256(z.read(p.relative_to(run).as_posix())).hexdigest()==sha(p)
    put(archive.with_name(archive.name+'.seal.json'),{'ZIP':str(archive),'SHA256':sha(archive),'Ready_For_Freeze_Review':False,'No_Workaround_Adopted':True})
    print(json.dumps(summary['Families'],indent=2));print('LR PASS preserved. Original record integrity:',integrity,'\nDIAGNOSTIC ZIP:',archive,'\nNo workaround adopted; no freeze or employee explanations.');return summary
