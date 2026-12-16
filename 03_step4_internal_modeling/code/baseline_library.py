"""Versioned Phase16 baseline correction and evidence collection; no package edits."""
from pathlib import Path, PurePosixPath
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse, csv, hashlib, importlib.util, json, os, random, shutil, sys, uuid, zipfile
import numpy as np
import pandas as pd

ORIGINAL_SOURCE_SHA='719c1a7310320012077c326edc57a7c4d52f28c8c81fa82594c1c84aa14bbac6'
PHASE15_SHA='37fd37c54ee93e58696e465f53126a7fdef7813ed0d9333838ed1e8d7d0aa50c'
STEP3_LIST_SHA='a433275814bea0dadfccae9a4f7f411cdd6426601c49ed5a02cb1c2348e6f17a'
REPORTS={'Step3_Verification_Report_v2.csv':'9f3d4a085b90df6cc7098376bbfda0f97bacfef741178387f5075a2846115098','Step3_Verification_Report_v2_Audit.csv':'f18a9c553513a44f1dae386ba27597560db385e15ace1591df5262ffe46683dd'}

def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def need(ok,message):
    if not ok:raise ValueError(message)
def dump(path,value):Path(path).write_text(json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False,default=str)+'\n',encoding='utf-8')

def baseline(a):
    data=a.load_inputs();outer=a.outer();rows=[]
    for label,cohort,name in [('BASELINE_IBM','IBM','Step4_Baseline_Predictions.csv'),('BASELINE_HR','HR_Primary','Step4_HR_Primary_Baseline_Predictions.csv')]:
        t=a.read(label,name);core=data[cohort+'_Core'][1];extended=data[cohort+'_Extended'][1]
        need(set(core.Row_ID)==set(extended.Row_ID),'Core/Extended employees differ')
        y=core.set_index('Row_ID').Attrition.astype(int);ye=extended.set_index('Row_ID').Attrition.astype(int)
        need(y.equals(ye.reindex(y.index)),'Core/Extended target applicability differs')
        need(set(t.Repetition)=={'1','2','3'} and set(t.Outer_Fold)=={'1','2','3','4','5'},'Baseline repetition/fold scope differs')
        need(not t.duplicated(['Baseline_Type','Repetition','Row_ID']).any(),'Duplicated baseline prediction key')
        for (rep,fold),g in t.groupby(['Repetition','Outer_Fold'],sort=False):
            sid=cohort+'__MAIN_r'+rep+'__OUTER_f'+fold;parts=outer[outer.Split_ID.eq(sid)]
            need(len(parts)>0 and parts.Row_ID.is_unique,'Missing or duplicated frozen baseline context '+sid)
            train=parts.loc[parts.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist();test=parts.loc[parts.Assignment_Role.eq('TEST'),'Row_ID'].tolist()
            need(train and test and not set(train)&set(test) and set(train)|set(test)==set(core.Row_ID),'Frozen outer populations overlap or are incomplete')
            p=float(y.loc[train].mean());need(p!=.5,'Undocumented majority tie')
            seed=8000+5*(int(rep)-1)+int(fold)-1;classes=random.Random(seed).choices([0,1],weights=[1-p,p],k=len(test))
            need(set(g.Baseline_Type)=={'Majority_Class','Stratified_Random','Training_Prevalence_Probability'},'Registered baseline labels differ')
            for kind,b in g.groupby('Baseline_Type',sort=False):
                need(b.Row_ID.tolist()==test,'Baseline frozen test order differs '+sid)
                need(np.array_equal(b.Observed_Target.astype(int),y.loc[test]),'Baseline target mismatch')
                need(np.allclose(b.Training_Prevalence.astype(float),p,atol=1e-12,rtol=1e-12),'Training prevalence mismatch')
                if kind=='Majority_Class':need(b.Predicted_Probability.eq('').all() and b.Predicted_Class.astype(float).eq(int(p>.5)).all() and b.Baseline_Seed.eq('').all(),'Majority output/N/A mismatch')
                elif kind=='Stratified_Random':need(b.Predicted_Probability.eq('').all() and b.Baseline_Seed.astype(float).eq(seed).all() and np.array_equal(b.Predicted_Class.astype(float),classes),'Stratified-random output/seed mismatch')
                elif kind=='Training_Prevalence_Probability':need(b.Predicted_Class.eq('').all() and b.Baseline_Seed.eq('').all() and np.allclose(b.Predicted_Probability.astype(float),p,atol=1e-12,rtol=1e-12),'Training-prevalence output/N/A mismatch')
                rows.append({'Cohort':cohort,'Split_ID':sid,'Baseline_Type':kind,'Employees':len(b),'Training_Prevalence':p,'Random_Seed':seed if kind=='Stratified_Random' else '', 'Status':'PASS'})
    need(len(rows)==90,'Expected90 saved baseline split checks');return rows

def run(package,prior,step3,destination):
    package=Path(package);prior=Path(prior);step3=Path(step3);destination=Path(destination)
    need(package.is_dir() and prior.is_dir(),'Package/prior audit unavailable; mount the correct Drive first')
    need(not (package/'08_Final_Verification/Step4_Final_Hashes.csv').exists(),'Package already finalized. Stop and preserve it; do not apply an unrecorded correction.')
    src=prior/'Step4_Phase16_Verification_Source.py';need(src.is_file() and digest(src)==ORIGINAL_SOURCE_SHA,'Prior audit source is not the exact issued verifier')
    need(digest(package/'08_Final_Verification/Step4_Phase15_Run_Evidence.json')==PHASE15_SHA,'Phase15 evidence differs from reviewed package')
    destination.mkdir(parents=True,exist_ok=False);shutil.copyfile(__file__,destination/'Phase16_Reconciliation_Repair_Source.py')
    cfg=json.loads((prior/'Configuration.json').read_text());need(Path(cfg['PACKAGE_DIR']).resolve()==package.resolve(),'Prior audit points to a different package')
    dump(destination/'Original_Audit_Link.json',{'Original_Audit':str(prior),'Original_Source_SHA256':ORIGINAL_SOURCE_SHA,'Original_Configuration_SHA256':digest(prior/'Configuration.json'),'Package':str(package),'Phase15_Evidence_SHA256':PHASE15_SHA,'Repair_Source_SHA256':digest(__file__),'Original_Records_Modified':False,'Package_Modified':False,'Repair':'Recognize exact registered Training_Prevalence_Probability; rerun real baseline reconstruction, not relabel previous result'})
    # This imports only the previously issued hash-verified verification library.
    # It does not import any executed modeling source or invoke its CLI/main.
    spec=importlib.util.spec_from_file_location('verified_phase16_audit_library',src);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    a=module.Audit(cfg,destination)
    def reconstruct():
        rows=baseline(a);pd.DataFrame(rows).to_csv(destination/'Baseline_Reconstruction_Corrected.csv',index=False)
        return 'All90 saved cohort/fold/baseline outputs reconstructed, including exact Training_Prevalence_Probability; N/A fields retained; no model fits'
    a.check('BASELINE_RECONSTRUCTION','STEP4',reconstruct,'All registered baseline predictions match frozen training labels/ordering and registered random seeds',kind='INDEPENDENT_RECALCULATION_VERSIONED_CORRECTION')
    # Keep the old audit intact. This is a linked fresh supplement, not a silent replacement.
    pd.DataFrame(a.rows,columns=module.FIELDS).to_csv(destination/'Corrected_Checks.csv',index=False)
    (destination/'Review_Evidence').mkdir();collected=[];gaps=[]
    def capture(path,label,recorded=None,basis='PHASE15_BOUND_SOURCE'):
        p=Path(path);need(p.is_file(),'Unavailable evidence: '+str(p));h=digest(p)
        if recorded:need(h==recorded,'Recorded evidence hash mismatch: '+str(p))
        dest=destination/'Review_Evidence'/h[:16]/p.name;dest.parent.mkdir(exist_ok=True)
        if dest.exists():need(digest(dest)==h,'Evidence copy changed')
        else:shutil.copyfile(p,dest)
        collected.append({'Original_Path':str(p),'Review_Packet_Path':dest.relative_to(destination).as_posix(),'Observed_SHA256':h,'Recorded_SHA256':recorded or '', 'Identity_Basis':basis,'Role':label})
    def attempt(fn,label):
        try:fn()
        except Exception as ex:gaps.append({'Item':label,'Status':'NOT_VERIFIED','Details':str(ex)})
    for name in ['integrity_Checks.csv','inputs_Checks.csv','folds_Checks.csv','predictions_Checks.csv','training_Checks.csv','baselines_Checks.csv','fairness_Checks.csv','governance_Checks.csv','history_transfer_Checks.csv','report_Checks.csv','Configuration.json']:
        attempt(lambda n=name:capture(prior/n,'PREVIOUS_AUDIT_RECORD',basis='OBSERVED_PRESERVED_PRIOR_AUDIT_NOT_NEW_APPROVAL'),name)
    for name in ['README.txt','06_Reports/Step4_Final_Internal_Modeling_Report.html','07_Code_and_Execution_Evidence/Phase15_Configuration.json','07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv','08_Final_Verification/Historical_Notebook_Inspection.json']:
        attempt(lambda n=name:capture(package/n,'PACKAGE_REVIEW_ARTIFACT',a.e['Stable_Content_Hashes'].get(n,a.e['Final_Control_Hashes_Excluding_This_Evidence'].get(PurePosixPath(n).name))),name)
    for key,s in a.cfg['EVIDENCE'].items():attempt(lambda k=key,x=s:capture(a.logical(x['Path']),'ROOT_'+k,x.get('SHA256')),key)
    for s in a.cfg['AUTHORITIES']:
        if PurePosixPath(s['Path']).name not in ['Step4_Outer_Fold_Manifest.csv','Step4_Inner_Fold_Manifest.csv','Step4_Auxiliary_Fold_Manifest.csv']:
            attempt(lambda x=s:capture(a.logical(x['Path']),x['Role'],x['SHA256']),s['Path'])
    # Specific scientific review sources selected by role inside exact evidence-bound runs.
    for r in a.mapping.to_dict('records'):
        logical=r['Original_Source_Path'];name=PurePosixPath(logical).name
        selected=(name.endswith('.py') and 'Executed_Source' in name) or name in ['Step4_Phase12_weights.csv','Step4_Phase12_optimization.csv','Step4_Fairness_Scope_Register.csv','Step4_Fairness_Subgroup_Counts.csv','Step4_Fairness_Results.csv','Step4_Fairness_Disparities.csv','Step4_Fairness_Aware_Blind_Comparison.csv','Step4_Final_Model_Selection_Register.csv','Step4_Phase14_Researcher_Decision_Recorded.json','Step4_Shortlist_Stability_Results.csv','Step4_Primary_Aggregated_Performance.csv','Step4_Model_Selection_Register.csv','Step4_Phase10_Shortlist_Confirmation_Report.md','Step4_Phase14_Fairness_Supplement.json'] or ('Governance/' in logical and name.endswith(('.json','.csv','.txt'))) or ('/Blind_Units/' in logical and name=='Before_Fitting.json')
        if selected and r['Packaged_Relative_Path']:
            p=a.safe(r['Packaged_Relative_Path'])
            if p.is_file() and p.stat().st_size<=20*1024**2:attempt(lambda p=p,r=r:capture(p,'IDENTITY_BOUND_SCIENTIFIC_REVIEW',r['Source_SHA256']),logical)
    def step3_records():
        hashes=step3/'Step3_Final_Package_SHA256.csv';need(hashes.is_file() and digest(hashes)==STEP3_LIST_SHA,'Step3 recorded hash list differs from previously verified local package');capture(hashes,'STEP3_EXISTING_HASH_LIST',STEP3_LIST_SHA,'EXISTING_RECORDED_HASH_LIST_LOCALLY_VERIFIED_PREVIOUSLY')
        m=pd.read_csv(hashes,dtype=str,keep_default_na=False);need({'Relative_Path','SHA256'}<=set(m),'Unsupported recorded Step3 hash schema');need(m.Relative_Path.is_unique,'Duplicate hash-list paths');byrel=m.set_index('Relative_Path')
        for name,h in REPORTS.items():
            need(name in byrel.index and byrel.loc[name,'SHA256']==h,'Step3 report not bound to same recorded hash list');capture(step3/name,'STEP3_COMPLEMENTARY_REPORT',h,'EXISTING_RECORDED_STEP3_PACKAGE_HASH')
        report=pd.read_csv(step3/'Step3_Verification_Report_v2.csv',dtype=str,keep_default_na=False);audit=pd.read_csv(step3/'Step3_Verification_Report_v2_Audit.csv',dtype=str,keep_default_na=False)
        need(len(report)==142 and report.Status.eq('PASS').all() and len(audit)==16,'Step3 report scope/status differs')
        links=[];manifest=pd.read_csv(a.by_name('Step4_Input_Manifest.csv'),dtype=str,keep_default_na=False)
        for row in audit.to_dict('records'):
            if row['Artifact_Type'] not in ['Internal model-ready file','Protected-attribute file']:continue
            matches=manifest[manifest.Relative_Path.map(lambda p:PurePosixPath(p).name).eq(row['Artifact'])];need(len(matches)==1,'Need exact Step4 manifest match for '+row['Artifact']);r=matches.iloc[0]
            logical=r.Relative_Path if r.Relative_Path.startswith('/') else '/content/drive/MyDrive/Step4_Project/'+r.Relative_Path
            p=a.logical(logical);need(row['Relative_Path'] in byrel.index and row['SHA256']==byrel.loc[row['Relative_Path'],'SHA256']==r.SHA256==digest(p),'Step3-to-Step4 input bytes differ: '+row['Artifact'])
            links.append({'Artifact':row['Artifact'],'Step3_Recorded_SHA256':row['SHA256'],'Step4_Manifest_SHA256':r.SHA256,'Step4_Packaged_SHA256':digest(p),'Status':'PASS'})
        need(len(links)==12,'Expected8 internal+4 protected input lineage links');pd.DataFrame(links).to_csv(destination/'Step3_Step4_Input_Hash_Linkage.csv',index=False)
        for rel,row in byrel.iterrows():
            if PurePosixPath(rel).suffix.lower() not in ['.csv','.json','.txt','.docx']:continue
            if rel.startswith(('EDA_Figures','Internal_Model_Ready_Files','Protected_Attribute_Files')):continue
            p=(step3/rel).resolve();need(p.is_relative_to(step3.resolve()),'Step3 path escape')
            attempt(lambda p=p,r=row:capture(p,'STEP3_MAPPING_TRANSFER_OR_COMPLETION',r.SHA256,'EXISTING_RECORDED_STEP3_PACKAGE_HASH'),rel)
        dump(destination/'Step3_Identity_Findings.json',{'Report_Checks':142,'Report_NonPASS':0,'Audit_Artifact_Rows':16,'Internal_Protected_Input_Hash_Links':len(links),'Documentation_Error_Chronology':'Not established from file hashes alone. Presence of Word documents is not proof that historical cell338 later executed successfully.','Approval_Claims_Added':False,'New_Observed_Hashes_Are_Not_Past_Approval':True})
        print('Step3:142 saved checks/16 audit records confirmed;12 Step3-to-Step4 input hash links verified.',flush=True)
    attempt(step3_records,'STEP3_RECORDED_IDENTITIES_AND_INPUT_LINKAGE')
    pd.DataFrame(collected).to_csv(destination/'Review_Packet_File_Identities.csv',index=False)
    pd.DataFrame(gaps,columns=['Item','Status','Details']).to_csv(destination/'Review_Packet_Gaps.csv',index=False)
    dump(destination/'Repair_Run_Evidence.json',{'Source_SHA256':digest(__file__),'Original_Source_SHA256':ORIGINAL_SOURCE_SHA,'Original_Audit':str(prior),'Package':str(package),'Baseline_Check':a.rows,'Review_Files':len(collected),'Collection_Gaps':gaps,'Model_Fits':0,'New_Predictions':0,'Original_Audit_Modified':False,'Package_Modified':False,'No_Full_Package_Rehash':True,'Step4_Completion_Claimed':False,'Step5_Approved':False,'Next_Action':'Review collected identity-bound evidence, then issue a versioned integrated reconciliation. Do not run original Cell12 yet; the supplement is not silently substituted into the prior audit.'})
    output=destination.with_suffix('.zip')
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
        for p in sorted(destination.rglob('*')):
            if p.is_file():archive.write(p,destination.name+'/'+p.relative_to(destination).as_posix())
    print('BASELINE RESULT:',a.rows[0]['Status'],flush=True)
    print('REVIEW ZIP:',output,flush=True);print('ZIP SHA256:',digest(output),flush=True)
    print('Original audit/package unchanged. Do not run original Phase16 Cell12 yet.',flush=True)
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--package',required=True);p.add_argument('--prior',required=True);p.add_argument('--step3',required=True);p.add_argument('--output',required=True);args=p.parse_args();run(args.package,args.prior,args.step3,args.output)
