"""45-unit HR-to-IBM Expanded controller; exact256 LG04 and frozen methods retained."""
import csv,gzip,hashlib,io,json,math,os,shutil,subprocess,time,uuid
from pathlib import Path
from datetime import datetime,timezone
import runtime_support as legacy
from batch_common import *

METHODS={'P04':'LR_LINEAR_INDEPENDENT_V1','CB04':'CB_NATIVE_SOURCE_REFERENCE_ID_PLACEHOLDER_V1','LG04':'LGB_EXACT_EMPIRICAL_CONSTRUCT_SHAPLEY_V1'}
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
    for supplied in recovery_runs:
        p=Path(supplied);need(p.is_dir() and p.resolve().is_relative_to((root/'10_explanations').resolve()),'Recovery root is not an exact project explanation folder: '+str(p));recover.append(str(p))
    if auto_discover:
        candidates=sorted((root/'10_explanations').glob('S6_HR_IBM_EXPANDED_OUTER_*'),reverse=True);need(len(candidates)<=200,'More than200 matching folders; use explicit recovery roots')
        for p in candidates:
            try:
                cfg=read(p/'Configuration.json')
                if cfg.get('Scope')=='P04 CB04 LG04 HR_PRIMARY_TO_IBM EXPANDED OUTER ONLY' and cfg.get('Freeze_Receipt_SHA256')==RECEIPT_SHA and cfg.get('Expected_Total')==45:
                    if str(p) not in recover:recover.append(str(p))
                    discovery.append({'Path':str(p),'Status':'CANDIDATE_ONLY_REQUIRES_FULL_UNIT_VERIFICATION'})
            except Exception as ex:discovery.append({'Path':str(p),'Status':'NOT_ACCEPTED','Reason':str(ex)})
    run=root/'10_explanations'/('S6_HR_IBM_EXPANDED_OUTER_'+stamp());run.mkdir(parents=True,exist_ok=False)
    for d in ['code','private','reports','environment','method','frozen_snapshot','folds','checkpoints','logs']:(run/d).mkdir()
    for name,text in sources.items():(run/'code'/name).write_bytes(text.encode())
    put(run/'code/Execution_Source_Hashes.json',{'Files':[{'File':n,'SHA256':sha(run/'code'/n)} for n in sources]})
    put(run/'Configuration.json',{'Run_ID':run.name,'Freeze_Run':str(freeze_run),'Freeze_Receipt_SHA256':RECEIPT_SHA,'Recovery_Runs':recover,'Scope':'P04 CB04 LG04 HR_PRIMARY_TO_IBM EXPANDED OUTER ONLY','Expected_Total':45,'Source_Cohort':'HR_PRIMARY','Source_Eligible_N':279,'External_Cohort':'IBM','External_Eligible_N':1470,'Repetitions':[1,2,3],'Outer_Folds':[1,2,3,4,5],'First_Fold_Gate':'ALL_THREE_FIRST_FOLD_UNITS_MUST_VERIFY_BEFORE_REMAINING42','IBM_To_HR_Batch_Touched':False,'Study_Model_Training':0,'Requested_Expanded_Outer_Batch':'AUTHORIZED_ONLY','Full_Source':'NOT RUN','Reliability_Tiers':'NOT ASSIGNED','Domain_Classifier':'NOT RUN'})
    put(run/'reports/Recovery_Discovery.json',{'Scope':'Exact reverse-direction completion folder prefix/configuration only; IBM-to-HR runs are not scanned','Candidates':discovery})
    print('NEW HR PRIMARY -> IBM EXPANDED RUN:',run,flush=True);print('Resume after reset by rerunning these cells; only verified matching reverse-direction checkpoints can be reused.',flush=True);return run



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
        frozen=run/'frozen_snapshot/accepted_v6_snapshot';assessment=read(frozen/'Step6_PreFreeze_Assessment_v6.json');settings=read(frozen/'Step6_Accepted_Design_Settings_v6.json');pins=read(run/'code/Expanded_Input_Identities.json');tables={}
        for p in assessment['Registers']:
            need(sha(frozen/p['File'])==p['SHA256'],'Register identity mismatch');rows=list(csv.DictReader((frozen/p['File']).open(encoding='utf-8-sig',newline='')));need(len(rows)==p['Rows'],'Register count differs');tables[p['File']]=rows
        models=next(v for k,v in tables.items() if 'Explanation_Experiment' in k);explainers=next(v for k,v in tables.items() if 'Explainer_Configuration' in k);backgrounds=next(v for k,v in tables.items() if 'Background_Data' in k)
        selected=[m for m in models if m['Included_For_Explanations']=='TRUE' and m['Procedure_ID'] in ORDER and m['Fit_Scope']=='OUTER_SOURCE_REFIT' and m['Configuration']=='EXPANDED' and m['Source_Cohort']=='HR_PRIMARY' and m['External_Cohort']=='IBM'];need(len(selected)==45 and len({m['Fitting_Unit_ID'] for m in selected})==45,'Frozen scope is not45 distinct HR-to-IBM Expanded outer units');need({m['Fitting_Unit_ID'] for m in selected}==set(pins['Units']),'Exact predecessor identity coverage differs')
        matrix={}
        for m in selected:
            uid=m['Fitting_Unit_ID'];safe_uid(uid);proc=m['Procedure_ID'];rep=int(m['Repetition']);fold=int(m['Outer_Fold']);need(rep in [1,2,3] and fold in [1,2,3,4,5],'Out-of-scope fold')
            es=[e for e in explainers if e['Explainer_Config_ID']==m['Explainer_Config_ID']];bs=[b for b in backgrounds if b['Background_ID']==m['Background_ID']];need(len(es)==len(bs)==1,'Missing/duplicate method or background');e,b=es[0],bs[0]
            need(e['Method_ID']==METHODS[proc] and e['Container_SHA256']==m['Model_Recorded_SHA256'] and e['Container_Path']==m['Model_Path'],'Model/method binding differs')
            need(e['Output_Scale']==m['Primary_Output_Scale']=='RAW_POSITIVE_ATTRITION_CLASS_MARGIN' and e['Positive_Class']==m['Positive_Class']=='1','Positive class/scale differs')
            need(float(e['SHAP_ATOL'])==float(e['SHAP_RTOL'])==1e-6 and m['Source_Eligible_N']=='279' and m['External_Eligible_N']=='1470','Frozen tolerances/cohort counts differ')
            need(json.loads(b['SeedSequence_JSON'])==[61203,2,1,rep,fold] and b['External_Employees_Allowed']=='FALSE' and b['Use_Same_BG_For_Source_And_External']=='TRUE','HR training-background rule mismatch; IBM backgrounds prohibited')
            resultpin=json.loads(m['Phase0_Interface_Check_JSON']);requestpin={'Path':str(Path(resultpin['Path']).with_name('Request.json')),'SHA256':pins['Units'][uid]['Request_Pin']['SHA256']}
            matched={}
            for strictproc,ref in pins['Units'][uid]['Matched_Strict'].items():
                found=[v for v in models if v['Model_Record_ID']==ref['Model_Record_ID']];need(len(found)==1,'Matched Strict record absent/duplicated');v=found[0]
                need(v['Procedure_ID']==strictproc and v['Configuration']=='STRICT' and v['Fit_Scope']=='OUTER_SOURCE_REFIT' and v['Source_Cohort']=='HR_PRIMARY' and v['External_Cohort']=='IBM' and v['Repetition']==m['Repetition'] and v['Outer_Fold']==m['Outer_Fold'],'Wrong matched Strict scope')
                matched[strictproc]={'Model':v,'Request_Pin':ref['Request_Pin'],'Receipt_Pin':ref['Receipt_Pin']}
            need(set(matched)=={'P03','CB03'},'Both Strict references required')
            matrix[uid]={'UID':uid,'Proc':proc,'Rep':rep,'Fold':fold,'Model':m,'Explainer':e,'Background':b,'Phase0_Result_Pin':resultpin,'Original_Request_Pin':requestpin,'Matched_Strict':matched}
        for rep in [1,2,3]:
            for fold in [1,2,3,4,5]:need({u['Proc'] for u in matrix.values() if u['Rep']==rep and u['Fold']==fold}==set(ORDER),'Incomplete registered trio')
        prior=obj(pins['Strict_Completion_Receipt']);need(prior['Batch_Complete'] is True and prior['Distinct_Verified']==30 and prior['Coverage_Table']['SHA256']==pins['Strict_Coverage_Table']['SHA256'],'Strict completion/coverage reference mismatch');checked(pins['Strict_Coverage_Table']);required.extend([pins['Strict_Completion_Receipt'],pins['Strict_Coverage_Table']])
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
    if result['Status']=='PASS':put(run/'reports/Completion_Binding.json',{'Status':'PASS','Matrix':file_pin(run/'private/Registered_Matrix.json'),'Configuration':file_pin(run/'Configuration.json'),'Registered_Units':45})
    print('FROZEN HR->IBM EXPANDED45-UNIT BINDING:',result['Status'],result.get('Issues',[]),flush=True);return result



