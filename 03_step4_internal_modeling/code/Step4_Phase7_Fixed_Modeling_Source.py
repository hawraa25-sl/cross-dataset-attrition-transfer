# Cell 1 — explicit paths and approved preprocessing
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv, hashlib, importlib.metadata, inspect, io, json, math, os, platform, re, sys, tempfile, time, traceback, warnings, zipfile
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.linear_model import LogisticRegression
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import get_scorer, average_precision_score, roc_auc_score, brier_score_loss, log_loss, matthews_corrcoef
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits, threadpool_info
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
PROJECT_DIR = Path('/content/drive/MyDrive/Step4_Project')
PHASE4_RECEIPT_PATH = PROJECT_DIR / '01_analysis_plan/Step4_Freeze_Receipt.json'
FROZEN_PLAN_PATH = PROJECT_DIR / '01_analysis_plan/Step4_Statistical_Analysis_Plan_v3_Frozen.docx'
PHASE5_DIR = PROJECT_DIR / '05_fold_manifests'
PHASE5_RECEIPT_PATH = PHASE5_DIR / 'Step4_Phase5_Fold_Freeze_Receipt.json'
OUTER_MANIFEST_PATH = PHASE5_DIR / 'Step4_Outer_Fold_Manifest.csv'
INNER_MANIFEST_PATH = PHASE5_DIR / 'Step4_Inner_Fold_Manifest.csv'
AUXILIARY_MANIFEST_PATH = PHASE5_DIR / 'Step4_Auxiliary_Fold_Manifest.csv'
IBM_CORE_PATH = None
FROZEN_INPUT_MANIFEST_PATH = None
OUTPUT_DIR = PROJECT_DIR / '07_prototype'
TZ = ZoneInfo('Asia/Beirut')
CODE_VERSION = 'Phase7_IBM_Core_L2_Approved_v2'
REVIEWED_FROZEN_PLAN_SHA256 = '86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33'
OUTER_SEEDS = {1: 42, 2: 142, 3: 242}
PHASE5_OUTPUTS = {'Step4_Outer_Fold_Manifest.csv', 'Step4_Inner_Fold_Manifest.csv', 'Step4_Auxiliary_Fold_Manifest.csv', 'Step4_Fold_Input_Bindings.csv', 'Step4_Fold_Seed_Usage.csv', 'Step4_Fold_Validation_Report.csv', 'Step4_Phase5_Execution_Verification.json'}
C_VALUES = [0.001, 0.01, 0.1, 1.0, 10.0]
NUMERIC_FEATURES = ['Age', 'DistanceFromHome', 'Education', 'JobLevel', 'MonthlyIncome', 'StockOptionLevel']
CATEGORICAL_FEATURES = ['BusinessTravel', 'Department', 'EducationField', 'Gender', 'JobRole', 'MaritalStatus']
MISSING_TOKEN = '__MISSING__'
CLARIFICATION_PATH = PROJECT_DIR / '01_analysis_plan/Step4_Implementation_Clarification_01_IBM_Core_Preprocessing.docx'
REVIEWED_CLARIFICATION_SHA256 = 'f1b3a3b13850130009f92fa76941b38aa6d1110e0ea663491e40c628a07a96bd'
UPDATED_CHANGE_REGISTER_PATH = PROJECT_DIR / '02_governance_registers/Step4_Change_and_Deviation_Register_v2_20261020.csv'
CLARIFICATION_ENTRY_ID = 'IMPLEMENTATION_CLARIFICATION_01_IBM_CORE_PREPROCESSING_20261020'
FEATURE_DICTIONARY_PATH = Path('/content/drive/MyDrive/Step4_Project/03_input_verification/Unified_Feature_Dictionary_v2.csv')
REVIEWED_DICTIONARY_SHA256 = 'f0e61a55ab8e285f23a01e7e539e08784f4067f3bdaa7b3790b4857478ea5e67'
RESULTS_AT_APPROVAL = 'REFERENCE_BASELINES_ONLY_NO_FITTED_CANDIDATE_RESULTS'
RUN_FULL_REPRODUCIBILITY_REFIT = False
PREVIOUS_PREDICTIONS_PATH = None
NUMERIC_IMPUTATION = 'median'
NUMERIC_ATOL = 1e-10
NUMERIC_RTOL = 1e-08
TIE_ATOL = 1e-12
LOG_LOSS_EPSILON = 1e-06


# %%

# Cell 2 — reuse Drive mounted by the parent notebook
if 'google.colab' not in sys.modules or not Path('/content').is_dir():
    raise RuntimeError('Run in actual Google Colab. No local run is claimed as Colab execution.')
from google.colab import drive
if not PROJECT_DIR.is_dir():
    raise RuntimeError('Drive project is unavailable in the child. Mount Drive in control Cell 2 before launching a new execution.')
if not PROJECT_DIR.is_dir():
    raise FileNotFoundError(PROJECT_DIR)
print('Phase 7 only: IBM Core, standard L2 Logistic Regression, unweighted primary settings.')


# %%

# Cell 3 — read-only identity and schema helpers
def require(condition, message):
    if not condition:
        raise ValueError('FAIL: ' + message)

def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()

def hash_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def json_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode('utf-8')

def csv_bytes(frame):
    return frame.fillna('').to_csv(index=False, lineterminator='\n', float_format='%.17g').encode('utf-8-sig')

def csv_read(path):
    raw = Path(path).read_bytes()
    names = next(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
    require(len(names) == len(set(names)), f'Duplicate CSV headings: {path}')
    return pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)

def need_columns(frame, names, label):
    require(set(names).issubset(frame.columns), f'{label}: missing columns {sorted(set(names)-set(frame.columns))}')

def project_path(value):
    p = Path(value)
    if not p.is_absolute():
        p = PROJECT_DIR / p
    p = p.resolve()
    require(p.is_relative_to(PROJECT_DIR.resolve()), f'Path outside explicit project: {p}')
    return p

def checked(path, expected, sources, label):
    path = project_path(path)
    require(path.is_file(), f'Missing {label}: {path}')
    observed = hash_file(path)
    require(observed == expected, f'{label} hash conflict: {path}\nExpected {expected}\nObserved {observed}')
    sources[str(path)] = observed
    print('PASS:', label, path)
    return path

def recheck_sources(sources):
    for path, expected in sources.items():
        require(Path(path).is_file() and hash_file(path) == expected,
                f'Source changed during execution: {path}. Stop without modifying frozen files.')

def integer(value):
    require(bool(re.fullmatch(r'\d+(?:\.0+)?', str(value))), f'Invalid integer metadata: {value!r}')
    return int(str(value).split('.')[0])

