"""Completion-check-only successor. No model loading or scientific recalculation."""
from pathlib import Path
from datetime import datetime, timezone
import csv, hashlib, io, json, math, uuid, zipfile, xml.etree.ElementTree as ET
from collections import Counter, defaultdict

RUN_ID = 'S6_STABILITY_20261205T192604520351Z_486e33f6'
FREEZE_SHA = 'a51f2f7dbbc991ffec127460312d847bf480c4b71581756c37fe52b3929e6ac7'
REPORTING = 'REPORTED_DESCRIPTIVELY_BY_RESEARCHER_DECISION'
REASON = 'Across-refit counting rule not specified in frozen v6'
GAP = 'LR_COEFFICIENT_SIGN_CHANGE_RULE_NOT_SPECIFIED'
PROCS = ['P01','P02','P03','P04','CB01','CB03','CB04','LG01','LG04']
csv.field_size_limit(100000000)

def need(ok, message):
    if not ok: raise ValueError(message)

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''): h.update(b)
    return h.hexdigest()

def pin(path):
    p = Path(path)
    return {'Path':str(p), 'SHA256':sha(p), 'Bytes':p.stat().st_size}

def read(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f: return list(csv.DictReader(f))

def write(path, value):
    with Path(path).open('x', encoding='utf-8') as f: json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)