def setup_environment(run):
    guard_master(run);result=legacy.environment(run)
    if result['Status']=='PASS':legacy.execute(run,'GUARD_SELF_TEST')
    return result

def matrix_group(run,rep,fold):
    allu=read(Path(run)/'private/Registered_Matrix.json');return {u['Proc']:dict(u,UID=uid) for uid,u in allu.items() if u['Rep']==rep and u['Fold']==fold}

def resolve_group(run,rep,fold):
    """Before ANY background is shared, validate all three exact source memberships."""
    units=matrix_group(run,rep,fold);need(set(units)==set(ORDER),'Registered trio missing');common=None;pins=[]
    for proc in ORDER:
        u=units[proc];m=u['Model'];r=obj(u['Phase0_Result_Pin']);need(r['Status']=='PASS','Phase0 availability result not PASS: '+u['UID']);q=selected_request(obj(u['Original_Request_Pin']))
        need(q['Unit_ID']==u['UID'] and q['Procedure_ID']==proc and int(q['Repetition'])==rep and int(q['Fold'])==fold and q['Configuration']=='EXPANDED' and q['Fit_Scope']=='OUTER_SOURCE_REFIT' and q['Source_Domain']=='HR' and q['External_Domain']=='IBM' and q['Source_Target']=='HR_PRIMARY' and q['External_Target']=='IBM','Request/scope mismatch: '+u['UID'])
        need(q['Component']['Model']['Path']==m['Model_Path'] and q['Component']['Model']['SHA256']==m['Model_Recorded_SHA256'],'Saved model differs: '+u['UID'])
        for p in [u['Phase0_Result_Pin'],u['Original_Request_Pin'],*refs(q)]:checked(p);pins.append(p)
        expected_profile=read(Path(run)/'method/Accepted_Environment.json');recorded_profile=r['Environment']
        need(recorded_profile['Python']==expected_profile['Python'],'Serialized-unit Python profile differs: '+u['UID'])
        for name,details in recorded_profile['Packages'].items():need(details['Version']==expected_profile['Packages'][name]['Version'],'Serialized-unit dependency differs: '+u['UID']+'/'+name)
        parent,held=memberships(q);need(len(parent)+len(held)==279,'HR Primary membership total differs')
        meta=obj(q['Component']['Metadata']);meta=meta.get('Meta',meta);expected=meta['Parent_IDs'] if q['Kind']=='LR' else meta['Source_IDs'];need(expected==parent,'Fitted metadata/source-membership order differs: '+u['UID'])
        if common is None:common=(set(parent),set(held))
        need(set(parent)==common[0] and set(held)==common[1],'FOLD_MEMBERSHIP_MISMATCH: P04 CB04 LG04 do not have identical source-training AND held-out sets; no background shared; repetition '+str(rep)+' fold '+str(fold))
        for ref in u['Matched_Strict'].values():
            strictq=selected_request(obj(ref['Request_Pin']));strictr=obj(ref['Receipt_Pin'])
            for pin in [ref['Request_Pin'],ref['Receipt_Pin'],strictq['Memberships'],strictq['Component']['Metadata'],strictr['Shared_Receipt']]:checked(pin);pins.append(pin)
            sr=obj(strictr['Shared_Receipt'])
            for pin in [sr['Memberships'],sr['Background_ID_File']]:checked(pin);pins.append(pin)
        u.update(Selected_Request=q,Phase0_Result=r,Parents=parent,Held=held)
    return units,list({(p['Path'],p['SHA256']):p for p in pins}.values())

