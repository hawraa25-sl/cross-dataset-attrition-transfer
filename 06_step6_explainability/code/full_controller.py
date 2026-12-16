"""Final13 full-source explanation controller. Prior135 are read back only."""
import csv,gzip,hashlib,io,json,math,os,shutil,subprocess,time,uuid
from pathlib import Path
from datetime import datetime,timezone
import runtime_support as runtime
from batch_common import *
METHODS={'LR':'LR_LINEAR_INDEPENDENT_V1','CB':'CB_NATIVE_SOURCE_REFERENCE_ID_PLACEHOLDER_V1','LG':'LGB_EXACT_EMPIRICAL_CONSTRUCT_SHAPLEY_V1'}
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
def table(path,rows):
    with Path(path).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def event(run,kind,uid,detail):
    with (run/'logs/Events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'UTC':datetime.now(timezone.utc).isoformat(),'Kind':kind,'Unit':uid,'Detail':str(detail)})+'\n');f.flush();os.fsync(f.fileno())
def start(root,freeze,recovery,sources,p02_receipt=None):
    root=Path(root);need(root.is_dir(),'Mount Drive: project unavailable');recover=[]
    for supplied in recovery:
        p=Path(supplied);need(p.is_dir() and p.resolve().is_relative_to((root/'10_explanations').resolve()),'Invalid explicit full-source recovery root');recover.append(str(p))
    candidates=sorted((root/'10_explanations').glob('S6_FINAL_FULL_SOURCE_*'),reverse=True);need(len(candidates)<=200,'More than200 full-source run roots; narrow old runs before auto-discovery')
    for p in candidates:
        try:
            cfg=read(p/'Configuration.json')
            if cfg.get('Scope')=='FINAL13_FULL_SOURCE_ONLY' and cfg.get('Freeze_Receipt_SHA256')==RECEIPT_SHA and str(p) not in recover:recover.append(str(p))
        except Exception:pass
    run=root/'10_explanations'/('S6_FINAL_FULL_SOURCE_'+stamp());run.mkdir(parents=True,exist_ok=False)
    for d in ['code','private','reports','environment','method','frozen_snapshot','units','checkpoints','logs']:(run/d).mkdir()
    for n,s in sources.items():(run/'code'/n).write_bytes(s.encode())
    put(run/'code/Execution_Source_Hashes.json',{'Files':[{'File':n,'SHA256':sha(run/'code'/n)} for n in sources]})
    put(run/'Configuration.json',{'Run_ID':run.name,'Project_Root':str(root),'Freeze_Run':str(freeze),'Freeze_Receipt_SHA256':RECEIPT_SHA,'Scope':'FINAL13_FULL_SOURCE_ONLY','Recovery_Runs':recover,'P02_Completion_Receipt':str(p02_receipt) if p02_receipt else None,'Base_Procedures':BASE,'Variant_Procedures':VARIANTS,'Expected_Full_Source':13,'Expected_Prior_Outer':135,'No_Study_Training':True,'Step6_Overall':'OPEN'})
    print('NEW FINAL FULL-SOURCE RUN:',run,flush=True);return run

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
        frozen=run/'frozen_snapshot/accepted_v6_snapshot';assessment=read(frozen/'Step6_PreFreeze_Assessment_v6.json');settings=read(frozen/'Step6_Accepted_Design_Settings_v6.json');pins=read(run/'code/Full_Source_Input_Identities.json');tables={}
        for p in assessment['Registers']:
            need(sha(frozen/p['File'])==p['SHA256'],'Register identity mismatch');rows=list(csv.DictReader((frozen/p['File']).open(encoding='utf-8-sig',newline='')));need(len(rows)==p['Rows'],'Register count differs');tables[p['File']]=rows
        models=next(v for k,v in tables.items() if 'Explanation_Experiment' in k);explainers=next(v for k,v in tables.items() if 'Explainer_Configuration' in k);backgrounds=next(v for k,v in tables.items() if 'Background_Data' in k)
        selected=[m for m in models if m['Included_For_Explanations']=='TRUE' and m['Fit_Scope']=='FULL_SOURCE']
        need(len(selected)==13 and {m['Procedure_ID'] for m in selected}==set(ORDER) and len({m['Fitting_Unit_ID'] for m in selected})==13,'REGISTER DISCREPANCY: expected9 base +4 compensation full-source units; observed '+str([(m['Procedure_ID'],m['Fitting_Unit_ID']) for m in selected]))
        outer=[m for m in models if m['Included_For_Explanations']=='TRUE' and m['Fit_Scope']=='OUTER_SOURCE_REFIT'];need(len(outer)==135 and len({m['Fitting_Unit_ID'] for m in outer})==135,'Frozen outer scope is not135 distinct units')
        matrix={}
        for m in selected:
            uid=m['Fitting_Unit_ID'];proc=m['Procedure_ID'];es=[e for e in explainers if e['Explainer_Config_ID']==m['Explainer_Config_ID']];bs=[b for b in backgrounds if b['Background_ID']==m['Background_ID']];need(len(es)==len(bs)==1,'Ambiguous method/background: '+uid);e,b=es[0],bs[0]
            family='LR' if proc.startswith('P') else 'CB' if proc.startswith('CB') else 'LG';method=METHODS[family]
            need(e['Method_ID']==method and e['Container_SHA256']==m['Model_Recorded_SHA256'] and e['Container_Path']==m['Model_Path'],'Method/container mismatch: '+uid)
            need(m['Repetition']==m['Outer_Fold']=='0' and m['Primary_Output_Scale']==e['Output_Scale']=='RAW_POSITIVE_ATTRITION_CLASS_MARGIN' and m['Positive_Class']==e['Positive_Class']=='1','Frozen full-source scale/scope mismatch')
            need(float(e['SHAP_ATOL'])==float(e['SHAP_RTOL'])==1e-6,'Registered tolerance differs')
            need(json.loads(m['Planned_Explanation_Populations_JSON'])==['EXTERNAL'] and m['Source_Training_Explanations_Planned']=='FALSE','Frozen required output population differs; source generation not inferred')
            seed=[61203,1 if m['Source_Cohort']=='IBM' else 2,2,0,0];need(json.loads(b['SeedSequence_JSON'])==seed and b['Fit_Scope']=='FULL_SOURCE' and b['External_Employees_Allowed']=='FALSE' and b['Use_Same_BG_For_Source_And_External']=='TRUE' and b['Sampling']=='UNIFORM_WITHOUT_REPLACEMENT; sort canonical IDs first; all if Ntrain<=100' and b['Sample_Size_Cap']=='100','Frozen background rule mismatch')
            p=pins['Units'][uid];rp=json.loads(m['Phase0_Interface_Check_JSON']);need(p['Result_Pin']==rp,'Phase0 Result binding mismatch');r=obj(rp);need(r['Status']=='PASS','Phase0 exact availability not PASS: '+uid);q=selected_request(obj(p['Request_Pin']))
            need(q['Unit_ID']==uid and q['Procedure_ID']==proc and q['Fit_Scope']=='FULL_SOURCE' and q['Component']['Model']['Path']==m['Model_Path'] and q['Component']['Model']['SHA256']==m['Model_Recorded_SHA256'],'Saved unit/model identity mismatch: '+uid)
            need(q['Compensation']==m['Compensation_Representation'] and q['Configuration']==m['Configuration'],'Compensation/configuration mismatch')
            for p0 in [p['Request_Pin'],rp,*refs(q)]:checked(p0);required.append(p0)
            parent,held=memberships(q);need(not held and len(parent)==int(m['Source_Eligible_N']),'Full-source membership count differs')
            matrix[proc]={'UID':uid,'Proc':proc,'Family':family,'Model':m,'Explainer':e,'Background':b,'Selected_Request':q,'Phase0_Result':r,'Request_Pin':p['Request_Pin'],'Result_Pin':rp,'Parents':parent}
        need(set(matrix)==set(ORDER),'Thirteen procedure identities differ')
        put(run/'private/Registered_Matrix.json',matrix);put(run/'private/Outer_Matrix.json',{m['Fitting_Unit_ID']:m for m in outer});put(run/'private/Accepted_Settings.json',settings)
        code=settings['Method_Implementation'];env=settings['Environment_Evidence'];lock=settings['Environment_Lock'];archive=frozen/code['Archive'];need(sha(archive)==code['Archive_SHA256'],'Accepted method archive mismatch')
        with zipfile.ZipFile(archive) as z:
            for reference,name in [(code,'accepted_method.py'),(env,'Accepted_Environment.json'),(lock,'Requirements_With_Hashes.txt')]:
                raw=z.read(reference['Member']);need(digest(raw)==reference['Member_SHA256'],'Exact implementation/environment identity mismatch');(run/'method'/name).write_bytes(raw)
            put(run/'method/Recorded_Worker.json',json.loads(z.read('environment/Diagnostic_Environment.json')))
        need(code['Member_SHA256']==receipt['Accepted_Exact_Implementation_SHA256'],'Method/freeze mismatch');profile=read(run/'method/Accepted_Environment.json')
        for u in matrix.values():
            versions=json.loads(u['Explainer']['Exact_New_Explainer_Versions_JSON']);need(versions.pop('Python')==profile['Python'] and versions=={k:d['Version'] for k,d in profile['Packages'].items()},'Register/runtime versions differ')
            need(u['Explainer']['New_Environment_Lock_SHA256']==lock['Member_SHA256'] and json.loads(u['Explainer']['Tested_Method_Code_Reference_JSON'])==code,'Register method/hash-lock mismatch')
            recorded=u['Phase0_Result']['Environment'];need(recorded['Python']==profile['Python'],'Saved state Python mismatch: '+u['UID'])
            for name,d in recorded['Packages'].items():need(d['Version']==profile['Packages'][name]['Version'],'Saved state package mismatch: '+name)
        put(run/'private/Unit_Bindings.json',matrix)
        for p in pins['Worker_Sources']:need(sha(run/'code'/p['File'])==p['SHA256'],'Reviewed worker code differs')
        required.extend(file_pin(p) for p in [run/'private/Registered_Matrix.json',run/'private/Outer_Matrix.json',run/'private/Accepted_Settings.json',run/'private/Unit_Bindings.json',*list((run/'method').iterdir())] if p.is_file())
        result={'Status':'PASS','Freeze_Receipt':file_pin(rp if isinstance(rp,Path) else base/'frozen_package/Step6_Freeze_Receipt.json'),'Frozen_Package':file_pin(zp),'Accepted_Implementation_SHA256':code['Member_SHA256'],'Required_Pins':list({(p['Path'],p['SHA256']):p for p in required}.values()),'Frozen_Snapshot_Files':snapshot,'Unit_IDs':[matrix[p]['UID'] for p in ORDER],'Issues':[]}
    except Exception as ex:result={'Status':'FAIL','Issues':[type(ex).__name__+': '+str(ex)]}
    put(run/'reports/Input_Binding.json',result);print('13-UNIT FROZEN INPUT BINDING:',result['Status'],result.get('Issues',[]),flush=True);return result

def setup_environment(run):
    integrity(run);result=runtime.environment(run)
    if result['Status']=='PASS':runtime.execute(run,'GUARD_SELF_TEST')
    return result

def matrix(run):return read(Path(run)/'private/Registered_Matrix.json')

def background_for(u):
    import numpy as np
    q=u['Selected_Request'];p,h=memberships(q);need(not h and p==u['Parents'],'Current full-source membership differs');seed=json.loads(u['Background']['SeedSequence_JSON']);ordered=sorted(p);rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed)))
    return ordered if len(ordered)<=100 else [ordered[i] for i in rng.choice(len(ordered),size=100,replace=False)]

