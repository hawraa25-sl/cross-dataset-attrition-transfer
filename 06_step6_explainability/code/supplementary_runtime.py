"""S1–S5 saved-result figures only. No fitting, SHAP, ranks or scientific metrics."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
from decimal import Decimal
import csv,json,hashlib,math,types,zipfile,io,uuid,sys,platform
csv.field_size_limit(100000000)
NAMES={'S1':'Fig_S1_Importance_Shares','S2':'Fig_S2_Attribution_Direction_Agreement','S3':'Fig_S3_Top_Set_Frequency','S4':'Fig_S4_Matched_Family_Importance_Shares','S5':'Fig_S5_Compensation_Representation'}
EXPECTED={'IBM|STRICT':['P01','CB01','LG01'],'IBM|EXPANDED':['P02'],'HR_PRIMARY|STRICT':['P03','CB03'],'HR_PRIMARY|EXPANDED':['P04','CB04','LG04']}
REPS=['SOURCE_RANK','RAW_MONTHLY','TRANSDUCTIVE_PERCENTILE']

def require(ok,message):
    if not ok:raise ValueError(message)
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def integer(s):
    n=Decimal(str(s));require(n.is_finite() and n==n.to_integral_value(),'Noninteger recorded count: '+str(s));return int(n)
def finite(s):
    if s=='':return None
    v=float(s);require(math.isfinite(v),'Nonfinite stored plotting value: '+str(s));return v
def same(a,b):return finite(a)==finite(b)

def start(config,project='/content/drive/MyDrive/Step6_Project',code=None):
    root=Path(project);main=root/'10_reports'/config['Main_Run'];rp=main/'reports/Step6_Figure_Production_Receipt.json'
    require(rp.is_file() and digest(rp)==config['Main_Receipt_SHA256'],'Exact main-figure handoff receipt missing or SHA256 differs: '+str(rp));mr=json.loads(rp.read_bytes());require(mr['Figure_Production_Complete'] is True,'Main figures are not recorded complete')
    ip=Path(mr['Output_Inventory']['Path']);require(digest(ip)==mr['Output_Inventory']['SHA256'],'Main-figure inventory hash differs')
    with ip.open(encoding='utf-8-sig',newline='') as f:inv=list(csv.DictReader(f))
    indexed={r['Relative_Path']:r for r in inv};helper=main/'code/figure_runtime.py';require('code/figure_runtime.py' in indexed and digest(helper)==indexed['code/figure_runtime.py']['SHA256'],'Exact verified main-figure helper unavailable')
    H=types.ModuleType('verified_main_figure_helpers');exec(compile(helper.read_text(encoding='utf-8'),str(helper),'exec'),H.__dict__)
    # Only helper functions are loaded. Main drawing functions are never called.
    for r in inv:
        p=(main/r['Relative_Path']).resolve();require(p.is_relative_to(main.resolve()),'Main inventory path escapes run');H.checked({'Path':str(p),'SHA256':r['SHA256']})
    out=root/'10_reports'/('S6_SUPPLEMENTARY_FIGURES_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
    for d in ['reports','private','code']:(out/d).mkdir()
    if code is not None:(out/'code/supplementary_runtime.py').write_text(code,encoding='utf-8')
    H.put(out/'Configuration.json',{'Project_Root':str(root),'Settings':config,'Scope':'SAVED_RESULTS_SUPPLEMENTARY_FIGURE_PRODUCTION_ONLY'})
    H.put(out/'reports/Main_Figure_Preservation_Bindings.json',{'Receipt':H.pin(rp),'Inventory':H.pin(ip),'Files':[{'Path':str(main/r['Relative_Path']),'SHA256':r['SHA256']} for r in inv]})
    c={'H':H,'Out':out,'Root':root,'Main':main,'Main_Receipt':mr,'Config':config,'Sources':{},'Pins':[H.pin(rp),H.pin(ip),H.pin(helper)],'Data':{},'Status':{s:{'Status':'NOT RUN'} for s in NAMES},'Manifest':[]}
    print('NEW SUPPLEMENTARY FIGURE RUN:',out);return c

def bind(c):
    H=c['H'];root=c['Root'];out=c['Out'];cfg=c['Config'];main=c['Main'];mr=c['Main_Receipt']
    try:
        for p in mr['Input_Pins']:H.checked(p)
        fbase=root/'09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041';fp=H.checked({'Path':str(fbase/'frozen_package/Step6_Freeze_Receipt.json'),'SHA256':cfg['Freeze_SHA256']});fr=H.read(fp);seal=H.read(fbase/'Step6_v6_FROZEN_PACKAGE.zip.seal.json');zp=H.checked({'Path':str(fbase/'Step6_v6_FROZEN_PACKAGE.zip'),'SHA256':seal['ZIP_SHA256']});require(fr['Status']=='FROZEN' and seal['Freeze_Receipt_SHA256']==cfg['Freeze_SHA256'],'Frozen v6 receipt/seal differs')
        c['Pins'] += [H.pin(fp),H.pin(zp),H.pin(fbase/'Step6_v6_FROZEN_PACKAGE.zip.seal.json')]
        with zipfile.ZipFile(zp) as z:
            require(z.testzip() is None,'Frozen package corrupted');raw=z.read('Step6_Frozen_Package_Inventory.json');require(hashlib.sha256(raw).hexdigest()==seal['Inventory_SHA256'],'Frozen inventory mismatch')
            for r in json.loads(raw)['Files']:require(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen file mismatch: '+r['File'])
            refs=fr['Frozen_Official_Files'];require(len(refs)==7,'Frozen plan and six registers not7')
            for r in refs:require(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Official register mismatch')
            model_member=next(r['File'] for r in refs if 'Explanation_Experiment_Register' in r['File']);models=list(csv.DictReader(io.StringIO(z.read(model_member).decode('utf-8-sig'))));metric_member=next(r['File'] for r in refs if 'Stability_Metric_Register' in r['File']);metrics=list(csv.DictReader(io.StringIO(z.read(metric_member).decode('utf-8-sig'))));c['Metrics']={r['Metric_ID']:r for r in metrics}
        active=[r for r in models if r['Included_For_Explanations']=='TRUE'];outer=[r for r in active if r['Fit_Scope']=='OUTER_SOURCE_REFIT'];require(len(outer)==135 and {r['Procedure_ID'] for r in outer}==set(cfg['Expected_Procedures']),'Outer register scope differs')
        metadata=H.read(main/'private/Procedure_Display_Metadata.json');order=metadata['Order'];c['Meta']=metadata;c['Models']={r['Fitting_Unit_ID']:r for r in active};c['Outer']=outer
        require(set(order)==set(cfg['Expected_Procedures']) and order==sorted(order,key=lambda p:H.model_order(metadata['Procedures'][p])),'Main figure ordering differs from registered direction/configuration/family order')
        for p in order:
            mm=[r for r in outer if r['Procedure_ID']==p];require(len(mm)==15,'Registered outer count differs: '+p)
            for r in mm:
                for k in ['Model_Family','Direction','Source_Cohort','External_Cohort','Configuration','Source_Target','External_Target','Constructs_JSON','Compensation_Representation']:require(r[k]==metadata['Procedures'][p][k],'Main display metadata/frozen register mismatch: '+p+'/'+k)
        actual={k:[p for p in order if metadata['Procedures'][p]['Source_Cohort']+'|'+metadata['Procedures'][p]['Configuration']==k] for k in EXPECTED};require(actual==EXPECTED,'S4 registered family coverage differs: '+str(actual));c['Coverage_Matrix']=actual
        mapping=H.rows(main/'Construct_Display_Label_Mapping.csv');require({r['Stored_Construct_ID']:r['Display_Label'] for r in mapping}==H.CONSTRUCTS,'Verified construct display labels differ');c['Mapping']=mapping;(out/'Construct_Display_Label_Mapping.csv').write_bytes((main/'Construct_Display_Label_Mapping.csv').read_bytes());H.put(out/'private/Verified_Display_Metadata.json',metadata)
        # Preserve administrative and formal statuses without using coefficients for S2.
        tierpins=[p for p in mr['Input_Pins'] if p['Path'].endswith('/reports/Step6_Explanation_Reliability_Tier_Receipt.json')];require(len(tierpins)==1,'Exact tier-status dependency not unique in main handoff');tr=H.read(H.checked(tierpins[0]));statuses=tr['Preserved_Statuses'];require(statuses['LR_Sign_Change_Count'] is None and statuses['LR_Formal_Metric_Status']=='NOT VERIFIED','Formal coefficient caveat differs');c['Preserved_Statuses']=statuses;c['Pins'].append(tierpins[0])
        sbase=root/'06_stability'/cfg['Stability_Run'];srp=sbase/'reports/Step6_Stability_Completion_Receipt.json';pinned=[p for p in mr['Input_Pins'] if Path(p['Path'])==srp];require(len(pinned)==1,'Exact stability receipt not bound by main handoff');sr=H.read(H.checked(pinned[0]));ip=H.checked(sr['Output_Inventory']);c['Inventory']={r['Relative_Path']:r for r in H.rows(ip)};c['Stability']=sbase;c['Pins'] += [pinned[0],H.pin(ip)]
        c['Binding_Common']='PASS';H.put(out/'reports/Common_Input_Binding.json',{'Status':'PASS','Frozen_Model_Register_Member':model_member,'Frozen_Metric_Register_Member':metric_member,'Preserved_Three_Statuses':statuses,'Coverage_Matrix':actual,'Input_Pins':c['Pins'],'No_Main_Figure_Execution':True})
    except Exception as e:
        c['Binding_Common']='FAIL';c['Common_Error']=str(e);H.put(out/'reports/Common_Input_Binding.json',{'Status':'FAIL','Exact_Reason':str(e)});print('COMMON BINDING FAILED:',e);return c
    for figure,fn in [('S1',prepare_shares),('S2',prepare_directions),('S3',prepare_frequency),('S4',prepare_families),('S5',prepare_compensation)]:
        try:fn(c);c['Status'][figure]={'Status':'BOUND','Reason':''}
        except Exception as e:c['Status'][figure]={'Status':'FAIL','Reason':type(e).__name__+': '+str(e)}
    H.table(out/'reports/Input_Manifest.csv',c['Manifest']);H.put(out/'reports/Per_Figure_Input_Binding.json',c['Status']);H.put(out/'reports/Actual_Source_Schemas.json',c.get('Schemas',{}))
    print('SHORT INPUT MANIFEST:')
    for r in c['Manifest']:print(r['Figure'],r['File'],r['SHA256'],'FILTER:',r['Filter'],'SELECTED:',r['Selected_Rows'])
    print('INPUT STATUS:',c['Status']);return c

def source(c,name):
    if name in c['Sources']:return c['Sources'][name]
    rel='private/'+name if name.endswith('.json') else 'results/'+name;require(rel in c['Inventory'],'Exact saved inventory row missing: '+rel);r=c['Inventory'][rel];p=c['H'].checked({'Path':str(c['Stability']/rel),'SHA256':r['SHA256']});v=c['H'].read(p) if name.endswith('.json') else c['H'].rows(p);c['Sources'][name]=(p,v);c['Pins'].append(c['H'].pin(p))
    if not name.endswith('.json'):
        schema={'Columns':list(v[0]) if v else [],'Rows':len(v),'Level_Labels':dict(Counter(r['Level'] for r in v)) if v and 'Level' in v[0] else {},'Fit_Scope_Labels':dict(Counter(r['Fit_Scope'] for r in v)) if v and 'Fit_Scope' in v[0] else {}}
        c.setdefault('Schemas',{})[name]=schema;print('ACTUAL SCHEMA:',name,schema)
    return p,v
def manifest(c,figure,p,n,filt):c['Manifest'].append({'Figure':figure,'File':str(p),'SHA256':c['H'].sha(p),'Filter':filt,'Selected_Rows':n})
def expected_constructs(c,p):return json.loads(c['Meta']['Procedures'][p]['Constructs_JSON'])
def identity(c,r,p=None):
    p=p or r['Procedure'];m=c['Meta']['Procedures'][p]
    for k,mk in [('Procedure','Procedure_ID'),('Direction','Direction'),('Configuration','Configuration'),('Model_Family','Model_Family'),('Source_Cohort','Source_Cohort'),('External_Cohort','External_Cohort'),('Source_Target','Source_Target'),('External_Target','External_Target')]:
        if k in r:require(r[k]==m[mk],'Source/frozen identity mismatch '+p+'/'+k)
    require(r.get('Construct','Age') in expected_constructs(c,p),'Construct outside registered configuration: '+p)

def prepare_shares(c):
    H=c['H'];p,raw=source(c,'Step6_Repetition_Overall_Constructs.csv');required={'Procedure','Population','Construct','Share','Status','Reason','Level','Repetition','Fold','Fit_Scope'};require(raw and required<=set(raw[0]),'Actual overall share schema unsupported: '+str(list(raw[0]) if raw else []));selected=[r for r in raw if r['Level']=='OVERALL_EQUAL_THREE_REPETITIONS' and r['Repetition']=='0' and r['Fold']=='0' and r['Fit_Scope']=='OUTER_SOURCE_REFIT' and r['Population'] in H.POPS and r['Procedure'] in c['Meta']['Order']]
    require(len(selected)==104 and len({(r['Procedure'],r['Population'],r['Construct']) for r in selected})==104,'S1 overall endpoint coverage is not104 distinct rows');plot=[];checks=[]
    for proc in c['Meta']['Order']:
        for pop in H.POPS:
            rr=[r for r in selected if r['Procedure']==proc and r['Population']==pop];expected=expected_constructs(c,proc);require({r['Construct'] for r in rr}==set(expected),'Missing share construct profile: '+proc+'/'+pop);values=[finite(r['Share']) for r in rr]
            if all(v is not None for v in values):require(all(0<=v<=1 for v in values) and abs(sum(values)-1)<=len(values)*math.ulp(1.0),'Stored defined shares do not total1 within float64 accumulation precision: '+proc+'/'+pop)
            else:require(all(v is None for v in values) and all(r['Status']=='UNDEFINED' and r['Reason']=='ALL_ZERO_IMPORTANCE' for r in rr),'Partial/unexplained undefined importance-share profile: '+proc+'/'+pop)
            checks.append({'Procedure':proc,'Population':pop,'Stored_Total':sum(values) if all(v is not None for v in values) else '', 'Allowed_Numerical_Error':len(values)*math.ulp(1.0),'Status':'DEFINED' if all(v is not None for v in values) else 'UNDEFINED_ALL_ZERO_IMPORTANCE'})
            for r in rr:
                identity(c,r);plot.append({'Procedure':proc,'Model_Family':r['Model_Family'],'Direction':r['Direction'],'Configuration':r['Configuration'],'Construct':r['Construct'],'Construct_Label':H.CONSTRUCTS[r['Construct']],'Population':pop,'Stored_Share':r['Share'],'Display_Percent':finite(r['Share'])*100 if r['Share']!='' else '', 'Units':'relative importance share within model/population','Level':r['Level'],'Status':r['Status'],'Undefined_Reason':r['Reason'] if r['Share']=='' else ''})
    c['Data']['S1']=plot;H.table(c['Out']/(NAMES['S1']+'_Plot_Data.csv'),plot);H.table(c['Out']/'reports/S1_Share_Total_Checks.csv',checks);manifest(c,'S1',p,len(selected),"Level=OVERALL_EQUAL_THREE_REPETITIONS; repetition=fold=0; OUTER_SOURCE_REFIT; two populations; nine registered procedures");print('OVERALL SHARE LEVELS:',dict(Counter(r['Level'] for r in raw)))

def prepare_directions(c):
    H=c['H'];p,raw=source(c,'Step6_Direction_Details.csv');pp,pairs=source(c,'Step6_Outer_Unit_Stability.csv');metrics=c['Metrics']
    for key in ['NUMERIC_DIRECTION','CATEGORY_DIRECTION','DIRECTION_AGREEMENT','SIGN_REVERSAL']:require(key in metrics,'Frozen direction rule missing: '+key)
    require(float(metrics['NUMERIC_DIRECTION']['Direction_Abs_Cutoff'])==.1 and float(metrics['CATEGORY_DIRECTION']['Contrast_Abs_Epsilon'])==1e-6,'Direction rule interpretation differs from verified v6')
    selected=[r for r in raw if r['Level']=='OUTER_UNIT' and r['Fit_Scope']=='OUTER_SOURCE_REFIT' and r['Population'] in H.POPS and r['Procedure'] in c['Meta']['Order']];index={};outer={m['Fitting_Unit_ID']:m for m in c['Outer']}
    allowed={'POSITIVE','NEGATIVE','NEAR_ZERO','DIRECTION_NOT_ESTIMABLE','UNSUPPORTED','NOT_SUPPORTED','INAPPLICABLE','NOT_APPLICABLE'}
    for r in selected:
        identity(c,r);require(r['Unit'] in outer,'Direction row not a registered outer fit');m=outer[r['Unit']];require(r['Procedure']==m['Procedure_ID'] and r['Repetition']==m['Repetition'] and r['Fold']==m['Outer_Fold'],'Direction fit key differs');require(r['Direction_Status'] in allowed,'Unsupported stored status: '+r['Direction_Status']);key=(r['Unit'],r['Construct'],r['Category'],r['Reference_Category'],r['Population']);require(key not in index,'Duplicate direction row key');index[key]=r
        if r['Direction_Status'] in ['POSITIVE','NEGATIVE','NEAR_ZERO']:require(r['Direction_Sign'] in ['-1','0','1'],'Stored direction sign missing');require(integer(r['Direction_Sign'])==({'POSITIVE':1,'NEGATIVE':-1,'NEAR_ZERO':0}[r['Direction_Status']]),'Saved status/sign mismatch')
    slots=[];perfit=defaultdict(list);reversals=defaultdict(set);eligible_counts=Counter();agree_counts=Counter()
    for key,a in index.items():
        uid,construct,category,ref,pop=key
        if pop!='SOURCE_HELD_OUT':continue
        peer=(uid,construct,category,ref,'EXTERNAL');require(peer in index,'Missing matched external direction slot: '+str(key));b=index[peer];sa=a['Direction_Status'];sb=b['Direction_Status'];eligible=sa in ['POSITIVE','NEGATIVE'] and sb in ['POSITIVE','NEGATIVE'];agreement=eligible and a['Direction_Sign']==b['Direction_Sign'];rev=eligible and not agreement;neutral='NEAR_ZERO' in [sa,sb];unsupported=bool({'UNSUPPORTED','NOT_SUPPORTED'}&{sa,sb});inapp=bool({'INAPPLICABLE','NOT_APPLICABLE'}&{sa,sb});undefined='DIRECTION_NOT_ESTIMABLE' in [sa,sb]
        outcome='AGREEMENT' if agreement else 'GENUINE_REVERSAL' if rev else 'UNSUPPORTED' if unsupported else 'INAPPLICABLE' if inapp else 'UNDEFINED' if undefined else 'BOTH_NEUTRAL' if sa==sb=='NEAR_ZERO' else 'ONE_NEUTRAL'
        if eligible:eligible_counts[uid]+=1;agree_counts[uid]+=int(agreement)
        if rev:reversals[uid].add((construct,category,ref))
        record={'Unit':uid,'Procedure':a['Procedure'],'Direction':a['Direction'],'Configuration':a['Configuration'],'Construct':construct,'Category':category,'Reference_Category':ref,'Population':'PAIRED_SOURCE_HELD_OUT_VS_EXTERNAL','Source_Status':sa,'External_Status':sb,'Source_Sign':a['Direction_Sign'],'External_Sign':b['Direction_Sign'],'Source_Stored_Value':a['Direction_Value'],'External_Stored_Value':b['Direction_Value'],'Source_Reason':a['Reason'],'External_Reason':b['Reason'],'Source_Unique_N':a['Eligible_Unique_Employees'],'External_Unique_N':b['Eligible_Unique_Employees'],'Source_Category_N':a['Category_N'],'External_Category_N':b['Category_N'],'Source_Reference_N':a['Reference_N'],'External_Reference_N':b['Reference_N'],'Eligible_Nonzero_Pair':eligible,'Recorded_Sign_Comparison_Outcome':outcome,'Has_Agreement':agreement,'Has_Reversal':rev,'Has_Neutral':neutral,'Has_Undefined':undefined,'Has_Unsupported':unsupported,'Has_Inapplicable':inapp}
        slots.append(record);perfit[(a['Procedure'],construct,uid)].append(record)
    require(len(slots)*2==len(selected),'Direction pairing incomplete')
    for r in pairs:
        uid=r['Unit'];require(set(tuple(x) for x in json.loads(r['Reversed_Slots_JSON']))==reversals[uid],'Paired sign outcomes do not match stored reversal slots: '+uid);require(integer(r['Eligible_Direction_Slots'])==eligible_counts[uid],'Eligible direction denominator differs: '+uid)
        if eligible_counts[uid]:require(float(r['DIRECTION_AGREEMENT'])==agree_counts[uid]/eligible_counts[uid] and integer(r['SIGN_REVERSAL_COUNT'])==len(reversals[uid]),'Saved direction aggregate validation failed: '+uid)
    plot=[];profiles=[]
    for proc in c['Meta']['Order']:
        unitset={m['Fitting_Unit_ID'] for m in c['Outer'] if m['Procedure_ID']==proc}
        for construct in expected_constructs(c,proc):
            rr=[]
            for uid in unitset:
                ss=perfit[(proc,construct,uid)];require(ss,'No registered construct direction rows: '+uid+'/'+construct)
                flags={k:any(x[k] for x in ss) for k in ['Has_Agreement','Has_Reversal','Has_Neutral','Has_Undefined','Has_Unsupported','Has_Inapplicable']};e=any(x['Eligible_Nonzero_Pair'] for x in ss);unavail=flags['Has_Undefined'] or flags['Has_Unsupported'] or flags['Has_Inapplicable'];profiles.append({'Unit':uid,'Procedure':proc,'Construct':construct,'Slot_Count':len(ss),'At_Least_One_Eligible_Contrast':e,**flags,'Has_Unavailable':unavail});rr.append((flags,e,unavail))
            row={'Procedure':proc,'Model_Family':c['Meta']['Procedures'][proc]['Model_Family'],'Direction':c['Meta']['Procedures'][proc]['Direction'],'Configuration':c['Meta']['Procedures'][proc]['Configuration'],'Construct':construct,'Construct_Label':H.CONSTRUCTS[construct],'Population':'PAIRED_SOURCE_HELD_OUT_VS_EXTERNAL','Registered_Refits':15,'Eligible_Refits':sum(e for _,e,_ in rr),'Agreement_Refits':sum(f['Has_Agreement'] for f,_,_ in rr),'Reversal_Refits':sum(f['Has_Reversal'] for f,_,_ in rr),'Neutral_Refits':sum(f['Has_Neutral'] for f,_,_ in rr),'Undefined_Refits':sum(f['Has_Undefined'] for f,_,_ in rr),'Unsupported_Refits':sum(f['Has_Unsupported'] for f,_,_ in rr),'Inapplicable_Refits':sum(f['Has_Inapplicable'] for f,_,_ in rr),'Any_Unavailable_Refits':sum(u for _,_,u in rr),'Units':'refits with at least one recorded contrast outcome; non-exclusive across outcome types','Eligibility_Reason':'' if any(e for _,e,_ in rr) else '0 eligible: no paired nonzero direction contrast in any registered refit','Grouping_Rule':'No new construct sign: count presence of saved slot outcomes in each refit; category-contrast outcomes may overlap. Unavailable visually groups undefined/unsupported/inapplicable; retain them separately.'}
            require(all(0<=row[k]<=15 for k in ['Eligible_Refits','Agreement_Refits','Reversal_Refits','Neutral_Refits','Any_Unavailable_Refits']),'S2 refit count outside0–15');plot.append(row)
    require(len(plot)==52,'S2 construct coverage differs');c['Data']['S2']=plot;H.table(c['Out']/(NAMES['S2']+'_Plot_Data.csv'),plot);H.table(c['Out']/'S2_Recorded_Contrast_Outcomes.csv',slots);H.table(c['Out']/'S2_Refit_Construct_Outcome_Presence.csv',profiles);H.table(c['Out']/'S2_Original_Status_Counts.csv',[{'Procedure':key[0],'Construct':key[1],'Population':key[2],'Stored_Status':key[3],'Count':n} for key,n in sorted(Counter((r['Procedure'],r['Construct'],r['Population'],r['Direction_Status']) for r in selected).items())]);H.put(c['Out']/'reports/S2_Frozen_Direction_Rules.json',{k:metrics[k] for k in ['NUMERIC_DIRECTION','CATEGORY_DIRECTION','DIRECTION_AGREEMENT','SIGN_REVERSAL']});manifest(c,'S2',p,len(selected),"Level=OUTER_UNIT; OUTER_SOURCE_REFIT; pair same fit/construct/category/reference; count recorded outcomes, not refit-to-refit direction variability");manifest(c,'S2',pp,len(pairs),'Validate counts against saved eligible/reversed-slot records')

def prepare_frequency(c):
    H=c['H'];p,raw=source(c,'Step6_Refit_CV_And_Top_Frequency.csv');mp,members=source(c,'Step6_Construct_Source_External.csv');selected=[r for r in raw if r['Procedure'] in c['Meta']['Order'] and r['Population'] in H.POPS];require(len(selected)==104 and len({(r['Procedure'],r['Population'],r['Construct']) for r in selected})==104,'S3 saved frequency coverage differs');outer=[r for r in members if r['Level']=='OUTER_UNIT' and r['Fit_Scope']=='OUTER_SOURCE_REFIT' and r['Procedure'] in c['Meta']['Order'] and r['Population'] in H.POPS];require(len(outer)==1560,'S3 saved membership row coverage differs');plot=[]
    require('TOP_SET_FREQUENCY' in c['Metrics'],'Frozen top-frequency rule missing')
    for r in selected:
        proc=r['Procedure'];require(r['Construct'] in expected_constructs(c,proc),'S3 unknown construct');mm=[m for m in outer if m['Procedure']==proc and m['Population']==r['Population'] and m['Construct']==r['Construct']];expected={x['Fitting_Unit_ID'] for x in c['Outer'] if x['Procedure_ID']==proc};require(len(mm)==15 and {m['Unit'] for m in mm}==expected,'S3 membership unit denominator differs');eligible=[m for m in mm if m['Status']=='DEFINED' and m['Share']!=''];n=integer(r['Top_Set_Eligible_Fits']);count=integer(r['Top_Set_Count']);require(integer(r['Registered_Fit_Slots'])==15 and n==len(eligible) and count==sum(m['Top_Set_Member']=='True' for m in eligible),'S3 recorded numerator/denominator do not match saved membership flags');require(integer(r['Missing_Or_Undefined_Fits'])==15-n,'S3 missing-fit count differs')
        require(all(m['Top_Set_Member'] in ['True','False'] for m in eligible),'S3 recorded membership flag not boolean')
        if n:require(finite(r['Top_Set_Frequency'])==count/n,'Stored frequency differs from exact recorded count/denominator')
        else:require(r['Top_Set_Frequency']=='' and count==0,'Zero eligible fits must have undefined frequency, not0%')
        m=c['Meta']['Procedures'][proc];plot.append({'Procedure':proc,'Model_Family':m['Model_Family'],'Direction':m['Direction'],'Configuration':m['Configuration'],'Construct':r['Construct'],'Construct_Label':H.CONSTRUCTS[r['Construct']],'Population':r['Population'],'Stored_Frequency':r['Top_Set_Frequency'],'Display_Percent':finite(r['Top_Set_Frequency'])*100 if n else '', 'Selected_Count':count,'Eligible_Fits':n,'Registered_Fit_Slots':15,'Missing_Or_Undefined_Fits':15-n,'Top_K':3 if m['Configuration']=='STRICT' else 5,'Undefined_Reason':'' if n else 'No eligible refits; not never-selected in eligible refits','Units':'stored top-set frequency; numerator from recorded membership flags','Frozen_Tie_Rule':'lexicographic construct name at top-set boundary; membership reused without reranking'})
    c['Data']['S3']=plot;H.table(c['Out']/(NAMES['S3']+'_Plot_Data.csv'),plot);manifest(c,'S3',p,len(selected),'Stored Top_Set_Frequency only; nine procedures x two populations x expected constructs');manifest(c,'S3',mp,len(outer),'Saved OUTER_UNIT top-set flags used only to verify exact numerator/eligible denominator; no reranking')

def prepare_families(c):
    require('S1' in c['Data'],'S4 cannot bind: verified overall shares unavailable');plot=[]
    for r in c['Data']['S1']:
        m=c['Meta']['Procedures'][r['Procedure']];group=m['Source_Cohort']+'|'+m['Configuration'];plot.append({**r,'Comparison_Group':group,'Registered_Procedures':'|'.join(c['Coverage_Matrix'][group]),'Cross_Family_Comparison':'NOT_APPLICABLE_LR_ONLY' if len(c['Coverage_Matrix'][group])==1 else 'NORMALIZED_DESCRIPTIVE_SHARES_ONLY','Scope_Note':'LR only; no cross-family comparison.' if len(c['Coverage_Matrix'][group])==1 else 'Frozen family-specific explanation methods; raw magnitudes not equated'})
    c['Data']['S4']=plot;c['H'].table(c['Out']/(NAMES['S4']+'_Plot_Data.csv'),plot);c['H'].put(c['Out']/'reports/S4_Registered_Coverage.json',c['Coverage_Matrix']);p,_=source(c,'Step6_Repetition_Overall_Constructs.csv');manifest(c,'S4',p,len(plot),'Same overall shares asS1; group direction/configuration, then align populations and registered families')

def prepare_compensation(c):
    H=c['H'];p,raw=source(c,'Step6_Full_Source_Compensation_Comparison.csv');rp,records=source(c,'Records.json');dp,directions=source(c,'Step6_Direction_Details.csv');ip,importance=source(c,'Step6_Construct_Source_External.csv');require(len(raw)==6,'S5 expected six saved full-source rows');expected={'CB01','CB01_RM','CB01_TP','LG01','LG01_RM','LG01_TP'};require({r['Procedure'] for r in raw}==expected,'S5 compensation procedure universe differs');plot=[];proof=[];external_ref=None;backgrounds={}
    for r in raw:
        uid=r['Unit'];require(uid in c['Models'] and uid in records,'S5 exact registered state missing: '+uid);m=c['Models'][uid];record=records[uid];require(record['Model']==m,'S5 saved/frozen model record differs');require(m['Fit_Scope']=='FULL_SOURCE' and m['Source_Cohort']=='IBM' and m['External_Cohort']=='HR_PRIMARY' and m['Configuration']=='STRICT' and m['Procedure_ID']==r['Procedure'] and m['Compensation_Representation']==r['Representation'],'S5 unit scope/representation differs');require(r['Fit_Scope']=='FULL_SOURCE' and r['Population']=='EXTERNAL' and integer(r['External_Unique_N'])==279 and r['Source_Explanations']=='False' and r['Matched_Background']=='True','S5 not a verified matched full-source external row')
        receipt=H.read(H.checked(record['Receipt']));c['Pins'].append(record['Receipt']);require(receipt['Status']=='VERIFIED' and receipt['Unit']==uid and receipt['Model_Container']['SHA256']==m['Model_Recorded_SHA256'],'S5 verified receipt/fitted-state identity differs');ids=record['External'];require(len(ids)==len(set(ids))==279,'S5 external unique employee count differs')
        if external_ref is None:external_ref=ids
        require(ids==external_ref,'S5 external employees/order differ across representations');bg=record['Members']['Background'];require(len(bg)==100 and set(bg)<=set(record['Parents']),'S5 background not registered source-training-only');family=r['Family_Reference'];require(family in ['CB01','LG01'],'S5 unknown family parent')
        if family in backgrounds:require(bg==backgrounds[family],'S5 within-family background identities differ')
        else:backgrounds[family]=bg
        base=[x for x in importance if x['Unit']==uid and x['Level']=='FULL_SOURCE_EXTERNAL' and x['Population']=='EXTERNAL' and x['Construct']=='Compensation'];dd=[x for x in directions if x['Unit']==uid and x['Level']=='FULL_SOURCE_EXTERNAL' and x['Population']=='EXTERNAL' and x['Construct']=='Compensation'];require(len(base)==len(dd)==1,'S5 exact saved compensation share/rank/direction rows unavailable');require(same(base[0]['Share'],r['Compensation_Share']) and same(base[0]['Rank'],r['Compensation_Rank']) and same(dd[0]['Direction_Value'],r['Direction_Value']) and dd[0]['Direction_Sign']==r['Direction_Sign'],'S5 comparison does not match original stored construct/direction evidence');share=finite(r['Compensation_Share']);rank=finite(r['Compensation_Rank']);require(share is None or 0<=share<=1,'S5 share outside[0,1]');require(rank is None or 1<=rank<=4,'S5 rank outside Strict1–4');require((r['TP_Unlabelled_Target_Covariates']=='True')==(r['Representation']=='TRANSDUCTIVE_PERCENTILE'),'S5 TP covariate disclosure differs')
        plot.append({'Unit':uid,'Procedure':r['Procedure'],'Model_Family':m['Model_Family'],'Family_Reference':family,'Direction':m['Direction'],'Configuration':'STRICT','Fit_Scope':'FULL_SOURCE','Population':'EXTERNAL','Representation':r['Representation'],'Representation_Order':REPS.index(r['Representation']),'Is_Reference':r['Representation']=='SOURCE_RANK','Stored_Compensation_Share':r['Compensation_Share'],'Display_Percent':share*100 if share is not None else '', 'Stored_Compensation_Rank':r['Compensation_Rank'],'Undefined_Share_Reason':base[0]['Reason'] if share is None else '', 'Undefined_Rank_Reason':base[0]['Reason'] if rank is None else '', 'Direction_Value':r['Direction_Value'],'Direction_Sign':r['Direction_Sign'],'Direction_Status':dd[0]['Direction_Status'],'Undefined_Direction_Reason':dd[0]['Reason'],'External_Unique_N':279,'Matched_Source_Background_N':len(bg),'TP_Uses_Unlabelled_Target_Covariates':r['TP_Unlabelled_Target_Covariates'],'Units':'stored full-source external compensation share and rank; no refit intervals'})
        proof.append({'Unit':uid,'Receipt':record['Receipt'],'Fitted_State_SHA256':m['Model_Recorded_SHA256'],'External_Unique_N':279,'External_ID_Order_SHA256':hashlib.sha256(json.dumps(ids,separators=(',',':')).encode()).hexdigest(),'Source_Background_ID_Order_SHA256':hashlib.sha256(json.dumps(bg,separators=(',',':')).encode()).hexdigest(),'Status':'VERIFIED_IDENTITY_MATCH; no employee IDs exported'})
    c['Data']['S5']=plot;H.table(c['Out']/(NAMES['S5']+'_Plot_Data.csv'),plot);H.put(c['Out']/'reports/S5_Identity_Match_Proof.json',proof);manifest(c,'S5',p,6,'CB01/LG01 x SOURCE_RANK/RAW_MONTHLY/TRANSDUCTIVE_PERCENTILE; FULL_SOURCE; EXTERNAL279; no outer-refit aggregation');manifest(c,'S5',rp,6,'Only exact six saved records/verified receipts: same external cohort and matched source background');manifest(c,'S5',dp,6,'Six original full-source external compensation direction records');manifest(c,'S5',ip,6,'Six original full-source compensation share/rank records')

def panels(c,title):
    H=c['H'];plt=H.plot_style();fig=plt.figure(figsize=(7.16,11.0));fig.suptitle(title,fontsize=9.3,y=.992);fig.text(.05,.926,'Strict · four constructs',fontsize=9,fontweight='bold');fig.text(.05,.495,'Expanded · eight constructs',fontsize=9,fontweight='bold');axes={}
    for config in ['STRICT','EXPANDED']:
        procs=[p for p in c['Meta']['Order'] if c['Meta']['Procedures'][p]['Configuration']==config];cols=3 if config=='STRICT' else 2
        for i,p in enumerate(procs):
            row,col=divmod(i,cols);x=([.18,.48,.78] if cols==3 else [.20,.66])[col];y=([.735,.555] if cols==3 else [.285,.075])[row];w=.17 if cols==3 else .27;h=.12 if cols==3 else .155
            ax=fig.add_axes([x,y,w,h]);ax.set_title(H.display_model(c['Meta']['Procedures'][p]),fontsize=6.8,pad=7,linespacing=1.25);axes[p]=ax
    return plt,fig,axes

def rendered(c,fig,figure,audit):
    H=c['H'];H.table(c['Out']/'reports'/(figure+'_Rendered_Value_Readback.csv'),audit);result=H.export(fig,c['Out'],NAMES[figure]);H.plot_style().close(fig);return result

def draw_shares(c):
    H=c['H'];plt,fig,axes=panels(c,'S1 · Importance shares before and after transfer');audit=[]
    for p,ax in axes.items():
        constructs=expected_constructs(c,p);rr=[r for r in c['Data']['S1'] if r['Procedure']==p]
        for j,k in enumerate(constructs):
            positions=[]
            for pop,off,color,marker,fill in [('SOURCE_HELD_OUT',-.16,'#0072B2','o',True),('EXTERNAL',.16,'#D55E00','s',False)]:
                r=next(x for x in rr if x['Construct']==k and x['Population']==pop);v=finite(r['Stored_Share']);percent=v*100 if v is not None else None
                if percent is not None:
                    line=ax.plot([percent],[j+off],marker=marker,markersize=3.5,color=color,markerfacecolor=color if fill else 'white',linestyle='none',clip_on=False,zorder=3)[0];actual=float(line.get_xdata()[0]);require(actual==percent,'S1 plotted share differs');positions.append((percent,j+off))
                else:actual='';ax.text(.5,j+off,'source N/A' if pop=='SOURCE_HELD_OUT' else 'external N/A',transform=ax.get_yaxis_transform(),ha='center',va='center',fontsize=5.8)
                audit.append({'Procedure':p,'Population':pop,'Construct':k,'Stored_Proportion':r['Stored_Share'],'Expected_Display_Percent':percent if percent is not None else '', 'Rendered_Value':actual,'Undefined_Reason':r['Undefined_Reason']})
            if len(positions)==2:ax.plot([x[0] for x in positions],[x[1] for x in positions],color='#BBBBBB',linewidth=.45,zorder=0)
        ax.set_xlim(0,100);ax.set_ylim(len(constructs)-.45,-.55);ax.set_yticks(range(len(constructs)),[H.CONSTRUCTS[k] for k in constructs]);ax.set_xticks([0,25,50,75,100]);ax.tick_params(labelsize=6.2,length=2);ax.grid(axis='x',color='#DDDDDD',linewidth=.4)
        for s in ['top','right']:ax.spines[s].set_visible(False)
    from matplotlib.lines import Line2D
    fig.legend(handles=[Line2D([0],[0],color='#0072B2',marker='o',markersize=4,linestyle='none',label='Source-held-out'),Line2D([0],[0],color='#D55E00',marker='s',markerfacecolor='white',markersize=4,linestyle='none',label='External')],loc='lower center',bbox_to_anchor=(.52,.009),ncol=2,frameon=False,fontsize=7.4);fig.text(.55,.046,'Importance share (%)',ha='center',fontsize=8)
    return rendered(c,fig,'S1',audit)

def draw_directions(c):
    H=c['H'];plt,fig,axes=panels(c,'S2 · Attribution-direction agreement across populations');audit=[];keys=['Agreement_Refits','Reversal_Refits','Neutral_Refits','Any_Unavailable_Refits'];cmap=plt.get_cmap('Blues')
    from matplotlib.patches import Rectangle
    for p,ax in axes.items():
        constructs=expected_constructs(c,p);rr=[r for r in c['Data']['S2'] if r['Procedure']==p];labels=[]
        for j,k in enumerate(constructs):
            r=next(x for x in rr if x['Construct']==k);e=integer(r['Eligible_Refits']);labels.append(H.CONSTRUCTS[k]+'\n'+('0 eligible' if not e else 'eligible '+str(e)+'/15'))
            for x,key in enumerate(keys):
                n=integer(r[key]);noeligible=x<2 and e==0
                ax.add_patch(Rectangle((x-.5,j-.5),1,1,facecolor='#EEEEEE' if noeligible else cmap(n/15),edgecolor='white',linewidth=.5,hatch='///' if noeligible else None));ax.text(x,j,'—' if noeligible else str(n),ha='center',va='center',fontsize=7,color='white' if n>=9 and not noeligible else '#111111');audit.append({'Procedure':p,'Construct':k,'Outcome_Count_Field':key,'Recorded_Count':n,'Rendered_Count':n if not noeligible else '', 'Eligible_Refits':e,'Display_Status':'NO_ELIGIBLE_AGREEMENT_OR_REVERSAL' if noeligible else 'RECORDED_OUTCOME_COUNT'})
        ax.set_xlim(-.5,3.5);ax.set_ylim(len(constructs)-.5,-.5);ax.set_yticks(range(len(constructs)),labels);ax.set_xticks(range(4),['A','R','N','U']);ax.tick_params(axis='both',labelsize=5.9,length=0)
        for s in ax.spines.values():s.set_visible(False)
    fig.text(.5,.953,'Counts of refits with at least one contrast outcome; outcome counts may overlap',ha='center',fontsize=7.3);fig.text(.5,.041,'A: agreement · R: genuine reversal · N: neutral · U: unavailable',ha='center',fontsize=7.1);fig.text(.5,.023,'Unavailable groups undefined, unsupported and inapplicable; hatched cells have 0 eligible refits.',ha='center',fontsize=6.9)
    return rendered(c,fig,'S2',audit)

def draw_frequency(c):
    H=c['H'];plt=H.plot_style();fig=plt.figure(figsize=(7.16,7.5));fig.suptitle('S3 · Top-set appearance across registered outer refits',fontsize=9.2,y=.99);audit=[];cmap=plt.get_cmap('Blues')
    from matplotlib.patches import Rectangle
    from matplotlib.colors import Normalize
    from matplotlib.cm import ScalarMappable
    for config,bottom,height,head in [('STRICT',.62,.24,.935),('EXPANDED',.19,.23,.49)]:
        procs=[p for p in c['Meta']['Order'] if c['Meta']['Procedures'][p]['Configuration']==config];constructs=expected_constructs(c,procs[0]);fig.text(.05,head,('Strict · top three of four' if config=='STRICT' else 'Expanded · top five of eight'),fontsize=9,fontweight='bold')
        for pop,left in [('SOURCE_HELD_OUT',.25),('EXTERNAL',.64)]:
            ax=fig.add_axes([left,bottom,.30,height]);ax.set_title('Source-held-out' if pop=='SOURCE_HELD_OUT' else 'External',fontsize=8,pad=7)
            for y,p in enumerate(procs):
                for x,k in enumerate(constructs):
                    r=next(a for a in c['Data']['S3'] if a['Procedure']==p and a['Population']==pop and a['Construct']==k);n=integer(r['Eligible_Fits']);count=integer(r['Selected_Count']);v=finite(r['Stored_Frequency']);ax.add_patch(Rectangle((x-.5,y-.5),1,1,facecolor=cmap(v) if v is not None else '#EEEEEE',edgecolor='white',linewidth=.5,hatch=None if n else '///'));text=(format(v*100,'.1f').rstrip('0').rstrip('.')+'%\n'+str(count)+'/'+str(n)) if n else 'N/A\n0 elig.';ax.text(x,y,text,ha='center',va='center',fontsize=6.1,color='white' if v is not None and v>.55 else '#111111');audit.append({'Procedure':p,'Population':pop,'Construct':k,'Stored_Frequency':r['Stored_Frequency'],'Rendered_Frequency':v if v is not None else '', 'Numerator':count,'Eligible_Denominator':n,'Undefined_Reason':r['Undefined_Reason']})
            ax.set_xlim(-.5,len(constructs)-.5);ax.set_ylim(len(procs)-.5,-.5);ax.set_yticks(range(len(procs)),[H.display_model(c['Meta']['Procedures'][p]) if pop=='SOURCE_HELD_OUT' else '' for p in procs]);ax.set_xticks(range(len(constructs)),[H.CONSTRUCTS[k] for k in constructs],rotation=60,ha='right');ax.tick_params(axis='both',labelsize=5.9,length=0)
            for s in ax.spines.values():s.set_visible(False)
    cbax=fig.add_axes([.30,.045,.60,.016]);cb=fig.colorbar(ScalarMappable(norm=Normalize(0,1),cmap=cmap),cax=cbax,orientation='horizontal',ticks=[0,.25,.5,.75,1]);cb.solids.set_rasterized(False);cb.ax.set_xticklabels(['0%','25%','50%','75%','100%']);cb.ax.tick_params(labelsize=6.5,length=2);fig.text(.50,.012,'Cell labels: stored frequency and exact selected/eligible count; N/A means no eligible refits.',ha='center',fontsize=6.8)
    return rendered(c,fig,'S3',audit)

def draw_families(c):
    H=c['H'];plt=H.plot_style();fig=plt.figure(figsize=(7.16,9.6));fig.suptitle('S4 · Matched model-family importance distributions',fontsize=9.3,y=.99);audit=[];colors={r['Stored_Construct_ID']:r['Color'] for r in c['Mapping']};hatches=['','///','...','xx','\\\\','++','oo','--']
    from matplotlib.patches import Patch,Rectangle
    for i,(group,procs) in enumerate(c['Coverage_Matrix'].items()):
        bottom=[.745,.535,.325,.115][i];m=c['Meta']['Procedures'][procs[0]];header=H.direction_name(m)+' · '+m['Configuration'].capitalize();fig.text(.05,bottom+.148,header,fontsize=8.6,fontweight='bold')
        if len(procs)==1:fig.text(.05,bottom+.127,'LR only; no cross-family comparison.',fontsize=7.2)
        for pop,left in [('SOURCE_HELD_OUT',.28),('EXTERNAL',.64)]:
            ax=fig.add_axes([left,bottom,.30,.115]);ax.set_title('Source-held-out' if pop=='SOURCE_HELD_OUT' else 'External',fontsize=7.6,pad=4)
            for y,p in enumerate(procs):
                leftshare=0.;rr=[r for r in c['Data']['S4'] if r['Procedure']==p and r['Population']==pop];expected=expected_constructs(c,p)
                if all(r['Stored_Share']=='' for r in rr):
                    ax.text(.5,y,'N/A: undefined share profile',transform=ax.get_yaxis_transform(),ha='center',va='center',fontsize=6.7)
                    for r in rr:audit.append({'Procedure':p,'Population':pop,'Construct':r['Construct'],'Stored_Proportion':'','Expected_Percent':'','Rendered_Percent':'','Comparison_Group':group})
                    continue
                for k in expected:
                    r=next(a for a in rr if a['Construct']==k);v=float(r['Stored_Share'])*100;patch=Rectangle((leftshare,y-.225),v,.45,facecolor=colors[k],edgecolor='white',linewidth=.35,hatch=hatches[list(H.CONSTRUCTS).index(k)]);ax.add_patch(patch);require(float(patch.get_width())==v,'S4 share width differs');audit.append({'Procedure':p,'Population':pop,'Construct':k,'Stored_Proportion':r['Stored_Share'],'Expected_Percent':v,'Rendered_Percent':float(patch.get_width()),'Comparison_Group':group});leftshare+=v
            ax.set_xlim(0,100);ax.set_ylim(2.6,-.6);ax.set_yticks(range(len(procs)),[H.family_name(c['Meta']['Procedures'][p]['Model_Family'])+'\n('+p+')' if pop=='SOURCE_HELD_OUT' else '' for p in procs]);ax.set_xticks([0,25,50,75,100]);ax.tick_params(labelsize=6.3,length=2);ax.grid(axis='x',linewidth=.35,color='#DDDDDD');ax.set_axisbelow(True)
            for s in ['top','right','left']:ax.spines[s].set_visible(False)
    fig.legend(handles=[Patch(facecolor=colors[k],hatch=hatches[i],edgecolor='#555555',linewidth=.3,label=v) for i,(k,v) in enumerate(H.CONSTRUCTS.items())],loc='lower center',bbox_to_anchor=(.52,.015),ncol=4,frameon=False,fontsize=7.1,columnspacing=1.2);fig.text(.6,.07,'Importance share (%)',ha='center',fontsize=8)
    return rendered(c,fig,'S4',audit)

def draw_compensation(c):
    H=c['H'];plt=H.plot_style();fig=plt.figure(figsize=(7.16,4.3));fig.suptitle('S5 · Compensation representation sensitivity',fontsize=9.3,y=.99);fig.text(.5,.91,'IBM → HR Primary · Strict · full-source external, n = 279',ha='center',fontsize=8);audit=[]
    labels=['Source-fitted rank\n(reference)','Raw monthly\ncompensation','Transductive\npercentile'];colors=['#0072B2','#E69F00','#009E73'];hatches=['','///','xx']
    for family,left in [('CB01',.28),('LG01',.65)]:
        ax=fig.add_axes([left,.25,.29,.53]);ax.set_title('CatBoost' if family=='CB01' else 'LightGBM',fontsize=9,pad=8)
        for y,rep in enumerate(REPS):
            r=next(a for a in c['Data']['S5'] if a['Family_Reference']==family and a['Representation']==rep);v=finite(r['Stored_Compensation_Share']);rank=r['Stored_Compensation_Rank'];direction={'POSITIVE':'positive','NEGATIVE':'negative','NEAR_ZERO':'near-zero'}.get(r['Direction_Status'],'unavailable')
            if v is not None:
                pct=v*100;patch=ax.barh(y,pct,height=.48,color=colors[y],edgecolor='#444444',linewidth=.4,hatch=hatches[y])[0];require(float(patch.get_width())==pct,'S5 share width differs');ax.text(pct+2,y,format(pct,'.1f')+'%\nrank '+(rank or 'N/A')+'; '+direction,fontsize=6.7,ha='left',va='center')
            else:pct='';ax.text(.5,y,'Share N/A',transform=ax.get_yaxis_transform(),ha='center',va='center',fontsize=7)
            audit.append({'Unit':r['Unit'],'Stored_Share':r['Stored_Compensation_Share'],'Rendered_Percent':pct,'Stored_Rank':rank,'Direction_Status':r['Direction_Status'],'Undefined_Direction_Reason':r['Undefined_Direction_Reason']})
        ax.set_xlim(0,100);ax.set_ylim(2.6,-.6);ax.set_yticks(range(3),labels if family=='CB01' else ['','','']);ax.set_xticks([0,25,50,75,100]);ax.tick_params(labelsize=7,length=2);ax.grid(axis='x',linewidth=.4,color='#DDDDDD');ax.set_axisbelow(True);ax.set_xlabel('Compensation share (%)',fontsize=7.6,labelpad=6)
        for s in ['top','right','left']:ax.spines[s].set_visible(False)
    fig.text(.5,.10,'Transductive percentile: uses unlabelled target-domain covariates.',ha='center',fontsize=7.6);fig.text(.5,.045,'Labels show saved rank and supported direction; no outer-refit uncertainty bars.',ha='center',fontsize=7.0)
    return rendered(c,fig,'S5',audit)

CAPTIONS={
 'S1':'Figure S1. Saved overall construct importance shares in source-held-out and external populations, separated by procedure and Strict/Expanded configuration. Shares measure relative importance within that model and population; they are not absolute predictive contributions or measures of predictive accuracy. Proportions are converted to percentages only for display. Undefined profiles remain unavailable rather than zero.',
 'S2':'Figure S2. Paired attribution-direction outcomes from the same registered outer fit, construct and category reference. A, R, N and U count refits with at least one agreeing, genuinely reversing, neutral or unavailable contrast, respectively. Numeric constructs have one direction comparison; categorical constructs can have several, so outcome counts can overlap and need not sum to 15. The eligible count gives refits with at least one paired nonzero contrast; agreement/reversal cells with no eligible comparison are hatched, not interpreted as 0% agreement. Undefined, unsupported and inapplicable statuses are retained separately in companion data. This compares attribution directions between populations, not LR coefficients or direction variability across fitted models.',
 'S3':'Figure S3. Saved top-set appearance frequencies across registered outer refits: top three for Strict and top five for Expanded. Cell annotations give the stored frequency and exact selected/eligible counts, verified from saved membership flags without reranking or percentage-based numerator recovery. A zero numerator among eligible refits means never selected; no eligible refits is shown as unavailable. Frozen boundary-tie handling is preserved. The overlapping refits are descriptive, not independent studies.',
 'S4':'Figure S4. Normalized construct importance shares compared across registered model families under matched direction, configuration and evaluation population. IBM-to-HR Primary Expanded contains LR only and supports no cross-family comparison. Families use different frozen explanation methods; equal normalized shares do not imply equal raw attribution magnitudes, predictive accuracy or causal effects. Undefined or unregistered families are not plotted as zero.',
 'S5':'Figure S5. Within-family compensation-representation sensitivity for the six saved full-source IBM-to-HR Primary Strict procedures, evaluated on the same 279 external employees. Source-fitted rank is the reference; raw monthly compensation and transductive percentile are shown separately. Labels report saved importance share, rank and supported direction. Transductive percentile uses unlabelled target-domain covariates and is not a purely source-only transfer procedure. These are full-source comparisons without outer-refit uncertainty bars; they do not show that compensation causes attrition.'}

def draw(c):
    H=c['H'];out=c['Out'];render={}
    for p in c['Pins']:H.checked(p)
    import matplotlib
    H.put(out/'reports/Supplementary_Environment.json',{'Python':sys.version,'Matplotlib':matplotlib.__version__,'Platform':platform.platform(),'New_Packages_Installed':False,'Model_Environment_Modified':False})
    funcs={'S1':draw_shares,'S2':draw_directions,'S3':draw_frequency,'S4':draw_families,'S5':draw_compensation}
    for figure,fn in funcs.items():
        if c['Status'][figure]['Status']!='BOUND':render[figure]={'Status':'NOT RUN','Reason':c['Status'][figure].get('Reason',c.get('Common_Error','Input binding unavailable'))};continue
        try:render[figure]=fn(c)
        except Exception as e:render[figure]={'Status':'FAIL','Reason':type(e).__name__+': '+str(e)}
        print(figure,'RENDER:',render[figure]['Status'],render[figure].get('Reason',''))
    (out/'Step6_Supplementary_Figure_Captions.md').write_text('\n\n'.join(CAPTIONS[k] for k in NAMES)+'\n',encoding='utf-8');H.put(out/'reports/Render_Verification.json',render);c['Render']=render;return render

def equivalent_csv(H,path,expected):
    actual=H.rows(path)
    require(len(actual)==len(expected),'Plot-data readback row count differs: '+str(path))
    for a,b in zip(actual,expected):
        for k,v in b.items():require(a[k]==str(v),'CSV readback differs from data used for plotting: '+path.name+'/'+k)
    return True

def finish(c):
    H=c['H'];out=c['Out'];checks=[];status=[]
    def check(k,ok,why):checks.append({'Check_ID':k,'Status':'PASS' if ok else 'FAIL','Reason':why})
    for p in c['Pins']:H.checked(p)
    mainproof=H.read(out/'reports/Main_Figure_Preservation_Bindings.json')
    for p in mainproof['Files']+[mainproof['Receipt'],mainproof['Inventory']]:H.checked(p)
    check('MAIN_FIGURES_UNCHANGED',True,'All recorded original main-figure artifacts retain their original hashes; no main renderer called')
    for figure in NAMES:
        ok=c['Status'][figure]['Status']=='BOUND' and c['Render'][figure]['Status']=='PASS';reason=c['Status'][figure].get('Reason','') or c['Render'][figure].get('Reason','')
        if ok:
            try:
                equivalent_csv(H,out/(NAMES[figure]+'_Plot_Data.csv'),c['Data'][figure]);audit=H.rows(out/'reports'/(figure+'_Rendered_Value_Readback.csv'))
                for a in audit:
                    if figure=='S1':require(a['Rendered_Value']=='' if a['Stored_Proportion']=='' else float(a['Rendered_Value'])==float(a['Stored_Proportion'])*100,'S1 rendered proportion changed')
                    elif figure=='S2':require(a['Rendered_Count']=='' if a['Display_Status']=='NO_ELIGIBLE_AGREEMENT_OR_REVERSAL' else integer(a['Rendered_Count'])==integer(a['Recorded_Count']),'S2 displayed count changed')
                    elif figure=='S3':require(a['Rendered_Frequency']=='' if a['Stored_Frequency']=='' else float(a['Rendered_Frequency'])==float(a['Stored_Frequency']),'S3 frequency changed')
                    elif figure=='S4':require(a['Rendered_Percent']=='' if a['Stored_Proportion']=='' else float(a['Rendered_Percent'])==float(a['Stored_Proportion'])*100,'S4 share changed')
                    else:require(a['Rendered_Percent']=='' if a['Stored_Share']=='' else float(a['Rendered_Percent'])==float(a['Stored_Share'])*100,'S5 share changed')
                require(len(audit)==({'S1':104,'S2':208,'S3':104,'S4':104,'S5':6}[figure]),'Rendered value coverage differs: '+figure)
                cols=set(c['Data'][figure][0]);require(not cols&{'Row_ID','Employee_ID','Source_Row_ID','External_Row_ID','EmployeeNumber'},'Plot data contains employee identifiers')
                for f in c['Render'][figure]['Files']:H.checked(f)
            except Exception as e:ok=False;reason=str(e)
        check(figure+'_INPUT_RENDER_READBACK_EXPORTS',ok,reason or 'Verified source and plot CSV; exact mark values; vector PDF/SVG;300dpi PNG; visible text')
        data=c['Data'].get(figure,[])
        undefined=sum(r.get('Stored_Share','X')=='' for r in data) if figure in ['S1','S4'] else sum(integer(r['Eligible_Refits'])==0 for r in data) if figure=='S2' else sum(integer(r['Eligible_Fits'])==0 for r in data) if figure=='S3' else sum(r.get('Undefined_Direction_Reason','')!='' or r.get('Stored_Compensation_Share')=='' for r in data)
        coverage={'S1':'104 overall share endpoints','S2':'52 construct profiles /780 registered refit-construct groups /1320 paired recorded contrasts','S3':'104 construct/population frequencies; exact membership denominators','S4':'18 profiles across4 direction/configuration cells; no missing family imputed','S5':'6 matched full-source units; same279 external employees'}[figure]
        status.append({'Figure':figure,'Source_Tables':' | '.join(dict.fromkeys(Path(m['File']).name for m in c['Manifest'] if m['Figure']==figure)),'Coverage':coverage,'Plot_Data_Rows':len(data),'Undefined_Or_Ineligible_Entries':undefined,'Validation':'PASS' if ok else 'FAIL','Exact_Issue':reason,'SVG':str(out/(NAMES[figure]+'.svg')) if c['Render'][figure]['Status']=='PASS' else '', 'PDF':str(out/(NAMES[figure]+'.pdf')) if c['Render'][figure]['Status']=='PASS' else '', 'PNG':str(out/(NAMES[figure]+'.png')) if c['Render'][figure]['Status']=='PASS' else ''})
    H.table(out/'reports/Step6_Supplementary_Figure_Verification.csv',checks);H.table(out/'reports/Supplementary_Figure_Status.csv',status)
    H.put(out/'reports/Verified_Input_Pins.json',{'Files':list({(r['Path'],r['SHA256']):r for r in c['Pins']}.values())})
    inventory=[{'Relative_Path':str(p.relative_to(out)).replace('\\','/'),'SHA256':H.sha(p),'Bytes':p.stat().st_size} for p in sorted(out.rglob('*')) if p.is_file()];H.table(out/'reports/Step6_Supplementary_Figure_Inventory.csv',inventory);complete=all(r['Status']=='PASS' for r in checks)
    receipt={'Run_ID':out.name,'Supplementary_Figure_Production_Complete':complete,'Status':'SUPPLEMENTARY_FIGURES_COMPLETE' if complete else 'SUPPLEMENTARY_FIGURES_INCOMPLETE','Step6_Overall':'OPEN','Main_Figure_Receipt':mainproof['Receipt'],'Main_Figures_Reexecuted':False,'Main_Files_Unchanged':True,'Preserved_Three_Statuses':c.get('Preserved_Statuses',{}),'Per_Figure_Status':status,'Verification_Report':H.pin(out/'reports/Step6_Supplementary_Figure_Verification.csv'),'Inventory':H.pin(out/'reports/Step6_Supplementary_Figure_Inventory.csv'),'Exact_Output_Folder':str(out),'Models_Fitted':0,'SHAP_Generated':False,'Scientific_Metrics_Reestimated':False,'Tiers_Assigned':False,'Ranks_Rebuilt':False,'Top_Sets_Rebuilt':False,'Local_Cases_Selected':False,'Domain_Classifier_Trained':False,'S2_Display_Aggregation':'Non-exclusive refit-presence counts of saved contrast outcomes; no single new construct sign or reliability score','Limitations':['Saved shares describe relative within-model/population reliance, not accuracy or causality.','S2 categorical outcome counts can overlap; eligible/refit and slot-level status denominators are preserved.','Overlapping refits are descriptive, not independent studies or employee counts.','Family explanation methods differ; equal shares do not imply equal raw magnitudes.','TP uses unlabelled target covariates; full-source representation comparisons are not15-refit estimates.']}
    p=out/'reports/Step6_Supplementary_Figure_Receipt.json';receipt['Receipt_Path']=str(p);H.put(p,receipt)
    print('FINAL STATUS ROWS:')
    for r in status:print(r)
    print('SUPPLEMENTARY FIGURE PRODUCTION COMPLETE:',complete,'; STEP6 OVERALL: OPEN');print('EXACT OUTPUT FOLDER:',out);print('EXACT RECEIPT:',p);print('RECEIPT SHA256:',H.sha(p));return receipt