def validate_shared(sharedpin,units):
    sr=obj(sharedpin);need(sr['Status']=='PASS','Saved shared receipt not PASS');members=obj(sr['Memberships']);checked(sr['Background_ID_File']);p0=units['P04'];bg=members['Background'];ext=members['External_Eligible']
    need(len(ext)==len(set(ext))==1470 and len(bg)==len(set(bg))==min(100,len(p0['Parents'])),'Shared external/background counts differ')
    need(members['Background_SeedSequence']==[61203,2,1,p0['Rep'],p0['Fold']],'Shared background uses another fold seed')
    need(set(bg)<=set(p0['Parents']) and not set(bg)&(set(p0['Held'])|set(ext)),'Shared background is not current source-training only')
    need(sr['Background_ID_Order_SHA256']==digest(jb(bg)),'Shared background ID hash mismatch')
    # The eligible employee list is independently bound to the exact saved LR
    # evaluation file, not copied from fold1 or inferred from row positions.
    raw=checked(p0['Selected_Request']['External_Eligible']);rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))));need([r['External_Row_ID'] for r in rows]==ext,'Eligible external ID order differs from exact saved evidence')
    for proc,u in units.items():
        own=members['Per_Unit'][proc];need(own['Source_Training']==u['Parents'] and own['Source_Held_Out']==u['Held'],'Saved shared receipt belongs to different fitted membership: '+u['UID'])
    from strict_backgrounds import compare_strict_backgrounds
    saved=obj(sr['Strict_Background_Comparisons']);current=compare_strict_backgrounds(p0['Matched_Strict'],p0['Parents'],p0['Held'],bg)
    need(jb(saved)==jb(current) and not any(v['Status']=='DIFFERENT_WITH_IDENTICAL_MEMBERSHIPS' for v in current.values()),'Matched Strict background evidence differs')
    return sr,members

