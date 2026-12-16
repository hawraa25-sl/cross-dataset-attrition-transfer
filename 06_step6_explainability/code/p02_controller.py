"""P02-only Expanded LR outer controller; eight signed constructs and matched P01 reference."""
import csv,gzip,hashlib,io,json,math,os,shutil,subprocess,time,uuid
from pathlib import Path
from datetime import datetime,timezone
import runtime_support as legacy
from batch_common import *

METHODS={'P02':'LR_LINEAR_INDEPENDENT_V1'}
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
def table(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def event(run,kind,detail,uid='',rep=None,fold=None):
    rec={'UTC':datetime.now(timezone.utc).isoformat(),'Kind':kind,'Unit':uid,'Repetition':rep,'Fold':fold,'Detail':str(detail)}
    with (Path(run)/'logs/Events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(rec)+'\n');f.flush();os.fsync(f.fileno())
def safe_uid(uid):need(uid and all(c.isalnum() or c in '_-' for c in uid),'Unsafe registered unit ID')
def start(root,freeze_run,recovery_runs,sources,auto_discover=True):
    root=Path(root);need(root.is_dir(),'Mount Drive: Step6_Project inaccessible');recover=[];discovery=[]
    for value in recovery_runs:
        p=Path(value);need(p.is_dir() and p.resolve().is_relative_to((root/'10_explanations').resolve()),'Invalid explicit P02 recovery folder');recover.append(str(p))
    if auto_discover:
        candidates=sorted((root/'10_explanations').glob('S6_P02_EXPANDED_OUTER_*'),reverse=True);need(len(candidates)<=200,'Use explicit recovery roots; more than200 matching P02 folders')
        for p in candidates:
            try:
                cfg=read(p/'Configuration.json')
                if cfg.get('Scope')=='P02 IBM_TO_HR_PRIMARY EXPANDED OUTER ONLY' and cfg.get('Freeze_Receipt_SHA256')==RECEIPT_SHA and cfg.get('Expected_Total')==15:
                    if str(p) not in recover:recover.append(str(p))
                    discovery.append({'Path':str(p),'Status':'CANDIDATE_ONLY_REQUIRES_UNIT_VERIFICATION'})
            except Exception as ex:discovery.append({'Path':str(p),'Status':'NOT_ACCEPTED','Reason':str(ex)})
    run=root/'10_explanations'/('S6_P02_EXPANDED_OUTER_'+stamp());run.mkdir(parents=True,exist_ok=False)
    for d in ['code','private','reports','environment','method','frozen_snapshot','folds','checkpoints','logs']:(run/d).mkdir()
    for n,s in sources.items():(run/'code'/n).write_bytes(s.encode())
    put(run/'code/Execution_Source_Hashes.json',{'Files':[{'File':n,'SHA256':sha(run/'code'/n)} for n in sources]})
    put(run/'Configuration.json',{'Run_ID':run.name,'Freeze_Run':str(freeze_run),'Freeze_Receipt_SHA256':RECEIPT_SHA,'Recovery_Runs':recover,'Scope':'P02 IBM_TO_HR_PRIMARY EXPANDED OUTER ONLY','Expected_Total':15,'Source_Cohort':'IBM','Source_Eligible_N':1470,'External_Cohort':'HR_PRIMARY','External_Eligible_N':279,'First_Unit_Gate':'P02_R1_F1_MUST_VERIFY_BEFORE_OTHER_UNITS','Construct_Count':8,'Signed_Constructs':True,'Strict_Outputs_Modified_Or_Recomputed':False,'Study_Model_Training':0,'Reverse_Expanded':'NOT RUN','Full_Source':'NOT RUN','Stability_Interpretation':'NOT PERFORMED','Reliability_Tiers':'NOT ASSIGNED','Domain_Classifier':'NOT RUN'})
    put(run/'reports/Recovery_Discovery.json',{'Scope':'Exact P02 completion prefix/configurations only','Candidates':discovery});print('NEW P02 EXPANDED RUN:',run,flush=True);return run



def guard_master(run):
    run=Path(run);binding=integrity(run)
    if (run/'reports/Completion_Binding.json').exists():
        b=read(run/'reports/Completion_Binding.json');need(b['Status']=='PASS','Completion binding not PASS')
        checked(b['Matrix']);checked(b['Configuration'])
    return binding

def bind(run):
    import zipfile
    run=Path(run);cfg=read(run/'Configuration.json');base=Path(cfg['Freeze_Run']);rp=base/'frozen_package/Step6_Freeze_Receipt.json';zp=base/'Step6_v6_FROZEN_PACKAGE.zip';sp=base/'Step6_v6_FROZEN_PACKAGE.zip.seal.json';result={'Status':'FAIL','Issues':[]}
    try:
        checked({'Path':str(rp),'SHA256':RECEIPT_SHA});receipt=read(rp);seal=read(sp)
        need(receipt['Status']=='FROZEN' and seal['Status']=='COMMITTED_VERIFIED_FROZEN_PACKAGE' and seal['Freeze_Receipt_SHA256']==RECEIPT_SHA and seal['All_Mandatory_PreFreeze_PASS'] is True,'Freeze receipt/seal not verified')
        need(Path(seal['ZIP'])==zp and Path(seal['Freeze_Receipt_Path'])==rp and seal['Original_V6_Bytes_Unchanged'] is True,'Freeze path/status linkage differs');checked({'Path':str(zp),'SHA256':seal['ZIP_SHA256']})
        snapshot=[];required=[file_pin(rp),file_pin(sp),file_pin(zp),file_pin(run/'Configuration.json')]
        with zipfile.ZipFile(zp) as z:
            need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Frozen ZIP integrity failure');need(z.read('Step6_Freeze_Receipt.json')==rp.read_bytes(),'Loose/packaged receipt differ')
            raw=z.read('Step6_Frozen_Package_Inventory.json');need(digest(raw)==seal['Inventory_SHA256'],'Inventory/seal mismatch');inventory=json.loads(raw)
            need(set(z.namelist())=={p['File'] for p in inventory['Files']}|{'Step6_Frozen_Package_Inventory.json'},'Frozen package coverage differs')
            for p in inventory['Files']:need(len(z.read(p['File']))==p['Bytes'] and digest(z.read(p['File']))==p['SHA256'],'Frozen member changed: '+p['File'])
            for name in z.namelist():
                out=(run/'frozen_snapshot'/name).resolve();need(out.is_relative_to((run/'frozen_snapshot').resolve()) and '\\' not in name,'Unsafe member path');out.parent.mkdir(parents=True,exist_ok=True);raw=z.read(name);out.write_bytes(raw);snapshot.append({'File':name,'SHA256':digest(raw)})
            need(len(receipt['Frozen_Official_Files'])==7,'Expected plan plus six registers')
            for p in receipt['Frozen_Official_Files']:need(digest(z.read(p['File']))==p['SHA256'],'Frozen official file hash mismatch')
            supplementary=z.read(receipt['Verification_Supplement']['File']);need(digest(supplementary)==receipt['Verification_Supplement']['SHA256'] and all(p['Effective_Status']=='PASS' for p in json.loads(supplementary)['Mandatory_Requirements']),'Mandatory freeze evidence not PASS')
        frozen=run/'frozen_snapshot/accepted_v6_snapshot';assessment=read(frozen/'Step6_PreFreeze_Assessment_v6.json');settings=read(frozen/'Step6_Accepted_Design_Settings_v6.json');pins=read(run/'code/P02_Input_Identities.json');tables={}
        for p in assessment['Registers']:
            need(sha(frozen/p['File'])==p['SHA256'],'Register identity mismatch');rows=list(csv.DictReader((frozen/p['File']).open(encoding='utf-8-sig',newline='')));need(len(rows)==p['Rows'],'Register count differs');tables[p['File']]=rows
        models=next(v for k,v in tables.items() if 'Explanation_Experiment' in k);explainers=next(v for k,v in tables.items() if 'Explainer_Configuration' in k);backgrounds=next(v for k,v in tables.items() if 'Background_Data' in k)
        selected=[m for m in models if m['Included_For_Explanations']=='TRUE' and m['Procedure_ID'] in ORDER and m['Fit_Scope']=='OUTER_SOURCE_REFIT' and m['Configuration']=='EXPANDED' and m['Source_Cohort']=='IBM' and m['External_Cohort']=='HR_PRIMARY'];need(len(selected)==15 and len({m['Fitting_Unit_ID'] for m in selected})==15,'Frozen scope is not15 distinct P02 Expanded outer units');need({m['Fitting_Unit_ID'] for m in selected}==set(pins['Units']),'Exact predecessor identity coverage differs')
        matrix={}
        for m in selected:
            uid=m['Fitting_Unit_ID'];safe_uid(uid);proc=m['Procedure_ID'];rep=int(m['Repetition']);fold=int(m['Outer_Fold']);need(rep in [1,2,3] and fold in [1,2,3,4,5],'Out-of-scope fold')
            es=[e for e in explainers if e['Explainer_Config_ID']==m['Explainer_Config_ID']];bs=[b for b in backgrounds if b['Background_ID']==m['Background_ID']];need(len(es)==len(bs)==1,'Missing/duplicate method or background');e,b=es[0],bs[0]
            need(e['Method_ID']==METHODS[proc] and e['Container_SHA256']==m['Model_Recorded_SHA256'] and e['Container_Path']==m['Model_Path'],'Model/method binding differs')
            need(e['Output_Scale']==m['Primary_Output_Scale']=='RAW_POSITIVE_ATTRITION_CLASS_MARGIN' and e['Positive_Class']==m['Positive_Class']=='1','Positive class/scale differs')
            need(float(e['SHAP_ATOL'])==float(e['SHAP_RTOL'])==1e-6 and m['Source_Eligible_N']=='1470' and m['External_Eligible_N']=='279','Frozen tolerances/cohort counts differ')
            need(json.loads(b['SeedSequence_JSON'])==[61203,1,1,rep,fold] and b['External_Employees_Allowed']=='FALSE' and b['Use_Same_BG_For_Source_And_External']=='TRUE','Wrong fold-specific IBM source-training background rule')
            resultpin=json.loads(m['Phase0_Interface_Check_JSON']);requestpin={'Path':str(Path(resultpin['Path']).with_name('Request.json')),'SHA256':pins['Units'][uid]['Request_Pin']['SHA256']}
            matches=[p for p in models if p['Model_Record_ID']==pins['Units'][uid]['Matched_P01_Model_Record_ID']]
            need(len(matches)==1,'Matched frozen P01 record missing/duplicated');p01=matches[0]
            need(p01['Procedure_ID']=='P01' and p01['Configuration']=='STRICT' and p01['Fit_Scope']=='OUTER_SOURCE_REFIT' and p01['Repetition']==m['Repetition'] and p01['Outer_Fold']==m['Outer_Fold'] and p01['Source_Cohort']=='IBM' and p01['External_Cohort']=='HR_PRIMARY','P01 reference is not the corresponding registered Strict unit')
            matched={'Model':p01,'Request_Pin':pins['Units'][uid]['Matched_P01_Request_Pin'],'Receipt_Pin':pins['Units'][uid]['Matched_P01_Receipt']}
            matrix[uid]={'UID':uid,'Proc':proc,'Rep':rep,'Fold':fold,'Model':m,'Explainer':e,'Background':b,'Phase0_Result_Pin':resultpin,'Original_Request_Pin':requestpin,'Matched_P01':matched}
        for rep in [1,2,3]:
            for fold in [1,2,3,4,5]:need({u['Proc'] for u in matrix.values() if u['Rep']==rep and u['Fold']==fold}==set(ORDER),'Incomplete registered pair')
        strict=obj(pins['Strict_Completion_Receipt']);need(strict['Batch_Complete'] is True and strict['Distinct_Verified']==45,'Supplied Strict completion evidence no longer verifies')
        need(strict['Coverage_Table']['SHA256']==pins['Strict_Coverage_Table']['SHA256'],'Strict coverage/receipt binding differs');checked(pins['Strict_Coverage_Table'])
        required.extend([pins['Strict_Completion_Receipt'],pins['Strict_Coverage_Table']])
        put(run/'private/Registered_Matrix.json',matrix);put(run/'private/Accepted_Settings.json',settings)
        code=settings['Method_Implementation'];env=settings['Environment_Evidence'];lock=settings['Environment_Lock'];archive=frozen/code['Archive'];need(sha(archive)==code['Archive_SHA256'],'Accepted method archive mismatch')
        with zipfile.ZipFile(archive) as z:
            for reference,name in [(code,'accepted_method.py'),(env,'Accepted_Environment.json'),(lock,'Requirements_With_Hashes.txt')]:
                raw=z.read(reference['Member']);need(digest(raw)==reference['Member_SHA256'],'Accepted implementation/environment mismatch');(run/'method'/name).write_bytes(raw)
            put(run/'method/Recorded_Worker.json',json.loads(z.read('environment/Diagnostic_Environment.json')))
        need(code['Member_SHA256']==receipt['Accepted_Exact_Implementation_SHA256'],'Method/freeze linkage differs');profile=read(run/'method/Accepted_Environment.json')
        for u in matrix.values():
            e=u['Explainer'];v=json.loads(e['Exact_New_Explainer_Versions_JSON']);need(v.pop('Python')==profile['Python'] and v=={k:d['Version'] for k,d in profile['Packages'].items()},'Register/environment identity differs');need(e['New_Environment_Lock_SHA256']==lock['Member_SHA256'] and json.loads(e['Tested_Method_Code_Reference_JSON'])==code,'Register implementation/lock mismatch')
        initial={}
        for proc in ORDER:
            u=next(u for u in matrix.values() if u['Proc']==proc and u['Rep']==u['Fold']==1);r=obj(u['Phase0_Result_Pin']);need(r['Status']=='PASS','First-fold availability not PASS');q=selected_request(obj(u['Original_Request_Pin']));need(q['Unit_ID']==u['UID'] and q['Component']['Model']['Path']==u['Model']['Model_Path'] and q['Component']['Model']['SHA256']==u['Model']['Model_Recorded_SHA256'],'First-fold exact state mismatch')
            for p in [u['Phase0_Result_Pin'],u['Original_Request_Pin'],*refs(q)]:checked(p);required.append(p)
            initial[proc]={**u,'Selected_Request':q,'Phase0_Result':r}
        put(run/'private/Unit_Bindings.json',initial)
        required.extend(file_pin(p) for p in [run/'private/Registered_Matrix.json',run/'private/Accepted_Settings.json',run/'private/Unit_Bindings.json',*list((run/'method').iterdir())] if p.is_file())
        for p in pins['Worker_Sources']:need(sha(run/'code'/p['File'])==p['SHA256'],'Worker source differs from this reviewed HR direction adapter')
        result={'Status':'PASS','Freeze_Receipt':file_pin(rp),'Frozen_Package':file_pin(zp),'Accepted_Implementation_SHA256':code['Member_SHA256'],'Required_Pins':list({(p['Path'],p['SHA256']):p for p in required}.values()),'Frozen_Snapshot_Files':snapshot,'Unit_IDs':list(matrix),'Issues':[]}
    except Exception as ex:result={'Status':'FAIL','Issues':[type(ex).__name__+': '+str(ex)]}
    put(run/'reports/Input_Binding.json',result)
    if result['Status']=='PASS':put(run/'reports/Completion_Binding.json',{'Status':'PASS','Matrix':file_pin(run/'private/Registered_Matrix.json'),'Configuration':file_pin(run/'Configuration.json'),'Registered_Units':15})
    print('FROZEN P02 EXPANDED15-UNIT BINDING:',result['Status'],result.get('Issues',[]),flush=True);return result



def setup_environment(run):
    guard_master(run);result=legacy.environment(run)
    if result['Status']=='PASS':legacy.execute(run,'GUARD_SELF_TEST')
    return result

def matrix_group(run,rep,fold):
    allu=read(Path(run)/'private/Registered_Matrix.json');return {u['Proc']:dict(u,UID=uid) for uid,u in allu.items() if u['Rep']==rep and u['Fold']==fold}

def resolve_group(run,rep,fold):
    """Validate the exact P02 fitting membership before independently sampling its background."""
    units=matrix_group(run,rep,fold);need(set(units)==set(ORDER),'Registered trio missing');common=None;pins=[]
    for proc in ORDER:
        u=units[proc];m=u['Model'];r=obj(u['Phase0_Result_Pin']);need(r['Status']=='PASS','Phase0 availability result not PASS: '+u['UID']);q=selected_request(obj(u['Original_Request_Pin']))
        need(q['Unit_ID']==u['UID'] and q['Procedure_ID']==proc and int(q['Repetition'])==rep and int(q['Fold'])==fold and q['Configuration']=='EXPANDED' and q['Fit_Scope']=='OUTER_SOURCE_REFIT' and q['Source_Domain']=='IBM' and q['External_Domain']=='HR' and q['Source_Target']=='IBM' and q['External_Target']=='HR_PRIMARY','Request/scope mismatch: '+u['UID'])
        need(q['Component']['Model']['Path']==m['Model_Path'] and q['Component']['Model']['SHA256']==m['Model_Recorded_SHA256'],'Saved model differs: '+u['UID'])
        for p in [u['Phase0_Result_Pin'],u['Original_Request_Pin'],*refs(q)]:checked(p);pins.append(p)
        expected_profile=read(Path(run)/'method/Accepted_Environment.json');recorded_profile=r['Environment']
        need(recorded_profile['Python']==expected_profile['Python'],'Serialized-unit Python profile differs: '+u['UID'])
        for name,details in recorded_profile['Packages'].items():need(details['Version']==expected_profile['Packages'][name]['Version'],'Serialized-unit dependency differs: '+u['UID']+'/'+name)
        parent,held=memberships(q);need(len(parent)+len(held)==1470,'IBM membership total differs')
        meta=obj(q['Component']['Metadata']);meta=meta.get('Meta',meta);expected=meta['Parent_IDs'] if q['Kind']=='LR' else meta['Source_IDs'];need(expected==parent,'Fitted metadata/source-membership order differs: '+u['UID'])
        if common is None:common=(set(parent),set(held))
        need(set(parent)==common[0] and set(held)==common[1],'P02_MEMBERSHIP_MISMATCH; no background shared; repetition '+str(rep)+' fold '+str(fold))
        matched=u['Matched_P01'];p01q=selected_request(obj(matched['Request_Pin']));p01r=obj(matched['Receipt_Pin'])
        for ref in [matched['Request_Pin'],matched['Receipt_Pin'],p01q['Memberships'],p01q['Component']['Metadata'],p01r['Shared_Receipt']]:checked(ref);pins.append(ref)
        p01shared=obj(p01r['Shared_Receipt'])
        for ref in [p01shared['Memberships'],p01shared['Background_ID_File']]:checked(ref);pins.append(ref)
        u.update(Selected_Request=q,Phase0_Result=r,Parents=parent,Held=held)
    return units,list({(p['Path'],p['SHA256']):p for p in pins}.values())

def validate_shared(sharedpin,units):
    sr=obj(sharedpin);need(sr['Status']=='PASS','Saved shared receipt not PASS');members=obj(sr['Memberships']);checked(sr['Background_ID_File']);p0=units['P02'];bg=members['Background'];ext=members['External_Eligible']
    need(len(ext)==len(set(ext))==279 and len(bg)==len(set(bg))==min(100,len(p0['Parents'])),'Shared external/background counts differ')
    need(members['Background_SeedSequence']==[61203,1,1,p0['Rep'],p0['Fold']],'Shared background uses another fold seed')
    need(set(bg)<=set(p0['Parents']) and not set(bg)&(set(p0['Held'])|set(ext)),'Shared background is not current source-training only')
    need(sr['Background_ID_Order_SHA256']==digest(jb(bg)),'Shared background ID hash mismatch')
    # The eligible employee list is independently bound to the exact saved LR
    # evaluation file, not copied from fold1 or inferred from row positions.
    raw=checked(p0['Selected_Request']['External_Eligible']);rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))));need([r['External_Row_ID'] for r in rows]==ext,'Eligible external ID order differs from exact saved evidence')
    for proc,u in units.items():
        own=members['Per_Unit'][proc];need(own['Source_Training']==u['Parents'] and own['Source_Held_Out']==u['Held'],'Saved shared receipt belongs to different fitted membership: '+u['UID'])
    from p01_background import compare_p01_background
    saved=obj(sr['P01_Background_Comparison']);current=compare_p01_background(p0['Matched_P01'],p0['Parents'],p0['Held'],bg)
    need(jb(saved)==jb(current) and current['Status']!='DIFFERENT_WITH_IDENTICAL_MEMBERSHIPS','P01 comparison no longer matches checkpoint')
    return sr,members

