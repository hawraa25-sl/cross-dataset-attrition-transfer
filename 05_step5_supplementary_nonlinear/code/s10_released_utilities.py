"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S6 tested utilities; import never fits. No scientific runner is created here.
"""
import json,hashlib,math,os,uuid,io
from pathlib import Path
import numpy as np
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok,why):
    if not ok:raise ValueError(why)
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(o):return sha(jb(o))
def pin(p):
    p=Path(p);h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def atomic(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(),'Preserve existing file: '+str(p));tmp=p.with_name(p.name+'.tmp_'+uuid.uuid4().hex)
    with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
    need(tmp.read_bytes()==b,'Temporary readback differs');os.replace(tmp,p)
    need(pin(p)['SHA256']==sha(b),'Atomic readback differs');return pin(p)
def mcc_threshold(labels,probabilities):
    y=np.asarray(labels);p=np.asarray(probabilities,float)
    need(y.ndim==p.ndim==1 and len(y)==len(p)>0,'Threshold alignment/empty')
    need(set(y.tolist())<= {0,1} and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid threshold inputs')
    cuts=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)]);rows=[]
    for t in cuts:
        q=p>=t;tp=int(np.sum(q&(y==1)));tn=int(np.sum(~q&(y==0)));fp=int(np.sum(q&(y==0)));fn=int(np.sum(~q&(y==1)))
        den=(tp+fp)*(tp+fn)*(tn+fp)*(tn+fn)
        v=(tp*tn-fp*fn)/math.sqrt(den) if den else 0.
        rows.append({'Threshold':float(t),'MCC':v,'TP':tp,'TN':tn,'FP':fp,'FN':fn,'Zero_Denominator':not bool(den),'Constant_Prediction':bool(q.all() or (~q).all())})
    best=max(r['MCC'] for r in rows);selected=max((r for r in rows if best-r['MCC']<=1e-12),key=lambda r:r['Threshold'])
    return {'Selected':selected,'Candidates':rows,'Predictions':(p>=selected['Threshold']).astype(int).tolist()}

# These schemas materialize the frozen output requirements; they add traceability,
# not new scientific estimands. Later runners must use these tested validators.
COMMON={'Analysis_Label':'str','Run_ID':'str','Unit_ID':'str','Procedure_ID':'str','Direction':'str','Source_Target':'str','External_Target':'str','Configuration':'str','Compensation':'str','Fit_Scope':'str'}
SCHEMAS={
 'candidate_scores':({'Candidate_ID':'str','Inner_Fold':'int','Uncalibrated_AP':'optional_float','Status':'str','Undefined_Reason':'str'},['Unit_ID','Candidate_ID','Inner_Fold']),
 'selection':({'Candidate_ID':'str','Mean_Inner_AP':'float','Weighting':'str','Catalog_SHA256':'hash'},['Unit_ID']),
 'memberships':({'Layer':'str','Parent_ID_Hash':'hash','Training_ID_Hash':'hash','Heldout_ID_Hash':'hash','Seed':'int'},['Unit_ID','Layer','Training_ID_Hash']),
 'stopping':({'Fit_ID':'str','Parent_ID_Hash':'hash','Pilot_ID_Hash':'hash','Stop_ID_Hash':'hash','Requested_Iterations':'int','Actual_Iterations':'int','Resolution':'str'},['Unit_ID','Fit_ID']),
 'calibration':({'Fit_ID':'str','Method':'str','Ensemble':'bool','Margin_Class':'int','Membership_SHA256':'hash'},['Unit_ID','Fit_ID']),
 'threshold':({'Probability_Stream':'str','Threshold':'float','MCC':'float','Constant_Prediction':'bool','Membership_SHA256':'hash'},['Unit_ID','Probability_Stream']),
 'predictions':({'Row_ID':'str','Population':'str','Probability_Stream':'str','Probability':'float','Threshold':'float','Predicted_Class':'int'},['Unit_ID','Population','Probability_Stream','Row_ID']),
 'metrics':({'Population':'str','Probability_Stream':'str','Metric':'str','Value':'optional_float','Undefined_Reason':'str','Eligible_N':'int'},['Unit_ID','Population','Probability_Stream','Metric']),
 'warnings':({'Fit_ID':'str','Stage':'str','Severity':'str','Message':'str','Disposition':'str'},['Unit_ID','Fit_ID','Stage','Message']),
 'checkpoint':({'Fit_ID':'str','Complete_Identity_SHA256':'hash','State_SHA256':'hash','Status':'str'},['Unit_ID','Fit_ID']),
 'inventory':({'Artifact_Role':'str','Path':'str','SHA256':'hash','Bytes':'int'},['Path']),
 'progress':({'Phase':'str','Status':'str','Evidence_Path':'str','Evidence_SHA256':'hash'},['Phase']),
}
COMPARISON_FIELDS=['Analysis_Label','Run_ID','Family','Procedure_ID','Parent_LR_ID','Direction','Source_Domain','Source_Target','External_Target','Configuration','Compensation','Fit_Scope','Repetition','Outer_Fold','Probability_Stream','Metric','Estimand','Eligible_N','Positive_N','External_Prevalence','Nonlinear_Value','LR_Value','Difference','CI_Lower','CI_Upper','Valid_Draws','Interval_Status','Undefined_Reason']
SCHEMAS['comparison']=({k:('int' if k in ['Repetition','Outer_Fold','Eligible_N','Positive_N','Valid_Draws'] else 'optional_float' if k in ['CI_Lower','CI_Upper'] else 'float' if k in ['External_Prevalence','Nonlinear_Value','LR_Value','Difference'] else 'str') for k in COMPARISON_FIELDS if k not in COMMON},['Unit_ID','Probability_Stream','Metric','Estimand'])
SCHEMAS['comparison'][0].update({k:t for pair in ['Prediction','Result','Draw'] for k,t in [(pair+'_Path','str'),(pair+'_SHA256','hash')]})
def validate_rows(role,rows,expected_ids=None):
    need(role in SCHEMAS and rows,'Unknown/empty schema '+role);extra,keys=SCHEMAS[role];schema={**COMMON,**extra};seen=set()
    for row in rows:
        need(set(schema)<=set(row),'Missing required columns '+str(set(schema)-set(row)))
        need(row['Analysis_Label']==LABEL,'Analysis label differs')
        need(not set(row)&{'Attrition','Attrition_Primary','Compensation_Raw_Monthly','Age','Sex_Gender'},'Prohibited predictor/target column in output')
        for k,t in schema.items():
            v=row[k]
            if t=='str':need(isinstance(v,str) and (bool(v) or k=='Undefined_Reason'),'Invalid string '+k)
            elif t=='hash':need(isinstance(v,str) and len(v)==64 and all(c in '0123456789abcdef' for c in v),'Invalid SHA256 '+k)
            elif t=='int':need(type(v) is int,'Invalid integer '+k)
            elif t=='bool':need(type(v) is bool,'Invalid boolean '+k)
            elif t=='optional_float' and v is None:need(bool(row.get('Undefined_Reason')),'Undefined value needs a reason')
            else:need(type(v) in [int,float] and math.isfinite(v),'Invalid finite numeric '+k)
        key=tuple(row[k] for k in keys);need(key not in seen,'Duplicate output key');seen.add(key)
        if role=='predictions':
            need(row['Population'] in ['SOURCE_HELDOUT','EXTERNAL'] and row['Probability_Stream'] in ['RAW','CALIBRATED'],'Population/stream identity')
            need(0<=row['Probability']<=1 and row['Predicted_Class'] in [0,1],'Invalid prediction')
            need(row['Predicted_Class']==int(row['Probability']>=row['Threshold']),'Prediction threshold inconsistency')
            need('Outcome' not in row and 'y' not in row,'Outcome in pre-evaluation predictions')
        if role=='comparison':
            need(row['Eligible_N']>0 and 0<=row['Positive_N']<=row['Eligible_N'],'Comparison denominators')
            need(abs(row['External_Prevalence']-row['Positive_N']/row['Eligible_N'])<=1e-12,'Comparison prevalence')
            need(abs(row['Difference']-(row['Nonlinear_Value']-row['LR_Value']))<=1e-12,'Comparison difference')
        if role=='calibration':need(row['Method']=='sigmoid' and row['Ensemble'] is False and row['Margin_Class']==1,'Calibration schema protocol')
    if expected_ids is not None:
        for stream in ['RAW','CALIBRATED']:
            rr=[r['Row_ID'] for r in rows if r['Probability_Stream']==stream]
            need(rr==list(expected_ids),'Prediction cohort/order mismatch')
    return True

def source_only_fit(estimator,X,y,allowed,forbidden,S4,role,scope_id,eval_set=None):
    need(all(str(i).startswith('SYN_') for i in X.index),'S6 SYNTHETIC FITS ONLY')
    need(X.attrs.get('Data_Role')=='SOURCE','Source-only interface requires SOURCE role')
    labels={str(i):int(v) for i,v in y.items()}
    if eval_set:
        for V,vy in eval_set:
            need(V.attrs.get('Data_Role')=='SOURCE','Candidate validation must be source')
            labels.update({str(i):int(v) for i,v in vy.items()})
    with S4.fitting_scope(allowed,forbidden,labels,role,scope_id,synthetic=True):
        if eval_set is None:return estimator.fit(X,y)
        return estimator.fit(X,y,eval_set=eval_set)

def lock_predictions(path,rows,expected_ids):
    validate_rows('predictions',rows,expected_ids);return atomic(path,jb(rows))
def evaluate_locked_predictions(pin_record,outcomes):
    p=Path(pin_record['Path']);need(pin(p)['SHA256']==pin_record['SHA256'],'Prediction lock changed')
    rows=json.loads(p.read_bytes());need(set(outcomes)=={r['Row_ID'] for r in rows},'Evaluation outcome alignment')
    need(set(outcomes.values())<= {0,1},'Evaluation orientation')
    return [{**r,'Outcome':outcomes[r['Row_ID']]} for r in rows]

class AtomicCheckpoint:
    def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
    def commit(self,unit,identity,blobs,required):
        import shutil
        need(set(required)<=set(blobs),'Incomplete checkpoint payload')
        need(all(PureSafe(n) for n in blobs),'Unsafe checkpoint member')
        need(PureSafe(unit) and '/' not in unit,'Unsafe checkpoint unit');final=self.root/unit;need(not final.exists(),'Successful checkpoint already exists')
        tmp=self.root/('.pending_'+unit+'_'+uuid.uuid4().hex);tmp.mkdir()
        records={}
        for n,b in blobs.items():records[n]=atomic(tmp/n,b)
        # Store relative names, never temporary absolute paths in the commit.
        commit={'Analysis_Label':LABEL,'Status':'COMMITTED','Identity':identity,'Identity_SHA256':digest(identity),'Required':list(required),
                'Members':{n:{'SHA256':r['SHA256'],'Bytes':r['Bytes']} for n,r in records.items()}}
        atomic(tmp/'COMMIT.json',jb(commit));os.replace(tmp,final)
        return self.resume(unit,identity,required)
    def resume(self,unit,identity,required):
        need(PureSafe(unit) and '/' not in unit,'Unsafe checkpoint unit');p=self.root/unit;need((p/'COMMIT.json').is_file(),'Incomplete/uncommitted checkpoint')
        c=json.loads((p/'COMMIT.json').read_bytes());need(c['Status']=='COMMITTED' and c['Identity_SHA256']==digest(identity) and c['Identity']==identity,'Checkpoint identity mismatch')
        need(set(required)<=set(c['Members']) and set(required)<=set(c['Required']),'Checkpoint missing required dependency')
        for n,v in c['Members'].items():
            need(PureSafe(n),'Unsafe checkpoint member');need(pin(p/n)['SHA256']==v['SHA256'],'Corrupted checkpoint member '+n)
        return {'Path':str(p),'Commit':pin(p/'COMMIT.json'),'Status':'RESUMED_VERIFIED'}
    def failed(self,unit,reason):return atomic(self.root/('FAILED_'+unit+'_'+uuid.uuid4().hex+'.json'),jb({'Status':'FAILED','Reason':reason}))
def PureSafe(name):
    from pathlib import PurePosixPath
    p=PurePosixPath(name);return not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name and name!='COMMIT.json'

def select_source_candidate(catalog,fold_scores,population='SOURCE_INNER'):
    """Materializes the frozen source-only four-fold AP/tie rule; no model fitting."""
    need(population=='SOURCE_INNER','External/heldout outcomes cannot select candidates')
    need(catalog and len({r['Candidate_ID'] for r in catalog})==len(catalog),'Candidate identity collision')
    ids={r['Candidate_ID'] for r in catalog};need({r['Candidate_ID'] for r in fold_scores}==ids,'Missing/unknown candidate fold evidence')
    eligible=[];audit=[]
    for row in catalog:
        rr=[r for r in fold_scores if r['Candidate_ID']==row['Candidate_ID']]
        need(len(rr)==4 and sorted(r['Inner_Fold'] for r in rr)==list(range(4)),'Exactly four intended inner folds required')
        need(all(r['Population']=='SOURCE_INNER' and r['Probability_Stream']=='UNCALIBRATED' for r in rr),'Candidate selection requires source-only uncalibrated inner AP')
        valid=all(r['Status']=='VALID' for r in rr)
        if not valid:
            need(all(r['Status'] in ['VALID','INELIGIBLE'] and (r['Status']=='VALID' or bool(r.get('Reason'))) for r in rr),'Operational failure is not a valid candidate exclusion')
            audit.append({'Candidate_ID':row['Candidate_ID'],'Eligible':False,'Reason':'Explicit ineligible fold evidence'});continue
        ap=[r['AP'] for r in rr];need(all(type(v) in [int,float] and math.isfinite(v) and 0<=v<=1 for v in ap),'Invalid candidate AP')
        mean=sum(ap)/4.;params=json.loads(row['Parameters_JSON']);family=row['Family']
        tie=(0 if row['Weighting']=='None' else 1,params['depth' if family=='CB' else 'max_depth'],params.get('num_leaves',0),params['iterations' if family=='CB' else 'n_estimators'],params['learning_rate'],-params['l2_leaf_reg' if family=='CB' else 'reg_lambda'],int(row['Base_Candidate_Ordinal']),row['Candidate_ID'])
        eligible.append((mean,tie,row['Candidate_ID']));audit.append({'Candidate_ID':row['Candidate_ID'],'Eligible':True,'Mean_Inner_AP':mean})
    need(eligible,'No eligible candidate; no fallback or search expansion');peak=max(x[0] for x in eligible);chosen=min((x for x in eligible if peak-x[0]<=1e-12),key=lambda x:x[1])
    return {'Candidate_ID':chosen[2],'Mean_Inner_AP':chosen[0],'Population':'SOURCE_INNER','Probability_Stream':'UNCALIBRATED','Audit':audit}