def fold_context(run,units,members):
    expected_sources=read(Path(run)/'code/Expanded_Input_Identities.json')['Worker_Sources'];p0=units['P04']
    return {'Frozen_Receipt_SHA256':RECEIPT_SHA,'Rep':p0['Rep'],'Fold':p0['Fold'],'Direction':'HR_PRIMARY_TO_IBM','Configuration':'EXPANDED','Verified_Worker_Sources':expected_sources,'Controller_Code_SHA256':sha(Path(run)/'code/expanded_controller.py'),'Accepted_Environment_Profile_SHA256':sha(Path(run)/'method/Accepted_Environment.json'),'Accepted_Method_Code_SHA256':sha(Path(run)/'method/accepted_method.py'),'Training_Set_SHA256':digest(jb(sorted(p0['Parents']))),'Heldout_Set_SHA256':digest(jb(sorted(p0['Held']))),'Background_ID_Order_SHA256':digest(jb(members['Background'])),'External_ID_Order_SHA256':digest(jb(members['External_Eligible'])),'SeedSequence':[61203,2,1,p0['Rep'],p0['Fold']],'Units':{p:{'UID':u['UID'],'Selected_Request_SHA256':digest(jb(u['Selected_Request'])),'Original_Request_SHA256':u['Original_Request_Pin']['SHA256'],'Model_SHA256':u['Model']['Model_Recorded_SHA256'],'Heldout_Order_SHA256':digest(jb(u['Held'])),'Method_ID':u['Explainer']['Method_ID'],'Matched_Strict_Receipts':{k:v['Receipt_Pin']['SHA256'] for k,v in u['Matched_Strict'].items()}} for p,u in units.items()}}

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
    manifest=read(workroot/'code/Execution_Source_Hashes.json');expected_sources=read(Path(run)/'code/Expanded_Input_Identities.json')['Worker_Sources']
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
    need(r['Source_N']==len(u['Held']) and r['External_N']==1470 and r['Background_N']==len(members['Background']) and r['Background_ID_Order_SHA256']==context['Background_ID_Order_SHA256'],'Unit employee/background coverage differs')
    constructs=json.loads(u['Model']['Constructs_JSON']);baselines=[]
    for pop,ids in [('SOURCE_HELD_OUT',u['Held']),('EXTERNAL_IBM',members['External_Eligible'])]:
        rows=list(csv.DictReader((folder/(pop+'_Construct_Attributions.csv')).open(encoding='utf-8-sig',newline='')));need([v['Row_ID'] for v in rows]==ids and len(set(ids))==len(ids),'Saved explanation employee alignment/count differs')
        for v in rows:
            need(v['Model_SHA256']==u['Model']['Model_Recorded_SHA256'] and v['Background_ID_Order_SHA256']==context['Background_ID_Order_SHA256'] and v['Population']==pop,'Attribution row provenance differs')
            values=[float(v[c]) for c in constructs];base=float(v['Baseline_Raw_Margin']);raw=float(v['Native_Raw_Margin']);need(all(math.isfinite(a) for a in [*values,base,raw]),'Nonfinite saved explanation')
            need(abs(base+sum(values)-raw)<=1e-6+1e-6*abs(raw),'Saved raw-margin reconstruction fails frozen tolerance');baselines.append(base)
    need(all(abs(b-baselines[0])<=1e-6+1e-6*abs(baselines[0]) for b in baselines),'Source/external baselines differ with same background')
    method=read(folder/'Method_Checks.json');pred=read(folder/'Prediction_Checks.json');need(len(method)==len(pred)==2,'Missing population check results');_all_status_pass(method);_all_status_pass(pred)
    if u['Proc']=='CB04':need(all('Placeholder_Attribution_Invariance' in v and 'Placeholder_Baseline_Invariance' in v for v in method),'Actual-state placeholder invariance evidence missing')
    need(r['Signed_Construct_Count']==8,'Eight signed constructs not verified');need(r['Matched_Strict_Backgrounds']==obj(sr['Strict_Background_Comparisons']),'Unit/Strict reference comparison differs')
    if u['Proc']=='P04':
        need(r['All_Encoded_Predictors_Mapped_Exactly_Once'] is True,'LR encoded grouping not verified');groups=read(folder/'Encoded_Construct_Groups.json');emap=list(csv.DictReader((folder/'Encoded_Predictor_Construct_Map.csv').open(encoding='utf-8-sig',newline='')));indices=[int(e['Encoded_Index']) for e in emap]
        need(len(groups)==8 and len(indices)==len(set(indices)) and sorted(indices)==list(range(len(indices))),'Invalid encoded grouping coverage')
        for e in emap:need(e['Registered_Construct'] in groups and int(e['Encoded_Index']) in groups[e['Registered_Construct']],'Encoded predictor grouping differs')
    if u['Proc']=='LG04':
        runtime=read(folder/'Runtime_Records.json');primary=[v for v in runtime if v['Role']=='PRIMARY_EXPLANATION'];need(len(primary)==2,'Missing exact runtime records')
        for v in primary:
            exact=v['Exact_Statistics'];n=r['Source_N'] if v['Population']=='SOURCE_HELD_OUT' else 1470
            need(exact['Coalitions_Per_Row']==256 and exact['Constructs']==8 and exact['Approximation'] is False and exact['Background_Rows']==r['Background_N'] and exact['Explained_Rows']==n and exact['Model_Prediction_Rows']==n*r['Background_N']*256 and exact['Coalition_Weights_Changed'] is False and exact['Background_Changed'] is False,'Exact LG04 coalition/row/background contract differs')
            need(all(k['Coalitions_Per_Row']==256 and k['Approximation'] is False and k['Explained_Rows']<=32 for k in exact['Chunks']),'A LightGBM chunk violates frozen exact method')
    return r,context