def plan_text(path):
    ns = {'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
    return '\n'.join(''.join(t.text or '' for t in p.findall('.//w:t', ns))
                     for p in root.findall('.//w:p', ns))



def atomic_new(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        require(path.read_bytes()==data,f'Existing run file differs; no overwrite: {path}')
        return
    fd,temp=tempfile.mkstemp(prefix='.phase7_',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        require(not path.exists(),f'Concurrent run output appeared: {path}')
        with path.open('xb') as target:
            target.write(Path(temp).read_bytes());target.flush();os.fsync(target.fileno())
    finally:
        if Path(temp).exists():Path(temp).unlink()




# %%

# Cell 4 — verify source receipts, all frozen hashes and governing methods
def load_authorities():
    require(PHASE4_RECEIPT_PATH.is_file() and PHASE5_RECEIPT_PATH.is_file(),
            'Phase 4 or Phase 5 freeze receipt is absent. Stop before fitting.')
    p4 = json.loads(PHASE4_RECEIPT_PATH.read_text(encoding='utf-8'))
    p5 = json.loads(PHASE5_RECEIPT_PATH.read_text(encoding='utf-8'))
    sources = {}
    for p in [PHASE4_RECEIPT_PATH, PHASE5_RECEIPT_PATH]:
        sources[str(p.resolve())] = hash_file(p)
    require(p4.get('Status') == 'Frozen before comparative model results', 'Phase 4 freeze status is invalid.')
    require(p5.get('Status') == 'FROZEN_VALIDATED_FOLDS', 'Phase 5 is not a validated fold freeze.')
    require(p4.get('Frozen_Plan_SHA256') == p5.get('Frozen_Plan_SHA256') == REVIEWED_FROZEN_PLAN_SHA256,
            'CONFLICT: frozen plan identity differs from the reviewed v3 plan. Review before predictions.')
    require(project_path(p4['Frozen_Plan_Path']) == FROZEN_PLAN_PATH.resolve(), 'Frozen plan path conflict.')
    checked(FROZEN_PLAN_PATH, REVIEWED_FROZEN_PLAN_SHA256, sources, 'Reviewed frozen plan')
    # Phase 5 bound its Phase 4 evidence and actual inputs. Rehash every source.
    bindings = p5.get('Source_Hashes', {})
    require(isinstance(bindings, dict) and len(bindings) > 0, 'Phase 5 source bindings are missing.')
    require(bindings.get(str(PHASE4_RECEIPT_PATH.resolve())) == hash_file(PHASE4_RECEIPT_PATH),
            'Phase 5 is bound to a different Phase 4 receipt.')
    for path, expected in bindings.items():
        checked(path, expected, sources, 'Phase 5 bound source')
    require(set(p5.get('Outputs', {})) == PHASE5_OUTPUTS, 'Phase 5 output set is incomplete or unexpected.')
    for name, entry in p5['Outputs'].items():
        path = PHASE5_DIR / name
        require(project_path(entry['path']) == path.resolve(), f'Phase 5 output-path conflict: {name}')
        checked(path, entry['sha256'], sources, f'Frozen {name}')
    require(p5.get('Main_Only') is True and p5.get('Repetitions') == [1,2,3],
            'CONFLICT: Phase 5 receipt does not describe main repetitions 1–3.')
    validation = csv_read(PHASE5_DIR/'Step4_Fold_Validation_Report.csv')
    need_columns(validation, ['Check_ID','Status'], 'Fold validation report')
    require(len(validation) > 0 and validation.Check_ID.is_unique and validation.Status.eq('PASS').all(),
            'A frozen fold-validation check is unresolved or duplicated.')
    require(p5.get('Validation_Count') == len(validation), 'Fold receipt/report validation counts differ.')
    execution = json.loads((PHASE5_DIR/'Step4_Phase5_Execution_Verification.json').read_text(encoding='utf-8'))
    require(execution.get('Status') == 'VALIDATED_BEFORE_FREEZE'
            and execution.get('Source_Hashes') == bindings
            and execution.get('Validation_Count') == len(validation), 'Phase 5 execution evidence differs.')
    phase4_id = p4.get('Execution_ID','')
    require(bool(re.fullmatch(r'PHASE4_\d{8}T\d+', phase4_id)), 'Invalid Phase 4 execution identifier.')
    audit = PROJECT_DIR/'04_environment/Phase4_Audit'/phase4_id
    snapshot = audit/'Frozen_Artifact_Snapshot'
    frozen = {}
    for key, entry in p4['Artifacts'].items():
        original = project_path(entry['path'])
        frozen[key] = checked(snapshot/original.name, entry['sha256'], sources, f'Phase 4 frozen {key}')
        checked(original, entry['sha256'], sources, f'Phase 4 record {key}')
    gates = csv_read(audit/'Step4_Phase4_Freeze_Checklist.csv')
    require(len(gates) == 10 and set(gates.Condition) == {str(i) for i in range(1,11)}
            and gates.Status.eq('PASS').all(), 'Phase 4 checklist is not ten distinct PASS conditions.')
    text = plan_text(FROZEN_PLAN_PATH)
    for rule in ['Inner AP ties within 1e-12', 'LR smaller C', 'three-fold sigmoid calibration',
                 'ensemble=False', 'four-fold training-side OOF', '6000+10s+k', 'higher cutoff',
                 'sentinel strictly above 1', 'Pooled OOF metrics are computed separately for each repetition']:
        require(rule in text, f'CONFLICT: expected governing prototype method rule unavailable: {rule}')
    print('PASS: reviewed frozen model-selection, calibration and threshold rules identified.')
    print('Inner and auxiliary assignments will be loaded and validated before fitting.')
    return p4, p5, frozen, sources

PHASE4_RECEIPT,PHASE5_RECEIPT,FROZEN_RECORDS,SOURCE_HASHES=load_authorities()






# %%

# Cell 5 — load the approved IBM input, exact search register and every seed context
def ibm_input_and_registers():
    manifest_path=FROZEN_RECORDS['inputs']
    if FROZEN_INPUT_MANIFEST_PATH is not None:
        require(project_path(FROZEN_INPUT_MANIFEST_PATH)==manifest_path.resolve(),'Configured frozen manifest path differs from the receipt-bound snapshot.')
    manifest=csv_read(manifest_path)
    selected=manifest[manifest.Input_ID.eq('IBM_Core')]
    require(len(selected)==1,'IBM_Core must have one unique verified manifest entry.')
    row=selected.iloc[0]
    require(row.Dataset=='IBM' and row.Target_Version=='IBM' and row.Feature_Configuration=='Core'
            and row.Verification_Status=='VERIFIED','IBM Core manifest identity/status conflict.')
    input_path=project_path(row.Relative_Path)
    if IBM_CORE_PATH is not None:require(project_path(IBM_CORE_PATH)==input_path,'Explicit IBM path differs from verified manifest.')
    checked(input_path,row.SHA256,SOURCE_HASHES,'IBM Core input')
    require(PHASE5_RECEIPT['Source_Hashes'].get(str(input_path))==row.SHA256,'Phase 5 input binding differs.')
    raw=csv_read(input_path)
    require(len(raw)==integer(row.Rows)==1470 and len(raw.columns)==integer(row.Columns)==14,'Unexpected IBM Core dimensions.')
    require(raw.Row_ID.is_unique and raw.Row_ID.ne('').all() and set(raw.Attrition)=={'0','1'},'Invalid IBM IDs/targets.')
    predictors=json.loads(row.Predictor_List)
    require(len(predictors)==12 and predictors==[c for c in raw if c not in ['Row_ID','Attrition']],
            'Predictor order/list differs from frozen input manifest.')
    require(set(predictors)==set(NUMERIC_FEATURES+CATEGORICAL_FEATURES)
            and len(set(NUMERIC_FEATURES+CATEGORICAL_FEATURES))==12,'Approved type lists must partition the exact approved predictors.')
    X=raw.set_index('Row_ID')[predictors].copy()
    y=raw.set_index('Row_ID').Attrition.astype(int).copy()
    for column in NUMERIC_FEATURES:X[column]=pd.to_numeric(X[column].mask(X[column].eq('')),errors='raise')
    require(np.isfinite(X[NUMERIC_FEATURES].to_numpy(float)[~X[NUMERIC_FEATURES].isna().to_numpy()]).all(),'Nonfinite numeric input; investigate without repairing frozen data.')
    print('Actual missing-value counts:',X.isna().sum().to_dict())
    for column in CATEGORICAL_FEATURES:
        require(not X[column].eq(MISSING_TOKEN).any(),f'Missing token collides with real category: {column}')
        X[column]=X[column].mask(X[column].eq(''),np.nan).astype(object)
    require('Row_ID' not in X and 'Attrition' not in X,'Identifier/target leakage into X.')
    search=csv_read(FROZEN_RECORDS['search'])
    require(search.Search_ID.is_unique,'Duplicate frozen search IDs.')
    for parameter,expected in [('C','0.001, 0.01, 0.1, 1, 10'),('Penalty','L2 only'),('Solver','lbfgs fixed'),('max_iter','5000 fixed')]:
        r=search[search.Search_ID.eq('IBM_LR_UNWEIGHTED_'+parameter)]
        require(len(r)==1 and r.iloc[0].Candidate_Values==expected and integer(r.iloc[0].Budget)==5
                and r.iloc[0].Confirmation_Status=='CONFIRMED',f'CONFLICT in frozen IBM LR search: {parameter}')
    experiments=csv_read(FROZEN_RECORDS['experiments'])
    registered=experiments[(experiments.Dataset=='IBM')&(experiments.Feature_Configuration=='Core')
        &(experiments.Model_Family=='Standard L2 Logistic Regression')&(experiments.Analysis_Role=='PRIMARY')]
    require(len(registered)==1 and registered.iloc[0].Weighting_Branch=='UNWEIGHTED','IBM Core primary unweighted LR scope is not uniquely registered.')
    predictor_hash=hash_bytes(json.dumps(predictors,ensure_ascii=False,separators=(',',':')).encode())
    require(registered.iloc[0].Predictor_List_Hash==predictor_hash,'Experiment predictor-list hash differs.')
    seed_table=csv_read(FROZEN_RECORDS['seeds'])
    require(seed_table.seed_id.is_unique,'Duplicate frozen seed contexts.')
    seed_table=seed_table.set_index('seed_id')
    packs={}
    for repetition in [1,2,3]:
        for fold in range(1,6):
            s=5*(repetition-1)+fold-1
            expected={'OUTER_SPLIT':OUTER_SEEDS[repetition],'INNER_CV':1000+s,'CANDIDATE_SAMPLING':2000+s,
                      'ESTIMATOR':3000+s,'THRESHOLD_FOLDS':4000+s,'FINAL_CALIBRATION':7000+s}
            expected.update({f'THRESHOLD_FIT_CALIBRATION_{k}':6000+10*s+k for k in range(4)})
            pack={}
            for component,value in expected.items():
                key=f'IBM_r{repetition}_outer' if component=='OUTER_SPLIT' else f'IBM_r{repetition}_f{fold}_{component}'
                require(key in seed_table.index and integer(seed_table.loc[key,'seed'])==value,f'CONFLICT: seed context {key}')
                pack[component]={'id':key,'value':value}
            packs[(repetition,fold)]=pack
    print('PASS: 12 approved IBM Core predictors; exhaustive five-C unweighted LR search; all seed contexts.')
    return X,y,input_path,manifest_path,predictors,packs

X_DATA,Y_DATA,RESOLVED_IBM_PATH,RESOLVED_MANIFEST_PATH,APPROVED_FEATURES,SEED_PACKS=ibm_input_and_registers()
print('Resolved IBM path:',RESOLVED_IBM_PATH)
print('Frozen input manifest:',RESOLVED_MANIFEST_PATH)





# %%

# Cell 6 — validate the frozen outer, inner, threshold and calibration memberships
def ibm_manifest(path,columns):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:head=next(csv.reader(stream))
    require(len(head)==len(set(head)) and set(columns).issubset(head),f'Fold schema conflict: {path}')
    pieces=[]
    for chunk in pd.read_csv(path,usecols=columns,dtype=str,keep_default_na=False,chunksize=50000):
        pieces.append(chunk[(chunk.Dataset=='IBM')&(chunk.Target_Version=='IBM')])
    return pd.concat(pieces,ignore_index=True)

def checked_cv(frame,parent_ids,context_column,seed_column,expected_seed,n_folds,label,expected_names):
    parent_ids=list(parent_ids)
    require(frame[context_column].nunique()==n_folds and set(frame[context_column])==set(expected_names),f'{label}: context set differs.')
    require(not frame.duplicated([context_column,'Row_ID']).any(),f'{label}: duplicate membership.')
    index={row_id:i for i,row_id in enumerate(parent_ids)}
    splits=[];validation_ids=[]
    for name in expected_names:
        part=frame[frame[context_column]==name]
        require(set(part.Assignment_Role)=={'TRAIN','VALIDATION'} and set(part.Row_ID)==set(parent_ids)
                and part[seed_column].map(integer).eq(expected_seed).all(),f'{label}: membership/seed mismatch in {name}')
        train=part.loc[part.Assignment_Role=='TRAIN','Row_ID'].tolist()
        valid=part.loc[part.Assignment_Role=='VALIDATION','Row_ID'].tolist()
        require(len(train)>0 and len(valid)>0 and not set(train).intersection(valid),f'{name}: invalid partition.')
        require(set(Y_DATA.loc[train])=={0,1} and set(Y_DATA.loc[valid])=={0,1},f'{name}: missing target class.')
        splits.append((np.array([index[i] for i in train]),np.array([index[i] for i in valid])))
        validation_ids.extend(valid)
    require(len(validation_ids)==len(parent_ids) and len(set(validation_ids))==len(parent_ids),f'{label}: validation coverage is not exactly once.')
    return splits

def frozen_split_contexts():
    outer=ibm_manifest(OUTER_MANIFEST_PATH,['Dataset','Target_Version','Row_ID','Repetition','Outer_Fold','Outer_Seed','Split_ID','Assignment_Role','Input_Hash'])
    inner=ibm_manifest(INNER_MANIFEST_PATH,['Dataset','Target_Version','Row_ID','Repetition','Outer_Fold','Parent_Split_ID','inner_split_id','Inner_CV_Seed','Assignment_Role','Input_Hash'])
    aux=ibm_manifest(AUXILIARY_MANIFEST_PATH,['Dataset','Target_Version','Row_ID','Repetition','Outer_Fold','Context_Type','context_id','parent_training_id','seed','Assignment_Role','Input_Hash'])
    expected_hash=hash_file(RESOLVED_IBM_PATH)
    for frame in [outer,inner,aux]:
        require(frame.Input_Hash.eq(expected_hash).all(),'Fold/input hashes differ.')
        frame['Repetition']=frame.Repetition.map(integer);frame['Outer_Fold']=frame.Outer_Fold.map(integer)
        require(set(zip(frame.Repetition,frame.Outer_Fold))=={(r,f) for r in [1,2,3] for f in range(1,6)},'Frozen main scope differs.')
    require(len(outer)==1470*15 and not outer.duplicated(['Split_ID','Row_ID']).any(),'Outer rows/key count differs.')
    require(not aux.duplicated(['context_id','Row_ID']).any(),'Duplicate auxiliary membership key.')
    require(set(aux.Context_Type)=={'THRESHOLD','THRESHOLD_FIT_CALIBRATION','FINAL_CALIBRATION'},'Unexpected auxiliary layer.')
    counts=outer[outer.Assignment_Role=='TEST'].groupby(['Repetition','Row_ID']).size()
    require(len(counts)==1470*3 and counts.eq(1).all(),'Outer-test coverage differs.')
    contexts=[]
    for repetition in [1,2,3]:
        for fold in range(1,6):
            parent=f'IBM__MAIN_r{repetition}__OUTER_f{fold}'
            part=outer[(outer.Repetition==repetition)&(outer.Outer_Fold==fold)]
            require(set(part.Split_ID)=={parent} and part.Outer_Seed.map(integer).eq(OUTER_SEEDS[repetition]).all(),f'{parent}: split/seed conflict.')
            train=part.loc[part.Assignment_Role=='TRAIN','Row_ID'].tolist();test=part.loc[part.Assignment_Role=='TEST','Row_ID'].tolist()
            require(len(train)==1176 and len(test)==294 and set(train).isdisjoint(test)
                    and set(train).union(test)==set(X_DATA.index),f'{parent}: invalid outer membership.')
            seeds=SEED_PACKS[(repetition,fold)]
            inn=inner[(inner.Repetition==repetition)&(inner.Outer_Fold==fold)]
            require(inn.Parent_Split_ID.eq(parent).all(),f'{parent}: inner parent differs.')
            inncv=checked_cv(inn,train,'inner_split_id','Inner_CV_Seed',seeds['INNER_CV']['value'],4,parent+' INNER',
                             [f'{parent}__INNER_f{k}' for k in range(1,5)])
            a=aux[(aux.Repetition==repetition)&(aux.Outer_Fold==fold)]
            th=a[a.Context_Type=='THRESHOLD']
            require(th.parent_training_id.eq(parent).all(),'Threshold parent differs.')
            thcv=checked_cv(th,train,'context_id','seed',seeds['THRESHOLD_FOLDS']['value'],4,parent+' THRESHOLD',
                            [f'{parent}__THRESHOLD_f{k}' for k in range(1,5)])
            calcvs=[]
            for k,(tr,va) in enumerate(thcv):
                threshold_context=f'{parent}__THRESHOLD_f{k+1}'
                cal=a[(a.Context_Type=='THRESHOLD_FIT_CALIBRATION')&(a.parent_training_id==threshold_context)]
                ids=np.asarray(train)[tr].tolist()
                cv=checked_cv(cal,ids,'context_id','seed',seeds[f'THRESHOLD_FIT_CALIBRATION_{k}']['value'],3,
                              threshold_context+' CALIBRATION',[f'{threshold_context}__THRESHOLD_FIT_CALIBRATION_f{j}' for j in range(1,4)])
                require(set(cal.Row_ID).isdisjoint(np.asarray(train)[va]) and set(cal.Row_ID).isdisjoint(test),'Threshold calibration leakage.')
                calcvs.append(cv)
            final=a[a.Context_Type=='FINAL_CALIBRATION']
            require(final.parent_training_id.eq(parent).all(),'Final calibration parent differs.')
            finalcv=checked_cv(final,train,'context_id','seed',seeds['FINAL_CALIBRATION']['value'],3,parent+' FINAL CALIBRATION',
                               [f'{parent}__FINAL_CALIBRATION_f{k}' for k in range(1,4)])
            require(set(inn.Row_ID).isdisjoint(test) and set(a.Row_ID).isdisjoint(test),'Outer-test IDs entered training-side folds.')
            contexts.append(dict(repetition=repetition,fold=fold,split_id=parent,train_ids=train,test_ids=test,
                inner_cv=inncv,threshold_cv=thcv,threshold_calibration_cv=calcvs,final_calibration_cv=finalcv,seeds=seeds))
    require(len(inner)==70560 and len(aux)==282240,'Unexpected IBM nested membership row count.')
    print('PASS: all 15 outer contexts and 345 nested IBM contexts validated; no regenerated splits.')
    return contexts

CONTEXTS=frozen_split_contexts()


# Exact frozen training-partition labels make nested-fit failures actionable.
FIT_PARTITION_LABELS={}
def label_training(ids,label):
    FIT_PARTITION_LABELS.setdefault(frozenset(ids),[]).append(label)
for context in CONTEXTS:
    train=np.asarray(context['train_ids']);parent=context['split_id']
    label_training(train,parent+' FULL_OUTER_TRAIN')
    for k,(tr,va) in enumerate(context['inner_cv'],1):label_training(train[tr],parent+f' INNER_f{k}')
    for k,(tr,va) in enumerate(context['threshold_cv'],1):
        label_training(train[tr],parent+f' THRESHOLD_f{k}')
        for j,(ctr,cva) in enumerate(context['threshold_calibration_cv'][k-1],1):
            label_training(train[tr][ctr],parent+f' THRESHOLD_f{k} CALIBRATION_f{j}')
    for j,(tr,va) in enumerate(context['final_calibration_cv'],1):label_training(train[tr],parent+f' FINAL_CALIBRATION_f{j}')




# %%

# Cell 7 — validate approved clarification and write a separate versioned register
def approved_governance():
    clarification=checked(CLARIFICATION_PATH,REVIEWED_CLARIFICATION_SHA256,SOURCE_HASHES,'Approved implementation clarification')
    text=plan_text(clarification)
    for phrase in ['20 October 2026','Dr. Ali El Moussaoui','equal steps','median','__MISSING__',
                   'handle_unknown="ignore"','After model shortlisting','frozen fold assignments remain unchanged',
                   'Department, JobRole and MaritalStatus retain their approved internal categories']:
        require(phrase in text,'CONFLICT in clarification: required approved wording absent: '+phrase)
    require(NUMERIC_FEATURES==['Age','DistanceFromHome','Education','JobLevel','MonthlyIncome','StockOptionLevel']
            and CATEGORICAL_FEATURES==['BusinessTravel','Department','EducationField','Gender','JobRole','MaritalStatus']
            and MISSING_TOKEN=='__MISSING__' and NUMERIC_IMPUTATION=='median','Configuration conflicts with approved clarification.')
    require(FEATURE_DICTIONARY_PATH is not None,
            'Set FEATURE_DICTIONARY_PATH in Cell 1 to the exact existing Drive file. No folder scan or guessed path is used.')
    dictionary_path=checked(FEATURE_DICTIONARY_PATH,REVIEWED_DICTIONARY_SHA256,SOURCE_HASHES,'Reviewed feature dictionary')
    dictionary=csv_read(dictionary_path)
    need_columns(dictionary,['IBM source variable','IBM data type','IBM transformation'],'Dictionary')
    for feature in NUMERIC_FEATURES+CATEGORICAL_FEATURES:
        row=dictionary[dictionary['IBM source variable'].eq(feature)]
        require(len(row)==1,'Missing/ambiguous dictionary definition: '+feature)
        expected='Integer' if feature in NUMERIC_FEATURES else 'Text or mixed'
        require(row.iloc[0]['IBM data type']==expected,'CONFLICT in feature definition: '+feature)
    for feature in ['Education','JobLevel','StockOptionLevel']:
        row=dictionary[dictionary['IBM source variable'].eq(feature)].iloc[0]
        require('Preserve ordinal coding' in row['IBM transformation'],'CONFLICT: ordinal coding definition differs.')
    # Definitions only: none of the dictionary transformation instructions are executed.
    require(RESULTS_AT_APPROVAL=='REFERENCE_BASELINES_ONLY_NO_FITTED_CANDIDATE_RESULTS',
            'Approval-stage result inspection facts are missing/conflicting; establish rerun implications before fitting.')
    source_register=FROZEN_RECORDS['changes']
    base=csv_read(source_register)
    required=['Deviation_ID','Date','Affected_Experiment_ID','Original_Rule','Revised_Rule','Reason',
              'Change_Type','Scientific_Effect','Relevant_Results_Examined','Approval_Status','Reviewer',
              'Approval_Date','Approval_Evidence_Reference','Required_Rerun','Plan_Version','Plan_SHA256']
    need_columns(base,required,'Frozen change/deviation register')
    require(base.Deviation_ID.is_unique and base.Deviation_ID.ne('').all(),'Invalid existing deviation identifiers.')
    require(CLARIFICATION_ENTRY_ID not in set(base.Deviation_ID),'Clarification ID already appears in frozen snapshot; investigate.')
    entry={c:'' for c in base.columns}
    entry.update(Deviation_ID=CLARIFICATION_ENTRY_ID,Date='2026-10-20',Affected_Experiment_ID='IBM_CORE_PREPROCESSING_AND_SHORTLIST_ENCODING_SENSITIVITY',
        Original_Rule='Frozen v3 requires training-only preprocessing, numerical scaling and categorical encoding but omits exact feature-type assignments, numerical imputation method and missing token.',
        Revised_Rule='Numerical: '+', '.join(NUMERIC_FEATURES)+'; categorical: '+', '.join(CATEGORICAL_FEATURES)+
            '; retain ordinal codes with equal-step log-odds assumption; training-only median; __MISSING__; existing scaling and one-hot ignore; categorical ordinal sensitivity after IBM shortlisting only.',
        Reason='Document previously unspecified IBM Core implementation details and assess the ordinal equal-step assumption, as approved on 2026-10-20.',
        Change_Type='APPROVED_POST_FREEZE_IMPLEMENTATION_CLARIFICATION',
        Scientific_Effect='Primary LR assumes equal adjacent ordinal steps in log-odds. Later shortlisted-model categorical encoding removes this assumption. Internal values, datasets, targets and frozen folds unchanged.',
        Relevant_Results_Examined='Reference baseline results only; no fitted candidate-model results examined at approval. Declared by Hawraa Slaiman in this conversation.',
        Approval_Status='APPROVED',Reviewer='Dr. Ali El Moussaoui',Approval_Date='2026-10-20',
        Approval_Evidence_Reference='Supervisor reply supplied by Hawraa Slaiman; recorded in '+str(clarification)+
            '; SHA256='+hash_file(clarification)+'; external approval not independently authenticated by code.',
        Required_Rerun='No repeat of completed Phases 3–6. Apply before first fitted candidate prototype; categorical sensitivity deferred until after shortlisting.',
        Plan_Version='v3 plus implementation clarification 01',Plan_SHA256=REVIEWED_FROZEN_PLAN_SHA256)
    if 'Resolution' in entry:
        entry['Resolution']=json.dumps(dict(Clarification_Path=str(clarification),Clarification_SHA256=hash_file(clarification),
            Source_Register_Path=str(source_register),Source_Register_SHA256=hash_file(source_register),
            Results_At_Approval=RESULTS_AT_APPROVAL,Later_Sensitivity_Status='PLANNED_NOT_STARTED'),sort_keys=True)
    updated=pd.concat([base,pd.DataFrame([entry],columns=base.columns)],ignore_index=True)
    target=project_path(UPDATED_CHANGE_REGISTER_PATH)
    require((str(target) not in SOURCE_HASHES or SOURCE_HASHES[str(target)]==hash_bytes(csv_bytes(updated)))
            and target!=source_register.resolve(),
            'Updated register path must be a new version, separate from every frozen source.')
    recheck_sources(SOURCE_HASHES)
    atomic_new(target,csv_bytes(updated))
    saved=csv_read(target)
    require(saved.iloc[:len(base)].reset_index(drop=True).equals(base),'Existing register entries were not preserved.')
    require(len(saved)==len(base)+1 and saved.Deviation_ID.eq(CLARIFICATION_ENTRY_ID).sum()==1,'Clarification entry count differs.')
    require(saved.iloc[-1].to_dict()==entry,'Versioned clarification entry differs from approved record.')
    checked(target,hash_bytes(csv_bytes(updated)),SOURCE_HASHES,'New versioned change/deviation register')
    planned=dict(Analysis_ID='IBM_SHORTLIST_ORDINAL_CATEGORICAL_SENSITIVITY',Phase='12.7',
        Status='PLANNED_NOT_STARTED',Approval_Status='APPROVED',Approval_Date='2026-10-20',Reviewer='Dr. Ali El Moussaoui',
        Clarification_Entry_ID=CLARIFICATION_ENTRY_ID,Population='Shortlisted IBM model only after shortlisting',
        Change='One-hot encode Education JobLevel StockOptionLevel; compare with primary ordinal numerical treatment',
        Controls='Same frozen data targets folds and applicable evaluation procedures; no transfer mappings',
        Executed_In_Phase7=False)
    info=dict(Clarification_Path=str(clarification),Clarification_SHA256=hash_file(clarification),
        Approval_Date='2026-10-20',Reviewer='Dr. Ali El Moussaoui',
        Updated_Register_Path=str(target),Updated_Register_SHA256=hash_file(target),
        Clarification_Entry_ID=CLARIFICATION_ENTRY_ID,Results_At_Approval=RESULTS_AT_APPROVAL,
        Dictionary_Path=str(dictionary_path),Dictionary_SHA256=hash_file(dictionary_path),
        Approval_Evidence='User-supplied supervisor reply recorded in dated clarification; not independently authenticated by code')
    return info,planned

GOVERNANCE_EVIDENCE,PLANNED_ENCODING_SENSITIVITY=approved_governance()
PREPROCESSING_RULES=dict(Numeric=NUMERIC_FEATURES,Categorical=CATEGORICAL_FEATURES,
    Numeric_Imputation='median',Numeric_Scaling='Training-only StandardScaler mean/std',
    Categorical_Imputation='constant',Categorical_Missing_Token=MISSING_TOKEN,
    Encoding='OneHotEncoder(handle_unknown=ignore)',All_Missing_Training_Column='STOP',
    Scope='Each applicable training fit only',Confirmation='APPROVED_CLARIFICATION_2026_10_20',
    Ordinal_Assumption='Education JobLevel StockOptionLevel retain ordinal codes; each one-level increase has the same modeled effect on log-odds holding other predictors constant. Standardization does not remove the equal-step assumption.',
    Internal_Values='Retained without transfer mappings')
display(pd.DataFrame([{'Setting':k,'Value':str(v)} for k,v in PREPROCESSING_RULES.items()]))
require('ensemble' in inspect.signature(CalibratedClassifierCV).parameters
        and 'estimator' in inspect.signature(CalibratedClassifierCV).parameters,'Unsupported calibration API; stop without changing methodology.')
recheck_sources(SOURCE_HASHES)
RUN_STARTED=datetime.now(TZ)
RUN_DIR=OUTPUT_DIR/'Runs'/RUN_STARTED.strftime('IBM_Core_LR_%Y%m%dT%H%M%S%f')
RUN_DIR.mkdir(parents=True,exist_ok=False)
atomic_new(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Planned_Sensitivity_Register_Update.json',json_bytes(PLANNED_ENCODING_SENSITIVITY))
print('Approved clarification and versioned register validated. New prototype run:',RUN_DIR)




# %%

# Cell 8 — guarded training-only pipelines and warning/runtime logging
class CandidateFitFailure(RuntimeError):
    pass

FIT_AUDIT=[];WARNING_LOG=[];RUNTIME_LOG=[]
ACTIVE_PASS='';ACTIVE_STAGE=''

def id_hash(ids):return hash_bytes(json_bytes(sorted(str(x) for x in ids)))

class TrainingOnlyGuard(TransformerMixin,BaseEstimator):
    def __init__(self,allowed_ids,forbidden_ids,features,context):
        self.allowed_ids=allowed_ids;self.forbidden_ids=forbidden_ids;self.features=features;self.context=context
    def fit(self,X,y=None):
        require(isinstance(X,pd.DataFrame) and X.index.is_unique and tuple(X.columns)==self.features,'Training feature/index schema differs.')
        ids=set(X.index)
        require(ids.issubset(self.allowed_ids) and ids.isdisjoint(self.forbidden_ids),'LEAKAGE: disallowed training employee.')
        require(y is not None and np.array_equal(np.asarray(y,dtype=int),Y_DATA.loc[X.index].to_numpy()),'Training target alignment differs.')
        missing=X.columns[X.isna().all(axis=0)].tolist()
        partition_labels=globals().get('FIT_PARTITION_LABELS',{}).get(frozenset(X.index),[self.context])
        require(not missing,f'All-missing training predictors {missing}; frozen partitions={partition_labels}; stage={ACTIVE_STAGE}. Stop without dropping columns.')
        self.fitted_=True
        FIT_AUDIT.append(dict(Pass=ACTIVE_PASS,Stage=ACTIVE_STAGE,Context=self.context,N_Train=len(X),
                              Training_ID_Hash=id_hash(X.index),Allowed_Parent_Hash=id_hash(self.allowed_ids),
                              Excluded_ID_Hash=id_hash(self.forbidden_ids),Status='PASS'))
        return self
    def transform(self,X):
        require(getattr(self,'fitted_',False) and isinstance(X,pd.DataFrame) and tuple(X.columns)==self.features,'Transform schema differs.')
        return X

def new_pipeline(C,allowed,forbidden,context,estimator_seed):
    numeric=Pipeline([('imputer',SimpleImputer(strategy='median')),('scaler',StandardScaler())])
    categorical=Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=MISSING_TOKEN)),
                          ('onehot',OneHotEncoder(handle_unknown='ignore',sparse_output=True))])
    prep=ColumnTransformer([('numeric',numeric,NUMERIC_FEATURES),('categorical',categorical,CATEGORICAL_FEATURES)],
                           remainder='drop',sparse_threshold=1.0)
    return Pipeline([('guard',TrainingOnlyGuard(tuple(allowed),tuple(forbidden),tuple(APPROVED_FEATURES),context)),
                     ('preprocessor',prep),('lr',LogisticRegression(C=float(C),penalty='l2',solver='lbfgs',
                        max_iter=5000,class_weight=None,random_state=int(estimator_seed)))])

