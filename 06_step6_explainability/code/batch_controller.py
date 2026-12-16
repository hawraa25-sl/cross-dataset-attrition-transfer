"""Ordered controller: one freeze identity, one matched fold, three families, stop."""
import csv,hashlib,importlib.metadata as md,io,json,os,platform,subprocess,sys,time,uuid,venv,zipfile
from pathlib import Path
from datetime import datetime,timezone
from batch_common import *
def create(root,freeze_run,spec):
    root=Path(root);need(root.is_dir(),'Mount Drive: Step6_Project is not accessible')
    run=root/'10_explanations'/('S6_FIRST_BATCH_GUARD_V2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);run.mkdir(parents=True,exist_ok=False)
    for d in ['code','reports','environment','private','families','frozen_snapshot','method']: (run/d).mkdir()
    put(run/'Configuration.json',{'Run_ID':run.name,'Freeze_Run':str(freeze_run),'Freeze_Receipt_SHA256':RECEIPT_SHA,'Scope':ORDER,'Repetition':1,'Fold':1,'Direction':'IBM -> HR Primary','Configuration':'STRICT','Other_Folds':'NOT RUN','Reliability_Tiers':'NOT ASSIGNED','Domain_Classifier':'NOT RUN','Study_Model_Fits':0,'Guard_Revision':'GUARD_V2_EXACT_INFERENCE_CLASS_METADATA_ONLY','Preserved_Failed_Run':'/content/drive/MyDrive/Step6_Project/10_explanations/S6_FIRST_BATCH_20261204T124056688644Z_f6c5b9a3','Prior_Run_Modified':False})
    put(run/'private/Expected_Bindings.json',spec);print('NEW FIRST-BATCH RUN:',run,flush=True);return run
def safe_member(root,n):
    p=(Path(root)/n).resolve();need(p.is_relative_to(Path(root).resolve()) and '\\' not in n,'Unsafe ZIP member: '+n);return p
def bind(run):
    run=Path(run);c=read(run/'Configuration.json');spec=read(run/'private/Expected_Bindings.json');base=Path(c['Freeze_Run']);receipt=base/'frozen_package/Step6_Freeze_Receipt.json';archive=base/'Step6_v6_FROZEN_PACKAGE.zip';seal=base/'Step6_v6_FROZEN_PACKAGE.zip.seal.json'
    result={'Status':'FAIL','Issues':[]}
    try:
        checked({'Path':str(receipt),'SHA256':RECEIPT_SHA});r=read(receipt);s=read(seal)
        need(s['Status']=='COMMITTED_VERIFIED_FROZEN_PACKAGE' and s['Freeze_Receipt_SHA256']==RECEIPT_SHA and r['Status']=='FROZEN','Freeze receipt/seal status differs')
        need(s['All_Mandatory_PreFreeze_PASS'] is True and s['Original_V6_Bytes_Unchanged'] is True,'Unverified or edited frozen package')
        need(Path(s['ZIP'])==archive and Path(s['Freeze_Receipt_Path'])==receipt,'Seal paths differ from exact recorded run')
        checked({'Path':str(archive),'SHA256':s['ZIP_SHA256']})
        required=[file_pin(receipt),file_pin(seal),file_pin(archive)];snapshot=[]
        with zipfile.ZipFile(archive) as z:
            need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Frozen ZIP CRC/duplicate failure')
            need(z.read('Step6_Freeze_Receipt.json')==receipt.read_bytes(),'ZIP/loose receipt differ')
            invraw=z.read('Step6_Frozen_Package_Inventory.json');need(digest(invraw)==s['Inventory_SHA256'],'Frozen inventory/seal linkage differs');inv=json.loads(invraw)
            expected={x['File'] for x in inv['Files']}|{'Step6_Frozen_Package_Inventory.json'};need(set(z.namelist())==expected,'Frozen package inventory coverage differs')
            for rec in inv['Files']:
                b=z.read(rec['File']);need(len(b)==rec['Bytes'] and digest(b)==rec['SHA256'],'Frozen member differs: '+rec['File'])
            for n in z.namelist():
                b=z.read(n);p=safe_member(run/'frozen_snapshot',n);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);snapshot.append({'File':n,'SHA256':digest(b)})
            need(len(r['Frozen_Official_Files'])==7,'Expected one plan and six registers')
            for p in r['Frozen_Official_Files']:
                need(digest(z.read(p['File']))==p['SHA256'],'Official ZIP hash mismatch')
                checked({'Path':str(base/'frozen_package'/p['File']),'SHA256':p['SHA256']});required.append({'Path':str(base/'frozen_package'/p['File']),'SHA256':p['SHA256']})
            sup=json.loads(z.read(r['Verification_Supplement']['File']));need(digest(z.read(r['Verification_Supplement']['File']))==r['Verification_Supplement']['SHA256'] and all(x['Effective_Status']=='PASS' for x in sup['Mandatory_Requirements']),'Mandatory pre-freeze checks not all PASS')
        frozen=run/'frozen_snapshot/accepted_v6_snapshot';assessment=read(frozen/'Step6_PreFreeze_Assessment_v6.json');settings=read(frozen/'Step6_Accepted_Design_Settings_v6.json')
        need(settings['Background']['Seed_Base']==61203 and settings['SHAP_Residual_Tolerance']=={'ATOL':1e-6,'RTOL':1e-6},'Frozen design differs')
        tables={}
        for p in assessment['Registers']:
            need(sha(frozen/p['File'])==p['SHA256'],'Frozen register/assessment identity differs')
            rows=list(csv.DictReader((frozen/p['File']).open(encoding='utf-8-sig',newline='')));need(len(rows)==p['Rows'],'Register row count differs')
            tables[p['File']]=rows
        allmodels=next(v for k,v in tables.items() if 'Explanation_Experiment' in k);expl=next(v for k,v in tables.items() if 'Explainer_Configuration' in k);background=next(v for k,v in tables.items() if 'Background_Data' in k)
        units={}
        for proc in ORDER:
            expected=spec['Units'][proc];matches=[v for v in allmodels if v.get('Fitting_Unit_ID')==expected['Unit_ID']];need(len(matches)==1,'Exact registered unit missing or duplicated: '+proc);m=matches[0]
            need(m['Included_For_Explanations']=='TRUE' and m['Configuration']=='STRICT' and m['Repetition']=='1' and m['Outer_Fold']=='1' and m['Source_Cohort']=='IBM' and m['External_Cohort']=='HR_PRIMARY' and m['Source_Eligible_N']=='1470' and m['External_Eligible_N']=='279','Registered unit scope/count differs')
            e=[v for v in expl if v['Explainer_Config_ID']==m['Explainer_Config_ID']];b=[v for v in background if v['Background_ID']==m['Background_ID']];need(len(e)==len(b)==1,'Missing exact explainer/background linkage')
            e=e[0];b=b[0];need(e['Container_SHA256']==m['Model_Recorded_SHA256'] and e['Container_Path']==m['Model_Path'] and e['Background_ID']==m['Background_ID'] and e['Output_Scale']==m['Primary_Output_Scale']=='RAW_POSITIVE_ATTRITION_CLASS_MARGIN' and e['Positive_Class']==m['Positive_Class']=='1','Registered model/method/output linkage differs')
            need(float(e['SHAP_ATOL'])==float(e['SHAP_RTOL'])==1e-6 and json.loads(b['SeedSequence_JSON'])==[61203,1,1,1,1] and b['External_Employees_Allowed']=='FALSE','Frozen tolerance/background differs')
            need(e['Method_ID']=={'P01':'LR_LINEAR_INDEPENDENT_V1','CB01':'CB_NATIVE_SOURCE_REFERENCE_ID_PLACEHOLDER_V1','LG01':'LGB_EXACT_EMPIRICAL_CONSTRUCT_SHAPLEY_V1'}[proc],'Unaccepted family method; do not substitute')
            resultpin=json.loads(m['Phase0_Interface_Check_JSON']);resultdata=obj(resultpin);need(resultdata['Status']=='PASS','Phase0 unit not PASS')
            requestpin={'Path':str(Path(resultpin['Path']).with_name('Request.json')),'SHA256':expected['Request_SHA256']};full=obj(requestpin);q=selected_request(full)
            need(q['Component']['Model']['Path']==m['Model_Path'] and q['Component']['Model']['SHA256']==m['Model_Recorded_SHA256'],'Predecessor/frozen model linkage differs')
            need(q==expected['Selected_Request'],'Exact predecessor request content differs from reviewed binding')
            need(q['Unit_ID']==m['Fitting_Unit_ID'] and q['Memberships'] in json.loads(m['Membership_Reference_JSON']),'Predecessor unit/membership differs')
            for p in [resultpin,requestpin,*refs(q)]: checked(p);required.append(p)
            put(run/'private'/(proc+'_Request.json'),q)
            units[proc]={'Model':m,'Explainer':e,'Background':b,'Phase0_Result':resultdata,'Phase0_Result_Pin':resultpin,'Original_Request_Pin':requestpin,'Selected_Request':q}
        envref=settings['Environment_Evidence'];coderef=settings['Method_Implementation'];lockref=settings['Environment_Lock'];ap=frozen/coderef['Archive'];need(sha(ap)==coderef['Archive_SHA256'],'Accepted method archive differs')
        with zipfile.ZipFile(ap) as z:
            for ref,name in [(coderef,'accepted_method.py'),(envref,'Accepted_Environment.json'),(lockref,'Requirements_With_Hashes.txt')]:
                raw=z.read(ref['Member']);need(digest(raw)==ref['Member_SHA256'],'Accepted implementation/environment/lock identity differs');(run/'method'/name).write_bytes(raw)
            oldenv=json.loads(z.read('environment/Diagnostic_Environment.json'));put(run/'method/Recorded_Worker.json',oldenv)
        need(sha(run/'method/accepted_method.py')==r['Accepted_Exact_Implementation_SHA256'],'Frozen receipt implementation linkage differs')
        expected_environment=read(run/'method/Accepted_Environment.json')
        for proc,u in units.items():
            e=u['Explainer'];versions=json.loads(e['Exact_New_Explainer_Versions_JSON'])
            need(versions.pop('Python')==expected_environment['Python'],'Register/tested Python identity differs: '+proc)
            need(versions=={k:v['Version'] for k,v in expected_environment['Packages'].items()},'Register/tested package identities differ: '+proc)
            need(e['New_Environment_Lock_SHA256']==lockref['Member_SHA256'],'Register/frozen environment lock differs: '+proc)
            need(json.loads(e['Tested_Method_Code_Reference_JSON'])==coderef,'Register/frozen accepted implementation differs: '+proc)
        put(run/'private/Unit_Bindings.json',units);put(run/'private/Accepted_Settings.json',settings)
        # Include these generated copies in the run integrity guard, too.
        required.extend(file_pin(p) for p in [run/'private/Unit_Bindings.json',run/'private/Accepted_Settings.json',run/'private/Expected_Bindings.json',*list((run/'method').glob('*'))])
        result={'Status':'PASS','Freeze_Receipt':file_pin(receipt),'Frozen_Package':file_pin(archive),'Accepted_Implementation_SHA256':r['Accepted_Exact_Implementation_SHA256'],'Required_Pins':list({(p['Path'],p['SHA256']):p for p in required}.values()),'Frozen_Snapshot_Files':snapshot,'Unit_IDs':[units[k]['Model']['Fitting_Unit_ID'] for k in ORDER],'Issues':[]}
    except Exception as ex:result={'Status':'FAIL','Issues':[type(ex).__name__+': '+str(ex)]}
    put(run/'reports/Input_Binding.json',result);print('INPUT BINDING:',result['Status'],flush=True)
    if result['Status']=='PASS':print('FREEZE RECEIPT SHA256 VERIFIED:',RECEIPT_SHA,'\nUnits:',', '.join(result['Unit_IDs']),flush=True)
    for x in result['Issues']:print(x,flush=True)
    return result