def execute_fold(run,rep,fold):
    run=Path(run);results={}
    try:
        guard_master(run);units,required=resolve_group(run,rep,fold);dest,context=prepare_fold(run,rep,fold,units,required)
    except Exception as ex:
        event(run,'FOLD_BLOCKED_NO_SHARED_BACKGROUND',ex,rep=rep,fold=fold);print('FOLD BLOCKED',rep,fold,ex,flush=True);return False,{'Shared':'FAIL','Reason':str(ex)}
    print('HR fold',rep,fold,': all three memberships match; current HR training background verified.',flush=True)
    for proc in ORDER:
        u=units[proc];old=recover_unit(run,u,units,context)
        if old:
            results[proc]={'Status':'VERIFIED','Origin':old[3],'Receipt':old[2]};print('REUSE',u['UID'],old[3],flush=True);continue
        if (dest/'reports/Batch_Stop.json').exists():
            reason=read(dest/'reports/Batch_Stop.json');event(run,'UNIT_NOT_RUN_FOLD_STOP',reason,u['UID'],rep,fold);results[proc]={'Status':'NOT RUN','Reason':reason};continue
        try:
            guard_master(run);integrity(dest);py=read(run/'environment/Environment_Receipt.json')['Python'];bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')"
            legacy.command([py,'-I','-c',bootstrap,dest/'code',dest/'code/batch_worker.py','--run',dest,'--stage',proc],dest/'reports'/(proc+'_Worker.log'))
            pin=file_pin(dest/'families'/proc/'Verification_Receipt.json');r,_=verify_completed(run,u,pin,units,context);cp=commit_unit(run,u,pin,context)
            results[proc]={'Status':'VERIFIED','Origin':'NEWLY_COMPLETED_THIS_RUN','Receipt':pin,'Checkpoint':str(cp)};event(run,'UNIT_NEWLY_VERIFIED',cp,u['UID'],rep,fold);print('VERIFIED NEW',u['UID'],flush=True)
        except Exception as ex:
            results[proc]={'Status':'FAIL','Reason':str(ex),'Diagnostic_Folder':str(dest/'families'/proc)};event(run,'UNIT_FAILED',ex,u['UID'],rep,fold);print('UNIT FAILED',u['UID'],ex,flush=True)
    return len(results)==3 and all(v['Status']=='VERIFIED' for v in results.values()),results