def monitored_fit(estimator,X,y,stage):
    global ACTIVE_STAGE
    ACTIVE_STAGE=stage
    started=time.perf_counter();failure='';fit_error=None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        try:
            with threadpool_limits(limits=1):estimator.fit(X,y)
        except Exception as error:
            failure=repr(error);fit_error=error
        finally:
            seconds=time.perf_counter()-started
    for warning in caught:
        WARNING_LOG.append(dict(Pass=ACTIVE_PASS,Stage=stage,Category=warning.category.__name__,Message=str(warning.message)))
    converged=not any(issubclass(w.category,ConvergenceWarning) for w in caught)
    RUNTIME_LOG.append(dict(Pass=ACTIVE_PASS,Stage=stage,N_Train=len(X),Seconds=seconds,
                            Status='FAIL' if failure or not converged else 'PASS',Failure=failure))
    if fit_error is not None:
        if str(fit_error).startswith('FAIL:'):raise fit_error  # governance/leakage/schema failure is critical
        raise CandidateFitFailure(f'Fit failed in {stage}: {failure}') from fit_error
    if not converged:raise CandidateFitFailure(f'Nonconvergence in {stage}; this fit is ineligible.')
    return estimator

def positive_probability(estimator,X):
    require(np.array_equal(estimator.classes_,[0,1]),'Unexpected class orientation.')
    p=recorded_call(lambda:estimator.predict_proba(X)[:,1],ACTIVE_STAGE+'/predict')
    require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid positive-class probability.')
    return p

