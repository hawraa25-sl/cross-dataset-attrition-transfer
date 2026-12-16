"""Immutable-input blocker closure and conditional exact-byte freeze."""
import csv,hashlib,importlib.metadata as md,json,os,platform,shutil,subprocess,sys,traceback,uuid,venv,zipfile
from pathlib import Path
from datetime import datetime,timezone
def now():return datetime.now(timezone.utc).isoformat()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def versions():return {d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions() if d.metadata.get('Name')}
def child_env():
    e=os.environ.copy()
    for k in ['PYTHONPATH','PYTHONHOME','PIP_TARGET','PIP_PREFIX','PIP_USER']:e.pop(k,None)
    e.update(MPLBACKEND='Agg',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PIP_CONFIG_FILE=os.devnull)
    return e
def command(args,log,timeout=1800):
    log=Path(log);log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('w',encoding='utf-8') as f:p=subprocess.run([str(a) for a in args],stdout=f,stderr=subprocess.STDOUT,env=child_env(),timeout=timeout)
    if p.returncode:raise RuntimeError(f'Command failed ({p.returncode}); full log={log}\n'+'\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[-14:]))
def create(root,source):
    root=Path(root)
    if not root.is_dir():raise FileNotFoundError(f'Step6_Project is not accessible: {root}; mount Drive first')
    source=Path(source)
    if not source.resolve().is_relative_to(root.resolve()):raise ValueError('V6 bundle must be the exact existing file under Step6_Project')
    run=root/'09_verification'/('S6_V6_BLOCKER_CLOSURE_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);run.mkdir(parents=True,exist_ok=False)
    for n in ['code','inputs/v6','accepted_evidence','environment','reports','results']:(run/n).mkdir(parents=True,exist_ok=True)
    put(run/'Configuration.json',{'Run_ID':run.name,'Step6_Root':str(root),'V6_Source_ZIP':str(source),'Created_UTC':now(),'Scope':'ONLY_TWO_ACCEPTED_LIGHTGBM_PREFREEZE_BLOCKERS_AND_CONDITIONAL_FREEZE','Modify_V6_Or_Registers':False,'Conditional_Freeze_Requested':True,'Freeze_Status_Authority':'New receipt and committed package seal; source annotations remain historical','Employee_Explanations':'NOT RUN','Study_Model_Training':'NOT RUN','Domain_Classifier':'NOT RUN'})
    put(run/'environment/Kernel_Before.json',{'Python':platform.python_version(),'Packages':versions()})
    print('NEW CLOSURE RUN:',run,flush=True);return run
def inside_member(root,name):
    p=(Path(root)/name).resolve()
    if not p.is_relative_to(Path(root).resolve()):raise ValueError('Unsafe archive member path: '+name)
    return p
def bind(run,pins):
    run=Path(run);source=Path(read(run/'Configuration.json')['V6_Source_ZIP']);result={'Status':'FAIL','Issues':[]}
    try:
        if not source.is_file():raise FileNotFoundError('Required exact accepted-v6 ZIP is unavailable: '+str(source)+'. Upload the ORIGINAL Step6_v6_Accepted_NOT_FROZEN_Plan_and_Six_Registers.zip from the previous package. This is not the new diagnostic-code ZIP. No plan/register is recreated.')
        if sha(source)!=pins['V6_ZIP_SHA256']:raise ValueError('Accepted-v6 ZIP identity mismatch: '+str(source)+'; expected '+pins['V6_ZIP_SHA256']+'; observed '+sha(source))
        original_files=[]
        with zipfile.ZipFile(source) as z:
            assert len(z.namelist())==len(set(z.namelist())),'Duplicate source ZIP members'
            for name,r in pins['V6_Files'].items():
                try:raw=z.read(name)
                except KeyError:raise FileNotFoundError('Required exact v6 member missing: '+str(source)+'::'+name)
                assert len(raw)==r['Bytes'] and hashlib.sha256(raw).hexdigest()==r['SHA256'],'V6 member identity mismatch: '+name
                path=inside_member(run/'inputs/v6',name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw);original_files.append({'File':name,**r})
        root=run/'inputs/v6';assessment=read(root/'Step6_PreFreeze_Assessment_v6.json');blockers=read(root/'Step6_PreFreeze_Blockers_v6.json');decision=read(root/'Step6_Researcher_Method_Acceptance_20261203.json');settings=read(root/'Step6_Accepted_Design_Settings_v6.json');refs=read(root/'Step6_Method_Evidence_Bindings_v6.json')
        assert {b['Blocker_ID'] for b in blockers}=={'LGB_EXACT_BACKGROUND_CONTROL','LGB_EXACT_STATE_PRESERVATION'},'Blocker scope differs; no additional requirement closed automatically'
        assert decision['Decision_Maker']=='Hawraa Slaiman' and decision['Role']=='Researcher' and decision['Decision_Date']=='2026-12-03' and decision['Supervisor_Approval_Claimed'] is False
        assert assessment['Decision_ID']==decision['Decision_ID'] and assessment['Static_Plan_Register_Reconciliation']=='PASS'
        assert settings['SHAP_Residual_Tolerance']=={'ATOL':1e-6,'RTOL':1e-6} and settings['Background']['Seed_Base']==61203
        assert settings['Method_Changes']['LightGBM']['Method_ID']=='LGB_EXACT_EMPIRICAL_CONSTRUCT_SHAPLEY_V1'
        for r in [assessment['Plan'],*assessment['Registers'],assessment['Settings'],assessment['Reconciliation']]:assert sha(root/r['File'])==r['SHA256'],'Assessment identity differs: '+r['File']
        assert len(assessment['Registers'])==6
        for r in assessment['Registers']:
            rows=list(csv.DictReader((root/r['File']).open(encoding='utf-8-sig',newline='')));assert len(rows)==r['Rows']
            assert all(x['Plan_SHA256']==assessment['Plan']['SHA256'] and x['Design_Settings_SHA256']==assessment['Settings']['SHA256'] for x in rows),'Register cross-reference differs'
        accepted_archive=root/refs['Code']['Archive'];assert sha(accepted_archive)==refs['Code']['Archive_SHA256']
        with zipfile.ZipFile(accepted_archive) as z:
            inventory=read_bytes_json(z.read('reports/Inventory_and_Hashes.json'))
            for r in inventory['Files']:
                raw=z.read(r['File']);assert len(raw)==r['Bytes'] and hashlib.sha256(raw).hexdigest()==r['SHA256'],'Accepted evidence member changed: '+r['File']
                # Only the accepted synthetic/evidence archive is unpacked. It
                # contains no study estimators; no project model path is followed.
                path=inside_member(run/'accepted_evidence',r['File']);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            for r in refs.values():assert hashlib.sha256(z.read(r['Member'])).hexdigest()==r['Member_SHA256']
        evidence=run/'accepted_evidence';old=read(evidence/'results/Amendment_Synthetic_Results.json');lr=read(evidence/'snapshot/results/LR/Synthetic_Results_LR.json')
        assert len(old['Checks'])==93 and all(r['Status']=='PASS' for r in old['Checks']) and lr['Status']=='PASS'
        assert read(evidence/'snapshot/results/CATBOOST/Synthetic_Results_CATBOOST.json')['Status']=='FAIL' and read(evidence/'snapshot/results/LIGHTGBM/Synthetic_Results_LIGHTGBM.json')['Status']=='FAIL'
        assert hashlib.sha256((evidence/'snapshot/environment/Resolved_Requirements_With_Hashes.txt').read_bytes()).hexdigest()==read(evidence/'snapshot/environment/Setup_Result.json')['Requirements_Lock_SHA256']
        result={'Status':'PASS','Source_ZIP':str(source),'Source_ZIP_SHA256':sha(source),'Verified_V6_Files':original_files,'Accepted_Evidence_Archive':str(accepted_archive),'Accepted_Implementation_SHA256':refs['Code']['Member_SHA256'],'Accepted_93_Checks':'PASS_PRESERVED_NOT_RERUN','Original_LR_PASS':'PRESERVED_NOT_RERUN','Original_Failures':'PRESERVED','Decision_ID':decision['Decision_ID'],'Plan':assessment['Plan'],'Registers':assessment['Registers'],'Issues':[]}
    except Exception as e:result={'Status':'FAIL','Issues':[str(e)]};(run/'reports/Input_Binding_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    put(run/'reports/Input_Binding.json',result);print('INPUT BINDING:',result['Status'],flush=True)
    for s in result['Issues']:print(s,flush=True)
    return result
def read_bytes_json(raw):return json.loads(raw.decode('utf-8-sig'))
def integrity(run):
    run=Path(run);binding=read(run/'reports/Input_Binding.json');errors=[]
    if binding['Status']!='PASS':return binding['Issues']
    source=Path(binding['Source_ZIP'])
    if not source.is_file() or sha(source)!=binding['Source_ZIP_SHA256']:errors.append('Original v6 ZIP changed or disappeared')
    for r in binding['Verified_V6_Files']:
        p=run/'inputs/v6'/r['File']
        if not p.is_file() or sha(p)!=r['SHA256']:errors.append('V6 snapshot changed: '+r['File'])
    for r in read(run/'code/Execution_Source_Hashes.json')['Files']:
        p=run/'code'/r['File']
        if not p.is_file() or sha(p)!=r['SHA256']:errors.append('Closure source changed: '+r['File'])
    # Recheck the accepted implementation/result snapshots before every use.
    archive=Path(binding['Accepted_Evidence_Archive'])
    with zipfile.ZipFile(archive) as z:
        for r in read_bytes_json(z.read('reports/Inventory_and_Hashes.json'))['Files']:
            p=run/'accepted_evidence'/r['File']
            if not p.is_file() or sha(p)!=r['SHA256']:errors.append('Accepted evidence snapshot changed: '+r['File'])
    return errors
def setup_environment(run,recreate=True):
    run=Path(run);dest=run/'environment/Closure_Environment.json'
    if dest.exists():return read(dest)
    result={'Status':'NOT RUN','Reason':'Required input binding is not PASS'}
    if read(run/'reports/Input_Binding.json')['Status']=='PASS':
        try:
            assert not integrity(run),'Input/code identity failure'
            evidence=run/'accepted_evidence';expected=read(evidence/'environment/Actual_Diagnostic_Environment.json');previous=read(evidence/'environment/Diagnostic_Environment.json');py=Path(previous['Worker_Python'])
            if not py.is_file():
                if not recreate:raise FileNotFoundError('Recorded isolated Python is unavailable: '+str(py))
                assert sys.version_info[:2]==(3,13),'Use a compatible Python3.13 Colab runtime for the recorded wheel lock; do not upgrade study-model packages'
                local=Path('/content')/('s6_v6_closure_env_'+run.name)
                assert not local.exists(),'Unreceipted environment already exists; start a new run'
                venv.EnvBuilder(with_pip=False,system_site_packages=False).create(local);py=local/'bin/python';wheels=local/'wheels';wheels.mkdir()
                driver=[sys.executable,'-I','-m','pip','--python',str(py)];lock=evidence/'snapshot/environment/Resolved_Requirements_With_Hashes.txt'
                command(driver+['download','--only-binary=:all:','--require-hashes','-r',lock,'--dest',wheels],run/'environment/Download.log')
                command(driver+['install','--no-index','--find-links',wheels,'--require-hashes','-r',lock,'--report',run/'environment/Install_Report.json'],run/'environment/Install.log')
                command(driver+['check'],run/'environment/Pip_Check.log');mode='RESTORED_ISOLATED_TEST_ENVIRONMENT_FROM_RECORDED_HASH_LOCK'
            else:mode='REUSED_RECORDED_ISOLATED_TEST_ENVIRONMENT_WITHOUT_INSTALLING'
            probe="import importlib.metadata as m,json,platform,sys;print(json.dumps({'Python':platform.python_version(),'Prefix':sys.prefix,'Base_Prefix':sys.base_prefix,'Packages':{d.metadata['Name'].lower().replace('_','-'):{'Version':d.version,'Location':str(d.locate_file(''))} for d in m.distributions() if d.metadata.get('Name')}}))"
            actual=json.loads(subprocess.check_output([str(py),'-I','-c',probe],text=True,env=child_env()))
            assert actual['Prefix']!=actual['Base_Prefix'],'Worker is not isolated'
            bad=[k for k,v in expected['Packages'].items() if actual['Packages'].get(k,{}).get('Version')!=v['Version']]
            assert not bad,'Package identity mismatch: '+', '.join(bad)
            assert actual['Python'].split('.')[:2]==['3','13'],'Worker Python minor differs from the accepted profile'
            assert all(Path(actual['Packages'][k]['Location']).resolve().is_relative_to(Path(actual['Prefix']).resolve()) for k in expected['Packages']),'Dependency resolved outside isolated worker'
            put(run/'environment/Actual_Closure_Environment.json',actual)
            result={'Status':'PASS','Worker_Python':str(py),'Mode':mode,'Expected_Python':expected['Python'],'Actual_Python':actual['Python'],'Python_Patch_Matches':actual['Python']==expected['Python'],'Original_Resolved_Package_Versions_Match':True,'Wheel_Lock_Reused':True,'Child_MPLBACKEND':'Agg','Kernel_Package_Installation':False,'Ensurepip_Invoked':False}
        except Exception as e:result={'Status':'FAIL','Reason':str(e)};(run/'environment/Setup_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    put(dest,result);print('CLOSURE ENVIRONMENT:',result['Status'],result.get('Reason',''),flush=True);return result
def execute_controls(run):
    run=Path(run);p=run/'reports/Execution_Receipt.json'
    if p.exists():print('Existing control execution preserved; start a new run to retest');return read(p)
    result={'Status':'NOT RUN','Reason':'Input or environment prerequisite is not PASS'}
    if read(run/'reports/Input_Binding.json')['Status']=='PASS' and read(run/'environment/Closure_Environment.json')['Status']=='PASS':
        try:
            errors=integrity(run);assert not errors,'; '.join(errors)
            command([read(run/'environment/Closure_Environment.json')['Worker_Python'],'-I',run/'code/closure_worker.py','--run',run],run/'results/Worker.log')
            data=read(run/'results/Two_Blocker_Closure_Results.json');result={'Status':data['Status'],'Evidence':'results/Two_Blocker_Closure_Results.json'}
            for f in data['Fixtures']:print(f['Configuration'],'background:',f['Changed_Background_And_Constant_Category_Control'],'state:',f['State_And_Prediction_Preservation'],flush=True)
        except Exception as e:result={'Status':'FAIL','Reason':str(e)};print(str(e),flush=True)
    put(p,result);return result
def reassess(run):
    run=Path(run);binding=read(run/'reports/Input_Binding.json');env=read(run/'environment/Closure_Environment.json') if (run/'environment/Closure_Environment.json').is_file() else {'Status':'NOT RUN'}
    issues=[];effective=[];post_counts={};closure_status={}
    try:
        assert binding['Status']=='PASS','Input binding is not PASS: '+ '; '.join(binding.get('Issues',[]))
        issues+=integrity(run);assert not issues,'; '.join(issues)
        assert env['Status']=='PASS','Isolated environment is not PASS: '+env.get('Reason','not executed')
        kernel_ok=read(run/'environment/Kernel_Before.json')['Packages']==versions();assert kernel_ok,'Kernel installed-version manifest changed'
        assert (run/'results/Two_Blocker_Closure_Results.json').is_file(),'Synthetic closure controls were not executed'
        tests=read(run/'results/Two_Blocker_Closure_Results.json');fixtures=tests['Fixtures']
        assert len(fixtures)==2 and {f['Configuration'] for f in fixtures}=={'STRICT','EXPANDED'},'Both required fixtures are not present'
        bg_ok=all(f.get('Changed_Background_And_Constant_Category_Control')=='PASS' and f['Status']=='PASS' for f in fixtures)
        state_ok=all(f.get('State_And_Prediction_Preservation')=='PASS' and len(f.get('Preservation',[]))==2 and all(p['Status']=='PASS' and p['Before_SHA256']==p['After_SHA256'] for p in f['Preservation']) for f in fixtures)
        closure_status={'SYN_LIGHTGBM_BACKGROUND':'PASS' if bg_ok else 'FAIL','SYN_LIGHTGBM_CATEGORIES':'PASS' if bg_ok else 'FAIL','SYN_LIGHTGBM_NO_MUTATION':'PASS' if state_ok else 'FAIL'}
        root=run/'inputs/v6';assessment=read(root/'Step6_PreFreeze_Assessment_v6.json');v=next(r for r in assessment['Registers'] if 'Verification_Plan' in r['File']);rows=list(csv.DictReader((root/v['File']).open(encoding='utf-8-sig',newline='')))
        for r in rows:
            if r['Execution_Stage'].startswith('POST_'):
                assert r['Status']=='NOT RUN' and r['Execution_Status']=='NOT RUN' and r['Observed_Result']=='','Post-freeze check changed or executed: '+r['Check_ID']
                post_counts[r['Status']]=post_counts.get(r['Status'],0)+1
            if r['Mandatory_For_Freeze']!='TRUE':continue
            status=closure_status.get(r['Check_ID'],r['Status']);basis='NEW_TWO_BLOCKER_EVIDENCE' if r['Check_ID'] in closure_status else 'EXISTING_HASH_VERIFIED_V6_EVIDENCE'
            if r['Check_ID']=='PLAN_REGISTER_FREEZE':status='NOT RUN';basis='AWAITING_SAVED_PACKAGE_ROUNDTRIP; not a scientific control'
            effective.append({'Check_ID':r['Check_ID'],'Source_Register_Status':r['Status'],'Effective_Status':status,'Basis':basis,'Source_Register_Content_Changed':False})
        assert set(closure_status).issubset({r['Check_ID'] for r in effective}),'Expected mandatory keys absent from register'
        for r in effective:
            if r['Check_ID']!='PLAN_REGISTER_FREEZE' and r['Effective_Status']!='PASS':issues.append('Mandatory unresolved: '+r['Check_ID']+' = '+r['Effective_Status'])
        assert any(r['Check_ID']=='PLAN_REGISTER_FREEZE' for r in effective),'Freeze gate missing'
        if tests['Status']!='PASS':issues.append('One or more new synthetic fixture/control checks failed; inspect full result/traces')
    except Exception as e:issues.append(str(e))
    assessment={'Status':'READY_FOR_PACKAGE_FREEZE_VERIFICATION' if not issues and effective else 'BLOCKED','All_Scientific_PreFreeze_Requirements_PASS':bool(not issues and effective),'Mandatory_Requirements':effective,'Post_Freeze_Status_Counts':post_counts,'Closure_Overrides':closure_status,'Issues':list(dict.fromkeys(issues)),'Source_V6_Content_Changed':False,'Existing_93_Checks':'PRESERVED_NOT_RERUN','Original_LR_PASS':'PRESERVED_NOT_RERUN','Original_Failures':'PRESERVED','Freeze_Issued':False}
    put(run/'reports/PreFreeze_Closure_Assessment.json',assessment)
    print('MANDATORY REASSESSMENT:',assessment['Status'],flush=True)
    for issue in assessment['Issues']:print(issue,flush=True)
    return assessment
def freeze_if_ready(run):
    run=Path(run);final=run/'frozen_package';archive=run/'Step6_v6_FROZEN_PACKAGE.zip';commit=run/'Step6_v6_FROZEN_PACKAGE.zip.seal.json'
    if commit.is_file():
        seal=read(commit);receipt=final/'Step6_Freeze_Receipt.json'
        assert archive.is_file() and sha(archive)==seal['ZIP_SHA256'] and sha(receipt)==seal['Freeze_Receipt_SHA256'],'Existing committed package changed'
        for r in read(receipt)['Frozen_Official_Files']:assert sha(final/r['File'])==r['SHA256'],'Committed official file changed: '+r['File']
        print('Existing verified freeze preserved.\nFREEZE RECEIPT:',receipt,'\nSHA256:',sha(receipt),flush=True);return read(receipt)
    assessment=reassess(run)
    if assessment['Status']!='READY_FOR_PACKAGE_FREEZE_VERIFICATION':
        print('BLOCKED — no freeze issued. Assessment:',run/'reports/PreFreeze_Closure_Assessment.json',flush=True);return assessment
    try:
        assert not final.exists() and not archive.exists(),'Uncommitted prior finalization exists; preserve it and inspect its logs; do not overwrite'
        assert not integrity(run),'Source/evidence/code integrity changed before freeze'
        binding=read(run/'reports/Input_Binding.json');source=run/'inputs/v6'
        stage=run/('_freeze_staging_'+uuid.uuid4().hex[:8]);stage.mkdir()
        # Every accepted-v6 byte is copied unchanged. Administrative frozen status
        # is authoritative ONLY in the new receipt/supplement/commit seal.
        shutil.copytree(source,stage/'accepted_v6_snapshot')
        for d in ['code','reports','environment','results']:shutil.copytree(run/d,stage/'closure_evidence'/d)
        official=[binding['Plan'],*binding['Registers']]
        frozen_files=[]
        for r in official:
            p=stage/'accepted_v6_snapshot'/r['File'];assert sha(p)==r['SHA256'],'Official file bytes changed during staging'
            frozen_files.append({'File':'accepted_v6_snapshot/'+r['File'],'SHA256':r['SHA256'],'Bytes':p.stat().st_size})
        supplement={**assessment,'Status':'ALL_MANDATORY_PREFREEZE_REQUIREMENTS_PASS','Freeze_Issued':True,'Source_Status_Annotations_Are_Historical':True,'Current_Status_Authority':'Step6_Freeze_Receipt.json plus matching committed ZIP seal','Post_Freeze_Checks':'NOT RUN'}
        for r in supplement['Mandatory_Requirements']:
            if r['Check_ID']=='PLAN_REGISTER_FREEZE':r.update(Effective_Status='PASS',Basis='EXACT_BYTE_STAGING_AND_SAVED_ZIP_FULL_HASH_READBACK; valid only with matching commit seal')
        assert all(r['Effective_Status']=='PASS' for r in supplement['Mandatory_Requirements'])
        put(stage/'Step6_Freeze_Verification_Supplement.json',supplement)
        receipt={'Receipt_ID':'S6_V6_FREEZE_'+run.name,'Status':'FROZEN','Frozen_UTC':now(),'Scientific_Plan_Version':6,'Researcher':'Hawraa Slaiman','Researcher_Method_Decision_Date':'2026-12-03','Supervisor_Approval_Claimed':False,'Decision_ID':binding['Decision_ID'],'Freeze_Authorization':'Researcher acceptance plus current explicit conditional freeze instruction; every active mandatory pre-freeze requirement must pass','Frozen_Official_Files':frozen_files,'Source_V6_ZIP_SHA256':binding['Source_ZIP_SHA256'],'Accepted_Exact_Implementation_SHA256':binding['Accepted_Implementation_SHA256'],'Accepted_93_Checks':'PASS_PRESERVED_NOT_RERUN','New_Closure_Result':{'File':'closure_evidence/results/Two_Blocker_Closure_Results.json','SHA256':sha(stage/'closure_evidence/results/Two_Blocker_Closure_Results.json')},'Verification_Supplement':{'File':'Step6_Freeze_Verification_Supplement.json','SHA256':sha(stage/'Step6_Freeze_Verification_Supplement.json')},'Closure_Environment':{'File':'closure_evidence/environment/Actual_Closure_Environment.json','SHA256':sha(stage/'closure_evidence/environment/Actual_Closure_Environment.json')},'Source_Plan_And_Register_Bytes_Changed':False,'Status_Overlay':'Accepted-not-frozen filenames, pre-closure annotations and old NOT RUN cells are preserved verbatim. This receipt and its verified supplement record current frozen status and close only the three requirement IDs affected by the two controls. Scientific content is not rewritten.','Post_Freeze_Checks':'NOT RUN','Employee_Explanations':'NOT RUN','Study_Model_Training':'NOT RUN','Domain_Classifier':'NOT RUN','Notebook_Action_After_Receipt':'STOP','Validity_Condition':'Valid only with the separate committed ZIP seal whose ZIP and receipt SHA256 values match the saved files; staging artifacts alone are not an issued receipt'}
        receipt_path=stage/'Step6_Freeze_Receipt.json';put(receipt_path,receipt)
        (stage/'Step6_Freeze_Receipt.sha256').write_text(sha(receipt_path)+'  Step6_Freeze_Receipt.json\n',encoding='utf-8')
        (stage/'READ_FIRST_FROZEN_STATUS.txt').write_text('STEP6 v6 — FROZEN EXACT BYTES\nThe seven official files in accepted_v6_snapshot are unchanged, including accepted-not-frozen filenames and historical status annotations. Current frozen status is recorded only by Step6_Freeze_Receipt.json, its verification supplement and the matching committed package seal. Do not edit those seven files to update labels; doing so invalidates their hashes. All post-freeze work remains NOT RUN. Stop after receipt issuance; this notebook generates no employee explanations or domain classifier.\n',encoding='utf-8')
        files=sorted(p for p in stage.rglob('*') if p.is_file());inventory=stage/'Step6_Frozen_Package_Inventory.json'
        put(inventory,{'Files':[{'File':p.relative_to(stage).as_posix(),'Bytes':p.stat().st_size,'SHA256':sha(p)} for p in files],'Self_Excluded':True});files.append(inventory)
        temp_zip=run/('_verified_staging_'+uuid.uuid4().hex[:8]+'.zip')
        with zipfile.ZipFile(temp_zip,'x',zipfile.ZIP_DEFLATED) as z:
            for p in files:z.write(p,p.relative_to(stage).as_posix())
        with zipfile.ZipFile(temp_zip) as z:
            assert z.testzip() is None,'Saved ZIP CRC failure'
            assert set(z.namelist())=={p.relative_to(stage).as_posix() for p in files},'Saved ZIP coverage differs'
            for p in files:assert hashlib.sha256(z.read(p.relative_to(stage).as_posix())).hexdigest()==sha(p),'Saved ZIP member mismatch: '+str(p)
            for r in frozen_files:assert hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen official-file hash mismatch'
        assert not integrity(run),'Original inputs changed during final package verification'
        # Both destinations are fresh children of this new run; never overwrite a
        # previous run. The commit seal is written LAST and defines issuance.
        assert all(p.resolve().is_relative_to(run.resolve()) for p in [temp_zip,archive,stage,final]),'Finalization target escaped the exact new run'
        os.replace(temp_zip,archive);os.replace(stage,final)
        seal={'Status':'COMMITTED_VERIFIED_FROZEN_PACKAGE','ZIP':str(archive),'ZIP_SHA256':sha(archive),'Freeze_Receipt_Path':str(final/'Step6_Freeze_Receipt.json'),'Freeze_Receipt_SHA256':sha(final/'Step6_Freeze_Receipt.json'),'Inventory_SHA256':sha(final/'Step6_Frozen_Package_Inventory.json'),'Official_File_Count':7,'All_Mandatory_PreFreeze_PASS':True,'Original_V6_Bytes_Unchanged':True,'Post_Freeze_Checks':'NOT RUN'}
        put(commit,seal)
        assert read(commit)['Freeze_Receipt_SHA256']==sha(final/'Step6_Freeze_Receipt.json') and read(commit)['ZIP_SHA256']==sha(archive)
        print('FREEZE ISSUED — exact v6 plan and six registers.\nFREEZE RECEIPT:',final/'Step6_Freeze_Receipt.json','\nSHA256:',seal['Freeze_Receipt_SHA256'],'\nVERIFIED PACKAGE:',archive,'\nCOMMIT SEAL:',commit,'\nSTOP: no employee explanations, study fitting or domain classifier executed.',flush=True)
        return receipt
    except Exception as e:
        result={'Status':'BLOCKED_FINALIZATION','Issue':str(e),'Freeze_Receipt_Issued':False,'Staging_Artifacts_Are_Not_Valid_Receipts':True}
        put(run/'reports/Finalization_Blocker.json',result);(run/'reports/Finalization_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8');print('BLOCKED — no committed freeze:',str(e),flush=True);return result