def context(run,u):
    return {'Frozen_Receipt_SHA256':RECEIPT_SHA,'Unit':u['UID'],'Procedure':u['Proc'],'Scope':'FULL_SOURCE','Repetition':0,'Fold':0,'Selected_Request_SHA256':digest(jb(u['Selected_Request'])),'Registered_Record_SHA256':digest(jb(u['Model'])),'Explainer_Record_SHA256':digest(jb(u['Explainer'])),'Background_Record_SHA256':digest(jb(u['Background'])),'Source_Training_Order_SHA256':digest(jb(u['Parents'])),'Background_Order_SHA256':digest(jb(background_for(u))),'Worker_Sources':read(run/'code/Full_Source_Input_Identities.json')['Worker_Sources'],'Controller_Code_SHA256':sha(run/'code/full_controller.py'),'Environment_Profile_SHA256':sha(run/'method/Accepted_Environment.json'),'Method_Implementation_SHA256':sha(run/'method/accepted_method.py')}

def verify_statuses(v):
    if isinstance(v,dict):
        if 'Status' in v:need(v['Status']=='PASS','A saved substantive verification check is not PASS')
        for child in v.values():verify_statuses(child)
    elif isinstance(v,list):
        for child in v:verify_statuses(child)

def verify_unit(run,u,pin):
    integrity(run);r=obj(pin);need(r['Status']=='VERIFIED' and r['Verified_Outputs'] is True and r['Unit']==u['UID'],'Unit is not verified/exact');q=u['Selected_Request'];folder=Path(pin['Path']).parent
    need(r['Frozen_Receipt_SHA256']==RECEIPT_SHA and r['Model_Container']==q['Component']['Model'] and r['Family_Method_ID']==u['Explainer']['Method_ID'],'Unit model/freeze/method differs')
    need(r['Fit_Scope']=='FULL_SOURCE' and r['Explanation_Populations']==['EXTERNAL'] and r['ATOL']==r['RTOL']==1e-6 and r['Study_Model_Fits']==0 and r['Separate_Raw_Diagnostic_Loaded'] is False,'Unit scope/tolerance/training mismatch')
    need(r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS','Required check not PASS')
    for f in r['Outputs']:
        p=(folder/f['File']).resolve();need(p.is_relative_to(folder.resolve()),'Unsafe saved output path');checked({'Path':str(p),'SHA256':f['SHA256']});need(p.stat().st_size==f['Bytes'],'Saved output size differs')
    need(sha(folder/'Fitted_State_BEFORE.json')==r['State_BEFORE_SHA256']==r['State_AFTER_SHA256']==sha(folder/'Fitted_State_AFTER.json'),'Fitted state preservation differs');need(r['Prediction_Preservation']['Status']=='PASS' and r['Prediction_Preservation']['Maximum_Absolute_Difference']==0,'Native predictions changed')
    guard=obj(r['Fitting_Guard_Audit']);need(guard['Policy']=='GUARD_V2_EXACT_CALIBRATED_INFERENCE_CLASS_METADATA_ONLY' and guard['Allowed_Class_Metadata_Calls']>0 and not guard['Blocked_Fitting_Calls'] and guard['Predictive_Or_Preprocessing_Or_Calibration_Training_Allowed'] is False,'Fitting guard evidence differs')
    original=obj(r['Batch_Input_Binding']);need(original['Status']=='PASS' and original['Freeze_Receipt']['SHA256']==RECEIPT_SHA,'Unit input binding differs')
    work=Path(r['Batch_Input_Binding']['Path']).parent.parent;need(read(work/'code/Execution_Source_Hashes.json')['Files']==read(run/'code/Full_Source_Input_Identities.json')['Worker_Sources'],'Unit source manifest differs')
    integrity(work);need(checked(r['Accepted_Method_Code'])==(run/'method/accepted_method.py').read_bytes(),'Accepted exact implementation differs')
    env=obj(r['Environment_Receipt']);need(env['Status']=='PASS','Environment not PASS');actual=obj(env['Actual']);expected=read(run/'method/Accepted_Environment.json');need(actual['Python']==expected['Python'],'Python identity differs')
    for name,d in expected['Packages'].items():need(actual['Packages'][name]['Version']==d['Version'],'Unit environment differs: '+name)
    imported=obj(r['Imported_Environment']);need(imported['Python']==actual['Python'],'Imported Python differs')
    for name,d in imported['Packages'].items():need(d['Version']==actual['Packages'][name]['Version'],'Actual imported library differs')
    shared=obj(r['Shared_Receipt']);members=obj(shared['Memberships']);checked(shared['Background_ID_File']);cmp=obj(shared['Background_Comparisons']);need(shared['Status']=='PASS' and members['Source_Training']==u['Parents'] and members['Background']==background_for(u) and r['Full_Source_Background_Matches']==cmp and not any(v['Status']=='REQUIRED_MATCH_FAILED' for v in cmp),'Saved full-source background differs')
    ids=members['External_Eligible'];constructs=json.loads(u['Model']['Constructs_JSON']);need(r['External_N']==len(ids)==int(u['Model']['External_Eligible_N']) and len(ids)==len(set(ids)) and r['Source_N']==0 and r['Signed_Construct_Count']==len(constructs),'External identity/count or signed constructs differ')
    with (folder/'EXTERNAL_Construct_Attributions.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    need([v['Row_ID'] for v in rows]==ids,'Saved employee alignment differs')
    for v in rows:
        values=[float(v[c]) for c in constructs];base=float(v['Baseline_Raw_Margin']);raw=float(v['Native_Raw_Margin']);need(all(math.isfinite(x) for x in [*values,base,raw]) and abs(base+sum(values)-raw)<=1e-6+1e-6*abs(raw),'Saved raw reconstruction fails frozen tolerance')
    method=read(folder/'Method_Checks.json');pred=read(folder/'Prediction_Checks.json');need(len(method)==len(pred)==1 and method[0]['Population']=='EXTERNAL','Unexpected apparent/heldout explanation outputs');verify_statuses(method);verify_statuses(pred)
    if u['Family']=='CB':need('Placeholder_Attribution_Invariance' in method[0] and 'Placeholder_Baseline_Invariance' in method[0],'Missing loaded-state placeholder invariance')
    if u['Family']=='LR':need(r['All_Encoded_Predictors_Mapped_Exactly_Once'] is True,'LR construct grouping not verified')
    if u['Family']=='LG':
        primary=[v for v in read(folder/'Runtime_Records.json') if v['Role']=='PRIMARY_EXPLANATION'];need(len(primary)==1,'Missing exact runtime evidence');exact=primary[0]['Exact_Statistics'];need(exact['Constructs']==len(constructs) and exact['Coalitions_Per_Row']==2**len(constructs) and exact['Approximation'] is False and exact['Model_Prediction_Rows']==len(ids)*r['Background_N']*2**len(constructs) and exact['Background_Changed'] is False and exact['Coalition_Weights_Changed'] is False,'Exact coalition/background contract differs')
    return r,context(run,u)

def roots(run):return [run,*[Path(p) for p in read(run/'Configuration.json')['Recovery_Runs']]]

def recover(run,u):
    for root in roots(run):
        for p in sorted((root/'checkpoints'/u['UID']).glob('COMMIT_*.json')):
            try:
                cp=read(p);need(cp['Status']=='COMMITTED_VERIFIED_FULL_SOURCE' and cp['Unit']==u['UID'] and cp['Origin_Run']==str(root),'Checkpoint scope/origin differs');r,ctx=verify_unit(run,u,cp['Receipt']);need(cp['Context_SHA256']==digest(jb(ctx)),'Checkpoint configuration/code/environment differs')
                return r,cp['Receipt'],'NEWLY_COMPLETED_THIS_RUN' if root.resolve()==run.resolve() else 'REUSED_CHECKPOINT',file_pin(p)
            except Exception as ex:event(run,'INVALID_CHECKPOINT',u['UID'],str(p)+': '+str(ex))
    return None

def prepare_job(run,u):
    dest=run/'units'/(u['UID']+'_'+stamp());dest.mkdir()
    for d in ['code','private','reports','environment','method','families']:(dest/d).mkdir()
    srcs=read(run/'code/Full_Source_Input_Identities.json')['Worker_Sources']
    for p in srcs:shutil.copyfile(run/'code'/p['File'],dest/'code'/p['File'])
    put(dest/'code/Execution_Source_Hashes.json',{'Files':srcs});shutil.copytree(run/'frozen_snapshot',dest/'frozen_snapshot')
    for p in (run/'method').iterdir():
        if p.is_file():shutil.copyfile(p,dest/'method'/p.name)
    for n in ['Environment_Receipt.json','Actual_Environment.json']:shutil.copyfile(run/'environment'/n,dest/'environment'/n)
    shutil.copyfile(run/'reports/Fitting_Guard_SelfTest.json',dest/'reports/Fitting_Guard_SelfTest.json');put(dest/'private/Unit_Bindings.json',{u['Proc']:u});put(dest/'private/Background_Peers.json',[v for v in matrix(run).values() if v['Proc']!=u['Proc']]);shutil.copyfile(run/'private/Accepted_Settings.json',dest/'private/Accepted_Settings.json')
    binding=read(run/'reports/Input_Binding.json');pins=binding['Required_Pins']+[file_pin(p) for p in [dest/'private/Unit_Bindings.json',dest/'private/Background_Peers.json',dest/'private/Accepted_Settings.json',dest/'reports/Fitting_Guard_SelfTest.json',dest/'environment/Environment_Receipt.json',dest/'environment/Actual_Environment.json',*list((dest/'method').iterdir())] if p.is_file()]
    put(dest/'reports/Input_Binding.json',{**binding,'Required_Pins':pins,'Unit_IDs':[u['UID']]});runtime.execute(dest,'SHARED');need(read(dest/'private/Shared_Receipt.json')['Status']=='PASS','Full-source shared check failed: '+str(dest));return dest

def execute_one(run,proc):
    integrity(run);u=matrix(run)[proc];old=recover(run,u)
    if old:print('REUSE VERIFIED',u['UID'],old[2],flush=True);return {'Status':'VERIFIED','Origin':old[2],'Receipt':old[1],'Checkpoint':old[3]}
    dest=None
    try:
        dest=prepare_job(run,u);py=read(run/'environment/Environment_Receipt.json')['Python'];bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')";runtime.command([py,'-I','-c',bootstrap,dest/'code',dest/'code/batch_worker.py','--run',dest,'--stage',proc],dest/'reports'/(proc+'_Worker.log'))
        pin=file_pin(dest/'families'/proc/'Verification_Receipt.json');r,ctx=verify_unit(run,u,pin);folder=run/'checkpoints'/u['UID'];folder.mkdir(parents=True,exist_ok=True);cp=folder/('COMMIT_'+stamp()+'.json');tmp=folder/('_PENDING_'+uuid.uuid4().hex+'.json');record={'Status':'COMMITTED_VERIFIED_FULL_SOURCE','Unit':u['UID'],'Origin_Run':str(run),'Receipt':pin,'Context_SHA256':digest(jb(ctx)),'Only_Issued_After_Readback':True}
        with tmp.open('xb') as f:f.write(json.dumps(record,indent=2).encode());f.flush();os.fsync(f.fileno())
        os.replace(tmp,cp);need(read(cp)==record,'Checkpoint commit readback failed');event(run,'UNIT_VERIFIED',u['UID'],str(cp));print('VERIFIED NEW',u['UID'],flush=True);return {'Status':'VERIFIED','Origin':'NEWLY_COMPLETED_THIS_RUN','Receipt':pin,'Checkpoint':file_pin(cp)}
    except Exception as ex:
        event(run,'UNIT_FAILED',u['UID'],str(ex));print('UNIT FAILED',u['UID'],ex,flush=True);return {'Status':'FAIL','Reason':str(ex),'Diagnostic_Folder':str(dest) if dest else ''}

def first_gate(run):
    integrity(run);need(read(run/'environment/Environment_Receipt.json')['Status']=='PASS' and read(run/'reports/Fitting_Guard_SelfTest.json')['Status']=='PASS','Environment/guard prerequisite not PASS');path=run/'reports/P01_First_Unit_Gate.json'
    if path.exists():return read(path)
    result=execute_one(run,'P01');passed=result['Status']=='VERIFIED' and recover(run,matrix(run)['P01']) is not None;gate={'Status':'PASS' if passed else 'BLOCKED','First_Unit':matrix(run)['P01']['UID'],'Result':result,'May_Start_Other_Base_Units':passed};put(path,gate)
    if passed:
        r=obj(result['Receipt']);print(json.dumps({k:r[k] for k in ['Unit','External_N','Background_N','Signed_Construct_Count','Max_Reconstruction_Error','Prediction_Check','Family_Method_Check','State_Preservation','Observed_Runtime_Seconds']},indent=2),flush=True)
    print('P01 FIRST FULL-SOURCE GATE:',gate['Status'],flush=True);return gate

def run_bases(run):
    integrity(run);need(read(run/'reports/P01_First_Unit_Gate.json')['Status']=='PASS' and recover(run,matrix(run)['P01']) is not None,'P01 must independently verify first; no later base units executed');results={}
    for proc in BASE[1:]:results[proc]=execute_one(run,proc)
    verified={p:recover(run,matrix(run)[p]) is not None for p in BASE};gate={'Status':'PASS' if all(verified.values()) else 'BLOCKED','Distinct_Base_Units_Verified':sum(verified.values()),'Expected':9,'By_Procedure':verified,'May_Start_Compensation_Variants':all(verified.values())};put(run/'reports'/('Nine_Base_Gate_'+stamp()+'.json'),gate);print('NINE BASE GATE:',gate,flush=True);return gate

def run_variants(run):
    integrity(run);need(read(run/'reports/P01_First_Unit_Gate.json')['Status']=='PASS','First-unit gate not PASS');verified={p:recover(run,matrix(run)[p]) is not None for p in BASE};need(all(verified.values()),'All9 base units must independently verify before any RM/TP execution: '+str(verified));return {p:execute_one(run,p) for p in VARIANTS}

def verify_prior_outer(run):
    """Readback ONLY: no model loading, preprocessing inference or explanations."""
    integrity(run);expected=read(run/'private/Outer_Matrix.json');pins=read(run/'code/Full_Source_Input_Identities.json');sources=list(pins['Recorded_Outer_Batches']);cfg=read(run/'Configuration.json');notes=[];rows={}
    if cfg.get('P02_Completion_Receipt'):
        p=Path(cfg['P02_Completion_Receipt']);r=read(p);sources.append({'Receipt':file_pin(p),'Coverage':r['Coverage_Table'],'Expected_N':15,'Discovery':'USER_SUPPLIED_EXACT_RECEIPT'})
    else:
        candidates=sorted((Path(cfg['Project_Root'])/'10_explanations').glob(pins['Discover_Only_P02_Coverage_Prefix']+'*/reports/COVERAGE_*/Completion_Receipt.json'),reverse=True)
        need(len(candidates)<=200,'Too many P02 receipt candidates; supply its exact receipt path in Cell1')
        for p in candidates:
            try:
                r=read(p);need(r['Batch_Complete'] is True and r['Distinct_Verified']==15 and r['Frozen_Receipt_SHA256']==RECEIPT_SHA,'Not a completed frozen P02 receipt');sources.append({'Receipt':file_pin(p),'Coverage':r['Coverage_Table'],'Expected_N':15,'Discovery':'BOUNDED_P02_RECEIPT_DISCOVERY_NOT_HISTORICAL_APPROVAL'})
            except Exception as ex:notes.append({'Path':str(p),'Status':'NOT_ACCEPTED','Reason':str(ex)})
    for source in sources:
        try:
            receipt=obj(source['Receipt']);need(receipt['Batch_Complete'] is True and receipt['Distinct_Verified']==source['Expected_N'] and receipt['Frozen_Receipt_SHA256']==RECEIPT_SHA,'Outer completion receipt scope/status differs');cp=receipt.get('Coverage_Table',receipt.get('Coverage_CSV'));need(cp['Path']==source['Coverage']['Path'] and cp['SHA256']==source['Coverage']['SHA256'],'Coverage receipt hash binding differs')
            tab=list(csv.DictReader(io.StringIO(checked(cp).decode('utf-8-sig'))));need(len(tab)==len({r['Unit'] for r in tab})==source['Expected_N'],'Duplicate/incomplete prior coverage')
            if source.get('Discovery'):need({expected[r['Unit']]['Procedure_ID'] for r in tab}=={'P02'},'Discovered receipt is not P02-only')
            verified=[]
            for row in tab:
                uid=row['Unit'];need(uid in expected and row['Status']=='VERIFIED','Prior row not registered/verified');m=expected[uid];pin={'Path':row['Receipt_Path'],'SHA256':row['Receipt_SHA256']};r=obj(pin);need(r['Unit']==uid and r['Status']=='VERIFIED' and r['Verified_Outputs'] is True and r['Frozen_Receipt_SHA256']==RECEIPT_SHA,'Prior unit receipt scope/identity differs')
                need(r['Model_Container']['Path']==m['Model_Path'] and r['Model_Container']['SHA256']==m['Model_Recorded_SHA256'],'Prior model differs from frozen register');checked(r['Model_Container']);need(r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS' and r['Study_Model_Fits']==0 and r['Exact_Final_Base_Only'] is True,'Prior unit required checks not PASS')
                folder=Path(pin['Path']).parent
                for out in r['Outputs']:
                    p=(folder/out['File']).resolve();need(p.is_relative_to(folder.resolve()),'Unsafe prior output path');checked({'Path':str(p),'SHA256':out['SHA256']});need(p.stat().st_size==out['Bytes'],'Prior output bytes differ')
                need(sha(folder/'Fitted_State_BEFORE.json')==r['State_BEFORE_SHA256']==r['State_AFTER_SHA256']==sha(folder/'Fitted_State_AFTER.json'),'Prior state-preservation hashes differ');need(r['Prediction_Preservation']['Maximum_Absolute_Difference']==0,'Prior native prediction preservation failed')
                verify_statuses(read(folder/'Method_Checks.json'));verify_statuses(read(folder/'Prediction_Checks.json'));audit=obj(r['Fitting_Guard_Audit']);need(not audit['Blocked_Fitting_Calls'] and audit['Predictive_Or_Preprocessing_Or_Calibration_Training_Allowed'] is False,'Prior guard evidence differs')
                sr=obj(r['Shared_Receipt']);members=obj(sr['Memberships']);checked(sr['Background_ID_File']);need(sr['Status']=='PASS' and r['Background_ID_Order_SHA256']==digest(jb(members['Background'])),'Prior source/background evidence differs')
                # Preserve differing historical population labels; check each
                # manifest-listed contribution table against its own receipt.
                contribution_files=[o for o in r['Outputs'] if o['File'].endswith('_Construct_Attributions.csv')];need(len(contribution_files)==2,'Prior outer source/external attribution coverage differs');counts=[];constructs=json.loads(m['Constructs_JSON'])
                for out in contribution_files:
                    with (folder/out['File']).open(encoding='utf-8-sig',newline='') as f:data=list(csv.DictReader(f))
                    ids=[v['Row_ID'] for v in data];need(len(ids)==len(set(ids)),'Prior duplicate employee outputs');counts.append(len(ids))
                    for v in data:
                        raw=float(v['Native_Raw_Margin']);b=float(v['Baseline_Raw_Margin']);values=[float(v[c]) for c in constructs];need(all(math.isfinite(x) for x in [raw,b,*values]) and abs(b+sum(values)-raw)<=1e-6+1e-6*abs(raw),'Prior saved reconstruction check fails')
                need(sorted(counts)==sorted([r['Source_N'],r['External_N']]) and r['External_N']==int(m['External_Eligible_N']),'Prior population counts differ')
                verified.append({'Unit':uid,'Procedure':m['Procedure_ID'],'Scope':'OUTER_SOURCE_REFIT','Status':'VERIFIED','Coverage_Category':'PREVIOUSLY_VERIFIED_OUTER_READBACK','Receipt_Path':pin['Path'],'Receipt_SHA256':pin['SHA256'],'Coverage_Table_Path':cp['Path'],'Coverage_Table_SHA256':cp['SHA256'],'Explanations_Recomputed':False})
            for row in verified:
                if row['Unit'] in rows:need(rows[row['Unit']]['Receipt_SHA256']==row['Receipt_SHA256'],'Conflicting duplicate outer receipt identities; supply exact active P02 receipt')
                rows[row['Unit']]=row
            notes.append({'Receipt':source['Receipt'],'Coverage':cp,'Status':'VERIFIED','Distinct_Units':len(verified)})
        except Exception as ex:
            notes.append({'Receipt':source['Receipt'],'Status':'FAIL','Reason':str(ex)})
            if not source.get('Discovery'):raise ValueError('Exact recorded outer batch failed: '+str(ex))
    missing=sorted(set(expected)-set(rows));result={'Status':'PASS' if not missing and len(rows)==135 else 'NOT VERIFIED','Distinct_Verified':len(rows),'Expected':135,'Missing_Units':missing,'Sources':notes,'Model_Loads':0,'Explanations_Recomputed':0}
    dest=run/'reports'/('OUTER_READBACK_'+stamp());dest.mkdir();table(dest/'Outer_135_Readback.csv',list(rows.values()) or [{'Unit':'','Status':'MISSING'}]);put(dest/'Outer_Readback_Receipt.json',result);return list(rows.values()),result,file_pin(dest/'Outer_Readback_Receipt.json')

def summarize(rows):
    need(len(rows)==13 and len({r['Unit'] for r in rows})==13 and {r['Procedure'] for r in rows}==set(ORDER),'Exactly13 distinct registered full-source units required');categories=['NEWLY_COMPLETED_THIS_RUN','REUSED_CHECKPOINT','FAILED','MISSING'];counts={c:sum(r['Coverage_Category']==c for r in rows) for c in categories};n=sum(r['Status']=='VERIFIED' for r in rows)
    need(all((r['Status']=='VERIFIED')==(r['Coverage_Category'] in categories[:2]) for r in rows),'Coverage status/category conflict');return n,counts,n==13

def coverage(run):
    integrity(run);units=matrix(run);events=[json.loads(l) for l in (run/'logs/Events.jsonl').read_text().splitlines() if l.strip()] if (run/'logs/Events.jsonl').exists() else [];rows=[]
    for proc in ORDER:
        u=units[proc];row={'Unit':u['UID'],'Procedure':proc,'Stage':'BASE' if proc in BASE else 'COMPENSATION_VARIANT','Status':'MISSING','Coverage_Category':'MISSING','External_N':'','Source_Explained_N':0,'Background_N':'','Signed_Constructs':'','Max_Reconstruction_Error':'','Prediction_Check':'NOT VERIFIED','Family_Method_Check':'NOT VERIFIED','State_Preservation':'NOT VERIFIED','Runtime_Seconds':'','Background_Matches':'','Compensation':u['Model']['Compensation_Representation'],'Output_Path':'','Receipt_Path':'','Receipt_SHA256':'','Reason':''}
        try:
            old=recover(run,u);need(old is not None,'No verified matching checkpoint');r,pin,category,cp=old;row.update(Status='VERIFIED',Coverage_Category=category,External_N=r['External_N'],Background_N=r['Background_N'],Signed_Constructs=r['Signed_Construct_Count'],Max_Reconstruction_Error=r['Max_Reconstruction_Error'],Prediction_Check=r['Prediction_Check'],Family_Method_Check=r['Family_Method_Check'],State_Preservation=r['State_Preservation'],Runtime_Seconds=r['Observed_Runtime_Seconds'],Background_Matches=json.dumps(r['Full_Source_Background_Matches'],separators=(',',':')),Output_Path=str(Path(pin['Path']).parent),Receipt_Path=pin['Path'],Receipt_SHA256=pin['SHA256'])
        except Exception as ex:
            failed=[e for e in events if e['Unit']==u['UID'] and e['Kind']=='UNIT_FAILED'];row.update(Status='FAILED' if failed else 'MISSING',Coverage_Category='FAILED' if failed else 'MISSING',Reason=failed[-1]['Detail'] if failed else str(ex))
        rows.append(row)
    n,counts,full=summarize(rows);base=sum(r['Status']=='VERIFIED' and r['Stage']=='BASE' for r in rows);variants=sum(r['Status']=='VERIFIED' and r['Stage']=='COMPENSATION_VARIANT' for r in rows)
    outer_rows=[];outer={'Status':'NOT VERIFIED','Distinct_Verified':0};outerpin=None
    try:outer_rows,outer,outerpin=verify_prior_outer(run)
    except Exception as ex:outer={'Status':'FAIL','Distinct_Verified':0,'Reason':str(ex)}
    gate=read(run/'reports/P01_First_Unit_Gate.json') if (run/'reports/P01_First_Unit_Gate.json').exists() else {'Status':'NOT RUN'};complete=full and base==9 and variants==4 and outer['Status']=='PASS' and outer['Distinct_Verified']==135 and gate['Status']=='PASS'
    report=run/'reports'/('COVERAGE_'+stamp());report.mkdir();csvpath=report/'Full_Source_Coverage_13_Distinct_Units.csv';table(csvpath,rows);overall=[{'Unit':r['Unit'],'Procedure':r['Procedure'],'Scope':'FULL_SOURCE','Status':r['Status'],'Coverage_Category':r['Coverage_Category'],'Receipt_Path':r['Receipt_Path'],'Receipt_SHA256':r['Receipt_SHA256']} for r in rows]+[{k:r[k] for k in ['Unit','Procedure','Scope','Status','Coverage_Category','Receipt_Path','Receipt_SHA256']} for r in outer_rows]
    need(len({r['Unit'] for r in overall})==len(overall),'Duplicate IDs in overall scope');table(report/'Overall_Explanation_Coverage.csv',overall)
    result={'Run_ID':run.name,'Run_Folder':str(run),'Exact_Report_Folder':str(report),'Status':'EXPLANATION_GENERATION_COMPLETE_148_OF_148' if complete else 'EXPLANATION_GENERATION_INCOMPLETE','Explanation_Generation_Complete':complete,'Step6_Overall':'OPEN','Full_Source_13_Verified':n,'Base_Units_Verified':base,'Variant_Units_Verified':variants,'Full_Source_Coverage_Categories':counts,'Outer_Readback':outer,'Outer_Readback_Receipt':outerpin,'Overall_Verified':n+outer['Distinct_Verified'],'Expected_Overall':148,'Overall_148_Claim_Supported':complete,'Full_Source_Coverage_CSV':file_pin(csvpath),'Coverage_CSV_SHA256':sha(csvpath),'Overall_Coverage_CSV':file_pin(report/'Overall_Explanation_Coverage.csv'),'First_Unit_Gate':gate['Status'],'Frozen_Receipt_SHA256':RECEIPT_SHA,'Previously_Completed_135_Units_Recomputed':False,'Study_Model_Fits':0,'Source_Training_Explanations_Generated':False,'TP_Disclosure':'Saved TP variants use complete unlabelled target-domain compensation covariates; not an inductive source-only representation. Real outcomes never enter explanations. No percentiles are fitted from explanation batches.','Stability_Metrics':'NOT RUN','Figures':'NOT RUN','Reliability_Tiers':'NOT ASSIGNED','Local_Cases':'NOT RUN','Domain_Classifier':'NOT RUN','Stop_After_This_Batch':True}
    receipt=report/('Completion_Receipt.json' if complete else 'Incomplete_Receipt.json');result['Receipt_Path']=str(receipt);put(receipt,result)
    print('FULL-SOURCE VERIFIED:',n,'/13; base',base,'/9; variants',variants,'/4;',counts,flush=True);print('OUTER READBACK:',outer['Status'],outer['Distinct_Verified'],'/135',flush=True);print('EXPLANATION GENERATION COMPLETE:',complete,'; STEP6 OVERALL: OPEN',flush=True);print('SUCCESSFUL RUN FOLDER:' if complete else 'INCOMPLETE RUN FOLDER:',run,'\nCOVERAGE REPORT FOLDER:',report,'\nRECEIPT:',receipt,'\nCOVERAGE CSV SHA256:',sha(csvpath),flush=True);return rows,result,str(report)
