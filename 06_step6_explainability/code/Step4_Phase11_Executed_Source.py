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

# PHASE 11 ADAPTER. The exact executed Phase 9 source above is reused unchanged.
# Only the prospectively registered outer seed scope is extended in this namespace.
OUTER_SEEDS = {1:42, 2:142, 3:242, 4:342, 5:442}
P9_SOURCE_SHA = 'b6994b2322ce62b5c00d2c5a591d270feeb1d9b0fb2f8e034085fdd30ad46013'
P9_EVIDENCE_SHA = '6561d5d770876fe97c79ffa5b4c10ae011b13a1fd7cac335f6aaf3fd0d522116'
P10_PRIOR_SHA = '0e506a5996a5ad6fca1beb5cc4d78952f5049777dda3676c80ab818b177019b4'
DECISION_SHA = 'd1d4df0b131f1ecb97624a47e2a2053f886efbf4e93183d17bf681be174ab474'
P10_FINALIZER_SHA = '392bd138b0ef301cb45537a4970b7c75127ce8bd3aa59fd3e237b7fa29933fa9'
CONFIRMED_IDS = {'IBM_Extended_LR_PRIMARY','IBM_Extended_XGBoost_PRIMARY','HR_Primary_Core_LR_PRIMARY'}
MODES = {'CHECK_ONLY','FIT_NEW','RESUME_FITTING','RECOVER_ONLY'}
REQUIRED_TRAINING_PACKAGES = ['Python','numpy','pandas','scikit-learn','scipy','xgboost','joblib','threadpoolctl']