def fold_context(run,units,members):
    expected_sources=read(Path(run)/'code/P02_Input_Identities.json')['Worker_Sources'];p0=units['P02']
    return {'Frozen_Receipt_SHA256':RECEIPT_SHA,'Rep':p0['Rep'],'Fold':p0['Fold'],'Direction':'IBM_TO_HR_PRIMARY','Configuration':'EXPANDED','Verified_Worker_Sources':expected_sources,'Accepted_Method_Code_SHA256':sha(Path(run)/'method/accepted_method.py'),'Training_Set_SHA256':digest(jb(sorted(p0['Parents']))),'Heldout_Set_SHA256':digest(jb(sorted(p0['Held']))),'Background_ID_Order_SHA256':digest(jb(members['Background'])),'External_ID_Order_SHA256':digest(jb(members['External_Eligible'])),'SeedSequence':[61203,1,1,p0['Rep'],p0['Fold']],'Units':{p:{'UID':u['UID'],'Selected_Request_SHA256':digest(jb(u['Selected_Request'])),'Original_Request_SHA256':u['Original_Request_Pin']['SHA256'],'Model_SHA256':u['Model']['Model_Recorded_SHA256'],'Heldout_Order_SHA256':digest(jb(u['Held'])),'Method_ID':u['Explainer']['Method_ID'],'Matched_P01_Receipt_SHA256':u['Matched_P01']['Receipt_Pin']['SHA256']} for p,u in units.items()}}