def csvwrite(path, data, fields=None):
    fields = fields or list(dict.fromkeys(k for r in data for k in r))
    with Path(path).open('x',encoding='utf-8',newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(data)

def checked(ref):
    p=Path(ref['Path']); need(p.is_file(),'Required exact file unavailable: '+str(p))
    need(sha(p)==ref['SHA256'],'Recorded SHA256 mismatch: '+str(p)); return p

def boolean(v): return str(v).lower() == 'true'

def number(v):
    try: return float(v)
    except (ValueError, TypeError): return float('nan')

def next_version(parent):
    values=[]
    for p in parent.glob('LR_DESCRIPTIVE_DECISION_v*_*'):
        try: values.append(int(p.name.split('_v',1)[1].split('_',1)[0]))
        except ValueError: pass
    return max(values,default=0)+1

def decision_record(version):
    return {
        'Decision_ID':'S6_LR_DESCRIPTIVE_REPORTING_20261205', 'Version':version,
        'Decision_Maker':'Hawraa Slaiman', 'Role':'researcher', 'Decision_Date':'2026-12-05',
        'Decision_Date_Precision':'DATE_ONLY; no decision time supplied', 'Stability_Run':RUN_ID,
        'Reporting_Status':REPORTING, 'Formal_Metric_Verification_Status':'NOT VERIFIED',
        'Formal_Metric_Definition_Status':'UNDEFINED_UNDER_FROZEN_V6',
        'Decision':'Report existing comparable LR coefficient evidence descriptively: positive, negative and zero counts; comparable refits out of 15; absent or noncomparable refits; minimum and maximum comparable coefficients.',
        'Sign_Change_Count':None, 'Reason':REASON, 'Reversal_Rate':'NOT CALCULATED',
        'Reversal_Classification':'NOT ASSIGNED', 'Scope':'LR coefficients across refits only',
        'Attribution_Direction_Results':'PRESERVED UNCHANGED; separate source-versus-external analysis',
        'Supervisor_Approval':'NOT CLAIMED', 'Frozen_v6':'PRESERVED UNCHANGED',
        'Closure_Authorization':'Not inferred from this descriptive reporting decision',
    }

def completion_checks(run, receipt, verification):
    checks=[]
    def check(name,ok,reason): checks.append({'Check_ID':name,'Status':'PASS' if bool(ok) else 'FAIL','Reason':reason})
    for row in verification:
        check('PRESERVED_CHECK::'+row['Check_ID'],row['Status']=='PASS',row.get('Details',''))
    pairs=rows(run/'results/Step6_Outer_Unit_Stability.csv')
    check('READBACK_OUTER_DISTINCT_135',len(pairs)==135 and len({r['Unit'] for r in pairs})==135,'One record for each distinct outer unit')
    check('READBACK_FIFTEEN_PER_PROCEDURE',Counter(r['Procedure'] for r in pairs)==Counter({p:15 for p in PROCS}),'Exact nine-procedure schedule')
    imp=rows(run/'results/Step6_Construct_Source_External.csv')
    check('READBACK_CONSTRUCT_KEYS',len(imp)==len({(r['Unit'],r['Population'],r['Construct']) for r in imp}),'No duplicate construct/population/unit keys')
    groups=defaultdict(list)
    for r in imp: groups[(r['Unit'],r['Population'])].append(r)
    check('READBACK_SHARES',all(abs(sum(number(r['Share']) for r in g)-1)<1e-10 for g in groups.values() if sum(number(r['Importance']) for r in g)>0),'Validate saved shares only; no scientific result replaced')
    weights=rows(run/'results/Step6_Fold_Weights.csv'); wg=defaultdict(list)
    for r in weights: wg[(r['Procedure'],r['Repetition'])].append(r)
    check('READBACK_MATCHED_WEIGHTS',len(weights)==135 and len(wg)==27 and all(len(g)==5 and len({r['Fold'] for r in g})==5 and abs(sum(number(r['Weight']) for r in g)-1)<1e-12 and all(boolean(r['Same_Weight_For_External']) for r in g) for g in wg.values()),'Same saved source-heldout weights on both populations')
    for key,lo,hi in [('SPEARMAN_RANK',-1,1),('KENDALL_TAUB',-1,1),('JACCARD',0,1),('COSINE_IMPORTANCE',0,1),('DIRECTION_AGREEMENT',0,1)]:
        check('READBACK_BOUNDS::'+key,all(lo-1e-12<=number(r[key])<=hi+1e-12 for r in pairs if r[key]!=''),'Missing metrics remain missing')
    top_ok=True
    for r in pairs:
        if r['JACCARD']=='': continue
        a=set(json.loads(r['Source_Top_Set_JSON'])); b=set(json.loads(r['External_Top_Set_JSON'])); k=3 if r['Configuration']=='STRICT' else 5
        top_ok &= len(a)==len(b)==k and abs(len(a&b)/len(a|b)-number(r['JACCARD']))<1e-12
        if k==3: top_ok &= number(r['JACCARD']) in (.5,1.)
    check('READBACK_TOP_SETS',top_ok,'Saved top sets reproduce saved Jaccard')
    comp=rows(run/'results/Step6_Full_Source_Compensation_Comparison.csv')
    check('READBACK_SIX_COMPENSATION',len(comp)==6 and len({r['Unit'] for r in comp})==6 and all(int(r['External_Unique_N'])==279 and boolean(r['Matched_Background']) for r in comp),'Six separate full-source comparisons only')
    boot=rows(run/'results/Step6_Conditional_Employee_Bootstrap.csv')
    outer=[r for r in boot if r['Bootstrap_Level']=='OUTER_UNIT']
    check('READBACK_BOOTSTRAP_135',len({r['Unit'] for r in outer})==135 and {r['Procedure'] for r in outer}==set(PROCS),'All 135 units represented with intervals or undefined reasons')
    check('READBACK_BOOTSTRAP_RULES',bool(boot) and all(int(r['Draws_Requested'])==2000 and int(r['Seed'])==61204 and 0<=int(r['Valid_Draws'])<=2000 and (r['Status']!='DEFINED' or int(r['Valid_Draws'])>=1900 and number(r['Lower_95'])<=number(r['Upper_95'])) for r in boot),'Read saved intervals; no bootstrap rerun')
    check('READBACK_RECEIPT_COUNTS',receipt['Point_Stability_Outer_Units']==135 and receipt['Frozen_Full_Source_Input_Units']==13,'Original receipt retains 135 outer and 13 full-source bindings')
    return checks

def governance_review(run, files):
    excerpts=[]
    for p in files:
        if p.suffix.lower()!='.docx' or 'frozen_snapshot' not in p.parts: continue
        root=ET.fromstring(zipfile.ZipFile(p).read('word/document.xml'))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}; section=''
        for index, paragraph in enumerate(root.findall('.//w:p',ns),1):
            text=''.join(t.text or '' for t in paragraph.findall('.//w:t',ns))
            if text.startswith('6.'): section=text
            if any(s in text.lower() for s in ['unresolved mandatory requirements','unavailable metrics','freeze authorization','every mandatory','governance','closure','waiv']):
                excerpts.append({'File':str(p),'SHA256':sha(p),'Section_Context':section,'Paragraph':index,'Exact_Text':text})
    code=run/'code/stability_finish.py'
    lines=code.read_text(encoding='utf-8').splitlines()
    for index,line in enumerate(lines,1):
        if 'blockers=' in line or 'complete=not blockers' in line:
            excerpts.append({'File':str(code),'SHA256':sha(code),'Line':index,'Exact_Text':line})
    return {'Status':'CLOSURE_AUTHORITY_NOT_ESTABLISHED','Scope':'Hash-verified frozen snapshot and original completion controls only; no broad Drive scan',
        'Supporting_Closure_Rule':None,'Excerpts':excerpts,
        'Finding':'The original completion control requires no critical unresolved gaps. No explicit exception authorizing closure with this undefined formal metric has been established by the verified available governance material. The reporting decision is not an acceptance-criterion amendment.',
        'Exact_Additional_Resolution_Needed':'An explicit documented amendment to the stability-batch acceptance criterion: retain the v6 metric as undefined/NOT VERIFIED, accept descriptive LR coefficient reporting in its place for this batch, and authorize closure conditional on all other mandatory checks passing. Record the decision maker and applicable authority. No extra supervisor approval is inferred; if an existing rule grants the researcher this authority, cite its exact file, hash, section and wording.',
        'Frozen_v6_Change_Required':False}

