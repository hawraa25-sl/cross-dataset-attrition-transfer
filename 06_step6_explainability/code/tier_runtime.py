"""Frozen-v6 tiers from saved metrics and stability only; standard library."""
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict,Counter
import csv,json,hashlib,math,uuid,zipfile,xml.etree.ElementTree as ET,traceback
import sys,platform
from decimal import Decimal
csv.field_size_limit(100000000)
PROCS=['P01','P02','P03','P04','CB01','CB03','CB04','LG01','LG04']
CACHE={}

def need(ok,message):
    if not ok:raise ValueError(message)

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()

def pin(p):p=Path(p);return {'Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size}
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def checked(ref):
    p=Path(ref['Path']);need(p.is_file(),'Required exact file unavailable: '+str(p));sig=(p.stat().st_size,p.stat().st_mtime_ns);key=(str(p),ref['SHA256'])
    if CACHE.get(key)!=sig:need(sha(p)==ref['SHA256'],'SHA256 identity mismatch: '+str(p));CACHE[key]=sig
    return p
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def put(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False)
def table(p,rs,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rs for k in r))
    with Path(p).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows([{k:('' if isinstance(v,float) and not math.isfinite(v) else v) for k,v in r.items()} for r in rs])
def num(x):
    try:v=float(x);return v if math.isfinite(v) else None
    except (ValueError,TypeError):return None