def recorded_call(callback,stage):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        value=callback()
    for warning in caught:
        WARNING_LOG.append(dict(Pass=ACTIVE_PASS,Stage=stage,Category=warning.category.__name__,Message=str(warning.message)))
    return value

def calibrator(C,parent,forbidden,context,seed,cv):
    return CalibratedClassifierCV(estimator=new_pipeline(C,parent,forbidden,context,seed),
                                  method='sigmoid',cv=cv,ensemble=False,n_jobs=1)





# %%

# Cell 9 — prespecified AP selection and training-only MCC threshold rules
def candidate_id(C):return 'IBM_LR_C_'+format(float(C),'g').replace('.','p')

def choose_candidate(means):
    require(len(means)>0 and set(means).issubset(C_VALUES) and np.isfinite(list(means.values())).all(),'No eligible candidate with four valid converged inner fits. Stop affected outer evaluation.')
    best=max(means.values())
    return min(C for C,score in means.items() if abs(score-best)<=TIE_ATOL)

def mcc_threshold(y,p):
    y=np.asarray(y,dtype=int);p=np.asarray(p,dtype=float)
    require(set(y)=={0,1} and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid threshold-training data.')
    cutoffs=np.unique(np.r_[p,0.0,1.0,np.nextafter(1.0,np.inf)])
    order=np.argsort(p,kind='stable');sorted_p=p[order];sorted_y=y[order]
    before=np.searchsorted(sorted_p,cutoffs,side='left')
    positives_before=np.r_[0,np.cumsum(sorted_y)][before]
    fn=positives_before.astype(float);tn=(before-positives_before).astype(float)
    tp=float(y.sum())-fn;fp=float((y==0).sum())-tn
    denominator=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
    scores=np.divide(tp*tn-fp*fn,denominator,out=np.zeros_like(tp),where=denominator!=0)
    best=float(scores.max());tied=np.abs(scores-best)<=TIE_ATOL
    selected=float(cutoffs[tied].max())
    require(abs(matthews_corrcoef(y,(p>=selected).astype(int))-best)<=TIE_ATOL,'Threshold MCC reproduction differs.')
    curve=pd.DataFrame(dict(Cutoff=cutoffs,MCC=scores,TN=tn.astype(int),FP=fp.astype(int),FN=fn.astype(int),TP=tp.astype(int)))
    curve['Selected']=curve.Cutoff.eq(selected)
    return selected,float(scores[cutoffs==selected][0]),curve

def atomic_new(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        require(path.read_bytes()==data,f'Existing run file differs; no overwrite: {path}')
        return
    fd,temp=tempfile.mkstemp(prefix='.phase7_',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        require(not path.exists(),f'Concurrent run output appeared: {path}')
        with path.open('xb') as target:
            target.write(Path(temp).read_bytes());target.flush();os.fsync(target.fileno())
    finally:
        if Path(temp).exists():Path(temp).unlink()





# %%

# Cell 10 — execute one complete pass using frozen contexts only
PREDICTION_COLUMNS=['Row_ID','Dataset','Configuration','Model','Repetition','Outer_Fold','Observed_Target',
 'Uncalibrated_Probability','Calibrated_Probability','Selected_Threshold','Predicted_Class',
 'Selected_Hyperparameters','Candidate_ID','Split_ID','Seed_IDs',
 'Uncalibrated_Selected_Threshold','Uncalibrated_Predicted_Class']

def execute_pass(pass_id):
    global ACTIVE_PASS
    ACTIVE_PASS=pass_id
    predictions=[];inner_rows=[];selected_rows=[];training_rows=[];curve_parts=[]
    scorer=get_scorer('average_precision')
    for context in CONTEXTS:
        parent=context['split_id'];start=time.perf_counter();audit_start=len(FIT_AUDIT)
        train=context['train_ids'];test=context['test_ids'];seeds=context['seeds']
        Xtrain=X_DATA.loc[train];ytrain=Y_DATA.loc[train];Xtest=X_DATA.loc[test]
        estimator_seed=seeds['ESTIMATOR']['value'];means={}
        for C in C_VALUES:
            candidate_rows=[]
            for k,(tr,va) in enumerate(context['inner_cv'],1):
                fit_ids=np.asarray(train)[tr].tolist();valid_ids=np.asarray(train)[va].tolist()
                stage=f'{parent}/candidate={candidate_id(C)}/inner={k}'
                score=None;status='PASS';reason=''
                try:
                    model=monitored_fit(new_pipeline(C,fit_ids,test+valid_ids,stage,estimator_seed),
                                        Xtrain.iloc[tr],ytrain.iloc[tr],stage)
                    score=float(recorded_call(lambda:scorer(model,Xtrain.iloc[va],ytrain.iloc[va]),stage+'/score'))
                    if not np.isfinite(score):score=None;status='INVALID_SCORE';reason='Nonfinite inner AP'
                except CandidateFitFailure as error:
                    status='FIT_INELIGIBLE';reason=str(error)
                candidate_rows.append(dict(Split_ID=parent,Repetition=context['repetition'],Outer_Fold=context['fold'],
                    Candidate_ID=candidate_id(C),C=C,Inner_Fold=k,Inner_AP=score,Scoring='average_precision',
                    Score_Source='Uncalibrated pipeline decision_function',Inner_CV_Seed_ID=seeds['INNER_CV']['id'],
                    Status=status,Ineligibility_Reason=reason))
            eligible=all(row['Status']=='PASS' and row['Inner_AP'] is not None for row in candidate_rows)
            for row in candidate_rows:row['Candidate_Eligible']=eligible
            inner_rows.extend(candidate_rows)
            if eligible:means[C]=float(np.mean([row['Inner_AP'] for row in candidate_rows]))
            atomic_new(RUN_DIR/'Checkpoints'/f'{pass_id}_{parent}_{candidate_id(C)}_InnerScores.json',
                json_bytes(dict(Split_ID=parent,C=C,Inner_Folds=candidate_rows,Eligible=eligible,
                                Mean_Inner_AP=means.get(C),Status='SEARCH_EVIDENCE_NOT_FINAL_PASS')))
        C=choose_candidate(means);cid=candidate_id(C)
        selected_audit_start=len(FIT_AUDIT)
        oof_cal=np.full(len(train),np.nan);oof_raw=np.full(len(train),np.nan);coverage=np.zeros(len(train),int)
        for k,(tr,va) in enumerate(context['threshold_cv']):
            fit_ids=np.asarray(train)[tr].tolist();valid_ids=np.asarray(train)[va].tolist()
            stage=f'{parent}/threshold={k+1}'
            raw=monitored_fit(new_pipeline(C,fit_ids,test+valid_ids,stage+'/raw',estimator_seed),
                               Xtrain.iloc[tr],ytrain.iloc[tr],stage+'/raw')
            cal=monitored_fit(calibrator(C,fit_ids,test+valid_ids,stage+'/calibrated',estimator_seed,
                                         context['threshold_calibration_cv'][k]),
                               Xtrain.iloc[tr],ytrain.iloc[tr],stage+'/calibrated')
            oof_raw[va]=positive_probability(raw,Xtrain.iloc[va]);oof_cal[va]=positive_probability(cal,Xtrain.iloc[va]);coverage[va]+=1
        require(np.all(coverage==1) and np.isfinite(oof_raw).all() and np.isfinite(oof_cal).all(),'Incomplete training-side OOF probability coverage.')
        threshold,train_mcc,cal_curve=mcc_threshold(ytrain.to_numpy(),oof_cal)
        raw_threshold,raw_mcc,raw_curve=mcc_threshold(ytrain.to_numpy(),oof_raw)
        for stream,curve in [('CALIBRATED',cal_curve),('UNCALIBRATED',raw_curve)]:
            curve.insert(0,'Split_ID',parent);curve.insert(1,'Probability_Stream',stream);curve_parts.append(curve)
        final_raw=monitored_fit(new_pipeline(C,train,test,parent+'/final_raw',estimator_seed),Xtrain,ytrain,parent+'/final_raw')
        final_cal=monitored_fit(calibrator(C,train,test,parent+'/final_calibrated',estimator_seed,context['final_calibration_cv']),
                                 Xtrain,ytrain,parent+'/final_calibrated')
        p_raw=positive_probability(final_raw,Xtest);p_cal=positive_probability(final_cal,Xtest)
        base=final_cal.calibrated_classifiers_[0].estimator
        require(np.allclose(p_raw,positive_probability(base,Xtest),atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL),
                'Final calibrated base and separate uncalibrated selected pipeline differ.')
        # Check fitted scaler/median state against its actual training partition.
        numeric=Xtrain[NUMERIC_FEATURES]
        imputer=final_raw.named_steps['preprocessor'].named_transformers_['numeric'].named_steps['imputer']
        scaler=final_raw.named_steps['preprocessor'].named_transformers_['numeric'].named_steps['scaler']
        require(np.allclose(imputer.statistics_,numeric.median().to_numpy(),atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL),'Numeric imputer state differs from training medians.')
        require(np.allclose(scaler.mean_,imputer.transform(numeric).mean(axis=0),atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL),'Scaler state differs from training data.')
        require(len(FIT_AUDIT)-selected_audit_start==25,'Expected 25 guarded selected-model fits per outer evaluation; verify calibration API behavior.')
        selected_rows.append(dict(Split_ID=parent,Repetition=context['repetition'],Outer_Fold=context['fold'],C=C,
            Eligible_Candidates=len(means),Candidate_ID=cid,Mean_Inner_AP=means[C],All_C_Mean_AP=json.dumps({format(c,'g'):v for c,v in means.items()},sort_keys=True),
            Selected_Threshold=threshold,Training_Threshold_MCC=train_mcc,Raw_Threshold=raw_threshold,Raw_Training_MCC=raw_mcc,
            Threshold_Provenance='Training-only frozen threshold OOF; maximize MCC; higher cutoff ties within 1e-12',
            Attempted_Guarded_Base_Fits=len(FIT_AUDIT)-audit_start,Encoded_Predictor_Count=len(final_raw.named_steps['preprocessor'].get_feature_names_out()),
            Effective_Estimator_Parameters=json.dumps(final_raw.named_steps['lr'].get_params(deep=False),sort_keys=True),
            Outer_Seconds=time.perf_counter()-start))
        for i,rowid in enumerate(train):
            training_rows.append(dict(Row_ID=rowid,Split_ID=parent,Analysis_Role='Training_Only_Threshold_Evidence',
                Observed_Target=int(ytrain.iloc[i]),Uncalibrated_OOF_Probability=float(oof_raw[i]),
                Calibrated_OOF_Probability=float(oof_cal[i]),Selected_C=C,Candidate_ID=cid,
                Selected_Threshold=threshold,Uncalibrated_Selected_Threshold=raw_threshold))
        params=json.dumps(dict(C=C,penalty='l2',solver='lbfgs',max_iter=5000,class_weight=None),sort_keys=True)
        seed_ids=json.dumps(seeds,sort_keys=True)
        # Only now attach outer-test outcomes for saved evaluation records.
        for i,rowid in enumerate(test):
            predictions.append(dict(Row_ID=rowid,Dataset='IBM',Configuration='Core',Model='Standard_L2_Logistic_Regression',
                Repetition=context['repetition'],Outer_Fold=context['fold'],Observed_Target=int(Y_DATA.loc[rowid]),
                Uncalibrated_Probability=float(p_raw[i]),Calibrated_Probability=float(p_cal[i]),Selected_Threshold=threshold,
                Predicted_Class=int(p_cal[i]>=threshold),Selected_Hyperparameters=params,Candidate_ID=cid,Split_ID=parent,Seed_IDs=seed_ids,
                Uncalibrated_Selected_Threshold=raw_threshold,Uncalibrated_Predicted_Class=int(p_raw[i]>=raw_threshold)))
        atomic_new(RUN_DIR/'Checkpoints'/f'{pass_id}_{parent}.json',json_bytes(dict(Status='OUTER_CONTEXT_COMPLETE_NOT_FINAL_PASS',
                   Split_ID=parent,Selected_C=C,Predictions_Completed=len(predictions),Base_Fits_Completed=len(FIT_AUDIT))))
        print(pass_id,parent,'C=',C,'completed; elapsed',round(time.perf_counter()-start,2),'seconds')
    return dict(predictions=pd.DataFrame(predictions,columns=PREDICTION_COLUMNS),inner=pd.DataFrame(inner_rows),
                selected=pd.DataFrame(selected_rows),training=pd.DataFrame(training_rows),curves=pd.concat(curve_parts,ignore_index=True))





# %%

# Cell 11 — run the prototype once and optionally compare an independent repeat
def save_diagnostic_logs():
    for name,rows in [('Step4_IBM_Core_LR_Prototype_Fit_Audit.csv',FIT_AUDIT),
                      ('Step4_IBM_Core_LR_Prototype_Warnings.csv',WARNING_LOG),
                      ('Step4_IBM_Core_LR_Prototype_Runtime.csv',RUNTIME_LOG)]:
        # This helper is called once on success or failure, never silently replaces.
        frame=pd.DataFrame(rows) if rows else pd.DataFrame(columns=['Pass','Stage','Category','Message'])
        atomic_new(RUN_DIR/name,csv_bytes(frame))

def compare_prediction_frames(a,b):
    keys=['Repetition','Outer_Fold','Row_ID']
    require(not a.duplicated(keys).any() and not b.duplicated(keys).any(),'Repeat has duplicate prediction keys.')
    a=a.sort_values(keys).reset_index(drop=True);b=b.sort_values(keys).reset_index(drop=True)
    exact=keys+['Observed_Target','Candidate_ID','Split_ID','Predicted_Class','Uncalibrated_Predicted_Class','Selected_Hyperparameters','Seed_IDs']
    require(a[exact].equals(b[exact]),'Repeat changed prediction keys, selected candidates, classes, parameters or seeds.')
    errors={}
    for column in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Threshold','Uncalibrated_Selected_Threshold']:
        require(np.allclose(a[column].to_numpy(float),b[column].to_numpy(float),atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL),
                'Repeat numerical tolerance exceeded: '+column)
        errors[column]=float(np.max(np.abs(a[column].to_numpy(float)-b[column].to_numpy(float))))
    return errors

def previous_predictions(path):
    path=project_path(path)
    require(path.is_file(),'Previous prediction file missing: '+str(path))
    SOURCE_HASHES[str(path)]=hash_file(path)
    frame=pd.read_csv(path,float_precision='round_trip',keep_default_na=False)
    need_columns(frame,PREDICTION_COLUMNS,'Prior predictions')
    return frame

def run_verified_prototype():
    global REPRODUCIBILITY_STATUS,REPRODUCIBILITY_METHOD
    recheck_sources(SOURCE_HASHES)
    first=execute_pass('PRIMARY')
    recheck_sources(SOURCE_HASHES)
    errors={};REPRODUCIBILITY_STATUS='NOT_RUN';REPRODUCIBILITY_METHOD='Procedure provided; independent repeat not executed'
    if RUN_FULL_REPRODUCIBILITY_REFIT:
        second=execute_pass('REPRODUCIBILITY_REFIT')
        errors=compare_prediction_frames(first['predictions'],second['predictions'])
        a=first['inner'];b=second['inner']
        require(a.drop(columns=['Inner_AP']).equals(b.drop(columns=['Inner_AP'])),'Refit inner eligibility/contexts differ.')
        require(np.allclose(a.Inner_AP.to_numpy(float),b.Inner_AP.to_numpy(float),atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL,equal_nan=True),'Refit inner AP differs.')
        REPRODUCIBILITY_STATUS='PASS';REPRODUCIBILITY_METHOD='Explicitly requested full independent refit on 15 frozen contexts'
    if PREVIOUS_PREDICTIONS_PATH is not None:
        errors.update(compare_prediction_frames(first['predictions'],previous_predictions(PREVIOUS_PREDICTIONS_PATH)))
        REPRODUCIBILITY_STATUS='PASS';REPRODUCIBILITY_METHOD='Compared against explicitly configured prior saved execution'
    require(len(FIT_AUDIT)>0 and all(r['Status']=='PASS' for r in FIT_AUDIT),'Guard audit incomplete.')
    recheck_sources(SOURCE_HASHES)
    return first,errors

try:
    PRIMARY_RUN,REPRODUCIBILITY_ERRORS=run_verified_prototype()
except Exception as error:
    save_diagnostic_logs()
    atomic_new(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Failure.json',json_bytes(dict(Status='FAILED',
        Error=repr(error),Traceback=traceback.format_exc(),Execution_Date=datetime.now(TZ).isoformat(),
        Source_Hashes=SOURCE_HASHES,Preprocessing_Clarification=PREPROCESSING_RULES,
        Note='Partial checkpoints are not a passed prototype. No frozen inputs were repaired.')))
    raise
save_diagnostic_logs()
print('Prototype fitting complete. Empirical reproducibility comparison:',REPRODUCIBILITY_STATUS)





# %%

# Cell 12 — metrics and probability-quality diagnostics from the saved prediction values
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

def reliability_bins(y,p):
    data=pd.DataFrame({'y':np.asarray(y,dtype=int),'p':np.asarray(p,dtype=float)})
    if data.p.nunique()==1:data['bin']=0
    else:
        data['bin']=pd.qcut(data.p,q=5,labels=False,duplicates='drop')
        if data['bin'].isna().all():data['bin']=0
    rows=[]
    for b,g in data.groupby('bin',sort=True):
        rows.append(dict(Bin=int(b)+1,Count=len(g),Lower_Observed_Probability=float(g.p.min()),
                         Upper_Observed_Probability=float(g.p.max()),Mean_Probability=float(g.p.mean()),
                         Observed_Fraction=float(g.y.mean())))
    require(sum(r['Count'] for r in rows)==len(data),'Reliability bin coverage differs.')
    return rows

def evaluation_tables(predictions):
    rows=[];diagnostics=[];bins=[]
    groups=[('OUTER_SPLIT',r,f,g) for (r,f),g in predictions.groupby(['Repetition','Outer_Fold'],sort=True)]
    groups += [('REPETITION_POOLED',r,None,g) for r,g in predictions.groupby('Repetition',sort=True)]
    for scope,repetition,fold,g in groups:
        y=g.Observed_Target.to_numpy(dtype=int)
        require(set(y)=={0,1},'Evaluation group lost a class.')
        for stream,pcol,ccol in [('CALIBRATED','Calibrated_Probability','Predicted_Class'),
                                 ('UNCALIBRATED','Uncalibrated_Probability','Uncalibrated_Predicted_Class')]:
            p=g[pcol].to_numpy(dtype=float);classes=g[ccol].to_numpy(dtype=int)
            tn=int(((y==0)&(classes==0)).sum());fp=int(((y==0)&(classes==1)).sum())
            fn=int(((y==1)&(classes==0)).sum());tp=int(((y==1)&(classes==1)).sum())
            recall=tp/(tp+fn);specificity=tn/(tn+fp)
            precision=tp/(tp+fp) if tp+fp else 0.0
            f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0
            values={'Average_Precision':float(average_precision_score(y,p)),'ROC_AUC':float(roc_auc_score(y,p)),
                'Accuracy':float(np.mean(y==classes)),'Balanced_Accuracy':(recall+specificity)/2,
                'MCC':float(matthews_corrcoef(y,classes)),'Recall':recall,'Specificity':specificity,
                'Precision':precision,'F1':f1,'Brier_Score':float(brier_score_loss(y,p)),
                'Log_Loss':float(log_loss(y,np.clip(p,LOG_LOSS_EPSILON,1-LOG_LOSS_EPSILON),labels=[0,1])),
                'TN':tn,'FP':fp,'FN':fn,'TP':tp}
            slope,intercept,status=calibration_diagnostic(y,p)
            values.update(Calibration_Slope=slope,Calibration_Intercept=intercept)
            for metric,value in values.items():
                rows.append(dict(Dataset='IBM',Configuration='Core',Model='Standard_L2_Logistic_Regression',
                    Analysis_Role='Technical_Prototype',Summary_Level=scope,Repetition=int(repetition),
                    Outer_Fold=int(fold) if fold is not None else None,Probability_Stream=stream,
                    Metric=metric,Value=value,Status='OK' if value is not None else 'N/A',
                    NA_Reason=status if value is None else '',N_Test=len(g),Evaluation_Prevalence=float(y.mean()),
                    No_Skill_AP_Reference=float(y.mean()),
                    Note='Diagnostic only; not used to choose the model, candidate, calibration method or threshold.'))
            diagnostics.append(dict(Summary_Level=scope,Repetition=int(repetition),Outer_Fold=int(fold) if fold is not None else None,
                Probability_Stream=stream,Slope=slope,Intercept=intercept,Status=status,
                Zero_Predicted_Positives=bool(tp+fp==0),Constant_Classification=bool(np.unique(classes).size==1)))
            for row in reliability_bins(y,p):
                bins.append(dict(Summary_Level=scope,Repetition=int(repetition),Outer_Fold=int(fold) if fold is not None else None,
                                 Probability_Stream=stream,**row))
    return pd.DataFrame(rows),pd.DataFrame(diagnostics),pd.DataFrame(bins)

def validate_primary(run):
    p=run['predictions']
    require(p.columns.tolist()==PREDICTION_COLUMNS and len(p)==4410,'Outer prediction schema/count differs.')
    require(p.Dataset.eq('IBM').all() and p.Configuration.eq('Core').all()
            and p.Model.eq('Standard_L2_Logistic_Regression').all(),'Unexpected experiment/model scope.')
    require(not p.duplicated(['Row_ID','Repetition','Outer_Fold']).any(),'Duplicate outer-test key.')
    require(p.groupby(['Repetition','Row_ID']).size().eq(1).all()
            and len(p.groupby(['Repetition','Row_ID']))==4410,'Each employee must have one test prediction per repetition.')
    require(set(p.Row_ID)==set(X_DATA.index),'Outer prediction employee set differs.')
    require(len(run['inner'])==300 and len(run['selected'])==15 and len(run['training'])==17640,'Supporting evidence count differs.')
    for context in CONTEXTS:
        parent=context['split_id'];g=p[p.Split_ID==parent]
        require(len(g)==294 and g.Row_ID.tolist()==context['test_ids'],'Stored outer predictions differ from frozen TEST IDs/order.')
        require(np.array_equal(g.Observed_Target,Y_DATA.loc[g.Row_ID]),'Saved outer-test target alignment differs.')
        scores=run['inner'][run['inner'].Split_ID==parent]
        require(set(scores.C)==set(C_VALUES) and scores.groupby('C').size().eq(4).all(),'Incomplete five-C candidate evidence.')
        means={}
        for value,rows in scores.groupby('C'):
            eligible=rows.Status.eq('PASS').all() and rows.Inner_AP.notna().all()
            require(rows.Candidate_Eligible.eq(eligible).all(),'Candidate eligibility differs from fit/score evidence.')
            if eligible:means[value]=float(rows.Inner_AP.mean())
        C=choose_candidate(means)
        require(g.Candidate_ID.eq(candidate_id(C)).all(),'Stored winner is not mean-inner-AP winner.')
        t=run['training'][run['training'].Split_ID==parent]
        require(set(t.Row_ID)==set(context['train_ids']) and t.Row_ID.is_unique
                and set(t.Row_ID).isdisjoint(g.Row_ID),'Training OOF evidence overlaps outer test or omits rows.')
        for pcol,tcol,ccol in [('Calibrated_OOF_Probability','Selected_Threshold','Predicted_Class'),
                               ('Uncalibrated_OOF_Probability','Uncalibrated_Selected_Threshold','Uncalibrated_Predicted_Class')]:
            cutoff,_,_=mcc_threshold(t.Observed_Target,t[pcol])
            require(np.allclose(g[tcol],cutoff,atol=NUMERIC_ATOL,rtol=0),'Stored threshold differs from training-only selection.')
            outer_prob=g.Calibrated_Probability if ccol=='Predicted_Class' else g.Uncalibrated_Probability
            require(np.array_equal(g[ccol],(outer_prob>=cutoff).astype(int)),'Stored class differs from prespecified threshold decision.')
    for column in ['Calibrated_Probability','Uncalibrated_Probability']:
        require(np.isfinite(p[column]).all() and p[column].between(0,1).all(),'Invalid outer probabilities.')
    return pd.DataFrame([dict(Check=c,Status='PASS') for c in [
        'Exact frozen source identities and main seed contexts',
        'All 15 outer splits used once; exact test membership and no overlap',
        'All inner and auxiliary folds confined to approved training parents',
        'Approved 12-predictor X excludes ID target and evaluation-only fields',
        'Every learned preprocessor fitted inside a guarded training pipeline',
        'All five C candidates attempted; only four-fold valid converged candidates eligible by mean inner AP',
        'C ties within 1e-12 choose smaller C',
        'Selected candidate only receives three-fold sigmoid ensemble=False calibration',
        'Training-side OOF calibration excludes threshold validation and outer test',
        'Training-only MCC cutoffs include 0 1 unique probabilities and >1 sentinel',
        'Threshold ties within 1e-12 choose the higher cutoff',
        '4410 complete unique outer-test predictions with exactly 3 per employee',
        'Probability orientation finiteness and [0,1] range',
        'Approved clarification and versioned register validated before fitting',
        'Education JobLevel StockOptionLevel retain ordinal numerical codes: adjacent levels have equal effects on log-odds holding others constant; standardization does not remove this assumption; no transfer mappings applied',
        'Missing token checked; all-missing training predictors cause critical stop',
        'Convergence warnings failures eligibility and actual fit count recorded',
        'Later categorical sensitivity registered as planned and not started',
        'No HR Extended other candidate families or model-winner competition executed',
    ]])

VERIFICATION=validate_primary(PRIMARY_RUN)
VERIFICATION['Critical']=True
VERIFICATION.loc[len(VERIFICATION)]=dict(Check='Independent repeat comparison with recorded numerical tolerance',Status=REPRODUCIBILITY_STATUS,Critical=False)
METRICS,CALIBRATION_DIAGNOSTICS,RELIABILITY=evaluation_tables(PRIMARY_RUN['predictions'])





# %%

# Cell 13 — save primary predictions and complete audit evidence in the new run folder
OUTPUT_TABLES={
 'Step4_IBM_Core_LR_Prototype_Predictions.csv':PRIMARY_RUN['predictions'],
 'Step4_IBM_Core_LR_Prototype_Inner_Candidate_Scores.csv':PRIMARY_RUN['inner'],
 'Step4_IBM_Core_LR_Prototype_Selected_Candidates.csv':PRIMARY_RUN['selected'],
 'Step4_IBM_Core_LR_Prototype_Training_OOF_Evidence.csv':PRIMARY_RUN['training'],
 'Step4_IBM_Core_LR_Prototype_Threshold_Curves.csv':PRIMARY_RUN['curves'],
 'Step4_IBM_Core_LR_Prototype_Metrics.csv':METRICS,
 'Step4_IBM_Core_LR_Prototype_Calibration_Diagnostics.csv':CALIBRATION_DIAGNOSTICS,
 'Step4_IBM_Core_LR_Prototype_Reliability_Bins.csv':RELIABILITY,
}
for name,frame in OUTPUT_TABLES.items():atomic_new(RUN_DIR/name,csv_bytes(frame))
for repetition in [1,2,3]:
    fig,ax=plt.subplots(figsize=(5.5,4.5))
    ax.plot([0,1],[0,1],linestyle='--',color='gray',label='Perfect calibration')
    for stream in ['UNCALIBRATED','CALIBRATED']:
        g=RELIABILITY[(RELIABILITY.Summary_Level=='REPETITION_POOLED')&(RELIABILITY.Repetition==repetition)
                       &(RELIABILITY.Probability_Stream==stream)]
        ax.plot(g.Mean_Probability,g.Observed_Fraction,marker='o',label=stream.title())
    ax.set(xlabel='Mean predicted attrition probability',ylabel='Observed attrition fraction',
           title=f'IBM Core LR prototype repetition {repetition}',xlim=(0,1),ylim=(0,1))
    ax.legend();fig.tight_layout()
    buffer=io.BytesIO();fig.savefig(buffer,format='png',dpi=160);plt.close(fig)
    atomic_new(RUN_DIR/f'Step4_IBM_Core_LR_Reliability_Rep{repetition}.png',buffer.getvalue())
atomic_new(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Reproducibility.json',json_bytes(dict(
    Status=REPRODUCIBILITY_STATUS,Method=REPRODUCIBILITY_METHOD,
    Absolute_Tolerance=NUMERIC_ATOL,Relative_Tolerance=NUMERIC_RTOL,
    Exact_Requirements=['Selected candidates','Classifications','Employee split keys','Seed contexts'],
    Max_Absolute_Differences=REPRODUCIBILITY_ERRORS,
    Procedure='To compare a separate execution, set PREVIOUS_PREDICTIONS_PATH to its exact predictions CSV in Cell 1. A complete second refit is optional via RUN_FULL_REPRODUCIBILITY_REFIT=True. NOT_RUN is not empirical confirmation.')))
