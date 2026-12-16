"""Targeted recovery of external evidence lookup only; retain source rows."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json,hashlib,types,uuid,zipfile,xml.etree.ElementTree as ET,math
OLD_ID='S6_TIERS_20261205T213701157784Z_2e927832'
OLD_SHA='593252de16e93a6082358a023f5cf0a1e4d7d8a782336297bb95c832c129cc82'

RESOLVER_CODE=r'''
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
'''

def patch_source(source):
    lines=source.splitlines();matches=[(i,l) for i,l in enumerate(lines) if "agreement=Path(record['Folder'])/(pop+'_Prediction_Agreement.csv')" in l]
    if len(matches)!=1:raise ValueError('Original issued lookup is not the expected one; targeted patch stopped')
    i,line=matches[0];prefix=line[:len(line)-len(line.lstrip())];tail=line.split(';aa=rows(agreement);',1)[1]
    lines[i]=prefix+'aa=resolve_agreement(record,pop,ids,required);'+tail
    patched='\n'.join(lines)+'\n'
    needle="for pop in ['SOURCE_HELD_OUT','EXTERNAL']:"
    if patched.count(needle)!=1:raise ValueError('Unexpected assessment population loop; refusing broad edit')
    patched=patched.replace(needle,"for pop in ['EXTERNAL']:")
    return patched+'\n'+RESOLVER_CODE,line

def begin(project='/content/drive/MyDrive/Step6_Project',executed_code=None):
    root=Path(project);old=root/'07_reliability_tiers'/OLD_ID;rp=old/'reports/Step6_Explanation_Reliability_Tier_Receipt.json'
    if not rp.is_file() or hashlib.sha256(rp.read_bytes()).hexdigest()!=OLD_SHA:raise ValueError('Exact failed-run receipt is missing or SHA256 mismatched: '+str(rp))
    original=json.loads(rp.read_bytes());oldinv=original['Output_Inventory'];ip=Path(oldinv['Path'])
    if hashlib.sha256(ip.read_bytes()).hexdigest()!=oldinv['SHA256']:raise ValueError('Original tier inventory hash differs')
    # Original standard-library helpers are loaded only after code identity is checked.
    import csv
    with ip.open(encoding='utf-8-sig',newline='') as f:inventory=list(csv.DictReader(f))
    listed={r['Relative_Path']:r for r in inventory};code=old/'code/tier_runtime.py';rec=listed.get('code/tier_runtime.py')
    if not rec or hashlib.sha256(code.read_bytes()).hexdigest()!=rec['SHA256']:raise ValueError('Original executed tier code identity differs')
    source=code.read_text(encoding='utf-8');patched,assumed_line=patch_source(source);T=types.ModuleType('s6_external_lookup_recovery');exec(compile(patched,'<verified_tier_recovery>','exec'),T.__dict__)
    for row in inventory:
        p=(old/row['Relative_Path']).resolve();T.need(p.is_relative_to(old.resolve()),'Original inventory path escapes its run');T.checked({'Path':str(p),'SHA256':row['SHA256']})
    b=T.read(old/'reports/Input_Binding.json');T.need(b['Status']=='PASS','Original tier binding not PASS')
    for ref in b['Required_Pins']:T.checked(ref)
    config=T.read(old/'Configuration.json');out=T.new_run(config['Settings'],project,patched)
    # All predecessor tiers remain immutable; new outputs live in a successor run.
    T.put(out/'reports/Recovery_Predecessor.json',{'Original_Receipt':T.pin(rp),'Original_Inventory':T.pin(ip),'Original_Code':T.pin(code),'Recovery_Type':'EXTERNAL_PREDICTION_EVIDENCE_LOOKUP_ONLY','Preserve_Source_Rows':135})
    if executed_code is not None:(out/'code/tier_external_recovery.py').write_text(executed_code,encoding='utf-8')
    for rel in ['reports/Input_Binding.json','private/Frozen_Eligible_Models.json','rules/Frozen_Tier_Settings.json','rules/Frozen_Tier_Paragraphs.json','rules/Frozen_Tier_Verification_Rules.csv']:
        dest=out/rel;T.need(not dest.exists(),'Successor input unexpectedly exists');dest.write_bytes((old/rel).read_bytes())
    models=T.read(out/'private/Frozen_Eligible_Models.json');records=T.read(b['Records']);oldrows=T.rows(old/'results/Step6_Explanation_Reliability_Tiers.csv');sources=[r for r in oldrows if r['Population']=='SOURCE_HELD_OUT'];externals=[r for r in oldrows if r['Population']=='EXTERNAL'];T.need(len(sources)==len(externals)==135,'Original tier populations not135 each')
    # Frozen v6 specifies identity and prediction agreement, not this assumed basename.
    frame=Path(b['Stability_Run'])/'frozen_snapshot/accepted_v6_snapshot';texts=[];literal='EXTERNAL_Prediction_Agreement.csv'
    for row in config['Settings']['Frozen_File_Identities']:
        p=frame/row['File'];T.checked({'Path':str(p),'SHA256':row['SHA256']})
        if p.suffix=='.docx':
            tree=ET.fromstring(zipfile.ZipFile(p).read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};paragraphs=[''.join(x.text or '' for x in e.findall('.//w:t',ns)) for e in tree.findall('.//w:p',ns)];text='\n'.join(paragraphs)
            for i,s in enumerate(paragraphs,1):
                if any(k in s for k in ['Saved-estimator compatibility, exact prediction identity','Explanation identity, finite-output or additivity check failed','Verify additivity, identity, coverage']):texts.append({'File':T.pin(p),'Paragraph':i,'Exact_Wording':s})
        else:text=p.read_text(encoding='utf-8-sig')
        T.need(literal.casefold() not in text.casefold(),'Frozen file explicitly contains the assumed artifact name; review requirement before using another artifact: '+str(p))
    T.put(out/'reports/Frozen_Evidence_Contract_Review.json',{'Assumed_Filename':literal,'Explicitly_Required_By_Verified_Frozen_Files':False,'Original_Code_Line':assumed_line,'Finding':'Basename was assumed by tier implementation. Frozen v6 requires exact saved-state/prediction identity and technical verification. Recovery resolves artifacts through original receipt manifests and exact content identities, not similar names.','Frozen_Requirement_Excerpts':texts,'No_Method_Or_Tolerance_Change':True})
    # First-unit gate: pick P01 r1f1 explicitly when it is among affected units.
    affected=[r for r in externals if literal in r.get('Missing_Evidence_Reasons','')]
    T.need(bool(affected),'No original external rows affected by this precise lookup error; stopped targeted recovery')
    sample=next((r for r in affected if r['Unit']=='P01_r1_f1'),affected[0]);record=records[sample['Unit']];required=[]
    try:
        technical,reason=T.technical_check(record,required);T.need(technical,'First-unit technical identity check failed: '+reason)
        metrics=T.rows(b['Performance_Sources']['Metrics']);group,reason=T.metric_group(metrics,record['Model'],'EXTERNAL');T.need(group is not None,reason)
        readback=T.prediction_readback(record,'EXTERNAL',group,required)
        T.put(out/'reports/First_External_Unit_Gate.json',{'Status':'PASS','Unit':sample['Unit'],'Frozen_Model_Record':record['Model'],'Original_Verified_Receipt':record['Receipt'],'Performance_Metadata':{k:v for k,v in next(iter(group.values())).items() if k!='Source_Evidence'},'Performance_References':json.loads(next(iter(group.values()))['Source_Evidence']),'Readback':readback,'Calibrated_Probability_Agreement_With_Saved_Performance':'PASS_WITH_ORIGINAL_RECORDED_TOLERANCES','Raw_Margins_Compared_To_Probabilities':False,'Resolution':T.RESOLUTION_AUDIT[-1],'Verified_Files':required,'No_Model_Loaded':True,'No_Explanations_Generated':True})
        print('FIRST EXTERNAL LOOKUP GATE: PASS',sample['Unit']);print('VERIFIED AGREEMENT ARTIFACTS:',T.RESOLUTION_AUDIT[-1]['Matched_Artifacts']);print('FIRST-UNIT TRACE:',out/'reports/First_External_Unit_Gate.json')
    except Exception as e:
        T.put(out/'reports/First_External_Unit_Gate.json',{'Status':'BLOCKED','Unit':sample['Unit'],'Exact_Reason':str(e),'Original_Run_Preserved':True});print('FIRST EXTERNAL LOOKUP GATE: BLOCKED; stop before135-unit application. Report:',out/'reports/First_External_Unit_Gate.json');raise
    T.RESOLUTION_AUDIT=[]
    return {'Module':T,'Old':old,'Out':out,'Old_Receipt':original,'Old_Receipt_Path':rp,'Old_Inventory':inventory,'Binding':b}

def recover(context):
    T=context['Module'];old=context['Old'];out=context['Out'];T.need(T.read(out/'reports/First_External_Unit_Gate.json')['Status']=='PASS','First unit not verified')
    T.assess(out)  # Patched population loop is EXTERNAL only: no source tier reassignment.
    merged_files=['results/Step6_Explanation_Reliability_Tiers.csv','results/Step6_Tier_Criterion_Outcomes.csv','results/Step6_Tier_Performance_Readback.csv','reports/Per_Assessment_Verification.csv']
    preservation=[]
    for rel in merged_files:
        previous=T.rows(old/rel);sources=[r for r in previous if r['Population']=='SOURCE_HELD_OUT'];ext=T.rows(out/rel);T.need(all(r['Population']=='EXTERNAL' for r in ext),'Recovery generated a source assessment unexpectedly')
        generated=out/'private'/('Recovered_External_Only_'+Path(rel).name);(out/rel).rename(generated);T.table(out/rel,sources+ext)
        readback=[r for r in T.rows(out/rel) if r['Population']=='SOURCE_HELD_OUT'];T.need(sources==readback,'Source values/reasons changed: '+rel)
        preservation.append({'File':rel,'Source_Rows':len(sources),'Source_Values_And_Reasons':'UNCHANGED','Original_File':T.pin(old/rel),'Successor_File':T.pin(out/rel)})
    rs=T.rows(out/'results/Step6_Explanation_Reliability_Tiers.csv');source=[r for r in rs if r['Population']=='SOURCE_HELD_OUT'];external=[r for r in rs if r['Population']=='EXTERNAL'];T.need(len(source)==len(external)==135,'Final populations not135 each')
    countpath=out/'results/Step6_Tier_Counts_By_Procedure_Population_Repetition.csv';countpath.rename(out/'private/External_Only_Counts.csv')
    counts=Counter((r['Procedure'],r['Population'],r['Repetition'],r['Classification']) for r in rs)
    T.table(countpath,[{'Procedure':k[0],'Population':k[1],'Repetition':k[2],'Classification':k[3],'Count':v,'Independent_Studies':False} for k,v in sorted(counts.items())])
    # Copy saved scientific interval outputs unchanged; never recalculate stability.
    for name in ['Step6_Tier_Stability_Intervals_Saved.csv','Supporting_Performance_Intervals_Saved.csv']:
        if (old/'results'/name).is_file():
            if (out/'results'/name).exists():(out/'results'/name).rename(out/'private'/('External_Stage_'+name))
            (out/'results'/name).write_bytes((old/'results'/name).read_bytes())
    T.put(out/'reports/Source_Row_Preservation.json',{'Source_Assessments':135,'All_Source_Values_And_Reasons_Unchanged':True,'Checks':preservation})
    T.put(out/'reports/External_Receipt_Artifact_Resolutions.json',{'Units':T.RESOLUTION_AUDIT,'Verified_Unit_Count':len({r['Unit'] for r in T.RESOLUTION_AUDIT})})
    for r in context['Old_Inventory']:T.checked({'Path':str(old/r['Relative_Path']),'SHA256':r['SHA256']})
    T.checked({'Path':str(context['Old_Receipt_Path']),'SHA256':OLD_SHA})
    tier_final=T.finish(out);audits={ (r['Unit'],r['Population']):r for r in T.rows(out/'reports/Per_Assessment_Verification.csv')};diagnostics=[]
    for r in rs:
        if r['Assigned_Tier']:category='NUMERIC_TIER_ASSIGNED'
        elif r['Technical_Checks']!='PASS':category='TECHNICAL_EXPLANATION_CHECK_FAILURE'
        elif audits[(r['Unit'],r['Population'])]['Status']=='FAIL':category='TECHNICAL_LOOKUP_OR_IDENTITY_FAILURE'
        elif any(x in r['Missing_Evidence_Reasons'] for x in ['not present','unavailable:','Required metric row missing','No saved calibrated performance']):category='MISSING_SAVED_EVIDENCE'
        else:category='LEGITIMATELY_UNDEFINED_FROZEN_CRITERION'
        diagnostics.append({'Unit':r['Unit'],'Procedure':r['Procedure'],'Population':r['Population'],'Classification':r['Classification'],'Assigned_Tier':r['Assigned_Tier'],'Evidence_Category':category,'Exact_Reason':r['Missing_Evidence_Reasons'] or r['Technical_Reason'] or r['One_Sentence_Reason']})
    T.table(out/'reports/Recovery_Evidence_Diagnostics.csv',diagnostics);summary=[]
    for pop in ['SOURCE_HELD_OUT','EXTERNAL']:
        cr=Counter(r['Classification'] for r in rs if r['Population']==pop);dr=Counter(r['Evidence_Category'] for r in diagnostics if r['Population']==pop)
        summary.append({'Population':pop,'Assessment_N':135,'Tier_Counts':dict(cr),'Evidence_Categories':dict(dr)})
    T.put(out/'reports/Source_External_Recovery_Counts.json',summary)
    inv=[{'Relative_Path':str(p.relative_to(out)).replace('\\','/'),'SHA256':T.sha(p),'Bytes':p.stat().st_size} for p in sorted(out.rglob('*')) if p.is_file()]
    T.table(out/'reports/Recovery_Final_Output_Inventory.csv',inv)
    result={'Scope':'STEP6_7_TARGETED_EXTERNAL_EVIDENCE_RECOVERY','Run_ID':out.name,'Status':tier_final['Status'],'Original_Failed_Receipt':T.pin(context['Old_Receipt_Path']),'Successor_Tier_Receipt':T.pin(out/'reports/Step6_Explanation_Reliability_Tier_Receipt.json'),'Successor_Tier_Table':T.pin(out/'results/Step6_Explanation_Reliability_Tiers.csv'),'External_Assessments':135,'Source_Assessments_Preserved_Unchanged':135,'Source_Row_Preservation':T.pin(out/'reports/Source_Row_Preservation.json'),'First_Unit_Gate':T.pin(out/'reports/First_External_Unit_Gate.json'),'Artifact_Resolution_Report':T.pin(out/'reports/External_Receipt_Artifact_Resolutions.json'),'Counts_By_Population':summary,'Diagnostics':T.pin(out/'reports/Recovery_Evidence_Diagnostics.csv'),'Final_Inventory':T.pin(out/'reports/Recovery_Final_Output_Inventory.csv'),'Frozen_Methods_And_Tolerances_Changed':False,'Source_Tiers_Reassigned':False,'Models_Retrained':False,'Explanations_Regenerated':False,'Stability_Recalculated':False,'Figures_Created':False,'Preserved_Three_Statuses':context['Binding']['Preserved_Statuses'],'Step6_Overall':'OPEN'}
    rp=out/'reports/External_Evidence_Recovery_Receipt.json';result['Receipt_Path']=str(rp);T.put(rp,result)
    print('SOURCE AND EXTERNAL COUNTS:',json.dumps(summary,indent=2));print('135 SOURCE ROWS AND REASONS: UNCHANGED');print('FINAL RECOVERY STATUS:',result['Status']);print('SUCCESSOR TIER TABLE:',result['Successor_Tier_Table']['Path']);print('EXACT RECOVERY RECEIPT:',rp);print('RECOVERY RECEIPT SHA256:',T.sha(rp));print('STEP6 OVERALL: OPEN');return result
