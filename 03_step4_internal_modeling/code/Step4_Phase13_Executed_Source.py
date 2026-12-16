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

# Phase13 adapter. The complete verified Phase9 source precedes this file byte-for-byte.
# PrimaryRun's modeling methods are inherited unchanged; only the feature specification
# and experiment metadata are varied for the explicitly registered blind procedure.
import copy, base64, zlib
from datetime import date
from html import escape

P13_PINNED = {'Phase14_Evidence_SHA256': '8b6f2ec0ab1ca23dd86f6503700999295869f9741eb69c8b786a490a72411b4b', 'Phase14_Snapshot_SHA256': '3257d804391c614b10f32f7ac44119a378724c0255587859c1735d17d7933832', 'Fairness_Clarification_SHA256': 'ca371927cc563ca8c246d61c23ca6c4d72dae5a521e27364d510f7129e80a360', 'Phase9_Evidence_SHA256': '6561d5d770876fe97c79ffa5b4c10ae011b13a1fd7cac335f6aaf3fd0d522116', 'Phase9_Source_SHA256': 'b6994b2322ce62b5c00d2c5a591d270feeb1d9b0fb2f8e034085fdd30ad46013', 'Phase11_Evidence_SHA256': '88f3a623b5b680f6e7508b96e409c41b998625ee4dc3530fcd1b22bf6f119abf', 'Step3_Implementation': {'notebook_filename': 'Step3_Development_Notebook.ipynb', 'notebook_sha256': 'c329096fc868ef6387bbb88d6f30c6b7c33bdaba8974cae7588e7c676d950d1d', 'cell_index_zero_based': 363, 'cell_source_sha256': '8b9c405b87528f8fbdd771c5dca2043b8c98a6348f40a7271a54ea381ead49be', 'binding_cell_index_zero_based': 359, 'binding_cell_source_sha256': 'b78b0e633f5c25d8c9280ef4ce10e3dc326e1f68e20df3f4ea1a3c357e3bbac2', 'scope': 'Reviewed implementation excerpts supplied with this project; outside the ZIP hash inventory. Feature eligibility remains governed by final package registers.', 'excerpts': {'anonymous_row_id': 'def anonymous_row_id(dataset, original_id):\n    """\n    Reproduce the exact anonymous Row_ID method used when\n    creating the internal model-ready files.\n    """\n\n    value = f"{dataset}|{original_id}"\n\n    digest = hashlib.sha256(\n        value.encode("utf-8")\n    ).hexdigest()[:12].upper()\n\n    return f"{dataset}_ROW_{digest}"', 'create_age_group': 'def create_age_group(age_series):\n    """\n    Create the four prespecified age groups.\n    """\n\n    numeric_age = pd.to_numeric(age_series, errors="raise")\n\n    age_group = pd.cut(\n        numeric_age,\n        bins=[0, 29, 39, 49, np.inf],\n        labels=["18-29", "30-39", "40-49", "50+"],\n        include_lowest=True,\n        right=True,\n    )\n\n    if age_group.isna().any():\n        raise ValueError("Some ages could not be assigned an age group.")\n\n    return age_group.astype(str)', 'standardize_sex_gender': 'def standardize_sex_gender(series):\n    """\n    Standardize IBM Gender and HR Sex to F and M.\n    """\n\n    cleaned = series.astype(str).str.strip().str.lower()\n\n    mapping = {\n        "f": "F",\n        "female": "F",\n        "m": "M",\n        "male": "M",\n    }\n\n    result = cleaned.map(mapping)\n\n    if result.isna().any():\n        unknown = sorted(series[result.isna()].astype(str).unique())\n\n        raise ValueError(\n            f"Unrecognized sex/gender values: {unknown}"\n        )\n\n    return result', 'ibm_protected_assignment': 'ibm_protected = pd.DataFrame({\n    "Row_ID": ibm_core["Row_ID"],\n    "Age": pd.to_numeric(ibm_core["Age"], errors="raise"),\n    "Age_Group": create_age_group(ibm_core["Age"]),\n    "Sex_Gender_Category": standardize_sex_gender(\n        ibm_core["Gender"]\n    ),\n    "Attrition": pd.to_numeric(\n        ibm_core["Attrition"],\n        errors="raise"\n    ).astype(int),\n})', 'create_hr_protected': 'def create_hr_protected(core, name):\n    required_columns = [\n        "Row_ID",\n        "Age_At_Reference",\n        "Sex",\n        "Attrition",\n    ]\n\n    missing_columns = [\n        column\n        for column in required_columns\n        if column not in core.columns\n    ]\n\n    if missing_columns:\n        raise ValueError(\n            f"{name} Core is missing: {missing_columns}"\n        )\n\n    protected = pd.DataFrame({\n        "Row_ID": core["Row_ID"],\n        # Rename to Age so all four protected files\n        # have a consistent structure.\n        "Age": pd.to_numeric(\n            core["Age_At_Reference"],\n            errors="raise",\n        ),\n        "Age_Group": create_age_group(\n            core["Age_At_Reference"]\n        ),\n        "Sex_Gender_Category": standardize_sex_gender(\n            core["Sex"]\n        ),\n        "Attrition": pd.to_numeric(\n            core["Attrition"],\n            errors="raise",\n        ).astype(int),\n    })\n\n    protected = protected.merge(\n        hr_exploratory_lookup,\n        on="Row_ID",\n        how="left",\n        validate="one_to_one",\n        sort=False,\n    )\n\n    # Restore the original Core row order after merging.\n    protected = (\n        protected\n        .set_index("Row_ID")\n        .loc[core["Row_ID"]]\n        .reset_index()\n    )\n\n    # Final column order\n    protected = protected[\n        [\n            "Row_ID",\n            "Age",\n            "Age_Group",\n            "Sex_Gender_Category",\n            "RaceDesc",\n            "HispanicLatino",\n            "CitizenDesc",\n            "Attrition",\n        ]\n    ]\n\n    return protected', 'employee_ID_binding_311': 'ibm_master.insert(\n    0,\n    "Row_ID",\n    ibm_target["EmployeeNumber"].map(\n        lambda value: anonymous_row_id("IBM", value)\n    ),\n)', 'employee_ID_binding_374': 'hr_original["Row_ID"] = hr_original["EmpID"].map(\n    lambda value: anonymous_row_id("HR", value)\n)'}, 'schemas': {'IBM': ['Row_ID', 'Age', 'Age_Group', 'Sex_Gender_Category', 'Attrition'], 'HR': ['Row_ID', 'Age', 'Age_Group', 'Sex_Gender_Category', 'RaceDesc', 'HispanicLatino', 'CitizenDesc', 'Attrition']}, 'generation_rule': 'SHA-256 of UTF-8 dataset|original_id; first 12 hexadecimal characters, uppercase; prefix dataset_ROW_. IBM uses EmployeeNumber and HR uses EmpID. Original identifiers are omitted from active files. This documents pseudonymous linkage, not a guarantee of irreversible anonymization.'}, 'Bootstrap_Weights': {'HR_Primary': {'Path': '/content/drive/MyDrive/Step4_Project/12_results/PHASE10_20261026T162039664509_2599dc02/Bootstrap/HR_Primary_Employee_Frequencies.npz', 'SHA256': '03bb4e44f14d6c554ae43ec2cb3da929e188e06a53d2a3e96449a5d4020a77ce', 'N': 279}, 'IBM': {'Path': '/content/drive/MyDrive/Step4_Project/12_results/PHASE10_20261026T162039664509_2599dc02/Bootstrap/IBM_Employee_Frequencies.npz', 'SHA256': 'b310c0128aa2e82bcb1e70ac28f134d929e7bc3ac9b9144b124bd3c2cb77022c', 'N': 1470}}, 'Receipt_Lineage_Closure': {'Status': 'PASS_RECEIPTS_AND_LOCAL_BOUND_ARTIFACTS', 'Verified_Date': '2026-10-28', 'Phase4_Receipt_SHA256': '5bb735960191312daeab967ddd65114aa2d24ae1a256b9c75a7979502d40fa00', 'Phase5_Receipt_SHA256': '0144137a01be3f2238f2315ca7ba2780aef4900eb083e52e15f1b0af9c191eb3', 'Both_Receipt_Bytes_Match_Previously_Recorded_Execution_Hashes': True, 'Source_Plan_SHA256': '757a7ab76c246a3365ed40a86fdecb2cbef9086b83b336d9a7d2b6f5df0eb2de', 'Frozen_Plan_SHA256': '86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33', 'Phase5_Binds_Exact_Phase4_Receipt': True, 'Phase5_Binds_Exact_Frozen_Plan': True, 'Register_Checks': [{'Register': 'Step4_Experiment_Register.csv', 'SHA256': '9645218c5b45cdd3377c1dbe41d1d5c56c2af1a8c3c7b38ee41e658a54cbcb47', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Experiment_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Experiment_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Hyperparameter_Search_Register.csv', 'SHA256': 'bcdc66e871cdb1c8b8b7672c5edd82743dc04cac5b3238c4dcf328d783e3a864', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Hyperparameter_Search_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Hyperparameter_Search_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Random_Seed_Register.csv', 'SHA256': '841347301106fb2cb395a45218109e4eec907e3c4473eb28db949a4a1bc81aef', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Random_Seed_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Random_Seed_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Change_and_Deviation_Register.csv', 'SHA256': 'dece10d51688e33231d2b362b062a89e226c32e9dd5c0d034dc496e10595b971', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Change_and_Deviation_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Change_and_Deviation_Register.csv'], 'Local_Bytes_Checked': True}], 'Historical_Freeze_Record_Confirms_Transition': True, 'Previous_v1_Receipt_Missing_Status': 'SUPERSEDED_BY_THIS_ADDENDUM; v1 preserved unchanged', 'HR_Block_Correction': 'Reconciled in v1; copied unchanged into v2', 'Remaining_Limits': ['No fresh live Drive audit of full fold/input/environment files absent locally.', 'Final October5 full Step3 package inventory/hash-list not reacquired. Relevant HR input bytes already match executed Phase9 input.', 'No new implementation or branch-specific runtime checks performed; this closure does not enable training.'], 'Training_Repeated': False, 'Historical_Records_Altered': False}}
P13_PRINCIPALS = {'IBM':'IBM_Extended_LR_PRIMARY','HR_Primary':'HR_Primary_Core_LR_PRIMARY'}
P13_INPUTS = {'IBM':'IBM_Extended','HR_Primary':'HR_Primary_Core'}
P13_REMOVALS = {'IBM':['Age','Gender'],'HR_Primary':['Age_At_Reference','Sex']}
P13_ATTRIBUTES = ['Sex_Gender_Category','Age_Group']
P13_EXTRA = ['RaceDesc','HispanicLatino','CitizenDesc']
P13_METRICS = ['Outcome_Prevalence','TP','FP','TN','FN','Selection_Rate','Recall','False_Positive_Rate','Precision','Specificity','Balanced_Accuracy','Average_Precision','Brier_Score']
P13_DISPARITIES = {'Selection_Rate_Difference':'Selection_Rate','Selection_Rate_Ratio':'Selection_Rate','True_Positive_Rate_Difference':'Recall','False_Positive_Rate_Difference':'False_Positive_Rate','Precision_Difference':'Precision'}

