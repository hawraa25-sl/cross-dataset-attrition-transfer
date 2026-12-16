"""Step 4 Phase 9: immutable evidence, readiness gates and resumable primary-only fits."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import ast,contextlib,csv,hashlib,importlib,importlib.metadata,inspect,io,itertools,json,math,os,platform,random,re,sys,time,traceback,uuid,warnings,zipfile
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

VERSION='Phase9_Primary_v1'
TZ=ZoneInfo('Asia/Beirut')
PLAN_SHA='86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33'
CLAR01_SHA='f1b3a3b13850130009f92fa76941b38aa6d1110e0ea663491e40c628a07a96bd'
FAMILIES={'LR':'Standard L2 Logistic Regression','RF':'Random Forest','XGBoost':'XGBoost','LightGBM':'LightGBM','CatBoost':'CatBoost'}
OUTER_SEEDS={1:42,2:142,3:242}
LOG_LOSS_EPSILON=1e-6
PACKAGES=['numpy','pandas','scikit-learn','scipy','xgboost','lightgbm','catboost','joblib','threadpoolctl']
PRIMARY_FILES=['IBM_Core_Internal.csv','IBM_Extended_Internal.csv','HR_Primary_Core_Internal.csv','HR_Primary_Extended_Internal.csv']
PRED_COLS=['Row_ID','Experiment_ID','Dataset','Target_Version','Configuration','Model','Analysis_Role','Weighting_Branch',
    'Calibration_Branch','Fairness_Branch','Repetition','Outer_Fold','Split_ID','Observed_Target','Uncalibrated_Probability',
    'Calibrated_Probability','Selected_Threshold','Predicted_Class','Selected_Hyperparameters','Candidate_ID','Outer_Seed',
    'Inner_Seed_ID','Candidate_Sampling_Seed','Estimator_Seed','Calibration_Seed','Threshold_Fold_Seed']
OUTPUTS={'predictions':'Step4_Primary_Experiment_Predictions.csv','metrics':'Step4_Primary_Outer_Fold_Results.csv',
    'inner':'Step4_Primary_Inner_Candidate_Scores.csv','selected':'Step4_Primary_Selected_Candidates.csv',
    'candidates':'Step4_Primary_Candidate_Lists.csv','calibration':'Step4_Primary_Calibration_Evidence.csv',
    'thresholds':'Step4_Primary_Threshold_Register.csv','runtime':'Step4_Primary_Runtime.csv',
    'warnings':'Step4_Primary_Warnings_and_Failures.csv','verification':'Step4_Primary_Verification.csv'}

PROFILES={'IBM_Core': {'Numeric': ['Age', 'DistanceFromHome', 'Education', 'JobLevel', 'MonthlyIncome', 'StockOptionLevel'], 'Categorical': ['BusinessTravel', 'Department', 'EducationField', 'Gender', 'JobRole', 'MaritalStatus'], 'Ordinal': ['Education', 'JobLevel', 'StockOptionLevel']}, 'IBM_Extended': {'Numeric': ['Age', 'DailyRate', 'DistanceFromHome', 'Education', 'EnvironmentSatisfaction', 'HourlyRate', 'JobInvolvement', 'JobLevel', 'JobSatisfaction', 'MonthlyIncome', 'MonthlyRate', 'NumCompaniesWorked', 'PercentSalaryHike', 'PerformanceRating', 'RelationshipSatisfaction', 'StockOptionLevel', 'TotalWorkingYears', 'TrainingTimesLastYear', 'WorkLifeBalance', 'YearsAtCompany', 'YearsInCurrentRole', 'YearsSinceLastPromotion', 'YearsWithCurrManager'], 'Categorical': ['BusinessTravel', 'Department', 'EducationField', 'Gender', 'JobRole', 'MaritalStatus', 'OverTime'], 'Ordinal': ['Education', 'EnvironmentSatisfaction', 'JobInvolvement', 'JobLevel', 'JobSatisfaction', 'PerformanceRating', 'RelationshipSatisfaction', 'StockOptionLevel', 'WorkLifeBalance']}, 'HR_Primary_Core': {'Numeric': ['Age_At_Reference', 'Salary'], 'Categorical': ['Department', 'MaritalDesc', 'Position', 'Sex'], 'Ordinal': []}, 'HR_Primary_Extended': {'Numeric': ['Absences', 'Age_At_Reference', 'DaysLateLast30', 'EmpSatisfaction', 'Salary', 'SpecialProjectsCount'], 'Categorical': ['Department', 'MaritalDesc', 'PerformanceScore', 'Position', 'Sex'], 'Ordinal': ['EmpSatisfaction']}}
CONFIRMED_CLAR02_SHA='919d9e15f90e4a46155acf1426f06e1b8e0f0f66c1ce8e73eaf63def91f5b079'
CONFIRMATION_RECORD_SHA='7ef4697db43ea9b778313309861cf41bf7f4b61d43c987d8f4cf25506be8dbf4'
EXPECTED_SEARCH_ROWS={'LR': {'HR': {'C': '0.001, 0.01, 0.1, 1', 'Penalty': 'L2 only', 'Solver': 'lbfgs fixed', 'max_iter': '5000 fixed', 'Weights': 'Section 14 branch only'}, 'IBM': {'C': '0.001, 0.01, 0.1, 1, 10', 'Penalty': 'L2 only', 'Solver': 'lbfgs fixed', 'max_iter': '5000 fixed', 'Weights': 'Section 14 branch only'}}, 'RF': {'HR': {'n_estimators': '500 fixed', 'max_depth': '2, 3, 4', 'min_samples_leaf': '5, 10, 20', 'max_features': 'sqrt, 0.5, 1.0', 'Other fixed settings': 'bootstrap=True; criterion=gini', 'Weights': 'Section 14 branch only'}, 'IBM': {'n_estimators': '500 fixed', 'max_depth': '3, 5, 8', 'min_samples_leaf': '5, 10, 20', 'max_features': 'sqrt, 0.5, 1.0', 'Other fixed settings': 'bootstrap=True; criterion=gini', 'Weights': 'Section 14 branch only'}}, 'XGBoost': {'HR': {'max_depth': '1, 2, 3', 'min_child_weight': '1, 3, 5', 'learning_rate': '0.03, 0.05, 0.1', 'n_estimators': '200, 400, 600', 'reg_lambda': '3, 10, 30', 'subsample / colsample_bytree': '0.8 / 0.8 fixed', 'Other fixed settings': 'binary:logistic; hist; reg_alpha=0; gamma=0', 'Weights': 'Section 14 branch only'}, 'IBM': {'max_depth': '2, 3, 4', 'min_child_weight': '1, 5, 10', 'learning_rate': '0.03, 0.05, 0.1', 'n_estimators': '200, 400, 600', 'reg_lambda': '1, 5, 10', 'subsample / colsample_bytree': '0.8 / 0.8 fixed', 'Other fixed settings': 'binary:logistic; hist; reg_alpha=0; gamma=0', 'Weights': 'Section 14 branch only'}}, 'LightGBM': {'HR': {'(max_depth, num_leaves)': '(2,3), (3,5), (3,7)', 'min_child_samples': '10, 20, 30', 'learning_rate': '0.03, 0.05, 0.1', 'n_estimators': '200, 400, 600', 'reg_lambda': '3, 10, 30', 'colsample_bytree': '0.8 fixed', 'Other fixed settings': 'binary; gbdt; reg_alpha=0; subsample=1; subsample_freq=0', 'Weights': 'Section 14 branch only'}, 'IBM': {'(max_depth, num_leaves)': '(3,7), (4,15), (5,15), (5,31)', 'min_child_samples': '10, 20, 40', 'learning_rate': '0.03, 0.05, 0.1', 'n_estimators': '200, 400, 600', 'reg_lambda': '1, 5, 10', 'colsample_bytree': '0.8 fixed', 'Other fixed settings': 'binary; gbdt; reg_alpha=0; subsample=1; subsample_freq=0', 'Weights': 'Section 14 branch only'}}, 'CatBoost': {'HR': {'depth': '2, 3, 4', 'learning_rate': '0.03, 0.05, 0.1', 'iterations': '200, 400, 600', 'l2_leaf_reg': '3, 10, 30', 'random_strength': '1 fixed', 'Other fixed settings': 'Logloss; SymmetricTree; CPU', 'Weights': 'Section 14 branch only'}, 'IBM': {'depth': '3, 4, 5', 'learning_rate': '0.03, 0.05, 0.1', 'iterations': '200, 400, 600', 'l2_leaf_reg': '3, 10, 30', 'random_strength': '1 fixed', 'Other fixed settings': 'Logloss; SymmetricTree; CPU', 'Weights': 'Section 14 branch only'}}}
EXPECTED_TIES={'LR': 'Inner AP ties within 1e-12: smaller C; then candidate ID.', 'RF': 'Inner AP ties within 1e-12: smaller depth, larger leaf; max_features sqrt,0.5,1.0; candidate ID.', 'XGBoost': 'Inner AP ties within 1e-12: smaller depth, larger child weight/L2, fewer rounds, lower learning rate; candidate ID.', 'LightGBM': 'Inner AP ties within 1e-12: smaller depth/leaves, larger child samples/L2, fewer rounds, lower learning rate; candidate ID.', 'CatBoost': 'Inner AP ties within 1e-12: smaller depth, larger L2, fewer rounds, lower learning rate; candidate ID.'}

class Pending(RuntimeError):pass
class IntegrityError(RuntimeError):pass
class FitFailure(RuntimeError):pass
def require(ok,message):
    if not ok:raise IntegrityError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def jb(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def cb(table):return table.fillna('').to_csv(index=False,lineterminator='\n',float_format='%.17g').encode('utf-8-sig')
def read_csv(path):
    path=Path(path)
    with path.open(encoding='utf-8-sig',newline='') as stream:cols=next(csv.reader(stream))
    require(len(cols)==len(set(cols)),'Duplicate CSV column: '+str(path))
    return pd.read_csv(path,dtype=str,keep_default_na=False)
def integer(x):
    require(bool(re.fullmatch(r'\d+(?:\.0+)?',str(x))),'Invalid integer: '+str(x));return int(float(x))
def id_hash(ids):return sha(jb(sorted(str(x) for x in ids)))
def doc_text(path):
    with zipfile.ZipFile(path) as z:r=ET.fromstring(z.read('word/document.xml'))
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    return '\n'.join(''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in r.findall('.//w:p',ns))
def software():
    result={'Python':platform.python_version()}
    for package in PACKAGES:
        try:result[package]=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:result[package]='MISSING'
    return result

def ranking_metrics(y, scores):
    """Non-interpolated AP and tie-aware ROC AUC; never treats labels as scores."""
    y, scores = np.asarray(y, dtype=int), np.asarray(scores, dtype=float)
    require(set(y) == {0,1} and np.isfinite(scores).all(), 'Ranking metric inputs invalid.')
    groups = pd.DataFrame({'score':scores, 'positive':y}).groupby('score', sort=True).positive.agg(['sum','count'])
    positive, negative = int(y.sum()), int((y==0).sum())
    lower_negatives = 0
    concordance = 0.0
    for row in groups.itertuples():
        pos, neg = int(row.sum), int(row.count-row.sum)
        concordance += pos*(lower_negatives + 0.5*neg)
        lower_negatives += neg
    descending = groups.iloc[::-1]
    cumulative_positive = descending['sum'].cumsum()
    cumulative_count = descending['count'].cumsum()
    ap = float(((descending['sum']/positive)*(cumulative_positive/cumulative_count)).sum())
    return ap, float(concordance/(positive*negative))

def calibration_diagnostic(y,p):
    # Evaluation-only joint unpenalized logit regression. It never changes a
    # calibrator, candidate, threshold, or prediction. Numerical failure -> N/A.
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float)
    z=np.log(np.clip(p,LOG_LOSS_EPSILON,1-LOG_LOSS_EPSILON)/(1-np.clip(p,LOG_LOSS_EPSILON,1-LOG_LOSS_EPSILON)))
    if np.ptp(z)<=1e-12:return None,None,'N/A: constant logit scores; joint slope/intercept not identifiable'
    design=np.column_stack([np.ones(len(y)),z]);beta=np.array([0.0,1.0])
    def loss(b):
        eta=design@b
        return float(np.sum(np.logaddexp(0,eta)-y*eta))
    try:
        for iteration in range(100):
            eta=design@beta;fitted=1/(1+np.exp(-np.clip(eta,-700,700)))
            weights=fitted*(1-fitted)
            information=design.T@(weights[:,None]*design)
            if np.linalg.cond(information)>1e12:return None,None,'N/A: ill-conditioned calibration diagnostic'
            delta=np.linalg.solve(information,design.T@(y-fitted))
            scale=1.0
            for _ in range(25):
                proposal=beta+scale*delta
                if loss(proposal)<=loss(beta)+1e-12:break
                scale*=0.5
            beta=proposal
            if not np.isfinite(beta).all() or np.max(np.abs(beta))>100:
                return None,None,'N/A: possible separation or unstable calibration diagnostic'
            if np.max(np.abs(scale*delta))<1e-8:return float(beta[1]),float(beta[0]),'OK'
        return None,None,'N/A: calibration diagnostic did not converge in 100 iterations'
    except np.linalg.LinAlgError:
        return None,None,'N/A: singular calibration diagnostic'

def threshold_mcc(y,p):
    y=np.asarray(y,int);p=np.asarray(p,float)
    require(set(y)=={0,1} and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid threshold-training scores.')
    cuts=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)])
    order=np.argsort(p,kind='stable');before=np.searchsorted(p[order],cuts,side='left')
    positives=np.r_[0,np.cumsum(y[order])][before]
    fn=positives;tn=before-positives;tp=y.sum()-fn;fp=(y==0).sum()-tn
    den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
    score=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(cuts)),where=den!=0)
    chosen=float(cuts[np.abs(score-score.max())<=1e-12].max())
    table=pd.DataFrame(dict(Cutoff=cuts,MCC=score,TN=tn,FP=fp,FN=fn,TP=tp))
    table['Selected']=table.Cutoff.eq(chosen)
    return chosen,table

def space(domain,family):
    hr=domain=='HR'
    if family=='LR':return [dict(C=c,penalty='l2',solver='lbfgs',max_iter=5000,class_weight=None) for c in ([.001,.01,.1,1.] if hr else [.001,.01,.1,1.,10.])]
    if family=='RF':return [dict(n_estimators=500,max_depth=d,min_samples_leaf=l,max_features=f,bootstrap=True,criterion='gini',class_weight=None)
        for d,l,f in itertools.product([2,3,4] if hr else [3,5,8],[5,10,20],['sqrt',.5,1.])]
    if family=='XGBoost':return [dict(max_depth=d,min_child_weight=w,learning_rate=lr,n_estimators=n,reg_lambda=l,
        subsample=.8,colsample_bytree=.8,objective='binary:logistic',tree_method='hist',reg_alpha=0,gamma=0,scale_pos_weight=1)
        for d,w,lr,n,l in itertools.product([1,2,3] if hr else [2,3,4],[1,3,5] if hr else [1,5,10],
            [.03,.05,.1],[200,400,600],[3,10,30] if hr else [1,5,10])]
    if family=='LightGBM':return [dict(max_depth=d,num_leaves=leaves,min_child_samples=m,learning_rate=lr,n_estimators=n,
        reg_lambda=l,colsample_bytree=.8,objective='binary',boosting_type='gbdt',reg_alpha=0,subsample=1.,subsample_freq=0,class_weight=None)
        for (d,leaves),m,lr,n,l in itertools.product([(2,3),(3,5),(3,7)] if hr else [(3,7),(4,15),(5,15),(5,31)],
            [10,20,30] if hr else [10,20,40],[.03,.05,.1],[200,400,600],[3,10,30] if hr else [1,5,10])]
    if family=='CatBoost':return [dict(depth=d,learning_rate=lr,iterations=n,l2_leaf_reg=l,random_strength=1,
        loss_function='Logloss',grow_policy='SymmetricTree',task_type='CPU')
        for d,lr,n,l in itertools.product([2,3,4] if hr else [3,4,5],[.03,.05,.1],[200,400,600],[3,10,30])]
    raise IntegrityError('Unapproved family: '+family)
def budget(domain,family):return {'LR':4 if domain=='HR' else 5,'RF':27,'XGBoost':50,'LightGBM':50,'CatBoost':40}[family]
def tie_key(family,p,cid):
    if family=='LR':return (p['C'],cid)
    if family=='RF':return (p['max_depth'],-p['min_samples_leaf'],['sqrt',.5,1.].index(p['max_features']),cid)
    if family=='XGBoost':return (p['max_depth'],-p['min_child_weight'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    if family=='LightGBM':return (p['max_depth'],p['num_leaves'],-p['min_child_samples'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    return (p['depth'],-p['l2_leaf_reg'],p['iterations'],p['learning_rate'],cid)
def catalog(domain,family,seed):
    valid=space(domain,family)
    selected=valid if family in ['LR','RF'] else random.Random(int(seed)).sample(valid,budget(domain,family))
    return [dict(Candidate_ID=f'{domain}_{family}_S{seed}_C{i:03d}',Candidate_Order=i,Parameters_JSON=json.dumps(p,sort_keys=True,separators=(',',':')))
        for i,p in enumerate(selected,1)]

class PrimaryRun:
    def __init__(self,config,source_path,source_sha):
        self.config=dict(config);self.root=Path(config['PROJECT_DIR']).resolve()
        self.source_path=Path(source_path).resolve();self.source_sha=source_sha
        require(file_sha(self.source_path)==source_sha,'Executed source mismatch.')
        self.sources={str(self.source_path):source_sha};self.checks=[];self.data={};self.contexts={};self.experiments=[]
        self.profiles=[];self.preflight_done=False;self.clar02_confirmed=False;self.environment=software()
        self.logs={'runtime':[],'warnings':[],'audit':[]};self.active={}
        resume=config.get('RESUME_RUN_DIR')
        prepared=config.get('PREPARED_RUN_DIR')
        self.run=self.path(resume or prepared) if (resume or prepared) else self.root/'08_primary_experiments'/('PHASE9_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8])
        require(self.run.parent==(self.root/'08_primary_experiments').resolve(),'Run folder is not directly under 08_primary_experiments.')
        if not resume and not prepared:self.run.mkdir(parents=True,exist_ok=False)
        else:require(self.run.is_dir(),'Explicit resume folder does not exist.')
        snapshot=self.run/'Step4_Phase9_Executed_Source.py'
        self.new(snapshot,self.source_path.read_bytes())
        self.source_path=snapshot;self.sources[str(snapshot)]=source_sha
        self.prepared=self.run/'Source_Identity_Before_Execution.json'
        record=dict(Status='SOURCE_SAVED_BEFORE_READINESS_AND_FITTING',Source_Path=str(snapshot),SHA256=source_sha,
            Execution_Method='HASHED_FILE_EXECUTED',Configuration={k:v for k,v in config.items() if k not in ['RESUME_RUN_DIR','PREPARED_RUN_DIR','ENABLE_FITTING','RETRY_FAILED_UNITS']},Software=self.environment)
        self.new(self.prepared,jb(record));self.sources[str(self.prepared)]=file_sha(self.prepared)
    def path(self,value):
        if value is None or value=='':raise Pending('An exact source path must be configured; no latest-folder search is permitted.')
        p=Path(value);p=p if p.is_absolute() else self.root/p;p=p.resolve()
        require(p.is_relative_to(self.root),'Path outside the explicit project: '+str(p));return p
    def new(self,path,data):
        path=Path(path).resolve();require(path.is_relative_to(self.run),'Write outside the new Phase 9 run folder.')
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():require(path.read_bytes()==data,'Existing immutable artifact differs: '+str(path));return
        with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    def checked(self,value,expected=None):
        path=self.path(value)
        if not path.is_file():raise Pending('Missing exact file: '+str(path))
        h=file_sha(path)
        if expected is not None:require(h==expected,'SHA256 mismatch: '+str(path))
        if str(path) in self.sources:require(h==self.sources[str(path)],'Source changed during this run: '+str(path))
        self.sources[str(path)]=h;return path
    def recheck(self):
        for path,h in self.sources.items():require(Path(path).is_file() and file_sha(path)==h,'Recorded source changed: '+path)
        require(software()==self.environment,'Software environment changed during execution/resume.')
    def check(self,key,fn,critical=True,requires=()):
        try:
            missing=[name for name in requires if not any(r['Check_ID']==name and r['Status']=='PASS' for r in self.checks)]
            if missing:raise Pending('Resolve earlier prerequisite checks before this check: '+', '.join(missing))
            details=fn();status='PASS'
        except Pending as error:status='PENDING';details=str(error)
        except Exception as error:status='FAIL';details=str(error)
        self.checks.append(dict(Check_ID=key,Status=status,Critical=critical,Details=str(details)))
        print(key,status,str(details)[:260]);return status=='PASS'
    def authorities(self):
        p4p=self.checked(self.config['PHASE4_RECEIPT_PATH']);self.p4=json.loads(p4p.read_text())
        p5p=self.checked(self.config['PHASE5_RECEIPT_PATH']);self.p5=json.loads(p5p.read_text())
        require(self.p4['Status']=='Frozen before comparative model results' and self.p5['Status']=='FROZEN_VALIDATED_FOLDS','Freeze receipt status conflict.')
        require(self.p4['Frozen_Plan_SHA256']==self.p5['Frozen_Plan_SHA256']==PLAN_SHA,'Frozen plan identities conflict.')
        self.plan=self.checked(self.config['FROZEN_PLAN_PATH'],PLAN_SHA)
        require(self.path(self.p4['Frozen_Plan_Path'])==self.plan,'Frozen plan path conflict.')
        require(self.p5['Source_Hashes'].get(str(p4p))==file_sha(p4p),'Phase 5 binds a different Phase 4 receipt.')
        require(self.p5['Main_Only'] is True and self.p5['Repetitions']==[1,2,3],'Frozen fold scope conflict.')
        self.frozen={}
        for key in ['inputs','experiments','seeds','search','environment','requirements','changes']:
            entry=self.p4['Artifacts'][key];original=self.path(entry['path'])
            frozen=self.root/'04_environment/Phase4_Audit'/self.p4['Execution_ID']/'Frozen_Artifact_Snapshot'/original.name
            self.frozen[key]=self.checked(frozen,entry['sha256'])
            if key in self.config.get('FROZEN_RECORD_OVERRIDES',{}):
                require(self.path(self.config['FROZEN_RECORD_OVERRIDES'][key])==self.frozen[key],'Explicit frozen record path conflict: '+key)
        self.foldpaths={}
        for name,entry in self.p5['Outputs'].items():
            require(Path(name).name==name,'Invalid fold artifact basename.')
            self.foldpaths[name]=self.checked(entry['path'],entry['sha256'])
        for key,name in [('OUTER_MANIFEST_PATH','Step4_Outer_Fold_Manifest.csv'),('INNER_MANIFEST_PATH','Step4_Inner_Fold_Manifest.csv'),('AUXILIARY_MANIFEST_PATH','Step4_Auxiliary_Fold_Manifest.csv')]:
            require(self.path(self.config[key])==self.foldpaths[name],'Explicit fold path conflict: '+key)
        validation=read_csv(self.foldpaths['Step4_Fold_Validation_Report.csv'])
        require(len(validation)==self.p5['Validation_Count'] and validation.Check_ID.is_unique and validation.Status.eq('PASS').all(),'Frozen fold validation is incomplete.')
        self.fold_evidence=json.loads(self.foldpaths['Step4_Phase5_Execution_Verification.json'].read_text())
        require(self.fold_evidence['Status']=='VALIDATED_BEFORE_FREEZE' and self.fold_evidence['Source_Hashes']==self.p5['Source_Hashes'],'Fold execution/receipt source bindings conflict.')
        self.checked(self.config['CLARIFICATION01_PATH'],CLAR01_SHA)
        return 'Frozen v3, Clarification 01, receipt-bound registers and fold artifacts verified; no model-ready sensitivity CSV read.'
    def phase8(self):
        ep=self.checked(self.config.get('PHASE8_EVIDENCE_PATH'));rp=self.checked(self.config.get('PHASE8_REPORT_PATH'))
        e=json.loads(ep.read_text());require(e['Status']=='VERIFIED' and e['Empirical_Reproducibility_Confirmed'] is True,'Phase 8 is not verified with an independent repeat.')
        output=e['Outputs'][rp.name];require(self.path(output['Path'])==rp and file_sha(rp)==output['SHA256'],'Phase 8 report binding conflicts.')
        report=read_csv(rp);require(report.Check_ID.is_unique and len(report)>0,'Invalid Phase 8 report keys.')
        require(report.loc[report.Severity.eq('CRITICAL'),'Status'].eq('PASS').all(),'Critical Phase 8 check is unresolved.')
        required={'ORIGINAL_SOURCE','REPEAT_SOURCE','REPRO_01','REPRO_02','REPRO_04'}
        require(required<=set(report.Check_ID) and report.loc[report.Check_ID.isin(required),'Status'].eq('PASS').all(),'Required reproducibility checks absent.')
        require(not e['Missing_Or_Failed_Critical_Checks'],'Phase 8 records unresolved checks.')
        for path in [self.config['PHASE4_RECEIPT_PATH'],self.config['PHASE5_RECEIPT_PATH'],self.config['FROZEN_PLAN_PATH']]:
            p=self.path(path);require(e['Observed_Source_Paths_And_Hashes'].get(str(p))==file_sha(p),'Phase 8 authority identity differs: '+str(p))
        for role in ['ORIGINAL','REPEAT']:
            identity=e['Run_Identities'][role];folder=self.path(identity['Run_Directory'])
            meta_path=self.checked(folder/'Step4_IBM_Core_LR_Prototype_Run_Evidence.json',identity['Run_Evidence_SHA256'])
            meta=json.loads(meta_path.read_text());binding=meta['Executed_Source']
            require(identity['Executed_Source_Binding_Validated'] and binding['Recorded_Before_Fitting'] is True,'Phase 8 source binding not established.')
            self.checked(binding['Path'],binding['SHA256'])
            for name,entry in meta['Output_Files'].items():
                require(Path(name).name==name and self.path(entry['path'])==folder/name,'Prototype output path conflict.')
                self.checked(entry['path'],entry['sha256'])
        return 'Final Phase 8 report/evidence and both audited prototype identities rechecked.'
    def clarification02(self):
        path=self.checked(self.config['CLARIFICATION02_PATH'],CONFIRMED_CLAR02_SHA)
        record=self.checked(self.config['CLARIFICATION02_CONFIRMATION_PATH'],CONFIRMATION_RECORD_SHA)
        e=json.loads(record.read_text())
        require(e['Status']=='Confirmed' and e['Confirmation_Date']=='2026-10-25' and e['Clarification_SHA256']==file_sha(path),'Clarification 02 confirmation conflicts.')
        require(e['Rule_Set_SHA256']==sha(jb(PROFILES)),'Confirmed feature-role specification differs.')
        self.clar02_confirmed=True
        return 'Clarification 02 confirmed 25 October 2026 as reported by user; no unspecified supervisor attribution.'
    def inputs_and_registers(self):
        manifest=read_csv(self.frozen['inputs']);registry=read_csv(self.frozen['experiments']);search=read_csv(self.frozen['search'])
        require(manifest.Input_ID.is_unique and registry.Experiment_ID.is_unique and search.Search_ID.is_unique,'Duplicate frozen register keys.')
        intended=set()
        for cohort,domain,target in [('IBM','IBM','IBM'),('HR_Primary','HR','Primary')]:
            for configuration in ['Core','Extended']:
                input_id=cohort+'_'+configuration;rows=manifest[manifest.Input_ID.eq(input_id)]
                require(len(rows)==1,'Missing unique input manifest entry: '+input_id);row=rows.iloc[0]
                require(row.Dataset==domain and row.Target_Version==target and row.Feature_Configuration==configuration and row.Verification_Status=='VERIFIED','Input scope/status conflict.')
                path=self.checked(self.config['INPUT_PATHS'][input_id],row.SHA256)
                require(path==self.path(row.Relative_Path) and path.name in PRIMARY_FILES,'Explicit input path conflicts with unique manifest entry.')
                require(self.p5['Source_Hashes'].get(str(path))==row.SHA256,'Frozen fold/input binding conflict.')
                frame=read_csv(path);features=json.loads(row.Predictor_List);profile=PROFILES[input_id]
                expected_n=1470 if domain=='IBM' else 279;expected_p=237 if domain=='IBM' else 72
                require(len(frame)==integer(row.Rows)==expected_n and len(frame.columns)==integer(row.Columns),'Input dimensions conflict.')
                require(len(features)=={'IBM_Core':12,'IBM_Extended':30,'HR_Primary_Core':6,'HR_Primary_Extended':11}[input_id],'Predictor count conflict.')
                require(features==[c for c in frame if c not in ['Row_ID','Attrition']] and set(features)==set(profile['Numeric']+profile['Categorical']), 'Frozen predictor list/confirmed role partition conflict.')
                require(len(features)==len(set(features)) and frame.Row_ID.is_unique and frame.Row_ID.ne('').all(),'Invalid feature/employee identifiers.')
                require(set(frame.Attrition)=={'0','1'} and frame.Attrition.eq('1').sum()==expected_p,'Unexpected target coding/count.')
                y=frame.set_index('Row_ID').Attrition.astype(int)
                self.data[input_id]=dict(frame=frame.set_index('Row_ID'),y=y,features=features,profile=profile,input_hash=row.SHA256,cohort=cohort,domain=domain,target=target,configuration=configuration)
                for family,name in FAMILIES.items():
                    selected=registry[(registry.Dataset==domain)&(registry.Target_Version==target)&(registry.Feature_Configuration==configuration)&(registry.Model_Family==name)&(registry.Analysis_Role=='PRIMARY')]
                    require(len(selected)==1,'Primary experiment registration missing/duplicated: '+input_id+' '+family);r=selected.iloc[0]
                    require(r.Weighting_Branch=='UNWEIGHTED' and r.Fairness_Branch=='AWARE_WHERE_APPROVED'
                        and r.Calibration_Stream=='SIGMOID_PRIMARY; RAW_RETAINED' and integer(r.Planned_Outer_Rounds)==15,'Primary branch/round registration conflict.')
                    feature_hash=sha(json.dumps(features,ensure_ascii=False,separators=(',',':')).encode())
                    require(r.Predictor_List_Hash==feature_hash,'Registered predictor hash differs: '+r.Experiment_ID)
                    self.experiments.append(dict(Experiment_ID=r.Experiment_ID,Input_ID=input_id,Family=family,Model=name,
                        Dataset=domain,Target_Version=target,Configuration=configuration,Analysis_Role=r.Analysis_Role,
                        Weighting_Branch=r.Weighting_Branch,Fairness_Branch=r.Fairness_Branch,Calibration_Branch=r.Calibration_Stream,
                        Matched_Group_ID=r.Matched_Group_ID,Registered_Status=r.Execution_Status))
                    intended.add(r.Experiment_ID)
                    for parameter,values in EXPECTED_SEARCH_ROWS[family][domain].items():
                        sr=search[search.Search_ID.eq(f'{domain}_{family}_UNWEIGHTED_{parameter}')]
                        require(len(sr)==1,'Missing frozen search parameter: '+parameter);s=sr.iloc[0]
                        require(s.Candidate_Values==values and s.Confirmation_Status=='CONFIRMED' and integer(s.Budget)==budget(domain,family)
                            and s.Weighting_Branch=='UNWEIGHTED' and s.Dataset_Domain==domain,'Frozen search space/budget conflict: '+s.Search_ID)
                        require(s.Tie_Rule==EXPECTED_TIES[family] and 'four valid inner scores' in s.Convergence_Rule,'Frozen tie/convergence rule conflict.')
                        require(s.Search_Method==('EXHAUSTIVE' if family in ['LR','RF'] else 'SAMPLE_VALID_CONFIGURATIONS_WITHOUT_REPLACEMENT'),'Frozen candidate search method conflict.')
        selected=registry[registry.Analysis_Role.eq('PRIMARY')]
        require(len(selected)==20 and set(selected.Experiment_ID)==intended,'Expected exactly the 20 frozen primary experiments.')
        for cohort in ['IBM','HR_Primary']:
            core=self.data[cohort+'_Core'];ext=self.data[cohort+'_Extended']
            require(set(core['y'].index)==set(ext['y'].index) and core['y'].equals(ext['y'].reindex(core['y'].index)),'Core/Extended employee/target alignment conflict.')
        require(len(self.experiments)==20,'Exactly 20 experiments required.')
        return 'Four verified inputs only; 20 frozen registered primary experiments; exact predictor lists and complete search rows checked.'
    def read_cohort_manifest(self,path):
        parts=[]
        for chunk in pd.read_csv(path,dtype=str,keep_default_na=False,chunksize=100000):
            selected=chunk[(chunk.Dataset.eq('IBM')&chunk.Target_Version.eq('IBM'))|(chunk.Dataset.eq('HR')&chunk.Target_Version.eq('Primary'))]
            if len(selected):parts.append(selected)
        return pd.concat(parts,ignore_index=True)
    def cv(self,table,parent,context_key,seed_key,seed,names,y):
        require(set(table[context_key])==set(names) and not table.duplicated([context_key,'Row_ID']).any(),'Nested frozen contexts/key conflict.')
        index={x:i for i,x in enumerate(parent)};splits=[];seen=[]
        for name in names:
            f=table[table[context_key].eq(name)]
            require(set(f.Row_ID)==set(parent) and f[seed_key].map(integer).eq(seed).all() and set(f.Assignment_Role)=={'TRAIN','VALIDATION'},'Nested partition/seed conflict: '+name)
            train=f.loc[f.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist();valid=f.loc[f.Assignment_Role.eq('VALIDATION'),'Row_ID'].tolist()
            require(not set(train)&set(valid) and set(y.loc[train])==set(y.loc[valid])=={0,1},'Nested overlap or missing class.')
            splits.append((np.array([index[x] for x in train]),np.array([index[x] for x in valid])));seen+=valid
        require(len(seen)==len(parent) and set(seen)==set(parent),'Nested held-out coverage differs.')
        return splits
    def folds(self):
        outer=self.read_cohort_manifest(self.config['OUTER_MANIFEST_PATH']);inner=self.read_cohort_manifest(self.config['INNER_MANIFEST_PATH']);aux=self.read_cohort_manifest(self.config['AUXILIARY_MANIFEST_PATH'])
        seedtable=read_csv(self.frozen['seeds']);require(seedtable.seed_id.is_unique,'Duplicate seed register IDs.');seedtable=seedtable.set_index('seed_id')
        for cohort in ['IBM','HR_Primary']:
            data=self.data[cohort+'_Core'];y=data['y'];cohort_tables=[]
            for table in [outer,inner,aux]:
                t=table[table.Dataset.eq(data['domain'])&table.Target_Version.eq(data['target'])].copy()
                require(t.Input_Hash.eq(data['input_hash']).all(),'Frozen cohort input hash conflict.')
                for c in ['Repetition','Outer_Fold']:t[c]=t[c].map(integer)
                require(set(zip(t.Repetition,t.Outer_Fold))=={(r,f) for r in [1,2,3] for f in range(1,6)},'Main frozen context scope conflict.')
                cohort_tables.append(t)
            o,inn,a=cohort_tables
            require(len(o)==len(y)*15 and not o.duplicated(['Split_ID','Row_ID']).any(),'Invalid frozen outer membership count.')
            coverage=o[o.Assignment_Role.eq('TEST')].groupby(['Repetition','Row_ID']).size()
            require(len(coverage)==3*len(y) and coverage.eq(1).all(),'Outer held-out employee coverage differs.')
            contexts=[]
            for r in [1,2,3]:
                for f in range(1,6):
                    parent=f'{cohort}__MAIN_r{r}__OUTER_f{f}';s=5*(r-1)+f-1;seeds={}
                    expected={'INNER_CV':1000+s,'CANDIDATE_SAMPLING':2000+s,'ESTIMATOR':3000+s,'THRESHOLD_FOLDS':4000+s,'FINAL_CALIBRATION':7000+s}
                    expected.update({f'THRESHOLD_FIT_CALIBRATION_{k}':6000+10*s+k for k in range(4)})
                    expected['OUTER_SPLIT']=OUTER_SEEDS[r]
                    for component,value in expected.items():
                        key=f'{cohort}_r{r}_outer' if component=='OUTER_SPLIT' else f'{cohort}_r{r}_f{f}_{component}'
                        require(key in seedtable.index,'Registered seed missing: '+key);sr=seedtable.loc[key]
                        require(integer(sr.seed)==value and sr.cohort_group==cohort and sr.analysis_phase=='MAIN','Seed value/context conflict: '+key)
                        seeds[component]=dict(id=key,value=value)
                    part=o[o.Repetition.eq(r)&o.Outer_Fold.eq(f)]
                    require(set(part.Split_ID)=={parent} and part.Outer_Seed.map(integer).eq(OUTER_SEEDS[r]).all() and set(part.Assignment_Role)=={'TRAIN','TEST'},'Outer frozen split conflict.')
                    train=part.loc[part.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist();test=part.loc[part.Assignment_Role.eq('TEST'),'Row_ID'].tolist()
                    require(not set(train)&set(test) and set(train)|set(test)==set(y.index),'Outer train/test overlap or population conflict.')
                    require(set(y.loc[train])==set(y.loc[test])=={0,1},'Frozen outer split lacks a target class.')
                    require(train==[i for i in y.index if i in set(train)] and test==[i for i in y.index if i in set(test)],'Frozen employee order differs from Core order.')
                    it=inn[inn.Repetition.eq(r)&inn.Outer_Fold.eq(f)];at=a[a.Repetition.eq(r)&a.Outer_Fold.eq(f)]
                    require(it.Parent_Split_ID.eq(parent).all() and set(it.Row_ID).isdisjoint(test) and set(at.Row_ID).isdisjoint(test),'Outer-test leakage or wrong inner parent.')
                    icv=self.cv(it,train,'inner_split_id','Inner_CV_Seed',seeds['INNER_CV']['value'],[parent+f'__INNER_f{k}' for k in range(1,5)],y)
                    th=at[at.Context_Type.eq('THRESHOLD')];require(th.parent_training_id.eq(parent).all(),'Wrong threshold parent.')
                    tcv=self.cv(th,train,'context_id','seed',seeds['THRESHOLD_FOLDS']['value'],[parent+f'__THRESHOLD_f{k}' for k in range(1,5)],y)
                    ccvs=[]
                    for k,(tr,va) in enumerate(tcv):
                        name=parent+f'__THRESHOLD_f{k+1}';cal=at[at.Context_Type.eq('THRESHOLD_FIT_CALIBRATION')&at.parent_training_id.eq(name)]
                        ccvs.append(self.cv(cal,np.asarray(train)[tr].tolist(),'context_id','seed',seeds[f'THRESHOLD_FIT_CALIBRATION_{k}']['value'],[name+f'__THRESHOLD_FIT_CALIBRATION_f{j}' for j in range(1,4)],y))
                    final=at[at.Context_Type.eq('FINAL_CALIBRATION')];require(final.parent_training_id.eq(parent).all(),'Wrong final calibration parent.')
                    fcv=self.cv(final,train,'context_id','seed',seeds['FINAL_CALIBRATION']['value'],[parent+f'__FINAL_CALIBRATION_f{k}' for k in range(1,4)],y)
                    contexts.append(dict(r=r,f=f,split=parent,train=train,test=test,inner=icv,threshold=tcv,threshold_cal=ccvs,final_cal=fcv,seeds=seeds))
            self.contexts[cohort]=contexts
        return '30 cohort outer contexts and their complete frozen inner/threshold/calibration memberships validated; no folds regenerated.'
    def baselines(self):
        for cohort in ['IBM','HR_Primary']:
            ep=self.checked(self.config['BASELINE_EVIDENCE_PATHS'].get(cohort));e=json.loads(ep.read_text())
            if cohort=='IBM':
                require(e['Status']=='VALIDATED_IBM_CORE_REFERENCE_BASELINES','IBM baseline status conflict.')
                for name,digest in e['Output_SHA256'].items():self.checked(e['Output_Paths'][name],digest)
                predpath=self.path(e['Output_Paths']['Step4_Baseline_Predictions.csv'])
            else:
                require(e['Status']=='VALIDATED_HR_PRIMARY_REFERENCE_BASELINES' and e['Core_Extended_Applicability']['Verified'] is True,'HR baseline applicability/status unresolved.')
                for entry in e['Output_Files'].values():self.checked(entry['path'],entry['sha256'])
                predpath=ep.parent/'Step4_HR_Primary_Baseline_Predictions.csv'
            require(e['Phase4_Receipt_SHA256']==file_sha(self.path(self.config['PHASE4_RECEIPT_PATH'])) and e['Phase5_Receipt_SHA256']==file_sha(self.path(self.config['PHASE5_RECEIPT_PATH'])),'Baseline/fold authority mismatch.')
            predictions=pd.read_csv(predpath,float_precision='round_trip');core=self.data[cohort+'_Core'];y=core['y']
            require(len(predictions)==len(y)*9 and not predictions.duplicated(['Baseline_Type','Repetition','Row_ID']).any(),'Baseline coverage/keys differ.')
            for context in self.contexts[cohort]:
                p=float(y.loc[context['train']].mean());seed=8000+5*(context['r']-1)+context['f']-1
                for baseline in ['Majority_Class','Stratified_Random','Training_Prevalence_Probability']:
                    group=predictions[predictions.Repetition.eq(context['r'])&predictions.Outer_Fold.eq(context['f'])&predictions.Baseline_Type.eq(baseline)]
                    require(group.Row_ID.tolist()==context['test'] and np.array_equal(group.Observed_Target.to_numpy(int),y.loc[group.Row_ID].to_numpy()),'Baseline frozen test alignment differs.')
                    require(np.allclose(group.Training_Prevalence,p,atol=1e-15,rtol=0),'Baseline training prior differs.')
                    if baseline=='Training_Prevalence_Probability':require(group.Predicted_Class.isna().all() and np.allclose(group.Predicted_Probability,p,atol=1e-15,rtol=0),'Prevalence baseline stream conflict.')
                    else:
                        classes=[int(p>.5)]*len(group) if baseline=='Majority_Class' else random.Random(seed).choices([0,1],weights=[1-p,p],k=len(group))
                        require(group.Predicted_Probability.isna().all() and np.array_equal(group.Predicted_Class.to_numpy(int),classes),'Hard-label baseline stream or seed/order conflict.')
            self.new(self.run/(cohort+'_Baseline_Applicability.json'),jb(dict(Verified=True,Configurations=['Core','Extended'],Evidence_Path=str(ep),Evidence_SHA256=file_sha(ep),Basis='Matched Row_ID, targets, shared frozen cohort folds and baseline seed/order checks; existing prediction rows reused without duplication.')))
        return 'Existing IBM/HR baseline outputs verified and applicable to matched Core/Extended; neither baseline run regenerated.'
    def preprocessing_panel(self):
        self.profiles=[]
        for cohort in ['IBM','HR_Primary']:
            for configuration in ['Core','Extended']:
                key=cohort+'_'+configuration
                for family in FAMILIES:
                    self.profiles.append(dict(Configuration=key,Model=FAMILIES[family],Numerical=', '.join(PROFILES[key]['Numeric']),
                        Ordinal_Numerical=', '.join(PROFILES[key]['Ordinal']),Categorical=', '.join(PROFILES[key]['Categorical']),
                        Imputation='training-only numeric median; categorical __MISSING__',Scaling='training-only mean/std' if family=='LR' else 'none',
                        Encoding='native categorical indices; unseen labels retained' if family=='CatBoost' else 'OneHotEncoder(handle_unknown=ignore)',
                        Existing_Approved_Rules='Frozen v3 Sections 10.5 and 11: fit scope, scaling and encoding; Clarification 01 for IBM Core LR',
                        Confirmed_Additions='Clarification 02: exact feature roles, ordinal treatment, imputation method and literal token',
                        Confirmation_Status='CONFIRMED' if self.clar02_confirmed else 'PENDING_CONFIRMED_DOCUMENT_HASH_CHECK'))
        return pd.DataFrame(self.profiles)
    def readiness(self):
        self.checks=[];self.check('AUTHORITIES',self.authorities)
        self.check('PHASE8',self.phase8,requires=('AUTHORITIES',));self.check('CLARIFICATION02',self.clarification02)
        self.experiments=[];self.check('INPUTS_AND_REGISTERS',self.inputs_and_registers,requires=('AUTHORITIES',))
        self.check('FROZEN_FOLDS',self.folds,requires=('INPUTS_AND_REGISTERS',));self.check('EXISTING_BASELINES',self.baselines,requires=('FROZEN_FOLDS',))
        self.check('ENVIRONMENT_RECORDS',self.environment_records,requires=('AUTHORITIES',))
        self.check('CALIBRATION_AND_MODEL_API',self.api_check,requires=('INPUTS_AND_REGISTERS',))
        missing=[p for p,v in self.environment.items() if v=='MISSING']
        self.check('REQUIRED_SOFTWARE',lambda: (_ for _ in ()).throw(Pending('Missing packages: '+', '.join(missing))) if missing else 'Installed package versions recorded. No installation or upgrade performed.')
        self.preprocessing_panel();self.preflight_done=True
        self.ready=bool(len(self.experiments)==20 and all(r['Status']=='PASS' for r in self.checks if r['Critical']))
        self.new(self.run/('Readiness_'+uuid.uuid4().hex+'.json'),jb(dict(Ready=self.ready,Checks=self.checks,Profiles=self.profiles,Software=self.environment)))
        return pd.DataFrame(self.checks)

    def environment_records(self):
        table=read_csv(self.frozen['environment'])
        require({'Package_Name','Package_Version','Verification_Status'}<=set(table.columns),'Frozen environment schema is incomplete.')
        comparison=[]
        for package in ['numpy','pandas','scikit-learn','xgboost','lightgbm','catboost','joblib']:
            rows=table[table.Package_Name.str.casefold().eq(package)]
            require(len(rows)>0 and rows.Package_Version.ne('').all() and rows.Package_Version.nunique()==1,'Missing/conflicting frozen package record: '+package)
            comparison.append(dict(Package=package,Frozen_Version=rows.Package_Version.iloc[0],Actual_Version=self.environment[package],Same_Version=rows.Package_Version.iloc[0]==self.environment[package]))
        self.environment_comparison=comparison
        self.new(self.run/'Environment_Comparison.json',jb(comparison))
        return 'Frozen environment and requirements hashes verified; actual versions recorded separately. Resume requires identical actual versions; no automatic upgrades.'

    def api_check(self):
        missing=[p for p,v in self.environment.items() if v=='MISSING']
        if missing:raise Pending('API checks need the existing Colab model packages: '+', '.join(missing))
        if len(self.experiments)!=20:raise Pending('Resolve experiment/input readiness before model API checks.')
        from sklearn.base import clone,is_classifier
        from sklearn.calibration import CalibratedClassifierCV
        require('estimator' in inspect.signature(CalibratedClassifierCV).parameters and 'ensemble' in inspect.signature(CalibratedClassifierCV).parameters,'Calibration API lacks required estimator/ensemble arguments.')
        self.expected_fits=[]
        for family in FAMILIES:
            experiment=next(e for e in self.experiments if e['Family']==family)
            data=self.data[experiment['Input_ID']];ids=data['y'].index.tolist()
            pipeline=self.pipeline(experiment,space(data['domain'],family)[0],ids,[],family+'/API_CONSTRUCTION_ONLY',3000)
            clone(pipeline);require(is_classifier(pipeline),'Installed estimator/Pipeline tags are incompatible with classifier calibration: '+family)
        self.expected_fits=[]
        return 'All five classifier pipelines construct and clone with the installed APIs; explicit three-fold sigmoid ensemble=False interface available. No estimator fitted.'

    def execution_gate(self):
        require(self.preflight_done,'Run readiness checks before requesting fitting.')
        if not self.config.get('ENABLE_FITTING',False):return False,'FITTING_DISABLED_BY_USER_SETTING'
        if not self.clar02_confirmed:return False,'CONFIRMED_CLARIFICATION02_NOT_VERIFIED'
        if not self.ready:return False,'READINESS_CHECKS_NOT_ALL_PASS'
        self.recheck();return True,'READY_FOR_EXPLICIT_TRAINING'
    def lock_identity(self):
        method=dict(Code_SHA256=self.source_sha,Software=self.environment,Input_And_Authority_Hashes=dict(self.sources),
            Preprocessing=PROFILES,Experiment_IDs=[e['Experiment_ID'] for e in self.experiments],
            Method='Frozen 5x3 outer/4 inner; selected-only 3fold sigmoid ensemble=False; 4fold calibrated training OOF MCC threshold; no early stopping',
            Threads=1,Candidate_Generator='Python random.Random(registered_seed).sample of valid complete Cartesian configurations; saved once and explicitly shared across matched Core/Extended')
        self.identity_sha=sha(jb(method));self.new(self.run/'Fitting_Identity.json',jb(method))
    def prepare_catalogs(self):
        allowed,reason=self.execution_gate()
        if not allowed:print('Candidate catalogs not generated:',reason);return pd.DataFrame(columns=['Catalog_Key','Candidate_ID','Parameters_JSON'])
        self.lock_identity();self.catalogs={};allrows=[]
        for cohort in ['IBM','HR_Primary']:
            domain=self.data[cohort+'_Core']['domain']
            for family in FAMILIES:
                for context in self.contexts[cohort]:
                    seed=context['seeds']['CANDIDATE_SAMPLING']['value'];key=cohort+'_'+family+'_'+context['split']
                    path=self.run/'Candidate_Catalogs'/(key+'.json')
                    if path.exists():
                        entry=json.loads(path.read_text());require(entry['Fitting_Identity_SHA256']==self.identity_sha and entry['Seed']==seed,'Saved catalog identity/seed conflict.')
                        rows=entry['Candidates'];require(sha(jb(rows))==entry['Candidate_List_SHA256'],'Saved candidate catalog changed.')
                    else:
                        rows=catalog(domain,family,seed)
                        entry=dict(Catalog_Key=key,Fitting_Identity_SHA256=self.identity_sha,Seed=seed,Created_Before_Fitting=True,
                            Creation_Date=datetime.now(TZ).isoformat(),Generator='random.Random(seed).sample without replacement; LR/RF exhaustive',
                            Candidate_List_SHA256=sha(jb(rows)),Candidates=rows)
                        self.new(path,jb(entry))
                    require(len(rows)==budget(domain,family) and len({r['Parameters_JSON'] for r in rows})==len(rows),'Candidate count/uniqueness conflict.')
                    require(entry['Created_Before_Fitting'] is True,'Candidate catalog has no pre-fit creation declaration.')
                    valid={json.dumps(p,sort_keys=True,separators=(',',':')) for p in space(domain,family)}
                    require(all(r['Parameters_JSON'] in valid for r in rows),'Saved candidate outside approved space.')
                    require([r['Candidate_Order'] for r in rows]==list(range(1,len(rows)+1)),'Prespecified candidate order changed.')
                    self.catalogs[key]=dict(rows=rows,path=path,sha=file_sha(path),key=key)
                    for row in rows:allrows.append(dict(row,Catalog_Key=key,Cohort=cohort,Model=FAMILIES[family],Repetition=context['r'],Outer_Fold=context['f'],Split_ID=context['split'],Candidate_Sampling_Seed=seed,Candidate_List_SHA256=entry['Candidate_List_SHA256']))
        self.candidate_table=pd.DataFrame(allrows)
        self.new(self.run/'Saved_Candidate_Catalog_Index.csv',cb(self.candidate_table))
        print('All 150 cohort/family/outer candidate catalogs saved before any fitting. Matched Core/Extended reuse the same files.')
        return self.candidate_table
    def _training_classes(self):
        from sklearn.base import BaseEstimator,TransformerMixin
        run=self
        class Guard(TransformerMixin,BaseEstimator):
            def __init__(self,features,allowed_hashes,forbidden,context):
                self.features=features;self.allowed_hashes=allowed_hashes;self.forbidden=forbidden;self.context=context
            def fit(self,X,y=None):
                require(isinstance(X,pd.DataFrame) and X.index.is_unique and tuple(X.columns)==self.features,'Fit feature/index schema conflict.')
                h=id_hash(X.index);require(h in self.allowed_hashes and set(X.index).isdisjoint(self.forbidden),'LEAKAGE: unexpected fitting partition.')
                target=run.data[run.active['Input_ID']]['y']
                require(y is not None and np.array_equal(np.asarray(y,int),target.loc[X.index].to_numpy()),'Fit target alignment conflict.')
                missing=X.columns[X.isna().all()].tolist();require(not missing,'All-missing training predictors need documented resolution: '+str(missing))
                run.logs['audit'].append(dict(Context=self.context,N_Train=len(X),Training_ID_Hash=h,Excluded_ID_Hash=id_hash(self.forbidden),Status='PASS'))
                self.fitted_=True;return self
            def transform(self,X):
                require(getattr(self,'fitted_',False) and tuple(X.columns)==self.features,'Transform schema conflict.');return X
        class NativePrep(TransformerMixin,BaseEstimator):
            def __init__(self,numeric,categorical,features):self.numeric=numeric;self.categorical=categorical;self.features=features
            def fit(self,X,y=None):
                self.medians_=X[list(self.numeric)].median();require(self.medians_.notna().all(),'All-missing numeric training column.');return self
            def transform(self,X):
                out=X.loc[:,list(self.features)].copy()
                out[list(self.numeric)]=out[list(self.numeric)].fillna(self.medians_).astype(float)
                for c in self.categorical:out[c]=out[c].fillna('__MISSING__').astype(str)
                return out
            def get_feature_names_out(self,input_features=None):return np.asarray(self.features,object)
        return Guard,NativePrep
    def pipeline(self,experiment,params,ids,forbidden,context,seed,calibration_cv=None):
        from sklearn.pipeline import Pipeline
        from sklearn.compose import ColumnTransformer
        from sklearn.impute import SimpleImputer
        from sklearn.preprocessing import StandardScaler,OneHotEncoder
        Guard,NativePrep=self._training_classes();data=self.data[experiment['Input_ID']];profile=data['profile'];family=experiment['Family']
        hashes=[id_hash(ids)]
        if calibration_cv is not None:hashes += [id_hash(np.asarray(ids)[tr]) for tr,va in calibration_cv]
        self.expected_fits.extend((context,h) for h in hashes)
        guard=Guard(tuple(data['features']),tuple(hashes),tuple(forbidden),context)
        if family=='CatBoost':
            from catboost import CatBoostClassifier
            class CloneSafeCatBoostClassifier(CatBoostClassifier):
                # sklearn's supported cloning hook avoids CatBoost's copied-list
                # constructor identity mismatch. It returns an unfitted estimator.
                def __sklearn_clone__(self):
                    import copy
                    result=type(self)(**copy.deepcopy(self.get_params(deep=False)))
                    if hasattr(self,'_metadata_request'):
                        result._metadata_request=copy.deepcopy(self._metadata_request)
                    return result
            prep=NativePrep(tuple(profile['Numeric']),tuple(profile['Categorical']),tuple(data['features']))
            estimator=CloneSafeCatBoostClassifier(**params,random_seed=seed,thread_count=1,verbose=False,allow_writing_files=False,
                cat_features=[data['features'].index(c) for c in profile['Categorical']])
        else:
            numeric=[('median',SimpleImputer(strategy='median'))]
            if family=='LR':numeric.append(('scale',StandardScaler()))
            cat=Pipeline([('missing',SimpleImputer(strategy='constant',fill_value='__MISSING__')),
                ('onehot',OneHotEncoder(handle_unknown='ignore',sparse_output=True))])
            prep=ColumnTransformer([('numeric',Pipeline(numeric),profile['Numeric']),('categorical',cat,profile['Categorical'])],remainder='drop',sparse_threshold=1.0)
            if family=='LR':
                from sklearn.linear_model import LogisticRegression
                estimator=LogisticRegression(**params,random_state=seed)
            elif family=='RF':
                from sklearn.ensemble import RandomForestClassifier
                estimator=RandomForestClassifier(**params,random_state=seed,n_jobs=1)
            elif family=='XGBoost':
                from xgboost import XGBClassifier
                estimator=XGBClassifier(**params,random_state=seed,n_jobs=1)
            else:
                from lightgbm import LGBMClassifier
                estimator=LGBMClassifier(**params,random_state=seed,n_jobs=1)
        return Pipeline([('fit_guard',guard),('preprocessor',prep),('estimator',estimator)])
    def fit(self,model,X,y,stage):
        from sklearn.exceptions import ConvergenceWarning
        from threadpoolctl import threadpool_limits
        start=time.perf_counter();error=None
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            try:
                with threadpool_limits(limits=1):model.fit(X,y)
            except Exception as exc:error=exc
        converged=not any(issubclass(w.category,ConvergenceWarning) for w in caught)
        for w in caught:self.logs['warnings'].append(dict(Stage=stage,Category=w.category.__name__,Message=str(w.message),Status='WARNING'))
        self.logs['runtime'].append(dict(Stage=stage,N_Train=len(X),Seconds=time.perf_counter()-start,Status='PASS' if error is None and converged else 'FAIL',Failure='' if error is None else repr(error)))
        if isinstance(error,IntegrityError):raise error
        if error is not None:raise FitFailure('Unexplained fitting error: '+repr(error)) from error
        if not converged:raise FitFailure('NONCONVERGED_INELIGIBLE')
        return model
    def probability(self,model,X,stage):
        require(np.array_equal(model.classes_,[0,1]),'Unexpected probability class orientation.')
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always');p=np.asarray(model.predict_proba(X)[:,1],float)
        for w in caught:self.logs['warnings'].append(dict(Stage=stage,Category=w.category.__name__,Message=str(w.message),Status='WARNING'))
        require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Nonfinite/out-of-range probability.')
        return p
    def calibrated(self,experiment,params,ids,forbidden,stage,seed,cv):
        from sklearn.calibration import CalibratedClassifierCV
        require('estimator' in inspect.signature(CalibratedClassifierCV).parameters and 'ensemble' in inspect.signature(CalibratedClassifierCV).parameters,'Unsupported calibration API.')
        base=self.pipeline(experiment,params,ids,forbidden,stage,seed,calibration_cv=cv)
        return CalibratedClassifierCV(estimator=base,method='sigmoid',cv=cv,ensemble=False,n_jobs=1)
    def X(self,experiment):
        data=self.data[experiment['Input_ID']];X=data['frame'][data['features']].copy();profile=data['profile']
        for c in profile['Numeric']:
            X[c]=pd.to_numeric(X[c].mask(X[c].eq('')),errors='raise')
            require(np.isfinite(X[c].dropna().to_numpy(float)).all(),'Invalid numeric input: '+c)
        for c in profile['Categorical']:
            require(not X[c].eq('__MISSING__').any(),'Missing-token collision: '+c)
            X[c]=X[c].mask(X[c].eq(''),np.nan).astype(object)
        require('Row_ID' not in X and 'Attrition' not in X,'Identifier/target leakage into X.')
        return X
    def metric_rows(self,predictions,pooled=False):
        rows=[]
        def group(frame,scope,rep,fold):
            y=frame.Observed_Target.to_numpy(int)
            for stream,column in [('UNCALIBRATED','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
                p=frame[column].to_numpy(float);ap,auc=ranking_metrics(y,p);q=np.clip(p,1e-6,1-1e-6)
                flags=['CONSTANT_PROBABILITY_SCORE'] if np.unique(p).size==1 else []
                slope,intercept,cal_status=calibration_diagnostic(y,p)
                values=dict(Average_Precision=ap,ROC_AUC=auc,Brier_Score=float(np.mean((p-y)**2)),Log_Loss=float(-np.mean(y*np.log(q)+(1-y)*np.log(1-q))),Calibration_Slope=slope,Calibration_Intercept=intercept)
                if stream=='CALIBRATED':
                    c=frame.Predicted_Class.to_numpy(int);tn=int(((y==0)&(c==0)).sum());fp=int(((y==0)&(c==1)).sum());fn=int(((y==1)&(c==0)).sum());tp=int(((y==1)&(c==1)).sum())
                    den=math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn));rec=tp/(tp+fn);spec=tn/(tn+fp)
                    if den==0:flags.append('CONSTANT_CLASSIFICATION_MCC_0_PER_PLAN')
                    if tp+fp==0:flags.append('ZERO_PREDICTED_POSITIVES_PRECISION_F1_0_PER_PLAN')
                    values.update(TN=tn,FP=fp,FN=fn,TP=tp,Accuracy=(tn+tp)/len(y),Balanced_Accuracy=(rec+spec)/2,MCC=(tp*tn-fp*fn)/den if den else 0.,Recall=rec,Specificity=spec,Precision=tp/(tp+fp) if tp+fp else 0.,F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.)
                for name,value in values.items():rows.append(dict(Experiment_ID=frame.Experiment_ID.iloc[0],Dataset=frame.Dataset.iloc[0],Target_Version=frame.Target_Version.iloc[0],Configuration=frame.Configuration.iloc[0],Model=frame.Model.iloc[0],Summary_Level=scope,Repetition=rep,Outer_Fold=fold,Probability_Stream=stream,Metric=name,Value=value,Status='OK' if value is not None else 'N/A',NA_Reason='' if value is not None else cal_status,N_Test=len(y),N_Positive=int(y.sum()),Evaluation_Prevalence=float(y.mean()),No_Skill_AP_Reference=float(y.mean()),Flags=';'.join(flags),Threshold_Rule='Training-only calibrated OOF MCC; ties higher cutoff within 1e-12' if stream=='CALIBRATED' else 'Probability metrics only'))
        for (rep,fold),part in predictions.groupby(['Repetition','Outer_Fold']):group(part,'OUTER_SPLIT',int(rep),int(fold))
        if pooled:
            for rep,part in predictions.groupby('Repetition'):group(part,'REPETITION_POOLED',int(rep),'')
            fold_rows=pd.DataFrame(rows)
            for (stream,metric),part in fold_rows[fold_rows.Summary_Level.eq('OUTER_SPLIT')].groupby(['Probability_Stream','Metric']):
                for summary in ['MEAN','SD','MEDIAN','WORST']:
                    value=None;reason='Metric unavailable in one or more outer folds.'
                    if part.Status.eq('OK').all() and len(part)==15:
                        a=part.Value.to_numpy(float)
                        if summary=='WORST' and metric in ['TN','FP','FN','TP','Calibration_Slope','Calibration_Intercept']:
                            reason='No single monotonic worst direction is specified for this count or calibration diagnostic.'
                        else:value={'MEAN':lambda:float(a.mean()),'SD':lambda:float(a.std(ddof=1)),'MEDIAN':lambda:float(np.median(a)),
                            'WORST':lambda:float(a.max() if metric in ['Brier_Score','Log_Loss'] else a.min())}[summary]()
                    row={k:'' for k in fold_rows.columns};row.update({k:part.iloc[0][k] for k in ['Experiment_ID','Dataset','Target_Version','Configuration','Model']})
                    row.update(Summary_Level='FOLD_'+summary,Probability_Stream=stream,Metric=metric,Value=value,Status='OK' if value is not None else 'N/A',NA_Reason='' if value is not None else reason)
                    rows.append(row)
        return pd.DataFrame(rows)
    def run_unit(self,experiment,context,attempt,cat):
        from sklearn.metrics import average_precision_score
        from collections import Counter
        self.active=dict(experiment);self.logs={'runtime':[],'warnings':[],'audit':[]};self.expected_fits=[]
        X=self.X(experiment);y=self.data[experiment['Input_ID']]['y'];train=context['train'];test=context['test'];Xt=X.loc[train];yt=y.loc[train]
        seed=context['seeds']['ESTIMATOR']['value'];inner=[];eligible=[]
        for candidate in cat['rows']:
            p=json.loads(candidate['Parameters_JSON']);candidate_rows=[]
            for k,(tr,va) in enumerate(context['inner'],1):
                ids=np.asarray(train)[tr].tolist();valid=np.asarray(train)[va].tolist();stage=f"{candidate['Candidate_ID']}/INNER_{k}"
                value=None;status='PASS';reason=''
                try:
                    model=self.fit(self.pipeline(experiment,p,ids,test+valid,stage,seed),Xt.iloc[tr],yt.iloc[tr],stage)
                    scores=model.decision_function(Xt.iloc[va]) if experiment['Family']=='LR' else self.probability(model,Xt.iloc[va],stage+'/predict')
                    value=float(average_precision_score(yt.iloc[va],scores));require(math.isfinite(value),'Nonfinite inner AP.')
                except FitFailure as error:
                    status='INELIGIBLE';reason=str(error)
                    if reason!='NONCONVERGED_INELIGIBLE':raise
                candidate_rows.append(dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Candidate_ID=candidate['Candidate_ID'],Parameters_JSON=candidate['Parameters_JSON'],Inner_Fold=k,Inner_AP=value,Status=status,Failure_Reason=reason,Score_Source='uncalibrated decision_function' if experiment['Family']=='LR' else 'uncalibrated positive probability'))
            valid=all(r['Status']=='PASS' for r in candidate_rows)
            for row in candidate_rows:row['Candidate_Eligible']=valid
            inner+=candidate_rows
            if valid:eligible.append((float(np.mean([r['Inner_AP'] for r in candidate_rows])),candidate))
            self.new(attempt/'Inner_Candidate_Checkpoints'/(candidate['Candidate_ID']+'.json'),jb(dict(Candidate=candidate,Inner_Rows=candidate_rows,Eligible=valid)))
        require(eligible,'No candidate has all four valid converged inner scores.')
        best=max(score for score,c in eligible);tied=[c for score,c in eligible if abs(score-best)<=1e-12]
        selected=min(tied,key=lambda c:tie_key(experiment['Family'],json.loads(c['Parameters_JSON']),c['Candidate_ID']))
        params=json.loads(selected['Parameters_JSON']);oof=np.full(len(train),np.nan);raw_oof=np.full(len(train),np.nan);coverage=np.zeros(len(train),int)
        for k,(tr,va) in enumerate(context['threshold']):
            ids=np.asarray(train)[tr].tolist();valid=np.asarray(train)[va].tolist();stage='THRESHOLD_'+str(k+1)
            raw=self.fit(self.pipeline(experiment,params,ids,test+valid,stage+'/RAW',seed),Xt.iloc[tr],yt.iloc[tr],stage+'/RAW')
            cal=self.fit(self.calibrated(experiment,params,ids,test+valid,stage+'/CALIBRATED',seed,context['threshold_cal'][k]),Xt.iloc[tr],yt.iloc[tr],stage+'/CALIBRATED')
            raw_oof[va]=self.probability(raw,Xt.iloc[va],stage+'/raw_predict');oof[va]=self.probability(cal,Xt.iloc[va],stage+'/cal_predict');coverage[va]+=1
        require(np.all(coverage==1) and np.isfinite(oof).all() and np.isfinite(raw_oof).all(),'Training-side OOF coverage failure.')
        cutoff,curve=threshold_mcc(yt.to_numpy(),oof)
        final_raw=self.fit(self.pipeline(experiment,params,train,test,'FINAL_RAW',seed),Xt,yt,'FINAL_RAW')
        final_cal=self.fit(self.calibrated(experiment,params,train,test,'FINAL_CALIBRATED',seed,context['final_cal']),Xt,yt,'FINAL_CALIBRATED')
        if experiment['Family']=='CatBoost':
            expected_indices=[self.data[experiment['Input_ID']]['features'].index(c) for c in self.data[experiment['Input_ID']]['profile']['Categorical']]
            require(final_raw.named_steps['estimator'].get_cat_feature_indices()==expected_indices,'Actual CatBoost native categorical indices differ from confirmed specification.')
        if experiment['Family']=='LightGBM':
            trees=final_raw.named_steps['estimator'].booster_.dump_model()['tree_info']
            require(all(t['num_leaves']<=params['num_leaves'] and t['num_leaves']<=2**params['max_depth'] for t in trees),'Realized LightGBM leaves violate approved paired constraints.')
        raw_p=self.probability(final_raw,X.loc[test],'OUTER_RAW');cal_p=self.probability(final_cal,X.loc[test],'OUTER_CALIBRATED')
        require(np.allclose(raw_p,self.probability(final_cal.calibrated_classifiers_[0].estimator,X.loc[test],'OUTER_CALIBRATED_BASE'),atol=1e-10,rtol=1e-8),'Final calibrated base differs from the matched raw pipeline.')
        require(Counter(self.expected_fits)==Counter((r['Context'],r['Training_ID_Hash']) for r in self.logs['audit']),'Guarded base-fit signatures/counts differ; verify calibration API behavior.')
        require(len(self.logs['audit'])==4*budget(experiment['Dataset'],experiment['Family'])+25,'Unexpected total guarded base fits.')
        seedpack=context['seeds'];records=[]
        for i,row_id in enumerate(test):records.append(dict(Row_ID=row_id,Experiment_ID=experiment['Experiment_ID'],Dataset=experiment['Dataset'],Target_Version=experiment['Target_Version'],Configuration=experiment['Configuration'],Model=experiment['Model'],Analysis_Role=experiment['Analysis_Role'],Weighting_Branch=experiment['Weighting_Branch'],Calibration_Branch=experiment['Calibration_Branch'],Fairness_Branch=experiment['Fairness_Branch'],Repetition=context['r'],Outer_Fold=context['f'],Split_ID=context['split'],Observed_Target=int(y.loc[row_id]),Uncalibrated_Probability=float(raw_p[i]),Calibrated_Probability=float(cal_p[i]),Selected_Threshold=cutoff,Predicted_Class=int(cal_p[i]>=cutoff),Selected_Hyperparameters=selected['Parameters_JSON'],Candidate_ID=selected['Candidate_ID'],Outer_Seed=OUTER_SEEDS[context['r']],Inner_Seed_ID=seedpack['INNER_CV']['id'],Candidate_Sampling_Seed=seedpack['CANDIDATE_SAMPLING']['value'],Estimator_Seed=seed,Calibration_Seed=seedpack['FINAL_CALIBRATION']['value'],Threshold_Fold_Seed=seedpack['THRESHOLD_FOLDS']['value']))
        predictions=pd.DataFrame(records,columns=PRED_COLS)
        calibration=pd.DataFrame(dict(Row_ID=train,Observed_Target=yt.to_numpy(),Uncalibrated_OOF_Probability=raw_oof,Calibrated_OOF_Probability=oof,Candidate_ID=selected['Candidate_ID'],Selected_Threshold=cutoff))
        selected_row=dict(selected,Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Repetition=context['r'],Outer_Fold=context['f'],Mean_Inner_AP=next(score for score,c in eligible if c==selected),Eligible_Candidates=len(eligible),Selected_Threshold=cutoff,Encoded_Predictor_Count=len(final_raw.named_steps['preprocessor'].get_feature_names_out()),Effective_Estimator_Parameters_JSON=json.dumps(final_raw.named_steps['estimator'].get_params(),sort_keys=True,default=str))
        for table in [calibration,curve]:table['Experiment_ID']=experiment['Experiment_ID'];table['Split_ID']=context['split'];table['Repetition']=context['r'];table['Outer_Fold']=context['f']
        return dict(predictions=predictions,metrics=self.metric_rows(predictions),inner=pd.DataFrame(inner),selected=pd.DataFrame([selected_row]),calibration=calibration,thresholds=curve,runtime=pd.DataFrame(self.logs['runtime']),warnings=pd.DataFrame(self.logs['warnings'],columns=['Stage','Category','Message','Status']),audit=pd.DataFrame(self.logs['audit']))

    def validate_tables(self,tables,experiment,context,cat):
        p=tables['predictions'];y=self.data[experiment['Input_ID']]['y']
        require(p.columns.tolist()==PRED_COLS and len(p)==len(context['test']) and p.Row_ID.tolist()==context['test'],'Saved outer prediction keys/membership/order differ.')
        require(not p.duplicated(['Experiment_ID','Repetition','Outer_Fold','Row_ID']).any(),'Duplicated prediction keys.')
        for key,value in [('Experiment_ID',experiment['Experiment_ID']),('Split_ID',context['split']),('Model',experiment['Model']),('Analysis_Role','PRIMARY'),('Weighting_Branch','UNWEIGHTED'),('Fairness_Branch',experiment['Fairness_Branch'])]:
            require(p[key].eq(value).all(),'Saved prediction identity differs: '+key)
        require(np.array_equal(p.Observed_Target.to_numpy(int),y.loc[p.Row_ID].to_numpy()),'Saved outer target alignment differs.')
        require(p.Repetition.eq(context['r']).all() and p.Outer_Fold.eq(context['f']).all(),'Saved repetition/fold identity differs.')
        for column,value in [('Outer_Seed',OUTER_SEEDS[context['r']]),('Candidate_Sampling_Seed',context['seeds']['CANDIDATE_SAMPLING']['value']),('Estimator_Seed',context['seeds']['ESTIMATOR']['value']),('Calibration_Seed',context['seeds']['FINAL_CALIBRATION']['value']),('Threshold_Fold_Seed',context['seeds']['THRESHOLD_FOLDS']['value'])]:
            require(p[column].eq(value).all(),'Saved prediction seed conflict: '+column)
        require(p.Inner_Seed_ID.eq(context['seeds']['INNER_CV']['id']).all(),'Saved inner seed ID differs.')
        for column in ['Uncalibrated_Probability','Calibrated_Probability']:
            a=p[column].to_numpy(float);require(np.isfinite(a).all() and ((a>=0)&(a<=1)).all(),'Invalid saved probabilities.')
        require(p.Predicted_Class.isin([0,1]).all() and np.array_equal(p.Predicted_Class.to_numpy(int),(p.Calibrated_Probability.to_numpy(float)>=p.Selected_Threshold.to_numpy(float)).astype(int)),'Saved class/cutoff mismatch.')
        inner=tables['inner'];require(len(inner)==4*len(cat['rows']) and set(inner.Candidate_ID)=={r['Candidate_ID'] for r in cat['rows']},'Inner search incomplete.')
        candidates=[]
        for candidate in cat['rows']:
            group=inner[inner.Candidate_ID.eq(candidate['Candidate_ID'])]
            require(set(group.Inner_Fold)=={1,2,3,4} and group.Parameters_JSON.eq(candidate['Parameters_JSON']).all(),'Candidate parameter/inner-fold identity changed.')
            require(group.Candidate_Eligible.eq(bool(group.Status.eq('PASS').all())).all(),'Saved candidate eligibility contradicts its inner statuses.')
            if group.Status.eq('PASS').all():
                require(group.Inner_AP.notna().all() and np.isfinite(group.Inner_AP.to_numpy(float)).all(),'Invalid eligible inner score.')
                candidates.append((float(group.Inner_AP.mean()),candidate))
        require(candidates,'No eligible saved candidate.')
        best=max(x[0] for x in candidates);expected=min([c for score,c in candidates if abs(score-best)<=1e-12],key=lambda c:tie_key(experiment['Family'],json.loads(c['Parameters_JSON']),c['Candidate_ID']))
        require(len(tables['selected'])==1 and tables['selected'].iloc[0].Candidate_ID==expected['Candidate_ID'] and p.Candidate_ID.eq(expected['Candidate_ID']).all(),'Saved selection violates mean-inner-AP/tie rule.')
        require(p.Selected_Hyperparameters.eq(expected['Parameters_JSON']).all() and tables['selected'].iloc[0].Parameters_JSON==expected['Parameters_JSON'],'Saved selected parameter JSON differs from the selected catalog candidate.')
        require(math.isclose(float(tables['selected'].iloc[0].Mean_Inner_AP),next(score for score,c in candidates if c==expected),abs_tol=1e-12,rel_tol=1e-12),'Saved selected mean AP differs.')
        training=tables['calibration'];require(training.Row_ID.tolist()==context['train'] and np.array_equal(training.Observed_Target.to_numpy(int),y.loc[context['train']].to_numpy()),'Saved training-side OOF coverage differs.')
        cutoff,curve=threshold_mcc(training.Observed_Target.to_numpy(int),training.Calibrated_OOF_Probability.to_numpy(float))
        require(np.allclose(p.Selected_Threshold.to_numpy(float),cutoff,atol=0,rtol=0),'Saved threshold does not reproduce from training-only OOF scores.')
        stored_curve=tables['thresholds'];require(len(stored_curve)==len(curve),'Threshold candidate coverage differs.')
        for c in ['Cutoff','MCC','TN','FP','FN','TP']:require(np.allclose(stored_curve[c].to_numpy(float),curve[c].to_numpy(float),atol=1e-12,rtol=1e-12),'Saved threshold curve differs.')
        recomputed=self.metric_rows(p);saved=tables['metrics']
        keys=['Summary_Level','Probability_Stream','Metric']
        recomputed=recomputed.sort_values(keys).reset_index(drop=True);saved=saved.sort_values(keys).reset_index(drop=True)
        require(recomputed[keys+['Status']].equals(saved[keys+['Status']]),'Saved metric keys/availability differ.')
        require(np.allclose(pd.to_numeric(recomputed.Value).to_numpy(float),pd.to_numeric(saved.Value).to_numpy(float),atol=1e-12,rtol=1e-12,equal_nan=True),'Metrics do not reproduce from saved predictions.')
        require(saved.loc[saved.Status.eq('N/A'),'NA_Reason'].fillna('').ne('').all(),'Missing metric N/A reason.')
        require(len(tables['audit'])==4*budget(experiment['Dataset'],experiment['Family'])+25 and tables['audit'].Status.eq('PASS').all(),'Saved guarded-fit audit incomplete.')
        from collections import Counter
        expected_fits=[];train=np.asarray(context['train'])
        for candidate in cat['rows']:
            for k,(tr,va) in enumerate(context['inner'],1):expected_fits.append((candidate['Candidate_ID']+f'/INNER_{k}',id_hash(train[tr])))
        for k,(tr,va) in enumerate(context['threshold']):
            parent=train[tr];stage='THRESHOLD_'+str(k+1)
            expected_fits.append((stage+'/RAW',id_hash(parent)))
            expected_fits.append((stage+'/CALIBRATED',id_hash(parent)))
            expected_fits.extend((stage+'/CALIBRATED',id_hash(parent[ctr])) for ctr,cva in context['threshold_cal'][k])
        expected_fits += [('FINAL_RAW',id_hash(train)),('FINAL_CALIBRATED',id_hash(train))]
        expected_fits.extend(('FINAL_CALIBRATED',id_hash(train[tr])) for tr,va in context['final_cal'])
        require(Counter(expected_fits)==Counter(zip(tables['audit'].Context,tables['audit'].Training_ID_Hash)),'Saved base-fit membership signatures disagree with frozen nested partitions.')
        return True
    def unit(self,experiment,context):
        key=experiment['Experiment_ID']+'__'+context['split'];return key,self.run/'Units'/key
    def read_complete(self,experiment,context,cat):
        key,folder=self.unit(experiment,context);receipt=folder/'Complete.json'
        if not receipt.is_file():return None
        record=json.loads(receipt.read_text());require(record['Status']=='VALIDATED_COMPLETE' and record['Unit_ID']==key and record['Fitting_Identity_SHA256']==self.identity_sha and record['Catalog_SHA256']==cat['sha'],'Completed unit identity differs.')
        tables={}
        for name,entry in record['Outputs'].items():
            path=Path(entry['Path']).resolve();require(path.is_relative_to(folder.resolve()) and file_sha(path)==entry['SHA256'],'Completed unit artifact changed: '+str(path))
            tables[name]=pd.read_csv(path,float_precision='round_trip')
        for entry in record.get('Auxiliary_Files',[]):
            path=Path(entry['Path']).resolve();require(path.is_relative_to(folder.resolve()) and file_sha(path)==entry['SHA256'],'Unit console or pre-fit receipt changed.')
        self.validate_tables(tables,experiment,context,cat);return tables
    def launch(self):
        allowed,reason=self.execution_gate()
        if not allowed:print('No training launched:',reason);return
        lock=self.run/'.Fitting_Lock'
        try:lock.mkdir()
        except FileExistsError:raise IntegrityError('Fitting lock exists. Check for an active/interrupted notebook before starting another launch: '+str(lock))
        try:return self._launch_locked()
        finally:lock.rmdir()
    def _launch_locked(self):
        allowed,reason=self.execution_gate()
        action=dict(Requested_At=datetime.now(TZ).isoformat(),Enable_Fitting=bool(self.config.get('ENABLE_FITTING')),Gate_Result=reason,Retry_Failed_Units=bool(self.config.get('RETRY_FAILED_UNITS')))
        self.new(self.run/'Actions'/('ACTION_'+uuid.uuid4().hex+'.json'),jb(action))
        if not allowed:print('No training launched:',reason);return
        require(hasattr(self,'catalogs') and len(self.catalogs)==150,'Prepare all candidate catalogs before any training.')
        self.recheck()
        for experiment in self.experiments:
            data=self.data[experiment['Input_ID']];cohort=data['cohort']
            for context in self.contexts[cohort]:
                cat=self.catalogs[cohort+'_'+experiment['Family']+'_'+context['split']]
                require(file_sha(cat['path'])==cat['sha'] and file_sha(self.source_path)==self.source_sha and software()==self.environment,'Code/catalog/environment changed before unit execution.')
                if self.read_complete(experiment,context,cat) is not None:
                    print('REUSED validated',experiment['Experiment_ID'],context['split']);continue
                unit_id,folder=self.unit(experiment,context)
                attempts=folder/'Attempts'
                if attempts.exists() and any(attempts.iterdir()) and not self.config.get('RETRY_FAILED_UNITS',False):
                    print('STOP experiment: existing failed/interrupted attempt needs explicit RETRY_FAILED_UNITS=True:',unit_id);break
                attempt=attempts/('ATTEMPT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);attempt.mkdir(parents=True,exist_ok=False)
                self.new(attempt/'Started_Before_Fitting.json',jb(dict(Unit_ID=unit_id,Recorded_Before_Fitting=True,Fitting_Identity_SHA256=self.identity_sha,Catalog_SHA256=cat['sha'],Catalog_Path=str(cat['path']),Source_SHA256=self.source_sha,Started_At=datetime.now(TZ).isoformat())))
                try:
                    console=attempt/'Execution_Console.log'
                    with console.open('x',encoding='utf-8') as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
                        tables=self.run_unit(experiment,context,attempt,cat)
                    outputs={}
                    for name,table in tables.items():
                        path=attempt/(name+'.csv');self.new(path,cb(table));outputs[name]=dict(Path=str(path),SHA256=file_sha(path))
                    saved={name:pd.read_csv(entry['Path'],float_precision='round_trip') for name,entry in outputs.items()}
                    self.validate_tables(saved,experiment,context,cat)
                    auxiliary=[dict(Path=str(p),SHA256=file_sha(p)) for p in [console,attempt/'Started_Before_Fitting.json']]
                    self.new(folder/'Complete.json',jb(dict(Status='VALIDATED_COMPLETE',Unit_ID=unit_id,Fitting_Identity_SHA256=self.identity_sha,Catalog_SHA256=cat['sha'],Outputs=outputs,Auxiliary_Files=auxiliary,Completed_At=datetime.now(TZ).isoformat())))
                    print('COMPLETE',experiment['Experiment_ID'],context['split'])
                except BaseException as error:
                    for name,columns in [('runtime',['Stage','N_Train','Seconds','Status','Failure']),('warnings',['Stage','Category','Message','Status']),('audit',['Context','N_Train','Training_ID_Hash','Excluded_ID_Hash','Status'])]:
                        path=attempt/('Failure_'+name+'.csv')
                        if not path.exists():self.new(path,cb(pd.DataFrame(self.logs[name],columns=columns)))
                    self.new(attempt/'Failure.json',jb(dict(Status='FAILED_OR_INTERRUPTED',Unit_ID=unit_id,Error=repr(error),Traceback=traceback.format_exc(),No_Completion_Claim=True,Time=datetime.now(TZ).isoformat())))
                    print('FAILED',unit_id,repr(error),'; attempt retained.')
                    if isinstance(error,(IntegrityError,KeyboardInterrupt,SystemExit)):raise
                    break  # unexplained fit failure stops the affected experiment
            self.recheck()
    def aggregate(self):
        """Always writes a fresh report snapshot; never overwrites prior aggregates."""
        statuses=[];unitchecks=[];parts={key:[] for key in ['predictions','metrics','inner','selected','calibration','thresholds','runtime','warnings','audit']}
        experiments=self.experiments if len(self.experiments)==20 else [dict(Experiment_ID=f'{cohort}_{conf}_{family}_PRIMARY',Input_ID=cohort+'_'+conf,Family=family,Model=name,Dataset='IBM' if cohort=='IBM' else 'HR',Target_Version='IBM' if cohort=='IBM' else 'Primary',Configuration=conf) for cohort in ['IBM','HR_Primary'] for conf in ['Core','Extended'] for family,name in FAMILIES.items()]
        count=0;failures=0;total_retried=0;total_attempts=0
        for experiment in experiments:
            n=0;failed=0;retried=0;attempt_count=0;data=self.data.get(experiment['Input_ID']);eparts=[]
            if data and hasattr(self,'identity_sha') and hasattr(self,'catalogs'):
                for context in self.contexts.get(data['cohort'],[]):
                    cat=self.catalogs[data['cohort']+'_'+experiment['Family']+'_'+context['split']]
                    unit_id,folder=self.unit(experiment,context)
                    try:tables=self.read_complete(experiment,context,cat)
                    except Exception as error:
                        tables=None;failed+=1;unitchecks.append(dict(Check_ID=unit_id,Status='FAIL',Critical=True,Details=str(error)))
                    if tables is not None:
                        n+=1;eparts.append(tables['predictions']);unitchecks.append(dict(Check_ID=unit_id,Status='PASS',Critical=True,Details='Immutable completion receipt, identities, predictions, candidates, training OOF threshold and recalculated metrics validated.'))
                        for key,table in tables.items():
                            if key!='metrics':parts[key].append(table.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split']))
                    attempts=folder/'Attempts'
                    if attempts.exists():
                        attempt_dirs=[p for p in sorted(attempts.iterdir()) if p.is_dir()]
                        attempt_count+=len(attempt_dirs);retried+=int(len(attempt_dirs)>1)
                        for attempt in attempt_dirs:
                            failure=attempt/'Failure.json'
                            if failure.is_file():
                                failed+=1;record=json.loads(failure.read_text());parts['warnings'].append(pd.DataFrame([dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Stage='ATTEMPT_FAILURE',Category='FailedOrInterruptedAttempt',Message=record['Error'],Status='FAILED_ATTEMPT_RETAINED',Attempt_Path=str(attempt))]))
                                for log_key in ['runtime','warnings']:
                                    log_path=attempt/('Failure_'+log_key+'.csv')
                                    if log_path.is_file():
                                        log=pd.read_csv(log_path,float_precision='round_trip')
                                        if len(log):parts[log_key].append(log.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Attempt_Status='FAILED_ATTEMPT',Attempt_Path=str(attempt)))
            if eparts:
                allpred=pd.concat(eparts,ignore_index=True)
                if n==15:
                    y=self.data[experiment['Input_ID']]['y']
                    require(len(allpred)==3*len(y) and not allpred.duplicated(['Repetition','Row_ID']).any(),'Completed experiment held-out coverage differs.')
                parts['metrics'].append(self.metric_rows(allpred,pooled=n==15))
            failures+=failed;count+=n;total_retried+=retried;total_attempts+=attempt_count
            status='COMPLETE' if n==15 else 'FAILED_OR_INTERRUPTED' if failed else 'NOT_STARTED' if self.ready else 'BLOCKED_READINESS'
            statuses.append(dict(Experiment_ID=experiment['Experiment_ID'],Dataset=experiment['Dataset'],Configuration=experiment['Configuration'],Model=experiment['Model'],Status=status,Validated_Outer_Evaluations=n,Required_Outer_Evaluations=15,Retained_Failed_Attempts=failed,Retried_Units=retried,Total_Attempts=attempt_count))
        complete=bool(self.ready and count==300 and all(r['Status']=='COMPLETE' for r in statuses) and not any(r['Status']=='FAIL' for r in unitchecks))
        unitchecks.append(dict(Check_ID='SUITE_20_EXPERIMENTS_300_OUTER_EVALUATIONS',Status='PASS' if complete else 'PENDING',Critical=True,Details=f'{count}/300 validated outer evaluations across 20 experiments; no winner selection.'))
        report=self.run/'Reports'/('REPORT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);report.mkdir(parents=True,exist_ok=False)
        schemas={'predictions':PRED_COLS,'metrics':['Experiment_ID','Summary_Level','Repetition','Outer_Fold','Probability_Stream','Metric','Value','Status','NA_Reason'],
            'inner':['Experiment_ID','Split_ID','Candidate_ID','Inner_Fold','Inner_AP','Status','Failure_Reason'],
            'selected':['Experiment_ID','Split_ID','Candidate_ID','Parameters_JSON','Selected_Threshold'],
            'calibration':['Experiment_ID','Split_ID','Row_ID','Observed_Target','Uncalibrated_OOF_Probability','Calibrated_OOF_Probability'],
            'thresholds':['Experiment_ID','Split_ID','Cutoff','MCC','Selected'],'runtime':['Experiment_ID','Split_ID','Stage','Seconds','Status'],
            'warnings':['Experiment_ID','Split_ID','Stage','Category','Message','Status']}
        for key,name in OUTPUTS.items():
            if key=='verification':table=pd.DataFrame(self.checks+unitchecks)
            elif key=='candidates':table=getattr(self,'candidate_table',pd.DataFrame(columns=['Catalog_Key','Candidate_ID','Parameters_JSON','Candidate_Sampling_Seed']))
            else:table=pd.concat(parts[key],ignore_index=True) if parts[key] else pd.DataFrame(columns=schemas[key])
            self.new(report/name,cb(table))
        self.new(report/'Step4_Primary_Experiment_Status.csv',cb(pd.DataFrame(statuses)))
        self.new(report/'Step4_Primary_Preprocessing_Specifications.json',jb(self.profiles))
        status='COMPLETE_VALIDATED_PRIMARY_SUITE' if complete else 'READINESS_ONLY_NO_FITTING' if not self.config.get('ENABLE_FITTING') else 'INCOMPLETE_PRIMARY_SUITE'
        runtime_table=pd.concat(parts['runtime'],ignore_index=True) if parts['runtime'] else pd.DataFrame(columns=['Seconds'])
        warning_table=pd.concat(parts['warnings'],ignore_index=True) if parts['warnings'] else pd.DataFrame(columns=['Category'])
        runtime_summary=dict(Logged_Fitting_Seconds=float(pd.to_numeric(runtime_table.Seconds,errors='raise').sum()),
            Logged_Fit_Operations=len(runtime_table),Warning_And_Failure_Rows=len(warning_table),
            Warning_Categories={str(k):int(v) for k,v in warning_table.Category.value_counts().items()} if len(warning_table) else {},
            Retried_Units=total_retried,Total_Attempts=total_attempts)
        outputhashes={p.name:dict(Path=str(p),SHA256=file_sha(p)) for p in report.iterdir() if p.is_file()}
        self.recheck()
        evidence=dict(Status=status,Code_Version=VERSION,Execution_Date=datetime.now(TZ).isoformat(),Runtime_Origin='ACTUAL_GOOGLE_COLAB' if 'google.colab' in sys.modules and Path('/content').is_dir() else 'OFFLINE_ENGINEERING_TEST_ONLY',
            Run_Directory=str(self.run),Report_Directory=str(report),Executed_Source=dict(Path=str(self.source_path),SHA256=self.source_sha,Recorded_Before_Fitting=True,Execution_Method='HASHED_FILE_EXECUTED'),
            Confirmed_Clarifications=dict(Clarification01=CLAR01_SHA,Clarification02=CONFIRMED_CLAR02_SHA,Confirmation_Record=CONFIRMATION_RECORD_SHA,Clarification02_Verified=self.clar02_confirmed),
            Existing_Approved_Rules='Frozen v3 Sections 7,10,11,12,13 and15; Clarification 01',Confirmed_Additions='Clarification 02 exact numerical/categorical roles, ordinal treatment, median and __MISSING__ across all five primary families',
            Source_Paths_And_Hashes=self.sources,Software=self.environment,Fit_Thread_Limit=1,Readiness_Checks=self.checks,
            Experiments=statuses,Completed_Outer_Evaluations=count,Required_Outer_Evaluations=300,All_Phase9_Validation_Passed=complete,
            Retained_Failed_Attempts=failures,Runtime_And_Warning_Summary=runtime_summary,Environment_Comparison=getattr(self,'environment_comparison',[]),Output_Files=outputhashes,Winner_Selected=False,Shortlist_Created=False,Folds_Regenerated=False,
            Baseline_Runs_Repeated=False,Scope='Four verified IBM/HR Primary internal configurations; five primary families; unweighted fairness-aware primary only',
            Resume_Policy='Only immutable fully validated units with matching source/environment/input/fold/catalog identities are skipped; explicit retries preserve old attempts',
            Model_Fitting_Requested=bool(self.config.get('ENABLE_FITTING')),No_Source_Modifications=True)
        self.new(report/'Step4_Primary_Run_Evidence.json',jb(evidence))
        print('PHASE 9:',status,';',count,'/300 validated outer evaluations. Reports:',report)
        print('Runtime and warnings:',json.dumps(runtime_summary,indent=2))
        self.last_report=report;return pd.DataFrame(statuses)

EPS=1e-6
def diagnostic(y,p,w=None):
    """Joint unpenalized intercept and logit slope, evaluation only.
    Newton algorithm and failure boundaries match the executed Phase 9 definition.
    """
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.ones(len(y)) if w is None else np.asarray(w,float)
    keep=w>0;y=y[keep];p=p[keep];w=w[keep]
    if len(np.unique(y))<2:return np.nan,np.nan,'single observed class'
    q=np.clip(p,EPS,1-EPS);z=np.log(q/(1-q))
    if np.ptp(z)<=1e-12:return np.nan,np.nan,'constant logit score'
    design=np.column_stack([np.ones(len(y)),z]);beta=np.array([0.,1.])
    def loss(b):
        eta=design@b;return np.sum(w*(np.logaddexp(0,eta)-y*eta))
    try:
        for _ in range(100):
            eta=design@beta;fitted=1/(1+np.exp(-np.clip(eta,-700,700)))
            ww=w*fitted*(1-fitted);info=design.T@(ww[:,None]*design)
            if np.linalg.cond(info)>1e12:return np.nan,np.nan,'ill-conditioned diagnostic'
            delta=np.linalg.solve(info,design.T@(w*(y-fitted)));scale=1.
            for _ in range(25):
                proposal=beta+scale*delta
                if loss(proposal)<=loss(beta)+1e-12:break
                scale*=.5
            beta=proposal
            if not np.isfinite(beta).all() or np.max(np.abs(beta))>100:return np.nan,np.nan,'separation or unstable diagnostic'
            if np.max(np.abs(scale*delta))<1e-8:return float(beta[1]),float(beta[0]),'OK'
    except np.linalg.LinAlgError:return np.nan,np.nan,'singular diagnostic'
    return np.nan,np.nan,'diagnostic did not converge'

def weighted_metrics(y,p,weights,classes=None,diagnostics=True):
    """Frequency-weighted empirical metrics equal literal employee resampling.
    AP uses precision at tied-score endpoints weighted by recall increments.
    """
    y=np.asarray(y,int);p=np.asarray(p,float);W=np.atleast_2d(np.asarray(weights,float))
    n=W.sum(axis=1);pos=W@y;neg=n-pos;valid=(pos>0)&(neg>0)
    order=np.argsort(-p,kind='stable');ps=p[order];ys=y[order];wo=W[:,order]
    end=np.r_[np.flatnonzero(np.diff(ps)),len(p)-1]
    tp=np.cumsum(wo*ys,axis=1)[:,end];total=np.cumsum(wo,axis=1)[:,end];fp=total-tp
    increments=np.diff(np.c_[np.zeros(len(W)),tp],axis=1)
    precision=np.divide(tp,total,out=np.zeros_like(tp),where=total!=0)
    ap=np.divide((increments*precision).sum(axis=1),pos,out=np.full(len(W),np.nan),where=valid)
    # AUC integrates empirical ROC at tied-score boundaries; AP is never trapezoidal.
    lasttp=np.c_[np.zeros(len(W)),tp[:,:-1]]
    auc=np.divide(((tp+lasttp)*np.diff(np.c_[np.zeros(len(W)),fp],axis=1)/2).sum(axis=1),pos*neg,out=np.full(len(W),np.nan),where=valid)
    q=np.clip(p,EPS,1-EPS)
    result={'Average_Precision':ap,'ROC_AUC':auc,'Brier_Score':(W@((p-y)**2))/n,'Log_Loss':-(W@(y*np.log(q)+(1-y)*np.log1p(-q)))/n}
    if classes is not None:
        c=np.asarray(classes,int);tn=W@((y==0)&(c==0));fp=W@((y==0)&(c==1));fn=W@((y==1)&(c==0));tp=W@((y==1)&(c==1))
        recall=np.divide(tp,pos,out=np.full(len(W),np.nan),where=valid);spec=np.divide(tn,neg,out=np.full(len(W),np.nan),where=valid)
        den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
        result.update(Accuracy=(tp+tn)/n,Balanced_Accuracy=(recall+spec)/2,Recall=recall,Specificity=spec,
            Precision=np.divide(tp,tp+fp,out=np.zeros(len(W)),where=tp+fp!=0),F1=np.divide(2*tp,2*tp+fp+fn,out=np.zeros(len(W)),where=2*tp+fp+fn!=0),
            MCC=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(W)),where=den!=0),TN=tn,FP=fp,FN=fn,TP=tp)
    reasons=[]
    if diagnostics:
        fits=[diagnostic(y,p,w) for w in W];result['Calibration_Slope']=np.array([x[0] for x in fits]);result['Calibration_Intercept']=np.array([x[1] for x in fits]);reasons=[x[2] for x in fits]
    for a in result.values():a[~valid]=np.nan
    return result,valid,reasons

def bootstrap_diagnostics(y,p,W):
    """Batched two-parameter Newton diagnostics; no predictive-model fitting.
    Equivalent weighted likelihood and convergence/failure boundaries to diagnostic().
    """
    y=np.asarray(y,float);p=np.asarray(p,float);W=np.asarray(W,float);q=np.clip(p,EPS,1-EPS);z=np.log(q/(1-q));B=len(W)
    beta=np.tile([0.,1.],(B,1));active=np.ones(B,bool);done=np.zeros(B,bool);reason=np.full(B,'diagnostic did not converge',object)
    if np.ptp(z)<=1e-12:return np.full(B,np.nan),np.full(B,np.nan),np.full(B,'constant logit score',object)
    for _ in range(100):
        ix=np.flatnonzero(active)
        if not len(ix):break
        b=beta[ix];w=W[ix];eta=b[:,0,None]+b[:,1,None]*z;f=1/(1+np.exp(-np.clip(eta,-700,700)));vv=w*f*(1-f)
        a=vv.sum(1);c=(vv*z).sum(1);dd=(vv*z*z).sum(1);det=a*dd-c*c
        trace=a+dd;disc=np.sqrt(np.maximum((a-dd)**2+4*c*c,0));lo=(trace-disc)/2;hi=(trace+disc)/2
        good=(det>0)&(lo>0)&(hi/np.maximum(lo,1e-300)<=1e12)
        bad=ix[~good];active[bad]=False;reason[bad]='ill-conditioned diagnostic'
        ix=ix[good]
        if not len(ix):continue
        b=b[good];w=w[good];eta=eta[good];f=f[good];a=a[good];c=c[good];dd=dd[good];det=det[good]
        g0=(w*(y-f)).sum(1);g1=(w*(y-f)*z).sum(1)
        delta=np.c_[(dd*g0-c*g1)/det,(a*g1-c*g0)/det];scale=np.ones(len(ix))
        old=(w*(np.logaddexp(0,eta)-y*eta)).sum(1)
        for line in range(25):
            proposal=b+scale[:,None]*delta;neweta=proposal[:,0,None]+proposal[:,1,None]*z
            newloss=(w*(np.logaddexp(0,neweta)-y*neweta)).sum(1)
            ok=newloss<=old+1e-12
            if ok.all() or line==24:break
            scale[~ok]*=.5
        beta[ix]=proposal
        unstable=(~np.isfinite(proposal).all(1))|(np.max(np.abs(proposal),axis=1)>100)
        active[ix[unstable]]=False;reason[ix[unstable]]='separation or unstable diagnostic'
        converged=(np.max(np.abs(scale[:,None]*delta),axis=1)<1e-8)&~unstable
        done[ix[converged]]=True;active[ix[converged]]=False;reason[ix[converged]]='OK'
    beta[~done]=np.nan
    return beta[:,1],beta[:,0],reason

# Phase 12 orchestration. The preceding exact Phase 9 implementation is preserved.
P12_VERSION='Phase12_registered_scope_v1'
P9_SOURCE_SHA='b6994b2322ce62b5c00d2c5a591d270feeb1d9b0fb2f8e034085fdd30ad46013'
P9_EVIDENCE_SHA='6561d5d770876fe97c79ffa5b4c10ae011b13a1fd7cac335f6aaf3fd0d522116'
P10_PRIOR_SHA='0e506a5996a5ad6fca1beb5cc4d78952f5049777dda3676c80ab818b177019b4'
P10_FINALIZER_SHA='392bd138b0ef301cb45537a4970b7c75127ce8bd3aa59fd3e237b7fa29933fa9'
DECISION_SHA='d1d4df0b131f1ecb97624a47e2a2053f886efbf4e93183d17bf681be174ab474'
P11_SOURCE_SHA='f08ee16e702b66996de26319bdb3c9c27e425b7dfb2f74defce680b225f05909'
P11_EVIDENCE_SHA='88f3a623b5b680f6e7508b96e409c41b998625ee4dc3530fcd1b22bf6f119abf'
UPLOADED_REGISTER_HASHES={'experiments':'9645218c5b45cdd3377c1dbe41d1d5c56c2af1a8c3c7b38ee41e658a54cbcb47','seeds':'841347301106fb2cb395a45218109e4eec907e3c4473eb28db949a4a1bc81aef','search':'bcdc66e871cdb1c8b8b7672c5edd82743dc04cac5b3238c4dcf328d783e3a864','changes':'dece10d51688e33231d2b362b062a89e226c32e9dd5c0d034dc496e10595b971'}
P12_NAMES={'12.1':'HR target sensitivity','12.2':'Elastic-Net sensitivity','12.3':'Class-weight sensitivity','12.4':'Raw versus calibrated probabilities','12.5':'Cost-threshold scenarios','12.6':'Feature-block ablation','12.7':'Ordinal versus categorical encoding'}
P12_FILES={'12.1':'Step4_HR_Target_Sensitivity_Results.csv','12.2':'Step4_Elastic_Net_Sensitivity_Results.csv','12.3':'Step4_Robustness_Results.csv','12.4':'Step4_Robustness_Results.csv','12.5':'Step4_Robustness_Results.csv','12.6':'Step4_Feature_Block_Ablation_Results.csv','12.7':'Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv'}
P12_CI_N=2000;P12_BOOTSTRAP_SEED=9000

def cost_threshold(y,p,fn_cost,fp_cost=1):
    require(fn_cost in [1,2,3,5] and fp_cost==1,'Unregistered hypothetical cost ratio.')
    _,curve=threshold_mcc(y,p);curve=curve.copy();objective=fn_cost*curve.FN+fp_cost*curve.FP
    cutoff=float(curve.loc[objective.eq(objective.min()),'Cutoff'].max())
    curve['Training_Total_Cost']=objective;curve['Selected']=curve.Cutoff.eq(cutoff)
    curve['C_FN']=fn_cost;curve['C_FP']=fp_cost;curve['Objective']='MINIMIZE C_FN*FN+C_FP*FP; higher cutoff ties'
    return cutoff,curve

def assessed_metrics(y,p,c=None,fn_cost=None):
    y=np.asarray(y,int);p=np.asarray(p,float);ap,auc=ranking_metrics(y,p);q=np.clip(p,1e-6,1-1e-6)
    slope,intercept,reason=calibration_diagnostic(y,p)
    result=dict(Average_Precision=ap,ROC_AUC=auc,Brier_Score=float(np.mean((p-y)**2)),Log_Loss=float(-np.mean(y*np.log(q)+(1-y)*np.log1p(-q))),Calibration_Slope=slope,Calibration_Intercept=intercept)
    flags=[]
    if len(np.unique(p))==1:flags.append('CONSTANT_PROBABILITY_SCORE')
    if c is not None:
        c=np.asarray(c,int);tn=int(((y==0)&(c==0)).sum());fp=int(((y==0)&(c==1)).sum());fn=int(((y==1)&(c==0)).sum());tp=int(((y==1)&(c==1)).sum());den=math.sqrt(float((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn)))
        rec=tp/(tp+fn);specificity=tn/(tn+fp)
        result.update(TN=tn,FP=fp,FN=fn,TP=tp,Accuracy=(tn+tp)/len(y),Balanced_Accuracy=(rec+specificity)/2,Recall=rec,Specificity=specificity,Precision=tp/(tp+fp) if tp+fp else 0.,F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,MCC=(tp*tn-fp*fn)/den if den else 0.)
        if not den:flags.append('CONSTANT_CLASSIFICATION_MCC_0_PER_PLAN')
        if not tp+fp:flags.append('ZERO_PREDICTED_POSITIVES_PRECISION_F1_0_PER_PLAN')
        if fn_cost is not None:result.update(Hypothetical_Cost=float(fn_cost*fn+fp),Hypothetical_Cost_Per_Employee=float((fn_cost*fn+fp)/len(y)))
    return result,reason,';'.join(flags)

class SensitivityHub(PrimaryRun):
    def __init__(self,config,source_path,source_sha):
        self.config=dict(config);self.root=Path(config['PROJECT_DIR']).resolve();self.run=self.path(config['PREPARED_SESSION_DIR'])
        require(self.run.parent==(self.root/'10_sensitivity_robustness').resolve(),'Shared session must be under 10_sensitivity_robustness.')
        self.source_path=Path(source_path).resolve();self.source_sha=source_sha;require(file_sha(self.source_path)==source_sha,'Phase 12 source differs.')
        self.sources={str(self.source_path):source_sha};self.checks=[];self.data={};self.contexts={};self.experiments=[];self.profiles=[];self.logs={'runtime':[],'warnings':[],'audit':[]};self.active={};self.environment=software();self.clar02_confirmed=False;self.reference_cache={};self.branch_runs={};self.optional_checks={};self.scope_rows={};self.ready=False
    def prior_evidence(self):
        ep=self.checked(self.config['PHASE9_EVIDENCE_PATH'],P9_EVIDENCE_SHA);self.p9=json.loads(ep.read_text(encoding="utf-8"));self.p9_run=self.path(self.config['PHASE9_RUN_DIR'])
        require(self.p9['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE' and self.p9['Completed_Outer_Evaluations']==300 and self.p9['All_Phase9_Validation_Passed'] is True,'Phase 9 incomplete.')
        require(self.path(self.p9['Run_Directory'])==self.p9_run,'Wrong Phase 9 run.')
        self.p9_source=self.checked(self.config['PHASE9_EXECUTED_SOURCE_PATH'],P9_SOURCE_SHA)
        require(self.p9['Executed_Source']['SHA256']==P9_SOURCE_SHA and self.path(self.p9['Executed_Source']['Path'])==self.p9_source and self.source_path.read_bytes().startswith(self.p9_source.read_bytes()),'Exact Phase 9 implementation prefix/binding differs.')
        for p,h in self.p9['Source_Paths_And_Hashes'].items():self.checked(p,h)
        for entry in self.p9['Output_Files'].values():self.checked(entry['Path'],entry['SHA256'])
        preprocessing=self.p9['Output_Files']['Step4_Primary_Preprocessing_Specifications.json']
        require(self.checked(self.config['PHASE9_PREPROCESSING_PATH'],preprocessing['SHA256'])==self.path(preprocessing['Path']),'Configured preprocessing specification is not the verified Phase 9 artifact.')
        self.primary_predictions=pd.read_csv(self.path(self.p9['Output_Files']['Step4_Primary_Experiment_Predictions.csv']['Path']),float_precision='round_trip')
        return 'Completed 300-evaluation primary suite; exact Phase 9 source and report/source identities verified.'
    def frozen_registrations(self):
        require(self.path(self.config['FROZEN_INPUT_MANIFEST_PATH'])==self.frozen['inputs'],'Configured frozen input manifest does not match its receipt-bound artifact.')
        for key,h in UPLOADED_REGISTER_HASHES.items():require(file_sha(self.frozen[key])==h,'Uploaded and receipt-bound frozen register differ: '+key)
        self.registry=read_csv(self.frozen['experiments']);self.search_registry=read_csv(self.frozen['search']);self.seed_registry=read_csv(self.frozen['seeds'])
        require(self.registry.Experiment_ID.is_unique and self.search_registry.Search_ID.is_unique and self.seed_registry.seed_id.is_unique,'Duplicate frozen registration keys.')
        require(set(self.registry.Analysis_Role)=={'PRIMARY','TARGET_SENSITIVITY','ELASTIC_NET_SENSITIVITY'} and len(self.registry)==44,'Frozen registered scope differs from reviewed 44 rows; no automatic inference.')
        require('BOOTSTRAP' in set(self.seed_registry.seed_id) and integer(self.seed_registry.set_index('seed_id').loc['BOOTSTRAP','seed'])==9000,'Frozen bootstrap seed missing.')
        return 'All four uploaded register fingerprints match the Phase 4 frozen copies; proposed and conditional registrations retain their status.'
    def numeric_environment(self):
        require(all(self.environment[p]==self.p9['Software'][p] for p in ['Python','numpy','pandas']),'Restore the exact verified Phase 9 Python/numpy/pandas environment before calculations.')
        return 'Required saved-prediction numerical environment matches Phase 9. Model-package compatibility is checked per fitting branch.'
    def reference_unit(self,experiment,context):
        import copy
        key=experiment['Experiment_ID']+'__'+context['split']
        if key in self.reference_cache:return self.reference_cache[key]
        ip=self.checked(self.p9_run/'Fitting_Identity.json');reader=copy.copy(self);reader.run=self.p9_run;reader.identity_sha=file_sha(ip)
        cohort=self.data[experiment['Input_ID']]['cohort'];catalog_key=cohort+'_'+experiment['Family']+'_'+context['split'];cp=self.path(self.p9_run/'Candidate_Catalogs'/(catalog_key+'.json'))
        require(cp.is_file(),'Missing original immutable candidate catalog: '+str(cp));entry=json.loads(cp.read_text(encoding="utf-8"))
        require(entry['Fitting_Identity_SHA256']==reader.identity_sha and sha(jb(entry['Candidates']))==entry['Candidate_List_SHA256'],'Original candidate-list binding differs.')
        cat=dict(rows=entry['Candidates'],path=cp,sha=file_sha(cp),key=catalog_key)
        tables=reader.read_complete(experiment,context,cat);require(tables is not None,'Original evaluation lacks a validated unit receipt: '+key)
        _,folder=reader.unit(experiment,context);receipt=self.checked(folder/'Complete.json')
        p=tables['predictions'];reference=self.primary_predictions[self.primary_predictions.Experiment_ID.eq(experiment['Experiment_ID'])&self.primary_predictions.Split_ID.eq(context['split'])]
        require(p.reset_index(drop=True).equals(reference.reset_index(drop=True)),'Original unit predictions differ from final Phase 9 report.')
        pack=dict(tables=tables,catalog=cat,receipt=receipt,receipt_sha=file_sha(receipt));self.reference_cache[key]=pack;return pack
    def primary_references(self):
        self.primary_experiments=list(self.experiments)
        for experiment in self.primary_experiments:
            for context in self.contexts[self.data[experiment['Input_ID']]['cohort']]:self.reference_unit(experiment,context)
        require(len(self.reference_cache)==300,'Exactly 300 validated primary references required.')
        return 'All 300 source units revalidated: selected candidate, raw/calibrated probabilities, nested fit audit and training OOF/MCC evidence. No original model refitted.'
    def finalized_shortlist(self):
        ep=self.checked(self.config['PHASE10_EVIDENCE_PATH']);e=json.loads(ep.read_text(encoding="utf-8"))
        require(e['Status']=='READY_RECORDED_SHORTLIST' and e['Phase11_Allowed'] is True and e['Code_SHA256']==P10_FINALIZER_SHA and e['Prior_Phase10_Evidence_SHA256']==P10_PRIOR_SHA,'Phase 10 decision is unresolved/different.')
        for path,h in e['Source_Paths_And_Hashes'].items():self.checked(path,h)
        for entry in e['Output_Files'].values():self.checked(entry['Path'],entry['SHA256'])
        self.p10=e;dp=self.checked(self.config['SHORTLIST_DECISION_PATH'],DECISION_SHA);self.decision=json.loads(dp.read_text(encoding="utf-8"))
        rp=self.checked(self.config['PHASE10_REGISTER_PATH'],e['Output_Files']['Step4_Model_Selection_Register.csv']['SHA256']);require(rp==self.path(e['Output_Files']['Step4_Model_Selection_Register.csv']['Path']),'Wrong current register path.')
        self.checked(self.config['PHASE10_REPORT_PATH'],e['Output_Files']['Step4_Phase10_Shortlist_Confirmation_Report.md']['SHA256'])
        r=read_csv(rp);current=r[r.Phase10_Run_ID.eq(ep.parent.name)];require(len(current)==20 and current.Procedure_ID.is_unique and not current.Shortlist_Status.isin(['','PENDING_REVIEW']).any(),'Current Phase 10 version missing/pending.')
        self.shortlist=current[current.Shortlist_Status.eq('SHORTLISTED')]
        require(set(self.shortlist.Procedure_ID)=={x['Procedure_ID'] for x in self.decision['Procedures']} and len(self.shortlist)==3,'Decision and current shortlist differ.')
        return 'Confirmed initial shortlist retained unchanged; historical pending rows are not current decisions.'
    def stability_evidence(self):
        ep=self.checked(self.config['PHASE11_EVIDENCE_PATH'],P11_EVIDENCE_SHA);e=json.loads(ep.read_text(encoding="utf-8"));self.p11=e
        require(e['Status']=='COMPLETE_VALIDATED_SHORTLIST_STABILITY_WITH_INTERVALS' and e['New_Validated_Evaluations']==30 and e['Combined_Validated_Evaluations']==75 and e['Original_Reruns']==0 and e['Nonshortlisted_Procedures_Run']==0,'Phase 11 incomplete or scope differs.')
        require(e['Executed_Source']['SHA256']==P11_SOURCE_SHA and e['Shortlist_Decision_SHA256']==DECISION_SHA and all(c['Status']=='PASS' for c in e['Checks']),'Phase 11 identity/checks unresolved.')
        self.checked(e['Executed_Source']['Path'],P11_SOURCE_SHA)
        for path,h in e['Source_Paths_And_Hashes'].items():self.checked(path,h)
        for entry in e['Outputs'].values():self.checked(entry['Path'],entry['SHA256'])
        require(self.path(self.config['PHASE11_RESULTS_PATH'])==self.path(e['Outputs']['Step4_Shortlist_Stability_Results.csv']['Path']),'Explicit Phase 11 results path differs.')
        return 'Phase 11 30 new/75 combined evaluations verified. Five-repetition results are NOT substituted for registered three-repetition sensitivity references.'
    def optional(self,key,fn):
        try:self.optional_checks[key]=dict(Status='PASS',Details=fn())
        except Exception as error:self.optional_checks[key]=dict(Status='BLOCKED',Details=str(error))
        print(key,self.optional_checks[key]['Status'],self.optional_checks[key]['Details'][:240])
    def read_target_manifest(self,path,domain,target):
        parts=[]
        for part in pd.read_csv(path,dtype=str,keep_default_na=False,chunksize=100000):
            t=part[part.Dataset.eq(domain)&part.Target_Version.eq(target)]
            if len(t):parts.append(t)
        require(parts,'Missing frozen cohort fold rows: '+target);return pd.concat(parts,ignore_index=True)
    def target_inputs_and_folds(self):
        import copy
        manifest=read_csv(self.frozen['inputs']);self.target_experiments=[]
        plan=doc_text(self.plan);require('HR Primary ranges and budgets will be applied unchanged to A/B' in plan and 'using the frozen HR ranges and rules' in plan,'Frozen HR A/B protocol incorporation is missing.')
        seedtable=self.seed_registry.set_index('seed_id')
        for cohort,target,n,positive in [('HR_Sensitivity_A','Sensitivity_A',295,88),('HR_Sensitivity_B','Sensitivity_B',311,104)]:
            for configuration in ['Core','Extended']:
                key=cohort+'_'+configuration;entry=manifest[manifest.Input_ID.eq(key)];require(len(entry)==1,'Missing unique verified A/B input: '+key);row=entry.iloc[0]
                require(row.Dataset=='HR' and row.Target_Version==target and row.Feature_Configuration==configuration and row.Verification_Status=='VERIFIED','Target input scope/status differs.')
                path=self.checked(self.config['INPUT_PATHS'][key],row.SHA256);require(path==self.path(row.Relative_Path) and self.p5['Source_Hashes'].get(str(path))==row.SHA256,'Target input/fold receipt binding differs.')
                f=read_csv(path);features=json.loads(row.Predictor_List);primary=self.data['HR_Primary_'+configuration]
                require(len(f)==integer(row.Rows)==n and integer(row.Positive_Count)==positive and len(f.columns)==integer(row.Columns) and f.Row_ID.is_unique and f.Row_ID.ne('').all(),'Target input counts/keys differ.')
                require(features==[c for c in f if c not in ['Row_ID','Attrition']] and set(features)==set(primary['features']) and set(f.Attrition)=={'0','1'} and f.Attrition.eq('1').sum()==positive,'A/B predictor identity or target coding/count differs.')
                profile=copy.deepcopy(primary['profile']);require(set(features)==set(profile['Numeric']+profile['Categorical']),'A/B same-variable preprocessing proof failed.')
                frame=f.set_index('Row_ID');common=primary['frame'].index.intersection(frame.index)
                require(len(common)==len(primary['frame']) and frame.loc[common,features].equals(primary['frame'].loc[common,features]),'Shared HR source-feature values differ; stop rather than invent preprocessing/mappings.')
                self.data[key]=dict(frame=frame,y=frame.Attrition.astype(int),features=features,profile=profile,input_hash=row.SHA256,cohort=cohort,domain='HR',target=target,configuration=configuration)
                registered=self.registry[self.registry.Dataset.eq('HR')&self.registry.Target_Version.eq(target)&self.registry.Feature_Configuration.eq(configuration)&self.registry.Analysis_Role.eq('TARGET_SENSITIVITY')]
                require(len(registered)==5 and set(registered.Model_Family)==set(FAMILIES.values()),'A/B registered family scope differs.')
                for r in registered.itertuples():
                    family=next(k for k,v in FAMILIES.items() if v==r.Model_Family)
                    require(integer(r.Planned_Repetitions)==3 and integer(r.Planned_Outer_Rounds)==15 and r.Weighting_Branch=='UNWEIGHTED' and r.Fairness_Branch=='AWARE_WHERE_APPROVED' and r.Calibration_Stream=='SIGMOID_PRIMARY; RAW_RETAINED','A/B registered schedule/branch differs.')
                    require(r.Predictor_List_Hash==sha(json.dumps(features,ensure_ascii=False,separators=(',',':')).encode()),'A/B registered predictor hash differs.')
                    self.target_experiments.append(dict(Experiment_ID=r.Experiment_ID,Input_ID=key,Family=family,Model=r.Model_Family,Dataset='HR',Target_Version=target,Configuration=configuration,Analysis_Role='TARGET_SENSITIVITY',Weighting_Branch='UNWEIGHTED',Fairness_Branch='AWARE_WHERE_APPROVED',Calibration_Branch=r.Calibration_Stream))
            data=self.data[cohort+'_Core'];y=data['y'];ext=self.data[cohort+'_Extended']
            require(set(y.index)==set(ext['y'].index) and y.equals(ext['y'].reindex(y.index)),'A/B Core/Extended target/cohort mismatch.')
            require(data['frame'].equals(ext['frame'].loc[data['frame'].index,data['frame'].columns]),'A/B Core/Extended shared values differ.')
            o=self.read_target_manifest(self.config['OUTER_MANIFEST_PATH'],'HR',target);inn=self.read_target_manifest(self.config['INNER_MANIFEST_PATH'],'HR',target);aux=self.read_target_manifest(self.config['AUXILIARY_MANIFEST_PATH'],'HR',target)
            for table in [o,inn,aux]:require(table.Input_Hash.eq(data['input_hash']).all(),'A/B frozen cohort hash differs.')
            require(len(o)==15*len(y) and not o.duplicated(['Split_ID','Row_ID']).any(),'A/B frozen outer scope/keys differ.')
            coverage=o[o.Assignment_Role.eq('TEST')].groupby(['Repetition','Row_ID']).size();require(len(coverage)==3*len(y) and coverage.eq(1).all(),'A/B outer coverage differs.')
            contexts=[]
            for r in [1,2,3]:
                for f in range(1,6):
                    parent=cohort+f'__MAIN_r{r}__OUTER_f{f}';s=5*(r-1)+f-1;values=dict(OUTER_SPLIT=OUTER_SEEDS[r],INNER_CV=1000+s,CANDIDATE_SAMPLING=2000+s,ESTIMATOR=3000+s,THRESHOLD_FOLDS=4000+s,FINAL_CALIBRATION=7000+s);values.update({f'THRESHOLD_FIT_CALIBRATION_{k}':6000+10*s+k for k in range(4)});pack={}
                    for component,value in values.items():
                        key=f'{cohort}_r{r}_outer' if component=='OUTER_SPLIT' else f'{cohort}_r{r}_f{f}_{component}'
                        require(key in seedtable.index,'Missing A/B registered seed: '+key);sr=seedtable.loc[key];require(integer(sr.seed)==value and sr.cohort_group==cohort and sr.analysis_phase=='MAIN','A/B seed/context conflict: '+key);pack[component]=dict(id=key,value=value)
                    part=o[o.Split_ID.eq(parent)];require(len(part)==len(y) and part.Outer_Seed.map(integer).eq(OUTER_SEEDS[r]).all(),'A/B outer seed/membership differs.')
                    train=part.loc[part.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist();test=part.loc[part.Assignment_Role.eq('TEST'),'Row_ID'].tolist();require(not set(train)&set(test) and set(train)|set(test)==set(y.index),'A/B outer overlap or missing members.')
                    require(train==[i for i in y.index if i in set(train)] and test==[i for i in y.index if i in set(test)],'A/B frozen row order differs.')
                    it=inn[inn.Parent_Split_ID.eq(parent)];at=aux[aux.Repetition.map(integer).eq(r)&aux.Outer_Fold.map(integer).eq(f)];require(set(it.Row_ID).isdisjoint(test) and set(at.Row_ID).isdisjoint(test),'A/B outer-test leakage into nested contexts.')
                    icv=self.cv(it,train,'inner_split_id','Inner_CV_Seed',1000+s,[parent+f'__INNER_f{k}' for k in range(1,5)],y)
                    th=at[at.Context_Type.eq('THRESHOLD')];require(th.parent_training_id.eq(parent).all(),'A/B threshold parent differs.');tcv=self.cv(th,train,'context_id','seed',4000+s,[parent+f'__THRESHOLD_f{k}' for k in range(1,5)],y);cc=[]
                    for k,(tr,va) in enumerate(tcv):
                        name=parent+f'__THRESHOLD_f{k+1}';t=at[at.Context_Type.eq('THRESHOLD_FIT_CALIBRATION')&at.parent_training_id.eq(name)];cc.append(self.cv(t,np.asarray(train)[tr].tolist(),'context_id','seed',6000+10*s+k,[name+f'__THRESHOLD_FIT_CALIBRATION_f{j}' for j in range(1,4)],y))
                    final=at[at.Context_Type.eq('FINAL_CALIBRATION')];require(final.parent_training_id.eq(parent).all(),'A/B final calibration parent differs.');fcv=self.cv(final,train,'context_id','seed',7000+s,[parent+f'__FINAL_CALIBRATION_f{k}' for k in range(1,4)],y)
                    contexts.append(dict(r=r,f=f,split=parent,train=train,test=test,inner=icv,threshold=tcv,threshold_cal=cc,final_cal=fcv,seeds=pack))
            self.contexts[cohort]=contexts
        require(len(self.target_experiments)==20,'Exactly 20 A/B registered procedures required.')
        return '20 A/B procedures, target-specific frozen folds and same-source-variable HR preprocessing verified. Frozen Appendix B Stage C incorporates HR rules; no new role, imputation or encoding choice introduced.'
    def target_api(self):
        missing=[p for p,v in self.p9['Software'].items() if self.environment.get(p)!=v]
        require(not missing,'A/B fitting requires exact verified versions: '+repr([(p,self.p9['Software'][p],self.environment.get(p)) for p in missing])+'. Install/restore explicitly; no automatic upgrade.')
        require(self.optional_checks.get('HR_TARGET_INPUTS_AND_FOLDS',{}).get('Status')=='PASS','A/B input/fold checks unresolved.')
        from sklearn.base import clone,is_classifier
        from sklearn.calibration import CalibratedClassifierCV
        require('estimator' in inspect.signature(CalibratedClassifierCV).parameters and 'ensemble' in inspect.signature(CalibratedClassifierCV).parameters,'Required calibration API unavailable.')
        self.expected_fits=[]
        for experiment in self.target_experiments:
            data=self.data[experiment['Input_ID']];p=self.pipeline(experiment,space('HR',experiment['Family'])[0],data['y'].index.tolist(),[],'API_CONSTRUCTION_ONLY',3000);clone(p);require(is_classifier(p),'Incompatible classifier/calibration API: '+experiment['Model'])
        self.expected_fits=[];return 'All five families on both HR configurations construct and clone; no fitting.'
    def shared_readiness(self):
        self.checks=[];self.experiments=[];self.check('PHASE9_IDENTITIES',self.prior_evidence)
        self.check('AUTHORITIES',self.authorities,requires=('PHASE9_IDENTITIES',));self.check('PHASE8',self.phase8,requires=('AUTHORITIES',));self.check('CLARIFICATION02',self.clarification02)
        self.check('INPUTS_AND_REGISTERS',self.inputs_and_registers,requires=('AUTHORITIES',));self.check('FROZEN_PRIMARY_FOLDS',self.folds,requires=('INPUTS_AND_REGISTERS',))
        self.check('EXACT_UPLOADED_FROZEN_REGISTERS',self.frozen_registrations,requires=('AUTHORITIES',));self.check('NUMERICAL_ENVIRONMENT',self.numeric_environment,requires=('PHASE9_IDENTITIES',))
        self.check('ALL_300_SAVED_REFERENCE_UNITS',self.primary_references,requires=('FROZEN_PRIMARY_FOLDS',))
        self.ready=all(c['Status']=='PASS' for c in self.checks if c['Critical'])
        self.common_sources=dict(self.sources)
        if self.ready:
            self.optional('PHASE10_RECORDED_SHORTLIST',self.finalized_shortlist)
            self.probability_sources=dict(self.sources)
            self.optional('PHASE11_STABILITY',self.stability_evidence)
            self.optional('HR_TARGET_INPUTS_AND_FOLDS',self.target_inputs_and_folds)
            self.target_sources=dict(self.common_sources)
            for key in ['HR_Sensitivity_A_Core','HR_Sensitivity_A_Extended','HR_Sensitivity_B_Core','HR_Sensitivity_B_Extended']:
                path=str(self.path(self.config['INPUT_PATHS'][key]))
                if path in self.sources:self.target_sources[path]=self.sources[path]
            self.optional('HR_TARGET_MODEL_API',self.target_api)
        self.execution_table=self.build_execution_table()
        self.new(self.run/'Step4_Phase12_Shared_Verification.csv',cb(pd.DataFrame(self.checks)))
        self.new(self.run/'Step4_Phase12_Branch_Execution_Table.csv',cb(self.execution_table))
        self.new(self.run/'Step4_Phase12_Shared_Run_Evidence.json',jb(dict(Shared_Ready=self.ready,Source_SHA256=self.source_sha,Code_Path=str(self.source_path),Software=self.environment,Optional_Checks=self.optional_checks,Source_Paths_And_Hashes=dict(self.sources),Branch_Table=self.execution_table.fillna('').to_dict('records'),No_Predictive_Fitting=True)))
        print('Shared readiness:',self.ready,'. Review branch readiness separately; blocked branches do not block independent ready branches.')
        return pd.DataFrame(self.checks)
    def build_execution_table(self):
        rows=[]
        gaps={
            '12.2':['All four Elastic-Net experiment rows are explicitly PROPOSED_SCOPE / coverage not claimed approved. A dated coverage confirmation is absent.','Elastic-Net tie rule explicitly says numerical precision still requires recording; no value is invented.'],
            '12.3':['Frozen plan specifies weighting mechanisms, but the frozen experiment register contains no WEIGHTED_ROBUSTNESS experiment rows with explicit coverage, matched reference IDs and repetition schedule.'],
            '12.6':['No ablation-specific eligibility decision/experiment rows identify the selected model or approved statistically/practically indistinguishable pair, references, blocks and repetition schedule. The stability shortlist does not itself declare statistical indistinguishability.','Exact approved feature-block register paths and receipt-bound hashes are not supplied.','Frozen Section 16 DOES permit a Core-selected family to use its complete Extended experiment as reference. This permission is present; the ablation-specific decision/linkage is missing.'],
            '12.7':['Clarification 01 supplies the three-variable encoding comparison, and the current IBM shortlist identifies two Extended procedures, but no ordinal-sensitivity experiment registration/repetition schedule records the applicable matched evaluations. Do not assume 15 or 25.']}
        for bid,name in P12_NAMES.items():
            blockers=[];fitting=bid in {'12.1','12.2','12.3','12.6','12.7'};expected='UNRESOLVED';units='UNRESOLVED';procedures='Not finalized';reps='UNRESOLVED';seeds='UNRESOLVED';references='Unresolved registered matched reference';reuse='None for changed fitted procedure';basis='Missing required branch registration/decision'
            if not self.ready:blockers.append('Shared required verification failed; inspect shared table.')
            if bid=='12.1':
                expected=300;units=300;procedures='All five families x A/B x Core/Extended (20 procedures)';reps='1;2;3';seeds='42;142;242';references='Corresponding HR Primary family/configuration at repetitions 1–3; descriptive across different targets/cohorts, not paired employee equivalence';reuse='Verified HR Primary references only; A/B require new fits';basis='20 frozen TARGET_SENSITIVITY rows, each 15 rounds / 3 repetitions; frozen Appendix B Stage C HR rules'
                for key in ['HR_TARGET_INPUTS_AND_FOLDS','HR_TARGET_MODEL_API']:
                    if self.optional_checks.get(key,{}).get('Status')!='PASS':blockers.append(key+': '+self.optional_checks.get(key,{}).get('Details','not checked'))
            elif bid in {'12.4','12.5'}:
                expected=600 if bid=='12.4' else 1200;units=300;procedures='20 registered primary procedures';reps='1;2;3';seeds='42;142;242';references='Same 300 original primary outer units; primary calibrated stream and original training-only MCC decisions';reuse='All raw/calibrated outer probabilities, training OOF probabilities, candidates and frozen contexts; no model refit';basis='20 primary rows with Planned_Repetitions=3 / 15 rounds and RAW_RETAINED; frozen Sections 13 and 15 define probability/cost scenarios'
                if self.optional_checks.get('PHASE10_RECORDED_SHORTLIST',{}).get('Status')!='PASS':blockers.append('Verified Phase 10 bootstrap design/prediction-assessment evidence unavailable; '+self.optional_checks.get('PHASE10_RECORDED_SHORTLIST',{}).get('Details','not checked'))
            else:
                blockers.extend(gaps[bid])
                if bid=='12.2':procedures='Four proposed IBM/HR Primary Core/Extended Elastic-Net procedures; not approved coverage';references='Corresponding standard L2 LR if scope is subsequently confirmed';reuse='Existing L2 references only; 12 candidate combinations known; coverage/tie precision unresolved'
                if bid=='12.3':procedures='Plan supports primary family/configuration weighting; concrete experiment rows/schedule missing'
                if bid=='12.6':procedures='Ablation-specific selected/eligible models not recorded';references='Complete Extended model for eligible family; HR Core score cannot serve as Extended reference'
                if bid=='12.7':procedures='IBM Extended LR and XGBoost identified by confirmed shortlist; sensitivity schedule not registered';reuse='Primary representation references exist at 3 and 5 repetitions, but applicable sensitivity schedule is not specified'
            status='READY' if not blockers else 'BLOCKED'
            rows.append(dict(Branch_ID=bid,Analysis_Name=name,Procedures_And_Datasets=procedures,Reference_Results=references,Repetitions=reps,Outer_Seeds=seeds,Expected_Outer_Evaluations=expected,Expected_Unique_Outer_Units=units,New_Fitting_Needed=fitting,Validated_Saved_Results_Reused=reuse,Schedule_Authority=basis,Readiness_Status=status,Blockers=' | '.join(blockers),Material_Difference_Rule='Report matched deltas and uncertainty; no new automatic sensitivity materiality cutoff or primary-winner switch'))
        self.scope_rows={row['Branch_ID']:row for row in rows};return pd.DataFrame(rows)
    def refresh_branch_readiness(self):
        require(self.ready,'Resolve shared required checks first; do not bypass them.')
        self.environment=software();self.numeric_environment()
        if self.optional_checks.get('HR_TARGET_INPUTS_AND_FOLDS',{}).get('Status')=='PASS':self.optional('HR_TARGET_MODEL_API',self.target_api)
        self.execution_table=self.build_execution_table();path=self.run/'Readiness_Snapshots'/('BRANCH_TABLE_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]+'.csv');self.new(path,cb(self.execution_table))
        print('Versioned branch table:',path);return self.execution_table
    def launch_branch(self,bid,mode='CHECK_ONLY',run_dir=None,retry_failed=False,release_stale_lock=False,intervals=True):
        require(bid in P12_NAMES,'Unknown branch ID.')
        require(hasattr(self,'scope_rows') and bid in self.scope_rows,'Run shared verification and display the execution table first.')
        row=self.scope_rows[bid]
        if mode=='CHECK_ONLY':print(bid,row['Readiness_Status'],row['Blockers'] or 'Ready; select this branch explicitly. No calculation/fitting launched.');return None
        if row['Readiness_Status']!='READY':
            print('BLOCKED',bid,row['Blockers']);self.write_blocked_record(bid,row);return None
        if bid not in {'12.1','12.4','12.5'}:raise Pending('Required registered methods/scope are unresolved; no speculative fitting implementation is enabled.')
        allowed={'FIT_NEW','RESUME_FITTING','RECOVER_ONLY'} if bid=='12.1' else {'CALCULATE_NEW','RESUME_CALCULATION','RECOVER_ONLY'}
        require(mode in allowed,'Mode not applicable to branch '+bid)
        worker=SensitivityBranch(self,bid,mode,run_dir,retry_failed,release_stale_lock)
        self.branch_runs[bid]=worker
        if mode!='RECOVER_ONLY':worker.execute()
        status=worker.aggregate()
        if intervals and worker.complete:worker.conditional_intervals()
        return status
    def recover_branch(self,bid,run_dir,intervals=False):
        require(run_dir is not None and str(run_dir).strip(),'Recovery needs the EXACT existing branch run folder; no latest/first-match search.')
        if self.scope_rows[bid]['Readiness_Status']!='READY':
            folder=self.path(run_dir);require(folder.parent==(self.root/'10_sensitivity_robustness').resolve(),'Recovery folder outside branch root.');path=folder/'Step4_Phase12_Branch_Run_Evidence.json';require(path.is_file(),'Blocked-branch evidence is missing.')
            e=json.loads(path.read_text(encoding="utf-8"));require(e.get('Branch_ID')==bid and e.get('Status')=='BLOCKED_BEFORE_FITTING' and e.get('Executed_Source_SHA256')==self.source_sha and e.get('Predictive_Fits')==0,'Blocked evidence identity/status differs.')
            self.branch_runs[bid]=dict(Status='BLOCKED_BEFORE_FITTING',Run_Directory=str(folder),Blockers=e['Blockers']);print('Recovered BLOCKED status only; no training or new branch launched.');return pd.DataFrame([self.branch_runs[bid]])
        return self.launch_branch(bid,'RECOVER_ONLY',run_dir=run_dir,intervals=intervals)
    def write_blocked_record(self,bid,row):
        folder=self.root/'10_sensitivity_robustness'/('P12_'+bid.replace('.','_')+'_BLOCKED_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);folder.mkdir(parents=True,exist_ok=False)
        record=dict(Branch_ID=bid,Status='BLOCKED_BEFORE_FITTING',Blockers=row['Blockers'],Executed_Source_SHA256=self.source_sha,Created_At=datetime.now(TZ).isoformat(),Predictive_Fits=0,Primary_Winner_Replaced=False)
        with (folder/'Step4_Phase12_Branch_Run_Evidence.json').open('xb') as f:f.write(jb(record))
        with (folder/P12_FILES[bid]).open('xb') as f:f.write(cb(pd.DataFrame([record])))
        self.branch_runs[bid]=dict(Status='BLOCKED_BEFORE_FITTING',Run_Directory=str(folder),Blockers=row['Blockers']);print('Blocked-branch record:',folder)
    def final_summary(self):
        rows=[]
        for row in self.execution_table.to_dict('records'):
            worker=self.branch_runs.get(row['Branch_ID']);row['Execution_Status']=worker.get('Status') if isinstance(worker,dict) else worker.status if worker else 'NOT_LAUNCHED';row['Run_Directory']=worker.get('Run_Directory','') if isinstance(worker,dict) else str(worker.run) if worker else '';rows.append(row)
            active=worker is not None and not isinstance(worker,dict)
            row['Shared_Readiness_Passed']=self.ready;row['Validated_Unique_Outer_Units']=int(worker.status_table.Validated_Outer_Units.sum()) if active and hasattr(worker,'status_table') else 0
            row['Retained_Failed_Attempts']=int(worker.status_table.Retained_Failed_Attempts.sum()) if active and hasattr(worker,'status_table') else 0
            row['Retried_Attempts']=int(worker.status_table.Retries.sum()) if active and hasattr(worker,'status_table') else 0
            row['Report_Directory']=str(worker.report) if active and hasattr(worker,'report') else ''
            row['Interval_Status']=worker.interval_status if active else 'NOT_CALCULATED'
            row['Material_Difference_Conclusion']='REQUIRES_REVIEW_OF_DELTAS_AND_UNCERTAINTY; no frozen automatic cutoff' if active and getattr(worker,'complete',False) else 'NO_COMPLETE_RESULT_TO_INTERPRET'
            row['HR_Primary_Remains_Principal']=True;row['Primary_Winner_Replaced']=False
            row['Output_Hashes_JSON']=json.dumps(worker.outputs,sort_keys=True) if active and hasattr(worker,'outputs') else '{}'
        table=pd.DataFrame(rows);path=self.run/('Step4_Phase12_Final_Summary_'+uuid.uuid4().hex[:8]+'.csv');self.new(path,cb(table))
        print('Summary:',path,'SHA256:',file_sha(path));print('HR Primary remains principal. No sensitivity result replaces a primary winner. No other branch was launched automatically.')
        return table

class SensitivityBranch(PrimaryRun):
    def __init__(self,hub,bid,mode,run_dir,retry_failed,release_stale_lock):
        self.hub=hub;self.bid=bid;self.mode=mode;self.root=hub.root;self.config=dict(hub.config);self.source_sha=hub.source_sha;self.environment=software();self.data=hub.data;self.contexts=hub.contexts;self.source_path=hub.source_path;self.ready=True;self.retry_failed=bool(retry_failed);self.release_stale_lock=bool(release_stale_lock);self.logs={'runtime':[],'warnings':[],'audit':[]};self.active={};self.status='NOT_STARTED';self.complete=False;self.interval_status='NOT_CALCULATED'
        self.experiments=hub.target_experiments if bid=='12.1' else hub.primary_experiments
        self.required_packages=list(hub.p9['Software']) if bid=='12.1' else ['Python','numpy','pandas']
        self.required_environment={p:self.environment[p] for p in self.required_packages}
        resume=mode in {'RESUME_FITTING','RESUME_CALCULATION','RECOVER_ONLY'}
        require(bool(run_dir)==resume,'An explicit existing run folder is required only for recovery/resume.')
        self.run=self.path(run_dir) if resume else self.root/'10_sensitivity_robustness'/('P12_'+bid.replace('.','_')+'_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8])
        require(self.run.parent==(self.root/'10_sensitivity_robustness').resolve(),'Branch run must be directly under 10_sensitivity_robustness.')
        if resume:require(self.run.is_dir(),'Explicit branch folder missing.')
        else:self.run.mkdir(parents=True,exist_ok=False)
        relevant=getattr(hub,'target_sources',hub.sources) if bid=='12.1' else getattr(hub,'probability_sources',hub.sources)
        self.sources={p:h for p,h in relevant.items() if not Path(p).is_relative_to(self.root/'10_sensitivity_robustness')}
        manifest_path=self.run/'Branch_Identity_Before_Execution.json'
        if resume:
            require(manifest_path.is_file(),'Missing branch identity; no regeneration on resume.')
            identity=json.loads(manifest_path.read_text(encoding="utf-8"));require(identity['Branch_ID']==bid and identity['Code_SHA256']==self.source_sha and identity['Required_Software_Identity']==self.required_environment,'Branch/source/required-environment identity changed on recovery.')
            require(identity['Scope']==hub.scope_rows[bid],'Registered branch scope/readiness changed; no silent resume.')
            for path,h in identity['Input_Source_Hashes'].items():require(Path(path).is_file() and file_sha(path)==h,'A frozen source changed: '+path)
            self.sources=identity['Input_Source_Hashes']
        else:
            identity=dict(Branch_ID=bid,Code_SHA256=self.source_sha,Source_Executed_Path=str(hub.source_path),Recorded_Before_Fitting=True,Created_At=datetime.now(TZ).isoformat(),Scope=hub.scope_rows[bid],Required_Software_Identity=self.required_environment,All_Observed_Software=self.environment,Input_Source_Hashes=dict(self.sources),Original_Repetitions_Preserved=True,Phase9_Implementation_SHA256=P9_SOURCE_SHA,Primary_Winner_Replaced=False)
            self.new(manifest_path,jb(identity))
        self.identity_sha=file_sha(manifest_path);self.identity=identity
        self.new(self.run/'Step4_Phase12_Executed_Source.py',hub.source_path.read_bytes())
        self.source_path=self.run/'Step4_Phase12_Executed_Source.py'
        self.catalogs={};self.catalog_rows=[];self.unit_checks=[];self.new_units_this_action=0
        if bid=='12.1':self.prepare_catalogs(resume)
        self.verify_sources();print('Branch',bid,'mode',mode,'exact run folder:',self.run)
    def verify_sources(self):
        require(file_sha(self.source_path)==self.source_sha,'Phase 12 branch code changed.')
        observed=software();require({p:observed[p] for p in self.required_packages}==self.required_environment,'Required branch environment changed.')
        require(file_sha(self.run/'Branch_Identity_Before_Execution.json')==self.identity_sha,'Frozen branch identity changed.')
        for path,h in self.sources.items():require(Path(path).is_file() and file_sha(path)==h,'Frozen input/source changed: '+path)
    def unit_gate(self):
        require(file_sha(self.source_path)==self.source_sha and file_sha(self.run/'Branch_Identity_Before_Execution.json')==self.identity_sha,'Source/branch identity changed before a unit.')
        observed=software();require({p:observed[p] for p in self.required_packages}==self.required_environment,'Required environment changed before a unit.')
    def prepare_catalogs(self,resume):
        artifacts={}
        for cohort in ['HR_Sensitivity_A','HR_Sensitivity_B']:
            for family in FAMILIES:
                for context in self.contexts[cohort]:
                    key=cohort+'_'+family+'_'+context['split'];path=self.run/'Candidate_Catalogs'/(key+'.json');seed=context['seeds']['CANDIDATE_SAMPLING']['value']
                    if resume:require(path.is_file(),'Missing frozen A/B catalog on recovery; no resampling permitted.')
                    if path.exists():entry=json.loads(path.read_text(encoding="utf-8"))
                    else:
                        rows=catalog('HR',family,seed);entry=dict(Catalog_Key=key,Seed=seed,Fitting_Identity_SHA256=self.identity_sha,Created_Before_Fitting=True,Candidates=rows,Candidate_List_SHA256=sha(jb(rows)));self.new(path,jb(entry))
                    require(entry['Fitting_Identity_SHA256']==self.identity_sha and entry['Seed']==seed and entry['Created_Before_Fitting'] is True and entry['Candidate_List_SHA256']==sha(jb(entry['Candidates'])),'A/B catalog identity differs.')
                    rows=entry['Candidates'];valid={json.dumps(p,sort_keys=True,separators=(',',':')) for p in space('HR',family)}
                    require(len(rows)==budget('HR',family) and len({c['Parameters_JSON'] for c in rows})==len(rows) and all(c['Parameters_JSON'] in valid for c in rows) and [c['Candidate_Order'] for c in rows]==list(range(1,len(rows)+1)),'A/B saved candidates violate frozen budget/space/order.')
                    self.catalogs[key]=dict(rows=rows,path=path,sha=file_sha(path),key=key);artifacts[str(path)]=file_sha(path)
                    self.catalog_rows.extend(dict(row,Catalog_Key=key,Cohort=cohort,Repetition=context['r'],Outer_Fold=context['f'],Split_ID=context['split'],Candidate_Sampling_Seed=seed) for row in rows)
        require(len(self.catalogs)==150 and len(self.catalog_rows)==5130,'A/B catalog scope must be 150 lists / 5130 candidate rows.')
        receipt=self.run/'Step4_Phase12_Candidate_Freeze_Receipt.json'
        if resume:
            require(receipt.is_file(),'Missing pre-fit candidate receipt.');saved=json.loads(receipt.read_text(encoding="utf-8"));require(saved['Artifacts']==artifacts and saved['Branch_Identity_SHA256']==self.identity_sha,'Catalog freeze receipt conflicts.')
        else:self.new(receipt,jb(dict(Status='FROZEN_BEFORE_FITTING',Branch_Identity_SHA256=self.identity_sha,Artifacts=artifacts,Created_At=datetime.now(TZ).isoformat(),Reuse='Each A/B cohort/family/outer list shared explicitly by Core and Extended; same seed alone is not a reuse claim.')))
        self.catalog_receipt_sha=file_sha(receipt)
    def validated_model_tables(self,tables,experiment,context,cat):
        # Only reporting-role validation changes. The retained predictive methods are exact Phase 9 methods.
        require(tables['predictions'].Analysis_Role.eq('TARGET_SENSITIVITY').all(),'A/B result mislabelled as primary.')
        compatible=dict(tables);compatible['predictions']=tables['predictions'].assign(Analysis_Role='PRIMARY')
        PrimaryRun.validate_tables(self,compatible,experiment,context,cat)
        return True
    def calc_unit(self,experiment,context,reference):
        tables=reference['tables'];p=tables['predictions'];training=tables['calibration'];variants=[];curves=[]
        if self.bid=='12.4':
            raw_cut,raw_curve=threshold_mcc(training.Observed_Target.to_numpy(int),training.Uncalibrated_OOF_Probability.to_numpy(float));raw_curve['Variant']='RAW_TRAINING_MCC';curves.append(raw_curve)
            variants=[('RAW_TRAINING_MCC','UNCALIBRATED','Uncalibrated_Probability',raw_cut,None),('CALIBRATED_PRIMARY_MCC','CALIBRATED','Calibrated_Probability',float(p.Selected_Threshold.iloc[0]),None)]
        else:
            for ratio in [1,2,3,5]:
                cutoff,curve=cost_threshold(training.Observed_Target.to_numpy(int),training.Calibrated_OOF_Probability.to_numpy(float),ratio);curve['Variant']=f'FN_FP_{ratio}_1';curves.append(curve);variants.append((f'FN_FP_{ratio}_1','CALIBRATED','Calibrated_Probability',cutoff,ratio))
        parts=[]
        for variant,stream,column,cutoff,ratio in variants:
            out=p[['Row_ID','Experiment_ID','Dataset','Target_Version','Configuration','Model','Repetition','Outer_Fold','Outer_Seed','Split_ID','Observed_Target','Candidate_ID','Selected_Hyperparameters']].copy()
            out['Procedure_ID']=experiment['Experiment_ID'];out['Branch_ID']=self.bid;out['Variant']=variant;out['Probability_Stream']=stream;out['Probability']=p[column].to_numpy(float);out['Selected_Threshold']=cutoff;out['Predicted_Class']=(out.Probability>=cutoff).astype(int)
            out['Reference_Primary_Threshold']=p.Selected_Threshold.to_numpy(float);out['Reference_Primary_Class']=p.Predicted_Class.to_numpy(int);out['C_FN']=ratio if ratio is not None else '';out['C_FP']=1 if ratio is not None else '';out['Threshold_Selection_Data']='SAVED_OUTER_TRAINING_OOF_ONLY';out['Primary_Stream_Changed']=False
            parts.append(out)
        predictions=pd.concat(parts,ignore_index=True);curve=pd.concat(curves,ignore_index=True)
        self.validate_calc(predictions,curve,experiment,context,reference)
        return dict(predictions=predictions,thresholds=curve,metrics=self.calculation_metrics(predictions),runtime=pd.DataFrame([dict(Stage='SAVED_PREDICTION_CALCULATION',Predictive_Fits=0,Status='PASS')]),warnings=pd.DataFrame(columns=['Stage','Category','Message','Status']))
    def validate_calc(self,p,curve,experiment,context,reference):
        original=reference['tables']['predictions'];training=reference['tables']['calibration'];expected_variants={'RAW_TRAINING_MCC','CALIBRATED_PRIMARY_MCC'} if self.bid=='12.4' else {f'FN_FP_{r}_1' for r in [1,2,3,5]}
        require(set(p.Variant)==expected_variants and not p.duplicated(['Variant','Repetition','Outer_Fold','Row_ID']).any(),'Comparison variant/key scope differs.')
        require(set(curve.Variant)==expected_variants-{'CALIBRATED_PRIMARY_MCC'},'Threshold-curve variant scope differs.')
        require(p.Procedure_ID.eq(experiment['Experiment_ID']).all() and p.Repetition.eq(context['r']).all() and p.Outer_Fold.eq(context['f']).all() and p.Split_ID.eq(context['split']).all(),'Saved comparison identity differs.')
        for variant,g in p.groupby('Variant',sort=False):
            require(g.Row_ID.tolist()==context['test'] and np.array_equal(g.Observed_Target.to_numpy(int),self.data[experiment['Input_ID']]['y'].loc[g.Row_ID].to_numpy()),'Comparison held-out rows/targets differ.')
            stream='UNCALIBRATED' if variant=='RAW_TRAINING_MCC' else 'CALIBRATED';column='Uncalibrated_Probability' if stream=='UNCALIBRATED' else 'Calibrated_Probability'
            require(g.Probability_Stream.eq(stream).all(),'Probability-stream label differs from the saved source.')
            require(np.array_equal(g.Probability.to_numpy(float),original[column].to_numpy(float)) and g.Candidate_ID.eq(original.Candidate_ID.iloc[0]).all() and g.Selected_Hyperparameters.eq(original.Selected_Hyperparameters.iloc[0]).all(),'Saved comparison changed source probability/selected candidate.')
            if variant=='CALIBRATED_PRIMARY_MCC':cutoff=float(original.Selected_Threshold.iloc[0])
            elif variant=='RAW_TRAINING_MCC':
                cutoff,expected_curve=threshold_mcc(training.Observed_Target.to_numpy(int),training.Uncalibrated_OOF_Probability.to_numpy(float))
            else:cutoff,expected_curve=cost_threshold(training.Observed_Target.to_numpy(int),training.Calibrated_OOF_Probability.to_numpy(float),int(variant.split('_')[2]))
            if variant!='CALIBRATED_PRIMARY_MCC':
                stored=curve[curve.Variant.eq(variant)].reset_index(drop=True);require(len(stored)==len(expected_curve) and not stored.Cutoff.duplicated().any(),'Saved threshold candidate coverage differs.')
                for col in ['Cutoff','MCC','TN','FP','FN','TP']+(['Training_Total_Cost'] if self.bid=='12.5' else []):require(np.allclose(stored[col].to_numpy(float),expected_curve[col].to_numpy(float),atol=1e-12,rtol=1e-12),'Saved threshold curve differs: '+col)
            require(np.isfinite(g.Probability).all() and g.Probability.between(0,1).all() and g.Selected_Threshold.eq(cutoff).all() and np.array_equal(g.Predicted_Class.to_numpy(int),(g.Probability>=cutoff).to_numpy(int)),'Scenario probability/threshold/class validation failed.')
            require(g.Reference_Primary_Class.eq(original.Predicted_Class.to_numpy(int)).all() and not g.Primary_Stream_Changed.any(),'Primary reference was modified.')
        return True
    def calculation_metrics(self,p,pooled=False):
        result=[]
        grouping=['Procedure_ID','Variant','Repetition']+([] if pooled else ['Outer_Fold'])
        for key,g in p.groupby(grouping,sort=False):
            row=g.iloc[0];ratio=None if self.bid=='12.4' else integer(row.C_FN);values,reason,flags=assessed_metrics(g.Observed_Target.to_numpy(int),g.Probability.to_numpy(float),g.Predicted_Class.to_numpy(int),ratio)
            if self.bid=='12.5':
                base,_,_=assessed_metrics(g.Observed_Target.to_numpy(int),g.Probability.to_numpy(float),g.Reference_Primary_Class.to_numpy(int),ratio)
            else:base={}
            for metric,value in values.items():result.append(dict(Branch_ID=self.bid,Procedure_ID=row.Procedure_ID,Dataset=row.Dataset,Target_Version=row.Target_Version,Configuration=row.Configuration,Model=row.Model,Variant=row.Variant,Probability_Stream=row.Probability_Stream,Repetition=int(row.Repetition),Outer_Fold='' if pooled else int(row.Outer_Fold),Summary_Level='REPETITION_POOLED' if pooled else 'OUTER_SPLIT',Metric=metric,Value=value,Status='OK' if value is not None and np.isfinite(value) else 'N/A',NA_Reason='' if value is not None and np.isfinite(value) else reason,Flags=flags,N_Test=len(g),N_Positive=int(g.Observed_Target.sum()),Evaluation_Prevalence=float(g.Observed_Target.mean()),No_Skill_AP_Reference=float(g.Observed_Target.mean()),Reference_Primary_Value=base.get(metric,''),Primary_Winner_Replaced=False))
        return pd.DataFrame(result)
    def branch_unit(self,experiment,context):
        key=experiment['Experiment_ID']+'__'+context['split'];return key,self.run/'Units'/sha(key.encode())[:20]
    def read_branch_unit(self,experiment,context):
        key,folder=self.branch_unit(experiment,context);path=folder/'Complete.json'
        if not path.is_file():return None
        record=json.loads(path.read_text(encoding="utf-8"));require(record['Branch_ID']==self.bid and record['Unit_ID']==key and record['Status']=='VALIDATED_COMPLETE' and record['Branch_Identity_SHA256']==self.identity_sha and record['Code_SHA256']==self.source_sha,'Completed unit identity differs.')
        tables={}
        for name,entry in record['Outputs'].items():
            p=Path(entry['Path']).resolve();require(p.is_relative_to(folder.resolve()) and file_sha(p)==entry['SHA256'],'Completed unit output fingerprint differs: '+str(p));tables[name]=pd.read_csv(p,float_precision='round_trip')
        for entry in record['Auxiliary_Files']:
            p=Path(entry['Path']).resolve();require(p.is_relative_to(folder.resolve()) and file_sha(p)==entry['SHA256'],'Unit console/pre-fit record changed.')
        if self.bid=='12.1':
            cohort=self.data[experiment['Input_ID']]['cohort'];cat=self.catalogs[cohort+'_'+experiment['Family']+'_'+context['split']]
            require(record['Catalog_SHA256']==cat['sha'] and file_sha(cat['path'])==cat['sha'],'Completed A/B catalog differs.');self.validated_model_tables(tables,experiment,context,cat)
        else:
            reference=self.hub.reference_unit(experiment,context);require(record['Reference_Receipt_SHA256']==reference['receipt_sha'] and file_sha(reference['receipt'])==reference['receipt_sha'],'Original reference receipt changed.')
            self.validate_calc(tables['predictions'],tables['thresholds'],experiment,context,reference)
            expected=self.calculation_metrics(tables['predictions']);saved=tables['metrics'];keys=['Procedure_ID','Variant','Repetition','Outer_Fold','Probability_Stream','Metric']
            expected=expected.sort_values(keys).reset_index(drop=True);saved=saved.sort_values(keys).reset_index(drop=True)
            require(expected[keys+['Status']].equals(saved[keys+['Status']]) and np.allclose(pd.to_numeric(expected.Value,errors='coerce'),pd.to_numeric(saved.Value,errors='coerce'),atol=1e-10,rtol=1e-8,equal_nan=True),'Saved comparison metrics do not reproduce.')
        return tables
    def execute(self):
        require((self.bid=='12.1' and self.mode in {'FIT_NEW','RESUME_FITTING'}) or (self.bid in {'12.4','12.5'} and self.mode in {'CALCULATE_NEW','RESUME_CALCULATION'}),'This mode cannot launch new unit work.')
        self.verify_sources();lock=self.run/'.Active_Branch_Lock'
        if lock.exists() and self.release_stale_lock:
            require(not any(lock.iterdir()),'Unexpected contents in active lock.');self.new(self.run/'Actions'/('EXPLICIT_STALE_LOCK_RELEASE_'+uuid.uuid4().hex+'.json'),jb(dict(User_Confirmed_No_Active_Run=True,Time=datetime.now(TZ).isoformat())));lock.rmdir()
        try:lock.mkdir()
        except FileExistsError:raise IntegrityError('An active/interrupted branch lock exists. Recovery-only does not need its removal. Confirm no active session before explicit stale-lock release.')
        try:
            self.new(self.run/'Actions'/('ACTION_'+uuid.uuid4().hex+'.json'),jb(dict(Branch_ID=self.bid,Mode=self.mode,At=datetime.now(TZ).isoformat(),Predictive_Fitting_Requested=self.bid=='12.1',No_Other_Branch_Launched=True)))
            for experiment in self.experiments:
                cohort=self.data[experiment['Input_ID']]['cohort']
                for context in self.contexts[cohort]:
                    require(context['r'] in [1,2,3],'Unregistered repetition requested for this branch.');self.unit_gate()
                    if self.read_branch_unit(experiment,context) is not None:print('REUSED validated',experiment['Experiment_ID'],context['split']);continue
                    key,folder=self.branch_unit(experiment,context);attempts=folder/'Attempts'
                    if attempts.exists() and any(attempts.iterdir()):require(self.retry_failed,'Existing interrupted/failed attempt requires explicit retry_failed=True: '+key)
                    attempt=attempts/('ATTEMPT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);attempt.mkdir(parents=True,exist_ok=False)
                    started=attempt/'Started_Before_Execution.json';self.new(started,jb(dict(Branch_ID=self.bid,Unit_ID=key,Before_Predictive_Fitting=True,Branch_Identity_SHA256=self.identity_sha,Code_SHA256=self.source_sha,Actually_Executed_Source_Path=str(self.hub.source_path),Mode=self.mode,Time=datetime.now(TZ).isoformat())))
                    console=attempt/'Execution_Console.log';t0=time.perf_counter();reference=None;cat=None
                    try:
                        with console.open('x',encoding='utf-8') as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
                            if self.bid=='12.1':
                                require(file_sha(self.run/'Step4_Phase12_Candidate_Freeze_Receipt.json')==self.catalog_receipt_sha,'A/B candidate freeze changed.');cat=self.catalogs[cohort+'_'+experiment['Family']+'_'+context['split']];require(file_sha(cat['path'])==cat['sha'],'A/B catalog changed before fitting.')
                                tables=self.run_unit(experiment,context,attempt,cat);self.validated_model_tables(tables,experiment,context,cat)
                            else:
                                reference=self.hub.reference_unit(experiment,context);require(file_sha(reference['receipt'])==reference['receipt_sha'],'Original source unit changed before calculation.')
                                tables=self.calc_unit(experiment,context,reference);tables['runtime']['Seconds']=time.perf_counter()-t0
                        outputs={}
                        for name,table in tables.items():
                            p=attempt/(name+'.csv');self.new(p,cb(table));outputs[name]=dict(Path=str(p),SHA256=file_sha(p))
                        receipt=dict(Branch_ID=self.bid,Unit_ID=key,Status='VALIDATED_COMPLETE',Branch_Identity_SHA256=self.identity_sha,Code_SHA256=self.source_sha,Catalog_SHA256=cat['sha'] if cat else None,Reference_Receipt_SHA256=reference['receipt_sha'] if reference else None,Outputs=outputs,Auxiliary_Files=[dict(Path=str(p),SHA256=file_sha(p)) for p in [started,console]],Completed_At=datetime.now(TZ).isoformat())
                        # Validate exact serialized outputs before writing completion.
                        saved={name:pd.read_csv(entry['Path'],float_precision='round_trip') for name,entry in outputs.items()}
                        if self.bid=='12.1':self.validated_model_tables(saved,experiment,context,cat)
                        else:self.validate_calc(saved['predictions'],saved['thresholds'],experiment,context,reference)
                        self.new(folder/'Complete.json',jb(receipt));self.new_units_this_action+=1;print('COMPLETE',self.bid,experiment['Experiment_ID'],context['split'],flush=True)
                    except BaseException as error:
                        for name,columns in [('runtime',['Stage','N_Train','Seconds','Status','Failure']),('warnings',['Stage','Category','Message','Status']),('audit',['Context','N_Train','Training_ID_Hash','Excluded_ID_Hash','Status'])]:
                            self.new(attempt/('Failure_'+name+'.csv'),cb(pd.DataFrame(self.logs[name],columns=columns)))
                        self.new(attempt/'Failure.json',jb(dict(Status='FAILED_OR_INTERRUPTED',Error=repr(error),Traceback=traceback.format_exc(),At=datetime.now(TZ).isoformat(),Elapsed_Seconds=time.perf_counter()-t0)));self.status='FAILED_OR_INTERRUPTED';print('FAILED; attempt preserved:',self.bid,key,repr(error));raise
            self.verify_sources()
        finally:lock.rmdir()
    def model_metric_records(self,p,pooled=False):
        metrics=self.metric_rows(p,pooled=False)
        if pooled:
            parts=[]
            for rep,g in p.groupby('Repetition'):
                temp=self.metric_rows(g,pooled=True);parts.append(temp[temp.Summary_Level.eq('REPETITION_POOLED')])
            if parts:metrics=pd.concat([metrics]+parts,ignore_index=True)
        metrics=metrics.rename(columns={'Experiment_ID':'Procedure_ID'});metrics['Branch_ID']=self.bid;metrics['Variant']='TARGET_SENSITIVITY';metrics['Primary_Winner_Replaced']=False
        return metrics
    def aggregate(self):
        self.verify_sources();parts={};statuses=[];checks=[];references=[]
        for experiment in self.experiments:
            cohort=self.data[experiment['Input_ID']]['cohort'];n=0;failures=0;retries=0;attempt_count=0;validation_failures=0
            for context in self.contexts[cohort]:
                key,folder=self.branch_unit(experiment,context)
                try:tables=self.read_branch_unit(experiment,context)
                except Exception as error:tables=None;validation_failures+=1;checks.append(dict(Check_ID=key,Status='FAIL',Critical=True,Details=str(error)))
                completed_attempt=None
                if tables is not None:
                    completed=json.loads((folder/'Complete.json').read_text(encoding="utf-8"));completed_attempt=Path(completed['Outputs']['predictions']['Path']).parent.resolve()
                attempts=sorted((folder/'Attempts').iterdir()) if (folder/'Attempts').exists() else [];attempt_count+=len(attempts);retries+=max(len(attempts)-1,0)
                for attempt in attempts:
                    if attempt.resolve()!=completed_attempt:
                        failures+=1;f=attempt/'Failure.json';reason=json.loads(f.read_text(encoding="utf-8"))['Error'] if f.is_file() else 'Interrupted before completion; no valid receipt'
                        parts.setdefault('warnings',[]).append(pd.DataFrame([dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Stage='RETAINED_ATTEMPT',Category='FailedOrInterruptedAttempt',Message=reason,Status='RETAINED_FAILED_ATTEMPT',Attempt_Path=str(attempt))]))
                        for logkey in ['runtime','warnings']:
                            f=attempt/('Failure_'+logkey+'.csv')
                            if f.is_file():
                                log=pd.read_csv(f,float_precision='round_trip')
                                if len(log):parts.setdefault(logkey,[]).append(log.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Attempt_Status='FAILED_ATTEMPT',Attempt_Path=str(attempt)))
                            elif logkey=='runtime':parts.setdefault('runtime',[]).append(pd.DataFrame([dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Status='UNKNOWN_INTERRUPTED_RUNTIME',Seconds=None,Attempt_Path=str(attempt))]))
                if tables is None:continue
                n+=1;checks.append(dict(Check_ID=key,Status='PASS',Critical=True,Details='Source-bound receipt, output hashes, saved folds, candidate/probability identity, training-only thresholds and recalculated metrics verified.'))
                for name,table in tables.items():
                    if name!='metrics':parts.setdefault(name,[]).append(table.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split']))
                if self.bid!='12.1':
                    ref=self.hub.reference_unit(experiment,context);original=json.loads(ref['receipt'].read_text(encoding="utf-8"))
                    for role,entry in original['Outputs'].items():references.append(dict(Procedure_ID=experiment['Experiment_ID'],Split_ID=context['split'],Role=role,Path=entry['Path'],SHA256=entry['SHA256'],Source_Complete_Receipt=str(ref['receipt']),Source_Receipt_SHA256=ref['receipt_sha']))
            statuses.append(dict(Branch_ID=self.bid,Procedure_ID=experiment['Experiment_ID'],Target_Version=experiment['Target_Version'],Configuration=experiment['Configuration'],Model=experiment['Model'],Validated_Outer_Units=n,Required_Outer_Units=15,Status='COMPLETE' if n==15 and validation_failures==0 else 'FAIL' if validation_failures else 'INCOMPLETE',Total_Attempts=attempt_count,Retained_Failed_Attempts=failures,Retries=retries))
        self.status_table=pd.DataFrame(statuses);self.predictions=pd.concat(parts.get('predictions',[]),ignore_index=True) if parts.get('predictions') else pd.DataFrame()
        self.complete=bool(len(self.status_table)==20 and self.status_table.Status.eq('COMPLETE').all());self.status='COMPLETE_CALCULATIONS' if self.complete and self.bid!='12.1' else 'COMPLETE_MODEL_EVALUATIONS' if self.complete else 'FAIL' if self.status_table.Status.eq('FAIL').any() else 'INCOMPLETE'
        self.report=self.run/'Reports'/('REPORT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);self.report.mkdir(parents=True,exist_ok=False);self.outputs={};self.report_checks=checks
        self.save_table('Step4_Phase12_Experiment_Status.csv',self.status_table)
        self.save_table('Step4_Phase12_Verification.csv',pd.DataFrame(checks,columns=['Check_ID','Status','Critical','Details']))
        if len(self.predictions):
            require(set(self.predictions.Experiment_ID)==set(e['Experiment_ID'] for e in self.experiments) or not self.complete,'Unexpected branch experiment set.')
            for experiment in self.experiments:
                p=self.predictions[self.predictions.Experiment_ID.eq(experiment['Experiment_ID'])]
                expected_repeats=1 if self.bid=='12.1' else 2 if self.bid=='12.4' else 4
                if int(self.status_table.set_index('Procedure_ID').loc[experiment['Experiment_ID'],'Validated_Outer_Units'])==15:
                    y=self.data[experiment['Input_ID']]['y'];require(len(p)==len(y)*3*expected_repeats,'Employee prediction coverage differs.')
                    keys=['Repetition','Row_ID'] if self.bid=='12.1' else ['Variant','Repetition','Row_ID'];require(not p.duplicated(keys).any(),'Duplicate held-out prediction keys.')
            if self.bid=='12.1':
                self.results=pd.concat([self.model_metric_records(g,pooled=True) for _,g in self.predictions.groupby('Experiment_ID')],ignore_index=True)
            else:self.results=pd.concat([self.calculation_metrics(self.predictions),self.calculation_metrics(self.predictions,pooled=True)],ignore_index=True)
            self.save_table(P12_FILES[self.bid],self.results);self.save_table('Step4_Phase12_Predictions.csv',self.predictions)
            self.descriptive=self.make_summaries(self.results);self.save_table('Step4_Phase12_Descriptive_Summaries.csv',self.descriptive)
        else:
            self.results=pd.DataFrame();self.descriptive=pd.DataFrame();self.save_table(P12_FILES[self.bid],pd.DataFrame([dict(Branch_ID=self.bid,Status='INCOMPLETE',Reason='No validated unit outputs available; no performance claimed.')]))
        for name in ['inner','selected','calibration','thresholds','runtime','warnings','audit']:
            if parts.get(name):self.save_table('Step4_Phase12_'+name+'.csv',pd.concat(parts[name],ignore_index=True))
        if self.bid=='12.1':
            self.save_table('Step4_Phase12_Candidate_Lists.csv',pd.DataFrame(self.catalog_rows));self.new(self.report/'Step4_Applied_Preprocessing_Profiles.json',jb({key:dict(Profile=self.data[key]['profile'],Features=self.data[key]['features'],Rule_Source='Frozen Appendix B Stage C + same-variable confirmed HR preprocessing; verified shared source values; no new role choice') for key in self.data if key.startswith('HR_Sensitivity_')}));self.bind_output('Step4_Applied_Preprocessing_Profiles.json')
            primary=[]
            for experiment in self.hub.primary_experiments:
                if experiment['Dataset']=='HR':
                    p=self.hub.primary_predictions[self.hub.primary_predictions.Experiment_ID.eq(experiment['Experiment_ID'])];m=self.hub.metric_rows(p,pooled=True);m=m[m.Summary_Level.isin(['OUTER_SPLIT','REPETITION_POOLED'])].copy();m['Reference_Type']='HR_PRIMARY_PRINCIPAL_RESULT';primary.append(m)
            self.save_table('Step4_HR_Primary_Reference_Results.csv',pd.concat(primary,ignore_index=True))
        if references:self.save_table('Step4_Reused_Phase9_Evidence_Links.csv',pd.DataFrame(references))
        self.reference_comparisons();self.write_readme();self.save_evidence();return self.status_table
    def bind_output(self,name):
        p=self.report/name;self.outputs[name]=dict(Path=str(p),SHA256=file_sha(p))
    def save_table(self,name,table):self.new(self.report/name,cb(table));self.bind_output(name)
    def make_summaries(self,results):
        rows=[]
        for key,g in results[results.Summary_Level.eq('OUTER_SPLIT')].groupby(['Procedure_ID','Variant','Probability_Stream','Metric']):
            a=pd.to_numeric(g.Value,errors='coerce').to_numpy(float);valid=np.isfinite(a);complete=len(g)==15 and valid.all();metric=key[3];ideal=1. if metric=='Calibration_Slope' else 0. if metric=='Calibration_Intercept' else None;worst=None
            if complete:
                if ideal is not None:worst=float(a[np.argmax(np.abs(a-ideal))])
                elif metric not in ['TN','FP','FN','TP']:worst=float(a.max() if metric in ['Brier_Score','Log_Loss','Hypothetical_Cost','Hypothetical_Cost_Per_Employee'] else a.min())
            pooled=results[results.Procedure_ID.eq(key[0])&results.Variant.eq(key[1])&results.Probability_Stream.eq(key[2])&results.Metric.eq(key[3])&results.Summary_Level.eq('REPETITION_POOLED')].sort_values('Repetition');pv=pd.to_numeric(pooled.Value,errors='coerce').to_numpy(float)
            rows.append(dict(Branch_ID=self.bid,Procedure_ID=key[0],Variant=key[1],Probability_Stream=key[2],Metric=metric,Repetitions='1;2;3',Outer_Evaluation_Count=len(g),Mean=float(a.mean()) if complete else None,SD=float(a.std(ddof=1)) if complete else None,Median=float(np.median(a)) if complete else None,Worst_Fold_Value=worst,Worst_Direction='farthest from '+str(ideal) if ideal is not None else 'not monotonic' if metric in ['TN','FP','FN','TP'] else 'maximum' if metric in ['Brier_Score','Log_Loss','Hypothetical_Cost','Hypothetical_Cost_Per_Employee'] else 'minimum',Status='OK' if complete else 'N/A',Reason='' if complete else 'Incomplete scope or unavailable diagnostic; no silent averaging of fewer folds.',Mean_Repetition_Pooled=float(pv.mean()) if len(pv)==3 and np.isfinite(pv).all() else None,Per_Repetition_Pooled=json.dumps({str(int(r)):None if not np.isfinite(v) else float(v) for r,v in zip(pooled.Repetition,pv)},sort_keys=True),CI_Estimand='Mean repetition-pooled saved-prediction metric; not mean of folds',Primary_Winner_Replaced=False))
        return pd.DataFrame(rows)
    def reference_comparisons(self):
        if not len(self.results):return
        comparisons=[]
        if self.bid=='12.1':
            for exp,g in self.results.groupby('Procedure_ID'):
                e=next(x for x in self.experiments if x['Experiment_ID']==exp);reference=next(x for x in self.hub.primary_experiments if x['Dataset']=='HR' and x['Family']==e['Family'] and x['Configuration']==e['Configuration'])
                comparisons.append(dict(Procedure_ID=exp,Reference_Procedure_ID=reference['Experiment_ID'],Comparison_Type='DESCRIPTIVE_DIFFERENT_TARGET_AND_COHORT',Repetitions='1;2;3',Paired_Employee_Contrast='NOT_APPROPRIATE',Limitation='Target definition, cohort composition, N and prevalence differ; AP differences do not select or replace HR Primary.'))
        else:
            for (exp,variant,stream,metric),g in self.results[self.results.Summary_Level.eq('OUTER_SPLIT')].groupby(['Procedure_ID','Variant','Probability_Stream','Metric']):
                if self.bid=='12.4':
                    base=self.results[self.results.Procedure_ID.eq(exp)&self.results.Variant.eq('CALIBRATED_PRIMARY_MCC')&self.results.Metric.eq(metric)&self.results.Summary_Level.eq('OUTER_SPLIT')];paired=g.merge(base,on=['Repetition','Outer_Fold'],suffixes=('_variant','_reference'),validate='one_to_one');diff=pd.to_numeric(paired.Value_variant,errors='coerce')-pd.to_numeric(paired.Value_reference,errors='coerce')
                else:
                    diff=pd.to_numeric(g.Value,errors='coerce')-pd.to_numeric(g.Reference_Primary_Value,errors='coerce')
                comparisons.append(dict(Procedure_ID=exp,Variant=variant,Probability_Stream=stream,Metric=metric,Reference='Calibrated primary MCC decisions at the SAME original 15 outer splits',Mean_Matched_Fold_Difference=float(diff.mean()) if len(diff)==15 and np.isfinite(diff).all() else None,Matched_Outer_Evaluations=len(diff),Repetitions='1;2;3',Material_Difference_Decision='REQUIRES_INTERPRETATION',Reason='No new automatic sensitivity materiality threshold is invented. Report direction, magnitude, uncertainty and limitations; no primary-winner replacement.'))
        self.save_table('Step4_Phase12_Reference_Comparisons.csv',pd.DataFrame(comparisons))
    def write_readme(self):
        notes=['# Phase 12 branch '+self.bid+' — '+P12_NAMES[self.bid],'','Status: '+self.status,'','Only this branch was launched. Primary IBM and HR Primary results remain unchanged. The original confirmed shortlist is not revised.','', 'Registered repetitions: 1, 2, 3; outer seeds: 42, 142, 242. No five-repetition reference is substituted into a three-repetition comparison.','', 'AP is non-interpolated. SD uses ddof=1; folds overlap and are not independent observations. Conditional intervals estimate mean repetition-pooled saved-prediction metrics, not mean fold scores, and exclude retraining/model-selection uncertainty.','', 'No statistical equivalence or new materiality cutoff is inferred from interval overlap or from the original 0.01 AP screening margin. No sensitivity becomes a primary competitor or final winner.','']
        if self.bid=='12.1':notes+=['HR Sensitivity A: 295 employees/88 positives. HR Sensitivity B: 311/104. HR Primary remains principal (279/72). Cohort composition, target definitions and prevalence differ. Primary-reference comparisons are descriptive, not paired estimates on identical employees.','', 'HR preprocessing roles are the same confirmed source-variable roles, verified against each target-specific input manifest and shared employee feature values. The frozen plan Appendix B Stage C incorporates the HR rules. All five families are independently retuned on the existing target-specific frozen folds, with fixed budgets, calibration and MCC thresholds. No A/B fold is borrowed from HR Primary.']
        elif self.bid=='12.4':notes+=['Both probability streams use exactly the same Phase 9 selected candidate. Raw probabilities obtain their own training-only OOF MCC threshold under frozen Section 15. The calibrated stream retains its original MCC threshold and classes. No 0.5 cutoff is invented and no models or calibrators are refitted.']
        else:notes+=['Hypothetical FN:FP costs are 1:1, 2:1, 3:1 and 5:1. Each minimizes C_FN*FN+C_FP*FP using saved calibrated outer-training OOF predictions, with higher-cutoff ties. Ratios are hypothetical and not validated organizational costs. Outer-test costs are evaluation outcomes only. The primary MCC cutoff remains unchanged. Probability metrics do not change merely because a different cutoff is applied.']
        notes+=['','Current interval status: '+self.interval_status,'','Execution source: '+str(self.hub.source_path),'Code SHA256: '+self.source_sha,'Exact archived copy: '+str(self.source_path),'Required environment: '+json.dumps(self.required_environment,sort_keys=True),'','All failures/retries are preserved. Incomplete or corrupted units are not counted as complete. Recovery requires an explicit existing branch folder. No other branch is automatically launched.']
        p=self.report/'Step4_Phase12_Branch_Report.md';self.new(p,('\n'.join(notes)+'\n').encode());self.bind_output(p.name)
    def save_evidence(self,with_intervals=False):
        self.verify_sources();self.report_checks=[c for c in self.report_checks if c['Check_ID']!='EXPECTED_REGISTERED_SCOPE']
        self.report_checks.append(dict(Check_ID='EXPECTED_REGISTERED_SCOPE',Status='PASS' if self.complete else 'PENDING',Critical=True,Details=f'{int(self.status_table.Validated_Outer_Units.sum())}/300 validated unique outer units; variants evaluated on the same registered three repetitions.'))
        self.save_table('Step4_Phase12_Final_Verification_With_Intervals.csv' if with_intervals else 'Step4_Phase12_Final_Verification.csv',pd.DataFrame(self.report_checks))
        record=dict(Branch_ID=self.bid,Analysis_Name=P12_NAMES[self.bid],Status=self.status,Run_Directory=str(self.run),Report_Directory=str(self.report),Execution_Date=datetime.now(TZ).isoformat(),Scope=self.hub.scope_rows[self.bid],Unique_Validated_Outer_Units=int(self.status_table.Validated_Outer_Units.sum()),Completed_Variant_Evaluations=int(self.status_table.Validated_Outer_Units.sum())*(1 if self.bid=='12.1' else 2 if self.bid=='12.4' else 4),Retained_Failed_Attempts=int(self.status_table.Retained_Failed_Attempts.sum()),Retries=int(self.status_table.Retries.sum()),Any_Predictive_Fitting_In_Branch=self.bid=='12.1',Predictive_Fitting_Performed_This_Action=self.bid=='12.1' and self.new_units_this_action>0,New_Units_This_Action=self.new_units_this_action,Mode_This_Action=self.mode,Probability_And_Class_Records=len(self.predictions),Primary_Model_Refits=0,Primary_Winner_Replaced=False,HR_Primary_Remains_Principal=True,Code_Identity=dict(Actually_Executed_Source_Path=str(self.hub.source_path),SHA256=self.source_sha,Recorded_Before_Execution=True,Archived_Identical_Copy=str(self.source_path)),Phase9_Implementation_SHA256=P9_SOURCE_SHA,Required_Environment=self.required_environment,Actual_Observed_Software=software(),Model_Threads=1,Checks=self.report_checks,Interval_Status=self.interval_status,Input_Source_Hashes=self.sources,Outputs=dict(self.outputs),No_Other_Branch_Launched=True)
        name='Step4_Phase12_Branch_Run_Evidence_With_Intervals.json' if with_intervals else 'Step4_Phase12_Branch_Run_Evidence.json';self.new(self.report/name,jb(record));print('PHASE 12',self.bid,self.status,'; intervals:',self.interval_status,'; report:',self.report)
    def normalized_predictions(self):
        if self.bid!='12.1':return self.predictions.copy()
        parts=[]
        for stream,col in [('UNCALIBRATED','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
            p=self.predictions.copy();p['Procedure_ID']=p.Experiment_ID;p['Variant']='TARGET_SENSITIVITY';p['Probability_Stream']=stream;p['Probability']=p[col]
            if stream=='UNCALIBRATED':p['Predicted_Class']=np.nan
            parts.append(p)
        return pd.concat(parts,ignore_index=True)
    def conditional_intervals(self):
        require(self.complete,'Complete and validate all 300 units before intervals.');self.verify_sources()
        directory=self.report/'Conditional_Intervals';directory.mkdir(parents=True,exist_ok=False)
        normalized=self.normalized_predictions();intervals=[];contrasts=[];invalid=[];design=[];self.bootstrap_design_files=[]
        samples_path=directory/'Step4_Phase12_Bootstrap_Samples.csv';sample_stream=samples_path.open('x',encoding='utf-8-sig',newline='');sample_writer=csv.DictWriter(sample_stream,fieldnames=['Procedure_ID','Cohort','Variant','Probability_Stream','Metric','Replicate','Value','Available_Planned_Repetitions']);sample_writer.writeheader();sample_count=0
        old=None
        if self.bid!='12.1':
            entry=self.hub.p10['Output_Files']['Step4_Conditional_Bootstrap_Samples.csv'];path=Path(entry['Path']);require(file_sha(path)==entry['SHA256'],'Original bootstrap sample identity changed.');old=pd.read_csv(path,float_precision='round_trip')
        cohorts=sorted({self.data[e['Input_ID']]['cohort'] for e in self.experiments})
        for cohort in cohorts:
            ids=sorted(self.data[cohort+'_Core']['y'].index.tolist());n=len(ids)
            if self.bid=='12.1':
                W=np.random.default_rng(9000).multinomial(n,np.full(n,1/n),size=2000)
                buffer=io.BytesIO();np.savez_compressed(buffer,Frequencies=W.astype(np.int32),Row_ID=np.asarray(ids),Seed=np.array([9000]));path=directory/(cohort+'_Employee_Frequencies.npz');self.new(path,buffer.getvalue());self.bind_output('Conditional_Intervals/'+path.name)
            else:
                entry=self.hub.p10['Output_Files']['Bootstrap/'+cohort+'_Employee_Frequencies.npz'];path=Path(entry['Path']);require(file_sha(path)==entry['SHA256'],'Original bootstrap employee-frequency file changed.')
                with np.load(path,allow_pickle=False) as archive:
                    W=archive['Frequencies'];saved_ids=archive['Row_ID'].tolist();seed=int(archive['Seed'][0])
                require(saved_ids==ids and seed==9000,'Original bootstrap IDs/seed differ.')
            require(W.shape==(2000,n) and np.all(W.sum(1)==n),'Bootstrap sample dimensions/employee counts differ.')
            design.append(dict(Cohort=cohort,N_Employees=n,Resamples=2000,Seed=9000,Planned_Repetitions=[1,2,3],Weights_Path=str(path),Weights_SHA256=file_sha(path),Method='Uniform employee-level frequency resampling; same sampled employees across all three repetitions and matched procedures. Target A/B cohorts remain separate from HR Primary.'))
            for experiment in [e for e in self.experiments if self.data[e['Input_ID']]['cohort']==cohort]:
                exp=experiment['Experiment_ID'];p=normalized[normalized.Procedure_ID.eq(exp)]
                for (variant,stream),g in p.groupby(['Variant','Probability_Stream'],sort=False):
                    reuse_all=self.bid=='12.4' and variant=='CALIBRATED_PRIMARY_MCC';mean_values={};available={}
                    oldgroup=old[old.Procedure_ID.eq(exp)&old.Probability_Stream.eq(stream)] if old is not None else None
                    if not reuse_all:
                        repvalues=[]
                        for r in [1,2,3]:
                            part=g[g.Repetition.eq(r)].set_index('Row_ID').loc[ids];y=part.Observed_Target.to_numpy(int);prob=part.Probability.to_numpy(float);classes=None if self.bid=='12.1' and stream=='UNCALIBRATED' else part.Predicted_Class.to_numpy(int);blocks=[]
                            for start in range(0,2000,50):
                                weights=W[start:start+50];values,valid,_=weighted_metrics(y,prob,weights,classes,diagnostics=False)
                                if self.bid=='12.1':
                                    slope,intercept,reasons=bootstrap_diagnostics(y,prob,weights);values['Calibration_Slope']=slope;values['Calibration_Intercept']=intercept
                                    for j,reason in enumerate(reasons):
                                        if reason!='OK':invalid.append(dict(Procedure_ID=exp,Variant=variant,Stream=stream,Repetition=r,Replicate=start+j+1,Metric='Calibration_Slope;Calibration_Intercept',Reason=str(reason)))
                                else:
                                    for metric in ['Average_Precision','ROC_AUC','Brier_Score','Log_Loss']:values.pop(metric,None)
                                if self.bid=='12.5':
                                    ratio=int(variant.split('_')[2]);values['Hypothetical_Cost']=ratio*values['FN']+values['FP'];values['Hypothetical_Cost_Per_Employee']=values['Hypothetical_Cost']/n
                                for a in values.values():a[~valid]=np.nan
                                for j in np.flatnonzero(~valid):invalid.append(dict(Procedure_ID=exp,Variant=variant,Stream=stream,Repetition=r,Replicate=start+int(j)+1,Metric='ALL',Reason='Single observed outcome class in employee resample'))
                                blocks.append(pd.DataFrame(values))
                            repvalues.append(pd.concat(blocks,ignore_index=True))
                        for metric in repvalues[0]:
                            matrix=np.stack([x[metric].to_numpy(float) for x in repvalues]);counts=np.isfinite(matrix).sum(0);total=np.nansum(matrix,axis=0);mean_values[metric]=np.divide(total,counts,out=np.full(2000,np.nan),where=counts>0);available[metric]=counts
                    if oldgroup is not None:
                        metric_names=oldgroup.Metric.unique().tolist() if reuse_all else ['Average_Precision','ROC_AUC','Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept']
                        for metric in metric_names:
                            saved=oldgroup[oldgroup.Metric.eq(metric)].sort_values('Replicate');require(len(saved)==2000 and saved.Replicate.tolist()==list(range(1,2001)) and saved.Available_Planned_Repetitions.eq(3).all(),'Original bootstrap metric support/replicate IDs differ.')
                            mean_values[metric]=saved.Value.to_numpy(float);available[metric]=saved.Available_Planned_Repetitions.to_numpy(int)
                    for metric,values in mean_values.items():
                        counts=available[metric]
                        sample_writer.writerows(dict(Procedure_ID=exp,Cohort=cohort,Variant=variant,Probability_Stream=stream,Metric=metric,Replicate=i+1,Value=format(float(values[i]),'.17g') if np.isfinite(values[i]) else '',Available_Planned_Repetitions=int(counts[i])) for i in range(2000));sample_count+=2000
                        valid=np.isfinite(values);n_valid=int(valid.sum());lo,hi=np.quantile(values[valid],[.025,.975],method='linear') if n_valid>=2 else (None,None)
                        point=self.descriptive[self.descriptive.Procedure_ID.eq(exp)&self.descriptive.Variant.eq(variant)&self.descriptive.Probability_Stream.eq(stream)&self.descriptive.Metric.eq(metric)];require(len(point)==1,'Interval point summary missing/duplicated.')
                        full_support=n_valid==2000 and np.all(counts==3)
                        intervals.append(dict(Branch_ID=self.bid,Procedure_ID=exp,Variant=variant,Probability_Stream=stream,Metric=metric,Point_Estimate_Mean_Repetition_Pooled=point.Mean_Repetition_Pooled.iloc[0],Conditional_95_Lower=lo,Conditional_95_Upper=hi,Valid_Resamples=n_valid,Invalid_Resamples=2000-n_valid,Replicates_With_All_Three_Repetitions=int(np.sum(counts==3)),CI_Status='OK' if full_support else 'PENDING_SUPPORT_REVIEW' if n_valid>=2 else 'NOT_ESTIMABLE',CI_Reason='' if full_support else 'Invalid support/diagnostics require review; no new adequacy threshold invented.',CI_Estimand='Mean of planned repetition-pooled saved-prediction metrics, not mean outer-fold scores',CI_Method='2000 employee-level percentile bootstrap; seed 9000; paired IDs within matched cohorts; no predictive retraining/model-selection uncertainty'))
                        if self.bid in {'12.4','12.5'}:contrasts.append(self.bootstrap_contrast_record(exp,variant,stream,metric,values,counts,old))
                    sample_stream.flush()
                    print('BOOTSTRAP',self.bid,exp,variant,stream,'2000 employee samples complete; no predictive refits',flush=True)
        sample_stream.flush();os.fsync(sample_stream.fileno());sample_stream.close();self.bind_output('Conditional_Intervals/'+samples_path.name)
        self.intervals=pd.DataFrame(intervals);self.bootstrap_sample_count=sample_count
        self.save_table('Conditional_Intervals/Step4_Phase12_Conditional_Intervals.csv',self.intervals)
        self.save_table('Conditional_Intervals/Step4_Phase12_Bootstrap_Invalid_Records.csv',pd.DataFrame(invalid,columns=['Procedure_ID','Variant','Stream','Repetition','Replicate','Metric','Reason']))
        self.new(directory/'Step4_Phase12_Bootstrap_Design.json',jb(design));self.bind_output('Conditional_Intervals/Step4_Phase12_Bootstrap_Design.json')
        if contrasts:self.save_table('Conditional_Intervals/Step4_Phase12_Matched_Contrasts.csv',pd.DataFrame(contrasts))
        self.interval_status='COMPLETE_VALID_SUPPORT' if self.intervals.CI_Status.eq('OK').all() else 'SUPPORT_REVIEW_PENDING';self.status='COMPLETE_VALIDATED' if self.interval_status=='COMPLETE_VALID_SUPPORT' else 'COMPLETE_UNITS_INTERVAL_SUPPORT_PENDING'
        self.report_checks.append(dict(Check_ID='CONDITIONAL_INTERVALS',Status='PASS' if self.interval_status=='COMPLETE_VALID_SUPPORT' else 'PENDING',Critical=False,Details='Employee-cluster intervals from exactly three matched repetitions; available/invalid support and estimand explicit.'))
        self.save_evidence(with_intervals=True);return self.intervals
    def bootstrap_contrast_record(self,exp,variant,stream,metric,values,counts,original):
        base=original[original.Procedure_ID.eq(exp)&original.Probability_Stream.eq('CALIBRATED')]
        if metric in ['Hypothetical_Cost','Hypothetical_Cost_Per_Employee']:
            ratio=int(variant.split('_')[2]);fn=base[base.Metric.eq('FN')].sort_values('Replicate');fp=base[base.Metric.eq('FP')].sort_values('Replicate');require(len(fn)==len(fp)==2000,'Missing primary cost-reference counts.');reference=ratio*fn.Value.to_numpy(float)+fp.Value.to_numpy(float)
            if metric.endswith('Per_Employee'):reference=reference/(1470 if exp.startswith('IBM_') else 279)
        else:
            b=base[base.Metric.eq(metric)].sort_values('Replicate');require(len(b)==2000,'Missing matched primary bootstrap metric.');reference=b.Value.to_numpy(float)
        diff=values-reference;valid=np.isfinite(diff);count=int(valid.sum());lo,hi=np.quantile(diff[valid],[.025,.975],method='linear') if count>=2 else (None,None)
        point=self.results[self.results.Procedure_ID.eq(exp)&self.results.Variant.eq(variant)&self.results.Probability_Stream.eq(stream)&self.results.Metric.eq(metric)&self.results.Summary_Level.eq('REPETITION_POOLED')]
        if self.bid=='12.4':refpoint=self.results[self.results.Procedure_ID.eq(exp)&self.results.Variant.eq('CALIBRATED_PRIMARY_MCC')&self.results.Metric.eq(metric)&self.results.Summary_Level.eq('REPETITION_POOLED')].Value.to_numpy(float)
        else:refpoint=pd.to_numeric(point.Reference_Primary_Value,errors='coerce').to_numpy(float)
        estimate=float(pd.to_numeric(point.Value,errors='coerce').mean()-np.mean(refpoint)) if len(point)==3 and len(refpoint)==3 and np.isfinite(refpoint).all() else None
        return dict(Branch_ID=self.bid,Procedure_ID=exp,Variant=variant,Probability_Stream=stream,Metric=metric,Contrast='variant minus calibrated primary MCC reference on identical original three repetitions',Point_Estimate_Mean_Pooled_Difference=estimate,Conditional_95_Lower=lo,Conditional_95_Upper=hi,Valid_Paired_Resamples=count,CI_Status='OK' if count==2000 and np.all(counts==3) else 'PENDING_SUPPORT_REVIEW' if count>=2 else 'NOT_ESTIMABLE',Interpretation='Not a hypothesis test, equivalence rule, materiality threshold or primary-winner selection.')
