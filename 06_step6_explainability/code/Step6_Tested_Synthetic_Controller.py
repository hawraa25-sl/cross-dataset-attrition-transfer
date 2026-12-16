import ast, csv, hashlib, importlib.metadata as md, json, os, platform, shutil, subprocess, sys, traceback, uuid, venv, zipfile
from pathlib import Path
from datetime import datetime, timezone
EXPECTED_RUN = 'S6_PREFREEZE_SYNTHETIC_20261203T163917441363Z_70a8f7b8'
EXPECTED_INVENTORY = '39387ea8be6226533b8a8b125c66d4bf9c789b95edcd25f1b2ae12f0e2bf31e3'
EXPECTED_WORKER = 'f0de3f6ab8effd713055412d53059f9385ed4b6eab1f961903d4cc87034f7ec4'

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''):
            h.update(b)
    return h.hexdigest()

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

def put(p, v):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')

def packages():
    return {d.metadata['Name'].lower().replace('_', '-'): d.version for d in md.distributions() if d.metadata.get('Name')}

def env():
    e = os.environ.copy()
    for k in ['PYTHONPATH', 'PYTHONHOME', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER']:
        e.pop(k, None)
    e.update(MPLBACKEND='Agg', PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', PIP_CONFIG_FILE=os.devnull)
    return e

def command(args, log, timeout=1200):
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as f:
        r = subprocess.run([str(a) for a in args], stdout=f, stderr=subprocess.STDOUT, env=env(), timeout=timeout)
    if r.returncode:
        raise RuntimeError(f'Command failed ({r.returncode}). Full log: {log}\n' + '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-12:]))

def verify_old(old):
    old = Path(old)
    p = old / 'reports/Synthetic_Run_Artifact_Inventory_and_Hashes.json'
    if sha(p) != EXPECTED_INVENTORY:
        raise ValueError('Exact predecessor inventory SHA-256 differs; do not select another run or override this check')
    records = read(p)['Files']
    errors = []
    for r in records:
        path = (old / r['File']).resolve()
        if not path.is_relative_to(old.resolve()):
            raise ValueError('Unsafe recorded predecessor path')
        if not path.is_file() or path.stat().st_size != r['Bytes'] or sha(path) != r['SHA256']:
            errors.append(r['File'])
    if errors:
        raise ValueError('Original recorded artifacts missing/changed: ' + ', '.join(errors))
    if sha(old / 'code/synthetic_explainer_tests.py') != EXPECTED_WORKER:
        raise ValueError('Executed synthetic worker identity differs')
    if read(old / 'results/LR/Synthetic_Results_LR.json')['Status'] != 'PASS':
        raise ValueError('Original LR PASS is not present')
    return records

def bind(run):
    run = Path(run)
    old = Path(read(run / 'Configuration.json')['Original_Run'])
    try:
        records = verify_old(old)
        copied = []
        for r in records:
            name = r['File']
            selected = name.startswith(('code/', 'environment/')) and '__pycache__' not in name or name.endswith('traceback.txt') or name in ['results/LR/Synthetic_Results_LR.json', 'results/CATBOOST/Synthetic_Results_CATBOOST.json', 'results/LIGHTGBM/Synthetic_Results_LIGHTGBM.json'] or name.endswith('Worker.log')
            if selected:
                dst = run / 'snapshot' / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old / name, dst)
                copied.append(r)
        inv = old / 'reports/Synthetic_Run_Artifact_Inventory_and_Hashes.json'
        shutil.copyfile(inv, run / 'snapshot/Original_Inventory.json')
        source = (old / 'code/synthetic_explainer_tests.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        calls = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and n.func.id == 'Pool' or (isinstance(n.func, ast.Attribute) and n.func.attr in ['get_feature_importance', 'TreeExplainer', 'predict'])):
                calls.append({'Original_Line': n.lineno, 'Code': ast.get_source_segment(source, n)})
        (run / 'reports/Exact_Saved_Source_Numbered.txt').write_text('\n'.join((f'{i + 1}: {line}' for i, line in enumerate(source.splitlines()))), encoding='utf-8')
        actual = read(old / 'environment/Actual_Isolated_Environment.json')
        setup = read(old / 'environment/Setup_Result.json')
        spec = read(old / 'code/Test_Specification.json')
        assert setup['Status'] == 'PASS' and float(spec['SHAP_ATOL']) == 1e-06 and (float(spec['SHAP_RTOL']) == 1e-06)
        assert spec['Methods']['CATBOOST'] == 'CatBoost native ShapValues with explicit reference_data' and spec['Methods']['LIGHTGBM'] == 'TreeExplainer interventional, model_output=raw'
        report = {'Status': 'PASS', 'Original_Run': str(old), 'Original_Inventory_SHA256': EXPECTED_INVENTORY, 'Original_Worker_SHA256': EXPECTED_WORKER, 'Original_Recorded_Files_Verified': len(records), 'Original_Python': actual['Python'], 'Original_Packages': {k: v['Version'] for k, v in actual['Packages'].items()}, 'Exact_Saved_Calls': sorted(calls, key=lambda r: r['Original_Line']), 'Full_Tracebacks_Copied': [r['File'] for r in copied if r['File'].endswith('traceback.txt')], 'LR_Status': 'PASS — preserved original result; not rerun', 'Copied_Snapshot_Files': copied, 'No_Registered_Method_Changed': True}
    except Exception as e:
        report = {'Status': 'FAIL', 'Error': str(e), 'No_Tests_Authorized_By_Binding': True}
    put(run / 'reports/Original_Run_Inspection.json', report)
    print('ORIGINAL RUN INSPECTION:', report['Status'], flush=True)
    if report['Status'] == 'PASS':
        print('Python', report['Original_Python'], 'CatBoost', report['Original_Packages']['catboost'], 'LightGBM', report['Original_Packages']['lightgbm'], 'SHAP', report['Original_Packages']['shap'], '; LR PASS preserved', flush=True)
    else:
        print(report['Error'], flush=True)
    return report

def setup(run, recreate=True):
    run = Path(run)
    result_path = run / 'environment/Diagnostic_Environment.json'
    if result_path.exists():
        return read(result_path)
    result = {'Status': 'NOT RUN', 'Reason': 'Original-run binding is not PASS'}
    if read(run / 'reports/Original_Run_Inspection.json')['Status'] == 'PASS':
        try:
            expected = read(run / 'snapshot/environment/Actual_Isolated_Environment.json')
            original = read(run / 'snapshot/environment/Setup_Result.json')
            py = Path(original['Worker_Python'])
            if not py.is_file():
                if not recreate:
                    raise FileNotFoundError('Original isolated environment is gone; no testing. Set RECREATE_ENV_IF_MISSING=True to create a new isolated environment from its exact saved hash lock')
                if sys.version_info[:2] != (3, 13):
                    raise RuntimeError('Use Python3.13 for the saved Linux/3.13 wheel lock. Do not upgrade the kernel or relax package identities')
                local = Path('/content') / ('s6_targeted_env_' + run.name)
                if local.exists():
                    raise FileExistsError(f'Unreceipted local environment already exists: {local}; use a new diagnostic run')
                venv.EnvBuilder(with_pip=False, system_site_packages=False).create(local)
                py = local / 'bin/python'
                driver = [sys.executable, '-I', '-m', 'pip', '--python', str(py)]
                wheels = local / 'wheels'
                wheels.mkdir()
                lock = run / 'snapshot/environment/Resolved_Requirements_With_Hashes.txt'
                assert sha(lock) == original['Requirements_Lock_SHA256'], 'Recorded environment lock changed'
                command(driver + ['download', '--only-binary=:all:', '--require-hashes', '-r', lock, '--dest', wheels], run / 'environment/Download.log')
                command(driver + ['install', '--no-index', '--find-links', wheels, '--require-hashes', '-r', lock, '--report', run / 'environment/Install_Report.json'], run / 'environment/Install.log')
                command(driver + ['check'], run / 'environment/Pip_Check.log')
                mode = 'NEW_ISOLATED_ENVIRONMENT_FROM_ORIGINAL_HASH_LOCK'
            else:
                mode = 'REUSED_ORIGINAL_ISOLATED_TEST_ENVIRONMENT_WITHOUT_INSTALLING'
            probe = "import importlib.metadata as m,json,platform,sys;print(json.dumps({'Python':platform.python_version(),'Prefix':sys.prefix,'Base_Prefix':sys.base_prefix,'Packages':{d.metadata['Name'].lower().replace('_','-'):{'Version':d.version,'Location':str(d.locate_file(''))} for d in m.distributions() if d.metadata.get('Name')}}))"
            actual = json.loads(subprocess.check_output([str(py), '-I', '-c', probe], text=True, env=env()))
            mismatch = [k for k, v in expected['Packages'].items() if actual['Packages'].get(k, {}).get('Version') != v['Version']]
            if mismatch:
                raise ValueError('Observed package versions differ from original run: ' + ', '.join(mismatch))
            assert actual['Prefix'] != actual['Base_Prefix'], 'Worker is not isolated'
            assert all((Path(actual['Packages'][k]['Location']).resolve().is_relative_to(Path(actual['Prefix']).resolve()) for k in expected['Packages'])), 'A dependency is outside the isolated environment'
            assert actual['Python'].split('.')[:2] == ['3', '13'], 'Worker Python minor differs from intended profile'
            put(run / 'environment/Actual_Diagnostic_Environment.json', actual)
            result = {'Status': 'PASS', 'Worker_Python': str(py), 'Mode': mode, 'All_Original_Package_Versions_Match': True, 'Original_Python': expected['Python'], 'Actual_Python': actual['Python'], 'Patch_Matches': actual['Python'] == expected['Python'], 'Child_MPLBACKEND': 'Agg', 'Ensurepip_Invoked': False, 'Kernel_Packages_Installed': False}
        except Exception as e:
            result = {'Status': 'FAIL', 'Reason': str(e)}
            (run / 'environment/Setup_traceback.txt').write_text(traceback.format_exc(), encoding='utf-8')
    put(result_path, result)
    print('DIAGNOSTIC ENVIRONMENT:', result['Status'], result.get('Reason', ''), flush=True)
    return result

PRIOR_DIAGNOSTIC_NAME='S6_TARGETED_EXPLAINER_DIAGNOSTICS_20261203T190509626821Z_440e6622'
PRIOR_DIAGNOSTIC_INVENTORY='9f4f79d1a902aac9c0f5d69af4344cb8036edf38b157f2002cb8e89083026393'
def verify_prior(prior):
    prior=Path(prior)
    assert prior.name==PRIOR_DIAGNOSTIC_NAME and prior.is_dir(),'Exact prior targeted diagnostic run missing; no scan/alternative selected'
    inv=prior/'reports/Inventory_and_Hashes.json';assert sha(inv)==PRIOR_DIAGNOSTIC_INVENTORY,'Prior diagnostic inventory differs'
    for r in read(inv)['Files']:
        p=(prior/r['File']).resolve();assert p.is_relative_to(prior.resolve()),'Invalid prior inventory path'
        assert p.is_file() and p.stat().st_size==r['Bytes'] and sha(p)==r['SHA256'],'Prior diagnostic changed: '+r['File']
    return read(prior/'reports/Targeted_Diagnostic_Summary.json')
def create_amendment(old,prior):
    old=Path(old);prior=Path(prior);assert old.name==EXPECTED_RUN and old.is_dir()
    run=old.parent/('S6_METHOD_AMENDMENT_SYNTHETIC_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);run.mkdir(exist_ok=False)
    for n in ['code','snapshot','environment','reports','results']:(run/n).mkdir()
    put(run/'Configuration.json',{'Original_Run':str(old),'Prior_Diagnostic_Run':str(prior),'Scope':'DRAFT_METHOD_AMENDMENT_AND_SYNTHETIC_TEST_ONLY','Status':'DRAFT_PROPOSED_NOT_ADOPTED','Original_LR_PASS_Preserved':True,'Original_Failures_Preserved':True,'LR_Comparability_Toy_Allowed':True,'No_Employee_Data':True,'No_Study_Model_Training':True,'Plan_Frozen':False,'Created_UTC':datetime.now(timezone.utc).isoformat()})
    put(run/'environment/Kernel_Before.json',{'Python':platform.python_version(),'Packages':packages()});print('NEW DRAFT AMENDMENT TEST:',run);return run
def bind_amendment(run):
    run=Path(run);report=bind(run)
    if report['Status']=='PASS':
        try:
            prior=Path(read(run/'Configuration.json')['Prior_Diagnostic_Run']);summary=verify_prior(prior)
            put(run/'snapshot/Prior_Targeted_Diagnostic_Summary.json',summary)
            shutil.copyfile(prior/'reports/Inventory_and_Hashes.json',run/'snapshot/Prior_Targeted_Diagnostic_Inventory.json')
            report['Prior_Targeted_Diagnostic_Integrity']='PASS'
        except Exception as e:report.update(Status='FAIL',Error=str(e))
    put(run/'reports/Original_Run_Inspection.json',report);return report
def execute_amendment(run):
    run=Path(run);receipt=run/'reports/Synthetic_Execution_Receipt.json'
    if receipt.exists():print('Existing synthetic execution preserved; use a new run for a retest');return read(receipt)
    result={'Status':'NOT RUN','Reason':'Original/prior bindings or isolated environment did not pass'}
    if read(run/'reports/Original_Run_Inspection.json')['Status']=='PASS' and read(run/'environment/Diagnostic_Environment.json')['Status']=='PASS':
        try:
            cfg=read(run/'Configuration.json');verify_old(cfg['Original_Run']);verify_prior(cfg['Prior_Diagnostic_Run'])
            for r in read(run/'code/Diagnostic_Source_Hashes.json')['Files']:assert sha(run/'code'/r['File'])==r['SHA256'],'Amendment test source changed'
            command([read(run/'environment/Diagnostic_Environment.json')['Worker_Python'],'-I',run/'code/amendment_worker.py','--run',run],run/'results/Worker.log',timeout=1800)
            data=read(run/'results/Amendment_Synthetic_Results.json');result={'Status':'PASS','Meaning':'Synthetic tests executed; inspect individual checks, not an amendment acceptance','CatBoost_Complete_Checks':data['Proposed_CatBoost_Complete_Checks'],'Known_Toy':data['Known_Contribution_Test'],'Within_Model_Agreements':data['Substantive_Method_Agreements']}
            print(json.dumps(result,indent=2))
        except Exception as e:result={'Status':'FAIL','Reason':str(e)};print(str(e))
    put(receipt,result);return result
def finalize_amendment(run):
    run=Path(run);archive=run.with_name(run.name+'_Review.zip');seal=archive.with_name(archive.name+'.seal.json')
    if archive.exists():
        assert seal.is_file() and read(seal)['SHA256']==sha(archive),'Previous finalization incomplete'
        return read(run/'reports/Draft_Amendment_Decision.json')
    cfg=read(run/'Configuration.json');integrity='PASS';errors=[]
    try:verify_old(cfg['Original_Run']);verify_prior(cfg['Prior_Diagnostic_Run'])
    except Exception as e:integrity='FAIL';errors.append(str(e))
    kernel_ok=read(run/'environment/Kernel_Before.json')['Packages']==packages();put(run/'environment/Kernel_Preservation.json',{'Status':'PASS' if kernel_ok else 'FAIL'})
    p=run/'results/Amendment_Synthetic_Results.json';data=read(p) if p.exists() else None
    statuses={'CatBoost proposed placeholder method':'NOT RUN','LightGBM exact construct alternative':'NOT RUN','Known-contribution oracle':'NOT RUN','Exact versus native/Linear comparisons':'NOT RUN'}
    rows=[];runtime=[]
    if data:
        statuses['CatBoost proposed placeholder method']=data['Proposed_CatBoost_Complete_Checks'];statuses['Known-contribution oracle']=data['Known_Contribution_Test'];statuses['Exact versus native/Linear comparisons']=data['Substantive_Method_Agreements']
        lgb=[r for r in data['Checks'] if r['Fixture'].startswith('LIGHTGBM_')]
        statuses['LightGBM exact construct alternative']='PASS' if lgb and all(r['Status']=='PASS' for r in lgb) else 'FAIL'
        rows=data['Checks']
        for f in data['Fixtures']:
            for family,v in f['Families'].items():runtime.append({'Configuration':f['Configuration'],'Family':family,**v['Exact_Runtime']})
    proposed_changes=[
      {'Artifact':'Step6 analysis plan successor','Proposed_Change':'CatBoost explained-Pool ID-only placeholders; LightGBM exact empirical-background construct Shapley; explicit estimand, grouping, runtime and noncausal limitations','Adoption':'DRAFT ONLY'},
      {'Artifact':'Explainer configuration register successor','Proposed_Change':'New proposed method IDs, exact 2^D enumeration, D<=8, max prediction batch5000; fixed placeholder hash policy; raw class1 margin; unchanged ATOL/RTOL1e-6','Adoption':'DRAFT ONLY'},
      {'Artifact':'Model experiment register successor','Proposed_Change':'Link unchanged procedure/fitted-state identities to proposed explainer configuration IDs; preserve original failures and LR PASS','Adoption':'DRAFT ONLY'},
      {'Artifact':'Background register successor','Proposed_Change':'Keep source-only rows, seed, cap and hashes unchanged; document uniform empirical averaging and hybrid masking','Adoption':'DRAFT ONLY'},
      {'Artifact':'Stability metric register successor','Proposed_Change':'Confirm construct-first grouping/common game; retain existing metric formulas and avoid comparing raw magnitudes as equal across different fitted models','Adoption':'DRAFT ONLY'},
      {'Artifact':'Local case register successor','Proposed_Change':'Keep case-selection rules; link proposed method IDs and construct baselines; employee execution NOT RUN','Adoption':'DRAFT ONLY'},
      {'Artifact':'Verification register successor','Proposed_Change':'Attach known-contribution oracle, placeholder invariance and full checks, one-column map, within-model comparisons, exact runtimes and later saved-estimator checks','Adoption':'DRAFT ONLY'}]
    decision={'Amendment_Status':'DRAFT_PROPOSED_NOT_ADOPTED','Synthetic_Statuses':statuses,'Original_And_Prior_Integrity':integrity,'Kernel_Preserved':kernel_ok,'Errors':errors,'Original_LR_Status':'PASS — preserved, not overwritten','Original_CatBoost_No_Label_And_LightGBM_TreeSHAP_Failures':'PRESERVED — not relabelled PASS','Synthetic_Evidence_Ready_For_Method_Review':bool(data and all(r['Status']=='PASS' for r in rows) and integrity=='PASS' and kernel_ok),'Ready_For_Freeze_Review':False,'Plan_Frozen':False,'Employee_Explanations':'NOT RUN','Study_Model_Training':'NOT RUN','Domain_Classifier':'NOT RUN','Changes_Are_Proposals_Only':proposed_changes,'Limits':data['Limits'] if data else ['Synthetic execution has not completed']}
    put(run/'reports/Draft_Amendment_Decision.json',decision);put(run/'reports/Exact_Runtime.json',runtime)
    for name,records in [('Proposed_Plan_and_Register_Changes.csv',proposed_changes),('Exact_Runtime.csv',runtime),('Synthetic_Checks.csv',rows)]:
        fields=list(dict.fromkeys(k for r in records for k in r)) if records else ['Status']
        with (run/'reports'/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fields);w.writeheader();w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()} for r in records)
    text='STEP6 PRE-FREEZE METHOD AMENDMENT v1 DRAFT\nDate: 2026-12-03. Status: PROPOSED, NOT ADOPTED, NOT FROZEN.\n\nPreserve v5, the original failures and LR PASS. No study model is fitted or changed.\n\nCatBoost proposal: supply an outcome-free deterministic ID-hash placeholder label field ONLY on the explained Pool. Reference Pool rows and labels policy are unchanged (unlabelled); use native ShapValues with the same explicit source background. Test complementary placeholders, every attribution/baseline, raw reconstruction, background sensitivity, missing/unseen categories, reorder/batches, repeatability and state preservation.\n\nLightGBM proposal: replace the failed interventional TreeSHAP implementation with exact CONSTRUCT Shapley values of the native class1 raw-margin callable. For every row x, v(S)=mean over the registered empirical source-training background z of f(x_S,z_notS). Each construct maps to one native input column in the tested Strict/Expanded fixtures; no categorical recoding or splitting. Evaluate all 2^D coalitions, D<=8, uniform background weights, prediction batches<=5000. No approximation or tolerance widening.\n\nComparability: same constructs, source background and raw-margin convention define the same interventional game. Compare exact/native methods within each SAME fitted model. LR transformed columns are assigned exactly once and summed within constructs. Different model explanations need not agree. Additivity is a construction identity, not substantive validation. Substantive checks are the independent analytic interaction/categorical/dummy toy and the exact/native CatBoost and exact/construct-summed Linear SHAP comparisons.\n\nEmployee analyses, general invariance on saved study estimators, fifteen-refit runtime and stability remain NOT RUN. Synthetic runtimes do not establish employee execution budgets. Hybrid values may be off-support and explanations are not causal or employee advice.\n\nObserved synthetic findings:\n'+json.dumps(statuses,indent=2)+'\n\nThis run does not adopt the amendment, rewrite accepted plan/registers, or freeze the plan. Successor edits listed separately remain proposals.\n'
    (run/'reports/Step6_PreFreeze_Method_Amendment_v1_DRAFT.txt').write_text(text,encoding='utf-8')
    files=sorted(p for p in run.rglob('*') if p.is_file());inventory=run/'reports/Inventory_and_Hashes.json'
    put(inventory,{'Files':[{'File':p.relative_to(run).as_posix(),'Bytes':p.stat().st_size,'SHA256':sha(p)} for p in files],'Self_Excluded':True});files.append(inventory)
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,p.relative_to(run).as_posix())
    with zipfile.ZipFile(archive) as z:
        for p in files:assert hashlib.sha256(z.read(p.relative_to(run).as_posix())).hexdigest()==sha(p)
    put(seal,{'ZIP':str(archive),'SHA256':sha(archive),'Amendment_Status':'DRAFT_PROPOSED_NOT_ADOPTED','Ready_For_Freeze_Review':False})
    print(json.dumps(statuses,indent=2));print('DRAFT AMENDMENT ZIP:',archive,'\nNo amendment adopted, study model trained or plan frozen.');return decision