def first_fold_gate(run):
    run=Path(run);guard_master(run);need(read(run/'environment/Environment_Receipt.json')['Status']=='PASS' and read(run/'reports/Fitting_Guard_SelfTest.json')['Status']=='PASS','Environment/guard prerequisite not PASS')
    gatefile=run/'reports/First_Fold_Gate.json'
    if gatefile.exists():return read(gatefile) # Immutable: retry a failed gate in a new successor, not in place.
    passed,results=execute_fold(run,1,1)
    if passed:
        # Independently re-read all three committed receipts before opening the gate.
        try:
            units,_=resolve_group(run,1,1)
            for proc,u in units.items():need(recover_unit(run,u,units) is not None,'First-fold output did not survive checkpoint readback')
        except Exception as ex:
            passed=False;results['Independent_Readback']={'Status':'FAIL','Reason':str(ex)};event(run,'FIRST_FOLD_GATE_READBACK_FAILED',ex,rep=1,fold=1)
    gate={'Status':'PASS' if passed else 'BLOCKED','First_Fold':[1,1],'All_Three_Units_Verified':passed,'Results':results,'May_Start_Fold2_Or_Other_Folds':passed,'No_Other_Folds_Started_By_This_Function':True,'Failure_Diagnostics_Preserved':True,'Retry_Policy':'Start a new versioned successor if this gate failed; verified matching checkpoints may be reused'}
    gate['LG04_Runtime_Report']=report_lg04_first_runtime(run,results);put(gatefile,gate);print('THREE-FAMILY FIRST-FOLD HARD GATE:',gate['Status'],flush=True)
    if not passed:print('STOP: do not start fold2 or any remaining fold. Diagnostic evidence is preserved.',flush=True)
    return gate

def run_remaining(run):
    run=Path(run);guard_master(run);gate=read(run/'reports/First_Fold_Gate.json');need(gate['Status']=='PASS' and gate['All_Three_Units_Verified'] is True,'First-fold hard gate did not pass; no other fold may execute')
    units,_=resolve_group(run,1,1)
    for proc,u in units.items():need(recover_unit(run,u,units) is not None,'First-fold verification no longer matches; stop before fold2')
    for rep in [1,2,3]:
        for fold in [1,2,3,4,5]:
            if (rep,fold)==(1,1):continue
            execute_fold(run,rep,fold)
            put(run/'reports'/('PROGRESS_'+stamp()+'.json'),{'Status':'PROGRESS_ONLY_NOT_FINAL_COVERAGE','Fold_Just_Attempted':[rep,fold],'Current_Run_Checkpointed_Distinct_Units':len({p.parent.name for p in (run/'checkpoints').glob('*/COMMIT_*.json')}),'Final_45_Unit_Readback':'PENDING'})
    print('Execution loop finished. Run final45-unit coverage readback. STOP before any other scope.',flush=True)
    return {'Status':'EXECUTION_FINISHED_AWAITING_FINAL_COVERAGE','Registered_Units':45}







def prepare_fold(run,rep,fold,units,required):
    run=Path(run);dest=run/'folds'/('R'+str(rep)+'_F'+str(fold)+'_'+stamp());dest.mkdir()
    for d in ['code','private','reports','environment','method','families']:(dest/d).mkdir()
    for p in read(run/'code/Expanded_Input_Identities.json')['Worker_Sources']:shutil.copyfile(run/'code'/p['File'],dest/'code'/p['File'])
    put(dest/'code/Execution_Source_Hashes.json',{'Files':read(run/'code/Expanded_Input_Identities.json')['Worker_Sources']})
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
            cp=read(p);need(cp['Status']=='COMMITTED_VERIFIED_HR_IBM_EXPANDED_UNIT' and cp['Unit']==u['UID'] and cp['Frozen_Receipt_SHA256']==RECEIPT_SHA and cp['Origin_Run']==str(root),'Checkpoint status/unit/freeze/origin differs')
            need(cp['Model_SHA256']==u['Model']['Model_Recorded_SHA256'],'Checkpoint model differs')
            r,ctx=verify_completed(run,u,cp['Receipt'],units,context)
            need(cp['Context_SHA256']==digest(jb(ctx)),'Checkpoint does not match current registered fold/context')
            need(cp['Worker_Sources']==read(Path(run)/'code/Expanded_Input_Identities.json')['Worker_Sources'],'Checkpoint explanation worker differs')
            category='NEWLY_COMPLETED_THIS_RUN' if root.resolve()==Path(run).resolve() else 'REUSED_CHECKPOINT'
            return r,ctx,cp['Receipt'],category,str(p)
        except Exception as ex:event(run,'INVALID_CHECKPOINT_NOT_REUSED',str(p)+' : '+str(ex),u['UID'],u['Rep'],u['Fold'])
    return None
def commit_unit(run,u,pin,context):
    root=Path(run)/'checkpoints'/u['UID'];root.mkdir(parents=True,exist_ok=True);dest=root/('COMMIT_'+stamp()+'.json');temporary=root/('_pending_'+uuid.uuid4().hex+'.json')
    rec={'Status':'COMMITTED_VERIFIED_HR_IBM_EXPANDED_UNIT','Unit':u['UID'],'Repetition':u['Rep'],'Fold':u['Fold'],'Procedure':u['Proc'],'Frozen_Receipt_SHA256':RECEIPT_SHA,'Model_SHA256':u['Model']['Model_Recorded_SHA256'],'Context_SHA256':digest(jb(context)),'Receipt':pin,'Worker_Sources':read(Path(run)/'code/Expanded_Input_Identities.json')['Worker_Sources'],'Origin_Run':str(run),'Created_UTC':datetime.now(timezone.utc).isoformat(),'Only_Issued_After_Output_Readback':True}
    with temporary.open('xb') as f:f.write(json.dumps(rec,indent=2).encode());f.flush();os.fsync(f.fileno())
    need(not dest.exists(),'Checkpoint destination already exists');os.replace(temporary,dest);need(obj(file_pin(dest))==rec,'Checkpoint readback differs');return dest