def p13_safe(table): return json.loads(table.to_json(orient='records',double_precision=15))
def p13_token(): return datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8]
def p13_tier(pos,neg):
    if min(pos,neg)<10:return 'COUNTS_ONLY'
    if min(pos,neg)<20:return 'STRONG_INSTABILITY_WARNING'
    return 'EXPLORATORY_WITH_UNCERTAINTY'

def p13_frequency_metrics(y,p,c,weights):
    """Frequency-weighted empirical estimates; ties in AP use score endpoints.
    Weights duplicate employees, never treat repetitions as new employees.
    Undefined denominators yield NaN, except the frozen precision zero_division=0 rule.
    """
    y=np.asarray(y,int);p=np.asarray(p,float);c=np.asarray(c,int)
    W=np.atleast_2d(np.asarray(weights,float));n=W.sum(1);pos=W@y;neg=n-pos
    def divide(a,b):return np.divide(a,b,out=np.full(np.broadcast_shapes(np.shape(a),np.shape(b)),np.nan),where=b!=0)
    tp=W@((y==1)&(c==1));fp=W@((y==0)&(c==1));tn=W@((y==0)&(c==0));fn=W@((y==1)&(c==0))
    recall=divide(tp,pos);spec=divide(tn,neg)
    order=np.argsort(-p,kind='stable');ys=y[order];ends=np.r_[np.flatnonzero(np.diff(p[order])),len(p)-1]
    acc_tp=np.cumsum(W[:,order]*ys,axis=1)[:,ends];acc_n=np.cumsum(W[:,order],axis=1)[:,ends]
    precision_at_end=np.divide(acc_tp,acc_n,out=np.zeros_like(acc_tp),where=acc_n>0)
    ap=divide((np.diff(np.c_[np.zeros(len(W)),acc_tp],axis=1)*precision_at_end).sum(1),pos)
    # Frozen project undefined-value policy: AP requires both observed classes.
    ap[(pos==0)|(neg==0)]=np.nan
    precision=divide(tp,tp+fp);precision[(tp+fp==0)&(n>0)]=0.
    return dict(Outcome_Prevalence=divide(pos,n),TP=tp,FP=fp,TN=tn,FN=fn,
        Selection_Rate=divide(tp+fp,n),Recall=recall,False_Positive_Rate=divide(fp,neg),
        Precision=precision,Specificity=spec,Balanced_Accuracy=(recall+spec)/2,
        Average_Precision=ap,Brier_Score=divide(W@((p-y)**2),n))

def p13_mean_available(values):
    a=np.asarray(values,float);count=np.isfinite(a).sum(0)
    return np.divide(np.nansum(a,axis=0),count,out=np.full(a.shape[1:],np.nan),where=count>0),count

def p13_contrast(a,b,ratio=False):
    a=np.asarray(a,float);b=np.asarray(b,float)
    if not ratio:return a-b
    return np.divide(a,b,out=np.full(np.broadcast_shapes(a.shape,b.shape),np.nan),where=b!=0)

