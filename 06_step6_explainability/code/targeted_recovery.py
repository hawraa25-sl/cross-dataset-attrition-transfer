"""Versioned local-case recovery. Parent selections and artifacts remain immutable."""
from pathlib import Path
from collections import Counter,defaultdict
import json,hashlib,shutil
PARENT='S6_LOCAL_CASES_20261206T190122096376Z_253a9dbe'
PARENT_LOCK_SHA='0400e4b8ccb288dc87baf454bee6365cea004d6c26df20778bb9c565ad8db6e4'

def start(S,root,runtime_source,recovery_source,resume=None):
    c=S.begin(root,runtime_source,resume=resume);c=S.bind(c)
    if not c['Ready']:S.blocked_report(c);return c
    parent=Path(root)/'10_reports'/PARENT;lp=parent/'private/Selection_Lock.json';lock=S.obj(c,{'Path':str(lp),'SHA256':PARENT_LOCK_SHA});S.need(lock['Freeze_SHA256']==S.FREEZE and lock['Original_Attribution_Values_Opened'] is False,'Parent lock scope/order differs');oldcode=parent/'code/local_case_runtime.py';S.checked(c,{'Path':str(oldcode),'SHA256':lock['Code_SHA256']})
    for ref in lock['Input_Pins']+list(lock['Outputs'].values()):S.checked(c,ref)
    selected=S.read(Path(lock['Outputs']['Selections']['Path']));slots=S.rows(Path(lock['Outputs']['Slots']['Path']));audit=S.rows(Path(lock['Outputs']['Candidates']['Path']));proofs=S.read(Path(lock['Outputs']['Prediction_Bindings']['Path']));fresh={r['Case_Slot_ID']:r for r in c['Slots']}
    S.need(len(slots)==len(fresh)==176 and {r['Case_Slot_ID'] for r in slots}==set(fresh),'Parent/frozen slot coverage differs');S.need(len(selected)==61 and sum(r['Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' for r in slots)==27 and sum(r['Status'].startswith('BLOCKED') for r in slots)==88,'Parent diagnostic counts differ from supplied61/27/88')
    for a in selected:S.need(a['Slot']==fresh[a['Slot']['Case_Slot_ID']],'Previously selected slot changed from frozen rule')
    S.need({a['Slot']['Case_Slot_ID'] for a in selected}=={r['Case_Slot_ID'] for r in slots if r['Status']=='SELECTED_LOCKED'},'Parent selected manifest/coverage mismatch')
    c['Recovery_Parent']={'Folder':str(parent),'Lock':S.pin(lp),'Selected':selected,'Slots':slots,'Audit':audit,'Proofs':proofs};code=c['Out']/'code/targeted_recovery.py'
    if code.exists():S.need(code.read_text(encoding='utf-8')==recovery_source,'Resume recovery code changed')
    else:code.write_text(recovery_source,encoding='utf-8')
    if not (c['Out']/'reports/Recovery_Scope.json').exists():S.put(c['Out']/'reports/Recovery_Scope.json',{'Parent_Lock':S.pin(lp),'Parent_Selected_Slots':61,'Parent_Legitimately_Unavailable_Slots':27,'Parent_Blocked_Slots':88,'Original_Selected_Cases_Will_Not_Be_Replaced':True,'Repair_Scope':'Two recorded request/result pin schemas; independent threshold readback when legacy flag absent; waterfall layout and figure cleanup only','Selection_Rules_Thresholds_And_Tolerances_Changed':False,'Original_Files_Modified':False})
    print('RECOVERY SUCCESSOR:',c['Out']);print('PARENT LOCK VERIFIED;61 selections and27 unavailable slots will be preserved.');return c

def select_and_lock(S,c):
    S.need(c['Ready'] and not c['Attributions_Opened'],'Bind first; never select after reading individual attributions');parent=c['Recovery_Parent'];out=c['Out'];slotmap={r['Case_Slot_ID']:r for r in c['Slots']};rules={r['Case_Slot_ID']:r for r in c['Rules']};coverage={r['Case_Slot_ID']:dict(r) for r in parent['Slots']};selected=json.loads(json.dumps(parent['Selected']));oldcodes={a['Case_Code'] for a in selected};audits=list(parent['Audit']);c['Unit_Prediction_Proofs']=dict(parent['Proofs']);groups=defaultdict(list)
    commit=out/'private/Selection_Lock_Commit.json'
    if commit.exists():
        ref=S.read(commit)['Lock'];lock=S.obj(c,ref);S.need(lock['Code_SHA256']==S.sha(out/'code/local_case_runtime.py') and lock['Parent_Lock']==parent['Lock'],'Successor lock code/parent differs')
        for item in lock['Input_Pins']+list(lock['Outputs'].values()):S.checked(c,item)
        c.update(Lock=lock,Lock_Pin=ref,Selected=S.read(out/'private/Locked_Selections.json'),Slots_Coverage=S.rows(out/'reports/Step6_Local_Case_Slot_Coverage.csv'));print('REUSED EXISTING SUCCESSOR LOCK; no case selection repeated.');return lock
    for row in parent['Slots']:
        if row['Status'].startswith('BLOCKED'):groups[(row['Procedure'],row['Population'])].append(slotmap[row['Case_Slot_ID']])
    new=[]
    for (proc,pop),slots in groups.items():
        try:
            S.need(all(rules[r['Case_Slot_ID']]['Rule_Status']=='VERIFIED' for r in slots),'Frozen selection rule blocked');uids=json.loads(slots[0]['Eligible_Fitting_Units_JSON']);S.need(all(json.loads(r['Eligible_Fitting_Units_JSON'])==uids for r in slots),'Panel unit scope differs');pool=[a for uid in uids for a in S.prepare_unit(c,uid,pop)];keys=[(a['Dataset'],a['Row_ID']) for a in pool];S.need(len(pool)==len(set(keys))==int(slots[0]['Cohort_Eligible_N']),'Recovered OOF/full-source employee coverage incomplete')
            for a in pool:audits.append({k:a[k] for k in ['Row_ID','Dataset','Unit','Procedure','Population','Probability','Threshold','Outcome','Predicted','Category','Distance','Case_Hash']})
            for slot in slots:
                eligible,chosen,rank=S.choose(pool,slot['Slot'],c['Settings']['Local']);row=coverage[slot['Case_Slot_ID']];row.update(Unique_Eligible_Employees=len(pool),Candidate_Count=len(eligible),Selected_Count=int(chosen is not None),Status='SELECTED_LOCKED' if chosen else 'UNAVAILABLE_NO_ELIGIBLE_CASE',Reason='' if chosen else 'No eligible candidate at requested frozen slot rank '+str(rank),Tie_Break='Frozen SHA256; near/confidence primary order then hash')
                if chosen:new.append({'Slot':slot,'Candidate':chosen,'Selection_Rank':rank})
            print('RECOVERED SELECTION EVIDENCE:',proc,pop,'— no attribution values read')
        except Exception as e:
            for slot in slots:coverage[slot['Case_Slot_ID']].update(Status='BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE',Reason=type(e).__name__+': '+str(e))
            print('STILL BLOCKED:',proc,pop,type(e).__name__+': '+str(e))
    order={r['Case_Slot_ID']:i for i,r in enumerate(c['Slots'])};new.sort(key=lambda a:order[a['Slot']['Case_Slot_ID']]);startnum=max(int(code[2:]) for code in oldcodes)
    for i,a in enumerate(new,startnum+1):a['Case_Code']='LC'+str(i).zfill(3);coverage[a['Slot']['Case_Slot_ID']]['Case_Code']=a['Case_Code']
    selected+=new;dups=Counter((a['Candidate']['Dataset'],a['Candidate']['Row_ID']) for a in selected)
    for a in selected:a['Same_Employee_Selected_Slots']=dups[(a['Candidate']['Dataset'],a['Candidate']['Row_ID'])]
    # Invariants use all selection-determining fields. Only the duplicate-count
    # metadata is refreshed for the larger successor selection population.
    newby={a['Case_Code']:a for a in selected};preserved=[]
    for old in parent['Selected']:
        now=newby[old['Case_Code']];S.need(all(now[k]==old[k] for k in ['Slot','Candidate','Selection_Rank','Case_Code']),'Previously locked case changed');preserved.append({'Case_Code':old['Case_Code'],'Selection_Core_SHA256':hashlib.sha256(S.jb({k:old[k] for k in ['Slot','Candidate','Selection_Rank','Case_Code']})).hexdigest(),'Status':'IDENTICAL_LOCKED_SELECTION'})
    for old in parent['Slots']:
        if old['Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE':S.need(coverage[old['Case_Slot_ID']]==old,'Legitimate parent unavailable slot changed')
    cov=[coverage[r['Case_Slot_ID']] for r in c['Slots']];S.table(out/'reports/Step6_Local_Case_Slot_Coverage.csv',cov);S.put(out/'private/Locked_Selections.json',selected);S.table(out/'private/Candidate_Selection_Audit.csv',audits,['Row_ID','Dataset','Unit','Procedure','Population','Probability','Threshold','Outcome','Predicted','Category','Distance','Case_Hash']);S.put(out/'private/Unit_Prediction_Bindings.json',c['Unit_Prediction_Proofs'])
    cross=[{'Case_Code':a['Case_Code'],'Case_Slot_ID':a['Slot']['Case_Slot_ID'],'Dataset':a['Candidate']['Dataset'],'Row_ID':a['Candidate']['Row_ID'],'Unit':a['Candidate']['Unit'],'Same_Employee_Selected_Slots':a['Same_Employee_Selected_Slots'],'Prediction_Reference_JSON':json.dumps(a['Candidate']['Prediction_Reference']),'Model_SHA256':a['Candidate']['Model_SHA256'],'Background_SHA256':a['Candidate']['Background_SHA256']} for a in selected];S.table(out/'private/Case_Code_Crosswalk.csv',cross,list(cross[0]));S.put(out/'reports/Parent_Selection_Preservation.json',{'Parent_Lock':parent['Lock'],'Preserved_Selections':preserved,'Original_61_Codes_And_Selection_Determining_Fields_Unchanged':True,'Original_27_Unavailable_Slots_Unchanged':True,'New_Selections_Restricted_To_Formerly_Blocked_Slots':True,'Duplicate_Counts_Refreshed_For_Successor_Scope':True})
    outputs={n:S.pin(out/p) for n,p in [('Prediction_Bindings','private/Unit_Prediction_Bindings.json'),('Selections','private/Locked_Selections.json'),('Crosswalk','private/Case_Code_Crosswalk.csv'),('Candidates','private/Candidate_Selection_Audit.csv'),('Slots','reports/Step6_Local_Case_Slot_Coverage.csv'),('Rules','reports/Frozen_Local_Selection_Rules.csv')]};lock={'Status':'SUCCESSOR_SELECTION_LOCKED_BEFORE_NEW_ATTRIBUTION_RETRIEVAL','Frozen_Slots':len(c['Slots']),'Selected_Slots':len(selected),'Distinct_Selected_Employees':len(dups),'Freeze_SHA256':S.FREEZE,'Code_SHA256':S.sha(out/'code/local_case_runtime.py'),'Parent_Lock':parent['Lock'],'Previously_Locked_Selections_Preserved':61,'Newly_Selected_Formerly_Blocked_Slots':len(new),'Original_Attribution_Values_Opened':False,'Original_61_Explanations_Already_Viewed_In_Parent':True,'New_Slot_Selection_Uses_Predictions_Only':True,'Input_Pins':list(c['Pins'].values()),'Outputs':outputs,'No_Replacement_After_Explanation':True};lp=out/'private/Selection_Lock.json';S.put(lp,lock);S.put(out/'private/Selection_Lock_Commit.json',{'Lock':S.pin(lp),'Status':'COMMITTED_IMMUTABLE_SUCCESSOR_SELECTION'});c.update(Lock=lock,Lock_Pin=S.pin(lp),Selected=selected,Slots_Coverage=cov)
    print('SUCCESSOR LOCK:',lp);print('SHA256:',S.sha(lp));print('61 parent selections unchanged;',len(new),'new selections from previously blocked slots.');return lock

def reuse_verified_and_retry(S,c):
    S.need(c.get('Lock'),'Commit successor selection before reading case attribution values');parent=c['Recovery_Parent'];folder=Path(parent['Folder']);bycode={a['Case_Code']:a for a in c['Selected']};reuse=[];failures=[]
    # Read original checkpoints only after ALL successor selections are locked.
    original=[]
    for old in parent['Selected']:
        p=folder/'private'/('CASE_CHECKPOINT_'+old['Case_Code']+'.json');S.need(p.is_file(),'Original checkpoint missing: '+str(p));S.checked(c,S.pin(p));r=S.read(p);S.need(r['Lock_SHA256']==PARENT_LOCK_SHA,'Original checkpoint lock differs');original.append((old,p,r))
    counts=Counter(r['Check']['Status'] for _,_,r in original);S.need(counts=={'PASS':40,'FAIL':21},'Original checkpoint counts differ from recorded40PASS/21FAIL')
    for old,p,r in original:
        code=old['Case_Code'];a=bycode[code]
        if r['Check']['Status']!='PASS':failures.append({'Case_Code':code,'Original_Checkpoint':S.pin(p),'Original_Failure':r['Check']['Reason'],'Retry_Same_Locked_Employee':True});continue
        # Reverify against the original saved contribution values; never compute
        # new SHAP or redraw a previously passing figure.
        observed,cc,ref=S.get_explanation(c,a)
        for key,value in observed.items():
            if key!='Same_Employee_Selected_Slots':S.need(r['Case'][key]==value,'Original verified case differs from exact locked saved explanation: '+key)
        S.need(r['Contributions']==cc,'Original verified contributions differ from saved source');S.checked(c,r['Private_Trace']['Explanation_Reference']);S.need(r['Private_Trace']['Explanation_Reference']['SHA256']==ref['SHA256'],'Original explanation reference differs');dest=c['Out']/'publication/figures'/code;dest.mkdir(exist_ok=True);outputpins=[]
        for pin0 in r['Output_Pins']:
            src=S.checked(c,pin0);S.need(src.resolve().is_relative_to((folder/'publication/figures'/code).resolve()),'Original output pin outside exact case publication folder');to=dest/src.name
            if not to.exists():shutil.copyfile(src,to)
            S.need(S.sha(to)==pin0['SHA256'],'Copied verified output changed');outputpins.append(S.pin(to))
        S.need({x.suffix for x in dest.iterdir()}=={'.svg','.pdf','.png','.csv','.md'},'Original verified case export set incomplete')
        copied={**r,'Lock_SHA256':c['Lock_Pin']['SHA256'],'Case':observed,'Output_Pins':outputpins,'Reuse_Provenance':{'Original_Checkpoint':S.pin(p),'Original_Lock':parent['Lock'],'Figures_Redrawn':False,'Values_Recomputed':False,'Duplicate_Count_Metadata_Only_Refreshed':True}};cp=c['Out']/'private'/('CASE_CHECKPOINT_'+code+'.json')
        if cp.exists():S.need(S.read(cp)==copied,'Existing reused case checkpoint differs')
        else:S.put(cp,copied)
        reuse.append({'Case_Code':code,'Original_Checkpoint':S.pin(p),'Export_Files_Copied_Byte_For_Byte':True,'Exports':[{'File':q.name,'SHA256':S.sha(q)} for q in sorted(dest.iterdir())],'Figures_Redrawn':False})
    for name,value in [('Verified40_Reuse.json',reuse),('Original21_Failure_Preservation.json',failures)]:
        p=c['Out']/'reports'/name
        if p.exists():S.need(S.read(p)==value,'Recovery provenance changed')
        else:S.put(p,value)
    print('40 VERIFIED CASES REUSED — original exported bytes unchanged; no redraw.');return S.retrieve(c)

def finish(S,c):
    p=c['Out']/'reports/Targeted_Recovery_Completion_Receipt.json'
    if p.exists():S.final_readback(c);return S.read(p)
    layout=[]
    reused={r['Case_Code'] for r in S.read(c['Out']/'reports/Verified40_Reuse.json')}
    for case in c['Cases']:
        if case['Explanation_Status']!='VERIFIED' or case['Case_Code'] in reused:continue
        p=c['Out']/'reports/figure_layout'/(case['Case_Code']+'.json');S.need(p.is_file(),'Verified case missing its saved layout readback');r=S.read(p);S.need(r['All_Text_Within_Canvas'] is True,'Saved figure layout did not pass')
        for ref in r['Export_Pins']:S.checked(c,ref)
        layout.append(r)
    if not (c['Out']/'reports/Waterfall_Layout_Verification.json').exists():S.put(c['Out']/'reports/Waterfall_Layout_Verification.json',layout)
    main=S.final_readback(c);parent=c['Recovery_Parent']
    for ref in parent['Lock'],*S.read(Path(parent['Lock']['Path']))['Outputs'].values():S.checked(c,ref)
    selected={a['Case_Code']:a for a in c['Selected']}
    for old in parent['Selected']:
        now=selected[old['Case_Code']];S.need(all(now[k]==old[k] for k in ['Slot','Candidate','Selection_Rank','Case_Code']),'Original selected case changed during recovery')
    complete=main['Step6_8_Complete'];result={'Status':'LOCAL_CASE_TARGETED_RECOVERY_COMPLETE' if complete else 'LOCAL_CASE_TARGETED_RECOVERY_INCOMPLETE','Step6_8_Complete':complete,'Step6_Overall':'OPEN','Parent_Selection_Lock':parent['Lock'],'Successor_Selection_Lock':c['Lock_Pin'],'Successor_Reporting_Receipt':S.pin(Path(main['Receipt_Path'])),'Preserved_Parent_Selected_Slots':61,'Preserved_Parent_Unavailable_Slots':27,'Previously_Verified_Cases_Reused_Without_Redrawing':40,'Previously_Failed_Cases_Retried_For_Same_Employee':21,'Newly_Selected_Formerly_Blocked_Slots':c['Lock']['Newly_Selected_Formerly_Blocked_Slots'],'Final_Selected_Slots':main['Selected_Slots'],'Final_Distinct_Employees':main['Distinct_Selected_Employees'],'Final_Unavailable_Slots':main['Legitimately_Unavailable_Slots'],'Final_Technical_Blockers':main['Technical_Blockers'],'Exact_Run_Folder':str(c['Out']),'Report_Path':main['Slot_Coverage']['Path'],'Preservation_Report':S.pin(c['Out']/'reports/Parent_Selection_Preservation.json'),'Verified40_Reuse':S.pin(c['Out']/'reports/Verified40_Reuse.json'),'Layout_Checks':S.pin(c['Out']/'reports/Waterfall_Layout_Verification.json'),'Models_Retrained':False,'SHAP_Regenerated':False,'Rules_Or_Scientific_Tolerances_Changed':False,'Old_Files_Modified':False};p=c['Out']/'reports/Targeted_Recovery_Completion_Receipt.json';result['Receipt_Path']=str(p);S.put(p,result)
    print('TARGETED RECOVERY COMPLETE:',complete,'; STEP6 OVERALL: OPEN');print('RUN:',c['Out']);print('REPORT:',main['Slot_Coverage']['Path']);print('RECEIPT:',p);print('RECEIPT SHA256:',S.sha(p));return result