class StabilityRun(PrimaryRun):
    def __init__(self,config,source_path,source_sha):
        self.config=dict(config);self.root=Path(config['PROJECT_DIR']).resolve()
        self.source_path=Path(source_path).resolve();self.source_sha=source_sha
        require(file_sha(self.source_path)==source_sha,'Phase 11 executed source differs.')
        require(config['MODE'] in MODES,'Choose an explicit supported mode.')
        self.sources={str(self.source_path):source_sha};self.checks=[];self.data={};self.contexts={};self.experiments=[]
        self.profiles=[];self.preflight_done=False;self.clar02_confirmed=False;self.environment=software()
        self.logs={'runtime':[],'warnings':[],'audit':[]};self.active={};self.ready=False
        resume=config.get('RESUME_RUN_DIR')
        require(bool(resume)==(config['MODE'] in {'RECOVER_ONLY','RESUME_FITTING'}),'Recovery/resume requires an exact existing Phase 11 folder; new modes require RESUME_RUN_DIR=None.')
        prepared=config.get('PREPARED_RUN_DIR')
        self.run=self.path(resume or prepared) if (resume or prepared) else self.root/'09_shortlist_stability'/('PHASE11_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8])
        require(self.run.parent==(self.root/'09_shortlist_stability').resolve(),'Phase 11 folder must be directly under 09_shortlist_stability.')
        if resume or prepared:require(self.run.is_dir(),'Explicit prepared/recovery folder is missing.')
        else:self.run.mkdir(parents=True,exist_ok=False)
        snapshot=self.run/'Step4_Phase11_Executed_Source.py';self.new(snapshot,self.source_path.read_bytes())
        self.source_path=snapshot;self.sources={str(snapshot):source_sha}
        self.new(self.run/'Source_Identity_Before_Execution.json',jb(dict(Source_Path=str(snapshot),SHA256=source_sha,Recorded_Before_Fitting=True,Implementation='Exact Phase 9 modeling methods plus explicit Phase 11 orchestration; no original fitting rerun',Phase9_Code_SHA256=P9_SOURCE_SHA)))
        self.prepared_extension=False
    def shortlist_api(self):
        if self.config['MODE']=='RECOVER_ONLY':return 'Recovery only: no estimator construction or fitting requested.'
        from sklearn.base import clone,is_classifier
        from sklearn.calibration import CalibratedClassifierCV
        require('estimator' in inspect.signature(CalibratedClassifierCV).parameters and 'ensemble' in inspect.signature(CalibratedClassifierCV).parameters,'Required calibration API unavailable.')
        self.expected_fits=[]
        for experiment in self.experiments:
            data=self.data[experiment['Input_ID']];p=self.pipeline(experiment,space(data['domain'],experiment['Family'])[0],data['y'].index.tolist(),[],'API_CONSTRUCTION_ONLY',3015)
            clone(p);require(is_classifier(p),'Shortlisted classifier is not compatible with calibration API.')
        self.expected_fits=[]
        return 'Only three shortlisted pipelines constructed and cloned; exact Phase 9 pipeline implementation, no fitting.'
    def environment_scope(self):
        needed=REQUIRED_TRAINING_PACKAGES
        mismatches=[(p,self.p9['Software'].get(p),self.environment.get(p)) for p in needed if self.environment.get(p)=='MISSING' or self.environment.get(p)!=self.p9['Software'].get(p)]
        # Recovery does not import estimators, but uses exactly the recorded numerical environment.
        if self.config['MODE']=='RECOVER_ONLY':
            needed=['Python','numpy','pandas'];mismatches=[(p,self.p9['Software'].get(p),self.environment.get(p)) for p in needed if self.environment.get(p)!=self.p9['Software'].get(p)]
        require(not mismatches,'Environment differs from verified Phase 9 for required components: '+repr(mismatches)+'. No automatic installations or upgrades. Restore the recorded versions before fitting.')
        self.runtime_environment=dict(Software=self.environment,Runtime_Type='GPU_PRESENT_CPU_MODELS' if os.environ.get('COLAB_GPU') else 'CPU',Model_Thread_Limit=1,Threadpool_Limit=1,Platform=platform.platform(),Thread_Environment={k:os.environ.get(k,'UNSET') for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']})
        return 'Required Phase 9 package versions verified; actual runtime and one-thread limits recorded. No automatic installation.'
    def prior_evidence(self):
        ep=self.checked(self.config['PHASE9_EVIDENCE_PATH'],P9_EVIDENCE_SHA);self.p9=json.loads(ep.read_text())
        self.p9_run=self.path(self.config['PHASE9_RUN_DIR'])
        require(self.path(self.p9['Run_Directory'])==self.p9_run and self.p9['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE','Exact Phase 9 completion/run identity differs.')
        self.p9_source=self.checked(self.config['PHASE9_EXECUTED_SOURCE_PATH'],P9_SOURCE_SHA)
        require(self.p9_source==self.path(self.p9['Executed_Source']['Path']) and self.p9['Executed_Source']['SHA256']==P9_SOURCE_SHA,'Phase 9 source binding differs.')
        require(self.source_path.read_bytes().startswith(self.p9_source.read_bytes()),'Phase 11 does not contain the exact original modeling implementation as its prefix.')
        for name,entry in self.p9['Output_Files'].items():self.checked(entry['Path'],entry['SHA256'])
        for path,h in self.p9['Source_Paths_And_Hashes'].items():self.checked(path,h)
        self.original_predictions=pd.read_csv(self.path(self.p9['Output_Files']['Step4_Primary_Experiment_Predictions.csv']['Path']),float_precision='round_trip')
        vp=pd.read_csv(self.path(self.p9['Output_Files']['Step4_Primary_Verification.csv']['Path']))
        require(vp.Status.eq('PASS').all(),'Prior suite has unresolved verification.')
        return 'Exact completed Phase 9 evidence, implementation, original inputs and report output fingerprints verified.'
    def shortlist_gate(self):
        ep=self.checked(self.config['PHASE10_EVIDENCE_PATH']);e=json.loads(ep.read_text());self.p10=e
        require(self.path(ep.parent)==self.path(self.config['PHASE10_RUN_DIR']),'Phase 10 folder differs.')
        require(e['Status']=='READY_RECORDED_SHORTLIST' and e['Phase11_Allowed'] is True and e['Code_SHA256']==P10_FINALIZER_SHA,'Phase 10 confirmation is incomplete or uses a different finalizer.')
        require(e['Prior_Phase10_Evidence_SHA256']==P10_PRIOR_SHA and all(c['Status']=='PASS' for c in e['Checks'] if c['Critical']),'Phase 10 source review/checks unresolved.')
        for path,h in e['Source_Paths_And_Hashes'].items():self.checked(path,h)
        for entry in e['Output_Files'].values():self.checked(entry['Path'],entry['SHA256'])
        dp=self.checked(self.config['SHORTLIST_DECISION_PATH'],DECISION_SHA);self.decision=json.loads(dp.read_text())
        require(self.decision['Status']=='CONFIRMED_BY_USER' and self.decision['Decided_By']=='Hawraa Slaiman' and self.decision['Decision_Date_Reported']=='2026-10-26','Recorded decision identity/date differs.')
        require(self.decision['Phase9_Evidence_SHA256']==P9_EVIDENCE_SHA and self.decision['Reviewed_Phase10_Evidence_SHA256']==P10_PRIOR_SHA,'Decision evidence differs.')
        require(self.decision['Additional_Repetition_Results_Examined'] is False and self.decision['Final_Winner_Selected'] is False,'Decision scope conflict.')
        rp=self.checked(self.config['PHASE10_REGISTER_PATH'],e['Output_Files']['Step4_Model_Selection_Register.csv']['SHA256'])
        require(rp==self.path(e['Output_Files']['Step4_Model_Selection_Register.csv']['Path']),'Explicit register path differs.')
        self.checked(self.config['PHASE10_REPORT_PATH'],e['Output_Files']['Step4_Phase10_Shortlist_Confirmation_Report.md']['SHA256'])
        register=read_csv(rp);self.p10_run=ep.parent.name
        # The confirmed register intentionally appends history; select the exact confirmed version.
        current=register[register.Phase10_Run_ID.eq(self.p10_run)].copy()
        require(len(current)==20 and current.Procedure_ID.is_unique and not current.Shortlist_Status.isin(['','PENDING_REVIEW']).any(),'Current confirmed register version missing, duplicated or pending.')
        selected=current[current.Shortlist_Status.eq('SHORTLISTED')].copy()
        require(set(selected.Procedure_ID)==CONFIRMED_IDS and len(selected)==3,'Confirmed shortlist differs; no AP-based inference permitted.')
        require(set(x['Procedure_ID'] for x in self.decision['Procedures'])==CONFIRMED_IDS and all(x['Disposition']=='INCLUDE' for x in self.decision['Procedures']),'Decision and register disagree.')
        for row in selected.itertuples():
            require(row.Shortlist_Decision_ID==self.decision['Decision_ID'] and row.Decision_Date==self.decision['Decision_Date'] and row.Shortlist_Rationale.strip() and integer(row.Outer_Evaluation_Count)==15,'Incomplete or conflicting recorded decision.')
        self.shortlist=selected
        return 'Three formally confirmed procedures from the exact current register version; historical PENDING rows retained and excluded by run ID.'
    def original_units(self):
        import copy
        all_experiments=self.experiments
        self.experiments=[e for e in all_experiments if e['Experiment_ID'] in CONFIRMED_IDS]
        require(len(self.experiments)==3,'Registered shortlisted procedure mapping incomplete.')
        self.main_contexts=self.contexts
        ip=self.checked(self.p9_run/'Fitting_Identity.json');original_identity=sha(ip.read_bytes())
        reader=copy.copy(self);reader.run=self.p9_run;reader.identity_sha=original_identity
        for experiment in self.experiments:
            cohort=self.data[experiment['Input_ID']]['cohort'];saved=[]
            for context in self.main_contexts[cohort]:
                key=cohort+'_'+experiment['Family']+'_'+context['split'];path=self.checked(self.p9_run/'Candidate_Catalogs'/(key+'.json'))
                c=json.loads(path.read_text());require(c['Fitting_Identity_SHA256']==original_identity and c['Candidate_List_SHA256']==sha(jb(c['Candidates'])),'Original catalog identity conflict.')
                cat=dict(rows=c['Candidates'],path=path,sha=file_sha(path),key=key)
                tables=reader.read_complete(experiment,context,cat);require(tables is not None,'An original shortlisted evaluation lacks validated completion.')
                _,folder=reader.unit(experiment,context);receipt=self.checked(folder/'Complete.json')
                for entry in json.loads(receipt.read_text())['Outputs'].values():self.checked(entry['Path'],entry['SHA256'])
                saved.append(tables['predictions'])
            p=pd.concat(saved,ignore_index=True);reference=self.original_predictions[self.original_predictions.Experiment_ID.eq(experiment['Experiment_ID'])]
            p=p.sort_values(['Repetition','Outer_Fold','Row_ID']).reset_index(drop=True);reference=reference.sort_values(['Repetition','Outer_Fold','Row_ID']).reset_index(drop=True)
            require(p.equals(reference),'Original shortlisted units differ from final Phase 9 report predictions.')
            require(len(p)==3*len(self.data[experiment['Input_ID']]['y']) and not p.duplicated(['Repetition','Row_ID']).any(),'Original 15 evaluations lack complete employee coverage.')
        self.original_predictions=self.original_predictions[self.original_predictions.Experiment_ID.isin(CONFIRMED_IDS)].copy()
        return 'All 45 original shortlisted units independently revalidated against final Phase 9 predictions; no fitting performed.'
    def warning_gate(self):
        path=self.path(self.p9['Output_Files']['Step4_Primary_Warnings_and_Failures.csv']['Path']);w=pd.read_csv(path,keep_default_na=False)
        w=w[w.Experiment_ID.isin(CONFIRMED_IDS)]
        known=w.Message.astype(str).str.contains('disp.*iprint|iprint.*disp|datetime.datetime.utcnow|datetime.utcnow',case=False,regex=True)
        require(w.empty or (known & w.Category.eq('DeprecationWarning') & w.Status.eq('WARNING')).all(),'A shortlisted Phase 9 warning/failure affects readiness or needs explicit governance review: '+w.loc[~known].to_json(orient='records'))
        self.prior_warning_review=dict(Shortlisted_Warning_Rows=len(w),Disposition='Only recorded future-API deprecation notices; no ConvergenceWarning or predictive failure. No suppression, parameter change or retraining is introduced.')
        return self.prior_warning_review['Disposition']
    def extension_seed_rules(self):
        seeds=read_csv(self.frozen['seeds']).set_index('seed_id');require(seeds.index.is_unique,'Duplicate registered seed IDs.')
        require('BOOTSTRAP' in seeds.index and integer(seeds.loc['BOOTSTRAP','seed'])==9000 and seeds.loc['BOOTSTRAP','stochastic_component']=='EMPLOYEE_CLUSTER_BOOTSTRAP','Frozen employee-level bootstrap seed/method missing or conflicting.')
        self.extension_seeds={}
        for cohort in sorted({self.data[e['Input_ID']]['cohort'] for e in self.experiments}):
            for r in [4,5]:
                for f in range(1,6):
                    s=5*(r-1)+f-1;values={'OUTER_SPLIT':OUTER_SEEDS[r],'INNER_CV':1000+s,'CANDIDATE_SAMPLING':2000+s,'ESTIMATOR':3000+s,'THRESHOLD_FOLDS':4000+s,'FINAL_CALIBRATION':7000+s}
                    values.update({f'THRESHOLD_FIT_CALIBRATION_{k}':6000+10*s+k for k in range(4)})
                    pack={}
                    for component,value in values.items():
                        key=f'{cohort}_r{r}_outer' if component=='OUTER_SPLIT' else f'{cohort}_r{r}_f{f}_{component}'
                        require(key in seeds.index,'Exact registered extension seed missing: '+key)
                        sr=seeds.loc[key];require(integer(sr.seed)==value and sr.cohort_group==cohort and sr.analysis_phase=='SHORTLIST_EXTENSION' and integer(sr.repetition)==r and sr.stochastic_component==component,'Registered seed/context conflict: '+key)
                        if component!='OUTER_SPLIT':require(integer(sr.outer_fold)==f,'Wrong extension outer fold in seed register.')
                        pack[component]=dict(id=key,value=value)
                    self.extension_seeds[(cohort,r,f)]=pack
        return 'All repetition 4/5 outer, inner, sampling, estimator, threshold and nested/final calibration seeds exist in the frozen seed register.'
    def readiness(self):
        self.checks=[];self.experiments=[]
        self.check('PHASE9_IDENTITIES',self.prior_evidence)
        self.check('AUTHORITIES',self.authorities,requires=('PHASE9_IDENTITIES',))
        self.check('PHASE8',self.phase8,requires=('AUTHORITIES',));self.check('CLARIFICATION02',self.clarification02)
        self.check('INPUTS_AND_REGISTERS',self.inputs_and_registers,requires=('AUTHORITIES',))
        self.check('FROZEN_ORIGINAL_FOLDS',self.folds,requires=('INPUTS_AND_REGISTERS',))
        self.check('RECORDED_SHORTLIST',self.shortlist_gate,requires=('PHASE9_IDENTITIES',))
        self.check('ORIGINAL_15_PRESERVED',self.original_units,requires=('RECORDED_SHORTLIST','FROZEN_ORIGINAL_FOLDS'))
        self.check('SHORTLIST_WARNING_REVIEW',self.warning_gate,requires=('PHASE9_IDENTITIES','ORIGINAL_15_PRESERVED'))
        self.check('EXTENSION_REGISTERED_SEEDS',self.extension_seed_rules,requires=('ORIGINAL_15_PRESERVED',))
        self.check('ENVIRONMENT',self.environment_scope,requires=('PHASE9_IDENTITIES',))
        self.check('SHORTLIST_MODEL_API',self.shortlist_api,requires=('ENVIRONMENT','ORIGINAL_15_PRESERVED'))
        self.preflight_done=True;self.ready=all(x['Status']=='PASS' for x in self.checks if x['Critical']) and {e['Experiment_ID'] for e in self.experiments}==CONFIRMED_IDS
        self.new(self.run/'Readiness'/('READINESS_'+uuid.uuid4().hex+'.json'),jb(dict(Ready=self.ready,Mode=self.config['MODE'],Checks=self.checks,Software=self.environment)))
        print('Readiness passed:',self.ready,'; run folder:',self.run)
        return pd.DataFrame(self.checks)
    def confirmation_table(self):
        require(self.ready,'Readiness has unresolved checks.')
        cols=['Procedure_ID','Dataset','Target_Version','Configuration','Model_Family','Shortlist_Status','Shortlist_Rationale','Decision_Date','Outer_Evaluation_Count']
        return self.shortlist[cols].rename(columns={'Outer_Evaluation_Count':'Original_Three_Repetition_Evaluation_Count'})
    def split_indices(self,ids,y,n,seed):
        from sklearn.model_selection import StratifiedKFold
        y=np.asarray(y,int);require(min(np.bincount(y,minlength=2))>=n,'Insufficient class support for frozen stratified partition count.')
        cv=list(StratifiedKFold(n_splits=n,shuffle=True,random_state=seed).split(np.zeros((len(y),1)),y));covered=np.zeros(len(y),int)
        for tr,va in cv:
            require(not set(tr)&set(va) and set(tr)|set(va)==set(range(len(y))) and set(y[tr])==set(y[va])=={0,1},'Invalid nested partition.')
            covered[va]+=1
        require(np.all(covered==1),'Held-out partition coverage differs.');return cv
    def generate_extension(self):
        records=[]
        def layer(cohort,r,f,kind,parent,ids,cv,seed):
            for k,(tr,va) in enumerate(cv,1):
                context=parent+f'__{kind}_f{k}';roles=['TRAIN']*len(ids)
                for ix in va:roles[int(ix)]='TEST' if kind=='OUTER' else 'VALIDATION'
                ah=sha(jb(sorted(zip(ids,roles))))
                data=self.data[cohort+'_Core']
                records.extend(dict(Cohort_Group=cohort,Dataset=data['domain'],Target_Version=data['target'],Input_Hash=data['input_hash'],Repetition=r,Outer_Fold=k if kind=='OUTER' else f,Layer=kind,Parent_ID=parent,Context_ID=context,Row_ID=rid,Assignment_Role=role,Seed=seed,Assignment_SHA256=ah,Parent_ID_SHA256=id_hash(ids),Shortlist_Decision_ID=self.decision['Decision_ID'],Analysis_Phase='SHORTLIST_EXTENSION') for rid,role in zip(ids,roles))
        for cohort in sorted({self.data[e['Input_ID']]['cohort'] for e in self.experiments}):
            data=self.data[cohort+'_Core'];ids=data['y'].index.tolist();y=data['y'];iv=np.asarray(ids)
            for r in [4,5]:
                outer=self.split_indices(ids,y.to_numpy(),5,OUTER_SEEDS[r]);root=cohort+f'__STABILITY_r{r}'
                layer(cohort,r,'','OUTER',root,ids,outer,OUTER_SEEDS[r])
                for f,(tr,va) in enumerate(outer,1):
                    parent=root+f'__OUTER_f{f}';train=iv[tr].tolist();ty=y.loc[train].to_numpy();pack=self.extension_seeds[(cohort,r,f)]
                    inner=self.split_indices(train,ty,4,pack['INNER_CV']['value']);threshold=self.split_indices(train,ty,4,pack['THRESHOLD_FOLDS']['value'])
                    layer(cohort,r,f,'INNER',parent,train,inner,pack['INNER_CV']['value']);layer(cohort,r,f,'THRESHOLD',parent,train,threshold,pack['THRESHOLD_FOLDS']['value'])
                    for k,(ctr,cva) in enumerate(threshold):
                        sub=np.asarray(train)[ctr].tolist();cv=self.split_indices(sub,y.loc[sub].to_numpy(),3,pack[f'THRESHOLD_FIT_CALIBRATION_{k}']['value'])
                        layer(cohort,r,f,'THRESHOLD_FIT_CALIBRATION',parent+f'__THRESHOLD_f{k+1}',sub,cv,pack[f'THRESHOLD_FIT_CALIBRATION_{k}']['value'])
                    cv=self.split_indices(train,ty,3,pack['FINAL_CALIBRATION']['value']);layer(cohort,r,f,'FINAL_CALIBRATION',parent,train,cv,pack['FINAL_CALIBRATION']['value'])
        return pd.DataFrame(records)
    def load_extension(self,table):
        require(not table.duplicated(['Context_ID','Row_ID']).any() and set(table.Repetition.astype(int))=={4,5},'Extension has duplicate keys or wrong repetitions.')
        require(table.Shortlist_Decision_ID.eq(self.decision['Decision_ID']).all(),'Extension shortlist decision differs.')
        self.contexts={}
        def get(cohort,kind,parent,ids,n,seed,forbidden):
            t=table[table.Cohort_Group.eq(cohort)&table.Layer.eq(kind)&table.Parent_ID.eq(parent)]
            expected={parent+f'__{kind}_f{k}' for k in range(1,n+1)};require(set(t.Context_ID)==expected and set(t.Row_ID).isdisjoint(forbidden),'Missing/wrong auxiliary contexts or outer-test leakage.')
            parts=[];seen=[]
            for k in range(1,n+1):
                p=t[t.Context_ID.eq(parent+f'__{kind}_f{k}')];require(p.Row_ID.tolist()==ids and p.Seed.astype(int).eq(seed).all(),'Saved extension parent order or seed differs.')
                train=p.Assignment_Role.eq('TRAIN').to_numpy();valid=p.Assignment_Role.eq('TEST' if kind=='OUTER' else 'VALIDATION').to_numpy()
                require(np.all(train^valid) and train.any() and valid.any(),'Saved extension train/validation membership invalid.')
                require(p.Assignment_SHA256.eq(sha(jb(sorted(zip(ids,p.Assignment_Role))))).all() and p.Parent_ID_SHA256.eq(id_hash(ids)).all(),'Extension assignment hash differs.')
                y=self.data[cohort+'_Core']['y'].loc[ids].to_numpy();require(set(y[train])==set(y[valid])=={0,1},'Extension class support missing.')
                parts.append((np.flatnonzero(train),np.flatnonzero(valid)));seen.extend(np.flatnonzero(valid).tolist())
            require(sorted(seen)==list(range(len(ids))),'Extension held-out coverage differs.');return parts
        for cohort in sorted({self.data[e['Input_ID']]['cohort'] for e in self.experiments}):
            ids=self.data[cohort+'_Core']['y'].index.tolist();contexts=[]
            for r in [4,5]:
                root=cohort+f'__STABILITY_r{r}';outer=get(cohort,'OUTER',root,ids,5,OUTER_SEEDS[r],[])
                for f,(tr,va) in enumerate(outer,1):
                    train=np.asarray(ids)[tr].tolist();test=np.asarray(ids)[va].tolist();parent=root+f'__OUTER_f{f}';pack=self.extension_seeds[(cohort,r,f)]
                    inner=get(cohort,'INNER',parent,train,4,pack['INNER_CV']['value'],test);th=get(cohort,'THRESHOLD',parent,train,4,pack['THRESHOLD_FOLDS']['value'],test)
                    cc=[]
                    for k,(ctr,cva) in enumerate(th):
                        sub=np.asarray(train)[ctr].tolist();cc.append(get(cohort,'THRESHOLD_FIT_CALIBRATION',parent+f'__THRESHOLD_f{k+1}',sub,3,pack[f'THRESHOLD_FIT_CALIBRATION_{k}']['value'],test+np.asarray(train)[cva].tolist()))
                    final=get(cohort,'FINAL_CALIBRATION',parent,train,3,pack['FINAL_CALIBRATION']['value'],test)
                    contexts.append(dict(r=r,f=f,split=parent,train=train,test=test,inner=inner,threshold=th,threshold_cal=cc,final_cal=final,seeds=pack))
            self.contexts[cohort]=contexts
        require(table.Context_ID.nunique()==480,'Unexpected number of extension fold contexts.')
    def prepare(self):
        require(self.ready,'All readiness checks must pass before preparing extension.')
        mode=self.config['MODE'];require(mode in MODES,'Invalid mode.')
        if mode=='CHECK_ONLY':print('CHECK_ONLY: no fold extension, catalogs or model fits created.');return
        self.recheck();receipt=self.run/'Step4_Phase11_PreFit_Freeze_Receipt.json';resume=mode in {'RECOVER_ONLY','RESUME_FITTING'}
        if resume:require(receipt.is_file(),'Missing pre-fit extension/candidate receipt; cannot regenerate on recovery.')
        self.catalogs={};allrows=[]
        if not resume:
            require(not (self.run/'Units').exists(),'New preparation cannot run after attempts exist.')
            extension=self.generate_extension();self.new(self.run/'Step4_Phase11_Fold_Extension_Manifest.csv',cb(extension))
        if resume:
            frozen=json.loads(receipt.read_text());require(frozen['Status']=='FROZEN_BEFORE_FITTING' and frozen['Source_SHA256']==self.source_sha and frozen['Shortlist_Decision_SHA256']==DECISION_SHA,'Phase 11 pre-fit receipt conflicts.')
            for path,h in frozen['Artifacts'].items():self.checked(path,h)
        extension_path=self.run/'Step4_Phase11_Fold_Extension_Manifest.csv';self.load_extension(read_csv(extension_path))
        identity=dict(Source_SHA256=self.source_sha,Phase9_Source_SHA256=P9_SOURCE_SHA,Software=self.environment,Shortlist_Decision_SHA256=DECISION_SHA,Original_Source_Hashes=dict(self.sources),Fold_Extension_SHA256=file_sha(extension_path),Procedures=sorted(CONFIRMED_IDS),Threads=1,Preprocessing=PROFILES,Repetitions=[4,5])
        # The frozen identity excludes newly bound extension/catalog files on resume.
        if resume:
            saved=json.loads((self.run/'Fitting_Identity.json').read_text());require(saved['Software']==self.environment and saved['Source_SHA256']==self.source_sha and saved['Fold_Extension_SHA256']==file_sha(extension_path),'Resume source/environment/folds differ.')
            for path,h in saved['Original_Source_Hashes'].items():self.checked(path,h)
            identity=saved
        self.new(self.run/'Fitting_Identity.json',jb(identity));self.identity_sha=sha(jb(identity));artifacts={str(extension_path):file_sha(extension_path),str(self.run/'Fitting_Identity.json'):self.identity_sha}
        pairs=sorted({(self.data[e['Input_ID']]['cohort'],e['Family']) for e in self.experiments})
        for cohort,family in pairs:
            domain=self.data[cohort+'_Core']['domain']
            for c in self.contexts[cohort]:
                key=cohort+'_'+family+'_'+c['split'];path=self.run/'Candidate_Catalogs'/(key+'.json');seed=c['seeds']['CANDIDATE_SAMPLING']['value']
                if resume:require(path.is_file(),'Missing frozen catalog on recovery; no resampling permitted.')
                if path.exists():entry=json.loads(path.read_text())
                else:
                    candidates=catalog(domain,family,seed);entry=dict(Catalog_Key=key,Fitting_Identity_SHA256=self.identity_sha,Seed=seed,Created_Before_Fitting=True,Candidates=candidates,Candidate_List_SHA256=sha(jb(candidates)));self.new(path,jb(entry))
                require(entry['Fitting_Identity_SHA256']==self.identity_sha and entry['Seed']==seed and entry['Created_Before_Fitting'] is True and sha(jb(entry['Candidates']))==entry['Candidate_List_SHA256'],'Frozen catalog identity differs.')
                candidates=entry['Candidates'];valid={json.dumps(p,sort_keys=True,separators=(',',':')) for p in space(domain,family)}
                require(len(candidates)==budget(domain,family) and len({r['Parameters_JSON'] for r in candidates})==len(candidates) and all(r['Parameters_JSON'] in valid for r in candidates) and [r['Candidate_Order'] for r in candidates]==list(range(1,len(candidates)+1)),'Frozen catalog budget/space/order differs.')
                self.catalogs[key]=dict(rows=candidates,path=path,sha=file_sha(path),key=key);artifacts[str(path)]=file_sha(path)
                allrows.extend(dict(row,Catalog_Key=key,Cohort=cohort,Model=FAMILIES[family],Repetition=c['r'],Outer_Fold=c['f'],Split_ID=c['split'],Candidate_Sampling_Seed=seed,Candidate_List_SHA256=entry['Candidate_List_SHA256']) for row in candidates)
        self.candidate_table=pd.DataFrame(allrows);require(len(self.catalogs)==30 and len(allrows)==590,'Expected 30 shortlist-only catalogs / 590 candidates.')
        index=self.run/'Step4_Shortlist_Stability_Candidate_Lists.csv';self.new(index,cb(self.candidate_table));artifacts[str(index)]=file_sha(index)
        if not resume:self.new(receipt,jb(dict(Status='FROZEN_BEFORE_FITTING',Created_At=datetime.now(TZ).isoformat(),Source_SHA256=self.source_sha,Shortlist_Decision_SHA256=DECISION_SHA,Artifacts=artifacts,Original_Phase5_Unchanged=True,Seed_Rules='Frozen plan Section 7.1; registered SHORTLIST_EXTENSION seeds',Candidate_Reuse='One immutable list per cohort/family/outer; never resampled on recovery')))
        self.checked(receipt);self.checked(extension_path)
        for path,h in artifacts.items():self.checked(path,h)
        self.prepared_extension=True
        print('Frozen extension: 20 cohort outer splits, all 480 nested contexts; 30 catalogs / 590 candidate rows. No model fitted.')
    def execution_gate(self):
        require(self.preflight_done,'Run readiness first.')
        if self.config['MODE'] not in {'FIT_NEW','RESUME_FITTING'}:return False,'FITTING_DISABLED_IN_'+self.config['MODE']
        if not self.ready or not self.prepared_extension:return False,'READINESS_OR_FROZEN_EXTENSION_MISSING'
        self.recheck();return True,'EXPLICIT_FITTING_MODE_READY'
    def launch(self):
        ok,reason=self.execution_gate()
        if not ok:print('No training launched:',reason);return
        lock=self.run/'.Fitting_Lock'
        if lock.exists() and self.config.get('ACKNOWLEDGE_NO_ACTIVE_RUN_AND_RELEASE_STALE_LOCK') is True:
            require(not any(lock.iterdir()),'Unexpected contents in fitting lock; no automatic removal.')
            self.new(self.run/'Actions'/('STALE_LOCK_RELEASE_'+uuid.uuid4().hex+'.json'),jb(dict(Explicit_User_Acknowledgement_No_Active_Run=True,At=datetime.now(TZ).isoformat(),Path=str(lock))))
            lock.rmdir()
        try:lock.mkdir()
        except FileExistsError:raise IntegrityError('Fitting lock exists: '+str(lock)+'. Confirm that no launch is active before handling a stale lock.')
        try:
            self.new(self.run/'Actions'/('ACTION_'+uuid.uuid4().hex+'.json'),jb(dict(Mode=self.config['MODE'],Time=datetime.now(TZ).isoformat(),Scope=sorted(CONFIRMED_IDS),Repetitions=[4,5])))
            for experiment in self.experiments:
                cohort=self.data[experiment['Input_ID']]['cohort']
                for context in self.contexts[cohort]:
                    require(context['r'] in [4,5] and experiment['Experiment_ID'] in CONFIRMED_IDS,'Original/nonshortlisted fitting is forbidden.')
                    cat=self.catalogs[cohort+'_'+experiment['Family']+'_'+context['split']];self.recheck();require(file_sha(cat['path'])==cat['sha'],'Catalog changed before fitting.')
                    if self.read_complete(experiment,context,cat) is not None:print('REUSED validated',experiment['Experiment_ID'],context['split']);continue
                    key,folder=self.unit(experiment,context);attempts=folder/'Attempts'
                    if attempts.exists() and any(attempts.iterdir()):require(self.config.get('RETRY_FAILED_UNITS') is True,'An interrupted/failed unit requires explicit RETRY_FAILED_UNITS=True: '+key)
                    attempt=attempts/('ATTEMPT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);attempt.mkdir(parents=True,exist_ok=False)
                    started=attempt/'Started_Before_Fitting.json';self.new(started,jb(dict(Unit_ID=key,Recorded_Before_Fitting=True,Fitting_Identity_SHA256=self.identity_sha,Catalog_SHA256=cat['sha'],Source_SHA256=self.source_sha,Started_At=datetime.now(TZ).isoformat())))
                    try:
                        console=attempt/'Execution_Console.log'
                        with console.open('x',encoding='utf-8') as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):tables=self.run_unit(experiment,context,attempt,cat)
                        outputs={}
                        for name,table in tables.items():
                            path=attempt/(name+'.csv');self.new(path,cb(table));outputs[name]=dict(Path=str(path),SHA256=file_sha(path))
                        saved={name:pd.read_csv(entry['Path'],float_precision='round_trip') for name,entry in outputs.items()};self.validate_tables(saved,experiment,context,cat)
                        self.new(folder/'Complete.json',jb(dict(Status='VALIDATED_COMPLETE',Unit_ID=key,Fitting_Identity_SHA256=self.identity_sha,Catalog_SHA256=cat['sha'],Outputs=outputs,Auxiliary_Files=[dict(Path=str(p),SHA256=file_sha(p)) for p in [console,started]],Completed_At=datetime.now(TZ).isoformat())))
                        print('COMPLETE',experiment['Experiment_ID'],context['split'],flush=True)
                    except BaseException as error:
                        for name,columns in [('runtime',['Stage','N_Train','Seconds','Status','Failure']),('warnings',['Stage','Category','Message','Status']),('audit',['Context','N_Train','Training_ID_Hash','Excluded_ID_Hash','Status'])]:
                            self.new(attempt/('Failure_'+name+'.csv'),cb(pd.DataFrame(self.logs[name],columns=columns)))
                        self.new(attempt/'Failure.json',jb(dict(Status='FAILED_OR_INTERRUPTED',Unit_ID=key,Error=repr(error),Traceback=traceback.format_exc(),Time=datetime.now(TZ).isoformat())))
                        print('FAILED; attempt preserved:',key,repr(error));raise
        finally:lock.rmdir()
    def aggregate(self):
        require(self.ready and self.prepared_extension,'Readiness and frozen extension must be loaded before aggregation.')
        self.recheck();parts={};status=[];unitchecks=[];allnew=[]
        for experiment in self.experiments:
            cohort=self.data[experiment['Input_ID']]['cohort'];n=0;attempts_count=0;failed=0;unresolved=0;retries=0
            for context in self.contexts[cohort]:
                cat=self.catalogs[cohort+'_'+experiment['Family']+'_'+context['split']];key,folder=self.unit(experiment,context)
                try:tables=self.read_complete(experiment,context,cat)
                except Exception as error:tables=None;unresolved+=1;unitchecks.append(dict(Check_ID=key,Status='FAIL',Critical=True,Details=str(error)))
                attempt_dirs=sorted((folder/'Attempts').iterdir()) if (folder/'Attempts').exists() else []
                attempts_count+=len(attempt_dirs);retries+=max(len(attempt_dirs)-1,0)
                completed_attempt=None
                if tables is not None:
                    completed_record=json.loads((folder/'Complete.json').read_text());completed_attempt=Path(completed_record['Outputs']['predictions']['Path']).parent.resolve()
                for attempt in attempt_dirs:
                    if attempt.resolve()!=completed_attempt:
                        failed+=1
                        record=json.loads((attempt/'Failure.json').read_text()) if (attempt/'Failure.json').exists() else dict(Error='Interrupted attempt with no Complete.json')
                        parts.setdefault('warnings',[]).append(pd.DataFrame([dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Stage='ATTEMPT',Category='FailedOrInterruptedAttempt',Message=record['Error'],Status='FAILED_ATTEMPT_RETAINED',Attempt_Path=str(attempt))]))
                        for log_key in ['runtime','warnings']:
                            log_path=attempt/('Failure_'+log_key+'.csv')
                            if log_path.is_file():
                                log=pd.read_csv(log_path,float_precision='round_trip')
                                if len(log):parts.setdefault(log_key,[]).append(log.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Attempt_Status='FAILED_ATTEMPT_RETAINED',Attempt_Path=str(attempt)))
                            elif log_key=='runtime':
                                parts.setdefault('runtime',[]).append(pd.DataFrame([dict(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split'],Stage='INTERRUPTED_ATTEMPT',Seconds=None,Status='UNAVAILABLE',Failure='Runtime log was not flushed before disconnection; do not assume zero seconds.',Attempt_Path=str(attempt))]))
                if tables is None:continue
                n+=1;unitchecks.append(dict(Check_ID=key,Status='PASS',Critical=True,Details='Hashes, candidates, saved nested fitting audit, training-only MCC threshold and recalculated metrics validated.'))
                allnew.append(tables['predictions'])
                for name,table in tables.items():parts.setdefault(name,[]).append(table.assign(Experiment_ID=experiment['Experiment_ID'],Split_ID=context['split']))
            status.append(dict(Procedure_ID=experiment['Experiment_ID'],Original_Validated_Evaluations=15,New_Validated_Evaluations=n,Required_New_Evaluations=10,Combined_Validated_Evaluations=15+n,Required_Combined_Evaluations=25,Status='COMPLETE' if n==10 and unresolved==0 else 'FAIL' if unresolved else 'INCOMPLETE',Total_Attempts=attempts_count,Retained_Failed_Or_Interrupted_Attempts=failed,Retries=retries))
        self.status_table=pd.DataFrame(status);self.new_predictions=pd.concat(allnew,ignore_index=True) if allnew else pd.DataFrame(columns=PRED_COLS)
        require(set(self.new_predictions.Experiment_ID)<=CONFIRMED_IDS and set(self.new_predictions.Repetition)<=set([4,5]),'Nonshortlist/original rows in new prediction output.')
        checks=list(self.checks)+unitchecks
        for row in self.status_table.itertuples():
            if row.New_Validated_Evaluations==10:
                p=self.new_predictions[self.new_predictions.Experiment_ID.eq(row.Procedure_ID)];exp=next(e for e in self.experiments if e['Experiment_ID']==row.Procedure_ID);ids=set(self.data[exp['Input_ID']]['y'].index)
                require(len(p)==2*len(ids) and not p.duplicated(['Repetition','Row_ID']).any() and all(set(p.loc[p.Repetition.eq(r),'Row_ID'])==ids for r in [4,5]),'New held-out employee coverage differs.')
        complete=self.status_table.Status.eq('COMPLETE').all() and len(self.status_table)==3 and all(c['Status']=='PASS' for c in checks if c['Critical'])
        checks.append(dict(Check_ID='THREE_PROCEDURES_30_NEW_75_COMBINED',Status='PASS' if complete else 'PENDING',Critical=True,Details=f"{int(self.status_table.New_Validated_Evaluations.sum())}/30 new and {int(self.status_table.Combined_Validated_Evaluations.sum())}/75 combined evaluations; original 45 preserved."))
        report=self.run/'Reports'/('REPORT_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6]);report.mkdir(parents=True,exist_ok=False);outputs={}
        def save(name,table):
            path=report/name;self.new(path,cb(table));outputs[name]=dict(Path=str(path),SHA256=file_sha(path))
        export_names={'inner':'Inner_Candidate_Scores','selected':'Selected_Candidates','calibration':'Calibration_Evidence','thresholds':'Threshold_Register','runtime':'Runtime','warnings':'Warnings_and_Failures','audit':'Training_Partition_Audit'}
        p=self.new_predictions.copy();p['Procedure_ID']=p.Experiment_ID;p['Model_Family']=p.Model
        p['Calibration_Evidence_ID']=p.Experiment_ID+'__'+p.Split_ID;p['Threshold_Evidence_ID']=p.Calibration_Evidence_ID
        p['All_Seed_IDs_JSON']=[json.dumps(self.extension_seeds[(self.data[next(e['Input_ID'] for e in self.experiments if e['Experiment_ID']==exp)]['cohort'],int(r),int(f))],sort_keys=True) for exp,r,f in zip(p.Experiment_ID,p.Repetition,p.Outer_Fold)]
        save('Step4_Shortlist_Stability_Predictions.csv',p)
        for key,suffix in export_names.items():save('Step4_Shortlist_Stability_'+suffix+'.csv',pd.concat(parts[key],ignore_index=True) if parts.get(key) else pd.DataFrame(columns=['Experiment_ID','Split_ID','Status']))
        save('Step4_Shortlist_Stability_Candidate_Lists.csv',self.candidate_table);save('Step4_Phase11_Experiment_Status.csv',self.status_table)
        results=[];summary=[]
        for experiment in self.experiments:
            exp=experiment['Experiment_ID'];original=self.original_predictions[self.original_predictions.Experiment_ID.eq(exp)];new=self.new_predictions[self.new_predictions.Experiment_ID.eq(exp)]
            scopes=[('ORIGINAL_COMMON_THREE_REPETITIONS',original,15),('NEW_TWO_REPETITIONS',new,10)]
            if len(new) and int(self.status_table.set_index('Procedure_ID').loc[exp,'New_Validated_Evaluations'])==10:scopes.append(('CONDITIONAL_SHORTLIST_FIVE_REPETITIONS',pd.concat([original,new],ignore_index=True),25))
            for scope,pred,n_expected in scopes:
                if pred.empty:continue
                metrics=self.metric_rows(pred,pooled=False);pooled=[]
                for r,g in pred.groupby('Repetition'):
                    temporary=self.metric_rows(g,pooled=True);pooled.append(temporary[temporary.Summary_Level.eq('REPETITION_POOLED')])
                pooled=pd.concat(pooled,ignore_index=True);metrics=pd.concat([metrics,pooled],ignore_index=True)
                metrics['Analysis_Scope']=scope;metrics['Procedure_ID']=exp;results.append(metrics)
                for (stream,metric),g in metrics[metrics.Summary_Level.eq('OUTER_SPLIT')].groupby(['Probability_Stream','Metric']):
                    a=pd.to_numeric(g.Value,errors='coerce').to_numpy(float);valid=np.isfinite(a);available=valid.all() and len(g)==n_expected;ideal=1 if metric=='Calibration_Slope' else 0 if metric=='Calibration_Intercept' else None
                    worst=float(a[np.argmax(abs(a-ideal))]) if available and ideal is not None else float(a.max() if metric in ['Brier_Score','Log_Loss'] else a.min()) if available and metric not in ['TN','FP','FN','TP'] else None
                    summary.append(dict(Procedure_ID=exp,Analysis_Scope=scope,Probability_Stream=stream,Metric=metric,Outer_Evaluation_Count=len(g),Expected_Outer_Evaluation_Count=n_expected,Mean=float(a.mean()) if available else None,SD=float(a.std(ddof=1)) if available else None,Median=float(np.median(a)) if available else None,Worst_Fold_Value=worst,Worst_Direction='farthest from '+str(ideal) if ideal is not None else 'not monotonic' if metric in ['TN','FP','FN','TP'] else 'maximum' if metric in ['Brier_Score','Log_Loss'] else 'minimum',Status='OK' if available else 'N/A',Reason='' if available else 'Incomplete scope or diagnostic unavailable; no silent averaging of fewer folds.'))
        save('Step4_Shortlist_Stability_Results.csv',pd.concat(results,ignore_index=True));save('Step4_Shortlist_Stability_Descriptive_Summaries.csv',pd.DataFrame(summary));save('Step4_Phase11_Verification.csv',pd.DataFrame(checks))
        text=['# Phase 11 shortlist stability check','','Status: '+('COMPLETE_VALIDATED_SHORTLIST_STABILITY' if complete else 'INCOMPLETE_SHORTLIST_STABILITY'),'', 'Only the three procedures confirmed by Hawraa Slaiman on 26 October 2026 are eligible. The original 15 outer evaluations per procedure remain immutable; only repetitions 4 and 5 (seeds 342 and 442) are added.','', '## Evaluation counts','',self.status_table.to_csv(index=False),'', '## Interpretation','', 'ORIGINAL_COMMON_THREE_REPETITIONS is the common main comparison. NEW_TWO_REPETITIONS describes only the added results. CONDITIONAL_SHORTLIST_FIVE_REPETITIONS is conditional on the recorded Phase 10 shortlist and cannot be compared as a fair five-repetition contest with procedures evaluated only three times. No shortlist changes or final model winner are made.','', 'Fold summaries report SD with ddof=1 and do not treat overlapping folds as independent observations. Pooled OOF results remain separate for each repetition. Calibration worst folds are farthest from slope 1 or intercept 0. Conditional intervals, when calculated in the separate interval cell, estimate mean repetition-pooled metrics and exclude retraining and model-selection uncertainty.','', 'Raw probabilities are retained for ranking and probability metrics only. No raw-stream class threshold is invented. All preprocessing, tuning, selected-only sigmoid ensemble=False calibration, training-only OOF MCC thresholds and guarded fit memberships reuse the exact verified Phase 9 implementation. No early stopping, resampling, weighting, compensation transformation or fairness-blind branch is added.','', 'Warnings, interrupted attempts and retries remain in their saved logs. Historical failures can coexist with a later validated completed retry; incomplete or corrupt units never count as complete.','', 'Phase 9 implementation SHA256: '+P9_SOURCE_SHA, 'Phase 11 executed source SHA256: '+self.source_sha,'', 'Environment: '+json.dumps(self.runtime_environment,sort_keys=True),'', 'Next: inspect interval evidence and verification. This notebook does not run Phase 12 or choose a Phase 14 winner.']
        path=report/'Step4_Phase11_Stability_Report.md';self.new(path,('\n'.join(text)+'\n').encode());outputs[path.name]=dict(Path=str(path),SHA256=file_sha(path))
        for name in ['Step4_Phase11_Fold_Extension_Manifest.csv','Step4_Phase11_PreFit_Freeze_Receipt.json','Fitting_Identity.json']:
            path=self.run/name;outputs[name]=dict(Path=str(path),SHA256=file_sha(path))
        self.last_report=report;self.aggregate_complete=bool(complete);self.report_outputs=outputs;self.aggregate_checks=checks
        self.save_evidence('COMPLETE_VALIDATED_SHORTLIST_STABILITY' if complete else 'INCOMPLETE_SHORTLIST_STABILITY')
        return self.status_table
    def save_evidence(self,status):
        self.recheck();checks=list(self.aggregate_checks)
        if self.aggregate_complete and not getattr(self,'intervals_finished',False):checks.append(dict(Check_ID='CONDITIONAL_INTERVALS',Status='PENDING',Critical=False,Details='Run the separate saved-prediction interval cell; fitting is already complete.'))
        record=dict(Status=status,Run_Directory=str(self.run),Report_Directory=str(self.last_report),Created_At=datetime.now(TZ).isoformat(),Executed_Source=dict(Path=str(self.source_path),SHA256=self.source_sha,Recorded_Before_Fitting=True,Exact_Hashed_File_Executed=True,Initial_Capture_Record=str(self.run/'Source_Capture_Before_Execution.json')),Phase9_Implementation=dict(Path=str(self.p9_source),SHA256=P9_SOURCE_SHA,Evidence_SHA256=P9_EVIDENCE_SHA),Environment=self.runtime_environment,Software=self.environment,Mode=self.config['MODE'],Shortlist_Decision_ID=self.decision['Decision_ID'],Shortlist_Decision_SHA256=DECISION_SHA,Procedures=sorted(CONFIRMED_IDS),Original_Evaluations_Preserved=45,New_Validated_Evaluations=int(self.status_table.New_Validated_Evaluations.sum()),Required_New_Evaluations=30,Combined_Validated_Evaluations=int(self.status_table.Combined_Validated_Evaluations.sum()),Original_Reruns=0,Nonshortlisted_Procedures_Run=0,Conditional_Five_Repetition_Analysis=True,Final_Winner_Selected=False,Phase12_Executed=False,Prior_Warning_Review=self.prior_warning_review,Source_Paths_And_Hashes=dict(self.sources),Outputs=dict(self.report_outputs),Checks=checks)
        # New evidence snapshots on every call; old reports are immutable.
        name='Step4_Phase11_Run_Evidence.json' if not (self.last_report/'Step4_Phase11_Run_Evidence.json').exists() else 'Step4_Phase11_Run_Evidence_With_Intervals.json'
        self.new(self.last_report/name,jb(record));print('PHASE 11:',status,'; report:',self.last_report)
    def conditional_intervals(self):
        require(getattr(self,'aggregate_complete',False),'Validate all 30 new units before five-repetition intervals.')
        self.recheck();outputs=self.p10['Output_Files']
        samplepath=self.checked(outputs['Step4_Conditional_Bootstrap_Samples.csv']['Path'],outputs['Step4_Conditional_Bootstrap_Samples.csv']['SHA256'])
        chunks=[]
        for chunk in pd.read_csv(samplepath,chunksize=100000,float_precision='round_trip'):
            chunks.append(chunk[chunk.Procedure_ID.isin(CONFIRMED_IDS)])
        original_samples=pd.concat(chunks,ignore_index=True);new_samples=[];combined_samples=[];invalid=[];weight_records=[]
        for cohort in ['IBM','HR_Primary']:
            weight_key='Bootstrap/'+cohort+'_Employee_Frequencies.npz';wp=self.checked(outputs[weight_key]['Path'],outputs[weight_key]['SHA256'])
            with np.load(wp,allow_pickle=False) as saved:
                W=saved['Frequencies'].astype(float);ids=saved['Row_ID'].tolist();seed=int(saved['Seed'][0])
            require(seed==9000 and W.shape==(2000,len(ids)) and len(set(ids))==len(ids) and np.all(W.sum(1)==len(ids)),'Original bootstrap employee-frequency design differs.')
            require(ids==sorted(self.data[cohort+'_Core']['y'].index.tolist()),'Bootstrap employee ID alignment differs.')
            weight_records.append(dict(Cohort=cohort,Reused_Phase10_Weights_Path=str(wp),SHA256=file_sha(wp),Seed=9000,N_Resamples=2000,Method='Same employee-frequency weights for all five repetitions and matched shortlisted procedures; original three-repetition bootstrap means reused by replicate ID.'))
            for experiment in [e for e in self.experiments if self.data[e['Input_ID']]['cohort']==cohort]:
                exp=experiment['Experiment_ID'];p=self.new_predictions[self.new_predictions.Experiment_ID.eq(exp)]
                for stream,column in [('CALIBRATED','Calibrated_Probability'),('UNCALIBRATED','Uncalibrated_Probability')]:
                    repvalues=[]
                    for r in [4,5]:
                        g=p[p.Repetition.eq(r)].set_index('Row_ID').loc[ids];y=g.Observed_Target.to_numpy(int);prob=g[column].to_numpy(float);blocks=[]
                        for start in range(0,2000,50):
                            weights=W[start:start+50];values,valid,_=weighted_metrics(y,prob,weights,g.Predicted_Class if stream=='CALIBRATED' else None,diagnostics=False)
                            slope,intercept,reasons=bootstrap_diagnostics(y,prob,weights);values['Calibration_Slope']=slope;values['Calibration_Intercept']=intercept
                            for a in values.values():a[~valid]=np.nan
                            for j in np.flatnonzero(~valid):invalid.append(dict(Procedure_ID=exp,Probability_Stream=stream,Repetition=r,Replicate=start+int(j)+1,Metric='ALL',Reason='Single observed class in resample'))
                            for j,reason in enumerate(reasons):
                                if reason!='OK':invalid.append(dict(Procedure_ID=exp,Probability_Stream=stream,Repetition=r,Replicate=start+j+1,Metric='Calibration_Slope;Calibration_Intercept',Reason=str(reason)))
                            blocks.append(pd.DataFrame(values))
                        repvalues.append(pd.concat(blocks,ignore_index=True))
                    for metric in repvalues[0]:
                        old=original_samples[original_samples.Procedure_ID.eq(exp)&original_samples.Probability_Stream.eq(stream)&original_samples.Metric.eq(metric)].sort_values('Replicate')
                        require(len(old)==2000 and old.Replicate.tolist()==list(range(1,2001)) and old.Available_Planned_Repetitions.eq(3).all(),'Original bootstrap records have invalid support or replicate IDs.')
                        matrix=np.stack([a[metric].to_numpy(float) for a in repvalues]);counts=np.isfinite(matrix).sum(0);totals=np.nansum(matrix,axis=0)
                        mean_new=np.divide(totals,counts,out=np.full(2000,np.nan),where=counts>0);oldmean=old.Value.to_numpy(float)
                        require(np.isfinite(oldmean).all(),'Original conditional sample has missing values.')
                        mean_all=(3*oldmean+totals)/(3+counts)
                        for scope,mean,count in [('NEW_TWO_REPETITIONS',mean_new,counts),('CONDITIONAL_SHORTLIST_FIVE_REPETITIONS',mean_all,3+counts)]:
                            target=new_samples if scope=='NEW_TWO_REPETITIONS' else combined_samples
                            target.extend(dict(Procedure_ID=exp,Analysis_Scope=scope,Probability_Stream=stream,Metric=metric,Replicate=i+1,Value=float(mean[i]) if np.isfinite(mean[i]) else None,Available_Planned_Repetitions=int(count[i])) for i in range(2000))
                    print('BOOTSTRAP',exp,stream,'two new repetitions complete; original three preserved and combined',flush=True)
        samples=pd.DataFrame(new_samples+combined_samples);intervals=[]
        for key,g in samples.groupby(['Procedure_ID','Analysis_Scope','Probability_Stream','Metric']):
            a=pd.to_numeric(g.Value,errors='coerce').to_numpy(float);valid=np.isfinite(a);required=2 if key[1]=='NEW_TWO_REPETITIONS' else 5;support=g.Available_Planned_Repetitions.eq(required);n=int(valid.sum());lo,hi=np.quantile(a[valid],[.025,.975],method='linear') if n>=2 else (None,None)
            intervals.append(dict(Procedure_ID=key[0],Analysis_Scope=key[1],Probability_Stream=key[2],Metric=key[3],Conditional_95_Lower=lo,Conditional_95_Upper=hi,Valid_Resamples=n,Invalid_Resamples=2000-n,Replicates_With_All_Planned_Repetitions=int(support.sum()),CI_Status='OK' if n==2000 and support.all() else 'PENDING_SUPPORT_REVIEW' if n>=2 else 'NOT_ESTIMABLE',CI_Estimand='Mean of planned repetition-pooled saved-prediction metrics; not mean of outer-fold metrics',CI_Method='2000 paired employee-level percentile bootstrap; seed 9000; conditional on Phase 10 shortlist; excludes retraining and selection uncertainty'))
        oldpath=self.checked(outputs['Step4_Aggregated_Performance.csv']['Path'],outputs['Step4_Aggregated_Performance.csv']['SHA256']);old=pd.read_csv(oldpath,float_precision='round_trip');old=old[old.Procedure_ID.isin(CONFIRMED_IDS)].copy();old['Analysis_Scope']='ORIGINAL_COMMON_THREE_REPETITIONS'
        retain=['Procedure_ID','Analysis_Scope','Probability_Stream','Metric','Conditional_95_Lower','Conditional_95_Upper','Valid_Resamples','CI_Status','CI_Estimand','CI_Method'];interval_table=pd.concat([old[retain],pd.DataFrame(intervals)],ignore_index=True)
        interval_report=self.last_report/'Conditional_Intervals';interval_report.mkdir(parents=True,exist_ok=False)
        for name,table in [('Step4_Shortlist_Stability_Conditional_Intervals.csv',interval_table),('Step4_Phase11_Bootstrap_Samples.csv',samples),('Step4_Phase11_Bootstrap_Invalid_Records.csv',pd.DataFrame(invalid,columns=['Procedure_ID','Probability_Stream','Repetition','Replicate','Metric','Reason']))]:
            path=interval_report/name;self.new(path,cb(table));self.report_outputs['Conditional_Intervals/'+name]=dict(Path=str(path),SHA256=file_sha(path))
        path=interval_report/'Step4_Phase11_Bootstrap_Design.json';self.new(path,jb(weight_records));self.report_outputs['Conditional_Intervals/'+path.name]=dict(Path=str(path),SHA256=file_sha(path))
        self.intervals_finished=True;self.aggregate_checks.append(dict(Check_ID='CONDITIONAL_INTERVALS',Status='PASS' if interval_table.CI_Status.eq('OK').all() else 'PENDING',Critical=False,Details='Original three, new two and conditional five repetition intervals explicitly separate; effective support and invalid diagnostic records retained.'))
        self.save_evidence('COMPLETE_VALIDATED_SHORTLIST_STABILITY_WITH_INTERVALS' if interval_table.CI_Status.eq('OK').all() else 'COMPLETE_FITTING_INTERVAL_SUPPORT_PENDING')
        return interval_table
