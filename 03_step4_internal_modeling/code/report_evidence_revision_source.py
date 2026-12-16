"""Report-only evidence revision; no model training or scientific result changes."""
from pathlib import Path
from html import escape
from html.parser import HTMLParser
import hashlib,json,re
import pandas as pd
import numpy as np

SOURCE_SHA256='fded0dfc237eea94abea3a6a00b1452d2ffe18d238333dead68633ca8dcabad9'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def need(ok,message):
    if not ok:raise ValueError(message)
def table(path):return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
def html_table(df,caption):
    display=df.rename(columns=lambda c:str(c).replace('_',' '))
    return '<div class="evidence-table">'+display.to_html(index=False,escape=True,border=0).replace('<table ','<table data-source-backed="true" ',1).replace('<thead>','<caption>'+escape(caption)+'</caption><thead>',1)+'</div>'
def link(name,label=None):return '<a href="evidence/'+escape(name,quote=True)+'">'+escape(label or name)+'</a>'

def revise(source,folder,manifest):
    source=Path(source);folder=Path(folder);need(sha(source)==SOURCE_SHA256,'Expected exact previously revised report')
    s=source.read_text(encoding='utf-8');original=s;changes=[];ev=folder/'evidence'
    def replace(old,new):
        nonlocal s
        need(s.count(old)==1,'Expected unique report phrase: '+old[:120]);s=s.replace(old,new,1)
    # Fairness sources are byte-identical records, not inferred from report prose.
    counts=table(ev/'Step4_Fairness_Subgroup_Counts.csv');disp=table(ev/'Step4_Fairness_Disparities.csv');avail=table(ev/'Step4_Fairness_Disparity_Availability.csv');verification=table(ev/'Step4_Fairness_Verification.csv')
    need(len(verification)==13 and verification.Status.eq('PASS').all(),'Phase13 verification not complete')
    refs={'Age_Group':'30-39','Sex_Gender_Category':'M'}
    rows=[]
    for r in counts[counts.Attribute.isin(refs)].to_dict('records'):
        pos=int(r['Positive_Employees']);neg=int(r['Negative_Employees']);n=int(r['Unique_Employees'])
        need(pos+neg==n,'Subgroup class counts do not sum')
        tier='COUNTS_ONLY' if min(pos,neg)<10 else 'STRONG_INSTABILITY_WARNING' if min(pos,neg)<20 else 'EXPLORATORY_WITH_UNCERTAINTY'
        need(tier==r['Sufficiency_Tier'] and r['Reference_Group']==refs[r['Attribute']],'Recorded sufficiency/reference mismatch')
        rows.append({'Cohort':r['Cohort'],'Attribute':r['Attribute'],'Group':r['Group'],'Reference':r['Group']==refs[r['Attribute']],'Employees':n,'Positive':pos,'Negative':neg,'Sufficiency':tier})
    summary=pd.DataFrame(rows);summary.to_csv(folder/'Fairness_Primary_Counts_For_Review.csv',index=False,encoding='utf-8-sig')
    age=disp[disp.Attribute.eq('Age_Group')&disp.Group.ne(disp.Reference_Group)].copy()
    need(len(age)==50 and set(age.Reference_Group)=={'30-39'},'Expected 50 non-reference age disparity rows')
    count_index=counts.set_index(['Cohort','Attribute','Group'])
    repetitions=table(ev/'Step4_Fairness_By_Repetition.csv')
    metric_names={'True_Positive_Rate_Difference':'Recall','False_Positive_Rate_Difference':'False_Positive_Rate','Precision_Difference':'Precision','Selection_Rate_Difference':'Selection_Rate','Selection_Rate_Ratio':'Selection_Rate'}
    for r in age.to_dict('records'):
        for group in [r['Group'],r['Reference_Group']]:
            c=count_index.loc[(r['Cohort'],'Age_Group',group)];need(min(int(c.Positive_Employees),int(c.Negative_Employees))>=10,'An ineligible age contrast was reported')
        need(r['CI_Status']=='OK' and int(r['Valid_Resamples'])==2000,'Saved age interval support differs')
        def rep_values(group):
            q=repetitions[repetitions.Cohort.eq(r['Cohort'])&repetitions.Fairness_Branch.eq(r['Fairness_Branch'])&repetitions.Attribute.eq('Age_Group')&repetitions.Group.eq(group)&repetitions.Metric.eq(metric_names[r['Metric']])].sort_values('Repetition')
            need(len(q)==3 and set(q.Repetition)=={'1','2','3'},'Incomplete age contrast repetitions')
            return q.Value.map(float).to_numpy()
        a=rep_values(r['Group']);b=rep_values(r['Reference_Group'])
        need(not r['Metric'].endswith('Ratio') or (b!=0).all(),'Undefined selection-rate ratio')
        expected=(a/b if r['Metric'].endswith('Ratio') else a-b).mean()
        need(np.isclose(expected,float(r['Point_Estimate']),atol=1e-12,rtol=1e-12),'Age contrast direction/estimand mismatch')
        if r['Cohort']=='HR_Primary' and r['Group']=='50+':need(r['Sufficiency_Tier']=='STRONG_INSTABILITY_WARNING','HR 50+ warning missing')
    withheld=avail[avail.Attribute.eq('Age_Group')];need(len(withheld)==1 and withheld.iloc[0].Cohort=='HR_Primary' and withheld.iloc[0].Group=='18-29','Unexpected withheld age comparisons')
    block='<h3>Phase13 verification and named reference-group counts</h3><p>The original Phase13 verification contains 13 PASS checks. Its exact '+link('Step4_Fairness_Verification.csv')+' and '+link('Step4_Phase13_Run_Evidence.json')+' are attached. The result and scope CSV files are linked in the evidence index. These records verify the stated audit scope; they do not certify that a model is fair.</p>'
    block+=html_table(verification[['Check_ID','Cohort','Status']],'Original Phase13 verification: 13 saved checks, all PASS.')
    for cohort in ['IBM','HR_Primary']:
        q=summary[summary.Cohort.eq(cohort)].drop(columns='Cohort').copy();q['Reference']=q.Reference.map({True:'YES',False:''})
        q['Attribute']=q.Attribute.replace({'Sex_Gender_Category':'Sex/gender','Age_Group':'Age group'})
        q['Sufficiency']=q.Sufficiency.replace({'EXPLORATORY_WITH_UNCERTAINTY':'Exploratory; uncertainty remains','COUNTS_ONLY':'Counts only','STRONG_INSTABILITY_WARNING':'Strong instability warning'})
        q=q.rename(columns={'Reference':'Ref.','Employees':'N','Positive':'Positive','Negative':'Negative','Sufficiency':'Reporting'})
        block+=html_table(q,cohort+': unique employees in every primary subgroup and the named references. Counts are not multiplied by repetitions.')
    block+='<h3>Age disparities relative to ages 30–39</h3><p>The following age contrasts were calculated in Phase13 and are added here from the saved disparity table. Differences are subgroup minus ages 30–39; selection-rate ratios are subgroup divided by that reference, with 1 as the equality value. Estimates are means of matched repetition-pooled contrasts. Intervals are saved 95% conditional employee-level bootstrap intervals with 2,000 valid resamples, conditional on the saved predictions; they exclude retraining and model-selection uncertainty.</p><p>HR ages 18–29 is deliberately counts-only: 22 employees, 4 positive and 18 negative. Its reference has 137 employees, 30 positive and 107 negative, and qualifies; the subgroup fails the minimum 10-positive rule. No directional disparity is calculated for that subgroup. HR ages 50+ has 13 positive and 27 negative employees, so its estimates carry a <strong>strong instability warning</strong>. No age groups were merged or replaced.</p>'
    for (cohort,branch),g in age.groupby(['Cohort','Fairness_Branch'],sort=False):
        q=g[['Group','Metric','Point_Estimate','Conditional_95_Lower','Conditional_95_Upper']].copy()
        for c in ['Point_Estimate','Conditional_95_Lower','Conditional_95_Upper']:q[c]=q[c].map(lambda x:f'{float(x):.4f}')
        block+=html_table(q,cohort+' '+branch+': age subgroup minus reference, or selection-rate ratio.'+(' HR 50+ estimates are unstable.' if cohort=='HR_Primary' else ''))
    block+='<p>Full-precision age and sex/gender results remain in '+link('Step4_Fairness_Disparities.csv')+'; intentional omissions and reasons remain in '+link('Step4_Fairness_Disparity_Availability.csv')+'.</p>'
    anchor='<h2>Final principal selections and hierarchy</h2>';replace(anchor,block+anchor)
    # Formal decision record: select the exact final report version, never an unfilled template.
    decisions=json.loads((ev/'Step4_Phase14_Researcher_Decision_Recorded.json').read_text(encoding='utf-8'));reg=table(ev/'Step4_Final_Model_Selection_Register.csv');hierarchy=[]
    for cohort,proc in [('IBM','IBM_Extended_LR_PRIMARY'),('HR_Primary','HR_Primary_Core_LR_PRIMARY')]:
        r=decisions[cohort];q=reg[reg.Cohort.eq(cohort)]
        need(r['Selected_Procedure_ID']==proc and len(q)==1 and q.Hierarchy_Selected_Procedure.iloc[0]==proc,'Formal selection differs')
        need(r['Decision_Maker']=='Hawraa Slaiman' and r['Actual_Decision_Date']=='2026-11-01','Decision attribution/date differs')
        for criterion in ['OUTER_AP','UNCERTAINTY_STABILITY','CALIBRATION','PARSIMONY']:
            hierarchy.append({'Cohort':cohort,'Criterion_in_order':criterion,'Recorded_assessment':r['Hierarchy_Assessment'][criterion]})
    block='<h3>Attached formal Phase14 decision evidence</h3><p>The attributed '+link('Step4_Phase14_Researcher_Decisions_Confirmed_20261101.json','confirmed researcher decision')+', '+link('Step4_Phase14_Researcher_Decision_Recorded.json','recorded hierarchy assessment')+', '+link('Step4_Final_Model_Selection_Register.csv','final selection register')+' and '+link('Step4_Phase14_Run_Evidence.json','Phase14 evidence root')+' are attached. The records name Hawraa Slaiman and the actual decision date 2026-11-01. The frozen evidence snapshot remains <code>3257d804391c614b10f32f7ac44119a378724c0255587859c1735d17d7933832</code>. These are researcher decisions, without a claim of supervisor approval.</p>'
    block+=html_table(pd.DataFrame(hierarchy),'Attributed Phase14 hierarchy assessment in its required order; original source text retained.')
    replace('<h2>Changes warnings and environment differences</h2>',block+'<h2>Changes warnings and environment differences</h2>')
    # Preserve historical issue IDs while distinguishing the two source notebooks.
    history=json.loads((ev/'Historical_Notebook_Inspection.json').read_text(encoding='utf-8'))
    need(len(history)==2 and [r['Stored_Error_Outputs'] for r in history]==[0,1],'Historical notebook inspection changed')
    caveats=[{'Review_Row_ID':'P15_NOTEBOOK_STEP4','Original_Issue_ID':'HISTORICAL_NOTEBOOK_EXECUTION_NOT_PROVEN','Original_Status':'CAVEAT','Source':history[0]['Source'],'Stored_errors':'0','Meaning':'Historical development notebook: no saved error outputs; this alone did not prove an ordered fresh-runtime workflow.'},{'Review_Row_ID':'P15_NOTEBOOK_STEP3','Original_Issue_ID':'HISTORICAL_NOTEBOOK_EXECUTION_NOT_PROVEN','Original_Status':'CAVEAT','Source':history[1]['Source'],'Stored_errors':'1','Meaning':'Historical Step3 notebook: one saved documentation-folder assertion. Its original bytes and historical warning remain preserved.'},{'Review_Row_ID':'P15_REPORT_FORMAT','Original_Issue_ID':'REPORT_FORMAT_SUBSTITUTION','Original_Status':'CAVEAT','Source':'Original Phase15 packaging report','Stored_errors':'N/A','Meaning':'At packaging time python-docx was unavailable, so HTML was supplied. This is a historical format caveat, not a failed predictive experiment.'}]
    old=re.search(r'<p>3 packaging gaps/caveats.*?</table>',s,re.S);need(old is not None,'Packaging caveat block not found')
    caveat_display=pd.DataFrame(caveats).rename(columns={'Review_Row_ID':'Review ID','Original_Issue_ID':'Historical issue ID','Original_Status':'Status','Source':'Notebook or record','Stored_errors':'Errors'})
    replacement='<p>The original Phase15 handoff recorded exactly <strong>three caveats</strong>, listed in full below. Its saved status was READY_FOR_PHASE16. This is a historical table, not a claim that three current Step4 failures remain. Distinct review-row IDs identify the two notebooks; their original repeated issue ID is preserved for lineage.</p>'+html_table(caveat_display,'All three historical Phase15 caveats, with distinct review-row IDs and exact source notebooks.')
    s=s[:old.start()]+replacement+s[old.end():]
    s=s.replace('outer seeds 42,142 and 242','outer seeds 42, 142, and 242').replace('within1e-12','within 1e-12')
    repeated='IBM Extended LR and XGBoost change only Education, JobLevel and StockOptionLevel to one-hot categories. This check changes how Education, JobLevel, and StockOptionLevel are represented.'
    replace(repeated,'IBM Extended LR and XGBoost change only Education, JobLevel, and StockOptionLevel from numerical coding to one-hot encoded categories.')
    old='Proceed only after Phase 16 confirms technical validity, reproducible predictions/metrics, hierarchy-compliant selection, documented calibration and training-only thresholds, reported fairness limits and no unresolved leakage or alignment failure.'
    new='Proceed only after Phase16 confirms technical validity; reproduces or validates predictions and metrics from completed-run evidence; verifies hierarchy-compliant selection, documented calibration and training-side thresholds; reports fairness limitations; and resolves any leakage or alignment failure. Reproducibility here means validating saved prediction identities and reconstructing/checking planned metrics and summaries against their recorded outputs in a restarted-runtime workflow. It does not mean that every predictive experiment must be retrained. No predictive training rerun is required by this report revision; a future rerun, if needed for a demonstrated scientific defect or separately approved change, must be scoped and documented explicitly.'
    replace(old,new)
    # Navigation includes exact local attachments AND complete recorded identities.
    entries=[]
    for r in manifest:
        p=folder/r['Bundle_Relative_Path'];status='ATTACHED_HASH_VERIFIED' if p.is_file() and sha(p)==r['SHA256'] else 'RECORDED_IDENTITY_ONLY_NOT_LOCALLY_ATTACHED'
        entries.append({'Evidence':r['Purpose'],'File':r['Bundle_Relative_Path'],'SHA256':r['SHA256'],'Bundle_Status':status,'Original_Drive_Path':r['Original_Drive_Path']})
    index=pd.DataFrame(entries);index.to_csv(folder/'Evidence_Index.csv',index=False,encoding='utf-8-sig')
    current='<h3>Current Phase16 assessment snapshot</h3>'
    if (ev/'Phase16/Step4_Verification_Report.csv').is_file():
        current+='<p>The attached current assessment predates this report revision. Its visual-review requirement remains open for the new report hash. Read '+link('Phase16/Step4_Verification_Report.csv','the complete assessment')+', '+link('Phase16/Output_Coverage.csv','output coverage')+', '+link('Phase16/Notebook_Execution_Inspection.json','saved-notebook execution inspection')+' and '+link('Phase16/Verifier_Interpretation_Correction.json','the documented interpretation correction')+'. Their recorded source paths and copy hashes are in <a href="Current_Assessment_References.json">Current_Assessment_References.json</a>. No Step5 approval is inferred.</p>'
    else:current+='<p>The current Drive assessment snapshot is not attached to this local preview. Run the supplied collector to attach its exact verification, output-coverage and execution-inspection files. No missing snapshot is represented as verified.</p>'
    start=s.index('<h2>Evidence navigation</h2>');s=s[:start]+'<h2>Evidence navigation and verification scope</h2><p>Open '+link('Step4_Source_Artifact_Map.csv','the original source map')+', '+link('Step4_Requested_Artifact_Role_Map.csv','the requested-artifact role map')+' and '+link('Step4_Requested_Result_Role_Map.csv','the result-role map')+' to trace the original package. Its '+link('Step4_Phase15_Provisional_Hashes.csv','provisional hash list')+' and derived-table provenance sidecars remain historical records. Bundle-local <code>Bundle_Hashes.csv</code> covers this new report/evidence distribution; it does not replace the frozen or Phase15 hashes. A newly computed copy hash is never described as historical approval evidence.</p><p>The accompanying collector checks exact recorded hashes against the actual Drive package before attaching missing evidence. Entries marked recorded-identity-only are not represented as locally inspected attachments. Visual review of this revised report remains pending. The new report hash differs from prior versions; an older review cannot automatically verify it.</p>'+current+'<p>The full machine-readable index is <a href="Evidence_Index.csv">Evidence_Index.csv</a>. Full hashes below refer to original file bytes, with source paths retained.</p>'+html_table(index,'Evidence index: full SHA-256 identities and attachment status.')+'</body></html>'
    banner='<p class="revision-note"><strong>Evidence revision prepared 2026-11-04.</strong> This adds previously calculated age contrasts, subgroup/reference counts, formal decision records and evidence navigation. Original estimates and historical files are preserved. This revision is not a completed visual review or Step5 approval.</p>'
    s=s.replace('</h1>','</h1>'+banner,1)
    css='<style>.revision-note{padding:14px;background:#eef6f8;border-left:4px solid #176d7d}.evidence-table{max-width:100%;overflow-x:auto;margin:18px 0}table{width:auto;max-width:100%;table-layout:auto}td,th{overflow-wrap:anywhere}table[data-source-backed]th{overflow-wrap:normal;word-break:normal}caption{text-align:left;font-weight:600;margin:8px 0}code{overflow-wrap:anywhere}a{color:#075c88}h3{margin-top:28px}@media print{body{max-width:none;margin:10mm;font-size:10pt}.evidence-table{overflow:visible}table{font-size:8pt}thead{display:table-header-group}tr{break-inside:avoid}h2,h3{break-after:avoid}}</style>'
    s=s.replace('</head>',css+'</head>',1) if '</head>' in s else s.replace('<body>',css+'<body>',1)
    # Existing scientific tables must remain byte-identical; only the caveat table is replaced.
    original_tables=re.findall(r'<table\b.*?</table>',original,re.S);new_tables=re.findall(r'<table\b.*?</table>',s,re.S)
    need(len(original_tables)==16,'Unexpected original report table count')
    need(all(t in new_tables for t in original_tables[:-1]),'An existing scientific result table changed')
    need('First10' not in s and 'within1e-12' not in s and '42,142' not in s,'Requested editorial correction missing')
    target=folder/'Step4_Final_Internal_Modeling_Report_Evidence_Revision_20261104.html';target.write_text(s,encoding='utf-8')
    record={'Source_Report_SHA256':SOURCE_SHA256,'New_Report_SHA256':sha(target),'Original_Scientific_Tables_Preserved':15,'Newly_Displayed_Age_Contrast_Rows':len(age),'Original_Phase13_Verification_Rows':len(verification),'Named_Reference_Counts_Included':True,'Formal_Decision_Record_Included':True,'Caveat_Row_Count':3,'Original_Historical_Issue_IDs_Preserved':True,'Source_Files_Modified':False,'Predictive_Training_Performed':False,'Bootstrap_Performed':False,'Visual_Review_Status':'PENDING_FOR_THIS_NEW_HASH','Local_Missing_Attachments':index[index.Bundle_Status.ne('ATTACHED_HASH_VERIFIED')].File.tolist()}
    (folder/'Report_Revision_Record.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    return target,record