class FairnessRun(PrimaryRun):
    def __init__(self,config,source_path,source_sha):
        self.config=copy.deepcopy(config);self.root=Path(config['PROJECT_DIR']).resolve()
        self.source_path=Path(source_path).resolve();self.source_sha=source_sha
        require(file_sha(self.source_path)==source_sha,'Executed Phase13 source hash mismatch')
        self.run=self.source_path.parent;require(self.run.parent==(self.root/'11_fairness').resolve(),'Run must be directly under 11_fairness')
        self.sources={str(self.source_path):source_sha};self.checks=[];self.outputs={};self.data={};self.contexts={};self.experiments=[];self.profiles=[]
        self.logs={'runtime':[],'warnings':[],'audit':[]};self.active={};self.environment=software();self.clar02_confirmed=False
        self.principal_experiments={};self.reference_cache={};self.aware={};self.protected={};self.catalogs={};self.blind_experiments={}
        self.ready_cohorts={c:False for c in P13_PRINCIPALS};self.scope=None;self.last_report=None
        self.new(self.run/'Configuration.json',jb({k:v for k,v in self.config.items() if k!='EXISTING_RUN_DIR'}))
        self.new(self.run/'Pinned_Authorities.json',jb(P13_PINNED))
        self.new(self.run/'Environment.json',jb(self.environment))
    def p13_write(self,path,raw):
        self.new(path,raw);p=Path(path);self.outputs[str(p.relative_to(self.run))]={'Path':str(p),'SHA256':file_sha(p)};return p
    def checked(self,value,expected=None):
        p=self.path(value)
        if str(p) in self.sources:
            if expected is not None:require(self.sources[str(p)]==expected,'Conflicting recorded source identity: '+str(p))
            return p
        if p.is_file() and p.stat().st_size>20*1024**2:print('HASH CHECK',p.name,flush=True)
        return super().checked(p,expected)
    def anchored_json(self,path,expected):return json.loads(self.checked(path,expected).read_text(encoding='utf-8-sig'))
    def check13(self,key,fn,cohort='BOTH'):
        try:detail=fn();status='PASS'
        except Exception as exc:detail=type(exc).__name__+': '+str(exc);status='BLOCKED'
        self.checks.append(dict(Check_ID=key,Cohort=cohort,Status=status,Details=str(detail)))
        print(key,status,str(detail)[:320],flush=True);return status=='PASS'
    def bind_outputs(self,e,key):
        for entry in e[key].values():self.checked(entry.get('Path',entry.get('path')),entry.get('SHA256',entry.get('sha256')))
    def selections(self):
        self.e14=self.anchored_json(self.config['PHASE14_EVIDENCE_PATH'],P13_PINNED['Phase14_Evidence_SHA256'])
        require(self.e14['Status']=='COMPLETE_RECORDED_INTERNAL_SELECTION','Phase14 selections not finalized')
        require(self.e14['Evidence_Snapshot_SHA256']==P13_PINNED['Phase14_Snapshot_SHA256'],'Phase14 evidence snapshot differs')
        report=self.path(self.e14['Report_Directory']);out=self.e14['Output_Files']
        def artifact(name):
            entries=[v for v in out.values() if self.path(v['Path'])==report/name]
            require(len(entries)==1,'Missing unique current report artifact: '+name)
            return self.checked(entries[0]['Path'],entries[0]['SHA256'])
        register=read_csv(artifact('Step4_Final_Model_Selection_Register.csv'))
        require(len(register)==2 and register.Cohort.is_unique and register.Status.eq('FINAL_RECORDED').all(),'Phase14 register not final')
        for cohort,procedure in P13_PRINCIPALS.items():
            row=register[register.Cohort.eq(cohort)];require(len(row)==1 and row.iloc[0].Hierarchy_Selected_Procedure==procedure,'Principal selection conflict: '+cohort)
        self.d14=json.loads(artifact('Step4_Phase14_Researcher_Decision_Recorded.json').read_text())
        require(all(self.d14[c]['Selected_Procedure_ID']==p for c,p in P13_PRINCIPALS.items()),'Decision/register conflict')
        v=read_csv(artifact('Step4_Phase14_Verification.csv'));require(v.Status.eq('PASS').all(),'Phase14 verification has unresolved rows')
        artifact('Step4_Model_Selection_Report.html')
        clarification=self.anchored_json(self.config['FAIRNESS_CLARIFICATION_PATH'],P13_PINNED['Fairness_Clarification_SHA256'])
        require(clarification['Original_Evidence_SHA256']==P13_PINNED['Phase14_Evidence_SHA256'] and clarification['Principal_Decisions_Unchanged'] is True,'Fairness addendum binding differs')
        return 'Both finalized principal procedures and dated decisions verified; historical fairness metadata preserved with its separate clarification.'
    def primary_authority(self):
        self.e9=self.anchored_json(self.config['PHASE9_EVIDENCE_PATH'],P13_PINNED['Phase9_Evidence_SHA256'])
        require(self.e9['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE' and self.e9['All_Phase9_Validation_Passed'] is True and self.e9['Completed_Outer_Evaluations']==300,'Phase9 suite not validated complete')
        require(all(x['Status']=='PASS' for x in self.e9['Readiness_Checks'] if x['Critical']),'Primary critical check failed')
        require(self.e9['Executed_Source']['Recorded_Before_Fitting'] is True,'Missing source-before-fit binding')
        source=self.checked(self.e9['Executed_Source']['Path'],P13_PINNED['Phase9_Source_SHA256'])
        require(self.source_path.read_bytes().startswith(source.read_bytes()),'Modeling code is not the exact original Phase9 source prefix')
        for path,h in self.e9['Source_Paths_And_Hashes'].items():self.checked(path,h)
        self.bind_outputs(self.e9,'Output_Files')
        for output in ['Step4_Primary_Verification.csv','Step4_Primary_Experiment_Status.csv']:
            t=read_csv(self.path(self.e9['Output_Files'][output]['Path']))
            require(t.Status.eq('PASS' if 'Verification' in output else 'COMPLETE').all(),'Primary validation incomplete: '+output)
            if 'Experiment_Status' in output:require(len(t)==20 and t.Experiment_ID.is_unique and t.Validated_Outer_Evaluations.map(integer).eq(15).all(),'Primary suite evaluation counts differ')
        # Original PrimaryRun authority checks bind the exact historical plan and receipts.
        PrimaryRun.authorities(self);PrimaryRun.clarification02(self)
        closure=P13_PINNED['Receipt_Lineage_Closure']
        require(self.p4['Source_Plan_SHA256']==closure['Source_Plan_SHA256'] and self.p4['Frozen_Plan_SHA256']==closure['Frozen_Plan_SHA256'],'Source/frozen plan lineage conflict')
        require(file_sha(self.config['PHASE4_RECEIPT_PATH'])==closure['Phase4_Receipt_SHA256'] and file_sha(self.config['PHASE5_RECEIPT_PATH'])==closure['Phase5_Receipt_SHA256'],'Receipt lineage differs')
        self.new(self.run/'Historical_Plan_Lineage.json',jb(closure))
        text=doc_text(self.plan)
        require(all(s in text for s in ['2,000 employee-level','bootstrap = 9000','fairness-blind','three for main analyses']),'Exact plan does not support proposed bootstrap/schedule')
        self.new(self.run/'Governing_Plan_Readback.txt',text.encode())
        PrimaryRun.inputs_and_registers(self);PrimaryRun.folds(self)
        require(read_csv(self.frozen['seeds']).set_index('seed_id').loc['BOOTSTRAP','seed']=='9000','Bootstrap seed differs')
        self.primary_predictions=pd.read_csv(self.path(self.e9['Output_Files']['Step4_Primary_Experiment_Predictions.csv']['Path']),float_precision='round_trip',keep_default_na=False)
        self.principal_experiments={c:next(x for x in self.experiments if x['Experiment_ID']==p) for c,p in P13_PRINCIPALS.items()}
        return 'Exact primary source, complete report, historical plan lineage, frozen registers and all nested folds verified. Main repetitions 1â€“3/42,142,242 retained.'
    def step3_rules(self):
        spec=P13_PINNED['Step3_Implementation'];p=self.checked(self.config['STEP3_NOTEBOOK_PATH'],spec['notebook_sha256'])
        nb=json.loads(p.read_text(encoding='utf-8-sig'));cell=''.join(nb['cells'][spec['cell_index_zero_based']]['source'])
        require(sha(cell.encode())==spec['cell_source_sha256'],'Documented protected-generation cell changed')
        tree=ast.parse(cell)
        for name in ['create_age_group','standardize_sex_gender']:
            node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            require(ast.dump(node,include_attributes=False)==ast.dump(ast.parse(spec['excerpts'][name]).body[0],include_attributes=False),'Protected generation rule differs: '+name)
        # Execute only the two AST-verified pure functions, never any notebook cell.
        env={'pd':pd,'np':np};exec(compile('\n\n'.join(spec['excerpts'][x] for x in ['create_age_group','standardize_sex_gender']),str(p)+'::reviewed_functions','exec'),env)
        self.age_group=env['create_age_group'];self.sex_group=env['standardize_sex_gender']
        return 'Actual Step3 notebook and exact age/sex normalization function ASTs verified. Existing age groups retained; no new cutoffs.'
    def protected_alignment(self,c):
        spec=self.data[P13_INPUTS[c]];manifest=read_csv(self.frozen['inputs'])
        rows=manifest[manifest.Input_ID.eq(c+'_Protected')]
        require(len(rows)==1,'Missing protected input in receipt-bound input manifest: '+c+'_Protected')
        row=rows.iloc[0];require(row.Verification_Status=='VERIFIED','Protected source not verified')
        require(row.Dataset==spec['domain'] and row.Target_Version==spec['target'],'Protected manifest cohort/target version differs from selected procedure')
        path=self.checked(self.config['PROTECTED_PATHS'][c],row.SHA256)
        require(path==self.path(row.Relative_Path),'Configured protected path differs from frozen manifest')
        a=read_csv(path);require(a.Row_ID.is_unique and a.Row_ID.str.strip().ne('').all(),'Duplicate/empty protected identifiers')
        require(a.columns.tolist()==P13_PINNED['Step3_Implementation']['schemas'][spec['domain']],'Protected schema differs from verified generation specification')
        require(set(a.Row_ID)==set(spec['y'].index),'Protected population differs from selected procedure')
        required=['Age','Age_Group','Sex_Gender_Category','Attrition']+(P13_EXTRA if c=='HR_Primary' else [])
        require(set(required)<=set(a),'Protected columns missing: '+str(set(required)-set(a)))
        missing=[]
        for col in required:
            for _,r in a[a[col].str.strip().eq('')].iterrows():missing.append(dict(Cohort=c,Row_ID=r.Row_ID,Attribute=col,Issue='MISSING_PROTECTED_VALUE'))
        self.p13_write(self.run/'Audits'/(c+'_Protected_Missingness.csv'),cb(pd.DataFrame(missing,columns=['Cohort','Row_ID','Attribute','Issue'])))
        require(not missing,'Unexpected protected missing values; see protected missingness audit. No rows dropped.')
        b=a.set_index('Row_ID').loc[spec['y'].index]
        require(np.array_equal(b.Attrition.to_numpy(int),spec['y'].to_numpy()),'Protected Primary target mismatch')
        agecol,sexcol=P13_REMOVALS[c]
        require(np.array_equal(pd.to_numeric(b.Age).to_numpy(),pd.to_numeric(spec['frame'][agecol]).to_numpy()),'Protected age does not match selected X')
        require(np.array_equal(b.Sex_Gender_Category.to_numpy(),self.sex_group(spec['frame'][sexcol]).to_numpy()),'Protected sex normalization mismatch')
        require(np.array_equal(b.Age_Group.to_numpy(),self.age_group(b.Age).to_numpy()),'Existing protected age groups differ from verified rule')
        self.protected[c]=a
        p=self.primary_predictions[self.primary_predictions.Experiment_ID.eq(P13_PRINCIPALS[c])].copy()
        self.validate_prediction_panel(p,c,'AWARE')
        joined=p.merge(a,on='Row_ID',how='left',validate='many_to_one',indicator=True,suffixes=('','_Protected'))
        require(len(joined)==len(p) and joined._merge.eq('both').all(),'Incomplete or multiplicative protected join')
        require(np.array_equal(joined.Observed_Target.to_numpy(int),joined.Attrition.to_numpy(int)),'Joined protected target mismatch')
        self.aware[c]=p
        return f'{c}: protected one-to-one employees, complete many-to-one OOF join, age/sex/target alignment verified. No subgroup results examined.'
    def validate_prediction_panel(self,p,c,branch):
        require(len(p)>0 and not p.duplicated(['Repetition','Row_ID']).any(),'Incomplete/duplicate prediction keys')
        spec=self.data[P13_INPUTS[c]];ids=spec['y'].index
        require(set(p.Repetition.astype(int))=={1,2,3} and len(p)==3*len(ids),'Three-repetition held-out coverage differs')
        require(p.Dataset.eq(spec['domain']).all() and p.Target_Version.eq(spec['target']).all() and p.Configuration.eq(spec['configuration']).all(),'Prediction cohort/target/configuration mismatch')
        for context in self.contexts[c]:
            g=p[p.Split_ID.eq(context['split'])]
            require(len(g)==len(context['test']) and set(g.Row_ID)==set(context['test']),'Prediction outer membership differs')
            require(g.Repetition.astype(int).eq(context['r']).all() and g.Outer_Fold.astype(int).eq(context['f']).all(),'Prediction context mismatch')
            require(g.Outer_Seed.astype(int).eq(OUTER_SEEDS[context['r']]).all(),'Prediction outer seed mismatch')
        for _,g in p.groupby('Repetition'):
            require(set(g.Row_ID)==set(ids),'Missing held-out employee')
            require(np.array_equal(g.Observed_Target.to_numpy(int),spec['y'].loc[g.Row_ID].to_numpy()),'Observed prediction targets differ')
        for col in ['Calibrated_Probability','Uncalibrated_Probability']:
            values=p[col].to_numpy(float);require(np.isfinite(values).all() and ((values>=0)&(values<=1)).all(),'Invalid probability')
        require(np.isfinite(p.Selected_Threshold.to_numpy(float)).all(),'Invalid threshold')
        require(np.array_equal(p.Predicted_Class.to_numpy(int),(p.Calibrated_Probability.to_numpy(float)>=p.Selected_Threshold.to_numpy(float)).astype(int)),'Saved class/threshold mismatch')
        require(p.groupby('Split_ID').Selected_Threshold.nunique().eq(1).all(),'More than one threshold per outer evaluation')
    def read_tables(self,receipt):
        e=json.loads(Path(receipt).read_text());tables={}
        for name,entry in e['Outputs'].items():
            require(self.path(entry['Path']).is_relative_to(Path(receipt).resolve().parent),'Unit output escapes its checkpoint folder')
            path=self.checked(entry['Path'],entry['SHA256']);t=pd.read_csv(path,float_precision='round_trip')
            # Preserve literal N/A status rather than pandas' NA-token conversion.
            if 'Status' in t:
                literal=pd.read_csv(path,usecols=['Status'],dtype=str,keep_default_na=False)
                t['Status']=literal.Status
            tables[name]=t
        return e,tables
    def reference_unit(self,c,context):
        key=(c,context['split'])
        if key in self.reference_cache:return self.reference_cache[key]
        exp=self.principal_experiments[c];folder=self.path(self.config['PHASE9_RUN_DIR']);identity=self.checked(folder/'Fitting_Identity.json')
        catalog_path=self.checked(folder/'Candidate_Catalogs'/(c+'_LR_'+context['split']+'.json'))
        entry=json.loads(catalog_path.read_text());require(entry['Fitting_Identity_SHA256']==file_sha(identity),'Primary catalog fitting identity differs')
        require(sha(jb(entry['Candidates']))==entry['Candidate_List_SHA256'],'Primary candidate hash mismatch')
        require(entry['Candidates']==catalog(exp['Dataset'],'LR',context['seeds']['CANDIDATE_SAMPLING']['value']),'Saved primary LR candidates differ from frozen register')
        cat={'rows':entry['Candidates'],'sha':file_sha(catalog_path),'path':catalog_path}
        receipt=self.checked(folder/'Units'/(exp['Experiment_ID']+'__'+context['split'])/'Complete.json')
        record,tables=self.read_tables(receipt)
        require(record['Status']=='VALIDATED_COMPLETE' and record['Catalog_SHA256']==cat['sha'] and record['Fitting_Identity_SHA256']==file_sha(identity),'Primary unit receipt differs')
        require(record['Unit_ID']==exp['Experiment_ID']+'__'+context['split'],'Primary unit identifier differs')
        for entry in record.get('Auxiliary_Files',[]):
            require(self.path(entry['Path']).is_relative_to(receipt.parent),'Primary unit auxiliary artifact escapes checkpoint')
            self.checked(entry['Path'],entry['SHA256'])
        PrimaryRun.validate_tables(self,tables,exp,context,cat)
        expected=self.aware[c][self.aware[c].Split_ID.eq(context['split'])].sort_values('Row_ID').reset_index(drop=True)
        observed=tables['predictions'].sort_values('Row_ID').reset_index(drop=True)
        require(expected.columns.equals(observed.columns),'Primary unit/report columns differ')
        pd.testing.assert_frame_equal(expected,observed,check_dtype=False,check_exact=False,atol=1e-12,rtol=1e-12)
        self.reference_cache[key]=(cat,tables)
        return cat,tables
    def reference_audit(self,c):
        for context in self.contexts[c]:
            self.reference_unit(c,context);print('AWARE VERIFIED',c,context['split'],flush=True)
        return '15 existing aware units revalidated: candidate ranking, calibration OOF, MCC threshold, guarded fit partitions and metrics. No fitting.'
    def environment_gate(self):
        old=self.e9['Software'];packages=['numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl']
        differences={p:(old[p],self.environment[p]) for p in packages if old[p]!=self.environment[p]}
        require(not differences,'Restore applicable LR packages: '+repr(differences))
        if old['Python']!=self.environment['Python']:
            decision=self.config.get('PYTHON_PATCH_DECISION')
            require(decision is not None,'Python differs: '+old['Python']+' -> '+self.environment['Python']+'. Record an explicit compatibility decision; no automatic environment relaxation.')
            require(decision['Historical']==old['Python'] and decision['Current']==self.environment['Python'],'Python transition differs from recorded decision')
            require(decision['Decision_Maker']=='Hawraa Slaiman' and date.fromisoformat(decision['Decision_Date'])<=datetime.now(TZ).date() and decision.get('Accept_Conditional_Reproducibility_Limit') is True,'Incomplete Python patch decision')
            require(tuple(old['Python'].split('.')[:2])==tuple(self.environment['Python'].split('.')[:2]),'Only patch-level compatibility can be recorded here')
        from sklearn.calibration import CalibratedClassifierCV
        require('ensemble' in inspect.signature(CalibratedClassifierCV).parameters,'Unsupported calibration API')
        return 'Exact applicable LR numerical/model packages; Python exact or explicitly recorded patch decision. No unrelated CatBoost requirement.'
    def scope_prepare(self):
        decision=copy.deepcopy(self.config['SCOPE_DECISION'])
        require(decision['Decision_Maker']=='Hawraa Slaiman' and date.fromisoformat(decision['Decision_Date'])<=datetime.now(TZ).date(),'Scope date/name required')
        require(decision['Repetitions']==[1,2,3] and decision['Outer_Seeds']==[42,142,242],'Scope/frozen main schedule conflict')
        require(decision['Selected_Procedures']==P13_PRINCIPALS,'Scope principal identities differ')
        refs=decision['References'];require(refs=={'Sex_Gender_Category':'M','Age_Group':'30-39'},'Reference choices differ from explicit confirmation; record a new scope version before results if changing them')
        require(decision['Difference_Direction']=='SUBGROUP_MINUS_REFERENCE' and decision['Branch_Change_Direction']=='BLIND_MINUS_AWARE','Disparity direction unresolved')
        attributes={c:P13_ATTRIBUTES+(P13_EXTRA if c=='HR_Primary' else []) for c in P13_PRINCIPALS}
        decision.update(Attributes=attributes,HR_Exploratory_References=self.config.get('HR_EXPLORATORY_REFERENCES',{}),
            Planned_Outputs=['Step4_Fairness_Scope_Register.csv','Step4_Fairness_Subgroup_Counts.csv','Step4_Fairness_Blind_Predictions.csv','Step4_Fairness_Results.csv','Step4_Fairness_Disparities.csv','Step4_Fairness_Aware_Blind_Comparison.csv','Step4_Fairness_Verification.csv','Step4_Phase13_Run_Evidence.json','Step4_Fairness_Report.html','Step4_Fairness_By_Repetition.csv','Step4_Fairness_By_Outer_Fold.csv','Step4_Fairness_Disparity_Availability.csv','Step4_Fairness_Repetition_Contrasts.csv','Versioned_Phase14_Fairness_Supplement'],
            Bootstrap={'N':2000,'Seed':9000,'Method':'Whole-cohort employee resampling; frequency weights preserve all three repetitions; matched branch and group samples; percentile 2.5/97.5; linear quantiles','Estimand':'Mean available planned repetition-pooled metric; contrasts computed within repetition before averaging','Eligibility':'Original unique employee outcome counts determine reportability; invalid metric denominators in resamples are logged','Support_Status':'OK only if all 2000 resamples retain all three repetitions; otherwise pending support review, no invented adequacy cutoff'},
            No_Group_Specific_Thresholds=True,No_Selection_Changes=True,Supervisor_Approval_Claimed=False,
            New_Blind_Outer_Evaluations=30,Reused_Aware_Outer_Evaluations=30,Phase11_Policy='Relevant five-repetition provenance inspected separately; only original common 1â€“3 repetitions enter matched fairness estimates.')
        for c in self.protected:
            for a,ref in refs.items():require(ref in set(self.protected[c][a]),'Chosen reference label absent: '+c+' '+a+' '+ref)
            selected=self.data[P13_INPUTS[c]]['features'];require(set(P13_REMOVALS[c])<=set(selected),'Approved direct protected predictor missing')
            direct=set(selected)&{'Age','Gender','Age_At_Reference','Sex','Age_Group','Sex_Gender_Category'}
            approved=set(P13_REMOVALS[c]);require(direct==approved,'Unresolved additional direct protected representation: '+repr(direct-approved))
        self.scope=decision;self.scope_sha=sha(jb(decision))
        self.p13_write(self.run/'Execution_Scope_Confirmed.json',jb(decision))
        rows=[]
        for c,p in P13_PRINCIPALS.items():
            for attr in attributes[c]:rows.append(dict(Cohort=c,Procedure_ID=p,Configuration=self.data[P13_INPUTS[c]]['configuration'] if P13_INPUTS[c] in self.data else '',Attribute=attr,Reference_Group=refs.get(attr,decision['HR_Exploratory_References'].get(attr,'')),Disparities_Status='CONFIGURED' if attr in refs or decision['HR_Exploratory_References'].get(attr) else 'REFERENCE_NOT_RECORDED; counts and subgroup metrics only',Repetitions='1;2;3',Outer_Seeds='42;142;242',Aware_Evaluations=15,Blind_Evaluations=15,Decision_Maker=decision['Decision_Maker'],Decision_Date=decision['Decision_Date'],Scope_SHA256=self.scope_sha))
        self.p13_write(self.run/'Step4_Fairness_Scope_Register.csv',cb(pd.DataFrame(rows)))
        return 'Dated scope saved before subgroup calculations or blind fitting. Primary references M / 30â€“39; HR-only unrecorded reference directions remain explicit.'
    def phase11_context(self):
        e=self.anchored_json(self.config['PHASE11_EVIDENCE_PATH'],P13_PINNED['Phase11_Evidence_SHA256'])
        require(e['Status']=='COMPLETE_VALIDATED_SHORTLIST_STABILITY_WITH_INTERVALS','Phase11 evidence incomplete')
        entries=[(name,v) for name,v in e['Outputs'].items() if name.endswith('Predictions.csv')]
        require(entries,'Phase11 prediction provenance missing')
        for _,entry in entries:self.checked(entry['Path'],entry['SHA256'])
        return 'Phase11 saved prediction identity inspected for provenance only. No five-versus-three matched comparison.'
    def readiness13(self):
        self.checks=[]
        select=self.check13('FINAL_PHASE14_IDENTITIES',self.selections)
        primary=self.check13('PRIMARY_AUTHORITIES_FOLDS_AND_LINEAGE',self.primary_authority)
        rules=self.check13('VERIFIED_PROTECTED_GENERATION_RULES',self.step3_rules)
        if primary:self.check13('PHASE11_PROVENANCE_ONLY',self.phase11_context)
        env=self.check13('APPLICABLE_LR_ENVIRONMENT',self.environment_gate) if primary else False
        for c in P13_PRINCIPALS:
            aligned=self.check13('PROTECTED_ALIGNMENT_'+c,lambda c=c:self.protected_alignment(c),c) if primary and rules else False
            reference=self.check13('SAVED_AWARE_UNIT_AUDIT_'+c,lambda c=c:self.reference_audit(c),c) if aligned else False
            self.ready_cohorts[c]=bool(select and primary and rules and reference)
        scope=self.check13('PROSPECTIVE_EXECUTION_SCOPE',self.scope_prepare) if primary else False
        if env and self.environment['Python']!=self.e9['Software']['Python'] and not all(self.ready_cohorts.values()):
            env=False
            self.checks.append(dict(Check_ID='PYTHON_PATCH_ALL_30_REFERENCE_UNITS',Cohort='BOTH',Status='BLOCKED',Details='The confirmed Python patch exception requires all 30 selected aware units to pass revalidation before either blind launch.'))
        self.environment_ready=env;self.scope_ready=scope
        self.model_sources=dict(self.sources)
        self.new(self.run/'Readiness_Source_Identity.json',jb(self.model_sources))
        self.p13_write(self.run/'Audits'/('Readiness_'+p13_token()+'.csv'),cb(pd.DataFrame(self.checks)))
        rows=[]
        for c,p in P13_PRINCIPALS.items():rows.append(dict(Cohort=c,Procedure_ID=p,Repetitions='1;2;3',Seeds='42;142;242',Aware_Required=15,Blind_Required=15,Audit_Readiness='READY' if self.ready_cohorts[c] and scope else 'BLOCKED',Blind_Readiness='READY' if self.ready_cohorts[c] and scope and env else 'BLOCKED'))
        self.readiness_table=pd.DataFrame(rows);return self.readiness_table
    def blind_prepare(self,c):
        require(self.ready_cohorts[c] and self.scope_ready,'Readiness/scope blocked: '+c)
        if c in self.blind_experiments:return self.blind_experiments[c]
        source=self.data[P13_INPUTS[c]];key=P13_INPUTS[c]+'__P13_BLIND';data=copy.deepcopy(source)
        data['features']=[x for x in source['features'] if x not in P13_REMOVALS[c]]
        data['profile']={k:[x for x in v if x in data['features']] for k,v in source['profile'].items()}
        require(len(data['features'])==len(source['features'])-2 and not set(P13_REMOVALS[c])&set(data['features']),'Blind removals failed')
        require(not set(['Row_ID','Attrition']+P13_EXTRA+P13_ATTRIBUTES)&set(data['features']),'Protected-file-only fields leaked into X')
        self.data[key]=data;exp=copy.deepcopy(self.principal_experiments[c]);exp.update(Input_ID=key,Experiment_ID=P13_PRINCIPALS[c]+'__P13_BLIND',Fairness_Branch='BLIND')
        self.blind_experiments[c]=exp
        identity={'Scope_SHA256':self.scope_sha,'Executed_Source_SHA256':self.source_sha,'Primary_Source_SHA256':P13_PINNED['Phase9_Source_SHA256'],'Sources':self.model_sources,'Environment':self.environment,'Cohort':c,'Experiment':exp,'Aware_Predictors':source['features'],'Blind_Predictors':data['features'],'Removed':P13_REMOVALS[c]}
        path=self.run/'Blind_Identities'/(c+'.json');self.p13_write(path,jb(identity));self.blind_identity=getattr(self,'blind_identity',{});self.blind_identity[c]=file_sha(path)
        for ctx in self.contexts[c]:
            cat,_=self.reference_unit(c,ctx)
            self.p13_write(self.run/'Blind_Candidate_Catalogs'/(c+'_'+ctx['split']+'.json'),jb({'Primary_Catalog_Path':str(cat['path']),'Primary_Catalog_SHA256':cat['sha'],'Candidates':cat['rows'],'Candidate_List_SHA256':sha(jb(cat['rows'])),'Scope_SHA256':self.scope_sha}))
        return exp
    def blind_receipt(self,c,ctx):return self.run/'Blind_Units'/(P13_PRINCIPALS[c]+'__P13_BLIND__'+ctx['split'])/'Complete.json'
    def blind_read(self,c,ctx):
        exp=self.blind_prepare(c);receipt=self.blind_receipt(c,ctx)
        if not receipt.exists():return None
        self.checked(receipt)
        record,tables=self.read_tables(receipt);cat,_=self.reference_unit(c,ctx)
        require(record['Status']=='VALIDATED_COMPLETE' and record['Scope_SHA256']==self.scope_sha and record['Blind_Identity_SHA256']==self.blind_identity[c] and record['Catalog_SHA256']==cat['sha'],'Blind completion identity differs')
        require(record['Unit_ID']==exp['Experiment_ID']+'__'+ctx['split'],'Blind unit identifier differs')
        require(record['Executed_Source_SHA256']==self.source_sha,'Completed blind source differs')
        for entry in record.get('Auxiliary_Files',[]):self.checked(entry['Path'],entry['SHA256'])
        PrimaryRun.validate_tables(self,tables,exp,ctx,cat)
        return tables
    def fit_blind(self,c,mode='CHECK_ONLY',retry_failed=False,release_stale_lock=False,no_other_active_run=False):
        require(mode in ['CHECK_ONLY','FIT_NEW','RESUME_FITTING'],'Unknown launch mode')
        require(self.ready_cohorts[c] and self.scope_ready,'Cohort/scope not ready: '+c)
        if mode=='CHECK_ONLY':print(c,'READY; no fitting launched.');return
        require(self.environment_ready,'Applicable LR environment not ready')
        self.recheck();exp=self.blind_prepare(c)
        prior=list((self.run/'Blind_Units').glob('*/Complete.json')) if (self.run/'Blind_Units').exists() else []
        if mode=='FIT_NEW':require(not prior,'Completed units already exist; select RESUME_FITTING in this exact run')
        lock=self.run/'.Blind_Fitting_Lock'
        if lock.exists():
            require(release_stale_lock and no_other_active_run,'Existing fitting lock. Confirm no other session uses this run before explicit stale-lock release.')
            self.p13_write(self.run/'Preserved_Locks'/('LOCK_'+p13_token()+'.json'),lock.read_bytes());lock.unlink()
        with lock.open('x') as f:json.dump({'Cohort':c,'At':datetime.now(TZ).isoformat(),'Source_SHA256':self.source_sha},f)
        try:
            for ctx in self.contexts[c]:
                if self.blind_read(c,ctx) is not None:print('REUSED validated',c,ctx['split'],flush=True);continue
                receipt=self.blind_receipt(c,ctx);unit=receipt.parent
                failures=list(unit.glob('Attempts/*/Failure.json'))
                require(not failures or retry_failed,'Failed attempt preserved; inspect its error before explicit retry')
                attempt=unit/'Attempts'/('ATTEMPT_'+p13_token());attempt.mkdir(parents=True,exist_ok=False)
                cat,_=self.reference_unit(c,ctx)
                self.p13_write(attempt/'Before_Fitting.json',jb({'At':datetime.now(TZ).isoformat(),'Scope_SHA256':self.scope_sha,'Blind_Identity_SHA256':self.blind_identity[c],'Source_SHA256':self.source_sha,'Catalog_SHA256':cat['sha'],'Blind_Predictors':self.data[exp['Input_ID']]['features']}))
                self.p13_write(attempt/'Step4_Phase13_Executed_Source.py',self.source_path.read_bytes())
                print('START',c,ctx['split'],'â€” candidate search, calibrated training OOF, MCC threshold, outer prediction',flush=True)
                try:
                    tables=PrimaryRun.run_unit(self,exp,ctx,attempt,cat)
                    PrimaryRun.validate_tables(self,tables,exp,ctx,cat)
                    outputs={}
                    for name,table in tables.items():
                        path=self.p13_write(attempt/(name+'.csv'),cb(table));outputs[name]={'Path':str(path),'SHA256':file_sha(path)}
                    auxiliaries=[{'Path':str(path),'SHA256':file_sha(path)} for path in attempt.rglob('*') if path.is_file() and str(path) not in {v['Path'] for v in outputs.values()}]
                    record={'Status':'VALIDATED_COMPLETE','Unit_ID':exp['Experiment_ID']+'__'+ctx['split'],'At':datetime.now(TZ).isoformat(),'Scope_SHA256':self.scope_sha,'Blind_Identity_SHA256':self.blind_identity[c],'Catalog_SHA256':cat['sha'],'Executed_Source_SHA256':self.source_sha,'Outputs':outputs,'Auxiliary_Files':auxiliaries}
                    self.p13_write(receipt,jb(record));print('COMPLETE',c,ctx['split'],flush=True)
                except Exception as exc:
                    self.p13_write(attempt/'Failure.json',jb({'Error':repr(exc),'Traceback':traceback.format_exc(),'At':datetime.now(TZ).isoformat()}))
                    for name,rows in self.logs.items():self.p13_write(attempt/('Failed_'+name+'.csv'),cb(pd.DataFrame(rows)))
                    raise
        finally:
            if lock.exists():lock.unlink()
        print(c,'15/15 validated blind outer evaluations. Run the separate aggregation cell.')
    def load_blind(self,c):
        self.blind_prepare(c);frames=[];missing=[]
        for ctx in self.contexts[c]:
            tables=self.blind_read(c,ctx)
            if tables is None:missing.append(ctx['split'])
            else:frames.append(tables['predictions'])
        if missing:return None,missing
        p=pd.concat(frames,ignore_index=True);self.validate_prediction_panel(p,c,'BLIND')
        return p,[]
    def joined_panel(self,c,p):
        joined=p.merge(self.protected[c],on='Row_ID',how='left',validate='many_to_one',indicator=True,suffixes=('','_Protected'))
        require(len(joined)==len(p) and joined._merge.eq('both').all(),'Protected join failed during reporting')
        return joined.drop(columns='_merge')
    def prediction_export(self,c,p,branch):
        t=p.copy();t['Procedure_ID']=P13_PRINCIPALS[c] if branch=='AWARE' else P13_PRINCIPALS[c]+'__P13_BLIND';t['Reference_Procedure_ID']=P13_PRINCIPALS[c];t['Fairness_Branch']=branch
        t['Seed_IDs']=[json.dumps(ctx['seeds'],sort_keys=True) for split in t.Split_ID for ctx in self.contexts[c] if ctx['split']==split]
        return t
    def estimates(self,c,panels):
        """Point arrays shape (repetition, resample=1), retained separately from folds."""
        attrs=P13_ATTRIBUTES+(P13_EXTRA if c=='HR_Primary' else []);attributes=['OVERALL']+attrs
        refmap=dict(self.scope['References'],**self.scope['HR_Exploratory_References'])
        allrows=[];counts=[];subsets={};point={};elig={};ids=sorted(self.data[P13_INPUTS[c]]['y'].index)
        a=self.protected[c].set_index('Row_ID').loc[ids]
        for attr in attributes:
            labels=['ALL'] if attr=='OVERALL' else sorted(a[attr].unique())
            for group in labels:
                mask=np.ones(len(ids),bool) if attr=='OVERALL' else a[attr].eq(group).to_numpy();subsets[(attr,group)]=mask
                yy=self.data[P13_INPUTS[c]]['y'].loc[ids].to_numpy()[mask];pos=int(yy.sum());neg=len(yy)-pos;tier=p13_tier(pos,neg);eligible=tier!='COUNTS_ONLY';elig[(attr,group)]=eligible
                counts.append(dict(Cohort=c,Procedure_ID=P13_PRINCIPALS[c],Attribute=attr,Group=group,Unique_Employees=len(yy),Positive_Employees=pos,Negative_Employees=neg,Outcome_Prevalence=float(pos/len(yy)),Sufficiency_Tier=tier,Reference_Group=refmap.get(attr,''),Analysis_Role='HR_ONLY_EXPLORATORY' if attr in P13_EXTRA else 'PRIMARY_FAIRNESS'))
                for branch,p in panels.items():
                    values={m:[] for m in P13_METRICS}
                    for r in [1,2,3]:
                        g=p[p.Repetition.astype(int).eq(r)].set_index('Row_ID').loc[ids].iloc[np.flatnonzero(mask)]
                        mm=p13_frequency_metrics(g.Observed_Target,g.Calibrated_Probability,g.Predicted_Class,np.ones(len(g)))
                        for m in P13_METRICS:
                            value=float(mm[m][0]) if eligible else np.nan;values[m].append(np.array([value]))
                            reason='Fewer than 10 positive or negative unique employees; counts only.' if not eligible else 'Undefined metric denominator.' if not np.isfinite(value) else ''
                            flags='ZERO_PREDICTED_POSITIVES_PRECISION_0_PER_PLAN' if m=='Precision' and g.Predicted_Class.astype(int).sum()==0 and eligible else ''
                            allrows.append(dict(Cohort=c,Procedure_ID=P13_PRINCIPALS[c],Fairness_Branch=branch,Attribute=attr,Group=group,Repetition=r,Summary_Level='REPETITION_POOLED',Metric=m,Value=value,Status='SUPPRESSED' if not eligible else 'OK' if np.isfinite(value) else 'NOT_ESTIMABLE',Reason=reason,Flags=flags,Sufficiency_Tier=tier,Probability_Stream='CALIBRATED'))
                    for m in P13_METRICS:point[(branch,attr,group,m)]=np.asarray(values[m])
        return ids,subsets,point,elig,counts,allrows
    def contrasts(self,base,elig):
        result=dict(base);refs=dict(self.scope['References'],**self.scope['HR_Exploratory_References'])
        # Five disparities, calculated within repetition; ratios are not ratios of mean rates.
        for (branch,attr,group,m),values in list(base.items()):
            ref=refs.get(attr)
            if attr=='OVERALL' or not ref or not elig[(attr,group)] or not elig.get((attr,ref),False):continue
            for name,metric in P13_DISPARITIES.items():
                if m!=metric:continue
                other=base.get((branch,attr,ref,m))
                if other is not None:result[(branch,attr,group,name)]=p13_contrast(values,other,name.endswith('Ratio'))
        # Branch differences use the same employee bootstrap and valid repetitions.
        for (branch,attr,group,m),values in list(result.items()):
            if branch!='BLIND':continue
            aware=result.get(('AWARE',attr,group,m))
            if aware is not None:
                result[('BLIND_MINUS_AWARE',attr,group,m)]=values-aware
                if m in P13_DISPARITIES and not m.endswith('Ratio'):
                    result[('ABS_DISPARITY_BLIND_MINUS_AWARE',attr,group,m)]=np.abs(values)-np.abs(aware)
        return result
    def bootstraps(self,c,panels,ids,subsets,elig,point):
        # Every task receives the SAME saved matrix. No random state depends on task order.
        path=self.run/'Bootstrap_Employee_Weights'/(c+'.npz');rng=np.random.default_rng(9000)
        binding=P13_PINNED['Bootstrap_Weights'][c]
        frozen_weights=self.checked(binding['Path'],binding['SHA256'])
        with np.load(frozen_weights,allow_pickle=False) as archive:
            require(archive['Row_ID'].tolist()==ids and archive['Seed'].tolist()==[9000],'Frozen employee bootstrap identity differs')
            frozen_W=archive['Frequencies']
        if path.exists():
            with np.load(path,allow_pickle=False) as z:require(z['Row_ID'].tolist()==ids,'Bootstrap employee order changed');W=z['Weights']
            require(W.shape==(2000,len(ids)) and np.array_equal(W,rng.multinomial(len(ids),np.full(len(ids),1/len(ids)),size=2000)),'Saved bootstrap samples differ from seed 9000')
        else:
            W=rng.multinomial(len(ids),np.full(len(ids),1/len(ids)),size=2000);stream=io.BytesIO();np.savez_compressed(stream,Row_ID=np.array(ids),Weights=W);self.p13_write(path,stream.getvalue())
        require(np.all(W.sum(1)==len(ids)),'Bootstrap resample sizes differ')
        require(np.array_equal(W,frozen_W),'Employee samples differ from saved Phase10/Phase14 bootstrap frequencies')
        panelhash=sha(jb({b:sha(cb(p.sort_values(['Repetition','Row_ID']))) for b,p in panels.items()}));allbase={}
        for attr,group in subsets:
            if not elig[(attr,group)]:continue
            mask=subsets[(attr,group)];key=sha(jb([c,attr,group,self.scope_sha,panelhash]))
            folder=self.run/'Bootstrap_Checkpoints'/key;receipt=folder/'Complete.json'
            if receipt.exists():
                e=json.loads(receipt.read_text());npz=folder/'Resamples.npz';require(e['SHA256']==file_sha(npz) and e['Scope_SHA256']==self.scope_sha and e['Panel_SHA256']==panelhash,'Bootstrap checkpoint differs')
                with np.load(npz,allow_pickle=False) as z:
                    for encoded in e['Keys']:allbase[tuple(json.loads(encoded))]=z[encoded]
                print('REUSED bootstrap',c,attr,group,flush=True);continue
            arrays={}
            for branch,p in panels.items():
                for m in P13_METRICS:arrays[(branch,attr,group,m)]=np.full((3,2000),np.nan)
                for j,r in enumerate([1,2,3]):
                    g=p[p.Repetition.astype(int).eq(r)].set_index('Row_ID').loc[ids].iloc[np.flatnonzero(mask)]
                    for start in range(0,2000,64):
                        metrics=p13_frequency_metrics(g.Observed_Target,g.Calibrated_Probability,g.Predicted_Class,W[start:start+64][:,mask])
                        for m in P13_METRICS:arrays[(branch,attr,group,m)][j,start:start+64]=metrics[m]
            encoded={json.dumps(k):v for k,v in arrays.items()};stream=io.BytesIO();np.savez_compressed(stream,**encoded)
            npz=folder/'Resamples.npz'
            if npz.exists():
                # Recovery after data was saved but before its completion receipt.
                with np.load(npz,allow_pickle=False) as old:
                    require(set(old.files)==set(encoded) and all(np.array_equal(old[k],v,equal_nan=True) for k,v in encoded.items()),'Incomplete bootstrap checkpoint does not reproduce')
            else:self.p13_write(npz,stream.getvalue())
            self.p13_write(receipt,jb({'SHA256':file_sha(npz),'Scope_SHA256':self.scope_sha,'Panel_SHA256':panelhash,'Keys':list(encoded)}));allbase.update(arrays)
            print('BOOTSTRAP COMPLETE',c,attr,group,'2000 matched employee samples',flush=True)
        return self.contrasts(allbase,elig)
    def summarize(self,c,arrays,point,counts,intervals=True):
        rows=[];tiers={(x['Attribute'],x['Group']):x['Sufficiency_Tier'] for x in counts};refs=dict(self.scope['References'],**self.scope['HR_Exploratory_References'])
        for key,point_values in point.items():
            branch,attr,group,metric=key;point_mean,point_n=p13_mean_available(point_values)
            b=arrays.get(key);lo=hi=np.nan;valid=full=0;ci='NOT_CALCULATED' if not intervals else 'SUPPRESSED_OR_NOT_ESTIMABLE'
            if b is not None:
                means,n=p13_mean_available(b);good=np.isfinite(means);valid=int(good.sum());full=int((n==3).sum())
                if valid>=2:lo,hi=np.quantile(means[good],[.025,.975],method='linear')
                ci='OK' if valid==2000 and full==2000 else 'PENDING_SUPPORT_REVIEW' if valid>=2 else 'NOT_ESTIMABLE'
            if tiers[(attr,group)]=='COUNTS_ONLY':ci='SUPPRESSED_COUNTS_ONLY'
            tier=tiers[(attr,group)]
            if metric in P13_DISPARITIES and refs.get(attr):
                reference_tier=tiers.get((attr,refs[attr]),'COUNTS_ONLY')
                order=['COUNTS_ONLY','STRONG_INSTABILITY_WARNING','EXPLORATORY_WITH_UNCERTAINTY']
                tier=min([tier,reference_tier],key=order.index)
            reason='Fewer than 10 positive or negative unique employees; counts only.' if tier=='COUNTS_ONLY' else 'Undefined point-estimate denominator.' if not np.isfinite(point_mean[0]) else ''
            ci_reason='' if ci=='OK' else 'Bootstrap not requested in this report.' if not intervals else 'Counts-only suppression; no bootstrap performance estimate calculated.' if tier=='COUNTS_ONLY' else 'Undefined resample metric or contrast denominators; effective counts and valid repetitions require review.'
            rows.append(dict(Cohort=c,Procedure_ID=P13_PRINCIPALS[c],Fairness_Branch=branch,Attribute=attr,Group=group,Reference_Group=refs.get(attr,''),Metric=metric,Summary_Level='MEAN_REPETITION_POOLED',Point_Estimate=float(point_mean[0]),Available_Planned_Repetitions=int(point_n[0]),Conditional_95_Lower=lo,Conditional_95_Upper=hi,Valid_Resamples=valid,Invalid_Resamples=2000-valid if b is not None else 0,Bootstrap_Performed=b is not None,Resamples_With_All_Three_Repetitions=full,CI_Status=ci,Sufficiency_Tier=tiers[(attr,group)],Direction='ABS_BLIND_DISPARITY_MINUS_ABS_AWARE_DISPARITY' if branch.startswith('ABS_') else 'BLIND_MINUS_AWARE' if branch=='BLIND_MINUS_AWARE' else 'SUBGROUP_MINUS_REFERENCE' if metric in P13_DISPARITIES and not metric.endswith('Ratio') else 'SUBGROUP_DIVIDED_BY_REFERENCE' if metric.endswith('Ratio') else '',CI_Estimand='Mean available planned repetition-pooled metric; paired contrasts within repetition; conditional on saved predictions',Limitations='No retraining/model-selection uncertainty. No causal discrimination or fairness certification. Negative absolute-disparity change denotes smaller magnitude; signed change alone does not.' ))
            rows[-1].update(Sufficiency_Tier=tier,Reason=reason,CI_Reason=ci_reason)
        return rows
    def fold_results(self,c,panels):
        rows=[];attrs=['OVERALL']+P13_ATTRIBUTES+(P13_EXTRA if c=='HR_Primary' else [])
        for branch,p in panels.items():
            joined=self.joined_panel(c,p)
            for split,g in joined.groupby('Split_ID'):
                for attr in attrs:
                    for group,s in [('ALL',g)] if attr=='OVERALL' else g.groupby(attr):
                        pos=int(s.Observed_Target.astype(int).sum());neg=len(s)-pos;tier=p13_tier(pos,neg)
                        metrics=p13_frequency_metrics(s.Observed_Target,s.Calibrated_Probability,s.Predicted_Class,np.ones(len(s))) if tier!='COUNTS_ONLY' else {}
                        for metric in P13_METRICS:rows.append(dict(Cohort=c,Procedure_ID=P13_PRINCIPALS[c],Fairness_Branch=branch,Attribute=attr,Group=group,Split_ID=split,Repetition=int(s.Repetition.iloc[0]),Outer_Fold=int(s.Outer_Fold.iloc[0]),Unique_Employees=s.Row_ID.nunique(),Positive_Employees=pos,Negative_Employees=neg,Sufficiency_Tier=tier,Metric=metric,Value=float(metrics[metric][0]) if metrics else np.nan,Status='SUPPRESSED_COUNTS_ONLY' if not metrics else 'OK' if np.isfinite(metrics[metric][0]) else 'NOT_ESTIMABLE'))
        return rows
    def aggregate13(self,include_blind=False,calculate_intervals=False):
        require(self.scope_ready,'Resolve and save scope before subgroup calculations')
        self.recheck();folder=self.run/'Reports'/('REPORT_'+p13_token());folder.mkdir(parents=True,exist_ok=False)
        counts=[];results=[];reps=[];folds=[];repetition_contrasts=[];aware_export=[];blind_export=[];missing=[];all_complete=True
        for c in P13_PRINCIPALS:
            if not self.ready_cohorts[c]:missing.append({'Cohort':c,'Reason':'Saved-aware/protected readiness blocked'});all_complete=False;continue
            panels={'AWARE':self.aware[c]}
            if include_blind:
                p,gaps=self.load_blind(c)
                if gaps:missing.append({'Cohort':c,'Reason':'Blind units missing','Missing_Splits':gaps});all_complete=False
                else:
                    panels['BLIND']=p;blind_export.append(self.prediction_export(c,p,'BLIND'))
                    aware=self.aware[c].sort_values(['Repetition','Row_ID']);blind=p.sort_values(['Repetition','Row_ID'])
                    for col in ['Row_ID','Repetition','Outer_Fold','Split_ID','Observed_Target']:
                        require(np.array_equal(aware[col].to_numpy(),blind[col].to_numpy()),'Aware/blind matching failed: '+col)
            aware_export.append(self.prediction_export(c,self.aware[c],'AWARE'))
            ids,subsets,point,elig,ct,rp=self.estimates(c,panels);point=self.contrasts(point,elig)
            for (branch,attr,group,metric),values in point.items():
                if branch in ['AWARE','BLIND'] and metric not in P13_DISPARITIES:continue
                for j,r in enumerate([1,2,3]):repetition_contrasts.append(dict(Cohort=c,Procedure_ID=P13_PRINCIPALS[c],Fairness_Branch=branch,Attribute=attr,Group=group,Repetition=r,Metric=metric,Value=float(values[j,0]),Status='OK' if np.isfinite(values[j,0]) else 'NOT_ESTIMABLE'))
            arrays=self.bootstraps(c,panels,ids,subsets,elig,point) if calculate_intervals else {}
            results+=self.summarize(c,arrays,point,ct,calculate_intervals);counts+=ct;reps+=rp;folds+=self.fold_results(c,panels)
        summary=pd.DataFrame(results);require(len(summary)>0,'No cohort is ready for subgroup reporting')
        # Explicit rows for directional estimates withheld for missing references or insufficient reference support.
        unavailable=[];refs=dict(self.scope['References'],**self.scope['HR_Exploratory_References'])
        for ct in counts:
            if ct['Attribute']=='OVERALL':continue
            ref=refs.get(ct['Attribute']);refrow=next((x for x in counts if x['Cohort']==ct['Cohort'] and x['Attribute']==ct['Attribute'] and x['Group']==ref),None)
            if not ref or not refrow or ct['Sufficiency_Tier']=='COUNTS_ONLY' or refrow['Sufficiency_Tier']=='COUNTS_ONLY':
                unavailable.append(dict(Cohort=ct['Cohort'],Attribute=ct['Attribute'],Group=ct['Group'],Reference_Group=ref or '',Status='REFERENCE_NOT_RECORDED' if not ref else 'INSUFFICIENT_SUBGROUP_OR_REFERENCE',Reason='No directional disparity calculated; no replacement reference or merged group invented.'))
        report_tables={'Step4_Fairness_Subgroup_Counts.csv':pd.DataFrame(counts),'Step4_Fairness_Results.csv':summary[summary.Fairness_Branch.isin(['AWARE','BLIND'])&~summary.Metric.isin(P13_DISPARITIES)],'Step4_Fairness_Disparities.csv':summary[summary.Fairness_Branch.isin(['AWARE','BLIND'])&summary.Metric.isin(P13_DISPARITIES)],'Step4_Fairness_Aware_Blind_Comparison.csv':summary[~summary.Fairness_Branch.isin(['AWARE','BLIND'])],'Step4_Fairness_By_Repetition.csv':pd.DataFrame(reps),'Step4_Fairness_By_Outer_Fold.csv':pd.DataFrame(folds),'Step4_Fairness_Disparity_Availability.csv':pd.DataFrame(unavailable,columns=['Cohort','Attribute','Group','Reference_Group','Status','Reason']),'Step4_Fairness_Aware_Predictions.csv':pd.concat(aware_export,ignore_index=True) if aware_export else pd.DataFrame(),'Step4_Fairness_Blind_Predictions.csv':pd.concat(blind_export,ignore_index=True) if blind_export else pd.DataFrame(columns=list(self.primary_predictions.columns)+['Procedure_ID','Reference_Procedure_ID','Seed_IDs']),'Step4_Fairness_Scope_Register.csv':read_csv(self.run/'Step4_Fairness_Scope_Register.csv')}
        verification=pd.DataFrame(self.checks+[dict(Check_ID='AGGREGATION_MODE',Cohort='BOTH',Status='PASS',Details='Saved-prediction aggregation only; no estimator or calibrator fitting.'),dict(Check_ID='ALL_30_BLIND_UNITS',Cohort='BOTH',Status='PASS' if include_blind and all_complete else 'NOT_RUN_OR_INCOMPLETE',Details=json.dumps(missing)),dict(Check_ID='PRINCIPAL_SELECTIONS_UNCHANGED',Cohort='BOTH',Status='PASS',Details='Exact Phase14 source hash preserved; no selection function called.')])
        report_tables['Step4_Fairness_Verification.csv']=verification
        report_tables['Step4_Fairness_Repetition_Contrasts.csv']=pd.DataFrame(repetition_contrasts)
        for name,table in report_tables.items():self.p13_write(folder/name,cb(table))
        interval_complete=calculate_intervals and not summary.CI_Status.isin(['PENDING_SUPPORT_REVIEW','NOT_ESTIMABLE']).any()
        status='COMPLETE_EXPLORATORY_FAIRNESS' if include_blind and all_complete and interval_complete else 'PARTIAL_AWARE_AUDIT_OR_PENDING_SUPPORT'
        self.report_html(folder,report_tables,status)
        self.recheck()
        evidence={'Status':status,'At':datetime.now(TZ).isoformat(),'Run_Directory':str(self.run),'Report_Directory':str(folder),'Scope_SHA256':self.scope_sha,'Principal_Procedures':P13_PRINCIPALS,'Phase14_Evidence_Path':self.config['PHASE14_EVIDENCE_PATH'],'Phase14_Evidence_SHA256':P13_PINNED['Phase14_Evidence_SHA256'],'Executed_Source':{'Path':str(self.source_path),'SHA256':self.source_sha,'Recorded_Before_Fitting':True},'Source_Paths_And_Hashes':self.sources,'Outputs':{Path(k).name:v for k,v in self.outputs.items() if Path(v['Path']).parent==folder},'Blind_Validated_Outer_Units':len(list((self.run/'Blind_Units').glob('*/Complete.json'))),'Aggregation_Trainings':0,'Aware_Retrained':False,'Predictor_Transformations':'Only direct approved protected columns removed in code; natural compensation unchanged','Principal_Selections_Unchanged':True,'Deployment_Approval':False,'No_Fairness_Certification':True,'Missing':missing,'Intervals_Calculated':calculate_intervals,'HR_Exploratory_Disparities_Withheld_When_Reference_Missing':True,'Software':self.environment}
        ep=self.p13_write(folder/'Step4_Phase13_Run_Evidence.json',jb(evidence));self.last_report=folder
        print('PHASE13',status,'\nREPORT FOLDER:',folder,'\nEvidence SHA256:',file_sha(ep),flush=True)
        return summary
    def report_html(self,folder,tables,status):
        def table(t):return t.to_html(index=False,escape=True,na_rep='N/A',float_format=lambda x:f'{x:.5f}')
        parts=['<h1>Phase 13 â€” Fairness evaluation</h1><p>'+escape(status)+'</p><p>Principal procedures: IBM Extended LR and HR Primary Core LR. Selected by Hawraa Slaiman, 1 November 2026. Fairness findings do not redefine the selections and do not authorize deployment.</p>',
            '<h2>Scope and interpretation</h2><p>Sex/gender reference: M. Age reference: 30â€“39. Existing groups preserved. Differences are subgroup minus reference; branch changes are blind minus aware. A negative change in absolute signed disparity indicates smaller magnitude; signed direction alone does not identify improvement. Removing direct protected predictors cannot establish fairness or causal discrimination.</p><p>Three repetitions use the same employees, frozen folds, candidate lists and seeds 42/142/242. Bootstrap intervals use 2,000 employee samples, seed 9000; every sampled employee retains all three repetition records. Within-repetition paired contrasts are averaged. Intervals condition on saved predictions and exclude retraining and selection uncertainty. Invalid denominators remain unavailable.</p>',
            '<h2>Unique employee counts and sufficiency</h2><p>Fewer than 10 positives or negatives: counts only. At least 10 in each class but either below 20: strong instability warning. At least 20 in each: exploratory estimates with uncertainty. Both subgroup and reference must qualify for disparities. Fold-specific sufficiency is evaluated separately.</p>',table(tables['Step4_Fairness_Subgroup_Counts.csv']),
            '<h2>Subgroup estimates and conditional uncertainty</h2>',table(tables['Step4_Fairness_Results.csv']),'<h2>Directional disparities</h2>',table(tables['Step4_Fairness_Disparities.csv']),'<h2>Matched awareâ€“blind changes</h2>',table(tables['Step4_Fairness_Aware_Blind_Comparison.csv']),'<h2>Withheld directional comparisons</h2>',table(tables['Step4_Fairness_Disparity_Availability.csv']),'<h2>Verification</h2>',table(tables['Step4_Fairness_Verification.csv']),'<p>HR race, Hispanic/Latino and citizenship are exploratory only. Existing labels are retained without merging. Missing reference choices suppress their directional contrasts. Small differences or intervals spanning zero do not certify fairness.</p>']
        # Portable embedded chart from observed estimates; no external dependencies or fabricated marks.
        chart=tables['Step4_Fairness_Results.csv'];chart=chart[(chart.Attribute=='Sex_Gender_Category')&chart.Metric.eq('Selection_Rate')]
        svg=['<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Selection rate by sex and branch" viewBox="0 0 900 '+str(65+42*len(chart))+'">']
        for i,(_,r) in enumerate(chart.iterrows()):
            y=35+42*i;label=f'{r.Cohort} Â· {r.Fairness_Branch} Â· {r.Group}';svg.append(f'<text x="5" y="{y}" font-size="14">{escape(label)}</text>')
            if np.isfinite(r.Point_Estimate):svg.append(f'<rect x="320" y="{y-17}" width="{450*float(r.Point_Estimate):.2f}" height="22" fill="'+('#087f8c' if r.Fairness_Branch=='AWARE' else '#b45b23')+f'"/><text x="{330+450*float(r.Point_Estimate):.2f}" y="{y}" font-size="14">{float(r.Point_Estimate):.3f}</text>')
            else:svg.append(f'<text x="320" y="{y}" font-size="14">Suppressed / unavailable</text>')
        svg.append('</svg>');parts.insert(4,'<h2>Selection-rate overview</h2>'+''.join(svg))
        raw='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Step4 Phase13 Fairness</title><style>body{font:16px/1.6 system-ui,sans-serif;color:#17313a;max-width:1150px;margin:40px auto;padding:0 24px}h1{font-size:36px}h2{margin-top:40px}table{display:block;max-width:100%;overflow:auto;border-collapse:collapse;font-size:12px}th,td{padding:8px;border-bottom:1px solid #d8e3e7;text-align:left}th{background:#eaf3f5}svg{width:100%;height:auto}</style><body>'+''.join(parts)+'</body></html>'
        self.p13_write(folder/'Step4_Fairness_Report.html',raw.encode())
    def verify_report13(self,folder):
        folder=self.path(folder);ep=folder/'Step4_Phase13_Run_Evidence.json';e=json.loads(ep.read_text())
        require(e['Phase14_Evidence_SHA256']==P13_PINNED['Phase14_Evidence_SHA256'] and e['Principal_Procedures']==P13_PRINCIPALS,'Report selection binding differs')
        for entry in e['Outputs'].values():require(file_sha(entry['Path'])==entry['SHA256'],'Report hash mismatch: '+entry['Path'])
        require(file_sha(self.config['PHASE14_EVIDENCE_PATH'])==P13_PINNED['Phase14_Evidence_SHA256'],'Original Phase14 evidence changed')
        print('PASS saved Phase13 report hashes; principal selections preserved. Status:',e['Status']);return e
    def supplement14(self,folder):
        e=self.verify_report13(folder);ep=self.path(folder)/'Step4_Phase13_Run_Evidence.json'
        require(e['Status']=='COMPLETE_EXPLORATORY_FAIRNESS','Complete matched analysis/support review before final supplement')
        # New versioned supplement stays inside Phase13; original Phase14 files untouched.
        target=self.run/'Phase14_Fairness_Supplements'/('SUPPLEMENT_'+p13_token());target.mkdir(parents=True,exist_ok=False)
        record={'At':datetime.now(TZ).isoformat(),'Phase14_Original_Evidence':self.config['PHASE14_EVIDENCE_PATH'],'Phase14_Original_Evidence_SHA256':P13_PINNED['Phase14_Evidence_SHA256'],'Fairness_Evidence':str(ep),'Fairness_Evidence_SHA256':file_sha(ep),'Principal_Selections_Unchanged':True,'Deployment_Approval':False,'Report_Path':str(self.path(folder)/'Step4_Fairness_Report.html'),'Interpretation':'Completed exploratory audit is not fairness certification; inspect subgroup sufficiency and uncertainty, practical-use limitations and pending exploratory references.'}
        self.p13_write(target/'Step4_Phase14_Fairness_Supplement.json',jb(record));print('Versioned Phase14-linked fairness supplement:',target);return record
