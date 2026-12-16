"""Apply an actual attributed report review after rechecking the full sealed bundle.

No model fitting, reconstruction, historical modification or Step5 approval.
"""
from pathlib import Path
from datetime import datetime,timezone
from html import escape
import hashlib,json,platform,shutil,uuid
import pandas as pd

def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def read(p):return pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig')
def write_json(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,default=str,allow_nan=False)
def csv(p,t):
    with Path(p).open('x',encoding='utf-8-sig',newline='') as f:t.to_csv(f,index=False,lineterminator='\n')
def sealed(root,files):
    for relative,h in files.items():
        p=(root/relative).resolve();need(p.is_relative_to(root.resolve()),'Unsafe sealed path')
        need(len(h)==64 and p.is_file() and digest(p)==h,'Changed/missing sealed file: '+str(p))

def reassess(bundle,assessment,review,expected_manifest,destination_root):
    bundle=Path(bundle);assessment=Path(assessment);review=dict(review)
    need(review['Check_ID']=='FINAL_REPORT_VISUAL_REVIEW' and review['Scope']=='STEP4' and review['Status']=='PASS','Wrong review scope/status')
    need(review['Reviewer']=='Codex (AI-assisted report review)' and review['Researcher_Approval_Claimed'] is False and review['Supervisor_Approval_Claimed'] is False,'Review attribution differs')
    need(review['Required_Coverage_Met'] is True and review['All_25_Tables_Rendered'] is True,'Review coverage incomplete')
    report=bundle/'Step4_Final_Internal_Modeling_Report_Evidence_Revision_20261104.html'
    need(report.is_file() and digest(report)==review['Report_SHA256'],'Reviewed report bytes differ')
    seal=load(bundle/'Bundle_Seal.json');sealed(bundle,seal['Files'])
    need(digest(bundle/'Bundle_Hashes.csv')==seal['Bundle_Hashes_SHA256'],'Bundle hash-list identity differs')
    for row in read(bundle/'Bundle_Hashes.csv').to_dict('records'):
        need(seal['Files'].get(row['File'])==row['SHA256'],'Bundle hash list conflicts with its seal')
    need(len(expected_manifest)==32,'Expected 32 original evidence files')
    for r in expected_manifest:
        p=bundle/r['Bundle_Relative_Path'];need(p.is_file() and digest(p)==r['SHA256'],'Original evidence differs: '+str(p))
    revision=load(bundle/'Report_Revision_Record.json')
    need(revision['Source_Report_SHA256']=='fded0dfc237eea94abea3a6a00b1452d2ffe18d238333dead68633ca8dcabad9' and revision['New_Report_SHA256']==review['Report_SHA256'],'Report revision lineage differs')
    need(revision['Original_Scientific_Tables_Preserved']==15 and revision['Local_Missing_Attachments']==[],'Report evidence collection incomplete')
    need(not revision['Predictive_Training_Performed'] and not revision['Bootstrap_Performed'],'Report revision scope changed')
    # Recheck the previous assessment and its exact copied snapshot in the bundle.
    prior_seal=load(assessment/'Final_Seal.json');sealed(assessment,prior_seal['Files'])
    evidence=load(assessment/'Step4_Final_Verification_Run_Evidence.json')
    need(evidence['Output_Reconstruction_Complete'] is True,'Reconstruction is not complete')
    for k in ['Predictive_Model_Fits','Calibrator_Fits','New_Predictions','Fresh_Bootstrap_Resamples']:need(evidence[k]==0,'Unexpected prior verification scope: '+k)
    table=read(assessment/'Step4_Verification_Report.csv');need(table.Check_ID.is_unique,'Duplicate current check IDs')
    snapshot=bundle/'evidence/Phase16/Step4_Verification_Report.csv'
    need(digest(snapshot)==digest(assessment/'Step4_Verification_Report.csv'),'Bundle refers to a different assessment')
    key=table.Check_ID.eq('FINAL_REPORT_VISUAL_REVIEW');need(key.sum()==1,'Expected one visual-review requirement')
    before=table.copy(deep=True);out=Path(destination_root)/('ASSESSMENT_WITH_REPORT_REVIEW_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    review.update(Drive_Bundle_Seal_SHA256=digest(bundle/'Bundle_Seal.json'),Drive_Bundle_Checked_At_UTC=datetime.now(timezone.utc).isoformat(),Drive_Bundle_Original_Evidence_Files_Checked=32,Drive_Bundle_Seal_Files_Checked=len(seal['Files']),Prior_Assessment_Evidence_SHA256=digest(assessment/'Step4_Final_Verification_Run_Evidence.json'),Drive_Link_Target_File_Identities_Rechecked=True)
    write_json(out/'Codex_Report_Review_20261104.json',review)
    shutil.copyfile(Path(__file__),out/'Report_Review_Recording_Source.py')
    table['Prior_Assessment_Status']=table.Status
    table.loc[key,'Status']='PASS';table.loc[key,'Evidence_Type']='ATTRIBUTED_CODEX_RENDERED_REPORT_REVIEW_WITH_BUNDLE_HASH_RECHECK'
    table.loc[key,'Evidence_Path']=str(report)+';'+str(out/'Codex_Report_Review_20261104.json')
    table.loc[key,'Evidence_SHA256']=review['Report_SHA256']+';'+digest(out/'Codex_Report_Review_20261104.json')
    table.loc[key,'Details']='Codex reviewed the exact revised report dated 2026-11-04: all 25 tables rendered; requested content fixes checked. The complete Drive bundle and 32 original evidence identities were rechecked. No researcher/supervisor approval is claimed.'
    table.loc[key,'Observed_Result']=table.loc[key,'Details'];table.loc[key,'Required_Action']=''
    for col in ['Current_Evidence_Type','Assessment_Evidence_Type']:table.loc[key,col]='ATTRIBUTED_CODEX_REPORT_REVIEW'
    table.loc[key,'Assessment_Action']='NEW_HASH_BOUND_REVIEW; ORIGINAL_REPORT_AND_AUDITS_PRESERVED'
    table=table.fillna('')
    # No unrelated statuses may change, including the three separate Step5 checks.
    need(table.loc[~key,before.columns].equals(before.loc[~key]),'An unrelated assessment row changed')
    critical=table[table.Scope.eq('STEP4')&table.Criticality.eq('CRITICAL')];need(len(critical)>0,'No required Step4 checks')
    complete=critical.Status.eq('PASS').all();csv(out/'Step4_Verification_Report.csv',table)
    # Preserve copies of completed controls; do not execute or rewrite the notebook.
    for name in ['Step4_Internal_Modeling_Final.ipynb','Step4_Environment_Record.csv','Notebook_Execution_Inspection.json','Verifier_Interpretation_Correction.json','Plan_Interpretation_Correction.json']:
        p=assessment/name
        if p.is_file():
            need(prior_seal['Files'].get(name)==digest(p),'Unbound prior control: '+name);shutil.copyfile(p,out/name)
    coverage=read(assessment/'Output_Coverage.csv')
    for role in ['Step4_Internal_Modeling_Final.ipynb','Step4_Environment_Record.csv','Step4_Verification_Report.csv','Step4_Final_Artifact_Inventory.csv','Step4_Final_Hashes.csv']:
        q=coverage.Planned_Output.eq(role);need(q.any(),'Missing control role '+role)
        coverage.loc[q,'Exact_File']=str(out/role);coverage.loc[q,'SHA256']=digest(out/role) if (out/role).is_file() else 'SEE_FINAL_SEAL_FOR_FINAL_CONTROLS'
        coverage.loc[q,'Status']='PASS';coverage.loc[q,'Reason']='Verified unchanged control copy or new review-assessment control; final seal binds file identity.'
    extra={c:'' for c in coverage.columns};extra.update(Planned_Output='CURRENT_FULL_HTML_REPORT',Exact_File=str(report),SHA256=review['Report_SHA256'],Verification_Method='Attributed rendered report review plus complete bundle hash recheck',Status='PASS',Reason='All 25 tables reviewed; 32 original evidence file hashes rechecked; no researcher/supervisor approval inferred.',Scope='CURRENT_REPORT_SUPPLEMENT')
    coverage=pd.concat([coverage,pd.DataFrame([extra])],ignore_index=True);csv(out/'Output_Coverage.csv',coverage)
    result={'Step4_Technical_Status':'VERIFIED' if complete else 'NOT_VERIFIED','Step5_Handoff_Status':'NOT_APPROVED_BY_THIS_WORKFLOW','Report_Visual_Review':'PASS','Reviewer':review['Reviewer'],'Human_Researcher_Or_Supervisor_Approval_Claimed':False,'Output_Reconstruction_Complete':True,'Prior_Assessment_Path':str(assessment),'Prior_Assessment_Evidence_SHA256':digest(assessment/'Step4_Final_Verification_Run_Evidence.json'),'Reviewed_Report_Path':str(report),'Reviewed_Report_SHA256':review['Report_SHA256'],'Review_Record_SHA256':digest(out/'Codex_Report_Review_20261104.json'),'Bundle_Path':str(bundle),'Bundle_Seal_SHA256':digest(bundle/'Bundle_Seal.json'),'Predictive_Model_Fits':0,'Calibrator_Fits':0,'New_Predictions':0,'Fresh_Bootstrap_Resamples':0,'Original_Records_Modified':False,'Researcher_Decisions_Changed':False,'Current_Assessment_Recording_Environment':{'Python':platform.python_version(),'pandas':pd.__version__},'Remaining_Non_PASS_Rows':table[~table.Status.eq('PASS')].to_dict('records'),'Limitations':'Technical verification is distinct from supervisor approval, Step5 transfer input/implementation checks, deployment approval and fairness certification. Historical documentation caveats remain explicitly preserved.'}
    write_json(out/'Step4_Final_Verification_Run_Evidence.json',result)
    location='Open the reviewed report from its complete original evidence bundle, so its relative links work.\n'+str(report)+'\nSHA256: '+review['Report_SHA256']+'\n'
    (out/'Reviewed_Report_Location.txt').write_text(location,encoding='utf-8')
    html='<!doctype html><html><meta charset="utf-8"><title>Phase16 with attributed report review</title><style>body{font:16px/1.55 system-ui;max-width:1200px;margin:35px auto;padding:20px}table{border-collapse:collapse;display:block;overflow:auto;font-size:12px}td,th{padding:8px;border:1px solid #bbc;overflow-wrap:anywhere}</style><h1>Phase16 — attributed report review recorded</h1><p>Step4 technical status: '+result['Step4_Technical_Status']+'. Step5: NOT APPROVED BY THIS WORKFLOW. Review by Codex; no researcher or supervisor approval is claimed. Original records are preserved.</p><p>Reviewed full report SHA256: '+review['Report_SHA256']+'. Open it in the complete evidence bundle named in Reviewed_Report_Location.txt.</p>'+table[['Check_ID','Scope','Criticality','Status','Details']].to_html(index=False,escape=True)
    (out/'Phase16_Assessment.html').write_text(html,encoding='utf-8')
    inventory=pd.DataFrame([{'Role':p.name,'Path':str(p),'SHA256':digest(p),'Bytes':p.stat().st_size} for p in sorted(out.iterdir()) if p.is_file()]);csv(out/'Step4_Final_Artifact_Inventory.csv',inventory)
    csv(out/'Step4_Final_Hashes.csv',pd.DataFrame([{'File':p.name,'SHA256':digest(p)} for p in sorted(out.iterdir()) if p.is_file()]))
    write_json(out/'Final_Seal.json',{'Files':{p.name:digest(p) for p in sorted(out.iterdir()) if p.is_file()},'Hash_Coverage':'Every new control file before this external seal; hash list self-reference avoided. Original audit/package/bundle hashes are preserved.'})
    print('NEW ASSESSMENT:',out);print('STEP4:',result['Step4_Technical_Status']);print('STEP5:',result['Step5_Handoff_Status']);print(table.loc[~table.Status.eq('PASS'),['Check_ID','Scope','Criticality','Status']].to_string(index=False))
    return out,result