def summarize_coverage_rows(rows):
    need(len(rows)==45 and len({r['Unit'] for r in rows})==45,'Coverage requires45 distinct registered IDs exactly once');cats=['REUSED_CHECKPOINT','NEWLY_COMPLETED_THIS_RUN','FAILED','MISSING']
    for r in rows:need(r['Coverage_Category'] in cats and (r['Status']=='VERIFIED')==(r['Coverage_Category'] in cats[:2]),'Coverage status/category mismatch')
    counts={c:sum(r['Coverage_Category']==c for r in rows) for c in cats};per={}
    for proc in ORDER:
        owned=[r for r in rows if r['Procedure']==proc];need(len(owned)==15,'Each family requires15 distinct registered IDs');per[proc]={'REGISTERED':15,'VERIFIED':sum(r['Status']=='VERIFIED' for r in owned),**{k:sum(r['Coverage_Category']==k for r in owned) for k in cats}}
    n=sum(r['Status']=='VERIFIED' for r in rows);return n,counts,per,n==45 and all(p['VERIFIED']==15 for p in per.values())

def coverage(run):
    run=Path(run);matrix=read(run/'private/Registered_Matrix.json');rows=[];events=[]
    if (run/'logs/Events.jsonl').exists():events=[json.loads(l) for l in (run/'logs/Events.jsonl').read_text().splitlines() if l.strip()]
    for rep in [1,2,3]:
        for fold in [1,2,3,4,5]:
            failure='';units={}
            try:guard_master(run);units,_=resolve_group(run,rep,fold)
            except Exception as ex:failure=str(ex)
            for proc in ORDER:
                uidlist=[uid for uid,u in matrix.items() if u['Proc']==proc and u['Rep']==rep and u['Fold']==fold];need(len(uidlist)==1,'Registered slot ambiguous');uid=uidlist[0]
                row={'Unit':uid,'Procedure':proc,'Repetition':rep,'Fold':fold,'Status':'MISSING','Coverage_Category':'MISSING','Source_HR_Heldout_N':'','External_IBM_N':'','Background_HR_Training_N':'','Signed_Constructs':'','Max_Reconstruction_Error':'','Prediction_Check':'NOT VERIFIED','Family_Method_Check':'NOT VERIFIED','State_Preservation':'NOT VERIFIED','P03_Background_Comparison':'NOT VERIFIED','CB03_Background_Comparison':'NOT VERIFIED','Runtime_Seconds':'','Output_Path':'','Receipt_Path':'','Receipt_SHA256':'','Checkpoint_Path':'','Reason':failure}
                try:
                    need(not failure,failure);old=recover_unit(run,units[proc],units);need(old is not None,'No verified matching checkpoint');r,ctx,pin,category,cp=old;comparison=r['Matched_Strict_Backgrounds']
                    row.update(Status='VERIFIED',Coverage_Category=category,Source_HR_Heldout_N=r['Source_N'],External_IBM_N=r['External_N'],Background_HR_Training_N=r['Background_N'],Signed_Constructs=8,Max_Reconstruction_Error=r['Max_Reconstruction_Error'],Prediction_Check=r['Prediction_Check'],Family_Method_Check=r['Family_Method_Check'],State_Preservation=r['State_Preservation'],P03_Background_Comparison=comparison['P03']['Status'],CB03_Background_Comparison=comparison['CB03']['Status'],Runtime_Seconds=r['Observed_Runtime_Seconds'],Output_Path=str(Path(pin['Path']).parent),Receipt_Path=pin['Path'],Receipt_SHA256=pin['SHA256'],Checkpoint_Path=cp,Reason='')
                except Exception as ex:
                    rel=[e for e in events if (e.get('Unit')==uid and e['Kind'] in ['UNIT_FAILED','UNIT_NOT_RUN_FOLD_STOP']) or (e.get('Repetition')==rep and e.get('Fold')==fold and e['Kind']=='FOLD_BLOCKED_NO_SHARED_BACKGROUND')];row['Reason']=failure or (rel[-1]['Detail'] if rel else str(ex));row['Status']='FAILED' if failure or rel else 'MISSING';row['Coverage_Category']=row['Status']
                rows.append(row)
    n,counts,per,complete=summarize_coverage_rows(rows);gate=read(run/'reports/First_Fold_Gate.json') if (run/'reports/First_Fold_Gate.json').exists() else {'Status':'NOT RUN'};complete=complete and gate['Status']=='PASS'
    report=run/'reports'/('COVERAGE_'+stamp());report.mkdir();path=report/'Coverage_45_Distinct_Expanded_Units.csv';table(path,rows);table(report/'Per_Family_Coverage.csv',[{'Procedure':p,**v} for p,v in per.items()])
    result={'Run_ID':read(run/'Configuration.json')['Run_ID'],'Run_Folder':str(run),'Exact_Report_Folder':str(report),'Status':'COMPLETE_45_OF_45' if complete else 'INCOMPLETE','Batch_Complete':complete,'Distinct_Verified':n,'Distinct_Registered':45,'Per_Procedure':per,'Coverage_Categories':counts,'First_Fold_Gate':gate['Status'],'Coverage_CSV':file_pin(path),'Coverage_CSV_SHA256':sha(path),'Coverage_CSV_Exact_Path':str(path),'Failures_Or_Missing':[r for r in rows if r['Status']!='VERIFIED'],'LG04_First_Unit_Runtime_Report':gate.get('LG04_Runtime_Report'),'Frozen_Receipt_SHA256':RECEIPT_SHA,'Previously_Verified_Outer_Units_Modified_Or_Recomputed':False,'Study_Model_Fits':0,'Full_Source':'NOT RUN','Compensation_Runs':'NOT RUN','Stability_Interpretation':'NOT PERFORMED','Reliability_Tiers':'NOT ASSIGNED','Local_Case_Selection':'NOT RUN','Domain_Classifier':'NOT RUN','Stop_After_This_Batch':True}
    receiptpath=report/('Completion_Receipt.json' if complete else 'Incomplete_Receipt.json');put(receiptpath,result)
    print('EXPANDED HR->IBM COVERAGE:',n,'/45; per procedure:',per,flush=True)
    print('SUCCESSFUL RUN FOLDER:' if complete else 'INCOMPLETE RUN FOLDER:',run,'\nCOVERAGE REPORT FOLDER:',report,'\nCOVERAGE CSV SHA256:',sha(path),'\nRECEIPT:',receiptpath,'\nSTOP after this batch.',flush=True);return rows,result,str(report)





