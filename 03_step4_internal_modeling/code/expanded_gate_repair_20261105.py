"""Targeted Expanded transfer-input repair. No Step4 assessment or training rerun."""
from pathlib import Path
from datetime import datetime, timezone
from html import escape,unescape
import hashlib, importlib.util, json, platform, re, shutil, sys, uuid
import pandas as pd

KEY='STEP5_EXPANDED'
MASTER='IBM_Transfer_Master_PerformanceCorrected_v1.csv'
EXPANDED='IBM_Expanded_Transfer_Source_PerformanceCorrected_v1.csv'
RECORD_ROLES=['HASH_REGISTER','INPUT_MANIFEST','SCALE','DICTIONARY','EXPANDED_FEATURES','VARIABLE_INVENTORY','CONFIG_DEFINITIONS','STRICT_FEATURES','RATINGS','IBM_MASTER','IBM_STRICT','HR_MASTER','HR_STRICT']
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def read(p):return pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig').astype(object)
def put(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
def save(p,v):put(p,(json.dumps(v,indent=2,ensure_ascii=False,default=str)+'\n').encode('utf-8'))
def csv(p,t):put(p,t.to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))
def inside(root,rel):
    p=(Path(root)/rel).resolve();need(p.is_relative_to(Path(root).resolve()),'Unsafe relative path');return p
def mod(p,name):
    previous=sys.dont_write_bytecode;sys.dont_write_bytecode=True
    try:
        s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
    finally:sys.dont_write_bytecode=previous
def seal_check(root,filename='Final_Seal.json'):
    root=Path(root);s=load(root/filename)
    for rel,h in s['Files'].items():
        p=inside(root,rel);need(len(h)==64 and p.is_file() and sha(p)==h,'Changed/missing sealed file: '+str(p))
    return s
def replace_file(out,name,writer):
    """Archive only the COPIED old control inside the NEW version; never touch prior."""
    p=Path(out)/name
    if p.exists():
        historical=Path(out)/'Preserved_Prior_Controls'/name;historical.parent.mkdir(parents=True,exist_ok=True)
        need(not historical.exists(),'Historical copy already exists: '+str(historical));p.rename(historical)
    writer(p)

