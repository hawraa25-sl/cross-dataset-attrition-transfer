"""HR Primary reference-only adaptation. Reviewed IBM helpers are inserted by the builder."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv,hashlib,importlib.metadata,io,json,math,os,platform,random,re,sys,traceback,uuid,zipfile
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

CODE_VERSION='Phase6_HR_Primary_Reference_Baselines_v1'
REVIEWED_FROZEN_PLAN_SHA256='86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33'
REVIEWED_CLARIFICATION_SHA256='f1b3a3b13850130009f92fa76941b38aa6d1110e0ea663491e40c628a07a96bd'
IBM_EVIDENCE_SHA256='98aea9b29ccef24c680b0cb688169ea16bbb84a2ce1af2079bc01479582803c4'
OUTER_SEEDS={1:42,2:142,3:242}
BASELINES=['Majority_Class','Stratified_Random','Training_Prevalence_Probability']
LOG_LOSS_EPSILON=1e-6
CLASS_METRICS=['Accuracy','Balanced_Accuracy','MCC','Recall','Precision','F1','Specificity','TN','FP','FN','TP']
PROB_METRICS=['Average_Precision','ROC_AUC','Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept']
ALL_METRICS=CLASS_METRICS+PROB_METRICS
LOWER_IS_BETTER={'Brier_Score','Log_Loss'}
PREDICTION_COLUMNS=['Row_ID','Dataset','Target_Version','Configuration','Baseline_Type','Analysis_Role',
    'Repetition','Outer_Fold','Split_ID','Observed_Target','Predicted_Probability','Predicted_Class',
    'Training_Prevalence','Outer_Seed','Baseline_Seed']
PHASE5_OUTPUTS={'Step4_Outer_Fold_Manifest.csv','Step4_Inner_Fold_Manifest.csv',
    'Step4_Auxiliary_Fold_Manifest.csv','Step4_Fold_Input_Bindings.csv','Step4_Fold_Seed_Usage.csv',
    'Step4_Fold_Validation_Report.csv','Step4_Phase5_Execution_Verification.json'}
PREFIX='Step4_HR_Primary_Baseline_'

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

def load_authorities():
    require(PHASE4_RECEIPT_PATH.is_file() and PHASE5_RECEIPT_PATH.is_file(),
            'Phase 4 or Phase 5 freeze receipt is absent. Do not run baselines.')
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
    for rule in ['Majority-class, stratified-random and training-prevalence constant-probability baselines',
                 '8000+s', 'Pooled OOF metrics are computed separately for each repetition',
                 'zero_division=0', 'Constant probabilities', '1e-6']:
        require(rule in text, f'CONFLICT: expected governing baseline/metric rule unavailable: {rule}')
    print('PASS: reviewed methodology agrees. Hard baselines have no defined probabilities; prevalence has no defined class threshold.')
    print('Inner/auxiliary files were hash-verified only; their assignments will not be loaded or used.')
    return p4, p5, frozen, sources

def baseline_outputs(y_train, test_ids, seed):
    """No y_test parameter: training information determines all behavior."""
    y_train = np.asarray(y_train, dtype=int)
    require(set(y_train) == {0,1}, 'Training classes invalid.')
    prevalence = float(y_train.mean())
    require(prevalence != 0.5, 'Unspecified majority-class tie; stop for methodological review.')
    majority = int(prevalence > 0.5)
    rng = random.Random(int(seed))
    random_classes = rng.choices([0,1], weights=[1-prevalence, prevalence], k=len(test_ids))
    return {
        'Majority_Class': dict(probabilities=[None]*len(test_ids), classes=[majority]*len(test_ids)),
        'Stratified_Random': dict(probabilities=[None]*len(test_ids), classes=random_classes),
        'Training_Prevalence_Probability': dict(probabilities=[prevalence]*len(test_ids), classes=[None]*len(test_ids)),
    }, prevalence, majority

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

def metric_values(predictions):
    y = predictions.Observed_Target.to_numpy(dtype=int)
    require(set(y) == {0,1}, 'One-class evaluation: investigate; two-class metrics cannot be silently replaced.')
    values = {name: None for name in ALL_METRICS}
    reasons = {}
    flags = []
    hard = predictions.Predicted_Class.notna().all()
    probability = predictions.Predicted_Probability.notna().all()
    require(hard or probability, 'No valid baseline output stream.')
    if hard:
        p = predictions.Predicted_Class.to_numpy(dtype=int)
        tn = int(((y==0)&(p==0)).sum()); fp = int(((y==0)&(p==1)).sum())
        fn = int(((y==1)&(p==0)).sum()); tp = int(((y==1)&(p==1)).sum())
        recall, specificity = tp/(tp+fn), tn/(tn+fp)
        precision = tp/(tp+fp) if tp+fp else 0.0
        f1 = 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0
        denominator = math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
        mcc = (tp*tn-fp*fn)/denominator if denominator else 0.0
        values.update(Accuracy=(tp+tn)/len(y), Balanced_Accuracy=(recall+specificity)/2,
                      MCC=mcc, Recall=recall, Precision=precision, F1=f1, Specificity=specificity,
                      TN=tn, FP=fp, FN=fn, TP=tp)
        if not denominator: flags.append('CONSTANT_CLASSIFICATION_MCC_0_PER_PLAN')
        if tp+fp == 0: flags.append('ZERO_PREDICTED_POSITIVES_PRECISION_F1_0_PER_PLAN')
    else:
        for name in CLASS_METRICS:
            reasons[name] = 'No class threshold is specified for the training-prevalence reference; classes are intentionally missing.'
    if probability:
        p = predictions.Predicted_Probability.to_numpy(dtype=float)
        require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(), 'Invalid probability values.')
        ap, auc = ranking_metrics(y,p)
        clipped = np.clip(p, LOG_LOSS_EPSILON, 1-LOG_LOSS_EPSILON)
        values.update(Average_Precision=ap, ROC_AUC=auc, Brier_Score=float(np.mean((p-y)**2)),
                      Log_Loss=float(-np.mean(y*np.log(clipped)+(1-y)*np.log(1-clipped))))
        # No diagnostic logistic regression is fitted in this baseline-only phase.
        for name in ['Calibration_Slope','Calibration_Intercept']:
            reasons[name] = ('Joint slope/intercept not identifiable for constant split probabilities.'
                             if np.unique(p).size == 1 else
                             'Calibration-regression fitting is outside this baseline-only phase; no model fitted.')
        if np.unique(p).size == 1: flags.append('CONSTANT_PROBABILITY_SCORE')
    else:
        for name in PROB_METRICS:
            reasons[name] = 'Hard-label reference only; the frozen plan defines no probability/score stream for this baseline.'
    return values, reasons, flags

def build_results(predictions):
    rows = []
    def append_group(frame, baseline, scope, repetition, fold='', outer_seed='', baseline_seed=''):
        values, reasons, flags = metric_values(frame)
        prevalence = float(frame.Observed_Target.mean())
        train_p = frame.Training_Prevalence
        for metric in ALL_METRICS:
            value = values[metric]
            rows.append(dict(Dataset='HR',Target_Version='Primary',Configuration='Core',Baseline_Type=baseline,
                Analysis_Role='Reference_Baseline',Summary_Level=scope,Repetition=repetition,
                Outer_Fold=fold,Outer_Seed=outer_seed,Baseline_Seed=baseline_seed,
                Training_Prevalence=float(train_p.iloc[0]) if scope=='OUTER_SPLIT' else None,
                Training_Prevalence_Min=float(train_p.min()),Training_Prevalence_Max=float(train_p.max()),
                Majority_Class=int(train_p.iloc[0]>0.5) if baseline=='Majority_Class' and scope=='OUTER_SPLIT' else None,
                N_Test=len(frame),N_Positive=int(frame.Observed_Target.sum()),Evaluation_Prevalence=prevalence,
                No_Skill_AP_Reference=prevalence,Metric=metric,Value=value,
                Metric_Status='OK' if value is not None else 'N/A',NA_Reason=reasons.get(metric,''),
                Score_Source='TRAINING_PREVALENCE_PROBABILITY' if baseline==BASELINES[2] else 'HARD_LABEL_ONLY_NO_SCORE_DEFINED',
                Flags=';'.join(flags),
                Notes='Reference only; not eligible for five-family model selection. '+(
                    'One held-out prediction per employee in this repetition; fold-specific training priors retained.'
                    if scope=='REPETITION_POOLED' else 'Behavior estimated from the corresponding outer-training labels only.')))
    for split in FOLDS:
        r,f = split['repetition'],split['fold']
        for baseline in BASELINES:
            frame = predictions[(predictions.Repetition==r)&(predictions.Outer_Fold==f)&(predictions.Baseline_Type==baseline)]
            append_group(frame,baseline,'OUTER_SPLIT',r,f,split['outer_seed'],
                         split['baseline_seed'] if baseline=='Stratified_Random' else '')
    for repetition in [1,2,3]:
        for baseline in BASELINES:
            frame = predictions[(predictions.Repetition==repetition)&(predictions.Baseline_Type==baseline)]
            require(len(frame)==279 and frame.Row_ID.is_unique, 'Invalid repetition-pooled OOF group.')
            append_group(frame,baseline,'REPETITION_POOLED',repetition,outer_seed=OUTER_SEEDS[repetition])
    # Descriptive fold summaries only; repeated employees/folds are not independent.
    split_results = pd.DataFrame(rows)
    for (baseline,metric), group in split_results[split_results.Summary_Level=='OUTER_SPLIT'].groupby(['Baseline_Type','Metric'],sort=False):
        valid = group[group.Metric_Status=='OK'].Value.astype(float)
        is_count = metric in ['TN','FP','FN','TP']
        for summary in ['MEAN','SD','MEDIAN','WORST']:
            value = None
            reason = ''
            if len(valid)==15 and not (summary=='WORST' and is_count):
                value = {'MEAN':lambda:float(valid.mean()),'SD':lambda:float(valid.std(ddof=1)),
                         'MEDIAN':lambda:float(valid.median()),
                         'WORST':lambda:float(valid.max() if metric in LOWER_IS_BETTER else valid.min())}[summary]()
            else:
                reason = 'Worst direction is undefined for confusion counts.' if summary=='WORST' and is_count else 'Metric is not available in all 15 outer splits for this baseline.'
            row = {c:None for c in split_results.columns}
            row.update(Dataset='HR',Target_Version='Primary',Configuration='Core',Baseline_Type=baseline,Analysis_Role='Reference_Baseline',
                Summary_Level='FOLD_'+summary, Metric=metric,Value=value,Metric_Status='OK' if value is not None else 'N/A',
                NA_Reason=reason,Score_Source=group.Score_Source.iloc[0],N_Test=None,
                Evaluation_Prevalence=float(group.Evaluation_Prevalence.mean()),
                No_Skill_AP_Reference=float(group.No_Skill_AP_Reference.mean()),
                Training_Prevalence_Min=float(group.Training_Prevalence_Min.min()),
                Training_Prevalence_Max=float(group.Training_Prevalence_Max.max()),
                Notes='Descriptive summary of 15 fold metrics; not pooled across repeated employee records; no independence claim or confidence interval.')
            rows.append(row)
    return pd.DataFrame(rows)

REFERENCE_IBM_SOURCE_SHA256='076322bb194d5b39fcf0306509ba3bba270c96c639a098ca86bb013f32bc0a07'

def save_new(path,data):
    path=Path(path).resolve()
    require(path.is_relative_to(RUN_DIR.resolve()),'New output would leave the new HR run folder.')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())

def verify_preservation():
    receipt=RUN_DIR/'Source_Identity_Before_Execution.json'
    require(receipt.is_file() and receipt.read_bytes()==json_bytes(PREPARATION),'Pre-execution source/configuration receipt changed.')
    for path,digest in PREPARATION['Preserved_Existing_Baseline_File_Hashes'].items():
        require(Path(path).is_file() and hash_file(path)==digest,'Previously existing baseline file changed: '+path)
    source=Path(PREPARATION['Executed_Source']['Path'])
    require(source==Path(__file__).resolve() and hash_file(source)==PREPARATION['Executed_Source']['SHA256'],
            'Executed source snapshot changed or does not identify this module.')

def initialize(config,preparation):
    global PROJECT_DIR,PHASE4_RECEIPT_PATH,FROZEN_PLAN_PATH,PHASE5_DIR,PHASE5_RECEIPT_PATH,OUTER_MANIFEST_PATH
    global RUN_DIR,TZ,PREPARATION,CONFIG,VERIFICATION,SOURCE_HASHES,RUNTIME_ORIGIN
    CONFIG=dict(config);PREPARATION=preparation;TZ=ZoneInfo('Asia/Beirut')
    require(CONFIG==PREPARATION['Configuration'],'Configuration differs from its pre-execution record.')
    PROJECT_DIR=Path(config['PROJECT_DIR']).resolve();RUN_DIR=project_path(config['RUN_DIR'])
    require(RUN_DIR.parent==(PROJECT_DIR/'06_baselines').resolve(),'HR run folder must be directly under 06_baselines.')
    PHASE4_RECEIPT_PATH=project_path(config['PHASE4_RECEIPT_PATH']);FROZEN_PLAN_PATH=project_path(config['FROZEN_PLAN_PATH'])
    PHASE5_DIR=project_path(config['PHASE5_DIR']);PHASE5_RECEIPT_PATH=PHASE5_DIR/'Step4_Phase5_Fold_Freeze_Receipt.json'
    OUTER_MANIFEST_PATH=PHASE5_DIR/'Step4_Outer_Fold_Manifest.csv'
    RUNTIME_ORIGIN='ACTUAL_GOOGLE_COLAB' if 'google.colab' in sys.modules and Path('/content').is_dir() else 'OFFLINE_ENGINEERING_TEST_ONLY'
    VERIFICATION=[];SOURCE_HASHES={}
    require(PREPARATION['Recorded_Before_Execution'] is True,'Source identity was not prepared before execution.')
    verify_preservation()

def check_row(name,details):
    VERIFICATION.append(dict(Check_ID=f'HRB_{len(VERIFICATION)+1:02d}',Check_Name=name,Status='PASS',
        Details=details,Verification_Date=datetime.now(TZ).isoformat()))

def guarded_step(name,function):
    """Only this run receives diagnostics on failure; frozen/old files are never repaired."""
    try:
        verify_preservation()
        result=function()
        verify_preservation()
        return result
    except BaseException as error:
        failed=dict(Status='FAILED',Step=name,Error=repr(error),Traceback=traceback.format_exc(),
            Runtime_Origin=RUNTIME_ORIGIN,Execution_Date=datetime.now(TZ).isoformat(),
            Executed_Source=PREPARATION['Executed_Source'],No_Claim_Of_Success=True)
        save_new(RUN_DIR/(PREFIX+'Failure_'+uuid.uuid4().hex+'.json'),json_bytes(failed))
        print('STOP:',name,'failed. Failure evidence preserved in',RUN_DIR)
        raise

def load_hr_inputs_and_splits():
    manifest=csv_read(FROZEN_RECORDS['inputs'])
    need_columns(manifest,['Input_ID','Relative_Path','SHA256','Dataset','Target_Version',
        'Feature_Configuration','Rows','Columns','Verification_Status'],'Frozen input manifest')
    binding=csv_read(PHASE5_DIR/'Step4_Fold_Input_Bindings.csv')
    need_columns(binding,['Input_ID','Resolved_Path','SHA256','Dataset','Target_Version','Feature_Configuration',
        'Used_For_Splitting','Role'],'Frozen fold input bindings')
    execution=json.loads((PHASE5_DIR/'Step4_Phase5_Execution_Verification.json').read_text(encoding='utf-8'))
    execution_bindings=pd.DataFrame(execution['Input_Bindings'])
    frames={};entries={};paths={}
    for kind in ['Core','Extended']:
        input_id='HR_Primary_'+kind;rows=manifest[manifest.Input_ID.eq(input_id)]
        require(len(rows)==1,'Expected one unique frozen manifest entry: '+input_id)
        row=rows.iloc[0]
        require(row.Dataset=='HR' and row.Target_Version=='Primary' and row.Feature_Configuration==kind
            and row.Verification_Status=='VERIFIED','Manifest identity/status conflicts: '+input_id)
        path=checked(row.Relative_Path,row.SHA256,SOURCE_HASHES,input_id)
        require(PHASE5_RECEIPT['Source_Hashes'].get(str(path))==row.SHA256,'Fold receipt input hash conflicts: '+input_id)
        for table in [binding,execution_bindings]:
            selected=table[table.Input_ID.eq(input_id)]
            require(len(selected)==1,'Frozen input binding missing/duplicated: '+input_id)
            bound=selected.iloc[0]
            require(project_path(bound.Resolved_Path)==path and bound.SHA256==row.SHA256
                and bound.Dataset=='HR' and bound.Target_Version=='Primary' and bound.Feature_Configuration==kind
                and bound.Used_For_Splitting==('YES' if kind=='Core' else 'NO') and bound.Role=='MODEL_READY',
                'Core/Extended frozen cohort binding conflicts: '+input_id)
        frame=csv_read(path);need_columns(frame,['Row_ID','Attrition'],input_id)
        require(len(frame)==integer(row.Rows)==279 and len(frame.columns)==integer(row.Columns),'HR dimensions conflict.')
        require(frame.Row_ID.is_unique and frame.Row_ID.str.fullmatch(r'HR_ROW_[0-9A-F]{12}').all(),
                'Expected 279 unique anonymous HR Row_ID values.')
        require(set(frame.Attrition)=={'0','1'} and frame.Attrition.eq('1').sum()==72 and frame.Attrition.eq('0').sum()==207,
                'HR Primary target must be complete binary 0/1 with 72 positive and 207 negative employees.')
        for name,count in [('Positive_Count',72),('Negative_Count',207)]:
            if name in row.index and row[name]!='':require(integer(row[name])==count,'Frozen HR target count conflict.')
        # Predictor columns are never passed to baseline functions or used for ordering.
        frames[kind]=frame[['Row_ID','Attrition']].copy();entries[kind]=row;paths[kind]=str(path)
    core,extended=frames['Core'],frames['Extended']
    require(set(core.Row_ID)==set(extended.Row_ID),'Core/Extended employees differ; shared applicability rejected.')
    y=core.set_index('Row_ID').Attrition.astype(int)
    require(np.array_equal(y.to_numpy(),extended.set_index('Row_ID').loc[y.index,'Attrition'].to_numpy(int)),
            'Core/Extended targets differ by Row_ID; shared applicability rejected.')
    require(execution.get('Methodology',{}).get('Ordering')=='Original frozen Core CSV row order',
            'Frozen test ordering convention is not the reviewed IBM convention.')
    require(execution.get('Cohort_Row_Order_Hashes',{}).get('HR_Primary')==hash_bytes(json_bytes(core.Row_ID.tolist())),
            'Frozen HR Core row-order hash conflicts.')
    outer=csv_read(OUTER_MANIFEST_PATH)
    need_columns(outer,['Dataset','Target_Version','Cohort_Group','Row_ID','Repetition','Outer_Fold','Outer_Seed',
        'Split_ID','Assignment_Role','Input_Hash'],'Frozen outer manifest')
    selected=outer[outer.Dataset.eq('HR') & outer.Target_Version.eq('Primary')].copy()
    require(len(selected)==279*15 and selected.Cohort_Group.eq('HR_Primary').all()
        and selected.Input_Hash.eq(entries['Core'].SHA256).all(),'HR outer manifest scope/input hash conflicts.')
    for column in ['Repetition','Outer_Fold','Outer_Seed']:selected[column]=selected[column].map(integer)
    require(set(selected.Assignment_Role)=={'TRAIN','TEST'} and not selected.duplicated(['Split_ID','Row_ID']).any(),
            'Invalid or duplicated outer memberships.')
    require(set(zip(selected.Repetition,selected.Outer_Fold))=={(r,f) for r in [1,2,3] for f in range(1,6)},
            'Expected the existing 15 HR Primary outer evaluations.')
    seeds=csv_read(FROZEN_RECORDS['seeds'])
    need_columns(seeds,['seed_id','cohort_group','analysis_phase','repetition','outer_fold','stochastic_component','seed'],
        'Frozen seed register')
    require(seeds.seed_id.is_unique,'Duplicate frozen seed IDs.');seeds=seeds.set_index('seed_id')
    folds=[];audit=[]
    for (r,f),membership in selected.groupby(['Repetition','Outer_Fold'],sort=True):
        r,f=int(r),int(f);s=5*(r-1)+f-1;seed=8000+s;split_id=f'HR_Primary__MAIN_r{r}__OUTER_f{f}'
        require(membership.Split_ID.nunique()==1 and membership.Split_ID.iloc[0]==split_id
            and membership.Outer_Seed.eq(OUTER_SEEDS[r]).all(),'Frozen HR split/outer seed conflicts.')
        for key,value,component in [(f'HR_Primary_r{r}_outer',OUTER_SEEDS[r],'OUTER_SPLIT'),
                                    (f'HR_Primary_r{r}_f{f}_STRATIFIED_BASELINE',seed,'STRATIFIED_BASELINE')]:
            require(key in seeds.index,'Missing registered seed: '+key);record=seeds.loc[key]
            require(integer(record.seed)==value and record.cohort_group=='HR_Primary' and record.analysis_phase=='MAIN'
                and integer(record.repetition)==r and record.stochastic_component==component,'Frozen seed context conflict: '+key)
            if component=='STRATIFIED_BASELINE':require(integer(record.outer_fold)==f,'Seed outer fold conflicts.')
        train=membership.loc[membership.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist()
        test=membership.loc[membership.Assignment_Role.eq('TEST'),'Row_ID'].tolist()
        require(len(test) in [55,56] and len(train)+len(test)==279 and len(set(train))==len(train)
            and len(set(test))==len(test) and not set(train)&set(test) and set(train)|set(test)==set(y.index),
            'HR train/test membership is not complete and disjoint.')
        require(train==[x for x in core.Row_ID if x in set(train)] and test==[x for x in core.Row_ID if x in set(test)],
                'Frozen manifest row order differs from the receipt-bound Core row order; do not silently reorder.')
        require(set(y.loc[train])=={0,1} and set(y.loc[test])=={0,1},'HR fold lacks a class.')
        p=float(y.loc[train].mean());require(p!=0.5,'Majority tie has no frozen rule; stop for review.')
        folds.append(dict(repetition=r,fold=f,outer_seed=OUTER_SEEDS[r],baseline_seed=seed,split_id=split_id,
            train_ids=train,test_ids=test))
        audit.append(dict(Split_ID=split_id,Repetition=r,Outer_Fold=f,N_Train=len(train),N_Test=len(test),
            Training_Positive=int(y.loc[train].sum()),Training_Prevalence=p,Majority_Class=int(p>0.5),
            Baseline_Seed=seed,Training_ID_Hash=hash_bytes(json_bytes(train)),Test_Order_Hash=hash_bytes(json_bytes(test))))
    tests=selected[selected.Assignment_Role.eq('TEST')].groupby(['Repetition','Row_ID']).size()
    require(len(tests)==837 and tests.eq(1).all(),'Each HR employee must be held out exactly once per repetition.')
    applicability=dict(Verified=True,Dataset='HR',Target_Version='Primary',Configurations=['Core','Extended'],
        Core_Path=paths['Core'],Extended_Path=paths['Extended'],Core_SHA256=entries['Core'].SHA256,
        Extended_SHA256=entries['Extended'].SHA256,Outer_Manifest_SHA256=hash_file(OUTER_MANIFEST_PATH),
        Basis='Same Row_ID population and targets; Phase 5 binds Extended to the Core-generated shared HR_Primary cohort manifests; frozen Core test-ID ordering and registered seeds are reused for both configurations.',
        Duplicate_Extended_Prediction_Rows_Created=False,Prediction_Configuration_Label='Core')
    return y,folds,audit,applicability

def preflight():
    global PHASE4_RECEIPT,PHASE5_RECEIPT,FROZEN_RECORDS,SOURCE_HASHES,HR_TARGET,FOLDS,TRAINING_AUDIT,APPLICABILITY
    evidence_path=project_path(CONFIG['IBM_EVIDENCE_PATH'])
    checked(evidence_path,IBM_EVIDENCE_SHA256,SOURCE_HASHES,'Preserved IBM baseline evidence')
    ibm=json.loads(evidence_path.read_text(encoding='utf-8'))
    require(ibm['Code_Version']=='Phase6_IBM_Core_v1' and ibm['Status']=='VALIDATED_IBM_CORE_REFERENCE_BASELINES',
            'Uploaded IBM implementation/evidence identity conflicts.')
    require('random.Random(seed).choices([0,1],weights=[1-p_train,p_train])' in ibm['Random_Generator']
        and 'frozen test-ID order' in ibm['Random_Generator'],'Existing IBM RNG/order convention conflicts.')
    for name,digest in ibm['Output_SHA256'].items():
        require(Path(name).name==name,'Invalid IBM output basename.')
        path=project_path(ibm['Output_Paths'][name])
        require(path==evidence_path.parent/name,'Unexpected IBM baseline output location.')
        checked(path,digest,SOURCE_HASHES,'Preserved IBM output')
    ibm_sources=dict(SOURCE_HASHES)
    PHASE4_RECEIPT,PHASE5_RECEIPT,FROZEN_RECORDS,authority_sources=load_authorities()
    SOURCE_HASHES.update(authority_sources);SOURCE_HASHES.update(ibm_sources)
    require(hash_file(PHASE4_RECEIPT_PATH)==ibm['Phase4_Receipt_SHA256']
        and hash_file(PHASE5_RECEIPT_PATH)==ibm['Phase5_Receipt_SHA256'],'Current receipts differ from the existing IBM baseline evidence.')
    clarification=checked(CONFIG['CLARIFICATION_PATH'],REVIEWED_CLARIFICATION_SHA256,SOURCE_HASHES,'Approved clarification')
    require('IBM' in plan_text(clarification),'Clarification identity/content conflicts.')
    HR_TARGET,FOLDS,TRAINING_AUDIT,APPLICABILITY=load_hr_inputs_and_splits()
    check_row('Frozen authorities, inputs and outer folds','Existing IBM files and Phase 4/5 receipts match; no artifact changed.')
    check_row('Exact HR Primary cohort','279 unique anonymous IDs; target 207 negative, 72 positive; verified by Row_ID.')
    check_row('Frozen seed schedule and employee ordering','15 outer contexts; random.Random.choices; registered 8000+s; saved Core test-ID order.')
    check_row('Core/Extended applicability','Core/Extended IDs, targets and shared frozen cohort/seed bindings verified. No Extended duplicate rows.')
    check_row('Clarification applicability','Approved IBM Core LR preprocessing clarification is recorded by hash; no LR preprocessing is applied to these HR reference baselines.')
    recheck_sources(SOURCE_HASHES);return APPLICABILITY

def make_hr_predictions(y,folds):
    records=[]
    for split in folds:
        outputs,p,majority=baseline_outputs(y.loc[split['train_ids']],split['test_ids'],split['baseline_seed'])
        for baseline in BASELINES:
            for index,row_id in enumerate(split['test_ids']):
                records.append(dict(Row_ID=row_id,Dataset='HR',Target_Version='Primary',Configuration='Core',
                    Baseline_Type=baseline,Analysis_Role='Reference_Baseline',Repetition=split['repetition'],
                    Outer_Fold=split['fold'],Split_ID=split['split_id'],Observed_Target=int(y.loc[row_id]),
                    Predicted_Probability=outputs[baseline]['probabilities'][index],Predicted_Class=outputs[baseline]['classes'][index],
                    Training_Prevalence=p,Outer_Seed=split['outer_seed'],
                    Baseline_Seed=split['baseline_seed'] if baseline=='Stratified_Random' else None))
    return pd.DataFrame(records,columns=PREDICTION_COLUMNS)

def validate_hr_predictions(predictions):
    require(predictions.columns.tolist()==PREDICTION_COLUMNS and len(predictions)==2511,'HR prediction schema/count conflicts.')
    require(predictions.Dataset.eq('HR').all() and predictions.Target_Version.eq('Primary').all()
        and predictions.Configuration.eq('Core').all() and predictions.Analysis_Role.eq('Reference_Baseline').all(),
            'Unexpected scope; only HR Primary Core reference rows are permitted.')
    require(set(predictions.Baseline_Type)==set(BASELINES) and not predictions.duplicated(['Row_ID','Repetition','Baseline_Type']).any(),
            'Baseline labels or unique held-out prediction keys conflict.')
    require(predictions.Observed_Target.isin([0,1]).all() and predictions.Predicted_Class.dropna().isin([0,1]).all(),
            'Targets and available predicted classes must be exact binary values, not rounded values.')
    require(predictions.groupby('Baseline_Type').size().eq(837).all(),'Expected 837 prediction rows per baseline.')
    for split in FOLDS:
        r,f=split['repetition'],split['fold'];train=HR_TARGET.loc[split['train_ids']];p=float(train.mean())
        for baseline in BASELINES:
            part=predictions[predictions.Repetition.eq(r)&predictions.Outer_Fold.eq(f)&predictions.Baseline_Type.eq(baseline)]
            require(part.Row_ID.tolist()==split['test_ids'] and part.Split_ID.eq(split['split_id']).all(),
                    'Test membership/order or Split_ID conflict.')
            require(np.array_equal(part.Observed_Target.to_numpy(int),HR_TARGET.loc[part.Row_ID].to_numpy(int)),
                    'Observed targets do not match frozen HR targets by Row_ID.')
            require(np.allclose(part.Training_Prevalence.to_numpy(float),p,atol=1e-15,rtol=0)
                and part.Outer_Seed.eq(split['outer_seed']).all(),'Training prevalence/outer seed conflict.')
            if baseline==BASELINES[2]:
                require(part.Predicted_Class.isna().all() and part.Baseline_Seed.isna().all(),
                        'Undefined prevalence classes/seed must remain missing.')
                require(np.isfinite(part.Predicted_Probability).all()
                    and np.allclose(part.Predicted_Probability.to_numpy(float),p,atol=1e-15,rtol=0),
                        'Prevalence probabilities must equal the training prior, without clipping.')
            else:
                require(part.Predicted_Probability.isna().all(),'Hard-label probabilities must remain missing.')
                if baseline=='Majority_Class':
                    expected=[int(p>0.5)]*len(part)
                    require(part.Baseline_Seed.isna().all(),'Majority baseline seed must remain missing.')
                else:
                    require(part.Baseline_Seed.eq(split['baseline_seed']).all(),'Random seed conflict.')
                    expected=random.Random(split['baseline_seed']).choices([0,1],weights=[1-p,p],k=len(part))
                require(np.array_equal(part.Predicted_Class.to_numpy(int),expected),'Training-only class/RNG reproduction failed.')
    p=predictions.Predicted_Probability.dropna().to_numpy(float)
    require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Available probabilities are invalid.')
    for (baseline,repetition),part in predictions.groupby(['Baseline_Type','Repetition']):
        require(len(part)==279 and part.Row_ID.is_unique and set(part.Row_ID)==set(HR_TARGET.index),
                'Every repetition must cover every employee exactly once per baseline.')

def independent_metric_values(frame):
    """Separate checking implementation: pairwise AUC and threshold-group AP."""
    y=frame.Observed_Target.to_numpy(int);values={name:None for name in ALL_METRICS}
    if frame.Predicted_Class.notna().all():
        c=frame.Predicted_Class.to_numpy(int)
        tn=sum((a==0 and b==0) for a,b in zip(y,c));fp=sum((a==0 and b==1) for a,b in zip(y,c))
        fn=sum((a==1 and b==0) for a,b in zip(y,c));tp=sum((a==1 and b==1) for a,b in zip(y,c))
        tpr=tp/(tp+fn);tnr=tn/(tn+fp);den=math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
        values.update(TN=tn,FP=fp,FN=fn,TP=tp,Accuracy=(tn+tp)/len(y),Recall=tpr,Specificity=tnr,
            Balanced_Accuracy=(tpr+tnr)/2,Precision=tp/(tp+fp) if tp+fp else 0,
            F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,MCC=(tn*tp-fp*fn)/den if den else 0)
    else:
        p=frame.Predicted_Probability.to_numpy(float);positive=p[y==1];negative=p[y==0]
        auc=float(np.mean((positive[:,None]>negative[None,:])+0.5*(positive[:,None]==negative[None,:])))
        ap=0.0;previous_recall=0.0
        for threshold in sorted(set(p),reverse=True):
            selected=p>=threshold;tp=int(y[selected].sum());recall=tp/len(positive)
            ap+=(recall-previous_recall)*tp/int(selected.sum());previous_recall=recall
        clipped=[min(1-LOG_LOSS_EPSILON,max(LOG_LOSS_EPSILON,float(q))) for q in p]
        values.update(Average_Precision=ap,ROC_AUC=auc,Brier_Score=sum((float(q)-int(t))**2 for q,t in zip(p,y))/len(y),
            Log_Loss=-sum(int(t)*math.log(q)+(1-int(t))*math.log(1-q) for q,t in zip(clipped,y))/len(y))
    return values

def verify_metrics_independently(predictions,results):
    require(len(results)==1122 and results.Dataset.eq('HR').all() and results.Target_Version.eq('Primary').all()
        and results.Configuration.eq('Core').all() and results.Analysis_Role.eq('Reference_Baseline').all(),'Result count/scope conflicts.')
    key=['Baseline_Type','Summary_Level','Repetition','Outer_Fold','Metric']
    require(not results.duplicated(key).any() and set(results.Metric)==set(ALL_METRICS),'Duplicate/invalid metric keys.')
    require(set(results.Summary_Level)=={'OUTER_SPLIT','REPETITION_POOLED','FOLD_MEAN','FOLD_SD','FOLD_MEDIAN','FOLD_WORST'},
            'Unexpected pooling/summary scope.')
    require(results.loc[results.Metric_Status.eq('N/A'),'NA_Reason'].fillna('').ne('').all(),'Missing N/A reasons.')
    require(results.loc[results.Metric_Status.eq('OK'),'NA_Reason'].fillna('').eq('').all(),'Available metrics have contradictory N/A reasons.')
    checked_count=0;split_values={}
    def check_value(row,value):
        nonlocal checked_count
        if value is None:require(row.Metric_Status=='N/A' and pd.isna(row.Value),'Unsupported metric was fabricated.')
        else:require(row.Metric_Status=='OK' and math.isfinite(float(row.Value))
            and math.isclose(float(row.Value),float(value),abs_tol=1e-12,rel_tol=1e-12),'Saved metric differs from independent reconstruction: '+str(row.Metric))
        checked_count+=1
    for baseline in BASELINES:
        for scope in ['OUTER_SPLIT','REPETITION_POOLED']:
            selected=results[results.Baseline_Type.eq(baseline)&results.Summary_Level.eq(scope)]
            require(len(selected)==(15 if scope=='OUTER_SPLIT' else 3)*len(ALL_METRICS),'Missing split/pooled metric rows.')
            for (r,f),group in selected.groupby(['Repetition','Outer_Fold'],dropna=False):
                r=int(r);part=predictions[predictions.Baseline_Type.eq(baseline)&predictions.Repetition.eq(r)]
                if scope=='OUTER_SPLIT':part=part[part.Outer_Fold.eq(int(f))]
                values=independent_metric_values(part)
                require(set(group.Metric)==set(ALL_METRICS),'Metric set conflicts.')
                for row in group.itertuples():
                    require(int(row.N_Test)==len(part) and int(row.N_Positive)==int(part.Observed_Target.sum())
                        and math.isclose(float(row.Evaluation_Prevalence),float(part.Observed_Target.mean()),abs_tol=1e-12),
                            'Metric evaluation counts/prevalence conflict.')
                    check_value(row,values[row.Metric])
                    if scope=='OUTER_SPLIT':split_values.setdefault((baseline,row.Metric),[]).append(values[row.Metric])
        for metric in ALL_METRICS:
            valid=split_values[(baseline,metric)]
            for summary in ['MEAN','SD','MEDIAN','WORST']:
                value=None
                if all(x is not None for x in valid) and not(summary=='WORST' and metric in ['TN','FP','FN','TP']):
                    a=np.asarray(valid,float)
                    value={'MEAN':lambda:np.mean(a),'SD':lambda:np.std(a,ddof=1),'MEDIAN':lambda:np.median(a),
                        'WORST':lambda:np.max(a) if metric in LOWER_IS_BETTER else np.min(a)}[summary]()
                rows=results[results.Baseline_Type.eq(baseline)&results.Summary_Level.eq('FOLD_'+summary)&results.Metric.eq(metric)]
                require(len(rows)==1,'Missing/duplicate fold summary.');check_value(next(rows.itertuples()),value)
    require(checked_count==1122,'Not every saved metric record was independently checked.')
    return checked_count

def compute():
    global PREDICTIONS,RESULTS
    require('HR_TARGET' in globals(),'Run preflight before generating baselines.')
    recheck_sources(SOURCE_HASHES)
    PREDICTIONS=make_hr_predictions(HR_TARGET,FOLDS);validate_hr_predictions(PREDICTIONS)
    RESULTS=build_results(PREDICTIONS)
    count=verify_metrics_independently(PREDICTIONS,RESULTS)
    require(csv_bytes(make_hr_predictions(HR_TARGET,FOLDS))==csv_bytes(PREDICTIONS),'Predictions are not byte-reproducible.')
    check_row('Held-out coverage and unique prediction keys','2511 rows; 837 per baseline; 279 per repetition; 45 baseline outer evaluations.')
    check_row('Training-only majority and prevalence','Predictions reconstructed from each split training target; held-out labels used only for evaluation.')
    check_row('Random labels reproduced','Exact recorded seed and frozen test-ID order reproduce every random class.')
    check_row('Intentional missing fields and valid probabilities','Hard labels have no probabilities; prevalence has no classes; only random has Baseline_Seed.')
    check_row('Metrics independently reconstructed',str(count)+' records checked, including intentional N/As and descriptive fold summaries; AP/AUC checked by a separate algorithm.')
    check_row('No candidate modeling or sensitivity execution','No estimator fitting, inner CV, calibration, threshold selection, fold generation or HR A/B execution.')
    print('Prepared 2511 HR Primary predictions and 1122 result rows. No candidate model was trained.')
    return len(PREDICTIONS),len(RESULTS)

def saved_numeric(path,predictions=False):
    table=csv_read(path)
    names=(['Repetition','Outer_Fold','Observed_Target','Outer_Seed','Baseline_Seed','Predicted_Class','Predicted_Probability','Training_Prevalence']
        if predictions else ['Repetition','Outer_Fold','Value','N_Test','N_Positive','Evaluation_Prevalence'])
    for name in names:table[name]=pd.to_numeric(table[name].mask(table[name].eq('')),errors='raise')
    return table

def save_outputs():
    require('PREDICTIONS' in globals() and 'RESULTS' in globals(),'Generate and verify predictions first.')
    require(not (RUN_DIR/(PREFIX+'Run_Evidence.json')).exists(),'This run is already finalized. Preserve it; do not write over it.')
    recheck_sources(SOURCE_HASHES);verify_preservation()
    for suffix,table in [('Predictions.csv',PREDICTIONS),('Results.csv',RESULTS)]:save_new(RUN_DIR/(PREFIX+suffix),csv_bytes(table))
    saved_pred=saved_numeric(RUN_DIR/(PREFIX+'Predictions.csv'),True)
    saved_results=saved_numeric(RUN_DIR/(PREFIX+'Results.csv'))
    validate_hr_predictions(saved_pred);count=verify_metrics_independently(saved_pred,saved_results)
    check_row('Saved CSV round-trip validation','Every saved prediction revalidated and all '+str(count)+' saved metric records independently recalculated.')
    recheck_sources(SOURCE_HASHES);verify_preservation()
    check_row('Frozen and existing artifacts preserved','All recorded source hashes and all files present in 06_baselines before this run remain unchanged.')
    save_new(RUN_DIR/(PREFIX+'Verification.csv'),csv_bytes(pd.DataFrame(VERIFICATION)))
    outputs={p.name:dict(path=str(p),sha256=hash_file(p)) for p in RUN_DIR.iterdir() if p.is_file()}
    evidence=dict(Status='VALIDATED_HR_PRIMARY_REFERENCE_BASELINES',Code_Version=CODE_VERSION,
        Execution_Date=datetime.now(TZ).isoformat(),Execution_ID=RUN_DIR.name,Runtime_Origin=RUNTIME_ORIGIN,
        Python=platform.python_version(),Package_Versions={p:importlib.metadata.version(p) for p in ['numpy','pandas']},
        Scope=dict(Dataset='HR',Target_Version='Primary',Configuration='Core',Analysis_Role='Reference_Baseline'),
        Executed_Source=PREPARATION['Executed_Source'],Source_Identity_Receipt=str(RUN_DIR/'Source_Identity_Before_Execution.json'),
        Reference_IBM_Implementation=dict(Source_SHA256=REFERENCE_IBM_SOURCE_SHA256,Code_Version='Phase6_IBM_Core_v1',
            Evidence_Path=CONFIG['IBM_EVIDENCE_PATH'],Evidence_SHA256=IBM_EVIDENCE_SHA256,
            Note='Reviewed authoring source supplies unchanged baseline and metric functions; no retrospective executed-source claim is made for the historical IBM run.'),
        Input_Paths_And_Hashes=dict(SOURCE_HASHES),Phase4_Receipt_SHA256=hash_file(PHASE4_RECEIPT_PATH),
        Phase5_Receipt_SHA256=hash_file(PHASE5_RECEIPT_PATH),Frozen_Plan_SHA256=REVIEWED_FROZEN_PLAN_SHA256,
        Training_Only_Split_Audit=TRAINING_AUDIT,Core_Extended_Applicability=APPLICABILITY,
        Random_Generator='Independent Python random.Random(seed).choices([0,1],weights=[1-p_train,p_train]) per split; frozen test-ID order',
        Seed_Derivation='s=5*(repetition-1)+(outer_fold-1); registered stratified baseline seed=8000+s',
        Prediction_Rows=len(saved_pred),Rows_Per_Baseline=837,Outer_Evaluations_Per_Baseline=15,Total_Baseline_Outer_Evaluations=45,
        Result_Rows=len(saved_results),Metric_Records_Independently_Recalculated=count,Output_Files=outputs,
        Model_Trained=False,Inner_CV_Run=False,Folds_Regenerated=False,Calibration_Run=False,Threshold_Selection_Run=False,
        HR_Sensitivity_A_B_Run=False,Eligible_For_Five_Family_Model_Selection=False,
        Validation_Checks=VERIFICATION,
        Notes=['Hard-label baselines have no defined probability stream; prevalence baseline has no defined class threshold.',
            'Only log loss clips probabilities to [1e-6,1-1e-6]. Saved probabilities are unchanged.',
            'Pooling is separate for each repetition. Fold means/SD/median/worst are descriptive, without independence claims.',
            'Within each fold prevalence probabilities are constant. Across folds they can differ: pooled AP/AUC reflect these priors, not learned employee patterns.',
            'This new HR run does not modify or replace the existing IBM outputs or any frozen artifact.'])
    save_new(RUN_DIR/(PREFIX+'Run_Evidence.json'),json_bytes(evidence))
    return evidence

def summary():
    path=RUN_DIR/(PREFIX+'Run_Evidence.json');require(path.is_file(),'Run is not finalized; inspect failures before proceeding.')
    evidence=json.loads(path.read_text(encoding='utf-8'))
    for name,entry in evidence['Output_Files'].items():
        require(Path(name).name==name and Path(entry['path']).resolve()==RUN_DIR/name,'Output path conflict.')
        require(hash_file(RUN_DIR/name)==entry['sha256'],'Saved output hash changed.')
    recheck_sources(SOURCE_HASHES);verify_preservation()
    print('HR PRIMARY REFERENCE BASELINES COMPLETE: 2511 predictions; 1122 metric records; 45 baseline outer evaluations.')
    print('Verified applicability: HR Primary Core and Extended, without duplicate prediction rows.')
    print('Saved in:',RUN_DIR)
    print('No candidate model was trained. Existing IBM baselines were preserved.')
    return pd.DataFrame(evidence['Validation_Checks'])