def _all_status_pass(value):
    if isinstance(value,dict):
        if 'Status' in value:need(value['Status']=='PASS','A saved substantive check is not PASS')
        for v in value.values():_all_status_pass(v)
    elif isinstance(value,list):
        for v in value:_all_status_pass(v)

def verify_completed(run,u,receiptpin,units,expected_context=None):
    """Hash/CSV verification only. NEVER calculates an explanation or loads a model."""
    r=obj(receiptpin);need(r.get('Status')=='VERIFIED' and r.get('Verified_Outputs') is True and r.get('Unit')==u['UID'],'Unit receipt is not verified/exact')
    need(r['Frozen_Receipt_SHA256']==RECEIPT_SHA and r['Model_Container']==u['Selected_Request']['Component']['Model'],'Receipt model/freeze identity differs')
    need(r['Family_Method_ID']==u['Explainer']['Method_ID'] and r['ATOL']==r['RTOL']==1e-6 and r['Study_Model_Fits']==0 and r['Separate_Raw_Diagnostic_Loaded'] is False,'Receipt method/tolerance/training scope differs')
    need(r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS','Required family checks not PASS')
    folder=Path(receiptpin['Path']).parent
    for p in r['Outputs']:
        out=(folder/p['File']).resolve();need(out.is_relative_to(folder.resolve()),'Output manifest escaped unit folder');checked({'Path':str(out),'SHA256':p['SHA256']});need(out.stat().st_size==p['Bytes'],'Output bytes differ')
    need(sha(folder/'Fitted_State_BEFORE.json')==r['State_BEFORE_SHA256']==r['State_AFTER_SHA256']==sha(folder/'Fitted_State_AFTER.json'),'Fitted-state before/after identities differ')
    need(r['Prediction_Preservation']['Status']=='PASS' and r['Prediction_Preservation']['Maximum_Absolute_Difference']==0,'Native predictions changed')
    audit=obj(r['Fitting_Guard_Audit']);need(audit['Policy']=='GUARD_V2_EXACT_CALIBRATED_INFERENCE_CLASS_METADATA_ONLY' and audit['Allowed_Class_Metadata_Calls']>0 and not audit['Blocked_Fitting_Calls'] and audit['Predictive_Or_Preprocessing_Or_Calibration_Training_Allowed'] is False,'Guard audit missing or indicates fitting/mismatch')
    ib=obj(r['Batch_Input_Binding']);need(ib['Status']=='PASS' and ib['Freeze_Receipt']['SHA256']==RECEIPT_SHA,'Original unit input binding invalid')
    workroot=Path(r['Batch_Input_Binding']['Path']).parent.parent
    manifest=read(workroot/'code/Execution_Source_Hashes.json');expected_sources=read(Path(run)/'code/P02_Input_Identities.json')['Worker_Sources']
    need(manifest['Files']==expected_sources,'Saved unit worker manifest differs from verified guard-v2 worker')
    for code in expected_sources:checked({'Path':str(workroot/'code'/code['File']),'SHA256':code['SHA256']})
    checked(ib['Freeze_Receipt']);checked(ib['Frozen_Package']);need(checked(r['Accepted_Method_Code'])== (Path(run)/'method/accepted_method.py').read_bytes(),'Unit used different exact implementation')
    env=obj(r['Environment_Receipt']);need(env['Status']=='PASS','Unit environment receipt not PASS');actual=obj(env['Actual']);expected=read(Path(run)/'method/Accepted_Environment.json')
    need(actual['Python']==expected['Python'],'Unit Python identity differs')
    for k,v in expected['Packages'].items():need(actual['Packages'].get(k,{}).get('Version')==v['Version'],'Unit dependency identity differs: '+k)
    imports=obj(r['Imported_Environment']);need(imports['Python']==actual['Python'],'Actual imported Python differs')
    for k,v in imports['Packages'].items():need(v['Version']==actual['Packages'][k]['Version'],'Actual imported dependency differs: '+k)
    sr,members=validate_shared(r['Shared_Receipt'],units);context=fold_context(run,units,members)
    if expected_context is not None:need(jb(context)==jb(expected_context),'Checkpoint context differs from current fold-specific inputs/background')
    need(r['Source_N']==len(u['Held']) and r['External_N']==279 and r['Background_N']==len(members['Background']) and r['Background_ID_Order_SHA256']==context['Background_ID_Order_SHA256'],'Unit employee/background coverage differs')
    constructs=json.loads(u['Model']['Constructs_JSON']);baselines=[]
    for pop,ids in [('SOURCE_HELD_OUT',u['Held']),('EXTERNAL_HR_PRIMARY',members['External_Eligible'])]:
        rows=list(csv.DictReader((folder/(pop+'_Construct_Attributions.csv')).open(encoding='utf-8-sig',newline='')));need([v['Row_ID'] for v in rows]==ids and len(set(ids))==len(ids),'Saved explanation employee alignment/count differs')
        for v in rows:
            need(v['Model_SHA256']==u['Model']['Model_Recorded_SHA256'] and v['Background_ID_Order_SHA256']==context['Background_ID_Order_SHA256'] and v['Population']==pop,'Attribution row provenance differs')
            values=[float(v[c]) for c in constructs];base=float(v['Baseline_Raw_Margin']);raw=float(v['Native_Raw_Margin']);need(all(math.isfinite(a) for a in [*values,base,raw]),'Nonfinite saved explanation')
            need(abs(base+sum(values)-raw)<=1e-6+1e-6*abs(raw),'Saved raw-margin reconstruction fails frozen tolerance');baselines.append(base)
    need(all(abs(b-baselines[0])<=1e-6+1e-6*abs(baselines[0]) for b in baselines),'Source/external baselines differ with same background')
    method=read(folder/'Method_Checks.json');pred=read(folder/'Prediction_Checks.json');need(len(method)==len(pred)==2,'Missing population check results');_all_status_pass(method);_all_status_pass(pred)
    if u['Proc']=='CB03':need(all('Placeholder_Attribution_Invariance' in v and 'Placeholder_Baseline_Invariance' in v for v in method),'Actual-state placeholder invariance evidence missing')
    need(r.get('All_Encoded_Predictors_Mapped_Exactly_Once') is True and r.get('Signed_Construct_Count')==8,'Encoded-to-construct verification absent')
    encoded_map=list(csv.DictReader((folder/'Encoded_Predictor_Construct_Map.csv').open(encoding='utf-8-sig',newline='')))
    groups=read(folder/'Encoded_Construct_Groups.json');indices=[int(v['Encoded_Index']) for v in encoded_map]
    need(len(indices)==len(set(indices)) and sorted(indices)==list(range(len(indices))),'Encoded predictors are not covered exactly once')
    mapping=json.loads(u['Model']['Scientific_Construct_To_Native_Input_JSON']);need(set(groups)==set(mapping) and len(groups)==8,'Registered eight-construct map differs')
    for v in encoded_map:need(v['Registered_Construct'] in mapping and v['Registered_Raw_Input']==mapping[v['Registered_Construct']] and int(v['Encoded_Index']) in groups[v['Registered_Construct']],'Encoded predictor mapped to wrong construct')
    need(r['P01_Background_Comparison']==obj(sr['P01_Background_Comparison']),'Unit receipt/P01 background comparison differ')
    return r,context

def execute_fold(run,rep,fold):
    run=Path(run)
    try:
        guard_master(run);units,required=resolve_group(run,rep,fold);dest,context=prepare_fold(run,rep,fold,units,required);u=units['P02']
    except Exception as ex:event(run,'FOLD_BLOCKED_NO_SHARED_BACKGROUND',ex,rep=rep,fold=fold);print('P02 UNIT BLOCKED',rep,fold,ex,flush=True);return False,{'Status':'FAIL','Reason':str(ex)}
    old=recover_unit(run,u,units,context)
    if old:print('REUSE P02',u['UID'],old[3],flush=True);return True,{'Status':'VERIFIED','Origin':old[3],'Receipt':old[2]}
    try:
        guard_master(run);integrity(dest);py=read(run/'environment/Environment_Receipt.json')['Python'];bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')"
        legacy.command([py,'-I','-c',bootstrap,dest/'code',dest/'code/batch_worker.py','--run',dest,'--stage','P02'],dest/'reports/P02_Worker.log')
        pin=file_pin(dest/'families/P02/Verification_Receipt.json');r,_=verify_completed(run,u,pin,units,context);cp=commit_unit(run,u,pin,context);event(run,'UNIT_NEWLY_VERIFIED',cp,u['UID'],rep,fold);print('P02 VERIFIED NEW',u['UID'],flush=True)
        return True,{'Status':'VERIFIED','Origin':'NEWLY_COMPLETED_THIS_RUN','Receipt':pin,'Checkpoint':str(cp),'P01_Comparison':r['P01_Background_Comparison']['Status']}
    except Exception as ex:event(run,'UNIT_FAILED',ex,u['UID'],rep,fold);print('P02 UNIT FAILED',u['UID'],ex,flush=True);return False,{'Status':'FAIL','Reason':str(ex),'Diagnostic_Folder':str(dest)}

def first_unit_gate(run):
    run=Path(run);guard_master(run);need(read(run/'environment/Environment_Receipt.json')['Status']=='PASS' and read(run/'reports/Fitting_Guard_SelfTest.json')['Status']=='PASS','Environment/guard prerequisites not PASS');path=run/'reports/First_Unit_Gate.json'
    if path.exists():return read(path)
    passed,result=execute_fold(run,1,1)
    if passed:
        try:
            units,_=resolve_group(run,1,1);need(recover_unit(run,units['P02'],units) is not None,'First unit checkpoint readback failed')
        except Exception as ex:passed=False;result={'Status':'FAIL','Reason':str(ex)}
    gate={'Status':'PASS' if passed else 'BLOCKED','Unit_Slot':[1,1],'P02_First_Unit_Verified':passed,'Result':result,'May_Start_Remaining14':passed,'Other_Units_Started':False};put(path,gate);print('P02 FIRST-UNIT GATE:',gate['Status'],flush=True);return gate

def run_remaining(run):
    run=Path(run);guard_master(run);gate=read(run/'reports/First_Unit_Gate.json');need(gate['Status']=='PASS' and gate['P02_First_Unit_Verified'] is True,'First unit not verified; stop before other units')
    units,_=resolve_group(run,1,1);need(recover_unit(run,units['P02'],units) is not None,'First unit no longer matches; stop')
    for rep in [1,2,3]:
        for fold in [1,2,3,4,5]:
            if (rep,fold)==(1,1):continue
            execute_fold(run,rep,fold)
            put(run/'reports'/('PROGRESS_'+stamp()+'.json'),{'Status':'PROGRESS_NOT_FINAL_COVERAGE','Unit_Slot':[rep,fold],'Current_Run_Checkpointed_Distinct_Units':len({p.parent.name for p in (run/'checkpoints').glob('*/COMMIT_*.json')})})
    print('P02 execution ended. Run final15-unit readback; STOP before other procedures/scopes.',flush=True);return {'Status':'AWAITING_FINAL_COVERAGE'}







def prepare_fold(run,rep,fold,units,required):
    run=Path(run);dest=run/'folds'/('R'+str(rep)+'_F'+str(fold)+'_'+stamp());dest.mkdir()
    for d in ['code','private','reports','environment','method','families']:(dest/d).mkdir()
    for p in read(run/'code/P02_Input_Identities.json')['Worker_Sources']:shutil.copyfile(run/'code'/p['File'],dest/'code'/p['File'])
    put(dest/'code/Execution_Source_Hashes.json',{'Files':read(run/'code/P02_Input_Identities.json')['Worker_Sources']})
    shutil.copytree(run/'frozen_snapshot',dest/'frozen_snapshot')
    for p in (run/'method').iterdir():
        if p.is_file():shutil.copyfile(p,dest/'method'/p.name)
    ub={p:{k:v for k,v in u.items() if k not in ['UID','Rep','Fold','Proc','Parents','Held']} for p,u in units.items()}
    put(dest/'private/Unit_Bindings.json',ub);shutil.copyfile(run/'private/Accepted_Settings.json',dest/'private/Accepted_Settings.json')
    for name in ['Environment_Receipt.json','Actual_Environment.json']:shutil.copyfile(run/'environment'/name,dest/'environment'/name)
    shutil.copyfile(run/'reports/Fitting_Guard_SelfTest.json',dest/'reports/Fitting_Guard_SelfTest.json')
    put(dest/'Configuration.json',{'Run_ID':dest.name,'Parent_Completion_Run':str(run),'Repetition':rep,'Fold':fold,'Configuration':'EXPANDED','Scope':ORDER,'Study_Model_Fits':0})
    master_binding=read(run/'reports/Input_Binding.json');req=required+[master_binding['Freeze_Receipt'],master_binding['Frozen_Package']]
    req.extend(file_pin(p) for p in [dest/'private/Unit_Bindings.json',dest/'private/Accepted_Settings.json',dest/'reports/Fitting_Guard_SelfTest.json',dest/'environment/Environment_Receipt.json',dest/'environment/Actual_Environment.json',*list((dest/'method').iterdir())] if p.is_file())
    binding={'Status':'PASS','Freeze_Receipt':master_binding['Freeze_Receipt'],'Frozen_Package':master_binding['Frozen_Package'],'Accepted_Implementation_SHA256':master_binding['Accepted_Implementation_SHA256'],'Required_Pins':list({(p['Path'],p['SHA256']):p for p in req}.values()),'Frozen_Snapshot_Files':master_binding['Frozen_Snapshot_Files'],'Unit_IDs':[units[p]['UID'] for p in ORDER],'Issues':[]}
    put(dest/'reports/Input_Binding.json',binding)
    result=legacy.execute(dest,'SHARED');need(result and result['Status']=='PASS','Fold-specific shared membership/background validation failed: '+str(dest))
    _,members=validate_shared(file_pin(dest/'private/Shared_Receipt.json'),units);ctx=fold_context(run,units,members);put(dest/'private/Fold_Context.json',ctx)
    return dest,ctx

def checkpoint_roots(run):return [Path(run),*[Path(p) for p in read(Path(run)/'Configuration.json')['Recovery_Runs']]]
def checkpoints(run,uid):
    safe_uid(uid)
    for root in checkpoint_roots(run):
        parent=root/'checkpoints'/uid
        if parent.is_dir():
            for p in sorted(parent.glob('COMMIT_*.json')):yield root,p
def recover_unit(run,u,units,context=None):
    for root,p in checkpoints(run,u['UID']):
        try:
            cp=read(p);need(cp['Status']=='COMMITTED_VERIFIED_P02_EXPANDED_UNIT' and cp['Unit']==u['UID'] and cp['Frozen_Receipt_SHA256']==RECEIPT_SHA and cp['Origin_Run']==str(root),'Checkpoint status/unit/freeze/origin differs')
            need(cp['Model_SHA256']==u['Model']['Model_Recorded_SHA256'],'Checkpoint model differs')
            r,ctx=verify_completed(run,u,cp['Receipt'],units,context)
            need(cp['Context_SHA256']==digest(jb(ctx)),'Checkpoint does not match current registered fold/context')
            need(cp['Worker_Sources']==read(Path(run)/'code/P02_Input_Identities.json')['Worker_Sources'],'Checkpoint explanation worker differs')
            category='NEWLY_COMPLETED_THIS_RUN' if root.resolve()==Path(run).resolve() else 'REUSED_CHECKPOINT'
            return r,ctx,cp['Receipt'],category,str(p)
        except Exception as ex:event(run,'INVALID_CHECKPOINT_NOT_REUSED',str(p)+' : '+str(ex),u['UID'],u['Rep'],u['Fold'])
    return None
def commit_unit(run,u,pin,context):
    root=Path(run)/'checkpoints'/u['UID'];root.mkdir(parents=True,exist_ok=True);dest=root/('COMMIT_'+stamp()+'.json');temporary=root/('_pending_'+uuid.uuid4().hex+'.json')
    rec={'Status':'COMMITTED_VERIFIED_P02_EXPANDED_UNIT','Unit':u['UID'],'Repetition':u['Rep'],'Fold':u['Fold'],'Procedure':u['Proc'],'Frozen_Receipt_SHA256':RECEIPT_SHA,'Model_SHA256':u['Model']['Model_Recorded_SHA256'],'Context_SHA256':digest(jb(context)),'Receipt':pin,'Worker_Sources':read(Path(run)/'code/P02_Input_Identities.json')['Worker_Sources'],'Origin_Run':str(run),'Created_UTC':datetime.now(timezone.utc).isoformat(),'Only_Issued_After_Output_Readback':True}
    with temporary.open('xb') as f:f.write(json.dumps(rec,indent=2).encode());f.flush();os.fsync(f.fileno())
    need(not dest.exists(),'Checkpoint destination already exists');os.replace(temporary,dest);need(obj(file_pin(dest))==rec,'Checkpoint readback differs');return dest





def summarize_coverage_rows(rows):
    need(len(rows)==15 and len({r['Unit'] for r in rows})==15,'Coverage must contain15 distinct frozen P02 unit IDs exactly once');cats=['REUSED_CHECKPOINT','NEWLY_COMPLETED_THIS_RUN','FAILED','MISSING']
    for r in rows:need(r['Coverage_Category'] in cats and (r['Status']=='VERIFIED')==(r['Coverage_Category'] in cats[:2]),'Coverage status/category mismatch')
    counts={c:sum(r['Coverage_Category']==c for r in rows) for c in cats};n=sum(r['Status']=='VERIFIED' for r in rows);return n,counts,n==15 and counts['REUSED_CHECKPOINT']+counts['NEWLY_COMPLETED_THIS_RUN']==15

def coverage(run):
    run=Path(run);matrix=read(run/'private/Registered_Matrix.json');events=[];rows=[]
    if (run/'logs/Events.jsonl').exists():events=[json.loads(l) for l in (run/'logs/Events.jsonl').read_text().splitlines() if l.strip()]
    for rep in [1,2,3]:
        for fold in [1,2,3,4,5]:
            reg=[uid for uid,u in matrix.items() if u['Rep']==rep and u['Fold']==fold];need(len(reg)==1,'Registered P02 slot not unique');uid=reg[0]
            row={'Unit':uid,'Repetition':rep,'Fold':fold,'Status':'MISSING','Coverage_Category':'MISSING','Source_IBM_Heldout_N':'','External_HR_Primary_N':'','Background_IBM_Training_N':'','Signed_Constructs':'','Max_Reconstruction_Error':'','P01_Background_Comparison':'NOT VERIFIED','P01_Unit':'','Runtime_Seconds':'','Output_Path':'','Receipt_Path':'','Receipt_SHA256':'','Checkpoint_Path':'','Reason':''}
            try:
                guard_master(run);units,_=resolve_group(run,rep,fold);old=recover_unit(run,units['P02'],units);need(old is not None,'No verified matching P02 checkpoint');r,ctx,pin,category,cp=old;comparison=r['P01_Background_Comparison']
                row.update(Status='VERIFIED',Coverage_Category=category,Source_IBM_Heldout_N=r['Source_N'],External_HR_Primary_N=r['External_N'],Background_IBM_Training_N=r['Background_N'],Signed_Constructs=8,Max_Reconstruction_Error=r['Max_Reconstruction_Error'],P01_Background_Comparison=comparison['Status'],P01_Unit=comparison['P01_Unit'],Runtime_Seconds=r['Observed_Runtime_Seconds'],Output_Path=str(Path(pin['Path']).parent),Receipt_Path=pin['Path'],Receipt_SHA256=pin['SHA256'],Checkpoint_Path=cp)
            except Exception as ex:
                rel=[e for e in events if e.get('Unit')==uid and e['Kind']=='UNIT_FAILED' or e.get('Repetition')==rep and e.get('Fold')==fold and e['Kind']=='FOLD_BLOCKED_NO_SHARED_BACKGROUND'];row['Reason']=rel[-1]['Detail'] if rel else str(ex);row['Status']='FAILED' if rel else 'MISSING';row['Coverage_Category']=row['Status']
            rows.append(row)
    n,counts,complete=summarize_coverage_rows(rows);gate=read(run/'reports/First_Unit_Gate.json') if (run/'reports/First_Unit_Gate.json').exists() else {'Status':'NOT RUN'};complete=complete and gate['Status']=='PASS';report=run/'reports'/('COVERAGE_'+stamp());report.mkdir();table(report/'P02_Coverage_15_Distinct_Units.csv',rows)
    result={'Status':'COMPLETE_15_OF_15' if complete else 'INCOMPLETE','Batch_Complete':complete,'Distinct_Verified':n,'Distinct_Registered':15,'Coverage_Categories':counts,'P01_Background_Comparison_Counts':{k:sum(r['P01_Background_Comparison']==k for r in rows) for k in sorted({r['P01_Background_Comparison'] for r in rows})},'First_Unit_Gate':gate['Status'],'Failures_Or_Missing':[r for r in rows if r['Status']!='VERIFIED'],'Coverage_Table':file_pin(report/'P02_Coverage_15_Distinct_Units.csv'),'Frozen_Receipt_SHA256':RECEIPT_SHA,'Constructs':8,'Signed_Construct_Sums':True,'Strict_Outputs_Modified_Or_Recomputed':False,'Study_Model_Fits':0,'Reverse_Expanded':'NOT RUN','Full_Source':'NOT RUN','Stability_Interpretation':'NOT PERFORMED','Reliability_Tiers':'NOT ASSIGNED','Domain_Classifier':'NOT RUN','Stop_After_This_Batch':True}
    put(report/('Completion_Receipt.json' if complete else 'Incomplete_Receipt.json'),result);print('P02 DISTINCT COVERAGE:',n,'/15',counts,'\nP01 comparisons:',result['P01_Background_Comparison_Counts'],'\nREPORT:',report,'\nSTOP after P02 Expanded outer explanations.',flush=True);return rows,result,str(report)