def report_lg04_first_runtime(run,results):
    run=Path(run);item=results.get('LG04',{})
    if item.get('Status')!='VERIFIED':
        result={'Status':'NOT MEASURED','Reason':'First LG04 unit did not verify; no remaining-unit runtime estimate issued'}
    else:
        r=obj(item['Receipt']);folder=Path(item['Receipt']['Path']).parent;records=read(folder/'Runtime_Records.json');primary=[v for v in records if v['Role']=='PRIMARY_EXPLANATION'];seconds=sum(float(v['Seconds']) for v in primary);total=float(r['Observed_Runtime_Seconds'])
        result={'Status':'MEASURED','First_Unit':r['Unit'],'Verified_Receipt':item['Receipt'],'Origin':item.get('Origin'),'Measured_Total_Unit_Seconds':total,'Measured_Primary_Explanation_Seconds':seconds,'Source_Heldout_N':r['Source_N'],'External_IBM_N':1470,'Background_N':r['Background_N'],'Constructs':8,'Coalitions_Per_Row':256,'Remaining14_Estimated_Total_Seconds':14*total,'Remaining14_Estimated_Primary_Explanation_Seconds':14*seconds,'Estimate_Label':'ROUGH EXTRAPOLATION ONLY; not a measured remaining-batch runtime or upper bound','Assumptions':'Same hardware/threads, background100,1470 external employees and55/56 HR heldout; similar saved-tree depth/iteration counts; repeated verification overhead comparable. Fold models may vary substantially.','Unmeasured_Costs':'Environment installation, Drive throughput variability, interruptions, model-size/depth differences and resumed-checkpoint readback; unit elapsed time contains load/verification/output IO, not only Shapley calculation','Approximation_Used':False}
        print('LG04 MEASURED first-unit total:',round(total,3),'seconds; primary exact explanations:',round(seconds,3),'seconds.',flush=True)
        print('LG04 ROUGH remaining14 estimate:',round(14*total/60,2),'minutes. Same-size/hardware/model-complexity assumption; may vary; not an upper bound.',flush=True)
    path=run/'reports'/('LG04_First_Unit_Runtime_'+stamp()+'.json');put(path,result);return file_pin(path)