def main(project='/content/drive/MyDrive/Step6_Project', code_text=None):
    root=Path(project); run=root/'06_stability'/RUN_ID
    need(run.is_dir(),'Original exact stability run not accessible: '+str(run))
    parent=root/'06_stability'/'researcher_decisions'; parent.mkdir(parents=True,exist_ok=True)
    version=next_version(parent); tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
    out=parent/('LR_DESCRIPTIVE_DECISION_v'+str(version)+'_'+tag); out.mkdir()
    if code_text is not None:
        with (out/'Executed_Decision_Recording_Code.py').open('x',encoding='utf-8') as f: f.write(code_text)
    prior=sorted((p for p in parent.glob('LR_DESCRIPTIVE_DECISION_v*_*') if p!=out),key=lambda p:p.stat().st_mtime_ns)
    decision=decision_record(version); decision['Recorded_UTC']=datetime.now(timezone.utc).isoformat()
    decision['Supersedes_Decision_Record']=pin(prior[-1]/'Researcher_Decision.json') if prior and (prior[-1]/'Researcher_Decision.json').is_file() else None
    write(out/'Researcher_Decision.json',decision)
    original_refs=[]
    try:
        receipt_path=run/'reports/Step6_Stability_Completion_Receipt.json'; receipt=read(receipt_path)
        need(receipt['Run_ID']==RUN_ID,'Original receipt run identity differs')
        inventory_path=checked(receipt['Output_Inventory']); verified=[]
        for i,r in enumerate(rows(inventory_path),1):
            p=(run/r['Relative_Path']).resolve(); need(p.is_relative_to(run.resolve()),'Inventory path escapes original run')
            need(p.is_file() and p.stat().st_size==int(r['Bytes']) and sha(p)==r['SHA256'],'Original inventory identity changed: '+str(p)); verified.append(p)
            if i%100==0: print('ORIGINAL INVENTORY VERIFIED:',i,flush=True)
        expected={p.resolve() for p in verified}
        def saved(rel):
            p=run/rel; need(p.resolve() in expected,'Required result not bound by original inventory: '+str(p)); return p
        binding=read(run/'reports/Input_Binding.json'); need(binding['Status']=='PASS','Original input binding is not PASS')
        snapshots=[]
        for item in binding['Frozen_Snapshot_Files']:
            snapshots.append(checked({'Path':str(run/'frozen_snapshot'/item['File']),'SHA256':item['SHA256']}))
        for item in read(run/'code/Execution_Source_Hashes.json')['Files']:
            checked({'Path':str(run/'code'/item['File']),'SHA256':item['SHA256']})
        freeze=root/'09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041/frozen_package/Step6_Freeze_Receipt.json'
        checked({'Path':str(freeze),'SHA256':FREEZE_SHA})
        original_refs=[pin(receipt_path),pin(inventory_path),pin(freeze)]+[pin(p) for p in verified+snapshots]
        write(out/'Original_Evidence_Bindings.json',{'Observed_At_Successor_Recording_UTC':decision['Recorded_UTC'],'Receipt_Hash_Provenance':'Computed now to preserve this successor link; not claimed as a previously recorded approval hash','Files':original_refs})
        verification=rows(checked(receipt['Verification_Report']))
        checks=completion_checks(run,receipt,verification)
        source=saved('results/Step6_LR_Coefficient_Sign_Changes.csv'); descriptive=rows(source)
        need(bool(descriptive),'Original coefficient descriptive table empty')
        fields=['Procedure','Encoded_Term','Coding','Reference_Category','Category_Levels_JSON','Available_Comparable_Refits','Absent_Or_Noncomparable_Refits','Positive_Fits','Negative_Fits','Zero_Fits','Minimum_Per_Unit_Coefficient','Maximum_Per_Unit_Coefficient','Sign_Change_Count','Status','Reason']
        need(all(set(fields)<=set(r) for r in descriptive),'Required original descriptive evidence columns missing')
        for r in descriptive:
            n=int(r['Available_Comparable_Refits']); need(0<=n<=15,'Invalid comparable refit count')
            need(sum(int(r[k]) for k in ['Positive_Fits','Negative_Fits','Zero_Fits'])==n and int(r['Absent_Or_Noncomparable_Refits'])==15-n,'Coefficient count consistency failure')
            need(r['Sign_Change_Count']=='','Original formal sign-change metric unexpectedly populated')
            need(n==0 or math.isfinite(number(r['Minimum_Per_Unit_Coefficient'])) and math.isfinite(number(r['Maximum_Per_Unit_Coefficient'])) and number(r['Minimum_Per_Unit_Coefficient'])<=number(r['Maximum_Per_Unit_Coefficient']),'Invalid existing coefficient range')
            r.update(Registered_Refits=15,Reporting_Status=REPORTING,Formal_Metric_Definition_Status='UNDEFINED_UNDER_FROZEN_V6',Status='NOT VERIFIED',Reason=REASON,Researcher_Decision_ID=decision['Decision_ID'],Decision_Date='2026-12-05')
        csvwrite(out/('Step6_LR_Coefficients_Descriptive_Successor_v'+str(version)+'.csv'),descriptive)
        # Copy evidence tables byte-for-byte. No LR coefficient or attribution calculation occurs here.
        for rel in ['results/Step6_LR_Coefficient_Evidence.csv','results/Step6_LR_Term_Comparability.csv']:
            p=saved(rel)
            with (out/p.name).open('xb') as f: f.write(p.read_bytes())
        gaps=read(saved('private/Definition_Gaps.json'))
        other_gaps=[g for g in gaps if g.get('Critical') and g['Status']!='PASS' and g['Check_ID']!=GAP]
        other_blockers=[b for b in receipt.get('Blockers',[]) if b.get('Check_ID')!=GAP]
        for row in other_blockers: checks.append({'Check_ID':'CARRY_FORWARD::'+row['Check_ID'],'Status':row['Status'],'Reason':row.get('Reason',row.get('Details',''))})
        authority=governance_review(run,verified+snapshots); write(out/'Closure_Authority_Assessment.json',authority)
        csvwrite(out/('Step6_Completion_Checks_Successor_v'+str(version)+'.csv'),checks)
        for ref in original_refs: checked(ref)
        all_other=not other_gaps and not other_blockers and all(c['Status']=='PASS' for c in checks)
        formal={'Check_ID':GAP,'Verification_Status':'NOT VERIFIED','Formal_Metric_Definition_Status':'UNDEFINED_UNDER_FROZEN_V6','Reporting_Status':REPORTING,'Sign_Change_Count':None,'Reason':REASON}
        status={'Successor_Version':version,'Supersedes_Original_Receipt':pin(receipt_path),'Original_Run_ID':RUN_ID,'Decision':pin(out/'Researcher_Decision.json'),
            'Stability_Analysis_Batch_Complete':False,'Status':'OPEN_PENDING_ACCEPTANCE_CRITERION_AMENDMENT' if all_other else 'OPEN_OTHER_CHECKS_ALSO_UNRESOLVED','Step6_Overall':'OPEN',
            'All_Other_Mandatory_Completion_Checks_Pass':all_other,'Formal_Metric':formal,'Closure_Authority':pin(out/'Closure_Authority_Assessment.json'),
            'Supporting_Closure_Rule':None,'Remaining_Resolution':authority['Exact_Additional_Resolution_Needed'],'Other_Open_Items':other_gaps+other_blockers+[c for c in checks if c['Status']!='PASS'],
            'Scientific_Results_Recomputed':False,'Explanations_Regenerated':False,'Models_Refitted':False,'Frozen_v6_Modified':False,'Supervisor_Approval_Claimed':False,
            'Attribution_Direction_Results':'PRESERVED UNCHANGED','Original_Files_Preserved':True,'Exact_Successor_Folder':str(out)}
        report='Step 6 stability successor report v'+str(version)+'\n\nResearcher: Hawraa Slaiman. Decision date: 5 December 2026.\n\n'+json.dumps(status,indent=2,ensure_ascii=False)+'\n\nExisting counts and coefficient extrema were copied, not recalculated. Formal Sign_Change_Count remains missing. No reversal rate or classification was calculated or assigned. Source-versus-external attribution-direction results are unchanged.\n'
        with (out/('Step6_Stability_Successor_Report_v'+str(version)+'.txt')).open('x',encoding='utf-8') as f: f.write(report)
        status_path=out/('Step6_Stability_Successor_Status_v'+str(version)+'.json')
        status['Exact_Status_Report_Path']=str(status_path)
        write(status_path,status)
        manifest=[dict(File=p.name,**pin(p)) for p in sorted(out.iterdir()) if p.is_file()]
        write(out/'Successor_File_Hashes.json',{'Files':manifest,'Note':'Manifest excludes itself; its SHA256 is printed separately.'})
        print('REPORTING STATUS:',REPORTING)
        print('FORMAL METRIC: NOT VERIFIED; Sign_Change_Count missing')
        print('ALL OTHER MANDATORY COMPLETION CHECKS PASS:',all_other)
        print('STABILITY BATCH COMPLETE: False; STEP6 OVERALL: OPEN')
        print('FINAL BATCH STATUS:',status['Status'])
        print('EXACT SUCCESSOR STATUS REPORT:',status_path)
        print('STATUS REPORT SHA256:',sha(status_path))
        print('SUCCESSOR FOLDER:',out)
        print('INVENTORY SHA256:',sha(out/'Successor_File_Hashes.json'))
        print('NEEDED:',authority['Exact_Additional_Resolution_Needed'])
        return status
    except Exception as e:
        failure={'Status':'SUCCESSOR_BLOCKED','Stability_Analysis_Batch_Complete':False,'Step6_Overall':'OPEN','Error':type(e).__name__+': '+str(e),'Decision_Record':pin(out/'Researcher_Decision.json'),'Original_Run_Preserved':True}
        p=out/'BLOCKED_Status.json'; write(p,failure)
        print('FINAL BATCH STATUS: BLOCKED; STEP6 OVERALL: OPEN\nEXACT STATUS REPORT:',p,'\nERROR:',failure['Error'])
        raise

