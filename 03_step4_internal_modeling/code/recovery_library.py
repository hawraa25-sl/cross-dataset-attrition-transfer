"""Explicit saved-result recovery. No estimator, calibrator, prediction or fold generation."""
from pathlib import Path,PurePosixPath
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,hashlib,importlib.metadata,json,os,platform,shutil,sys,uuid
import numpy as np
import pandas as pd

P15_SHA='37fd37c54ee93e58696e465f53126a7fdef7813ed0d9333838ed1e8d7d0aa50c'
P16_SOURCE_SHA='719c1a7310320012077c326edc57a7c4d52f28c8c81fa82594c1c84aa14bbac6'
REPAIR_SOURCE_SHA='045b654c1a5204371b549e1bc6038dc9b6d242e5b9c2435c94c2ab1a40949375'
def need(condition,message):
    if not condition:raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def read(path):return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,default=str)+'\n').encode()
def put(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():need(path.read_bytes()==data,'Existing recovery output differs; create a new recovery run rather than overwriting history: '+str(path));return
    with path.open('xb') as f:f.write(data)
def csvput(path,df):put(path,df.to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))

class Recovery:
    def __init__(self,c,run):
        self.c=c;self.run=Path(run);self.package=Path(c['PACKAGE_DIR']);self.audit=Path(c['AUDIT_DIR']);self.repair=Path(c['REPAIR_DIR']);self.used={}
        need(c['MODE']=='RECOVER_COMPLETED_ONLY' and c['ALLOW_MODEL_FITTING'] is False,'Only no-fitting recovery is implemented')
        epath=self.package/'08_Final_Verification/Step4_Phase15_Run_Evidence.json';need(digest(epath)==P15_SHA,'Phase15 evidence differs from reviewed identity');self.e=json.loads(epath.read_text())
        self.bound('07_Code_and_Execution_Evidence/Phase15_Configuration.json');self.bound('07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv')
        self.cfg=json.loads((self.package/'07_Code_and_Execution_Evidence/Phase15_Configuration.json').read_text());self.mapping=read(self.package/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv')
    def bound(self,relative):
        p=(self.package/relative).resolve();need(p.is_relative_to(self.package.resolve()),'Unsafe package path')
        expected=self.e['Stable_Content_Hashes'].get(relative,self.e['Final_Control_Hashes_Excluding_This_Evidence'].get(PurePosixPath(relative).name) if relative.startswith('08_Final_Verification/') else None)
        need(expected and p.is_file() and digest(p)==expected,'Consumed artifact missing or changed: '+relative);self.used[str(p)]=expected;return p
    def logical(self,logical):
        rows=self.mapping[self.mapping.Original_Source_Path.eq(logical)];need(len(rows)>0,'Exact source absent from package map: '+logical)
        values=set(zip(rows.Packaged_Relative_Path,rows.Source_SHA256));need(len(values)==1,'Ambiguous source identity: '+logical);relative,h=values.pop();p=self.bound(relative);need(digest(p)==h,'Source-map hash differs');return p
    def root(self,label):
        spec=self.cfg['EVIDENCE'][label];p=self.logical(spec['Path'])
        if spec.get('SHA256'):need(digest(p)==spec['SHA256'],'Recorded root identity differs: '+label)
        return json.loads(p.read_text(encoding='utf-8-sig'))
    def output(self,label,name):
        e=self.root(label);paths=[];parent=str(PurePosixPath(self.cfg['EVIDENCE'][label]['Path']).parent)
        for key,value in e.get('Outputs',e.get('Output_Files',{})).items():
            p=value.get('Path',value.get('path')) if isinstance(value,dict) else parent+'/'+key
            if p and PurePosixPath(p).name==name:paths.append(p)
        if name in e.get('Output_Paths',{}):paths.append(e['Output_Paths'][name])
        if label=='P14':paths=[p for p in paths if str(PurePosixPath(p).parent)==e['Report_Directory']]
        need(len(set(paths))==1,'One exact output required: '+label+'/'+name);return self.logical(paths[0])
    def identities(self):
        need(self.e['Status']=='READY_FOR_PHASE16','Phase15 package not ready')
        need(digest(self.audit/'Step4_Phase16_Verification_Source.py')==P16_SOURCE_SHA,'Prior verifier source differs')
        need(digest(self.repair/'Phase16_Reconciliation_Repair_Source.py')==REPAIR_SOURCE_SHA,'Prior repair source differs')
        for label in self.cfg['EVIDENCE']:self.root(label)
        software={'Python':platform.python_version()}
        for p in ['numpy','pandas','scikit-learn']:
            try:software[p]=importlib.metadata.version(p)
            except importlib.metadata.PackageNotFoundError:software[p]='MISSING'
        put(self.run/'Recovery_Environment.json',jb({'Current_Verification_Environment':software,'Historical_Modeling_Environment':self.root('P9')['Software'],'Fresh_Model_Fitting_Performed':False}))
        source_refs=self.mapping[self.mapping.Original_Source_Path.str.endswith('.py')&self.mapping.Role.str.contains('EXECUTED_SOURCE',regex=False)]
        csvput(self.run/'Historical_Modeling_Code_References.csv',source_refs)
        return 'Exact package/evidence roots and prior verification/repair sources identified; modeling sources referenced, not executed.'
    def previous_evidence(self):
        rows=[]
        for stage,expected in self.c['PRIOR_CHECK_HASHES'].items():
            p=self.audit/(stage+'_Checks.csv');need(p.is_file() and digest(p)==expected,'Prior stage CSV differs: '+stage);t=read(p);t['Original_Check_Status']=t.Status;t['Recovery_Evidence_Type']='REUSED_SAVED_VERIFICATION_RECORD';t['Original_Check_File']=str(p);t['Original_Check_File_SHA256']=expected;rows.append(t);self.used[str(p)]=expected
        prior=pd.concat(rows,ignore_index=True);csvput(self.run/'Preserved_Prior_Verification_Checks.csv',prior)
        p=self.repair/'Corrected_Checks.csv';need(digest(p)==self.c['CORRECTED_CHECK_SHA256'],'Corrected baseline check differs');corrected=read(p);need(len(corrected)==1 and corrected.Check_ID.iloc[0]=='BASELINE_RECONSTRUCTION' and corrected.Status.iloc[0]=='PASS','Baseline repair not complete');self.used[str(p)]=digest(p);csvput(self.run/'Preserved_Baseline_Correction.csv',corrected)
        linkage=self.repair/'Step3_Step4_Input_Hash_Linkage.csv';need(digest(linkage)==self.c['INPUT_LINKAGE_SHA256'],'Step3 input linkage differs');t=read(linkage);need(len(t)==12 and t.Status.eq('PASS').all(),'Input linkage incomplete');csvput(self.run/'Preserved_Input_Lineage.csv',t);self.used[str(linkage)]=digest(linkage)
        result={'Original_Audit_Statuses':prior.groupby(['Scope','Criticality','Status']).size().to_dict(),'Baseline_Repair':'PASS','Input_Hash_Linkage':'12 matching records','Evidence_Scope':'These records are reused, not freshly re-executed. Original audit rows are not silently rewritten. Open requirements remain open.'}
        result['Original_Audit_Statuses']={str(k):int(v) for k,v in result['Original_Audit_Statuses'].items()};put(self.run/'Previous_Evidence_Readback.json',jb(result))
        return 'Prior verification CSV identities, baseline correction and12 input links read back without rerunning the full package hash audit.'
    def primary_metrics(self):
        from sklearn.metrics import average_precision_score,brier_score_loss,roc_auc_score
        p=read(self.output('P9','Step4_Primary_Experiment_Predictions.csv'));reference=read(self.output('P10_INITIAL','Step4_Aggregated_Performance.csv'))
        need(len(p)==52470 and p.Experiment_ID.nunique()==20 and set(p.Repetition)=={'1','2','3'},'Primary recovery scope differs');need(not p.duplicated(['Experiment_ID','Repetition','Row_ID']).any(),'Duplicate primary OOF record');rows=[]
        for exp,g in p.groupby('Experiment_ID',sort=False):
            fold=[];pooled=[]
            for (rep,f),t in g.groupby(['Repetition','Outer_Fold'],sort=False):
                y=t.Observed_Target.astype(int).to_numpy();q=t.Calibrated_Probability.map(float).to_numpy();c=t.Predicted_Class.astype(int).to_numpy();threshold=t.Selected_Threshold.map(float).to_numpy()
                need(np.isfinite(q).all() and ((q>=0)&(q<=1)).all() and np.array_equal(c,(q>=threshold).astype(int)),'Invalid saved primary probabilities/classes')
                fold.append(float(average_precision_score(y,q)))
            for rep,t in g.groupby('Repetition',sort=False):pooled.append(float(average_precision_score(t.Observed_Target.astype(int),t.Calibrated_Probability.map(float))))
            need(len(fold)==15 and len(pooled)==3,'Missing original schedule');saved=reference[(reference.Procedure_ID==exp)&reference.Probability_Stream.eq('CALIBRATED')&reference.Metric.eq('Average_Precision')];need(len(saved)==1,'Primary mean reference missing')
            for actual,col in [(np.mean(fold),'Mean'),(np.std(fold,ddof=1),'SD'),(np.mean(pooled),'Mean_Repetition_Pooled')]:need(np.isclose(actual,float(saved.iloc[0][col]),atol=1e-10,rtol=1e-10),'Recovered AP summary differs: '+exp+'/'+col)
            rows.append({'Procedure_ID':exp,'Employees':g.Row_ID.nunique(),'OOF_Rows':len(g),'Outer_Evaluations':len(fold),'Calibrated_Mean_Outer_AP':float(np.mean(fold)),'Calibrated_SD_Outer_AP':float(np.std(fold,ddof=1)),'Mean_Repetition_Pooled_AP':float(np.mean(pooled)),'Saved_Summary_Match':'PASS'})
        csvput(self.run/'Reproduced_Primary_AP_Summaries.csv',pd.DataFrame(rows));return '20 primary summaries independently reproduced from52470 saved OOF records; predictions were reused, not generated.'
    def branch_and_report(self):
        rows=[]
        for bid,count in [('12.1',300),('12.2',60),('12.3',300),('12.4',300),('12.5',300),('12.6',210),('12.7',30)]:
            e=self.root('P'+bid);need(e['Unique_Validated_Outer_Units']==count,'Branch count differs: '+bid);rows.append({'Branch':bid,'Saved_Validated_Outer_Evaluations':count,'Evidence_Status':e['Status'],'Reused':True})
        f=self.root('P13');need(f['Status']=='COMPLETE_EXPLORATORY_FAIRNESS' and f['Blind_Validated_Outer_Units']==30,'Fairness scope incomplete')
        selection=read(self.output('P14','Step4_Final_Model_Selection_Register.csv'));expected={'IBM':'IBM_Extended_LR_PRIMARY','HR_Primary':'HR_Primary_Core_LR_PRIMARY'}
        for cohort,exp in expected.items():t=selection[selection.Cohort.eq(cohort)];need(len(t)==1 and t.Hierarchy_Selected_Procedure.iloc[0]==exp and t.Status.iloc[0]=='FINAL_RECORDED','Recorded principal differs')
        csvput(self.run/'Recovered_Branch_Statuses.csv',pd.DataFrame(rows));csvput(self.run/'Recovered_Principal_Decisions.csv',selection)
        # Preserve an exact report copy with an explicit copy/reproduction distinction.
        original=self.bound('06_Reports/Step4_Final_Internal_Modeling_Report.html');put(self.run/'Preserved_Phase15_Report.html',original.read_bytes())
        from html import escape
        ap=read(self.run/'Reproduced_Primary_AP_Summaries.csv')
        html='<!doctype html><html lang="en"><meta charset="utf-8"><title>Step4 recovery execution</title><style>body{font:16px/1.6 system-ui;max-width:1150px;margin:40px auto;padding:20px}table{border-collapse:collapse;display:block;overflow:auto;font-size:13px}th,td{padding:8px;border:1px solid #ccc;text-align:left}</style><h1>Step4 saved-result recovery</h1><p>Fresh execution of a recovery workflow. No model/calibrator fitting, prediction generation, fold regeneration or bootstrap resampling. Historical fitted procedures and saved predictions remain unchanged. This is not a fresh full modeling execution.</p><p>AP summaries below were recalculated from saved predictions. The separately copied Phase15 report is preserved byte-identically, not represented as freshly regenerated scientific analysis.</p>'+ap.to_html(index=False)+'<h2>Preserved branch evidence</h2>'+pd.DataFrame(rows).to_html(index=False)+'<h2>Requirement still open</h2><p>The governing final-notebook execution requirement remains NOT_VERIFIED pending documented resolution. Phase16 review and Step5 handoff are separate. No supervisor, deployment or fairness approval is asserted.</p>'
        put(self.run/'Recovery_Report.html',html.encode());return 'Seven branch counts, completed fairness and principal decisions recovered; new recovery report written; original report copied without change.'
    def finish(self):
        receipts=[]
        for stage in ['identities','previous_evidence','primary_metrics','branch_and_report']:
            p=self.run/(stage+'_Receipt.json');need(p.is_file(),'Stage not executed: '+stage);e=json.loads(p.read_text());need(e['Status']=='PASS' and e['Source_SHA256']==self.c['SOURCE_SHA256'],'Stage source/status conflict');receipts.append(e)
            for rel,h in e['Output_SHA256'].items():need(digest(self.run/rel)==h,'Recovery stage output changed: '+rel)
            sources=json.loads((self.run/(stage+'_Sources.json')).read_text())
            for path,h in sources.items():
                need(path not in self.used or self.used[path]==h,'Conflicting consumed source identity');self.used[path]=h
        need(all(receipts[i]['Ended_UTC']<=receipts[i+1]['Started_UTC'] for i in range(3)),'Recovery stages were not executed in order')
        put(self.run/'Executed_Source_and_Artifact_References.json',jb(self.used))
        result={'Workflow_Status':'COMPLETED_SAVED_RESULT_RECOVERY','Source_SHA256':self.c['SOURCE_SHA256'],'Package':str(self.package),'Original_Audit':str(self.audit),'Model_Fits':0,'Calibrator_Fits':0,'New_Predictions':0,'Folds_Regenerated':False,'Bootstrap_Resampling':False,'Fresh_Full_Modeling_Execution':False,'Fresh_Recovery_Workflow_Execution':True,'Final_Notebook_Requirement':'NOT_VERIFIED_PENDING_DOCUMENTED_RESOLUTION','Step4_Completion_Claimed':False,'Step5_Approved':False,'Principal_Procedures':{'IBM':'IBM_Extended_LR_PRIMARY','HR_Primary':'HR_Primary_Core_LR_PRIMARY'},'Original_Files_Modified':False,'Executed_Stages':receipts,'Notebook_Export':'Save/download the actual executed launcher after all cells finish. Its saved outputs and ordered execution metadata must be inspected; this script does not silently certify the notebook.'}
        put(self.run/'Recovery_Execution_Evidence.json',jb(result));return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--run',required=True);p.add_argument('--stage',required=True);x=p.parse_args();c=json.loads(Path(x.config).read_text());need(digest(__file__)==c['SOURCE_SHA256'],'Recovery source changed')
    r=Recovery(c,x.run)
    if x.stage=='finish':print(json.dumps(r.finish(),indent=2));return
    need(x.stage in ['identities','previous_evidence','primary_metrics','branch_and_report'],'Unknown recovery stage')
    start=datetime.now(ZoneInfo('UTC')).isoformat();result=getattr(r,x.stage)();end=datetime.now(ZoneInfo('UTC')).isoformat();put(Path(x.run)/(x.stage+'_Sources.json'),jb(r.used))
    names={'identities':['Recovery_Environment.json','Historical_Modeling_Code_References.csv'],'previous_evidence':['Preserved_Prior_Verification_Checks.csv','Preserved_Baseline_Correction.csv','Preserved_Input_Lineage.csv','Previous_Evidence_Readback.json'],'primary_metrics':['Reproduced_Primary_AP_Summaries.csv'],'branch_and_report':['Recovered_Branch_Statuses.csv','Recovered_Principal_Decisions.csv','Preserved_Phase15_Report.html','Recovery_Report.html']}[x.stage]+[x.stage+'_Sources.json']
    bindings={name:digest(Path(x.run)/name) for name in names}
    put(Path(x.run)/(x.stage+'_Receipt.json'),jb({'Stage':x.stage,'Status':'PASS','Started_UTC':start,'Ended_UTC':end,'Source_SHA256':c['SOURCE_SHA256'],'Process_ID':os.getpid(),'Fresh_Python_Process':True,'Result':result,'Output_SHA256':bindings}));print(x.stage,'PASS',result,flush=True)
if __name__=='__main__':main()