def child_env():
    e=os.environ.copy()
    for k in ['PYTHONPATH','PYTHONHOME','PIP_TARGET','PIP_PREFIX','PIP_USER']:e.pop(k,None)
    e.update(MPLBACKEND='Agg',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PIP_CONFIG_FILE=os.devnull);return e
def command(args,log):
    with Path(log).open('w',encoding='utf-8') as f:p=subprocess.run([str(a) for a in args],stdout=f,stderr=subprocess.STDOUT,env=child_env())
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
        integrity(run);py=read(run/'environment/Environment_Receipt.json')['Python'];print('RUNNING',stage,'— outputs saved before proceeding',flush=True)
        # -I excludes cwd, so bootstrap only the explicitly pinned code directory.
        bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')"
        command([py,'-I','-c',bootstrap,run/'code',run/'code/batch_worker.py','--run',run,'--stage',stage],run/'reports'/(stage+'_Worker.log'))
        result=read(dest);print(stage,result['Status'],result.get('Reason',''),flush=True);return result
    except Exception as ex:
        if not dest.exists():put(dest,{'Status':'FAIL','Reason':str(ex),'Observed_Runtime_Seconds':None,'Unit':stage,'Verified_Outputs':False})
        if isinstance(ex,SharedFailure) and not (run/'reports/Batch_Stop.json').exists():put(run/'reports/Batch_Stop.json',{'Reason':str(ex),'Scope':'SHARED_INPUT_IDENTITY'})
        print(stage,'FAILED; preserved logs:',ex,flush=True);return read(dest)