print('Primary outputs saved in:',RUN_DIR)





# %%

# Cell 14 — reload saved values, recalculate metrics, recheck all hashes, then mark PASSED
saved=csv_read(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Predictions.csv')
for column in ['Repetition','Outer_Fold','Observed_Target','Predicted_Class','Uncalibrated_Predicted_Class']:
    saved[column]=saved[column].map(integer)
for column in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Threshold','Uncalibrated_Selected_Threshold']:
    # round_trip parsing preserves the >1 cutoff sentinel and boundary decisions.
    saved[column]=pd.read_csv(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Predictions.csv',
                              usecols=[column],float_precision='round_trip')[column]
reloaded=dict(PRIMARY_RUN,predictions=saved)
validate_primary(reloaded)
recalculated,_,_=evaluation_tables(saved)
require(METRICS.drop(columns=['Value']).equals(recalculated.drop(columns=['Value'])),'Saved metric keys/statuses differ.')
require(np.allclose(METRICS.Value.to_numpy(float),recalculated.Value.to_numpy(float),
                    atol=NUMERIC_ATOL,rtol=NUMERIC_RTOL,equal_nan=True),'Metrics cannot be reproduced from saved predictions.')
for name,frame in OUTPUT_TABLES.items():
    require(hash_file(RUN_DIR/name)==hash_bytes(csv_bytes(frame)),'Output bytes differ after saving: '+name)
recheck_sources(SOURCE_HASHES)
VERIFICATION.loc[len(VERIFICATION)]=dict(Check='Saved predictions and metrics round-trip verified; all frozen sources unchanged',Status='PASS',Critical=True)
atomic_new(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Verification.csv',csv_bytes(VERIFICATION))
versions={name:importlib.metadata.version(name) for name in ['numpy','pandas','scikit-learn','scipy','matplotlib','threadpoolctl']}
files={p.name:dict(path=str(p),sha256=hash_file(p)) for p in RUN_DIR.iterdir() if p.is_file()}
evidence=dict(Status='PASSED_TECHNICAL_PROTOTYPE',Execution_Date=datetime.now(TZ).isoformat(),
    Runtime_Origin='ACTUAL_GOOGLE_COLAB',Code_Version=CODE_VERSION,Python=platform.python_version(),
    Software_Versions=versions,Fit_Thread_Limit=1,Observed_Thread_Pools=threadpool_info(),
    Source_Paths_And_Hashes=SOURCE_HASHES,Phase4_Receipt_SHA256=hash_file(PHASE4_RECEIPT_PATH),
    Phase5_Receipt_SHA256=hash_file(PHASE5_RECEIPT_PATH),Frozen_Plan_SHA256=REVIEWED_FROZEN_PLAN_SHA256,
    Preprocessing_Clarification=PREPROCESSING_RULES,Governance=GOVERNANCE_EVIDENCE,
    Deferred_Sensitivity=PLANNED_ENCODING_SENSITIVITY,Feature_List=APPROVED_FEATURES,
    Seed_Contexts={c['split_id']:c['seeds'] for c in CONTEXTS},
    Seed_Notes='Frozen folds reused. Exhaustive candidates do not use candidate-sampling randomness. lbfgs does not actively use random_state; estimator seed is recorded consistently.',
    Scope='IBM Core standard L2 LR unweighted primary procedure only; raw probability robustness stream retained; no fairness branch/model competition.',
    Prediction_Rows=4410,Outer_Contexts=15,Guarded_Base_Fits=len(FIT_AUDIT),
    Reproducibility_Status=REPRODUCIBILITY_STATUS,Reproducibility_Max_Absolute_Differences=REPRODUCIBILITY_ERRORS,
    Absolute_Tolerance=NUMERIC_ATOL,Relative_Tolerance=NUMERIC_RTOL,Warning_Count=len(WARNING_LOG),
    Total_Seconds=(datetime.now(TZ)-RUN_STARTED).total_seconds(),Output_Files=files,
    Evaluation_Note='Joint calibration diagnostic is evaluation-only unpenalized logit regression, implemented numerically after predictions; it never changes any modeling decision. Failures are N/A with reasons. No full-model inference, bootstrap or winner declaration is performed.',
    Validation=VERIFICATION.to_dict('records'))
require(VERIFICATION.loc[VERIFICATION.Critical,'Status'].eq('PASS').all(),'Critical verification failed; do not mark passed.')
atomic_new(RUN_DIR/'Step4_IBM_Core_LR_Prototype_Run_Evidence.json',json_bytes(evidence))
print('PHASE 7 PROTOTYPE PASSED: 4410 held-out IBM Core standard L2 Logistic Regression predictions.')
print('Run evidence:',RUN_DIR/'Step4_IBM_Core_LR_Prototype_Run_Evidence.json')
print('Next is independent prototype verification (Phase 8), not the full model competition.')
display(VERIFICATION)
display(METRICS[(METRICS.Summary_Level=='REPETITION_POOLED')&METRICS.Metric.isin(
    ['Average_Precision','ROC_AUC','MCC','Brier_Score','Log_Loss'])][['Repetition','Probability_Stream','Metric','Value','Status']])
