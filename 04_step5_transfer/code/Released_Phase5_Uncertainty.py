"""Frozen-v5 conditional employee bootstrap. No training or real-result execution.

Metric callbacks evaluate locked predictions/cutoffs; this module only resamples,
aligns and aggregates. Fit/refit IDs are retained together for each employee.
"""
import json,hashlib
import numpy as np

SEED=542;DRAWS=2000;MIN_VALID=1900

def need(ok,why):
    if not ok:raise ValueError(why)

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def frames_checked(frames):
    need(frames and set(frames)<=set(['IBM','HR']),'Frames must use the fixed IBM/HR domains')
    result={}
    for d,ids in frames.items():
        ids=list(ids);need(ids and len(ids)==len(set(ids)) and all(isinstance(i,str) and i.strip() for i in ids),'Unique nonblank employee frame required')
        result[d]=tuple(sorted(ids))
    need(len(set(i for v in result.values() for i in v))==sum(map(len,result.values())),'Domains have overlapping employee IDs')
    return result

def draw_plan(frames):
    """Fixed domain child streams of root seed542. Additional branches never redraw.

    The RNG implementation choice (PCG64, SeedSequence.spawn) is recorded; v5
    did not specify a bit generator. IBM always child0, HR child1, also when a
    single external frame is requested. Domains are independent; cohort frames
    are canonical ordered IDs and must be shared across paired procedures.
    """
    frames=frames_checked(frames);children=np.random.SeedSequence(SEED).spawn(2);indices={}
    for d in sorted(frames):
        rng=np.random.Generator(np.random.PCG64(children[0 if d=='IBM' else 1]));n=len(frames[d])
        indices[d]=rng.integers(0,n,size=(DRAWS,n),endpoint=False)
    return {'Frames':frames,'Indices':indices,'Seed':SEED,'Draws':DRAWS,'Minimum_Valid':MIN_VALID,
        'RNG':'PCG64; SeedSequence(542).spawn(2), IBM child0 / HR child1; no alternative-seed offset',
        'Sampling':'Ordinary employee resampling at original eligible N, with replacement; no stratification/redraw'}

def valid_estimate(value,components=None,reason=''):
    if value is None or not np.isfinite(value):return {'Value':None,'Components':components,'Reason':reason or 'Undefined statistic'}
    return {'Value':float(value),'Components':components,'Reason':''}

class SavedPanel:
    """Rows: refit -> employee -> (target, locked probability, locked cutoff).

    One row per employee/refit, never one independently sampled row per fit.
    For source-heldout panels, records are subsets of the full source frame.
    For external panels, every fixed fit must cover the full eligible frame.
    """
    def __init__(self,domain,frame_ids,refits,rows,evaluation,target_key):
        self.domain=domain;self.frame=frames_checked({domain:frame_ids})[domain];self.refits=tuple(refits);self.rows=rows
        self.evaluation=evaluation;self.target_key=target_key
        need(evaluation in ['external','source_heldout'],'Invalid evaluation scope')
        need(self.refits and len(set(self.refits))==len(self.refits) and set(rows)==set(self.refits),'Fixed refit identity mismatch')
        labels={}
        for fit in self.refits:
            need(rows[fit] and set(rows[fit])<=set(self.frame),'Rows outside employee frame')
            if evaluation=='external':need(set(rows[fit])==set(self.frame),'Missing external employee predictions')
            cutoff=set()
            for employee,record in rows[fit].items():
                need(len(record)==3,'Prediction record must be y, probability, source cutoff')
                y,p,t=record;need(y in [0,1] and np.isfinite(p) and 0<=p<=1 and np.isfinite(t),'Invalid locked prediction/threshold')
                need(employee not in labels or labels[employee]==y,'Employee labels differ across saved refits')
                labels[employee]=y;cutoff.add(t)
            need(len(cutoff)==1,'One transferred source cutoff per fit; group/external cutoffs prohibited')
        self.labels=labels

    def metric(self,fit,drawn_ids,metric):
        ids=[i for i in drawn_ids if i in self.rows[fit]]
        if not ids:return None,'No drawn eligible heldout rows'
        data=np.array([self.rows[fit][i] for i in ids],float)
        try:
            result=metric(data[:,0].astype(int),data[:,1],data[:,1]>=data[:,2])
            if result is None or not np.isfinite(result):return None,'Metric-specific undefined result'
            return float(result),''
        except (ValueError,ZeroDivisionError,FloatingPointError) as exc:return None,str(exc)

def matched(a,b):
    need(a.domain==b.domain and a.frame==b.frame and a.refits==b.refits and a.target_key==b.target_key,'Paired frames/targets/refits differ')
    need(a.evaluation==b.evaluation and a.labels==b.labels,'Paired labels/evaluation differ')
    for fit in a.refits:need(set(a.rows[fit])==set(b.rows[fit]),'Paired per-refit employee sets differ')