def finish(run):
    run=Path(run);rows=[]
    for proc in ORDER:
        p=run/'families'/proc/'Verification_Receipt.json';r=read(p) if p.exists() else {'Status':'NOT RUN'}
        rows.append({'Unit':r.get('Unit',proc),'Source_N':r.get('Source_N'),'External_N':r.get('External_N'),'Background_N':r.get('Background_N'),'Max_Reconstruction_Error':r.get('Max_Reconstruction_Error'),'Prediction_Check':r.get('Prediction_Check','NOT RUN'),'Family_Method_Check':r.get('Family_Method_Check','NOT RUN'),'State_Preservation':r.get('State_Preservation','NOT RUN'),'Runtime_Seconds':r.get('Observed_Runtime_Seconds'),'Status':r['Status'],'Output_Path':str(p.parent),'Receipt':str(p) if p.exists() else '', 'Reason':r.get('Reason','')})
    p=run/'reports/First_Batch_Summary.csv'
    if not p.exists():
        with p.open('x',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    estimates=[]
    for row in rows:
        sec=row['Runtime_Seconds']
        estimates.append({'Unit':row['Unit'],'Estimate_15_Same_Procedure_Strict_Units_Seconds':15*sec if row['Status']=='VERIFIED' and sec is not None else None,'Assumptions':'Serial same hardware/model complexity/background100; similar source-heldout count and HR Primary279; first unit includes load and verification costs. Indicative only; not a measured full-run cost.','Unmeasured':'Other directions, Expanded families, model depth/iterations, environment setup and Drive IO variability. Expanded LightGBM (256 versus16 coalitions) is unmeasured: NO time estimate issued;16x coalition count alone is not a reliable runtime forecast.'})
    if not (run/'reports/Runtime_Estimates.json').exists():put(run/'reports/Runtime_Estimates.json',estimates)
    if not (run/'reports/Batch_Receipt.json').exists():
        files=[p for p in run.rglob('*') if p.is_file() and p.name!='Batch_Receipt.json'];put(run/'reports/Batch_Receipt.json',{'Status':'THREE_UNITS_VERIFIED' if all(x['Status']=='VERIFIED' for x in rows) else 'INCOMPLETE','Rows':rows,'Files':[{'File':p.relative_to(run).as_posix(),'SHA256':sha(p),'Bytes':p.stat().st_size} for p in files],'Stop_After_Three_Units':True,'Study_Model_Fits':0,'Reliability_Tiers':'NOT ASSIGNED','Other_Folds':'NOT RUN','Domain_Classifier':'NOT RUN','Single_Fold_Is_Not_Stability_Evidence':True})
    print('SUMMARY:',p,'\nSTOP after P01, CB01 and LG01, repetition1 fold1 Strict.',flush=True);return rows