if __name__=='__main__': main()


"""Administrative closure under a new direct researcher decision, not v6 PASS."""
from pathlib import Path
from datetime import datetime,timezone
import json,uuid,hashlib

PROPOSAL_FOLDER='LR_COMPLETION_AMENDMENT_v1_20261205T202214005754Z_10fe7b36'
DESCRIPTIVE_FOLDER='LR_DESCRIPTIVE_DECISION_v1_20261205T201510134054Z_2a54a983'
STATUS_SHA='bea8e365c66287e0525060c39c8eb84ba286a47cd00e9f529b6e039844697c42'
INVENTORY_SHA='b41ff6f2d4fa49b98f6195fe42d4d633abde97a28484de9b30f6f0eca0f41fca'
DECISION_TEXT='''I, Hawraa Slaiman, record on 5 December 2026 a new internal governance decision, made after reviewing the stability results. For this stability batch only, I accept descriptive reporting of comparable LR coefficient signs as sufficient for researcher administrative closure, provided all other mandatory checks pass. This is my decision as researcher; it is not a claim that frozen v6 already granted this authority or that my supervisor approved it.'''

def close_batch(h, review, project='/content/drive/MyDrive/Step6_Project', code_text=None):
    root=Path(project);run=root/'06_stability'/h.RUN_ID;parent=root/'06_stability/researcher_decisions'
    proposal_dir=parent/PROPOSAL_FOLDER;descriptive_dir=parent/DESCRIPTIVE_FOLDER
    prior_path=h.checked({'Path':str(descriptive_dir/'Step6_Stability_Successor_Status_v1.json'),'SHA256':STATUS_SHA})
    old_inventory=h.checked({'Path':str(descriptive_dir/'Successor_File_Hashes.json'),'SHA256':INVENTORY_SHA})
    for row in h.read(old_inventory)['Files']:
        h.need(Path(row['Path']).resolve().is_relative_to(descriptive_dir.resolve()),'Descriptive inventory escapes its folder');h.checked(row)
    prior=h.read(prior_path);h.need(prior['Original_Run_ID']==h.RUN_ID,'Descriptive status belongs to another run')
    proposal_path=proposal_dir/'Proposed_Amendment_v1.json';proposal_status_path=proposal_dir/'Amendment_Status_Report.json'
    h.need(proposal_path.is_file() and proposal_status_path.is_file(),'Exact proposed amendment folder is unavailable: '+str(proposal_dir))
    for row in h.read(proposal_dir/'Successor_Hashes.json')['Files']:
        h.need(Path(row['Path']).resolve().is_relative_to(proposal_dir.resolve()),'Proposal inventory escapes its folder');h.checked(row)
    proposal=h.read(proposal_path);proposal_status=h.read(proposal_status_path)
    h.need(proposal['Stability_Run']==h.RUN_ID and proposal['Researcher']=='Hawraa Slaiman','Proposal identity differs')
    h.need(proposal_status['Predecessor']['SHA256']==STATUS_SHA,'Proposal not linked to exact descriptive predecessor')
    proposal_pins=[h.pin(p) for p in proposal_dir.rglob('*') if p.is_file()]
    n=max([int(p.name.split('_v',1)[1].split('_',1)[0]) for p in parent.glob('LR_ADMINISTRATIVE_CLOSURE_v*_*')]+[0])+1
    tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
    out=parent/('LR_ADMINISTRATIVE_CLOSURE_v'+str(n)+'_'+tag);out.mkdir()
    decision={'Decision_ID':'S6_RESEARCHER_ADMINISTRATIVE_CLOSURE_20261205','Version':n,'Decision_Maker':'Hawraa Slaiman','Role':'Researcher','Decision_Date':'2026-12-05','Recorded_UTC':datetime.now(timezone.utc).isoformat(),
        'Made_After_Reviewing_Stability_Results':True,'Timing_Attribution':'Researcher statement; decision time not supplied',
        'Decision_Type':'NEW_INTERNAL_GOVERNANCE_DECISION','Exact_Researcher_Statement':DECISION_TEXT,'Applicable_Batch':h.RUN_ID,
        'Applies_To_Proposed_Amendment':h.pin(proposal_path),'Administrative_Closure_Criterion':'Descriptive comparable LR coefficient reporting accepted for this batch only, conditional on all other mandatory checks passing and no applicable governing reservation to another authority.',
        'Scope':'Researcher administrative closure only; not formal v6 metric verification or Step6 overall completion',
        'Authority_Basis':'New direct researcher internal governance decision, not a claim of previously delegated frozen-v6 authority',
        'Supervisor_Approval_Claimed':False,'Sign_Change_Count':None,'Formal_Metric_Status':'NOT VERIFIED','Reason':h.REASON,
        'Reversal_Rate':'NOT CALCULATED','Reversal_Classification':'NOT ASSIGNED','Attribution_Direction_Results':'UNCHANGED'}
    h.write(out/'New_Internal_Governance_Decision.json',decision)
    try:
        old=h.read(descriptive_dir/'Original_Evidence_Bindings.json')
        for i,row in enumerate(old['Files'],1):
            h.checked(row)
            if i%100==0:print('PRESERVED EVIDENCE VERIFIED:',i,flush=True)
        original_receipt_path=h.checked(prior['Supersedes_Original_Receipt']);original_receipt=h.read(original_receipt_path)
        for row in h.read(run/'code/Execution_Source_Hashes.json')['Files']:
            h.checked({'Path':str(run/'code'/row['File']),'SHA256':row['SHA256']})
        governance=[]
        for row in review['Reviewed_Files']:
            p=run/'frozen_snapshot/accepted_v6_snapshot'/row['File'];h.checked({'Path':str(p),'SHA256':row['SHA256']});governance.append(h.pin(p))
        reservation={**review,'Runtime_Verified_Files':governance,'New_Governance_Decision':h.pin(out/'New_Internal_Governance_Decision.json'),
            'Decision_Does_Not_Claim_Frozen_v6_Delegation':True,'No_Universal_Absence_Claim':'Assessment covers the identified frozen v6 plan, six registers and bound available evidence; no assertion about unidentified institutional rules.'}
        h.write(out/'Governing_Reservation_Assessment.json',reservation)
        checks=h.completion_checks(run,original_receipt,h.rows(h.checked(original_receipt['Verification_Report'])))
        other_original=[r for r in original_receipt.get('Blockers',[]) if r.get('Check_ID')!=h.GAP]
        other_prior=prior.get('Other_Open_Items',[])
        for row in other_original+other_prior:checks.append({'Check_ID':'CARRY_FORWARD::'+row['Check_ID'],'Status':row.get('Status','NOT VERIFIED'),'Reason':row.get('Reason',row.get('Details',''))})
        # Read existing descriptive evidence. Never aggregate/recalculate coefficients.
        candidates=list(descriptive_dir.glob('Step6_LR_Coefficients_Descriptive_Successor_v1.csv'))
        h.need(len(candidates)==1,'Exact descriptive coefficient successor unavailable')
        coeff=candidates[0];cr=h.rows(coeff)
        h.need(bool(cr) and all(r['Sign_Change_Count']=='' and r['Status']=='NOT VERIFIED' and r['Reason']==h.REASON and r['Reporting_Status']==h.REPORTING for r in cr),'Descriptive/formal metric status changed')
        original_table=run/'results/Step6_LR_Coefficient_Sign_Changes.csv';oldrows=h.rows(original_table)
        keys=['Procedure','Encoded_Term','Coding','Reference_Category','Category_Levels_JSON']
        values=['Positive_Fits','Negative_Fits','Zero_Fits','Available_Comparable_Refits','Absent_Or_Noncomparable_Refits','Minimum_Per_Unit_Coefficient','Maximum_Per_Unit_Coefficient']
        def keyed(rs):
            result={tuple(r[k] for k in keys):tuple(r[k] for k in values) for r in rs}
            h.need(len(result)==len(rs),'Duplicate descriptive coefficient keys');return result
        same=keyed(cr)==keyed(oldrows)
        checks.append({'Check_ID':'DESCRIPTIVE_COUNTS_AND_RANGES_UNCHANGED','Status':'PASS' if same else 'FAIL','Reason':'Exact saved strings compared by encoded term, coding and reference; no numeric recomputation'})
        all_other=prior['All_Other_Mandatory_Completion_Checks_Pass'] is True and all(r['Status']=='PASS' for r in checks)
        h.csvwrite(out/'Completion_Checks_Only.csv',checks)
        reservation_found=review['Applicable_Explicit_Reservation_Found']
        complete=all_other and not reservation_found
        with (out/coeff.name).open('xb') as f:f.write(coeff.read_bytes())
        with (out/'Step6_LR_Term_Comparability.csv').open('xb') as f:f.write((descriptive_dir/'Step6_LR_Term_Comparability.csv').read_bytes())
        if code_text is not None:
            with (out/'Executed_Closure_Code.py').open('x',encoding='utf-8') as f:f.write(code_text)
        for row in old['Files']+proposal_pins:h.checked(row)
        h.checked({'Path':str(prior_path),'SHA256':STATUS_SHA});h.checked({'Path':str(old_inventory),'SHA256':INVENTORY_SHA})
        status='CLOSED_BY_RESEARCHER_UNDER_DATED_AMENDMENT' if complete else 'OPEN_EXPLICIT_GOVERNING_RESERVATION' if reservation_found else 'OPEN_OTHER_MANDATORY_CHECKS_FAILED'
        receipt={'Receipt_Type':'RESEARCHER_ADMINISTRATIVE_CLOSURE_WITH_DOCUMENTED_LIMITATION','Version':n,'Run_ID':h.RUN_ID,
            'Administrative_Status':status,'Administrative_Status_Text':'Closed by researcher under dated amendment.' if complete else 'Open; existing administrative status preserved.',
            'Researcher_Administrative_Batch_Closed':complete,'Stability_Analysis_Batch_Complete_For_Researcher_Administration':complete,
            'Formal_Frozen_v6_Verification_Outcome':original_receipt['Status'],'Original_v6_Outcome_Modified':False,
            'Formal_Metric_Status':'NOT VERIFIED','Formal_Metric_Definition_Status':'UNDEFINED_UNDER_FROZEN_V6','Sign_Change_Count':None,'Formal_Metric_Reason':h.REASON,
            'Reporting_Status':h.REPORTING,'All_Other_Mandatory_Checks_Pass':all_other,'Step6_Overall':'OPEN',
            'New_Governance_Decision':h.pin(out/'New_Internal_Governance_Decision.json'),'Original_Receipt':h.pin(original_receipt_path),'Previous_Descriptive_Status':h.pin(prior_path),
            'Prior_Proposal':h.pin(proposal_path),'Prior_Proposal_Status':h.pin(proposal_status_path),'Reservation_Assessment':h.pin(out/'Governing_Reservation_Assessment.json'),
            'Completion_Checks':h.pin(out/'Completion_Checks_Only.csv'),'Descriptive_Evidence':h.pin(coeff),
            'Limitation':'The undefined frozen-v6 across-refit sign-change metric is not verified. Administrative closure accepts descriptive coefficient evidence only; no reversal rate/classification is inferred. This decision was made after inspection of stability results.',
            'Supervisor_Approval_Claimed':False,'Approval_Request_Sent':False,'Scientific_Results_Recomputed':False,'Models_Refitted':False,'Explanations_Regenerated':False,
            'Original_Files_Preserved':True,'Frozen_v6_Changed':False,'Attribution_Direction_Results':'UNCHANGED',
            'Blocking_Requirements':review.get('Blocking_Requirements',[]) if reservation_found else [r for r in checks if r['Status']!='PASS']}
        path=out/'Researcher_Administrative_Closure_Receipt.json';receipt['Receipt_Path']=str(path);h.write(path,receipt)
        h.write(out/'Successor_File_Hashes.json',{'Files':[h.pin(p) for p in sorted(out.iterdir()) if p.is_file()]})
        print('ALL OTHER MANDATORY COMPLETION CHECKS PASS:',all_other)
        print('FINAL ADMINISTRATIVE STATUS:',receipt['Administrative_Status_Text'])
        print('FORMAL METRIC: NOT VERIFIED; Sign_Change_Count missing')
        print('ORIGINAL v6 VERIFICATION OUTCOME:',original_receipt['Status'],'(unchanged)')
        print('STEP6 OVERALL: OPEN\nEXACT RECEIPT:',path,'\nRECEIPT SHA256:',h.sha(path))
        return receipt
    except Exception as e:
        p=out/'BLOCKED_Status.json';h.write(p,{'Status':'OPEN_CHECK_FAILED','Error':type(e).__name__+': '+str(e),'Step6_Overall':'OPEN','Original_Status_Preserved':True,'Researcher_Administrative_Batch_Closed':False})
        print('FINAL STATUS: OPEN_CHECK_FAILED\nEXACT STATUS REPORT:',p,'\nERROR:',e);raise
