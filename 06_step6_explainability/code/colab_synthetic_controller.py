"""Standard-library orchestration. Treats v5 registers as read-only metadata."""
import csv, hashlib, importlib.metadata, json, os, platform, subprocess, sys, traceback
import uuid, venv, zipfile
from pathlib import Path
from datetime import datetime, timezone

csv.field_size_limit(64*1024*1024)
FAMILIES=['LR','CATBOOST','LIGHTGBM']
PINS={'numpy':'2.4.6','scipy':'1.16.3','pandas':'2.2.3','scikit-learn':'1.6.1',
      'catboost':'1.2.8','lightgbm':'4.6.0','cloudpickle':'3.1.2','joblib':'1.6.0',
      'threadpoolctl':'3.7.0','shap':'0.54.1'}
FILE_NAMES={
 'plan':'Step6_Explainability_Stability_Analysis_Plan_v5_DRAFT.docx',
 'models':'Step6_Explanation_Experiment_Register_v2_DRAFT.csv',
 'explainers':'Step6_Explainer_Configuration_Register_v2_DRAFT.csv',
 'backgrounds':'Step6_Background_Data_Register_v2_DRAFT.csv',
 'metrics':'Step6_Stability_Metric_Register_v2_DRAFT.csv',
 'cases':'Step6_Local_Case_Register_v1_DRAFT.csv',
 'verification':'Step6_Verification_Plan_v2_DRAFT.csv',
 'acceptance':'Step6_Researcher_Settings_Acceptance_20261203.json',
 'settings':'Step6_Accepted_Design_Settings_v5.json',
 'reconciliation':'Step6_Plan_Register_Reconciliation_v5.json'}
MANIFEST='Step6_v5_Draft_Artifact_Inventory_and_Hashes.json'
SOURCE_ZIP_NAME='Step6_v5_Draft_Plan_and_Six_Registers_20261203.zip'
SOURCE_ZIP_SHA='aed4628bcdaf07becc98c3287a8ab76937dbfa8f2b0ad2d2aea84ab6fbd6e0e7'