def report_update(text,details,active):
    """Change only Expanded gate rows; keep every scientific/other row unchanged."""
    replaced=0
    def table_change(match):
        nonlocal replaced
        table=match.group();head=re.search(r'<thead\b.*?</thead>',table,re.S|re.I)
        if not head:return table
        plain=lambda s:unescape(re.sub('<[^>]+>','',s)).strip()
        names=[plain(x) for x in re.findall(r'<th\b[^>]*>(.*?)</th>',head.group(),re.S|re.I)]
        def row_change(rowmatch):
            nonlocal replaced
            row=rowmatch.group();cells=list(re.finditer(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',row,re.S|re.I))
            if not any(plain(x.group(1))==KEY for x in cells):return row
            need(len(cells)==len(names),'Expanded report row/header dimensions differ')
            values={'Status':'PASS','Details':details,'Observed_Result':details,'Required_Action':'','Evidence_Path':str(Path(active['Folder'])/'Step5_Performance_Correction_Evidence.json'),'Evidence_SHA256':active['Evidence_SHA256']}
            for col,cell in reversed(list(zip(names,cells))):
                if col in values:
                    a,b=cell.span(1);row=row[:a]+escape(values[col])+row[b:]
            replaced+=1;return row
        return re.sub(r'<tr\b.*?</tr>',row_change,table,flags=re.S|re.I)
    revised=re.sub(r'<table\b.*?</table>',table_change,text,flags=re.S|re.I)
    need(replaced>=1,'No Expanded-input report row was found for the targeted update')
    revised=revised.replace('Step5 status: NOT VERIFIED — SEE HANDOFF.','Step5 status: INPUT/PREPROCESSING CHECKS PASS; TRANSFER TRAINING NOT STARTED.')
    old=re.findall(r'<table\b.*?</table>',text,re.S|re.I);new=re.findall(r'<table\b.*?</table>',revised,re.S|re.I)
    need(len(old)==len(new),'Report table count changed')
    for a,b in zip(old,new):
        if KEY not in a:need(a==b,'An unrelated scientific/report table changed')
        else:
            # Removing the one affected gate row must leave identical remaining rows.
            strip=lambda v:re.sub(r'<tr\b[^>]*>.*?</tr>',lambda x:'' if re.search(r'>\s*'+KEY+r'\s*</t[dh]>',x.group(),re.I) else x.group(),v,flags=re.S|re.I)
            need(strip(a)==strip(b),'An unrelated row in an affected governance table changed')
    return revised,replaced

def check_correction(folder,c,expected,original_hashes):
    folder=Path(folder);s=seal_check(folder,'Correction_Seal.json');e=load(folder/'Step5_Performance_Correction_Evidence.json')
    need(s['Status']==e['Status']=='COMPLETE_VERIFIED_PERFORMANCE_CORRECTION','Incomplete correction evidence')
    need(e['Verified_Rows']==1470 and e['Changed_Cells']==1244 and e['Changed_Column']=='Performance_Common','Unexpected correction scope/counts')
    need(e['All_Other_Predictors_Targets_IDs_And_Order_Unchanged'] is True and e['Step4_Internal_Datasets_Modified'] is False and e['Any_Model_Fitting'] is False,'Correction changed forbidden fields or scope')
    need(e['Executed_Source_SHA256']==c['DELIVERY_SOURCES']['correct_ibm_performance.py'],'Correction source identity differs')
    need(e['Original_Input_SHA256']==original_hashes,'Correction refers to different original recorded source identities')
    for name in [MASTER,EXPANDED]:
        p=folder/name;need(sha(p)==c['CORRECTED_IBM_SHA256'],'Corrected bytes differ from registered deterministic derivative: '+str(p))
        need(read(p).equals(expected),'Every-row performance/nonperformance validation failed: '+str(p))
    return {'Folder':str(folder),'Master_Path':str(folder/MASTER),'Expanded_Path':str(folder/EXPANDED),'Master_SHA256':sha(folder/MASTER),'Expanded_SHA256':sha(folder/EXPANDED),'Seal_SHA256':sha(folder/'Correction_Seal.json'),'Evidence_SHA256':sha(folder/'Step5_Performance_Correction_Evidence.json'),'Status':'PASS'}

def repair(prior,source_pins,correction_root=None,exact_correction=None):
    prior=Path(prior);oldseal=seal_check(prior);c=load(prior/'Configuration.json')
    assessment=load(prior/'Final_Amendment_Assessment.json');execution=load(prior/'Step4_Execution_Amendment_Result.json')
    need(assessment['Step4_Technical_Status']=='VERIFIED' and execution['Execution_Requirement']=='CLOSED_UNDER_ACCEPTED_AMENDMENT','Prior Step4/amendment not complete')
    handoff=read(prior/'Step5_Handoff_20261104.csv');q=handoff[handoff.Check_ID.eq(KEY)]
    need(len(q)==1,'Expected exactly one Expanded-input gate')
    print('COMPLETE SAVED BLOCKER MESSAGE:\n'+q.Details.iloc[0],flush=True)
    other=handoff[~handoff.Check_ID.eq(KEY)];need(other.Status.eq('PASS').all(),'Another Step5 check is not PASS; preserve it and resolve separately')
    code=prior/'Executed_Source'
    for name,h in source_pins.items():need(c['DELIVERY_SOURCES'][name]==h and sha(code/name)==h,'Unexpected original verification/correction source: '+name)
    corr=mod(code/'correct_ibm_performance.py','expanded_correction_readonly');package=mod(code/'amendment_workflow.py','expanded_package_controls')
    root=Path(correction_root or '/content/drive/MyDrive/Step5_Project/01_transfer_input_corrections')
    cc={'APPROVED_STEP3_PACKAGE_DIR':c['APPROVED_STEP3_PACKAGE_DIR'],'STEP4_PROJECT_DIR':'/content/drive/MyDrive/Step4_Project','OUTPUT_ROOT':str(root),'CORRECTION_SOURCE_SHA256':source_pins['correct_ibm_performance.py'],'RECORDED_INPUTS':{k:c['STEP3_RECORDED_INPUTS'][k] for k in RECORD_ROLES}}
    # Verify recorded authorities and rederive expected values in memory only.
    paths,original_hashes,tables,authority,expected,rowaudit,columnaudit=corr.preflight(cc)
    # Unaffected input/mapping identity checks invalidate reuse if any dependency changed.
    for role,spec in c['STEP3_RECORDED_INPUTS'].items():
        p=inside(c['APPROVED_STEP3_PACKAGE_DIR'],spec['Relative_Path']);need(p.is_file() and sha(p)==spec['SHA256'],'Unaffected input/mapping changed; do not carry its old PASS forward: '+str(p))
    folders=set()
    if root.is_dir():folders.update(p.parent for p in root.glob('*/Step5_Performance_Correction_Evidence.json'))
    if c.get('VERIFIED_IBM_CORRECTION_FOLDER'):folders.add(Path(c['VERIFIED_IBM_CORRECTION_FOLDER']))
    if exact_correction:folders.add(Path(exact_correction))
    candidates=[];valid=[]
    for folder in sorted(folders,key=lambda p:str(p)):
        try:
            record=check_correction(folder,c,expected,original_hashes);valid.append(record);candidates.append(record)
        except Exception as ex:candidates.append({'Folder':str(folder),'Status':'REJECTED_FOR_ACTIVE_USE','Reason':repr(ex)})
    # Detect incomplete/unsealed corrected files too; do not claim they do not exist.
    incomplete=[]
    if root.is_dir():
        for name in [MASTER,EXPANDED]:
            incomplete += [str(p) for p in root.glob('*/'+name) if p.parent not in folders]
    if exact_correction:
        chosen=[r for r in valid if Path(r['Folder']).resolve()==Path(exact_correction).resolve()]
        need(len(chosen)==1,'Explicit correction folder did not pass validation; inspect its exact mismatch before choosing another')
        active=chosen[0];action='REUSED_EXPLICIT_VERIFIED_CORRECTION'
    elif valid:
        # These are not competing scientific versions: every valid copy has the
        # SAME full corrected bytes and SAME pinned original source identities.
        # Register all copies and a deterministic canonical location, never latest.
        need(len({(r['Master_SHA256'],r['Expanded_SHA256']) for r in valid})==1,'Ambiguous corrected scientific versions')
        active=sorted(valid,key=lambda r:r['Folder'])[0];action='REUSED_EXISTING_VERIFIED_CORRECTION'
    else:
        print('No complete recorded correction passed independent verification. Existing incomplete/invalid files will be preserved.',flush=True)
        folder,_=corr.correct(cc,code/'correct_ibm_performance.py')
        active=check_correction(folder,c,expected,original_hashes);candidates.append(active);action='CREATED_NEW_VERSIONED_CORRECTION'
    print('CORRECTION ACTION:',action,'\nCOMPLETE CANDIDATES FOUND:',len(folders),'\nVERIFIED EXISTING CANDIDATES:',len(valid),'\nUNSEALED/INCOMPLETE FILES FOUND:',len(incomplete),flush=True)
    out=Path(c['OUTPUT_ROOT'])/('EXPANDED_GATE_UPDATE_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    # Carry forward byte-identical prior artifacts, then version affected controls.
    for rel,h in oldseal['Files'].items():
        p=inside(prior,rel);need(sha(p)==h,'Prior changed during copying');put(out/rel,p.read_bytes())
    put(out/'Preserved_Prior_Controls/Final_Seal.json',(prior/'Final_Seal.json').read_bytes())
    put(out/'Executed_Source/expanded_gate_repair_20261105.py',Path(__file__).read_bytes())
    csv(out/'Expanded_Correction_Candidates.csv',pd.DataFrame(candidates));save(out/'Incomplete_Correction_Files.json',incomplete)
    csv(out/'Expanded_Every_Row_Verification.csv',rowaudit);csv(out/'Expanded_Column_Change_Verification.csv',columnaudit)
    save(out/'Expanded_Mapping_Authority_Recheck.json',authority)
    folder=Path(active['Folder']);cs=load(folder/'Correction_Seal.json')
    for rel,h in cs['Files'].items():
        p=inside(folder,rel);need(sha(p)==h,'Correction changed during copying');put(out/'Step5_Input_Evidence/Active_IBM_Correction_20261105'/rel,p.read_bytes())
    put(out/'Step5_Input_Evidence/Active_IBM_Correction_20261105/Correction_Seal.json',(folder/'Correction_Seal.json').read_bytes())
    details='PASS: IBM Expanded active file '+active['Expanded_Path']+'; SHA256 '+active['Expanded_SHA256']+'. Original PerformanceRating 3→0 and 4→1 verified for all 1470 Row_ID-aligned employees; exactly 1244 Performance_Common values changed. Every other predictor, target, ID and row/column order unchanged. Corrected master: '+active['Master_Path']+'; SHA256 '+active['Master_SHA256']+'.'
    affected=[]
    for name in ['Step5_Handoff_20261104.csv','Step4_Current_Issue_Register.csv','Step4_Verification_Report_Amended.csv','step5_Checks.csv']:
        if not (out/name).is_file():continue
        t=read(out/name);before=t.copy(deep=True);mask=t.Check_ID.eq(KEY);need(mask.sum()==1,'Expanded gate not unique in '+name)
        need(t.loc[mask,'Status'].iloc[0] in ['NOT_VERIFIED','PASS'],'Do not hide a prior FAIL without reviewing its cause')
        t.loc[mask,'Status']='PASS';t.loc[mask,'Details']=details
        # Update duplicated descriptive fields only for the same affected row.
        for field in ['Observed_Result','Required_Action','Evidence_Path','Evidence_SHA256']:
            if field in t:t.loc[mask,field]={'Observed_Result':details,'Required_Action':'','Evidence_Path':str(folder/'Step5_Performance_Correction_Evidence.json'),'Evidence_SHA256':active['Evidence_SHA256']}[field]
        need(t.loc[~mask].equals(before.loc[~mask]),'An unaffected check changed: '+name)
        replace_file(out,name,lambda p,t=t:csv(p,t));affected.append(name)
    registry=read(out/'Step5_Active_Transfer_Input_Register.csv');before=registry.copy(deep=True);mask=registry.Domain.eq('IBM')&registry.Configuration.eq('Expanded');need(mask.sum()==1,'One IBM Expanded input record required')
    for field,value in {'Active_File':active['Expanded_Path'],'Active_SHA256':active['Expanded_SHA256'],'Identity_Status':'PASS','Reason':'Confirmed 3→0,4→1 correction independently reverified against original Row_ID ratings; superseded original remains historical only','Portable_Evidence_Path':'Step5_Input_Evidence/Active_IBM_Correction_20261105/'+EXPANDED}.items():registry.loc[mask,field]=value
    need(registry.loc[~mask].equals(before.loc[~mask]),'An unaffected active-input registration changed')
    replace_file(out,'Step5_Active_Transfer_Input_Register.csv',lambda p:csv(p,registry))
    save(out/'IBM_Corrected_Master_Active_Registration.json',dict(active,Action=action,All_Verified_Copies=valid,Canonical_Location_Rule='Explicit exact folder if supplied; otherwise deterministic path among copies with identical complete data hashes and identical recorded original sources. No latest-folder rule.'))
    newc=dict(c,VERIFIED_IBM_CORRECTION_FOLDER=str(folder));replace_file(out,'Configuration.json',lambda p:save(p,newc))
    newresult=dict(assessment,Step5_Readiness='INPUT_AND_PREPROCESSING_CHECKS_PASS',Transfer_Model_Training_Started=False,Expanded_Input_Status='PASS',Targeted_Update_UTC=datetime.now(timezone.utc).isoformat(),Step4_Verification_Reused_Unchanged=True)
    replace_file(out,'Final_Amendment_Assessment.json',lambda p:save(p,newresult))
    amendment=load(out/'Step4_Governance_Amendment_20261104.json');amendment['Step5_Mapping_Discrepancy']='Resolved for the registered versioned corrected IBM transfer master and Expanded input; all1470 Row_ID-linked ratings verified, only1244 Performance_Common cells changed. Historical faulty files retained. Step4 internal data and original performance variables unchanged.'
    replace_file(out,'Step4_Governance_Amendment_20261104.json',lambda p:save(p,amendment))
    report=out/'Step4_Final_Internal_Modeling_Report_Amended_20261104.html';text=report.read_text(encoding='utf-8')
    revised,report_rows=report_update(text,details,active)
    # Preserve all scientific tables and unrelated governance rows, then append
    # the full source-specific resolution with exact active identities.
    appendix='<section id="expanded-input-resolution-20261105"><h2>5 November 2026 — Expanded transfer-input correction verified</h2><p>'+escape(details)+'</p><p>This supersedes the earlier pending Expanded-input status. Step4 technical verification and its accepted execution amendment remain unchanged. The correction concerns harmonized transfer inputs only. Exact Strict inputs and the compensation implementation retain their prior verified checks, with dependency identities rechecked. No model was retrained and no transfer model training occurred. Results remain retrospective internal validation, not deployment-ready prediction.</p></section>'
    revised=re.sub(r'</body>',lambda x:appendix+x.group(),revised,count=1,flags=re.I) if re.search('</body>',revised,re.I) else revised+appendix
    replace_file(out,report.name,lambda p:put(p,revised.encode('utf-8')))
    oldlineage=load(out/'Report_Update_Lineage.json') if (out/'Report_Update_Lineage.json').is_file() else {}
    newreportlineage=dict(oldlineage,Prior_Report_Path=str(prior/report.name),Prior_Report_SHA256=sha(prior/report.name),New_SHA256=sha(report),Targeted_Change='Expanded gate rows and transfer-input resolution only; scientific tables/other rows preserved',Supersedes_Prior_Pending_Expanded_Status=True)
    replace_file(out,'Report_Update_Lineage.json',lambda p:save(p,newreportlineage))
    lineage={'Prior_Amendment':str(prior),'Prior_Seal_SHA256':sha(prior/'Final_Seal.json'),'Prior_Step4_Execution_Evidence_SHA256':sha(prior/'Step4_Execution_Amendment_Result.json'),'Step4_Execution_Evidence_Unchanged':sha(out/'Step4_Execution_Amendment_Result.json')==sha(prior/'Step4_Execution_Amendment_Result.json'),'Action':action,'Active_Correction':active,'Original_Blocker_Message':q.Details.iloc[0],'Only_Assessment_Check_Updated':KEY,'Affected_Controls':affected+['Step5_Active_Transfer_Input_Register.csv','Configuration.json','Final_Amendment_Assessment.json','Step4_Governance_Amendment_20261104.json',report.name],'New_Complete_Report_SHA256':sha(report),'Scientific_Tables_And_Unrelated_Rows_Unchanged':True,'Expanded_Governance_Report_Rows_Updated':report_rows,'Predictive_Model_Fits':0,'Calibrator_Fits':0,'Transfer_Model_Fits':0,'Step4_Internal_Datasets_Modified':False}
    need(lineage['Step4_Execution_Evidence_Unchanged'],'Step4 execution evidence changed')
    save(out/'Expanded_Gate_Update_Receipt.json',lineage)
    save(out/'Expanded_Verification_Environment.json',{'Python':platform.python_version(),'pandas':pd.__version__,'Purpose':'CURRENT_EXPANDED_INPUT_VERIFICATION_AND_DOCUMENTATION_ONLY','Historical_Training_Environment_Changed':False,'Predictive_Model_Fits':0,'Transfer_Model_Fits':0})
    save(out/'Expanded_Consumed_Identities.json',{'Preserved_Prior_Seal':{'Path':str(prior/'Final_Seal.json'),'SHA256':sha(prior/'Final_Seal.json')},'Original_Record_Identities':original_hashes,'Unchanged_Transfer_And_Mapping_Dependencies':{str(inside(c['APPROVED_STEP3_PACKAGE_DIR'],v['Relative_Path'])):v['SHA256'] for v in c['STEP3_RECORDED_INPUTS'].values()},'Active_Correction':active,'Executed_Update_Source_SHA256':sha(__file__)})
    # Append a new deviation/update record; do not rewrite the historical entry.
    csv(out/'Step5_Performance_Correction_Register_Supplement_20261105.csv',pd.DataFrame([dict(Date='2026-11-05',Scope='STEP5_EXPANDED_INPUT_PREPARATION',Status='PASS',Mapping='PerformanceRating 3→0,4→1',Active_File=active['Expanded_Path'],SHA256=active['Expanded_SHA256'],Changed_Field='Performance_Common',Changed_Cells=1244,Rows_Verified=1470,Step4_Results_Changed=False)]))
    for name in ['Step4_Final_Artifact_Inventory.csv','Step4_Final_Hashes.csv']:
        if (out/name).exists():replace_file(out,name,lambda p:None)
    # Reuse the existing inventory/seal implementation without rerunning its checks.
    writer=package.Work.__new__(package.Work);writer.out=out;writer.seal_directory()
    seal_check(out)
    print('EXPANDED INPUT: PASS\nSTEP4: VERIFIED (preserved; no assessment rerun)\nSTEP5 INPUT/PREPROCESSING CHECKS: PASS\nNEW VERSION:',out,flush=True)
    print('ACTIVE IBM MASTER:',active['Master_Path'],'\nMASTER SHA256:',active['Master_SHA256'],flush=True)
    print('ACTIVE IBM EXPANDED:',active['Expanded_Path'],'\nEXPANDED SHA256:',active['Expanded_SHA256'],flush=True)
    return out,newc

def make_zip(out,c):
    priorcode=Path(out)/'Executed_Source/amendment_workflow.py'
    need(sha(priorcode)==c['DELIVERY_SOURCES']['amendment_workflow.py'],'Original package writer differs')
    p=mod(priorcode,'expanded_final_package_writer');return p.portable_package(c,out)
