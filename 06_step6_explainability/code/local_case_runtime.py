"""Frozen-rule local case selection, immutable lock, saved-attribution retrieval only."""
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict,Counter
import csv,json,hashlib,math,zipfile,io,uuid,sys,platform,re,xml.etree.ElementTree as ET
csv.field_size_limit(100000000)
FREEZE='a51f2f7dbbc991ffec127460312d847bf480c4b71581756c37fe52b3929e6ac7'
STABILITY='S6_STABILITY_20261205T192604520351Z_486e33f6'
STABILITY_SHA='f891f29e0ca56f7bb256ccfcdf992d0b75b32ecfd2ac22a3f0b4142b81964d71'
STABILITY_BINDING_SHA='a44fa2e7f539ee194c7508870732bf87a99e596bc90850f2084f391fb3b64c15'
FINAL='S6_FINAL_FULL_SOURCE_20261205T132624552933Z_3012b8e3'
FINAL_REPORT='TP_REPAIR_COVERAGE_20261205T134911248442Z_d15775a0'
FINAL_SHA='33bc8e8039e4c0ea7acfa0a24cd7f5d357bb0b4cf499dfdb091e448dd447cbe7'
TIER_RUN='S6_TIERS_20261205T220122064201Z_a4209779'
TIER_SHA='2ccb746308ec3994965d5d9526b330684faf511bdafcf8b1cd4200a2c3dfbadc'
CONSTRUCTS={'Age':'Age','Sex_Gender':'Sex/gender','Marital_Status':'Marital status','Compensation':'Compensation','Department':'Department','Job_Role':'Job role','Satisfaction':'Satisfaction','Performance':'Performance'}
SLOT_NAMES=['TP','TN','FP','FN','NEAR_THRESHOLD_1','NEAR_THRESHOLD_2','HIGH_CONF_FP','HIGH_CONF_FN']

def need(ok,message):
    if not ok:raise ValueError(message)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def jb(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def pin(p):p=Path(p);return {'Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size}
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False).encode('utf-8'))
def table(p,rr,columns=None):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns or list(rr[0]));w.writeheader();w.writerows(rr)
def checked(c,ref):
    need(isinstance(ref,dict) and ref.get('Path') and ref.get('SHA256'),'Missing recorded path/full SHA256')
    p=Path(ref['Path']);need(p.is_file(),'Required exact file missing: '+str(p));need(sha(p)==ref['SHA256'],'Recorded SHA256 mismatch: '+str(p));c['Pins'][(str(p),ref['SHA256'])]=pin(p);return p
def obj(c,ref):return read(checked(c,ref))
def num(v):
    x=float(v);need(math.isfinite(x),'Nonfinite numeric evidence');return x
def keyed(rr,key):
    need(rr and key in rr[0],'Required schema/key missing: '+key);d={r[key]:r for r in rr};need(len(d)==len(rr) and '' not in d,'Duplicate/blank employee or record keys');return d