def digest_ids(ids):return hashlib.sha256((json.dumps(ids,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()).hexdigest()
def refs(v):
    if isinstance(v,dict):
        if 'Path' in v and 'SHA256' in v:yield v
        else:
            for x in v.values():yield from refs(x)
    elif isinstance(v,list):
        for x in v:yield from refs(x)

def new_run(config,project,code):
    root=Path(project);need(root.is_dir(),'Mount Drive first: '+str(root))
    out=root/'07_reliability_tiers'/('S6_TIERS_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
    for d in ['reports','results','private','code','rules']:(out/d).mkdir()
    put(out/'Configuration.json',{'Project_Root':str(root),'Settings':config,'Scope':'EXPLANATION_RELIABILITY_TIERS_ONLY','Step6_Overall':'OPEN'})
    (out/'code/tier_runtime.py').write_text(code,encoding='utf-8')
    put(out/'reports/Tier_Environment_Record.json',{'Python':sys.version,'Executable':sys.executable,'Platform':platform.platform(),'Dependencies':'Python standard library only; no model/SHAP libraries imported','Frozen_Inference_Environment_Modified':False,'AP_Difference_Boundary':'Decimal arithmetic on saved numeric representations; no tolerance widening'})
    print('NEW TIER RUN:',out);return out

def bind(out,closure_path=None):
    out=Path(out);config=read(out/'Configuration.json');c=config['Settings'];root=Path(config['Project_Root']);required=[]
    try:
        base=root/'09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041'
        fp=checked({'Path':str(base/'frozen_package/Step6_Freeze_Receipt.json'),'SHA256':c['Freeze_SHA256']});freeze=read(fp)
        sealp=base/'Step6_v6_FROZEN_PACKAGE.zip.seal.json';seal=read(sealp);zp=checked({'Path':str(base/'Step6_v6_FROZEN_PACKAGE.zip'),'SHA256':seal['ZIP_SHA256']})
        need(freeze['Status']=='FROZEN' and seal['Freeze_Receipt_SHA256']==c['Freeze_SHA256'] and seal['Status']=='COMMITTED_VERIFIED_FROZEN_PACKAGE','Frozen seal/status differs')
        required += [pin(fp),pin(sealp),pin(zp)]
        with zipfile.ZipFile(zp) as z:
            need(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,'Frozen archive invalid or duplicate members')
            need(z.read('Step6_Freeze_Receipt.json')==fp.read_bytes(),'Packaged receipt differs')
            raw=z.read('Step6_Frozen_Package_Inventory.json');need(hashlib.sha256(raw).hexdigest()==seal['Inventory_SHA256'],'Frozen inventory differs');iv=json.loads(raw)
            need(set(z.namelist())=={r['File'] for r in iv['Files']}|{'Step6_Frozen_Package_Inventory.json'},'Frozen member coverage differs')
            for r in iv['Files']:need(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen member changed: '+r['File'])
            need(len(freeze['Frozen_Official_Files'])==7,'Frozen plan/six registers not seven files')
            expected={r['File']:r['SHA256'] for r in c['Frozen_File_Identities']};snap={}
            for name,expected_hash in expected.items():
                member='accepted_v6_snapshot/'+name;raw=z.read(member);need(hashlib.sha256(raw).hexdigest()==expected_hash,'Reviewed rule file differs: '+name);snap[name]=raw
            settings=json.loads(snap['Step6_Accepted_Design_Settings_v6.json']);need(settings['Tier']==c['Tier_Settings'],'Frozen tier settings differ')
            modelname=next(n for n in snap if 'Explanation_Experiment_Register' in n);models=list(csv.DictReader(__import__('io').StringIO(snap[modelname].decode('utf-8-sig'))));chosen=[m for m in models if m['Included_For_Explanations']=='TRUE'];outer=[m for m in chosen if m['Fit_Scope']=='OUTER_SOURCE_REFIT'];full=[m for m in chosen if m['Fit_Scope']=='FULL_SOURCE']
            verifyname=next(n for n in snap if 'Verification_Plan' in n);vr=list(csv.DictReader(__import__('io').StringIO(snap[verifyname].decode('utf-8-sig'))));tierchecks=[r for r in vr if r['Check_ID'].startswith('TIER_')]
            need(len(outer)==135 and len(full)==13 and len({m['Fitting_Unit_ID'] for m in chosen})==148,'Frozen retained coverage differs')
            need({r['Check_ID'] for r in tierchecks}=={'TIER_'+p for p in PROCS},'Frozen tier procedure universe differs')
            need(all(m['Tier_Applicability']=='MATCHED_OUTER_ONLY' for m in outer) and all(m['Tier_Applicability']=='NOT_APPLICABLE_NO_MATCHED_HELD_OUT' for m in full),'Frozen tier applicability differs')
            docname=next(n for n in snap if n.endswith('.docx'));doc=ET.fromstring(zipfile.ZipFile(__import__('io').BytesIO(snap[docname])).read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};ps=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in doc.findall('.//w:p',ns)]
            for r in c['Plan_Rule_Paragraphs']:need(ps[r['Paragraph_1_Based']-1]==r['Exact_Wording'],'Frozen tier wording differs')
        candidates=[Path(closure_path)] if closure_path else sorted((root/'06_stability/researcher_decisions').glob('LR_ADMINISTRATIVE_CLOSURE_v*_*'+'/Researcher_Administrative_Closure_Receipt.json'))
        matches=[p for p in candidates if p.is_file() and sha(p)==c['Closure_SHA256']];need(len(matches)==1,'Exact closure SHA256 not found uniquely in bounded administrative-closure folders; set CLOSURE_PATH to the exact file if needed')
        cp=checked({'Path':str(matches[0]),'SHA256':c['Closure_SHA256']});closure=read(cp)
        need(closure['Run_ID']==c['Stability_Run'] and closure['Researcher_Administrative_Batch_Closed'] is True and closure['All_Other_Mandatory_Checks_Pass'] is True,'Researcher administrative closure not recorded for exact run')
        need(closure['Formal_Metric_Status']=='NOT VERIFIED' and closure['Sign_Change_Count'] is None and closure['Original_v6_Outcome_Modified'] is False and closure['Step6_Overall']=='OPEN','Recorded status separation differs')
        required.append(pin(cp));original=read(checked(closure['Original_Receipt']));required.append(closure['Original_Receipt'])
        need(original['Status']==closure['Formal_Frozen_v6_Verification_Outcome'],'Original v6 outcome differs')
        invpath=checked(original['Output_Inventory']);required.append(original['Output_Inventory']);run=root/'06_stability'/c['Stability_Run'];inv=rows(invpath);mapped={r['Relative_Path']:r for r in inv}
        def saved(rel):
            need(rel in mapped,'Required saved tier input absent from stability inventory: '+rel);p=checked({'Path':str(run/rel),'SHA256':mapped[rel]['SHA256']});required.append(pin(p));return p
        records=read(saved('private/Records.json'));pairs=rows(saved('results/Step6_Outer_Unit_Stability.csv'));cis=saved('results/Step6_Conditional_Employee_Bootstrap.csv');direction=saved('results/Step6_Direction_Details.csv')
        need(len(pairs)==len({r['Unit'] for r in pairs})==135,'Saved stability coverage not distinct135')
        need(set(records)=={m['Fitting_Unit_ID'] for m in chosen},'Frozen/stability retained unit sets differ')
        frozen_by={m['Fitting_Unit_ID']:m for m in chosen}
        for uid,r in records.items():
            need(r['Model']==frozen_by[uid],'Stability/frozen model record differs: '+uid)
        metric_sources={};unavailable=[]
        for kind,ref in c['Performance_Sources'].items():
            p=Path(ref['Path'])
            if not p.is_file():unavailable.append({'Kind':kind,'Path':str(p),'Reason':'Required saved evidence unavailable' if kind=='Metrics' else 'Supporting saved evidence unavailable'});continue
            checked(ref);metric_sources[kind]=str(p);required.append(pin(p))
        state={'Status':'PASS','Freeze':pin(fp),'Closure':pin(cp),'Preserved_Statuses':{'Stability_Administrative_Status':closure['Administrative_Status_Text'],'Original_v6_Verification_Outcome':original['Status'],'LR_Sign_Change_Count':None,'LR_Formal_Metric_Status':'NOT VERIFIED'},
            'Stability_Run':str(run),'Records':str(run/'private/Records.json'),'Pairs':str(run/'results/Step6_Outer_Unit_Stability.csv'),'Stability_Intervals':str(cis),'Direction_Details':str(direction),'Performance_Sources':metric_sources,'Unavailable_Performance_Sources':unavailable,
            'Required_Pins':required,'Outer_Units':135,'Eligible_Assessments':270,'Full_Source_Not_Applicable':13,'Frozen_Files':c['Frozen_File_Identities']}
        put(out/'private/Frozen_Eligible_Models.json',chosen);put(out/'rules/Frozen_Tier_Settings.json',settings['Tier']);put(out/'rules/Frozen_Tier_Paragraphs.json',c['Plan_Rule_Paragraphs']);table(out/'rules/Frozen_Tier_Verification_Rules.csv',tierchecks)
        put(out/'reports/Input_Binding.json',state)
        print('INPUT BINDING: PASS; eligible assessments=270; full-source exclusions=13')
        print('THREE PRESERVED STATUSES:',state['Preserved_Statuses'])
        print('RULE LOCATION:',c['Rule_Locator_Note'])
        for r in c['Plan_Rule_Paragraphs']:print(r['Exact_Wording'])
        print('FROZEN NUMERICAL SETTINGS:',json.dumps(settings['Tier'],indent=2))
        if unavailable:print('UNAVAILABLE SAVED EVIDENCE:',unavailable)
        print('RULES DISPLAYED. Run assessment cell next; no tiers assigned yet.');return state
    except Exception as e:
        put(out/'reports/Binding_FAILURE.json',{'Status':'FAIL','Reason':str(e),'Step6_Overall':'OPEN'});raise

def classify(technical,values,reasons,t):
    # Missingness has precedence over every Tier3 trigger.
    if not technical:return 'NOT_TECHNICALLY_VERIFIED',None,'Required explanation technical checks failed or are unavailable.'
    required=['AP','Prevalence','ROC_AUC','Calibration_Slope','Selection_Rate','SPEARMAN_RANK','KENDALL_TAUB','DIRECTION_AGREEMENT']
    missing=[k for k in required if values.get(k) is None]
    if missing:return 'TIER_NOT_ASSIGNED_INSUFFICIENT_EVIDENCE',None,'Required evidence unavailable: '+', '.join(k+' ('+reasons.get(k,'undefined')+')' for k in missing)+'.'
    v=values;delta=Decimal(str(v['AP']))-Decimal(str(v['Prevalence']));triggers=[]
    for ok,label in [(delta<=Decimal(str(t['AP_Margin_Strict_Min'])),'AP minus prevalence ≤0.02'),(v['ROC_AUC']<=t['Tier3_AUC_Max'],'ROC-AUC ≤0.50'),(v['Calibration_Slope']<=t['Tier3_Calibration_Slope_Max'],'calibration slope ≤0'),(v['Selection_Rate']<=t['Decision_Rate_Low_Max'],'positive decision rate ≤0.01'),(v['Selection_Rate']>=t['Decision_Rate_High_Min'],'positive decision rate ≥0.99')]:
        if ok:triggers.append(label)
    if triggers:return 'TIER_3',3,'Diagnostic only: '+ '; '.join(triggers)+'.'
    limitations=[]
    for ok,label in [(v['ROC_AUC']>=t['Tier1_AUC_Min'],'ROC-AUC <0.55'),(t['Tier1_Calibration_Slope_Min']<=v['Calibration_Slope']<=t['Tier1_Calibration_Slope_Max'],'positive calibration slope outside [0.50,1.50]'),(v['SPEARMAN_RANK']>=t['Tier1_Spearman_Min'],'rank Spearman <0.70'),(v['KENDALL_TAUB']>=t['Tier1_TauB_Min'],'Kendall tau-b <0.50'),(v['DIRECTION_AGREEMENT']>=t['Tier1_Direction_Agreement_Min'],'attribution-direction agreement <0.80')]:
        if not ok:limitations.append(label)
    if limitations:return 'TIER_2',2,'Limited or mixed descriptive support: '+'; '.join(limitations)+'.'
    return 'TIER_1',1,'All frozen Tier1 point-estimate conditions met for this saved fit; retrospective descriptive support only.'

def metric_group(allrows,model,pop):
    uid=model['Fitting_Unit_ID'];spop='SOURCE_HELDOUT' if pop=='SOURCE_HELD_OUT' else 'EXTERNAL'
    selected=[r for r in allrows if r['Unit_ID']==uid and r['Population']==spop and r['Probability_Stream']=='CALIBRATED']
    if not selected:return None,'No saved calibrated performance rows for '+uid+'/'+pop
    first=selected[0];need(len({r['Metric'] for r in selected})==len(selected),'Duplicate saved performance metric keys: '+uid+'/'+pop)
    for r in selected:
        for k,mk in [('Procedure_ID','Procedure_ID'),('Direction','Direction'),('Source_Target','Source_Target'),('External_Target','External_Target'),('Configuration','Configuration'),('Compensation','Compensation_Representation'),('Fit_Scope','Fit_Scope'),('Repetition','Repetition'),('Outer_Fold','Outer_Fold')]:need(r[k]==model[mk],'Performance identity mismatch: '+uid+'/'+k)
        for k in ['Unique_Employee_N','Positive_N','Prevalence','Transferred_Threshold','Source_Evidence']:need(r[k]==first[k],'Performance metadata varies within assessment: '+uid+'/'+k)
    need(first['Fairness_Branch']=='AWARE','Wrong predictor/fairness branch in principal tier evidence')
    return {r['Metric']:r for r in selected},''

def technical_check(record,required):
    try:
        p=checked(record['Receipt']);required.append(pin(p));r=read(p);need(r==record['Receipt_Data'],'Recorded/live unit receipt differs')
        need(r['Status']=='VERIFIED' and r['Verified_Outputs'] is True and r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS','Required explanation checks not PASS')
        need(r['Unit']==record['Model']['Fitting_Unit_ID'] and r['Model_Container']['SHA256']==record['Model']['Model_Recorded_SHA256'],'Explanation model identity differs')
        folder=Path(record['Folder'])
        for item in r['Outputs']:
            q=(folder/item['File']).resolve();need(q.is_relative_to(folder.resolve()),'Unsafe explanation output path');checked({'Path':str(q),'SHA256':item['SHA256']});required.append(pin(q))
        return True,''
    except Exception as e:return False,str(e)

def prediction_readback(record,pop,group,required):
    first=next(iter(group.values()));ev=json.loads(first['Source_Evidence']);q=record['Request'];uid=q['Unit_ID'];ids=record['Held'] if pop=='SOURCE_HELD_OUT' else record['External']
    need(ev['Source_Train_Order_SHA256']==digest_ids(record['Parents']) and ev['Source_Held_Out_Order_SHA256']==digest_ids(record['Held']),'Performance/source membership digest differs: '+uid)
    need(ev['Master']['SHA256']==q['External']['SHA256'],'Saved performance master belongs to another state: '+uid)
    if q['Kind']=='NL':need(ev['Fitting_Receipt']['SHA256']==q['Fitting_Receipt']['SHA256'],'Fitting receipt differs between performance and explanation')
    else:
        need(ev['Bound_LR_Fit_ID']==uid,'LR performance fit binding differs')
        expected=q['Heldout'] if pop=='SOURCE_HELD_OUT' else q['External_Eligible'];need(ev['Prediction']['SHA256']==expected['SHA256'],'LR evaluation prediction identity differs')
    p=checked(ev['Prediction']);required.append(pin(p));rr=rows(p)
    if q['Kind']=='NL':rr=[r for r in rr if r['Probability_Stream']=='CALIBRATED' and r['Population']==('SOURCE_HELDOUT' if pop=='SOURCE_HELD_OUT' else 'EXTERNAL')];idkey='Row_ID';probkey='Probability';labelkey='Outcome';thresholdkey='Threshold'
    else:idkey='Source_Row_ID' if pop=='SOURCE_HELD_OUT' else 'External_Row_ID';probkey='Calibrated_Probability';labelkey='Observed_Target';thresholdkey='Selected_Source_Threshold'
    # Some inherited joined files label external eligibility explicitly.
    if not rr and q['Kind']=='NL' and pop=='EXTERNAL':rr=[r for r in rows(p) if r['Probability_Stream']=='CALIBRATED' and r['Population']=='EXTERNAL_HR_PRIMARY_ELIGIBLE']
    need(len(rr)==len(ids) and len({r[idkey] for r in rr})==len(rr) and {r[idkey] for r in rr}==set(ids),'Eligible performance employee set differs: '+uid+'/'+pop)
    n=len(rr);pvals=[num(r[probkey]) for r in rr];need(all(v is not None and 0<=v<=1 for v in pvals),'Nonfinite/out-of-range calibrated probability')
    cutoff=num(first['Transferred_Threshold']);need(cutoff is not None,'Saved source threshold unavailable')
    need(all(num(r[thresholdkey])==cutoff for r in rr),'Threshold changed within saved prediction population')
    labels=[num(r[labelkey]) for r in rr] if labelkey in rr[0] else None
    if labels is not None:need(all(v in [0,1] for v in labels) and sum(labels)==int(first['Positive_N']),'Saved target counts differ')
    need(n==int(first['Unique_Employee_N']) and abs(float(first['Prevalence'])-int(first['Positive_N'])/n)<=1e-12,'Saved prevalence/count mismatch')
    rate=sum(v>=cutoff for v in pvals)/n;need(abs(rate-float(group['Selection_Rate']['Estimate']))<=1e-12,'Saved threshold-selection-rate mismatch')
    # Compare each probability to the hash-verified explanation generation agreement table.
    aa=resolve_agreement(record,pop,ids,required);by={r['Row_ID']:float(r['Calibrated_Probability']) for r in aa};need(set(by)==set(ids),'Agreement employee IDs differ')
    atol=q['Component']['ATOL'];rtol=q['Component']['RTOL'];need(all(abs(by[r[idkey]]-float(r[probkey]))<=atol+rtol*abs(float(r[probkey])) for r in rr),'Calibrated prediction scale/state mismatch')
    return {'Threshold':cutoff,'Probability_Range':max(pvals)-min(pvals),'Logits_Finite':all(0<v<1 for v in pvals),'Unique_Employee_N':n,'Positive_N':int(first['Positive_N']),'Reference':pin(p)}

def assess(out):
    out=Path(out);binding=read(out/'reports/Input_Binding.json');need(binding['Status']=='PASS','Binding not PASS');c=read(out/'Configuration.json')['Settings'];t=read(out/'rules/Frozen_Tier_Settings.json')
    for ref in binding['Required_Pins']:checked(ref)
    models=read(out/'private/Frozen_Eligible_Models.json');records=read(binding['Records']);pairs={r['Unit']:r for r in rows(binding['Pairs'])};required=[];audit=[];allrows=rows(binding['Performance_Sources']['Metrics']) if 'Metrics' in binding['Performance_Sources'] else []
    reconstructed=rows(binding['Performance_Sources']['Metric_Reconstruction']) if 'Metric_Reconstruction' in binding['Performance_Sources'] else []
    saved_ci=rows(binding['Stability_Intervals']);ci_index=defaultdict(list)
    for r in saved_ci:
        if r['Bootstrap_Level']=='OUTER_UNIT' and r['Population']=='PAIRED':ci_index[(r['Unit'],r['Metric'])].append(r)
    results=[];criteria=[];support=[];notapp=[]
    for model in models:
        uid=model['Fitting_Unit_ID'];record=records[uid]
        if model['Fit_Scope']!='OUTER_SOURCE_REFIT':notapp.append({'Unit':uid,'Procedure':model['Procedure_ID'],'Direction':model['Direction'],'Configuration':model['Configuration'],'Compensation':model['Compensation_Representation'],'Fit_Scope':model['Fit_Scope'],'Classification':'TIER_NOT_APPLICABLE_FULL_SOURCE_ONLY','Frozen_Applicability':model['Tier_Applicability'],'Reason':'No matched source-held-out outer-refit assessment; no full-source/outer aggregation.'});continue
        pair=pairs[uid]
        for a,b in [('Procedure','Procedure_ID'),('Direction','Direction'),('Configuration','Configuration'),('Source_Target','Source_Target'),('External_Target','External_Target'),('Fit_Scope','Fit_Scope'),('Repetition','Repetition'),('Fold','Outer_Fold')]:need(pair[a]==model[b],'Stability assessment key mismatch '+uid+'/'+a)
        technical,techreason=technical_check(record,required)
        for pop in ['EXTERNAL']:
            base={'Unit':uid,'Procedure':model['Procedure_ID'],'Direction':model['Direction'],'Source_Target':model['Source_Target'],'External_Target':model['External_Target'],'Configuration':model['Configuration'],'Compensation':model['Compensation_Representation'],'Fit_Scope':model['Fit_Scope'],'Repetition':model['Repetition'],'Fold':model['Outer_Fold'],'Population':pop,'Model_SHA256':model['Model_Recorded_SHA256'],'Background_SHA256':record['Receipt_Data']['Background_ID_Order_SHA256']}
            v={k:None for k in ['AP','Prevalence','ROC_AUC','Calibration_Slope','Selection_Rate']};reasons={};group,missing=metric_group(allrows,model,pop);readback={};errors=[]
            if group:
                for k in v:
                    if k=='Prevalence':v[k]=num(next(iter(group.values()))['Prevalence'])
                    elif k in group:v[k]=num(group[k]['Estimate']);reasons[k]=group[k]['Undefined_Reason'] or 'Saved metric undefined'
                    else:reasons[k]='Required metric row missing in saved performance table'
                try:readback=prediction_readback(record,pop,group,required)
                except Exception as e:
                    errors.append(str(e))
                    for k in v:v[k]=None;reasons[k]='Performance identity/readback not verified: '+str(e)
                # Reuse observed independent metric-reconstruction evidence; do not recalculate AP/AUC/slope.
                dataset=next(iter(group.values()))['Dataset_Key']
                for k in ['AP','ROC_AUC','Calibration_Slope']:
                    proof=[r for r in reconstructed if r['Dataset']==dataset and r['Metric']==k]
                    if not proof or not all(r['Status']=='PASS' for r in proof):v[k]=None;reasons[k]='Matching saved metric reconstruction PASS unavailable: '+dataset+'/'+k+' in '+c['Performance_Sources']['Metric_Reconstruction']['Path']
                if readback:
                    if readback['Probability_Range']==0 or not readback['Logits_Finite'] or readback['Positive_N'] in [0,readback['Unique_Employee_N']]:
                        v['Calibration_Slope']=None;reasons['Calibration_Slope']='Frozen rule: constant probabilities, infinite logits, or single-class outcomes make slope unavailable; no clipping or diagnostic fit performed'
                    if readback['Positive_N'] in [0,readback['Unique_Employee_N']]:v['ROC_AUC']=None;reasons['ROC_AUC']='Single-class evaluation outcomes'
                    support.append({**base,'Performance_Evidence':json.dumps(readback['Reference']),'Dataset_Key':dataset,'Unique_Employee_N':readback['Unique_Employee_N'],'Positive_N':readback['Positive_N'],'Source_Selected_Threshold':readback['Threshold'],'Probability_Range':readback['Probability_Range'],'Near_Constant_Probabilities':readback['Probability_Range']<=c['Constant_Probability_Range_Max'],'Threshold_Outside_Probability_Range':readback['Threshold']<0 or readback['Threshold']>1,'Calibration_Source':'Matching saved calibration-slope evidence; no diagnostic fit run'})
            else:
                for k in v:reasons[k]=missing or 'Saved performance source file unavailable'
            for k in ['SPEARMAN_RANK','KENDALL_TAUB','DIRECTION_AGREEMENT']:v[k]=num(pair[k]);reasons[k]=pair.get(k+'_Reason','') or 'Saved same-fit paired stability metric undefined'
            eligible=int(pair['Eligible_Direction_Constructs'])
            if eligible<t['Min_Eligible_Direction_Constructs']:v['DIRECTION_AGREEMENT']=None;reasons['DIRECTION_AGREEMENT']='Only '+str(eligible)+' eligible direction constructs; frozen tier rule requires at least '+str(t['Min_Eligible_Direction_Constructs'])
            for k in ['AP','Prevalence','ROC_AUC','Selection_Rate','DIRECTION_AGREEMENT']:
                if v[k] is not None and not 0<=v[k]<=1:errors.append(k+' outside [0,1]');v[k]=None;reasons[k]='Saved metric outside permitted bounds'
            for k in ['SPEARMAN_RANK','KENDALL_TAUB']:
                if v[k] is not None and not -1<=v[k]<=1:errors.append(k+' outside [-1,1]');v[k]=None;reasons[k]='Saved metric outside permitted bounds'
            cls,tier,reason=classify(technical,v,reasons,t)
            values={**base,**v,'AP_Minus_Population_Prevalence':float(Decimal(str(v['AP']))-Decimal(str(v['Prevalence']))) if v['AP'] is not None and v['Prevalence'] is not None else None,'AP_Divided_By_Population_Prevalence':v['AP']/v['Prevalence'] if v['AP'] is not None and v['Prevalence'] not in [0,None] else None,'Brier':num(group['Brier']['Estimate']) if group and 'Brier' in group else None,
                'Eligible_Direction_Constructs':eligible,'Eligible_Direction_Slots':pair['Eligible_Direction_Slots'],'Jaccard_Descriptive_Only':pair['JACCARD'],'Source_Top_Set':pair['Source_Top_Set_JSON'],'External_Top_Set':pair['External_Top_Set_JSON'],
                'Technical_Checks':'PASS' if technical else 'NOT VERIFIED','Technical_Reason':techreason,'Assigned_Tier':tier,'Classification':cls,'One_Sentence_Reason':reason,'Missing_Evidence_Reasons':json.dumps({k:reasons.get(k,'Unavailable') for k,x in v.items() if x is None}),
                'Use':'DIAGNOSTIC_ONLY_NOT_EMPLOYEE_ADVICE' if tier==3 else 'RETROSPECTIVE_DESCRIPTIVE_ONLY_NOT_EMPLOYEE_ADVICE','LR_Coefficient_Sign_Counts_Used':False,'Constant_Probability_Range_Used_As_Tier_Trigger':False,
                'AP_Margin_Tier3_Cutoff':'<= '+str(t['AP_Margin_Strict_Min']),'Tier1_AUC_Cutoff':'>= '+str(t['Tier1_AUC_Min']),'Tier3_AUC_Cutoff':'<= '+str(t['Tier3_AUC_Max']),'Tier1_Slope_Cutoff':'['+str(t['Tier1_Calibration_Slope_Min'])+', '+str(t['Tier1_Calibration_Slope_Max'])+']','Tier3_Slope_Cutoff':'<= '+str(t['Tier3_Calibration_Slope_Max']),
                'Decision_Rate_Tier3_Cutoff':'<= '+str(t['Decision_Rate_Low_Max'])+' OR >= '+str(t['Decision_Rate_High_Min']),'Tier1_Spearman_Cutoff':'>= '+str(t['Tier1_Spearman_Min']),'Tier1_TauB_Cutoff':'>= '+str(t['Tier1_TauB_Min']),'Tier1_Direction_Cutoff':'>= '+str(t['Tier1_Direction_Agreement_Min'])}
            for metric in ['SPEARMAN_RANK','KENDALL_TAUB','DIRECTION_AGREEMENT']:
                cc=ci_index.get((uid,metric),[]);need(len(cc)<=1,'Duplicate saved stability interval for '+uid+'/'+metric)
                for field in ['Lower_95','Upper_95','Valid_Draws','Status','Reason']:
                    values[metric+'_Saved_CI_'+field]=cc[0][field] if cc else 'UNAVAILABLE' if field=='Status' else 'No same-fit saved interval' if field=='Reason' else ''
            values['Unique_Employee_N']=readback.get('Unique_Employee_N',len(record['Held']) if pop=='SOURCE_HELD_OUT' else len(record['External']))
            values['Positive_N']=readback.get('Positive_N','');values['Source_Selected_Threshold']=readback.get('Threshold','');values['Probability_Range']=readback.get('Probability_Range','')
            warnings=[]
            delta=values['AP_Minus_Population_Prevalence']
            if delta is not None and delta<=t['AP_Margin_Strict_Min']:warnings.append('AP_MINUS_PREVALENCE_LE_0.02')
            if v['ROC_AUC'] is not None and v['ROC_AUC']<=t['Tier3_AUC_Max']:warnings.append('AUC_LE_0.50')
            if v['Calibration_Slope'] is not None and v['Calibration_Slope']<=t['Tier3_Calibration_Slope_Max']:warnings.append('SLOPE_LE_0')
            if v['Selection_Rate'] is not None and (v['Selection_Rate']<=t['Decision_Rate_Low_Max'] or v['Selection_Rate']>=t['Decision_Rate_High_Min']):warnings.append('NEAR_CONSTANT_DECISIONS')
            values['Observed_Weakness_Warnings_JSON']=json.dumps(warnings)
            values['Warnings_Do_Not_Override_Technical_Or_Missing_Precedence']=True
            values['Near_Constant_Probabilities']=readback['Probability_Range']<=c['Constant_Probability_Range_Max'] if readback else ''
            values['Brier_Prevalence_Baseline']='';values['Brier_Baseline_Reason']='Saved matched prevalence-baseline Brier not present in bound per-unit metric rows; not a tier gate and no value invented.'
            results.append(values)
            definitions=[('AP_Minus_Population_Prevalence',values['AP_Minus_Population_Prevalence'],'>0.02 for Tier1; <=0.02 triggers Tier3',lambda x:x>t['AP_Margin_Strict_Min']),('ROC_AUC',v['ROC_AUC'],'>=0.55 for Tier1; <=0.50 triggers Tier3',lambda x:x>=t['Tier1_AUC_Min']),('Calibration_Slope',v['Calibration_Slope'],'[0.50,1.50] for Tier1; <=0 triggers Tier3',lambda x:t['Tier1_Calibration_Slope_Min']<=x<=t['Tier1_Calibration_Slope_Max']),('Selection_Rate',v['Selection_Rate'],'strictly (0.01,0.99); outside triggers Tier3',lambda x:t['Decision_Rate_Low_Max']<x<t['Decision_Rate_High_Min']),('SPEARMAN_RANK',v['SPEARMAN_RANK'],'>=0.70 for Tier1',lambda x:x>=t['Tier1_Spearman_Min']),('KENDALL_TAUB',v['KENDALL_TAUB'],'>=0.50 for Tier1',lambda x:x>=t['Tier1_TauB_Min']),('DIRECTION_AGREEMENT',v['DIRECTION_AGREEMENT'],'>=0.80 and >=2 eligible constructs for Tier1',lambda x:x>=t['Tier1_Direction_Agreement_Min'])]
            for k,value,cutoff,fn in definitions:
                trigger=value is not None and ((k=='AP_Minus_Population_Prevalence' and value<=t['AP_Margin_Strict_Min']) or (k=='ROC_AUC' and value<=t['Tier3_AUC_Max']) or (k=='Calibration_Slope' and value<=t['Tier3_Calibration_Slope_Max']) or (k=='Selection_Rate' and (value<=t['Decision_Rate_Low_Max'] or value>=t['Decision_Rate_High_Min'])))
                criteria.append({**base,'Criterion':k,'Observed_Value':value,'Frozen_Cutoff':cutoff,'Criterion_Outcome':'UNAVAILABLE' if value is None else 'OBSERVED_TIER3_TRIGGER_SUBJECT_TO_PRECEDENCE' if trigger else 'MEETS_TIER1_CONDITION' if fn(value) else 'DOES_NOT_MEET_TIER1_CONDITION','Assigned_Tier':tier,'Classification':cls,'Reason':reasons.get(k,'') if value is None else reason})
            audit.append({**base,'Check':'PERFORMANCE_AND_EXPLANATION_EVIDENCE_JOIN','Status':'FAIL' if errors else 'PASS' if group and readback else 'NOT VERIFIED','Reason':'; '.join(errors) or missing or ('Verified own calibrated predictions and memberships' if readback else 'Required performance readback unavailable')})
        print('ASSESSED',uid,'(source-held-out and external)',flush=True)
    table(out/'results/Step6_Explanation_Reliability_Tiers.csv',results);table(out/'results/Step6_Tier_Criterion_Outcomes.csv',criteria);table(out/'results/Step6_Tier_Performance_Readback.csv',support);table(out/'results/Step6_Tier_Nonapplicable_FullSource.csv',notapp);table(out/'reports/Per_Assessment_Verification.csv',audit)
    # Carry forward intervals verbatim; no confidence intervals are recomputed or used as cutoffs.
    wanted={m['Fitting_Unit_ID'] for m in models if m['Fit_Scope']=='OUTER_SOURCE_REFIT'};cirows=[r for r in rows(binding['Stability_Intervals']) if r['Bootstrap_Level']=='OUTER_UNIT' and r['Unit'] in wanted and r['Metric'] in ['SPEARMAN_RANK','KENDALL_TAUB','DIRECTION_AGREEMENT']];table(out/'results/Step6_Tier_Stability_Intervals_Saved.csv',cirows)
    if 'Performance_Intervals' in binding['Performance_Sources']:
        pp=Path(binding['Performance_Sources']['Performance_Intervals']);(out/'results/Supporting_Performance_Intervals_Saved.csv').write_bytes(pp.read_bytes())
    summary=Counter((r['Procedure'],r['Population'],r['Repetition'],r['Classification']) for r in results);table(out/'results/Step6_Tier_Counts_By_Procedure_Population_Repetition.csv',[{'Procedure':k[0],'Population':k[1],'Repetition':k[2],'Classification':k[3],'Count':n,'Independent_Studies':False} for k,n in sorted(summary.items())])
    put(out/'reports/Assessment_Evidence_Pins.json',{'Files':list({(r['Path'],r['SHA256']):r for r in required}.values())})
    print('TIER ASSESSMENT SAVED. Run verification/readback cell next.');return {'Rows':len(results),'Full_Source_Not_Applicable':len(notapp)}

def finish(out):
    out=Path(out);b=read(out/'reports/Input_Binding.json');c=read(out/'Configuration.json')['Settings'];t=read(out/'rules/Frozen_Tier_Settings.json')
    for ref in b['Required_Pins']+read(out/'reports/Assessment_Evidence_Pins.json')['Files']:checked(ref)
    rs=rows(out/'results/Step6_Explanation_Reliability_Tiers.csv');criteria=rows(out/'results/Step6_Tier_Criterion_Outcomes.csv');na=rows(out/'results/Step6_Tier_Nonapplicable_FullSource.csv');audit=rows(out/'reports/Per_Assessment_Verification.csv');checks=[]
    def check(key,ok,why):checks.append({'Check_ID':key,'Status':'PASS' if ok else 'FAIL','Reason':why})
    check('ELIGIBLE_ASSESSMENTS_270',len(rs)==270 and len({(r['Unit'],r['Population']) for r in rs})==270,'135 outer fits times two populations, without averaging tiers')
    check('THIRTY_PER_PROCEDURE',Counter(r['Procedure'] for r in rs)==Counter({p:30 for p in PROCS}),'Each procedure has15 source-heldout and15 external assessments')
    check('FULL_SOURCE_SEPARATE_13',len(na)==13 and len({r['Unit'] for r in na})==13,'No tiers assigned to full-source units')
    check('CRITERIA_GRAIN',len(criteria)==270*7 and len({(r['Unit'],r['Population'],r['Criterion']) for r in criteria})==270*7,'One long-form observed value/cutoff/outcome per criterion')
    replay=True
    for r in rs:
        v={k:num(r[k]) for k in ['AP','Prevalence','ROC_AUC','Calibration_Slope','Selection_Rate','SPEARMAN_RANK','KENDALL_TAUB','DIRECTION_AGREEMENT']};classification,tier,_=classify(r['Technical_Checks']=='PASS',v,json.loads(r['Missing_Evidence_Reasons']),t)
        replay &= classification==r['Classification'] and (str(tier) if tier else '')==r['Assigned_Tier']
    check('FROZEN_PRECEDENCE_READBACK',replay,'Replay classification from saved tier inputs only, not stability or predictions')
    check('LR_COEFFICIENT_GAP_NOT_USED',all(r['LR_Coefficient_Sign_Counts_Used']=='False' for r in rs),'Undefined coefficient Sign_Change_Count is not an attribution-direction measure')
    check('JOIN_CHECKS_NO_FAIL',all(r['Status']!='FAIL' for r in audit),'Identity/readback discrepancies remain explicit; no false verified tiers')
    check('PRESERVED_THREE_STATUSES',b['Preserved_Statuses']['LR_Formal_Metric_Status']=='NOT VERIFIED' and b['Preserved_Statuses']['LR_Sign_Change_Count'] is None,'Administrative closure distinct from formal v6 outcome and undefined metric')
    table(out/'reports/Step6_Tier_Verification_Report.csv',checks)
    errors=[r for r in checks if r['Status']=='FAIL'];unassigned=Counter(r['Classification'] for r in rs if not r['Assigned_Tier'])
    inventory=[{'Relative_Path':str(p.relative_to(out)).replace('\\','/'),'SHA256':sha(p),'Bytes':p.stat().st_size} for p in sorted(out.rglob('*')) if p.is_file()];table(out/'reports/Step6_Tier_Output_Inventory.csv',inventory)
    receipt={'Run_ID':out.name,'Scope':'STEP6_EXPLANATION_RELIABILITY_TIERS_ONLY','Tier_Assessment_Complete':not errors,'Status':'ASSESSMENT_COMPLETE_WITH_UNASSIGNED' if not errors and unassigned else 'ASSESSMENT_COMPLETE' if not errors else 'ASSESSMENT_INCOMPLETE_INPUT_OR_VERIFICATION_FAILURE',
        'Preserved_Statuses':b['Preserved_Statuses'],'Step6_Overall':'OPEN','Frozen_Receipt':b['Freeze'],'Researcher_Closure_Receipt':b['Closure'],'Eligible_Assessments':len(rs),'Full_Source_Not_Applicable':len(na),'Unassigned_Classification_Counts':dict(unassigned),'Tier_Counts':dict(Counter(r['Classification'] for r in rs)),
        'Assessment_Level':'One saved outer refit x evaluation population with same-fit paired stability','Tiers_Averaged':False,'Missing_Input_Handling':'Frozen missing-evidence rule; no automatic numeric tier','Unavailable_Performance_Sources':b['Unavailable_Performance_Sources'],'Interpretation':'Retrospective descriptive research conventions. Weak-model explanations are diagnostic, never employee advice.',
        'New_Predictive_Model_Fits':0,'New_Calibration_Diagnostic_Fits':0,'New_Explanations':0,'Stability_Recalculated':False,'Employee_Cases_Selected':False,'Domain_Classifier_Run':False,
        'Tier_Table':pin(out/'results/Step6_Explanation_Reliability_Tiers.csv'),'Criterion_Table':pin(out/'results/Step6_Tier_Criterion_Outcomes.csv'),'Verification_Report':pin(out/'reports/Step6_Tier_Verification_Report.csv'),'Output_Inventory':pin(out/'reports/Step6_Tier_Output_Inventory.csv'),'Failures':errors,'Exact_Run_Folder':str(out)}
    p=out/'reports/Step6_Explanation_Reliability_Tier_Receipt.json';receipt['Receipt_Path']=str(p);put(p,receipt)
    print('FINAL TIER ASSESSMENT:',receipt['Status']);print('CLASSIFICATIONS:',receipt['Tier_Counts']);print('UNASSIGNED:',dict(unassigned));print('PRESERVED STATUSES:',b['Preserved_Statuses']);print('STEP6 OVERALL: OPEN')
    print('TIER TABLE:',receipt['Tier_Table']['Path']);print('VERIFICATION REPORT:',receipt['Verification_Report']['Path']);print('EXACT RECEIPT:',p);print('RECEIPT SHA256:',sha(p));print('OUTPUT RUN:',out);return receipt


RESOLUTION_AUDIT=[]
def resolve_agreement(record,pop,ids,required):
    receipt_path=checked(record['Receipt']);r=read(receipt_path)
    need(r==record['Receipt_Data'] and r['Status']=='VERIFIED','Live unit receipt not identical to saved verified receipt')
    need(r['Unit']==record['Model']['Fitting_Unit_ID'] and r['Model_Container']['SHA256']==record['Model']['Model_Recorded_SHA256'],'Fitted-state identity differs')
    need(record['Model']['Positive_Class']=='1' and r['Raw_Scale']=='POSITIVE_ATTRITION_CLASS_MARGIN','Positive class/raw-component convention differs')
    folder=Path(record['Folder']);matched=[];ignored=[]
    for item in r['Outputs']:
        if not item['File'].endswith('_Prediction_Agreement.csv'):continue
        p=(folder/item['File']).resolve();need(p.is_relative_to(folder.resolve()),'Receipt member escapes unit folder')
        checked({'Path':str(p),'SHA256':item['SHA256']});required.append(pin(p));aa=rows(p)
        need(aa and {'Row_ID','Calibrated_Probability','Final_Base_Raw_Margin','Final_Base_Probability'}<=set(aa[0]),'Recorded agreement schema unsupported: '+str(p))
        observed=[x['Row_ID'] for x in aa];need(len(observed)==len(set(observed)),'Duplicate employee in recorded agreement file')
        if set(observed)!=set(ids):ignored.append({'File':item['File'],'Reason':'Different registered employee population','Rows':len(observed)});continue
        need(observed==ids,'Saved agreement order differs from registered external employee order: '+str(p))
        for x in aa:
            need(all(num(x[k]) is not None for k in ['Calibrated_Probability','Final_Base_Raw_Margin','Final_Base_Probability']),'Nonfinite recorded prediction agreement')
            need(0<=float(x['Calibrated_Probability'])<=1 and 0<=float(x['Final_Base_Probability'])<=1,'Probability outside[0,1]')
        matched.append((p,aa,item))
    need(matched,'No receipt-listed, hash-verified prediction-agreement artifact matches exact external IDs and schema for '+r['Unit'])
    q=record['Request'];atol=q['Component']['ATOL'];rtol=q['Component']['RTOL'];ref={x['Row_ID']:x for x in matched[0][1]};maxdiff=0.
    for p,aa,item in matched:
        for x in aa:
            for key in ['Calibrated_Probability','Final_Base_Raw_Margin','Final_Base_Probability']:
                a=float(x[key]);b=float(ref[x['Row_ID']][key]);d=abs(a-b);maxdiff=max(maxdiff,d)
                need(d<=atol+rtol*abs(b),'Multiple receipt-listed agreement sources disagree: '+r['Unit']+'/'+key)
    RESOLUTION_AUDIT.append({'Unit':r['Unit'],'Procedure':record['Model']['Procedure_ID'],'Family':record['Model']['Model_Family'],'Repetition':record['Model']['Repetition'],'Fold':record['Model']['Outer_Fold'],'Direction':record['Model']['Direction'],'Configuration':record['Model']['Configuration'],'Compensation':record['Model']['Compensation_Representation'],'Fit_Scope':record['Model']['Fit_Scope'],
        'Population':pop,'External_Unique_N':len(ids),'External_Employee_ID_Order_SHA256':digest_ids(ids),'Employee_ID_Check':'Exact registered unique membership and row order matched','Model_Container':r['Model_Container'],'Positive_Class':1,'Compared_Performance_Scale':'CALIBRATED_PROBABILITY','Explanation_Scale_Kept_Separate':'POSITIVE_ATTRITION_CLASS_MARGIN',
        'Matched_Artifacts':[{'Reference':pin(p),'Recorded_SHA256':item['SHA256'],'Columns':list(aa[0]),'Rows':len(aa)} for p,aa,item in matched],'Ignored_Other_Populations':ignored,'All_Matching_Artifacts_Agree':True,'Maximum_Matching_Artifact_Difference':maxdiff,'Frozen_ATOL':atol,'Frozen_RTOL':rtol,'Selection_Policy':'Use all receipt-listed matching artifacts; require agreement, not filename similarity or newest version','Status':'PASS'})
    return matched[0][1]