def now():return datetime.now(timezone.utc).isoformat()
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def read_json(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def packages():
    return {d.metadata['Name'].lower().replace('_','-'):d.version for d in importlib.metadata.distributions() if d.metadata.get('Name')}
def inside(path,root):
    p=Path(path).resolve();r=Path(root).resolve()
    if not p.is_relative_to(r):raise ValueError(f'Configured input is outside Step6_Project: {p}')
    return p
def create_run(root):
    root=Path(root)
    if not root.is_dir():raise FileNotFoundError(f'Step6_Project is not accessible: {root}. Mount the correct Drive first.')
    rid='S6_PREFREEZE_SYNTHETIC_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
    run=root/'09_verification'/rid;run.mkdir(parents=True,exist_ok=False)
    for sub in ['code','inputs','environment','results','reports']: (run/sub).mkdir()
    write_json(run/'environment/Kernel_Before.json',{'Python':platform.python_version(),'Executable':sys.executable,'Packages':packages(),'Recorded_UTC':now()})
    write_json(run/'Run_Configuration.json',{'Run_ID':rid,'Started_UTC':now(),'Scope':'PRE_FREEZE_SYNTHETIC_EXPLAINER_COMPATIBILITY_ONLY','Plan_Frozen':False,'Employee_Explanations_Allowed':False,'Research_Model_Loading_Allowed':False,'Domain_Classifier_Allowed':False,'Direct_Package_Pins':PINS,'Recorded_Phase0_Python_Reference':'3.13.18','Target_Python_Major_Minor':[3,13]})
    print('NEW SYNTHETIC RUN:',run,flush=True)
    return run

def locate(root,explicit_dir=None,explicit_zip=None):
    root=Path(root);gov=root/'01_governance'
    if explicit_dir and explicit_zip:raise ValueError('Set only V5_SOURCE_DIR or V5_SOURCE_ZIP, not both.')
    if explicit_dir:
        p=inside(explicit_dir,root)
        if not p.is_dir():raise FileNotFoundError(f'Explicit v5 folder is missing: {p}')
        return 'folder',p
    if explicit_zip:
        p=inside(explicit_zip,root)
        if not p.is_file():raise FileNotFoundError(f'Explicit v5 ZIP is missing: {p}')
        return 'zip',p
    folders=[];archives=[];visited=0
    # Only targeted governance metadata discovery; never scans Phase 0 evidence/model roots.
    if (root/FILE_NAMES['plan']).is_file():folders.append(root)
    if (root/SOURCE_ZIP_NAME).is_file():archives.append(root/SOURCE_ZIP_NAME)
    for p in [root/'PLAN_v5_DRAFT_REGISTERS_20261203',root/'01_governance/PLAN_v5_DRAFT_REGISTERS_20261203']:
        if (p/FILE_NAMES['plan']).is_file():folders.append(p)
    if gov.is_dir():
        for base,dirs,names in os.walk(gov,followlinks=False):
            visited+=1
            if visited>500:raise RuntimeError('Bounded governance search exceeded 500 folders. Set the exact V5_SOURCE_DIR; no broad scan was run.')
            p=Path(base)
            if len(p.relative_to(gov).parts)>=5:dirs[:]=[]
            dirs[:]=[n for n in dirs if not n.startswith('.')]
            if FILE_NAMES['plan'] in names:folders.append(p)
            archives.extend(p/n for n in names if n.startswith('Step6_v5_Draft_Plan_and_Six_Registers_20261203') and n.endswith('.zip'))
    folders=sorted(set(folders));archives=sorted(set(archives))
    if len(folders)>1:raise ValueError('Duplicate v5 folders; do not choose automatically. Set V5_SOURCE_DIR to one exact folder:\n'+'\n'.join(map(str,folders)))
    if folders:return 'folder',folders[0]
    if len(archives)>1:raise ValueError('Duplicate candidate ZIPs. Set V5_SOURCE_ZIP explicitly:\n'+'\n'.join(map(str,archives)))
    if archives:return 'zip',archives[0]
    raise FileNotFoundError('No exact v5 plan folder or original v5 ZIP found in the bounded Step6_Project/01_governance search or direct project locations. Missing required names:\n'+'\n'.join(FILE_NAMES.values())+'\nSave the ORIGINAL downloaded v5 package under Step6_Project/01_governance, or set its exact folder/ZIP path. No registers were recreated.')

def bind_inputs(root,run,expected,explicit_dir=None,explicit_zip=None):
    run=Path(run);rows=[];issues=[];source_files=[]
    try:
        kind,source=locate(root,explicit_dir,explicit_zip)
        archive=None
        if kind=='zip':
            if sha(source)!=SOURCE_ZIP_SHA:raise ValueError(f'ZIP identity mismatch: {source}; expected {SOURCE_ZIP_SHA}; observed {sha(source)}')
            archive=zipfile.ZipFile(source)
            if len(set(archive.namelist()))!=len(archive.namelist()):raise ValueError('Duplicate ZIP member names')
            source_files=[{'Path':str(source),'SHA256':SOURCE_ZIP_SHA}]
        def read_source(name):
            if archive:
                try:return archive.read(name)
                except KeyError:raise FileNotFoundError(f'Required ZIP member missing: {source}::{name}')
            p=source/name
            if not p.is_file():raise FileNotFoundError(f'Required exact file missing: {p}')
            return p.read_bytes()
        for name in FILE_NAMES.values():
            try:
                raw=read_source(name);observed=hashlib.sha256(raw).hexdigest()
                if observed!=expected[name]['SHA256'] or len(raw)!=expected[name]['Bytes']:
                    raise ValueError(f'{name}: identity mismatch; expected SHA256={expected[name]["SHA256"]}, bytes={expected[name]["Bytes"]}; observed SHA256={observed}, bytes={len(raw)}; source={source}')
                (run/'inputs'/name).write_bytes(raw)
                rows.append({'File':name,'Status':'PASS','Source':str(source)+(f'::{name}' if archive else '/'+name),'SHA256':observed,'Bytes':len(raw)})
                if not archive:source_files.append({'Path':str(source/name),'SHA256':observed})
            except Exception as exc:issues.append(str(exc));rows.append({'File':name,'Status':'FAIL','Details':str(exc)})
        # Manifest is optional only because the required identities are independently pinned above.
        manifest_available=MANIFEST in archive.namelist() if archive else (source/MANIFEST).is_file()
        if manifest_available:
            raw=read_source(MANIFEST);observed=hashlib.sha256(raw).hexdigest()
            if observed!=expected[MANIFEST]['SHA256']:issues.append(f'Inventory identity mismatch: {source}/{MANIFEST}; expected {expected[MANIFEST]["SHA256"]}, observed {observed}')
            else:
                (run/'inputs'/MANIFEST).write_bytes(raw)
                inv={r['File']:r for r in json.loads(raw)['Files']}
                for name in FILE_NAMES.values():
                    if inv.get(name,{}).get('SHA256')!=expected[name]['SHA256']:issues.append(f'Inventory disagrees for {name}')
        if archive:archive.close()
        if issues:raise ValueError('\n'.join(issues))
        tables={k:list(csv.DictReader((run/'inputs'/name).open(encoding='utf-8-sig',newline=''))) for k,name in FILE_NAMES.items() if name.endswith('.csv')}
        plan_hash=expected[FILE_NAMES['plan']]['SHA256']
        for key,table in tables.items():
            if not table:raise ValueError(f'Register is empty: {FILE_NAMES[key]}')
            if any(r['Plan_SHA256']!=plan_hash or r['Register_Status']!='DRAFT_NOT_FROZEN' for r in table):raise ValueError(f'Register plan/status binding inconsistent: {FILE_NAMES[key]}')
        configs=tables['explainers'];settings=read_json(run/'inputs'/FILE_NAMES['settings']);acceptance=read_json(run/'inputs'/FILE_NAMES['acceptance']);recon=read_json(run/'inputs'/FILE_NAMES['reconciliation'])
        if recon['Status']!='PASS' or recon['Inconsistencies']:raise ValueError('Original static reconciliation does not report PASS with no inconsistencies')
        if acceptance['Decision_ID']!='S6_SETTINGS_ACCEPTANCE_20261203_AUC055' or acceptance['Plan_Frozen'] is not False:raise ValueError('Acceptance identity/freeze status differs')
        if settings['Tier']['Tier1_AUC_Min']!=.55 or settings['Background']['Seed_Base']!=61203:raise ValueError('Accepted design settings differ')
        if not all(r['Execution_Status']=='NOT RUN' for t in tables.values() for r in t):raise ValueError('Pinned source draft execution status unexpectedly differs')
        methods={};config_ids={f:[] for f in FAMILIES}
        canonical={'LR':'LinearExplainer Independent masker','CATBOOST':'CatBoost native ShapValues with explicit reference_data','LIGHTGBM':'TreeExplainer interventional, model_output=raw'}
        for r in configs:
            f={'Logistic Regression':'LR','CatBoost':'CATBOOST','LightGBM':'LIGHTGBM'}[r['Model_Family']]
            if r['Method']!=canonical[f] or r['Output_Scale']!='RAW_POSITIVE_ATTRITION_CLASS_MARGIN' or r['Positive_Class']!='1':raise ValueError(f'Unsupported registered interface {r["Explainer_Config_ID"]}: {r["Method"]}')
            if r['Automatic_Fallback_Allowed']!='FALSE':raise ValueError('Unexpected fallback permission')
            methods[f]=r['Method'];config_ids[f].append(r['Explainer_Config_ID'])
        if set(methods)!=set(FAMILIES):raise ValueError('One required explainer family missing')
        ats={float(r['SHAP_ATOL']) for r in configs};rts={float(r['SHAP_RTOL']) for r in configs}
        if len(ats)!=1 or len(rts)!=1:raise ValueError('Different registered tolerances require an explicit test mapping')
        spec={'Purpose':'PRE_FREEZE_SYNTHETIC_ONLY','Methods':methods,'Applicable_Explainer_Config_IDs':config_ids,'Pins':PINS,
              'SHAP_ATOL':next(iter(ats)),'SHAP_RTOL':next(iter(rts)),'Background_Seed_Base':settings['Background']['Seed_Base'],
              'Plan_SHA256':plan_hash,'No_Employee_Or_Stored_Model_Reads':True,'No_Fallback':True}
        write_json(run/'code/Test_Specification.json',spec)
        receipt={'Status':'PASS','Rows':rows,'Source_Kind':kind,'Source':str(source),'Source_Identity_Records':source_files,
                 'Plan_SHA256':plan_hash,'Register_Count':6,'Register_Rows':{k:len(t) for k,t in tables.items()},'Issues':[],
                 'Recreated_Registers':False,'Source_Registers_Modified':False,'Bounded_Metadata_Search_Only':True}
    except Exception as exc:
        receipt={'Status':'FAIL','Rows':rows,'Issues':list(dict.fromkeys(issues+[str(exc)])),'Recreated_Registers':False,'Source_Registers_Modified':False}
    write_json(run/'reports/Input_Identity_Binding.json',receipt)
    print('INPUT BINDING:',receipt['Status'],flush=True)
    for issue in receipt.get('Issues',[]):print(issue,flush=True)
    return receipt

def clean_subprocess_env():
    env=os.environ.copy()
    env.pop('PYTHONPATH',None);env.pop('PYTHONHOME',None)
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='1'
    return env
def command(args,log,timeout=1800):
    log=Path(log);log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('w',encoding='utf-8') as f:
        p=subprocess.run([str(a) for a in args],stdout=f,stderr=subprocess.STDOUT,timeout=timeout,env=clean_subprocess_env())
    if p.returncode:
        tail='\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[-14:])
        raise RuntimeError(f'Command failed ({p.returncode}); log={log}\n{tail}')
    return p.returncode

def setup_environment(run,local_base='/content'):
    run=Path(run);result_path=run/'environment/Setup_Result.json'
    if result_path.exists():return read_json(result_path)
    if read_json(run/'reports/Input_Identity_Binding.json')['Status']!='PASS':
        result={'Status':'NOT RUN','Details':'Required v5 identities failed; no environment installation attempted'}
    elif sys.version_info[:2]!=(3,13):
        result={'Status':'NOT RUN','Details':f'Current Python={platform.python_version()}. Use a fresh Colab Python 3.13 runtime (recorded Phase0 reference 3.13.18), then rerun from Cell1 as a NEW run. Restart alone does not change Python versions. No kernel packages were installed.'}
    else:
        try:
            local=Path(local_base)/('s6_synthetic_env_'+run.name)
            if local.exists():raise FileExistsError(f'Local environment already exists without a setup receipt: {local}; use a new run')
            local.parent.mkdir(parents=True,exist_ok=True)
            print('Creating isolated environment; the notebook kernel/frozen inference packages are untouched.',flush=True)
            # Colab may lack ensurepip. Create the SAME isolated environment
            # without bootstrapping pip, then explicitly target it with the
            # kernel's existing pip driver. This never installs into the kernel.
            driver_version=importlib.metadata.version('pip')
            driver_parts=tuple(int(x) for x in driver_version.split('.')[:2])
            if driver_parts<(22,3):raise RuntimeError(f'Existing pip {driver_version} lacks --python support; no kernel upgrade attempted.')
            venv.EnvBuilder(with_pip=False,system_site_packages=False).create(local)
            py=local/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            pip_driver=[sys.executable,'-I','-m','pip','--python',str(py)]
            write_json(run/'environment/Pip_Driver.json',{'Version':driver_version,'Driver_Python':sys.executable,'Target_Python':str(py),'Ensurepip_Invoked':False,'Kernel_Install_Allowed':False,'Reference':'https://pip.pypa.io/en/stable/topics/python-option/'})
            wheels=local/'wheelhouse';wheels.mkdir()
            req=run/'code/Direct_Requirements.txt';req.write_text(''.join(f'{k}=={v}\n' for k,v in sorted(PINS.items())),encoding='utf-8')
            print('Downloading wheels for the pinned profile; this can take several minutes.',flush=True)
            command(pip_driver+['download','--disable-pip-version-check','--only-binary=:all:','--dest',wheels,'-r',req],run/'environment/Wheel_Download.log')
            wheel_records=[];locks=[]
            for wheel in sorted(wheels.glob('*.whl')):
                parts=wheel.name.split('-');name=parts[0].replace('_','-').lower();version=parts[1];h=sha(wheel)
                wheel_records.append({'Distribution':name,'Version':version,'Wheel':wheel.name,'Bytes':wheel.stat().st_size,'SHA256':h})
                locks.append(f'{name}=={version} --hash=sha256:{h}')
            if len({r['Distribution'] for r in wheel_records})!=len(wheel_records):raise ValueError('Multiple versions/wheels for one distribution; resolve explicitly')
            lock=run/'environment/Resolved_Requirements_With_Hashes.txt';lock.write_text('\n'.join(locks)+'\n',encoding='utf-8')
            write_json(run/'environment/Wheel_Identity_Manifest.json',{'Wheels':wheel_records,'Local_Wheelhouse':str(wheels),'Frozen_Model_Environment_Modified':False})
            print('Installing only inside the isolated worker environment.',flush=True)
            command(pip_driver+['install','--disable-pip-version-check','--no-index','--find-links',wheels,'--require-hashes','-r',lock,'--report',run/'environment/Install_Report.json'],run/'environment/Install.log')
            command(pip_driver+['check'],run/'environment/Pip_Check.log')
            command(pip_driver+['freeze','--all'],run/'environment/Complete_Pip_Freeze.txt')
            probe="import importlib.metadata as m,json,platform,sys; print(json.dumps({'Python':platform.python_version(),'Executable':sys.executable,'Prefix':sys.prefix,'Base_Prefix':sys.base_prefix,'Platform':platform.platform(),'Packages':{d.metadata['Name'].lower().replace('_','-'):{'Version':d.version,'Location':str(d.locate_file(''))} for d in m.distributions() if d.metadata.get('Name')}}))"
            data=subprocess.check_output([str(py),'-I','-c',probe],text=True,env=clean_subprocess_env());actual=json.loads(data)
            write_json(run/'environment/Actual_Isolated_Environment.json',actual)
            bad=[f'{k}: expected {v}, observed {actual["Packages"].get(k)}' for k,v in PINS.items() if actual['Packages'].get(k,{}).get('Version')!=v]
            if bad:raise ValueError('\n'.join(bad))
            if actual['Prefix']==actual['Base_Prefix']:raise ValueError('Worker is not isolated in a virtual environment')
            if any(not Path(actual['Packages'][k]['Location']).resolve().is_relative_to(local.resolve()) for k in PINS):raise ValueError('A tested dependency resolved outside the isolated environment')
            result={'Status':'PASS','Worker_Python':str(py),'Local_Environment':str(local),'Python':actual['Python'],'Direct_Pins':PINS,
                    'Resolved_Wheel_Count':len(wheel_records),'Requirements_Lock_SHA256':sha(lock),'Restart_Required_Between_Cells':False,
                    'Isolation':'New subprocess for each family; no system-site-packages; no global pip install',
                    'Python_Patch_Note':'Actual patch recorded; reference is3.13.18. Synthetic checks alone do not prove stored-model inference compatibility.'}
        except Exception as exc:
            result={'Status':'FAIL','Details':str(exc),'Decision_Needed':'Resolve the exact package/wheel/import environment issue in a NEW isolated run. Do not upgrade frozen-model packages or change explanation methods silently.'}
            (run/'environment/Setup_Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    write_json(result_path,result);print('ISOLATED ENVIRONMENT:',result['Status'],result.get('Details',''),flush=True)
    return result

def source_integrity(run):
    run=Path(run);pins=read_json(run/'code/Expected_V5_Identities.json');binding=read_json(run/'reports/Input_Identity_Binding.json')
    errors=[]
    for name in FILE_NAMES.values():
        p=run/'inputs'/name
        if not p.is_file() or sha(p)!=pins[name]['SHA256']:errors.append(f'Bound input changed or missing: {p}')
    for r in binding.get('Source_Identity_Records',[]):
        p=Path(r['Path'])
        if not p.is_file() or sha(p)!=r['SHA256']:errors.append(f'Original v5 source changed or missing while testing: {p}')
    code=read_json(run/'code/Execution_Source_Hashes.json')
    for r in code['Files']:
        p=run/'code'/r['File']
        if not p.is_file() or sha(p)!=r['SHA256']:errors.append(f'Execution source changed: {p}')
    return errors

def execute_family(run,family):
    run=Path(run);output=run/'results'/family;final=output/f'Synthetic_Results_{family}.json'
    if final.exists():
        print(f'{family}: existing observed result preserved; create a NEW run for any retest.',flush=True)
        return read_json(final)
    env=read_json(run/'environment/Setup_Result.json');binding=read_json(run/'reports/Input_Identity_Binding.json')
    output.mkdir(parents=True,exist_ok=True)
    if binding['Status']!='PASS' or env['Status']!='PASS':
        result={'Family':family,'Status':'NOT RUN','Rows':[],'Details':'Required input or isolated environment prerequisite is not PASS'}
        write_json(final,result);print(family+': NOT RUN — prerequisite blocked',flush=True);return result
    errors=source_integrity(run)
    if errors:
        result={'Family':family,'Status':'NOT RUN','Rows':[],'Details':'\n'.join(errors)}
        write_json(final,result);print(family+': NOT RUN — input/code identity changed',flush=True);return result
    print('Running synthetic-only',family,'fixtures in a separate isolated process...',flush=True)
    try:
        command([env['Worker_Python'],'-I',run/'code/synthetic_explainer_tests.py','--spec',run/'code/Test_Specification.json','--output',output,'--family',family],output/'Worker.log',timeout=900)
        if not final.is_file():raise RuntimeError('Worker returned without an observed result JSON')
        result=read_json(final)
    except Exception as exc:
        if final.exists():return read_json(final)
        result={'Family':family,'Status':'FAIL','Rows':[],'Details':str(exc),'Decision_Needed':'Inspect native/import/process failure and exact log. Do not silently switch estimand, recode categories or widen tolerance.'}
        write_json(final,result)
    print(family+': '+result['Status'],flush=True)
    for row in result.get('Rows',[]):
        if row['Status']=='FAIL':print('  '+row['Fixture']+'/'+row['Check']+': '+row['Details'][:450],flush=True)
    return result

def summarize(run):
    run=Path(run);done=run/'reports/Freeze_Review_Readiness.json'
    if done.exists():
        archive=run.with_name(run.name+'_Review.zip')
        seal=archive.with_name(archive.name+'.seal.json')
        if not archive.is_file() or not seal.is_file() or read_json(seal).get('SHA256')!=sha(archive):
            raise RuntimeError('A previous finalization did not complete ZIP sealing. Preserve this run and inspect its I/O failure; do not treat it as finalized or ready.')
        print('Existing finalized run preserved:',done,flush=True)
        return read_json(done)
    binding=read_json(run/'reports/Input_Identity_Binding.json')
    env=read_json(run/'environment/Setup_Result.json') if (run/'environment/Setup_Result.json').exists() else {'Status':'NOT RUN','Details':'Setup cell not executed'}
    family_results=[];rows=[];decisions=[]
    for family in FAMILIES:
        p=run/'results'/family/f'Synthetic_Results_{family}.json'
        result=read_json(p) if p.exists() else {'Family':family,'Status':'NOT RUN','Rows':[],'Details':'Family cell not executed'}
        family_results.append(result);rows.extend(result.get('Rows',[]))
        if result['Status']!='PASS':decisions.append({'Family':family,'Status':result['Status'],'Reason':result.get('Details','One or more declared method/fixture checks failed or were not run'),'Action':result.get('Decision_Needed','Review exact failing method and traceback; retain method/tolerance unless an explicit disposition is recorded')})
        for r in result.get('Rows',[]):
            if r['Status']=='FAIL':decisions.append({'Family':family,'Fixture':r['Fixture'],'Check':r['Check'],'Reason':r['Details'],'Action':r.get('Decision_Needed','Inspect observed failure')})
    before=read_json(run/'environment/Kernel_Before.json')
    after={'Python':platform.python_version(),'Executable':sys.executable,'Packages':packages(),'Recorded_UTC':now()}
    write_json(run/'environment/Kernel_After.json',after)
    unchanged=before['Python']==after['Python'] and before['Packages']==after['Packages']
    write_json(run/'environment/Kernel_Package_Preservation.json',{'Status':'PASS' if unchanged else 'FAIL','Installed_Version_Manifest_Unchanged':unchanged,'Scope':'Installed package versions; tests installed only into isolated environment. No claim about all possible kernel state.'})
    integrity_errors=source_integrity(run) if binding['Status']=='PASS' else []
    # New evidence crosswalk; NEVER writes results back into the accepted draft registers.
    mappings={'CLASS':['CLASS_ORIENTATION_RAW_SCALE','CATEGORY_EFFECT'],
              'ADDITIVITY':['FINITE_OUTPUTS','RAW_ADDITIVITY'],
              'REPRO':['REPRODUCIBILITY','ROW_ALIGNMENT','BATCH_ALIGNMENT'],
              'CATEGORIES':['TRAIN_ONLY_PREPROCESSING','MISSING_UNSEEN_PREDICTION','MISSING_UNSEEN_SHAP'],
              'BACKGROUND':['SOURCE_BACKGROUND_POLICY','BACKGROUND_MEAN','BACKGROUND_CONTROL'],
              'NO_MUTATION':['FIT_STATE_UNCHANGED'],'ENV_LOCK':[]}
    cross=[]
    for result in family_results:
        family=result['Family']
        for suffix,names in mappings.items():
            relevant=[r for r in result.get('Rows',[]) if r['Check'] in names]
            status=env['Status'] if suffix=='ENV_LOCK' else ('FAIL' if any(r['Status']=='FAIL' for r in relevant) else 'PASS' if len(relevant)==2*len(names) and all(r['Status']=='PASS' for r in relevant) else 'NOT RUN')
            cross.append({'Registered_Check_ID':f'SYN_{family}_{suffix}','Status':status,'Evidence':f'results/{family}/Synthetic_Results_{family}.json','Scope':'SYNTHETIC_ONLY; source draft status unchanged'})
    with (run/'reports/Registered_Synthetic_Check_Crosswalk.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,['Registered_Check_ID','Status','Evidence','Scope']);w.writeheader();w.writerows(cross)
    with (run/'reports/Synthetic_Check_Results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['Family','Fixture','Check','Status','Details','Observed','Error_Type','Decision_Needed'];w=csv.DictWriter(f,fields);w.writeheader()
        for r in rows:w.writerow({**r,'Observed':json.dumps(r.get('Observed'),ensure_ascii=False)})
    ready=binding['Status']=='PASS' and env['Status']=='PASS' and unchanged and not integrity_errors and all(r['Status']=='PASS' for r in family_results) and all(r['Status']=='PASS' for r in cross)
    summary={'Status':'READY_FOR_FREEZE_REVIEW' if ready else 'NOT_READY_FOR_FREEZE_REVIEW','Ready_For_Freeze_Review':ready,
             'Input_Binding_Status':binding['Status'],'Isolated_Environment_Status':env['Status'],
             'Family_Statuses':{r['Family']:r['Status'] for r in family_results},
             'Kernel_Package_Preservation':'PASS' if unchanged else 'FAIL','Input_Or_Code_Integrity_Errors':integrity_errors,
             'Decisions_Or_Resolutions_Needed':decisions,'Missing_Or_Mismatched_Inputs':binding.get('Issues',[]),
             'Environment_Details':env.get('Details',''),'Plan_Frozen':False,'Freeze_Issued':False,
             'Employee_Explanation_Checks':'NOT RUN — intentionally after freeze',
             'Domain_Classifier':'NOT RUN','Attrition_Model_Training':'NOT RUN','Completed_Phase0_Checks_Rerun':False,
             'Limits':'Synthetic API/representation tests only. Does not establish saved-estimator compatibility or real-employee additivity; those remain later checks.',
             'Run_Path':str(run),'Ended_UTC':now()}
    write_json(done,summary)
    files=sorted(p for p in run.rglob('*') if p.is_file())
    inv={'Files':[{'File':p.relative_to(run).as_posix(),'Bytes':p.stat().st_size,'SHA256':sha(p)} for p in files],'Self_Excluded':True,'Purpose':'Synthetic compatibility evidence; no employee data or research fitted states'}
    inventory=run/'reports/Synthetic_Run_Artifact_Inventory_and_Hashes.json';write_json(inventory,inv);files.append(inventory)
    archive=run.with_name(run.name+'_Review.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,arcname=p.relative_to(run).as_posix())
    with zipfile.ZipFile(archive) as z:
        for p in files:
            if hashlib.sha256(z.read(p.relative_to(run).as_posix())).hexdigest()!=sha(p):raise ValueError('Written ZIP member identity mismatch: '+str(p))
    write_json(archive.with_name(archive.name+'.seal.json'),{'ZIP':str(archive),'Bytes':archive.stat().st_size,'SHA256':sha(archive),'Ready_For_Freeze_Review':ready,'Plan_Frozen':False})
    print('\n'+summary['Status'],flush=True)
    for family,status in summary['Family_Statuses'].items():print(family,status,flush=True)
    for error in summary['Missing_Or_Mismatched_Inputs']+integrity_errors:print(error,flush=True)
    for decision in decisions:print('REVIEW:',decision,flush=True)
    print('RUN:',run,'\nREVIEW ZIP:',archive,'\nNo freeze, employee explanations, attrition-model reconstruction or domain-classifier training occurred.',flush=True)
    return summary