def ident_hash(ids):return hashlib.sha256(jb(ids)).hexdigest()
def historical_hash(value):
    # Step5 target/performance identities use indented JSON plus a final newline;
    # Step6 explanation-background identities use compact JSON. Keep them distinct.
    return hashlib.sha256((json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()).hexdigest()

def stability_input_binding(c,base):
    # The original output inventory covers results/private/method/environment,
    # not reports. Pin this exact report directly to its observed original bytes
    # from the user-supplied completed stability archive; do not invent an entry.
    p=checked(c,{'Path':str(Path(base)/'reports/Input_Binding.json'),'SHA256':STABILITY_BINDING_SHA});b=read(p)
    need(b['Status']=='PASS' and b['Freeze_Receipt']['SHA256']==FREEZE,'Original stability binding/freeze differs');return b

def performance_reference(c,binding):
    value=binding.get('Performance_Sources',{}).get('Metrics');need(value,'Verified performance metrics binding missing')
    if isinstance(value,dict):
        checked(c,value);return value
    need(isinstance(value,str),'Unsupported saved performance-reference schema')
    candidates=[r for r in binding['Required_Pins'] if r.get('Path')==value];need(candidates and len({r['SHA256'] for r in candidates})==1,'Performance path has no unique recorded full hash in tier Required_Pins: '+value)
    checked(c,candidates[0]);return candidates[0]
def safe_member(folder,name):
    p=(Path(folder)/name).resolve();need(p.is_relative_to(Path(folder).resolve()),'Unsafe receipt-relative path');return p
def paragraphs(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:tree=ET.fromstring(z.read('word/document.xml'))
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    return [''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in tree.findall('.//w:p',ns)]

def begin(project,source,resume=None):
    root=Path(project);need(root.is_dir(),'Mount Drive first: Step6_Project is unavailable');parent=root/'10_reports';need(parent.is_dir(),'Existing output folder missing: '+str(parent))
    if resume:
        out=Path(resume);need(out.is_dir() and out.resolve().is_relative_to(parent.resolve()),'Resume must name the exact existing local-case run beneath10_reports');cfg=read(out/'Configuration.json');need(cfg['Scope']=='STEP6_8_LOCAL_CASES_ONLY' and cfg['Code_SHA256']==hashlib.sha256(source.encode()).hexdigest(),'Resume code/scope differs; preserve this run and start a versioned successor');need(sha(out/'code/local_case_runtime.py')==cfg['Code_SHA256'],'Saved code changed')
    else:
        out=parent/('S6_LOCAL_CASES_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir()
        for d in ['code','private','reports','publication','publication/figures']:(out/d).mkdir()
        (out/'code/local_case_runtime.py').write_bytes(source.encode());put(out/'Configuration.json',{'Scope':'STEP6_8_LOCAL_CASES_ONLY','Project_Root':str(root),'Code_SHA256':sha(out/'code/local_case_runtime.py'),'Output_Parent_Implementation_Choice':'Existing10_reports; no new numbered project folder','Step6_Overall':'OPEN'})
    c={'Root':root,'Out':out,'Pins':{},'Group_Errors':{},'Unit_Cache':{},'Attributions_Opened':False,'Ready':False}
    print('LOCAL-CASE RUN:',out);return c

def bind(c):
    root=c['Root'];out=c['Out']
    try:
        base=root/'09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041';fp=checked(c,{'Path':str(base/'frozen_package/Step6_Freeze_Receipt.json'),'SHA256':FREEZE});fr=read(fp);sp=base/'Step6_v6_FROZEN_PACKAGE.zip.seal.json';seal=read(sp)
        need(fr['Status']=='FROZEN' and seal['Status']=='COMMITTED_VERIFIED_FROZEN_PACKAGE' and seal['Freeze_Receipt_SHA256']==FREEZE and seal['All_Mandatory_PreFreeze_PASS'] is True,'Frozen seal/status differs');zp=checked(c,{'Path':str(base/'Step6_v6_FROZEN_PACKAGE.zip'),'SHA256':seal['ZIP_SHA256']});c['Pins'][(str(sp),sha(sp))]=pin(sp)
        with zipfile.ZipFile(zp) as z:
            need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Invalid/duplicate frozen ZIP');need(z.read('Step6_Freeze_Receipt.json')==fp.read_bytes(),'Loose/packaged freeze differs');raw=z.read('Step6_Frozen_Package_Inventory.json');need(hashlib.sha256(raw).hexdigest()==seal['Inventory_SHA256'],'Frozen inventory mismatch');inv=json.loads(raw)
            need(set(z.namelist())=={r['File'] for r in inv['Files']}|{'Step6_Frozen_Package_Inventory.json'},'Frozen package coverage differs')
            for r in inv['Files']:need(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen member mismatch: '+r['File'])
            refs=fr['Frozen_Official_Files'];need(len(refs)==7,'Expected exact plan and six registers');official={}
            for r in refs:
                raw=z.read(r['File']);need(hashlib.sha256(raw).hexdigest()==r['SHA256'],'Official frozen file mismatch');official[r['File']]=raw
            modeln=next(n for n in official if 'Explanation_Experiment_Register' in n);localn=next(n for n in official if 'Local_Case_Register' in n);plan=next(n for n in official if n.endswith('.docx'));parse=lambda b:list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
            c['Slots']=parse(official[localn]);c['Models']={m['Fitting_Unit_ID']:m for m in parse(official[modeln]) if m['Included_For_Explanations']=='TRUE'};ps=paragraphs(official[plan]);c['Plan_Text']=ps;need(all(r['Plan_SHA256']==hashlib.sha256(official[plan]).hexdigest() for r in c['Slots']),'Local register/plan hash link differs')
            sn=next(r['File'] for r in inv['Files'] if r['File'].endswith('/Step6_Accepted_Design_Settings_v6.json'));settings=json.loads(z.read(sn));c['Settings']=settings
            c['Rule_Pins']={'Local_Register':next(r for r in refs if r['File']==localn),'Plan':next(r for r in refs if r['File']==plan),'Settings_Member':sn,'Settings_SHA256':hashlib.sha256(z.read(sn)).hexdigest()}
        # Read records/identities only. No individual contribution table is opened here.
        sr=checked(c,{'Path':str(root/'06_stability'/STABILITY/'reports/Step6_Stability_Completion_Receipt.json'),'SHA256':STABILITY_SHA});s=read(sr);si=rows(checked(c,s['Output_Inventory']));sidx={r['Relative_Path']:r for r in si};sbase=sr.parent.parent
        def saved(rel):need(rel in sidx,'Stability inventory row missing: '+rel);return checked(c,{'Path':str(sbase/rel),'SHA256':sidx[rel]['SHA256']})
        c['Records']=read(saved('private/Records.json'));sb=stability_input_binding(c,sbase);c['Original_Input_Pins']={r['Path']:r for r in sb['Required_Pins']}
        gen=checked(c,{'Path':str(root/'10_explanations'/FINAL/'reports'/FINAL_REPORT/'TP_Repair_Completion_Receipt.json'),'SHA256':FINAL_SHA});gr=read(gen);need(gr['Explanation_Generation_Complete'] is True and gr['Overall_Verified']==148,'Saved explanation coverage not148 verified');coverage=rows(checked(c,gr['Overall_Coverage']));need(len(coverage)==len({r['Unit'] for r in coverage})==148 and all(r['Status']=='VERIFIED' for r in coverage),'Coverage not distinct/verified148');c['Coverage']={r['Unit']:r for r in coverage};need(set(c['Coverage'])==set(c['Models'])==set(c['Records']),'Frozen/generation/stability unit universes differ')
        # Recovery receipt binds the actual successor table; no tier recalculation.
        trp=checked(c,{'Path':str(root/'07_reliability_tiers'/TIER_RUN/'reports/External_Evidence_Recovery_Receipt.json'),'SHA256':TIER_SHA});tr=read(trp);c['Preserved_Statuses']=tr['Preserved_Three_Statuses'];need(c['Preserved_Statuses']['LR_Sign_Change_Count'] is None and c['Preserved_Statuses']['LR_Formal_Metric_Status']=='NOT VERIFIED','Formal coefficient limitation changed');tier_receipt=obj(c,tr['Successor_Tier_Receipt']);need(tier_receipt['Frozen_Receipt']['SHA256']==FREEZE,'Tier/freeze mismatch');c['Tiers']=rows(checked(c,tr['Successor_Tier_Table']));need(len(c['Tiers'])==270,'Tier table not270 outer assessments')
        c['Tier_Input_Binding']=read(checked(c,{'Path':str(trp.parent/'Input_Binding.json'),'SHA256':next(r['SHA256'] for r in rows(checked(c,tr['Final_Inventory'])) if r['Relative_Path']=='reports/Input_Binding.json')}))
        perf=performance_reference(c,c['Tier_Input_Binding']);c['Performance']=rows(checked(c,perf))
        # Compact, public-safe scope table. Unknown rules block only their own panel.
        need(len({r['Case_Slot_ID'] for r in c['Slots']})==len(c['Slots']),'Duplicated local slot identities');rules=[]
        for slot in c['Slots']:
            rr=validate_slot(c,slot);rules.append(rr)
        c['Rules']=rules;c['Ready']=True
        if not (out/'reports/Frozen_Local_Selection_Rules.csv').exists():
            table(out/'reports/Frozen_Local_Selection_Rules.csv',rules);put(out/'private/Frozen_Slot_Records.json',c['Slots']);put(out/'reports/Frozen_Rule_Excerpts.json',{'Frozen_Files':c['Rule_Pins'],'Paragraphs':[{'Paragraph_1_Based':i+1,'Exact_Wording':p} for i,p in enumerate(ps) if any(t in p for t in ['Deterministic, anonymous','For each model/population','Add up to','Display each case','Local explanations are','Full-source-only compensation','Tier 3 —','Tier 2 —'])]})
        print('FROZEN SCOPE:',len(c['Slots']),'slots;',len({(r['Procedure_ID'],r['Panel_Population']) for r in c['Slots']}),'panels. Attribution values NOT OPENED.')
    except Exception as e:c['Binding_Error']=type(e).__name__+': '+str(e);print('INPUT BINDING BLOCKED:',c['Binding_Error'])
    return c

def validate_slot(c,r):
    issue='';uids=json.loads(r['Eligible_Fitting_Units_JSON']);ms=[c['Models'].get(u) for u in uids];local=c['Settings']['Local'];slot=r['Slot'];scope=r['Panel_Fit_Scope'];pop=r['Panel_Population']
    try:
        need(all(ms) and uids,'Eligible fitting unit absent from frozen model register');need(all(m['Procedure_ID']==r['Procedure_ID'] for m in ms),'Local/model procedure mismatch');need(len({(m['Direction'],m['Configuration'],m['Compensation_Representation']) for m in ms})==1,'Mixed registered comparison identities');need(r['Probability_Stream']=='CALIBRATED','Unsupported score scale');need(r['Hash_Input']==local['Hash_Input']=='CaseSeed61205::domain::Row_ID' and r['Hash_Encoding']==local['Encoding']=='UTF-8','Unknown case hash convention');need(r['Allow_Duplicate_Case_Across_Slots']=='TRUE' and local['Allow_Same_Case_In_Multiple_Slots'] is True,'Duplicate policy missing/contradictory');need(r['Allow_Unavailable']=='TRUE' and local['Allow_Unavailable'] is True,'Empty-case policy missing/contradictory');need(slot in SLOT_NAMES,'Unknown case category');need(r['Decision_Threshold']=='Exact model/unit source-trained threshold; never moved','Unknown threshold convention')
        if pop=='EXTERNAL':need(scope=='FULL_SOURCE_EXTERNAL' and len(ms)==1 and ms[0]['Fit_Scope']=='FULL_SOURCE','Unspecified external unit selection');cohort=ms[0]['External_Cohort']
        else:
            need(pop=='SOURCE_HELD_OUT' and scope=='REPETITION_1_OOF; selected employee determines exact fold model','Unknown source case fit scope');need(len(ms)==5 and {m['Outer_Fold'] for m in ms}=={'1','2','3','4','5'} and all(m['Fit_Scope']=='OUTER_SOURCE_REFIT' and m['Repetition']=='1' for m in ms),'OOF source panel must cover exact five repetition1 units');cohort=ms[0]['Source_Cohort']
        need(r['Cohort']==cohort and cohort in c['Settings']['Background']['Domain_Codes'],'Canonical hash domain not fixed by cohort register')
        expected='Lowest SHA256(CaseSeed61205::domain::Row_ID) in nonempty fixed confusion cell' if slot in ['TP','TN','FP','FN'] else ('Eligible abs(pcal-saved_threshold)<=0.05; ascending distance then case hash; slot rank '+slot[-1]) if slot.startswith('NEAR_THRESHOLD_') else 'FP and pcal>=0.90; descending pcal then case hash' if slot=='HIGH_CONF_FP' else 'FN and pcal<=0.10; ascending pcal then case hash'
        need(r['Selection_Rule']==expected,'Unimplemented or contradictory frozen selection wording');need(local['Near_Threshold_Distance']==.05 and local['High_Confidence_FP_Min']==.9 and local['High_Confidence_FN_Max']==.1,'Settings/register cutoff contradiction')
    except Exception as e:issue=str(e)
    return {'Case_Slot_ID':r['Case_Slot_ID'],'Procedure':r['Procedure_ID'],'Direction':ms[0]['Direction'] if ms and ms[0] else 'UNVERIFIED','Population':pop,'Fit_Scope':scope,'Category':slot,'Requested':1,'Score_Scale':r['Probability_Stream'],'Threshold_Convention':r['Decision_Threshold'],'Eligibility_And_Ordering':r['Selection_Rule'],'Tie_Break':r['Hash_Input']+'; UTF-8; cohort is canonical domain; hash collision blocks selection','Duplicate_Policy':r['Allow_Duplicate_Case_Across_Slots'],'Publication_Restriction':'Model-behavior illustration only; no identifying features/IDs; Tier2/3 diagnostic only; no full-source borrowing of outer tier','Rule_Status':'BLOCKED' if issue else 'VERIFIED','Exact_Issue':issue}

def receipt_output(c,record,item):
    return checked(c,{'Path':str(safe_member(record['Folder'],item['File'])),'SHA256':item['SHA256']})

def normalise_binding_keys(u):
    """Read the two recorded schemas; do not infer paths or add evidence."""
    v=dict(u)
    for canonical,legacy in [('Request_Pin','Original_Request_Pin'),('Result_Pin','Phase0_Result_Pin')]:
        if canonical in v and legacy in v:
            need(all(v[canonical][k]==v[legacy][k] for k in ['Path','SHA256']),'Conflicting original request/result pin aliases')
        elif canonical not in v:
            need(legacy in v,'Recorded original request/result reference absent: '+canonical+'/'+legacy);v[canonical]=v[legacy]
    return v

def verify_legacy_threshold(c,phase,q0,q,performance_evidence,threshold):
    """An absent convenience flag is not a failed check. For legacy nonlinear
    results, verify the original selected value independently before proceeding.
    An explicitly false flag is never overridden.
    """
    need(phase.get('Threshold_Unchanged') is not False,'Original threshold check explicitly failed')
    if phase.get('Threshold_Unchanged') is not None or q['Kind']!='NL':return
    ref=q0.get('Threshold_Evidence');need(ref,'Legacy nonlinear result lacks original threshold evidence')
    if performance_evidence is not None:need(ref['SHA256']==performance_evidence['Threshold']['SHA256'],'Legacy threshold/performance references differ')
    value=obj(c,ref);candidates=[]
    keys=['Source_Selected_Threshold','Selected_Source_Threshold','Selected_Threshold','Source_Threshold','Threshold']
    for scope in [value]+[value[k] for k in ['Selected','Selection'] if isinstance(value.get(k),dict)]:
        for key in keys:
            if key in scope and not isinstance(scope[key],(dict,list,bool)):
                try:candidates.append(num(scope[key]))
                except (TypeError,ValueError):pass
    need(candidates and set(candidates)=={threshold},'Original legacy selected-threshold value unavailable or inconsistent; no PASS inferred')

def join_registered_labels(c,q,m,pop,raw,idkey,yk,ids):
    """Some locked master predictions intentionally contain no outcomes.
    Join only the registered target column, by scoped employee key; verify the
    original Step5 target-register counts and complete ID/label hashes first.
    """
    targetpath=checked(c,q['Targets']);register=rows(targetpath);cohort=m['Source_Cohort'] if pop=='SOURCE_HELD_OUT' else m['External_Cohort'];legacy={'IBM':'IBM','HR_PRIMARY':'HR_Primary'}[cohort];selected=[r for r in register if r['Cohort']==legacy];need(len(selected)==1,'Approved target-register cohort missing/ambiguous');t=selected[0];need({'Target','Eligible_N','Positive_N','Target_ID_Label_SHA256','Eligible_ID_Set_SHA256'}<=set(t),'Registered label identity schema unsupported');domain=q['Source_Domain'] if pop=='SOURCE_HELD_OUT' else q['External_Domain'];inp=checked(c,q['Inputs'][domain+'_'+q['Configuration']]);labels={};allkeys=set()
    with inp.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f);need({'Row_ID',t['Target']}<=set(reader.fieldnames or []),'Registered target column missing from exact frozen input')
        for row in reader:
            rid=row['Row_ID'];need(rid and rid not in allkeys,'Duplicate/blank employee key in target input');allkeys.add(rid);s=row[t['Target']]
            if s=='':continue
            y=num(s);need(y in [0,1],'Nonbinary verified target');labels[rid]=int(y)
    need(len(labels)==int(t['Eligible_N']) and sum(labels.values())==int(t['Positive_N']),'Approved target counts differ');need(historical_hash(sorted(labels))==t['Eligible_ID_Set_SHA256'] and historical_hash(sorted(labels.items()))==t['Target_ID_Label_SHA256'],'Approved complete target ID/label identity differs');need(set(ids)<=set(labels),'Selected population has unmatched/ineligible target labels')
    pred=keyed(raw,idkey);need(set(ids)<=set(pred),'Locked master missing eligible employees');joined=[{**pred[rid],yk:str(labels[rid])} for rid in ids]
    return joined,{'Method':'KEYED_JOIN_TO_REGISTERED_FROZEN_TARGET; no positional matching','Prediction_Originally_Contained_Outcome':False,'Target_Register':pin(targetpath),'Frozen_Input':pin(inp),'Target_Column':t['Target'],'Registered_Target_Cohort':legacy,'Complete_Label_Identity_SHA256':t['Target_ID_Label_SHA256'],'Eligible_N':len(labels),'Population_Matched_N':len(ids),'Status':'PASS'}

def prepare_unit(c,uid,pop):
    if (uid,pop) in c['Unit_Cache']:return c['Unit_Cache'][(uid,pop)]
    need(not c['Attributions_Opened'],'Prediction binding cannot be changed after attribution retrieval');m=c['Models'][uid];record=c['Records'][uid];need(record['Model']==m,'Frozen/saved model metadata differs');cov=c['Coverage'][uid];ref={'Path':cov['Receipt_Path'],'SHA256':cov['Receipt_SHA256']};need(ref['Path']==record['Receipt']['Path'] and ref['SHA256']==record['Receipt']['SHA256'],'Generation coverage/saved record receipt differs');rr=obj(c,ref)
    need(rr==record['Receipt_Data'] and rr['Status']=='VERIFIED' and rr['Verified_Outputs'] is True,'Live receipt not identical/verified');need(rr['Unit']==uid and rr['Frozen_Receipt_SHA256']==FREEZE,'Unit/freeze mismatch');need(rr['Model_Container']==record['Request']['Component']['Model'] and rr['Model_Container']['Path']==m['Model_Path'] and rr['Model_Container']['SHA256']==m['Model_Recorded_SHA256'],'Exact fitted-state mismatch');need(rr['Prediction_Check']==rr['Family_Method_Check']==rr['State_Preservation']=='PASS','Required prior unit checks not PASS');need(m['Positive_Class']=='1' and rr['Raw_Scale']=='POSITIVE_ATTRITION_CLASS_MARGIN','Positive-class orientation/raw scale differs')
    checked(c,rr['Model_Container']) # Hash only. Never deserialize a fitted model.
    shared=obj(c,rr['Shared_Receipt']);need(shared==record['Shared'] and shared['Status']=='PASS','Shared receipt differs');members=obj(c,shared['Memberships']);need(members==record['Members'],'Membership evidence changed');checked(c,shared['Background_ID_File']);need(rr['Background_ID_Order_SHA256']==ident_hash(members['Background']),'Source background identity differs')
    need(not set(record['Parents'])&set(record['Held']),'Training/held-out overlap');need(set(members['Background'])<=set(record['Parents']),'Background includes nontraining employees')
    original=obj(c,rr['Batch_Input_Binding']);need(original['Status']=='PASS' and original['Freeze_Receipt']['SHA256']==FREEZE,'Original batch binding not verified');work=Path(rr['Batch_Input_Binding']['Path']).parent.parent;ubpath=str(work/'private/Unit_Bindings.json');need(ubpath in c['Original_Input_Pins'],'Original unit-binding hash not recorded by stability handoff');ub=obj(c,c['Original_Input_Pins'][ubpath]);u=normalise_binding_keys(ub[m['Procedure_ID']]);q=record['Request'];need(u['Selected_Request']==q and q['Unit_ID']==uid,'Saved request differs');q0=obj(c,u['Request_Pin']);phase=obj(c,u['Result_Pin']);need(phase==u['Phase0_Result'] and phase['Status']=='PASS' and phase.get('Threshold_Unchanged') is not False,'Original source-threshold verification missing/not PASS')
    need(q0['Unit_ID']==uid and q0['Source_Target']==m['Source_Target'] and q0['External_Target']==m['External_Target'] and q0['Configuration']==m['Configuration'],'Original request identity mismatch');threshold=num(q0['Threshold']);checked(c,q['Targets'])
    if q0.get('Threshold_Evidence'):checked(c,q0['Threshold_Evidence'])
    if q0.get('Source_Procedure'):checked(c,q0['Source_Procedure'])
    # Read only the hash-bound original threshold checker, never execute it.
    import ast
    wc=q0.get('Worker_Code',{});pcheck=wc.get('step6_s0_predict.py');need(pcheck,'Hash-bound original threshold decision verifier unavailable');pcode=checked(c,pcheck);text=pcode.read_text(encoding='utf-8');tree=ast.parse(text);ff=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='check_threshold'];need(len(ff)==1,'Original threshold verifier not uniquely located');body=ast.get_source_segment(text,ff[0]);need('Predicted_Class' in body and any(isinstance(n,ast.GtE) for n in ast.walk(ff[0])),'Exact equality convention not established as >= by original verifier')
    # Follow the original performance evidence when it exists; variants use their
    # exact locked master and the already-verified Phase0 threshold/labels chain.
    spop='SOURCE_HELDOUT' if pop=='SOURCE_HELD_OUT' else 'EXTERNAL';perf=[r for r in c['Performance'] if r['Unit_ID']==uid and r['Population']==spop and r['Probability_Stream']=='CALIBRATED'];ev=None
    if perf:
        need(len({r['Source_Evidence'] for r in perf})==1,'Conflicting performance references');a=perf[0]
        for k,mk in [('Direction','Direction'),('Source_Target','Source_Target'),('External_Target','External_Target'),('Configuration','Configuration'),('Compensation','Compensation_Representation'),('Fit_Scope','Fit_Scope')]:need(a[k]==m[mk],'Performance assessment identity differs: '+k)
        need(a['Cutoff_Comparison']=='>=' and num(a['Transferred_Threshold'])==threshold,'Performance/original threshold rule differs');ev=json.loads(a['Source_Evidence']);need(ev['Source_Train_Order_SHA256']==historical_hash(record['Parents']) and ev['Source_Held_Out_Order_SHA256']==historical_hash(record['Held']),'Performance/source memberships differ');checked(c,ev['Threshold']);predref=ev['Prediction']
        if q['Kind']=='NL':need(ev['Fitting_Receipt']['SHA256']==q['Fitting_Receipt']['SHA256'],'Performance fitted-state binding differs')
        else:need(ev['Bound_LR_Fit_ID']==uid,'Performance LR fitted-state binding differs')
    else:
        need(m['Fit_Scope']=='FULL_SOURCE' and m['Procedure_ID'].endswith(('_RM','_TP')),'Calibrated performance reference unavailable for required assessment');predref=q['External'];checked(c,q['Fitting_Receipt']);checked(c,q0['Threshold_Evidence'])
    verify_legacy_threshold(c,phase,q0,q,ev,threshold)
    predp=checked(c,predref);raw=rows(predp)
    if q['Kind']=='NL':
        need(raw and 'Probability_Stream' in raw[0],'Nonlinear prediction stream not recorded');raw=[r for r in raw if r['Probability_Stream']=='CALIBRATED']
        if raw and 'Population' in raw[0]:
            accepted={'SOURCE_HELDOUT','SOURCE_HELD_OUT'} if pop=='SOURCE_HELD_OUT' else {'EXTERNAL','EXTERNAL_HR_PRIMARY_ELIGIBLE','EXTERNAL_ELIGIBLE'}
            if m['Fit_Scope']=='FULL_SOURCE' and m['Procedure_ID'].endswith(('_RM','_TP')):accepted.add('EXTERNAL_MASTER')
            raw=[r for r in raw if r['Population'] in accepted]
        idkey,pk,yk,tk='Row_ID','Probability','Outcome','Threshold'
    else:idkey,pk,yk,tk=('Source_Row_ID' if pop=='SOURCE_HELD_OUT' else 'External_Row_ID'),'Calibrated_Probability','Observed_Target','Selected_Source_Threshold'
    need(raw and {idkey,pk,tk}<=set(raw[0]),'Saved prediction/threshold schema unsupported: '+str(predp));ids=record['Held'] if pop=='SOURCE_HELD_OUT' else record['External'];label_join={'Method':'Outcome already in exact hash-bound saved evaluation prediction','Status':'PASS'}
    if yk not in raw[0]:raw,label_join=join_registered_labels(c,q,m,pop,raw,idkey,yk,ids)
    pred=keyed(raw,idkey);need(len(ids)==len(set(ids)) and set(ids)<=set(pred),'Missing/duplicate eligible employee keys')
    # The receipt identifies agreement artifacts by their exact member list + IDs,
    # not an assumed basename. No attribution values are opened for this lookup.
    matches=[]
    for item in rr['Outputs']:
        if not item['File'].endswith('_Prediction_Agreement.csv'):continue
        ap=receipt_output(c,record,item);aa=rows(ap)
        if not aa or not {'Row_ID','Calibrated_Probability','Final_Base_Raw_Margin'}<=set(aa[0]):continue
        by=keyed(aa,'Row_ID')
        if set(by)==set(ids):matches.append((ap,by))
    need(matches,'No exact receipt-listed prediction agreement matches this population');atol=q['Component']['ATOL'];rtol=q['Component']['RTOL'];result=[];classfields=[k for k in ['Predicted_Class','Predicted_Target','Predicted_Attrition','Predicted_Label'] if k in raw[0]]
    max_probability_difference=0.;equality_n=0
    for rid in ids:
        a=pred[rid];p=num(a[pk]);y=num(a[yk]);need(0<=p<=1 and y in [0,1] and num(a[tk])==threshold,'Invalid probability, binary target or unchanged threshold');decision=int(p>=threshold)
        if 'Model_State_SHA256' in a:need(a['Model_State_SHA256']==m['Model_Recorded_SHA256'],'Saved prediction bound to another fitted state')
        for field in classfields:need(num(a[field])==decision,'Saved predicted classes differ under original >= rule')
        for ap,by in matches:
            delta=abs(p-num(by[rid]['Calibrated_Probability']));max_probability_difference=max(max_probability_difference,delta);need(delta<=atol+rtol*abs(p),'Saved probability/agreement scale mismatch')
        equality_n+=int(p==threshold)
        category=('TP' if y else 'FP') if decision else ('FN' if y else 'TN');cohort=m['Source_Cohort'] if pop=='SOURCE_HELD_OUT' else m['External_Cohort'];h=hashlib.sha256(('CaseSeed61205::'+cohort+'::'+rid).encode('utf-8')).hexdigest()
        result.append({'Row_ID':rid,'Dataset':cohort,'Unit':uid,'Procedure':m['Procedure_ID'],'Population':pop,'Probability':p,'Threshold':threshold,'Outcome':int(y),'Predicted':decision,'Category':category,'Distance':abs(p-threshold),'Case_Hash':h,'Prediction_Reference':predref,'Agreement_References':[pin(ap) for ap,_ in matches],'Raw_Margin':num(matches[0][1][rid]['Final_Base_Raw_Margin']),'Model_SHA256':m['Model_Recorded_SHA256'],'Background_SHA256':rr['Background_ID_Order_SHA256']})
    need(len({a['Case_Hash'] for a in result})==len(result),'Case hash collision: tie-break needs an explicit rule')
    c.setdefault('Unit_Prediction_Proofs',{})[uid+'|'+pop]={'Status':'PASS','Unit':uid,'Population':pop,'Procedure':m['Procedure_ID'],'Direction':m['Direction'],'Targets':[m['Source_Target'],m['External_Target']],'Configuration':m['Configuration'],'Compensation':m['Compensation_Representation'],'Fit_Scope':m['Fit_Scope'],'Repetition':m['Repetition'],'Fold':m['Outer_Fold'],'Model_SHA256':m['Model_Recorded_SHA256'],'Background_SHA256':rr['Background_ID_Order_SHA256'],'Eligible_N':len(ids),'Membership_Order_SHA256':ident_hash(ids),'Original_Request':u['Request_Pin'],'Original_Availability_Result':u['Result_Pin'],'Prediction':predref,'Prediction_Schema':list(raw[0]),'Agreement_Files':[pin(ap) for ap,_ in matches],'Verified_Outcome_Linkage':label_join,'Original_Legacy_Threshold_Unchanged_Flag':phase.get('Threshold_Unchanged'),'Threshold_Direct_Readback_Status':'PASS: original threshold pin, >= rule, performance identity and all saved decision rows independently checked','Original_Source_Threshold':threshold,'Threshold_Comparison':'>=','Exact_Equality_Employees':equality_n,'Original_Verifier':pin(pcode),'Verifier_Exact_Wording':body,'Saved_Class_Columns_Checked':classfields,'Maximum_Calibrated_Probability_Difference':max_probability_difference,'ATOL':atol,'RTOL':rtol,'Positive_Class':1,'Source_Threshold_Not_Optimized_Again':True}
    c['Unit_Cache'][(uid,pop)]=result;return result

def choose(pool,slot,local):
    if slot in ['TP','TN','FP','FN']:eligible=[a for a in pool if a['Category']==slot];ordered=sorted(eligible,key=lambda a:a['Case_Hash']);rank=1
    elif slot.startswith('NEAR_THRESHOLD_'):eligible=[a for a in pool if a['Distance']<=local['Near_Threshold_Distance']];ordered=sorted(eligible,key=lambda a:(a['Distance'],a['Case_Hash']));rank=int(slot[-1])
    elif slot=='HIGH_CONF_FP':eligible=[a for a in pool if a['Category']=='FP' and a['Probability']>=local['High_Confidence_FP_Min']];ordered=sorted(eligible,key=lambda a:(-a['Probability'],a['Case_Hash']));rank=1
    elif slot=='HIGH_CONF_FN':eligible=[a for a in pool if a['Category']=='FN' and a['Probability']<=local['High_Confidence_FN_Max']];ordered=sorted(eligible,key=lambda a:(a['Probability'],a['Case_Hash']));rank=1
    else:raise ValueError('Unknown frozen case category')
    return eligible,ordered[rank-1] if len(ordered)>=rank else None,rank

def lock_selection(c):
    out=c['Out'];need(c['Ready'],'Resolve common input binding before selection');need(not c['Attributions_Opened'],'Cannot choose or replace cases after viewing contributions');commit=out/'private/Selection_Lock_Commit.json'
    if commit.exists():
        co=read(commit);lock=obj(c,co['Lock']);need(lock['Freeze_SHA256']==FREEZE and lock['Code_SHA256']==sha(out/'code/local_case_runtime.py'),'Resume frozen/code identity differs')
        for ref in lock['Input_Pins']+list(lock['Outputs'].values()):checked(c,ref)
        need(read(out/'private/Frozen_Slot_Records.json')==c['Slots'],'Frozen slots changed');c['Lock']=lock;c['Lock_Pin']=pin(Path(co['Lock']['Path']));c['Slots_Coverage']=rows(out/'reports/Step6_Local_Case_Slot_Coverage.csv');c['Selected']=read(out/'private/Locked_Selections.json');print('REUSED VERIFIED SELECTION LOCK; no replacements:',co['Lock']['SHA256']);return lock
    groups=defaultdict(list)
    for r in c['Slots']:groups[(r['Procedure_ID'],r['Panel_Population'])].append(r)
    coverage=[];selected=[];candidate_audit=[];rules={r['Case_Slot_ID']:r for r in c['Rules']}
    for (proc,pop),slots in groups.items():
        valid=[]
        for slot in slots:
            rule=rules[slot['Case_Slot_ID']]
            if rule['Rule_Status']=='VERIFIED':valid.append(slot)
            else:coverage.append({'Case_Slot_ID':slot['Case_Slot_ID'],'Procedure':proc,'Direction':rule['Direction'],'Population':pop,'Category':slot['Slot'],'Unique_Eligible_Employees':'','Candidate_Count':'','Requested_Count':1,'Selected_Count':0,'Status':'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','Reason':rule['Exact_Issue'],'Rule':slot['Selection_Rule'],'Tie_Break':'NOT APPLIED','Case_Code':''})
        slots=valid
        if not slots:continue
        try:
            uids=json.loads(slots[0]['Eligible_Fitting_Units_JSON']);need(all(json.loads(r['Eligible_Fitting_Units_JSON'])==uids for r in slots),'Panel slot fitting-unit eligibility differs');pool=[a for uid in uids for a in prepare_unit(c,uid,pop)];keys=[(a['Dataset'],a['Row_ID']) for a in pool];need(len(keys)==len(set(keys))==int(slots[0]['Cohort_Eligible_N']),'OOF/full-source eligible membership duplicate or incomplete')
            for a in pool:candidate_audit.append({k:a[k] for k in ['Row_ID','Dataset','Unit','Procedure','Population','Probability','Threshold','Outcome','Predicted','Category','Distance','Case_Hash']})
            for slot in slots:
                eligible,chosen,rank=choose(pool,slot['Slot'],c['Settings']['Local']);entry={'Case_Slot_ID':slot['Case_Slot_ID'],'Procedure':proc,'Direction':rules[slot['Case_Slot_ID']]['Direction'],'Population':pop,'Category':slot['Slot'],'Unique_Eligible_Employees':len(pool),'Candidate_Count':len(eligible),'Requested_Count':1,'Selected_Count':int(chosen is not None),'Status':'SELECTED_LOCKED' if chosen else 'UNAVAILABLE_NO_ELIGIBLE_CASE','Reason':'' if chosen else ('No eligible candidate at requested frozen slot rank '+str(rank)),'Rule':slot['Selection_Rule'],'Tie_Break':'Frozen SHA256; near/confidence primary order then hash','Case_Code':''}
                if chosen:selected.append({'Slot':slot,'Candidate':chosen,'Selection_Rank':rank})
                coverage.append(entry)
        except Exception as e:
            c['Group_Errors'][proc+'|'+pop]=type(e).__name__+': '+str(e)
            for slot in slots:coverage.append({'Case_Slot_ID':slot['Case_Slot_ID'],'Procedure':proc,'Direction':rules[slot['Case_Slot_ID']]['Direction'],'Population':pop,'Category':slot['Slot'],'Unique_Eligible_Employees':'','Candidate_Count':'','Requested_Count':1,'Selected_Count':0,'Status':'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','Reason':type(e).__name__+': '+str(e),'Rule':slot['Selection_Rule'],'Tie_Break':'NOT APPLIED','Case_Code':''})
    # Anonymous codes are assigned AFTER selection, in frozen register order.
    order={r['Case_Slot_ID']:i for i,r in enumerate(c['Slots'])};selected.sort(key=lambda a:order[a['Slot']['Case_Slot_ID']]);dup=Counter((a['Candidate']['Dataset'],a['Candidate']['Row_ID']) for a in selected)
    for i,a in enumerate(selected,1):
        a['Case_Code']='LC'+str(i).zfill(3);a['Same_Employee_Selected_Slots']=dup[(a['Candidate']['Dataset'],a['Candidate']['Row_ID'])];next(r for r in coverage if r['Case_Slot_ID']==a['Slot']['Case_Slot_ID'])['Case_Code']=a['Case_Code']
    coverage.sort(key=lambda a:order[a['Case_Slot_ID']]);need(len(coverage)==len(c['Slots']),'Requested slot coverage incomplete')
    table(out/'reports/Step6_Local_Case_Slot_Coverage.csv',coverage);put(out/'private/Locked_Selections.json',selected)
    table(out/'private/Candidate_Selection_Audit.csv',candidate_audit,['Row_ID','Dataset','Unit','Procedure','Population','Probability','Threshold','Outcome','Predicted','Category','Distance','Case_Hash'])
    cross=[{'Case_Code':a['Case_Code'],'Case_Slot_ID':a['Slot']['Case_Slot_ID'],'Dataset':a['Candidate']['Dataset'],'Row_ID':a['Candidate']['Row_ID'],'Unit':a['Candidate']['Unit'],'Same_Employee_Selected_Slots':a['Same_Employee_Selected_Slots'],'Prediction_Reference_JSON':json.dumps(a['Candidate']['Prediction_Reference']),'Model_SHA256':a['Candidate']['Model_SHA256'],'Background_SHA256':a['Candidate']['Background_SHA256']} for a in selected]
    table(out/'private/Case_Code_Crosswalk.csv',cross,['Case_Code','Case_Slot_ID','Dataset','Row_ID','Unit','Same_Employee_Selected_Slots','Prediction_Reference_JSON','Model_SHA256','Background_SHA256'])
    put(out/'private/Unit_Prediction_Bindings.json',c.get('Unit_Prediction_Proofs',{}))
    outputs={n:pin(out/p) for n,p in [('Prediction_Bindings','private/Unit_Prediction_Bindings.json'),('Selections','private/Locked_Selections.json'),('Crosswalk','private/Case_Code_Crosswalk.csv'),('Candidates','private/Candidate_Selection_Audit.csv'),('Slots','reports/Step6_Local_Case_Slot_Coverage.csv'),('Rules','reports/Frozen_Local_Selection_Rules.csv')]}
    lock={'Status':'SELECTION_LOCKED_BEFORE_ATTRIBUTION_VALUES','Frozen_Slots':len(c['Slots']),'Selected_Slots':len(selected),'Distinct_Selected_Employees':len(dup),'UTC':datetime.now(timezone.utc).isoformat(),'Freeze_SHA256':FREEZE,'Code_SHA256':sha(out/'code/local_case_runtime.py'),'Original_Attribution_Values_Opened':False,'Input_Pins':list(c['Pins'].values()),'Outputs':outputs,'Case_Code_Assigned_After_Selection':True,'No_Replacement_After_Explanation':True};lp=out/'private/Selection_Lock.json';put(lp,lock);put(commit,{'Lock':pin(lp),'Status':'COMMITTED_IMMUTABLE_SELECTION'});c['Lock']=lock;c['Lock_Pin']=pin(lp);c['Selected']=selected;c['Slots_Coverage']=coverage
    print('SELECTION LOCK SAVED BEFORE ATTRIBUTION VALUES:',lp);print('LOCK SHA256:',sha(lp));print('Selected slots:',len(selected),'; distinct employees:',len(dup),'; empty slots:',sum(r['Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' for r in coverage),'; blocked slots:',sum(r['Status'].startswith('BLOCKED') for r in coverage));return lock

def tier_for(c,a):
    p=a['Candidate'];m=c['Models'][p['Unit']];matches=[r for r in c['Tiers'] if r['Unit']==p['Unit'] and r['Population']==p['Population']]
    if m['Fit_Scope']=='FULL_SOURCE':
        need(not matches,'Full-source state unexpectedly assigned an outer-refit tier')
        return '',('TIER_NOT_APPLICABLE_FULL_SOURCE_ONLY' if m['Procedure_ID'].endswith(('_RM','_TP')) else 'NO_MATCHING_FULL_SOURCE_TIER_ASSESSMENT'),'Diagnostic model-behavior illustration only; no matching held-out/refit tier; no employee-level interpretation or advice.'
    need(len(matches)==1,'Exact case unit/population tier assessment missing or duplicated');r=matches[0]
    for k,mk in [('Procedure','Procedure_ID'),('Direction','Direction'),('Source_Target','Source_Target'),('External_Target','External_Target'),('Configuration','Configuration'),('Compensation','Compensation_Representation'),('Fit_Scope','Fit_Scope'),('Repetition','Repetition'),('Fold','Outer_Fold'),('Model_SHA256','Model_Recorded_SHA256')]:need(r[k]==m[mk],'Tier/case fitted-state identity differs: '+k)
    need(r['Background_SHA256']==p['Background_SHA256'],'Tier/case background mismatch');tier=r['Assigned_Tier'];classification=r['Classification']
    need(tier in ['','1','2','3'],'Unknown saved tier convention');need(r['Technical_Checks']=='PASS','Case is not technically verified under exact tier assessment')
    restriction=('Diagnostic only; unreliable for employee-level interpretation; no employee advice.' if tier=='3' else 'Diagnostic only; limited or mixed support; no employee advice.' if tier=='2' else 'Retrospective model-behavior illustration only; not causal and not employee advice.' if tier=='1' else 'Diagnostic only; numerical tier unassigned under missing-evidence rules; no employee-level interpretation or advice.')
    return tier,classification,restriction

def get_explanation(c,a):
    need(c.get('Lock_Pin'),'Selection lock must exist before opening explanations');checked(c,c['Lock_Pin']);p=a['Candidate'];record=c['Records'][p['Unit']];rr=obj(c,record['Receipt']);need(rr==record['Receipt_Data'],'Unit receipt changed after selection');ids=record['Held'] if p['Population']=='SOURCE_HELD_OUT' else record['External'];constructs=json.loads(record['Model']['Constructs_JSON']);matches=[];c['Attributions_Opened']=True
    for item in rr['Outputs']:
        if item['File'] not in record['Attribution_Files']:continue
        path=receipt_output(c,record,item);aa=rows(path);need(aa and {'Row_ID','Population','Baseline_Raw_Margin','Native_Raw_Margin','Model_SHA256','Background_ID_Order_SHA256',*constructs}<=set(aa[0]),'Saved construct explanation schema incomplete');by=keyed(aa,'Row_ID')
        if set(by)!=set(ids):continue
        pops={r['Population'] for r in aa};allowed={'SOURCE_HELD_OUT'} if p['Population']=='SOURCE_HELD_OUT' else {'EXTERNAL','EXTERNAL_HR_PRIMARY'};need(pops<=allowed,'Attribution population label mismatch');matches.append((path,by[p['Row_ID']]))
    need(len(matches)==1,'Exact selected employee/population explanation missing or ambiguous; locked selection retained');path,r=matches[0];need(r['Model_SHA256']==p['Model_SHA256'] and r['Background_ID_Order_SHA256']==p['Background_SHA256'],'Case explanation state/background mismatch');baseline=num(r['Baseline_Raw_Margin']);margin=num(r['Native_Raw_Margin']);v=[num(r[k]) for k in constructs];reconstruction=baseline+sum(v);atol=c['Settings']['SHAP_Residual_Tolerance']['ATOL'];rtol=c['Settings']['SHAP_Residual_Tolerance']['RTOL'];res=abs(reconstruction-margin);need(res<=atol+rtol*abs(margin),'Selected saved contributions do not reconstruct native raw margin');need(abs(margin-p['Raw_Margin'])<=atol+rtol*abs(p['Raw_Margin']),'Case raw margin/prediction-agreement mismatch')
    if 'Reconstructed_Raw_Margin' in r:need(abs(num(r['Reconstructed_Raw_Margin'])-reconstruction)<=atol+rtol*abs(reconstruction),'Stored reconstructed margin differs')
    tier,classification,restriction=tier_for(c,a)
    result={'Case_Code':a['Case_Code'],'Procedure':p['Procedure'],'Transfer_Direction':record['Model']['Direction'],'Population':p['Population'],'Fit_Scope':record['Model']['Fit_Scope'],'Configuration':record['Model']['Configuration'],'Compensation_Representation':record['Model']['Compensation_Representation'],'Case_Category':a['Slot']['Slot'],'Observed_Class':p['Outcome'],'Predicted_Class':p['Predicted'],'Saved_Calibrated_Probability':p['Probability'],'Source_Selected_Threshold':p['Threshold'],'Decision_Convention':'>=; equality is positive','Tier':tier,'Tier_Applicability':classification,'Interpretation_Restriction':restriction,'Explanation_Status':'VERIFIED','Baseline_Raw_Margin':baseline,'Final_Raw_Margin':margin,'Reconstruction_Absolute_Error':res,'Raw_Score_Scale':'POSITIVE_ATTRITION_CLASS_MARGIN','Same_Employee_Selected_Slots':a['Same_Employee_Selected_Slots'],'TP_Unlabelled_Target_Covariates':p['Procedure'].endswith('_TP')}
    contributions=[{'Case_Code':a['Case_Code'],'Construct':k,'Construct_Label':CONSTRUCTS[k],'Signed_Contribution':value,'Baseline_Raw_Margin':baseline,'Final_Raw_Margin':margin,'Scale':'POSITIVE_ATTRITION_CLASS_MARGIN','Units':'raw-margin units; not probability percentage points'} for k,value in zip(constructs,v)]
    return result,contributions,pin(path)

def export_figure(fig,folder,name):
    from matplotlib.text import Text
    fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height();bad=[]
    for t in fig.findobj(match=Text):
        if not t.get_visible() or not t.get_text().strip():continue
        b=t.get_window_extent(renderer)
        if b.width>0 and (b.x0<-.8 or b.y0<-.8 or b.x1>w+.8 or b.y1>h+.8):bad.append(t.get_text())
    need(not bad,'Local waterfall label clipping; publication export blocked');paths=[]
    for ext in ['svg','pdf','png']:
        path=folder/(name+'.'+ext);need(not path.exists(),'Refusing to overwrite figure');fig.savefig(path,format=ext,dpi=300,facecolor='white');paths.append(pin(path))
    svg=ET.fromstring((folder/(name+'.svg')).read_bytes());need(not any(n.tag.rsplit('}',1)[-1]=='image' for n in svg.iter()),'SVG contains raster images');pdf=(folder/(name+'.pdf')).read_bytes();need(pdf.startswith(b'%PDF') and not re.search(rb'/Subtype\s*/Image\b',pdf),'PDF vector export not verified');need(b'/FontFile2' in pdf,'Embedded PDF fonts not verified')
    from PIL import Image
    with Image.open(folder/(name+'.png')) as im:im.load();need(all(abs(a-b)<=1 for a,b in zip(im.size,[round(v*300) for v in fig.get_size_inches()])),'PNG not300dpi fixed-size export')
    return paths

def plot_case(c,case,cc,folder):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'svg.fonttype':'none','pdf.fonttype':42,'hatch.linewidth':.45})
    vals=[r['Signed_Contribution'] for r in cc];base=case['Baseline_Raw_Margin'];raw=case['Final_Raw_Margin'];labels=['Baseline']+[r['Construct_Label'] for r in cc]+['Final raw score'];fig,ax=plt.subplots(figsize=(7.16,4.8 if len(vals)==4 else 6.0));fig.subplots_adjust(left=.24,right=.89,bottom=.19,top=.76);mark=[]
    heights=[0]+[base+sum(vals[:i+1]) for i in range(len(vals))]+[raw];allx=[0,base,raw]+heights;lo=min(allx);hi=max(allx);span=max(hi-lo,1.0);ax.set_xlim(lo-.12*span,hi+.28*span)
    for i in range(len(labels)):
        start=0. if i in [0,len(labels)-1] else base+sum(vals[:i-1]);value=base if i==0 else raw if i==len(labels)-1 else vals[i-1];end=start+value;is_total=i in [0,len(labels)-1];color='#555555' if is_total else '#0072B2' if value>=0 else '#D55E00';bar=ax.barh(i,value,left=start,height=.60,color=color,edgecolor='#333333',linewidth=.4,hatch='' if is_total or value>=0 else '///')[0]
        need(float(bar.get_x())==start and math.isclose(float(bar.get_width()),value,abs_tol=1e-14,rel_tol=1e-14),'Rendered waterfall value differs');ax.text(max(start,end)+.025*span,i,format(value,'+.4f') if not is_total else format(value,'.4f'),va='center',ha='left',fontsize=7.3)
        mark.append({'Case_Code':case['Case_Code'],'Component':labels[i],'Signed_Value':value,'Rendered_Start':float(bar.get_x()),'Rendered_Width':float(bar.get_width()),'Units':'raw margin'})
        if i<len(labels)-1:ax.plot([end,end],[i+.30,i+.70],color='#AAAAAA',linewidth=.6,linestyle='--')
    ax.set_yticks(range(len(labels)),labels);ax.set_ylim(len(labels)-.5,-.6);ax.axvline(0,color='#BBBBBB',linewidth=.6);ax.grid(axis='x',linewidth=.35,color='#E5E5E5');ax.set_axisbelow(True);ax.set_xlabel('Positive-class raw margin (signed contributions, not probability changes)',fontsize=8,labelpad=8)
    for s in ['top','right','left']:ax.spines[s].set_visible(False)
    tier=('Tier '+case['Tier']) if case['Tier'] else 'No matching numerical tier';diagnostic=' · diagnostic only' if case['Tier'] in ['2','3',''] else ''
    fig.suptitle(case['Case_Code']+' · '+case['Procedure']+' · '+case['Transfer_Direction'],fontsize=10,y=.97);fig.text(.5,.90,case['Population'].replace('_',' ').title()+' · '+case['Case_Category']+' · '+tier+diagnostic,ha='center',fontsize=8.6)
    fig.text(.5,.845,'Saved calibrated probability = '+format(case['Saved_Calibrated_Probability'],'.4f')+'; source-selected threshold = '+format(case['Source_Selected_Threshold'],'.4f')+' (positive if ≥ threshold)',ha='center',fontsize=8)
    fig.text(.5,.075,'Illustration of model behavior; no causal or employee-action inference.',ha='center',fontsize=7.7)
    exports=export_figure(fig,folder,case['Case_Code']+'_Local_Waterfall');plt.close(fig);table(folder/(case['Case_Code']+'_Plot_Data.csv'),mark)
    caption=case['Case_Code']+'. '+case['Procedure']+' '+case['Transfer_Direction']+', '+case['Population']+', '+case['Case_Category']+'. Baseline and final score are in positive-class raw-margin units; signed construct contributions connect them. Calibrated probability and the unchanged source-selected threshold are separate annotations. '+case['Interpretation_Restriction']+' Duplicate-slot selections, if any, represent the same employee rather than independent cases.'
    if case.get('TP_Unlabelled_Target_Covariates'):caption+=' This transductive-percentile representation uses unlabelled target-domain covariates and is not a purely source-only transfer procedure.'
    (folder/(case['Case_Code']+'_Caption.md')).write_text(caption+'\n',encoding='utf-8');return exports

def case_notes(case,cc):
    raised=[r['Construct_Label'] for r in cc if r['Signed_Contribution']>0];lowered=[r['Construct_Label'] for r in cc if r['Signed_Contribution']<0];zero=[r['Construct_Label'] for r in cc if r['Signed_Contribution']==0]
    return case['Case_Code']+': Relative to the saved background baseline, positive score contributions were recorded for '+(', '.join(raised) or 'none')+'; negative contributions for '+(', '.join(lowered) or 'none')+('. Exactly zero contributions: '+', '.join(zero) if zero else '')+'. These describe this fitted model’s score, not causal effects or reasons an employee left. '+case['Interpretation_Restriction']

def retrieve(c):
    need(c.get('Lock'),'Run selection/lock before retrieval');out=c['Out'];checked(c,c['Lock_Pin'])
    for ref in c['Lock']['Input_Pins']+list(c['Lock']['Outputs'].values()):checked(c,ref)
    results=[];allcc=[];checks=[];trace=[];notes=[]
    for a in c['Selected']:
        folder=out/'publication/figures'/a['Case_Code'];cp=out/'private'/('CASE_CHECKPOINT_'+a['Case_Code']+'.json')
        if cp.exists():
            checkpoint=read(cp);need(checkpoint['Lock_SHA256']==c['Lock_Pin']['SHA256'],'Case checkpoint uses another selection lock')
            for ref in checkpoint['Output_Pins']:checked(c,ref)
            if checkpoint['Check']['Status']=='PASS':checked(c,checkpoint['Private_Trace']['Explanation_Reference'])
            results.append(checkpoint['Case']);allcc.extend(checkpoint['Contributions']);checks.append(checkpoint['Check']);trace.append(checkpoint['Private_Trace']);notes.append(checkpoint['Note']);continue
        status='FAIL';why='';case=None;cc=[];outputs=[];reference=None;note=''
        try:
            case,cc,reference=get_explanation(c,a);folder.mkdir(exist_ok=False);exports=plot_case(c,case,cc,folder);outputs.extend(exports);outputs.extend(pin(p) for p in folder.iterdir() if p.is_file() and p.suffix in ['.csv','.md']);note=case_notes(case,cc);status='PASS'
        except Exception as e:
            why=type(e).__name__+': '+str(e);case=None;cc=[]
        check={'Case_Code':a['Case_Code'],'Case_Slot_ID':a['Slot']['Case_Slot_ID'],'Check':'EXACT_CASE_EXPLANATION_RECONSTRUCTION_AND_EXPORT','Status':status,'Reason':why,'Selected_Employee_Replaced':False}
        private_trace={'Case_Code':a['Case_Code'],'Unit':a['Candidate']['Unit'],'Dataset':a['Candidate']['Dataset'],'Row_ID':a['Candidate']['Row_ID'],'Explanation_Reference':reference,'Prediction_Reference':a['Candidate']['Prediction_Reference'],'Status':status,'Reason':why}
        if status=='FAIL':
            p=a['Candidate'];m=c['Models'][p['Unit']];case={'Case_Code':a['Case_Code'],'Procedure':p['Procedure'],'Transfer_Direction':m['Direction'],'Population':p['Population'],'Fit_Scope':m['Fit_Scope'],'Configuration':m['Configuration'],'Compensation_Representation':m['Compensation_Representation'],'Case_Category':a['Slot']['Slot'],'Observed_Class':p['Outcome'],'Predicted_Class':p['Predicted'],'Saved_Calibrated_Probability':p['Probability'],'Source_Selected_Threshold':p['Threshold'],'Decision_Convention':'>=; equality is positive','Tier':'','Tier_Applicability':'NOT ATTACHED — explanation verification blocked','Interpretation_Restriction':'No case interpretation: locked selection retained while evidence is incomplete.','Explanation_Status':'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','Baseline_Raw_Margin':'','Final_Raw_Margin':'','Reconstruction_Absolute_Error':'','Raw_Score_Scale':'POSITIVE_ATTRITION_CLASS_MARGIN','Same_Employee_Selected_Slots':a['Same_Employee_Selected_Slots'],'TP_Unlabelled_Target_Covariates':p['Procedure'].endswith('_TP')}
            note=a['Case_Code']+': Selection is locked; explanation reporting is blocked. No substitute case or interpretation was produced.'
        checkpoint={'Lock_SHA256':c['Lock_Pin']['SHA256'],'Case':case,'Contributions':cc,'Check':check,'Private_Trace':private_trace,'Note':note,'Output_Pins':outputs};put(cp,checkpoint);results.append(case);allcc.extend(cc);checks.append(check);trace.append(private_trace);notes.append(note)
    c.update(Cases=results,Contributions=allcc,Case_Checks=checks,Private_Trace=trace,Notes=notes)
    print('Saved-explanation retrieval:',sum(r['Status']=='PASS' for r in checks),'verified;',sum(r['Status']!='PASS' for r in checks),'blocked. Locked cases were not replaced.');return checks

CASE_COLUMNS=['Case_Code','Procedure','Transfer_Direction','Population','Fit_Scope','Configuration','Compensation_Representation','Case_Category','Observed_Class','Predicted_Class','Saved_Calibrated_Probability','Source_Selected_Threshold','Decision_Convention','Tier','Tier_Applicability','Interpretation_Restriction','Explanation_Status','Baseline_Raw_Margin','Final_Raw_Margin','Reconstruction_Absolute_Error','Raw_Score_Scale','Same_Employee_Selected_Slots','TP_Unlabelled_Target_Covariates']
CONTRIBUTION_COLUMNS=['Case_Code','Construct','Construct_Label','Signed_Contribution','Baseline_Raw_Margin','Final_Raw_Margin','Scale','Units']

def final_readback(c):
    out=c['Out'];rp=out/'reports/Step6_Local_Case_Completion_Receipt.json'
    if rp.exists():
        r=read(rp)
        for ref in [r['Inventory'],r['Selection_Lock']]:checked(c,ref)
        for item in rows(Path(r['Inventory']['Path'])):checked(c,{'Path':str(out/item['Relative_Path']),'SHA256':item['SHA256']})
        for ref in read(out/'reports/Verified_Input_Pins.json')['Files']:checked(c,ref)
        print('REUSED VERIFIED FINAL RECEIPT:',rp);return r
    need(c.get('Lock') and 'Cases' in c,'Run lock and retrieval before finalization');checked(c,c['Lock_Pin']);allpins=list(c['Pins'].values())
    for ref in allpins:checked(c,ref)
    checks=[{'Check_ID':'IMMUTABLE_SELECTION_LOCK','Status':'PASS','Reason':'Saved and full-hashed before individual attribution values; reused only with matching input identities'}, {'Check_ID':'ORIGINAL_RESULTS_PRESERVED','Status':'PASS','Reason':'All source files retain their recorded SHA256; no model deserialization, fitting or new explanations'}]
    pub=out/'publication';casepath=pub/'Step6_Local_Case_Table.csv';conpath=pub/'Step6_Local_Explanation_Results.csv'
    # Only whitelisted fields can enter the publication directory.
    for r in c['Cases']:need(set(r)==set(CASE_COLUMNS),'Unexpected publication case field')
    for r in c['Contributions']:need(set(r)==set(CONTRIBUTION_COLUMNS),'Unexpected contribution field')
    if not casepath.exists():table(casepath,c['Cases'],CASE_COLUMNS)
    if not conpath.exists():table(conpath,c['Contributions'],CONTRIBUTION_COLUMNS)
    for path,data in [(casepath,c['Cases']),(conpath,c['Contributions'])]:
        saved=rows(path);need(len(saved)==len(data),'Publication table readback count differs')
        for a,b in zip(saved,data):need(all(a[k]==str(v) for k,v in b.items()),'Publication table readback differs')
    notes=pub/'Step6_Local_Case_Notes.md'
    if not notes.exists():notes.write_text('# Anonymized local model-behavior illustrations\n\n'+'\n\n'.join(c['Notes'])+'\n',encoding='utf-8')
    tracepath=out/'private/Case_Explanation_Trace.json'
    if not tracepath.exists():put(tracepath,c['Private_Trace'])
    cov=[];casechecks={r['Case_Code']:r for r in c['Case_Checks']}
    for r in c['Slots_Coverage']:
        s=dict(r);s['Reporting_Status']='UNAVAILABLE_NO_ELIGIBLE_CASE' if r['Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' else 'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE' if r['Status'].startswith('BLOCKED') else 'VERIFIED_LOCAL_CASE' if casechecks[r['Case_Code']]['Status']=='PASS' else 'LOCKED_CASE_EXPLANATION_BLOCKED';cov.append(s)
    reportpath=out/'reports/Step6_Local_Case_Final_Slot_Coverage.csv'
    if not reportpath.exists():table(reportpath,cov)
    blocked=sum(r['Reporting_Status'] in ['BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','LOCKED_CASE_EXPLANATION_BLOCKED'] for r in cov);empty=sum(r['Reporting_Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' for r in cov);selected=sum(int(r['Selected_Count']) for r in cov);distinct=len({(a['Candidate']['Dataset'],a['Candidate']['Row_ID']) for a in c['Selected']})
    checks.append({'Check_ID':'ALL_REGISTERED_SLOTS_ACCOUNTED','Status':'PASS' if len(cov)==len(c['Slots']) and not blocked else 'FAIL','Reason':str(len(cov))+' frozen slots; '+str(empty)+' legitimately unavailable; '+str(blocked)+' technical blockers'})
    checks.extend({'Check_ID':r['Case_Code']+'_EXPLANATION_AND_FIGURE','Status':r['Status'],'Reason':r['Reason'] or 'Exact unit/population/member, saved probability/threshold, finite signed contributions, reconstruction, tier applicability and vector exports verified'} for r in c['Case_Checks'])
    # No employee key, source row, private path or identifying feature profile is
    # exported. Verify schema and scan raw text artifacts without printing IDs.
    forbidden={'Row_ID','Employee_ID','EmployeeNumber','Source_Row_ID','External_Row_ID','Prediction_Reference','Explanation_Reference','Case_Hash','Dataset_Employee_Key','Unit'}
    for path in pub.rglob('*.csv'):
        rr=rows(path)
        with path.open(encoding='utf-8-sig',newline='') as f:headers=next(csv.reader(f))
        need(not set(headers)&forbidden,'Private identifier column in publication output')
    allids={rid for r in c['Records'].values() for rid in r['Parents']+r['Held']+r['External']}
    idpattern=re.compile(r'(?<![A-Za-z0-9_])(?:'+'|'.join(re.escape(rid) for rid in sorted(allids) if len(rid)>=6 and not rid.isdigit())+r')(?![A-Za-z0-9_])')
    for path in pub.rglob('*'):
        if path.is_file() and path.suffix in ['.csv','.md','.svg']:
            text=path.read_text(encoding='utf-8');need('/content/drive/' not in text and 'MyDrive' not in text,'Private path in publication output')
            # Scoped canonical employee IDs are long/prefixed; token boundaries
            # avoid matching a short numeric ID against a displayed probability.
            need(not idpattern.search(text),'Employee identifier leaked into publication output')
    cases_by={r['Case_Code']:r for r in c['Cases']}
    for path in (pub/'figures').glob('*/*_Plot_Data.csv'):
        marks=rows(path)
        for mark in marks:
            case=cases_by[mark['Case_Code']]
            expected=case['Baseline_Raw_Margin'] if mark['Component']=='Baseline' else case['Final_Raw_Margin'] if mark['Component']=='Final raw score' else next(r['Signed_Contribution'] for r in c['Contributions'] if r['Case_Code']==mark['Case_Code'] and r['Construct_Label']==mark['Component'])
            need(num(mark['Signed_Value'])==expected and math.isclose(num(mark['Rendered_Width']),expected,rel_tol=1e-14,abs_tol=1e-14),'Saved waterfall plot data differs from signed source contribution')
    checks.append({'Check_ID':'PUBLICATION_PRIVACY_AND_READBACK','Status':'PASS','Reason':'Whitelisted tables; no employee-key/source-row columns or private paths; figures use neutral case codes; no feature combinations included'})
    env=out/'reports/Local_Case_Environment.json'
    if not env.exists():
        import importlib.metadata as md
        put(env,{'Python':sys.version,'Platform':platform.platform(),'Matplotlib':md.version('matplotlib'),'Pillow':md.version('Pillow'),'Models_Loaded':False,'Packages_Installed':False})
    verification=out/'reports/Step6_Local_Case_Verification_Report.csv'
    if not verification.exists():table(verification,checks)
    summary=[]
    for proc,direction in dict.fromkeys((r['Procedure'],r['Direction']) for r in cov):
        rr=[r for r in cov if r['Procedure']==proc and r['Direction']==direction];aa=[a for a in c['Selected'] if a['Candidate']['Procedure']==proc];summary.append({'Procedure':proc,'Direction':direction,'Requested_Slots':len(rr),'Selected_Slots':sum(int(r['Selected_Count']) for r in rr),'Distinct_Selected_Employees':len({(a['Candidate']['Dataset'],a['Candidate']['Row_ID']) for a in aa}),'Unavailable_Slots':sum(r['Reporting_Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' for r in rr),'Technical_Blockers':sum(r['Reporting_Status'] in ['BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','LOCKED_CASE_EXPLANATION_BLOCKED'] for r in rr)})
    summaryp=out/'reports/Step6_Local_Case_Counts_By_Procedure.csv'
    if not summaryp.exists():table(summaryp,summary)
    pinsfile=out/'reports/Verified_Input_Pins.json'
    if not pinsfile.exists():put(pinsfile,{'Files':list(c['Pins'].values())})
    inventory=[{'Relative_Path':str(p.relative_to(out)).replace('\\','/'),'SHA256':sha(p),'Bytes':p.stat().st_size,'Access':'PRIVATE_RESEARCH_AUDIT' if p.relative_to(out).parts[0]=='private' else 'PUBLICATION_SAFE' if p.relative_to(out).parts[0]=='publication' else 'AUDIT'} for p in sorted(out.rglob('*')) if p.is_file()];ip=out/'reports/Step6_Local_Case_Output_Inventory.csv';table(ip,inventory);complete=all(r['Status']=='PASS' for r in checks)
    receipt={'Run_ID':out.name,'Step6_8_Complete':complete,'Status':'LOCAL_CASE_SELECTION_AND_REPORTING_COMPLETE' if complete else 'LOCAL_CASE_REPORTING_INCOMPLETE','Step6_Overall':'OPEN','Freeze_SHA256':FREEZE,'Selection_Lock':c['Lock_Pin'],'Expected_Slots':len(c['Slots']),'Selected_Slots':selected,'Distinct_Selected_Employees':distinct,'Legitimately_Unavailable_Slots':empty,'Technical_Blockers':blocked,'Cases_With_Verified_Explanations':sum(r['Status']=='PASS' for r in c['Case_Checks']),'Case_Table':pin(casepath),'Contribution_Table':pin(conpath),'Slot_Coverage':pin(reportpath),'Count_Summary':pin(summaryp),'Verification_Report':pin(verification),'Inventory':pin(ip),'Publication_Folder':str(pub),'Private_Audit_Folder':str(out/'private'),'Exact_Run_Folder':str(out),'Receipt_Path':str(rp),'Preserved_Three_Statuses':c['Preserved_Statuses'],'Case_Selection_After_Predictions_Before_Attributions':True,'Models_Retrained':False,'Explanations_Regenerated':False,'Stability_Or_Tiers_Recalculated':False,'Domain_Classifier_Run':False,'Scientific_Interpretation':'Illustrative retrospective model behavior; raw margins are not probability percentage points; no causal or employee-action conclusions.','Missing_Cases_Replaced':False}
    put(rp,receipt);print('STEP6.8 COMPLETE:',complete,'; STEP6 OVERALL: OPEN');print('RUN:',out);print('REPORT:',reportpath);print('RECEIPT:',rp);print('RECEIPT SHA256:',sha(rp));return receipt

def blocked_report(c):
    p=c['Out']/'reports/Common_Input_Blocker.json'
    if not p.exists():put(p,{'Status':'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE','Reason':c.get('Binding_Error','Common binding not ready'),'Local_Cases_Selected':False,'Attribution_Values_Opened':False,'Step6_Overall':'OPEN'})
    print('No local-case selection performed. Exact blocker report:',p);return p

# Layout-only successor. Keep the original signed values, score, scale and checks.
_strict_export=export_figure
_original_case_plot=plot_case
LAYOUT_AUDIT=[]

def export_figure(fig,folder,name):
    import textwrap
    from matplotlib.ticker import MaxNLocator
    ax=fig.axes[0];ax.tick_params(axis='both',labelsize=7);ax.xaxis.set_major_locator(MaxNLocator(nbins=6));ax.xaxis.get_offset_text().set_fontsize(7)
    ax.set_xlabel('Positive-class raw margin\n(signed contributions, not probability changes)',fontsize=8,labelpad=8)
    for text in fig.texts:
        width=max(40,int(fig.get_figwidth()*72*.91/(text.get_fontsize()*.53)))
        text.set_text('\n'.join(textwrap.fill(line,width=width,break_long_words=False,break_on_hyphens=False) for line in text.get_text().split('\n')))
    # Give numeric endpoint labels physical room. Never clip labels, suppress
    # residual checks, alter contributions or shrink them to unreadable fonts.
    iterations=0
    for iterations in range(16):
        fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height();boxes=[t.get_window_extent(renderer) for t in ax.texts if t.get_visible()];overflow=max([0.]+[b.x1-(w-8) for b in boxes])
        if overflow<=0:break
        lo,hi=ax.get_xlim();ax.set_xlim(lo,hi+(hi-lo)*(overflow/ax.get_window_extent(renderer).width+.08))
    from matplotlib.text import Text
    fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height();bad=[]
    for text in fig.findobj(match=Text):
        if not text.get_visible() or not text.get_text().strip():continue
        b=text.get_window_extent(renderer)
        if b.width>0 and (b.x0<-.8 or b.y0<-.8 or b.x1>w+.8 or b.y1>h+.8):bad.append({'Text':text.get_text(),'Bounds':[b.x0,b.y0,b.x1,b.y1]})
    need(not bad,'Waterfall layout still exceeds canvas: '+json.dumps(bad,ensure_ascii=False))
    exports=_strict_export(fig,folder,name);audit={'Case_Code':Path(folder).name,'All_Text_Within_Canvas':True,'Endpoint_Layout_Iterations':iterations,'Canvas_Inches':fig.get_size_inches().tolist(),'Signed_Values_Or_Tolerances_Changed':False,'Export_Pins':exports};LAYOUT_AUDIT.append(audit)
    folder=Path(folder)
    if folder.parent.name=='figures' and folder.parent.parent.name=='publication':put(folder.parents[2]/'reports/figure_layout'/(folder.name+'.json'),audit)
    return exports

def plot_case(c,case,cc,folder):
    import matplotlib.pyplot as plt
    before=set(plt.get_fignums())
    settings={'font.family':'DejaVu Sans','font.size':8,'font.weight':'normal','xtick.labelsize':7,'ytick.labelsize':8,'axes.labelsize':8,'axes.titlesize':9,'figure.autolayout':False,'figure.constrained_layout.use':False,'savefig.bbox':None}
    try:
        with plt.rc_context(settings):return _original_case_plot(c,case,cc,folder)
    finally:
        for n in set(plt.get_fignums())-before:plt.close(n)