def panel_mean(panel,draw_ids,metric):
    need(len(panel.refits) in [1,15],'Only fixed single-fit headline or exactly15 refits')
    parts=[];reasons=[]
    for fit in panel.refits:
        value,reason=panel.metric(fit,draw_ids[panel.domain],metric);parts.append(value)
        if reason:reasons.append(fit+': '+reason)
    if reasons:return valid_estimate(None,parts,'; '.join(reasons))
    return valid_estimate(np.mean(parts),parts)

def paired_difference(alternative,reference,draw_ids,metric):
    matched(alternative,reference);a=panel_mean(alternative,draw_ids,metric);b=panel_mean(reference,draw_ids,metric)
    if a['Value'] is None or b['Value'] is None:return valid_estimate(None,{'Alternative':a,'Reference':b},a['Reason']+'; '+b['Reason'])
    return valid_estimate(a['Value']-b['Value'],{'Alternative':a['Components'],'Reference':b['Components']})

def degradation(external,source_heldout,draw_ids,metric):
    need(external.evaluation=='external' and source_heldout.evaluation=='source_heldout','Matched external/heldout panels required')
    need(external.domain!=source_heldout.domain and external.refits==source_heldout.refits and len(external.refits)==15,'Exactly15 matched source refits and independent domain frames required')
    components=[];reasons=[]
    for fit in external.refits:
        e,er=external.metric(fit,draw_ids[external.domain],metric);s,sr=source_heldout.metric(fit,draw_ids[source_heldout.domain],metric)
        components.append(None if e is None or s is None else e-s)
        if er or sr:reasons.append(fit+': external='+er+'; source='+sr)
    if reasons:return valid_estimate(None,components,'; '.join(reasons))
    return valid_estimate(np.mean(components),components)

def interval(values,point):
    need(len(values)==DRAWS,'Exactly2000 planned draws required; no redraw/top-up')
    valid=np.array([v for v in values if v is not None and np.isfinite(v)],float)
    limits=np.quantile(valid,[.025,.975],method='linear').tolist() if len(valid)>=MIN_VALID else [None,None]
    return {'Point_Estimate':point,'Planned_Draws':DRAWS,'Valid_Draws':len(valid),'Invalid_Draws':DRAWS-len(valid),
        'Lower_95':limits[0],'Upper_95':limits[1],'Interval_Status':'REPORTED' if len(valid)>=MIN_VALID else 'N/A_INSUFFICIENT_VALID_DRAWS',
        'Uncertainty_Scope':'Conditional on saved source models; excludes source retraining uncertainty','Quantile_Method':'linear'}

def bootstrap(plan,estimators):
    """Named callbacks receive one shared domain->drawn employee-ID multiset.

    Returns all 2000 values, component details, validity reasons and fixed-frame
    point estimates. Different estimands can have different valid draw masks.
    """
    need(plan['Seed']==SEED and plan['Draws']==DRAWS and plan['Minimum_Valid']==MIN_VALID,'Frozen bootstrap settings changed')
    frames=frames_checked(plan['Frames']);rows={name:[] for name in estimators};points={}
    need(set(plan['Indices'])==set(frames),'Draw-index frames differ')
    for domain,ids in frames.items():
        ix=np.asarray(plan['Indices'][domain]);need(ix.shape==(DRAWS,len(ids)) and np.issubdtype(ix.dtype,np.integer) and np.all((ix>=0)&(ix<len(ids))),'Invalid saved draw-index shape/range')
    for name,callback in estimators.items():points[name]=callback(frames)
    for b in range(DRAWS):
        drawn={d:tuple(frames[d][j] for j in plan['Indices'][d][b]) for d in frames}
        for name,callback in estimators.items():
            result=callback(drawn);need(set(result)>=set(['Value','Reason','Components']),'Estimator result contract invalid')
            rows[name].append({'Draw':b,'Value':result['Value'],'Valid':result['Value'] is not None and bool(np.isfinite(result['Value'])),
                'Reason':result['Reason'],'Components':result['Components']})
    summaries={name:interval([r['Value'] for r in records],points[name]['Value']) for name,records in rows.items()}
    return {'Summaries':summaries,'Draw_Records':rows,'Point_Components':points,'Seed':SEED,'RNG':plan['RNG'],'No_Redraw':True}

def refit_variation(values):
    need(len(values)==15 and np.isfinite(values).all(),'Exactly15 defined observed refit metrics required')
    return {'N_Overlapping_Refits':15,'Mean':float(np.mean(values)),'SD':float(np.std(values,ddof=1)),
        'Minimum':float(np.min(values)),'Maximum':float(np.max(values)),'Interpretation':'Descriptive source-refit variation; correlated overlapping training sets',
        'Is_Confidence_Interval':False,'Independent_Model_Standard_Error':None}
