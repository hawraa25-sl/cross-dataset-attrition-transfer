"""Versioned saved-prediction uncertainty supplement. No estimator training imports."""
from pathlib import Path
from datetime import datetime,timezone
import csv,io,json,hashlib,os,uuid,platform,html,sys,contextlib
import numpy as np
import pandas as pd
EPS=1e-6
RESAMPLES=2000
SEED=9000
VERSION='P12_CONDITIONAL_INTERVALS_V1_20261031'
RESULTS={'12.2':'Step4_Elastic_Net_Sensitivity_Results.csv','12.3':'Step4_Robustness_Results.csv','12.6':'Step4_Feature_Block_Ablation_Results.csv','12.7':'Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv'}
def require(ok,message):
    if not ok:raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def jb(value):return (json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode('utf8')
def cb(frame):return frame.to_csv(index=False,lineterminator='\n',float_format='%.17g',na_rep='').encode('utf-8-sig')
def new(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        require(path.read_bytes()==data,'Existing supplement file differs; preserved: '+str(path));return
    temp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        # Exclusive creation; a simultaneous writer cannot replace an existing result.
        with path.open('xb') as f:f.write(temp.read_bytes());f.flush();os.fsync(f.fileno())
    finally:
        if temp.exists():temp.unlink()
def read_csv(path):
    return pd.read_csv(path,keep_default_na=False,float_precision='round_trip',dtype={'Row_ID':str})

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

class Supplement:
    def __init__(self,config,source_path):
        self.config=config;self.source=Path(source_path);self.source_sha=digest(self.source)
        self.sources={};self.ready={};self.data={};self.run=None
        self.location=config.get('Validation_Location','ACTUAL_GOOGLE_DRIVE_FILES')
    def checked(self,path,expected):
        path=Path(path);require(path.is_file(),'Missing exact input: '+str(path))
        require(digest(path)==expected,'SHA256 mismatch: '+str(path)+'; expected '+expected)
        self.sources[str(path)]=expected;return path
    def report(self,entry,evidence_name,names):
        folder=Path(entry['Report']);e_path=self.checked(folder/evidence_name,entry['Evidence_SHA256'])
        e=json.loads(e_path.read_text(encoding='utf-8-sig'));tables={}
        for name in names:
            require(name in e['Output_Files' if 'Output_Files' in e else 'Outputs'],'Output absent from evidence: '+name)
            spec=e.get('Output_Files',e.get('Outputs'))[name]
            tables[name]=read_csv(self.checked(folder/name,spec['SHA256']))
        return e,tables
    def normalize(self,p):
        p=p.copy()
        for c in ['Repetition','Outer_Fold','Observed_Target','Predicted_Class']:
            x=pd.to_numeric(p[c],errors='raise');require(np.isfinite(x).all() and np.equal(x,np.floor(x)).all(),'Noninteger '+c);p[c]=x.astype(int)
        for c in ['Calibrated_Probability','Uncalibrated_Probability','Selected_Threshold']:
            p[c]=pd.to_numeric(p[c],errors='raise');require(np.isfinite(p[c]).all(),'Nonfinite '+c)
        for c in ['Calibrated_Probability','Uncalibrated_Probability']:require(p[c].between(0,1).all(),'Probability outside [0,1]')
        require(set(p.Observed_Target)<=set([0,1]) and set(p.Predicted_Class)<=set([0,1]),'Nonbinary outcomes/classes')
        require(np.array_equal(p.Predicted_Class,(p.Calibrated_Probability>=p.Selected_Threshold).astype(int)),'Saved calibrated classes disagree with frozen cutoffs')
        require(not p.duplicated(['Experiment_ID','Repetition','Row_ID']).any(),'Duplicate held-out employee/repetition')
        return p
    def validate_group(self,g,ref,cohort):
        ids=self.design[cohort]['ids'];n=len(ids)
        require(set(g.Repetition)=={1,2,3} and len(g)==3*n,'Incomplete three-repetition coverage')
        require(g.groupby('Row_ID').Observed_Target.nunique().eq(1).all(),'Employee outcome changed across repetitions')
        for r in [1,2,3]:
            a=g[g.Repetition.eq(r)].set_index('Row_ID').sort_index();b=ref[ref.Repetition.eq(r)].set_index('Row_ID').sort_index()
            require(a.index.tolist()==ids==b.index.tolist(),'Employee IDs/order differ from frozen bootstrap or reference')
            require(set(a.Outer_Fold)=={1,2,3,4,5},'Missing held-out outer fold')
            require(np.array_equal(a.Observed_Target,b.Observed_Target) and np.array_equal(a.Outer_Fold,b.Outer_Fold) and np.array_equal(a.Split_ID,b.Split_ID),'Matched labels/fold assignments differ')
    def point_check(self,g,stored):
        require(not stored.duplicated(['Probability_Stream','Summary_Level','Repetition','Outer_Fold','Metric']).any(),'Duplicate saved metric keys')
        count=0
        for r in [1,2,3]:
            part=g[g.Repetition.eq(r)]
            for fold in [None,1,2,3,4,5]:
                q=part if fold is None else part[part.Outer_Fold.eq(fold)]
                level='REPETITION_POOLED' if fold is None else 'OUTER_SPLIT'
                base=stored[stored.Summary_Level.eq(level)&pd.to_numeric(stored.Repetition,errors='coerce').eq(r)]
                if fold is not None:base=base[pd.to_numeric(base.Outer_Fold,errors='coerce').eq(fold)]
                for stream,col in [('CALIBRATED','Calibrated_Probability'),('UNCALIBRATED','Uncalibrated_Probability')]:
                    vals,_,_=weighted_metrics(q.Observed_Target,q[col],np.ones((1,len(q))),q.Predicted_Class if stream=='CALIBRATED' else None)
                    for metric,v in vals.items():
                        row=base[base.Probability_Stream.eq(stream)&base.Metric.eq(metric)]
                        require(len(row)==1,'Missing saved metric '+stream+'/'+metric+'/'+level)
                        expected=pd.to_numeric(row.Value,errors='coerce').iloc[0]
                        require((np.isnan(v[0]) and row.Status.iloc[0]=='N/A') or (np.isfinite(v[0]) and row.Status.iloc[0]=='OK' and np.isclose(expected,v[0],rtol=1e-7 if metric.startswith('Calibration_') else 1e-10,atol=1e-7 if metric.startswith('Calibration_') else 1e-10)),'Saved metric mismatch '+metric+'/'+level)
                        count+=1
        return count
    def validate(self):
        require(self.config['Version']==VERSION,'Configuration version differs')
        for path,h in self.config['Authority_Pins'].items():self.checked(path,h)
        self.design={}
        for cohort,entry in self.config['Weights'].items():
            path=self.checked(entry['Path'],entry['SHA256'])
            with np.load(path,allow_pickle=False) as a:W=a['Frequencies'].copy();ids=a['Row_ID'].astype(str).tolist();seed=int(a['Seed'][0])
            require(W.shape==(2000,entry['N']) and len(set(ids))==len(ids) and ids==sorted(ids) and seed==9000,'Frozen bootstrap design differs')
            require(np.isfinite(W).all() and (W>=0).all() and np.equal(W,np.floor(W)).all() and (W.sum(1)==len(ids)).all(),'Invalid employee-frequency matrix')
            self.design[cohort]={'ids':ids,'W':W,'Path':str(path),'SHA256':entry['SHA256']}
        pe,pt=self.report(self.config['Primary'],'Step4_Primary_Run_Evidence.json',['Step4_Primary_Experiment_Predictions.csv','Step4_Primary_Outer_Fold_Results.csv'])
        require(pe['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE' and pe['Completed_Outer_Evaluations']==300,'Primary suite not complete')
        self.primary=self.normalize(pt['Step4_Primary_Experiment_Predictions.csv']);self.primary_metrics=pt['Step4_Primary_Outer_Fold_Results.csv'];self.primary_evidence=pe
        primary_checked=set();rows=[]
        for bid,entry in self.config['Branches'].items():
            try:
                print('VALIDATING',bid,'exact saved report',flush=True)
                e,t=self.report(entry,'Step4_Phase12_Branch_Run_Evidence.json',['Step4_Phase12_predictions.csv','Step4_Phase12_Experiment_Status.csv','Step4_Reused_Phase9_References.csv',RESULTS[bid]])
                require(e['Branch_ID']==bid and e['Status']=='COMPLETE_VALIDATED_OUTER_RESULTS' and e['Unique_Validated_Outer_Units']==entry['Expected']==e['Expected_Outer_Units'],'Branch completeness differs')
                status=t['Step4_Phase12_Experiment_Status.csv'];require(len(status)*15==entry['Expected'] and status.Status.eq('COMPLETE').all() and status.Validated_Outer_Units.eq(15).all() and status.Required_Outer_Units.eq(15).all() and status.Validation_Failures.eq(0).all(),'Invalid procedure status counts')
                p=self.normalize(t['Step4_Phase12_predictions.csv']);m=t[RESULTS[bid]];refs=t['Step4_Reused_Phase9_References.csv']
                require(set(p.Experiment_ID)==set(status.Procedure_ID) and len(status.Procedure_ID.unique())==len(status),'Procedure set differs')
                require(not refs.duplicated(['Procedure_ID','Split_ID']).any() and len(refs)==entry['Expected'],'Reference receipt table coverage differs')
                checks=0
                for row in status.itertuples():
                    proc=row.Procedure_ID;ref=row.Reference_Procedure_ID;g=p[p.Experiment_ID.eq(proc)];b=self.primary[self.primary.Experiment_ID.eq(ref)]
                    cohort='IBM' if ref.startswith('IBM_') else 'HR_Primary';self.validate_group(g,b,cohort)
                    require(set(g.Reference_Procedure_ID)=={ref},'Reference ID differs')
                    rr=refs[refs.Procedure_ID.eq(proc)];require(set(rr.Reference_Procedure_ID)=={ref} and set(rr.Split_ID)==set(g.Split_ID),'Matched reference receipt mapping differs')
                    require(rr.Reference_Receipt_SHA256.astype(str).str.fullmatch('[0-9a-f]{64}').all(),'Invalid recorded reference receipt hashes')
                    checks+=self.point_check(g,m[m.Procedure_ID.eq(proc)])
                    if ref not in primary_checked:
                        self.validate_group(b,b,cohort);self.point_check(b,self.primary_metrics[self.primary_metrics.Experiment_ID.eq(ref)]);primary_checked.add(ref)
                self.data[bid]={'pred':p,'metrics':m,'status':status,'evidence':e};self.ready[bid]=True
                rows.append({'Branch':bid,'Readiness':'READY','Outer_Evaluations':entry['Expected'],'Procedures':len(status),'Metric_Values_Reconciled':checks,'Reason':''})
            except Exception as exc:
                self.ready[bid]=False;rows.append({'Branch':bid,'Readiness':'BLOCKED','Reason':str(exc)})
        self.validation=pd.DataFrame(rows);print(self.validation.to_string(index=False),flush=True)
        return self.validation
    def verify_sources(self):
        for p,h in self.sources.items():require(digest(p)==h,'Source changed since validation: '+p)
    def start(self):
        if self.run is not None:return
        self.verify_sources();identity={'Version':VERSION,'Source_SHA256':self.source_sha,'Sources':self.sources,'Researcher':self.config['Researcher'],'Resamples':2000,'Seed':9000,'Validation_Location':self.location,'Predictive_Training':False,'Estimand':'Mean of three repetition-pooled saved-prediction metrics; not mean outer folds','Interval_Method':'2.5th and 97.5th percentile, linear quantiles; employee-frequency matrices reused exactly','Primary_Selection_Changed':False,'Historical_Source_Lineage':{k:v['evidence'].get('Source_Hashes',{}) for k,v in self.data.items()}}
        existing=self.config.get('EXISTING_SUPPLEMENT')
        if existing:
            self.run=Path(existing);require((self.run/'Identity.json').is_file(),'Explicit existing supplement missing identity')
            require(json.loads((self.run/'Identity.json').read_text(encoding='utf8'))==identity,'Existing supplement identity differs; do not mix runs')
        else:
            self.run=Path(self.config['OUTPUT_ROOT'])/('P12_UNCERTAINTY_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);self.run.mkdir(parents=True,exist_ok=False)
            new(self.run/'Identity.json',jb(identity));new(self.run/'Step4_Phase12_Uncertainty_Executed_Source.py',self.source.read_bytes());new(self.run/'Validation.csv',cb(self.validation))
        print('EXACT SUPPLEMENT FOLDER:',self.run,flush=True)
    def compute(self,g,proc,cohort):
        self.start();key=hashlib.sha256(proc.encode()).hexdigest()[:24];folder=self.run/'Checkpoints'/key;receipt=folder/'Complete.json';datafile=folder/'Samples.npz'
        if receipt.exists():
            e=json.loads(receipt.read_text());require(e['Procedure_ID']==proc and e['Source_SHA256']==self.source_sha and digest(datafile)==e['Samples_SHA256'],'Checkpoint hash/identity differs')
            print('REUSED',proc,flush=True)
            with np.load(datafile,allow_pickle=False) as a:return {k:a[k].copy() for k in a.files}
        ids=self.design[cohort]['ids'];W=self.design[cohort]['W'];repvalues=[];points=[];invalid=[]
        for r in [1,2,3]:
            part=g[g.Repetition.eq(r)].set_index('Row_ID').loc[ids];y=part.Observed_Target.to_numpy(int);vrep={};vpoint={}
            for stream,col in [('UNCALIBRATED','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
                p=part[col].to_numpy(float);c=part.Predicted_Class.to_numpy(int) if stream=='CALIBRATED' else None;chunks=[]
                for start in range(0,2000,50):
                    w=W[start:start+50];v,valid,_=weighted_metrics(y,p,w,c,diagnostics=False);sl,ic,reasons=bootstrap_diagnostics(y,p,w)
                    v['Calibration_Slope']=sl;v['Calibration_Intercept']=ic
                    for a in v.values():a[~valid]=np.nan
                    for j in range(len(w)):
                        reason='single observed outcome class' if not valid[j] else str(reasons[j])
                        if reason!='OK':invalid.append({'Procedure_ID':proc,'Repetition':r,'Stream':stream,'Replicate':start+j+1,'Scope':'ALL' if not valid[j] else 'Calibration_Slope;Calibration_Intercept','Reason':reason})
                    chunks.append(v)
                for metric in chunks[0]:vrep[stream+'|'+metric]=np.concatenate([v[metric] for v in chunks])
                pv,_,_=weighted_metrics(y,p,np.ones((1,len(y))),c)
                vpoint.update({stream+'|'+metric:values[0] for metric,values in pv.items()})
                print('BOOTSTRAP',proc,'repetition',r,stream,'2000 samples complete; no predictive fitting',flush=True)
            repvalues.append(vrep);points.append(vpoint)
        keys=sorted(repvalues[0]);values=[];available=[];point=[];point_available=[]
        for k in keys:
            a=np.stack([v[k] for v in repvalues]);n=np.isfinite(a).sum(0);values.append(np.divide(np.nansum(a,axis=0),n,out=np.full(2000,np.nan),where=n>0));available.append(n)
            ap=np.array([v[k] for v in points]);npoint=int(np.isfinite(ap).sum());point.append(float(np.nansum(ap)/npoint) if npoint else np.nan);point_available.append(npoint)
        result={'Keys':np.array(keys),'Values':np.array(values),'Available':np.array(available),'Point':np.array(point),'Point_Available':np.array(point_available)}
        buffer=io.BytesIO();np.savez_compressed(buffer,**result);new(datafile,buffer.getvalue());new(folder/'Invalid_Records.csv',cb(pd.DataFrame(invalid,columns=['Procedure_ID','Repetition','Stream','Replicate','Scope','Reason'])))
        new(receipt,jb({'Procedure_ID':proc,'Cohort':cohort,'Samples_SHA256':digest(datafile),'Source_SHA256':self.source_sha,'Resamples':2000}));return result
    def interval_rows(self,bid,proc,ref,a,b):
        require(np.array_equal(a['Keys'],b['Keys']),'Matched metric keys differ');out=[]
        for i,k in enumerate(a['Keys']):
            stream,metric=k.split('|')
            for kind,vals,counts,point,pn in [('SENSITIVITY',a['Values'][i],a['Available'][i],a['Point'][i],a['Point_Available'][i]),('REFERENCE',b['Values'][i],b['Available'][i],b['Point'][i],b['Point_Available'][i]),('PAIRED_DIFFERENCE',a['Values'][i]-b['Values'][i],np.minimum(a['Available'][i],b['Available'][i]),a['Point'][i]-b['Point'][i],min(a['Point_Available'][i],b['Point_Available'][i]))]:
                # Partial diagnostic repetition sets cannot be treated as matched pairs.
                valid=np.isfinite(vals)
                if kind=='PAIRED_DIFFERENCE':valid &= counts==3
                n=int(valid.sum());lo,hi=np.quantile(vals[valid],[.025,.975],method='linear') if n>=2 else (np.nan,np.nan)
                okay=n==2000 and (counts==3).all() and pn==3
                out.append({'Branch_ID':bid,'Procedure_ID':proc,'Reference_Procedure_ID':ref,'Probability_Stream':stream,'Metric':metric,'Estimate_Type':kind,'Point_Estimate':point if pn==3 or kind!='PAIRED_DIFFERENCE' else np.nan,'Point_Available_Repetitions':int(pn),'Conditional_95_Lower':lo,'Conditional_95_Upper':hi,'Valid_Resamples':n,'Invalid_Resamples':2000-n,'Resamples_With_All_Three_Repetitions':int((counts==3).sum()),'CI_Status':'OK' if okay else 'PENDING_SUPPORT_REVIEW' if n>=2 else 'NOT_ESTIMABLE','Estimand':'Mean of three repetition-pooled scores; not mean of 15 folds','Direction':'Sensitivity minus matched Phase9 reference' if kind=='PAIRED_DIFFERENCE' else kind,'Limitation':'Conditional on saved predictions; no model-selection/retraining uncertainty, equivalence test or automatic winner replacement'})
        return out
    def run_branch(self,bid,release_stale_lock=False):
        require(self.ready.get(bid,False),'Branch not validated READY: '+bid);self.start();self.verify_sources()
        folder=self.run/'Branches'/bid.replace('.','_');folder.mkdir(parents=True,exist_ok=True);lock=folder/'.Active_Lock'
        if lock.exists():
            require(release_stale_lock,'Supplement lock exists. Confirm no other supplement session is running before explicit release_stale_lock=True.');lock.rmdir()
        lock.mkdir()
        try:
            rows=[];d=self.data[bid]
            for row in d['status'].itertuples():
                proc=row.Procedure_ID;ref=row.Reference_Procedure_ID;cohort='IBM' if ref.startswith('IBM_') else 'HR_Primary'
                a=self.compute(d['pred'][d['pred'].Experiment_ID.eq(proc)],proc,cohort)
                b=self.compute(self.primary[self.primary.Experiment_ID.eq(ref)],ref,cohort)
                rows.extend(self.interval_rows(bid,proc,ref,a,b))
            table=pd.DataFrame(rows);new(folder/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv',cb(table))
            new(folder/'Complete.json',jb({'Branch_ID':bid,'Procedures':len(d['status']),'Rows':len(table),'Intervals_SHA256':digest(folder/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv'),'Source_SHA256':self.source_sha,'Status':'COMPLETE_VALID_SUPPORT' if table.CI_Status.eq('OK').all() else 'COMPLETE_WITH_SUPPORT_REVIEW','Predictive_Training':False}))
            print('SAVED',bid,'intervals and contrasts:',folder,flush=True);return table
        finally:lock.rmdir()
    def verify_and_report(self):
        self.start();self.verify_sources();parts=[];completion=[]
        for bid in RESULTS:
            folder=self.run/'Branches'/bid.replace('.','_');receipt=folder/'Complete.json'
            if not receipt.exists():completion.append({'Branch':bid,'Status':'NOT_CALCULATED'});continue
            e=json.loads(receipt.read_text());require(e['Source_SHA256']==self.source_sha and digest(folder/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv')==e['Intervals_SHA256'],'Supplement report fingerprint differs')
            t=read_csv(folder/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv');rows=[]
            for row in self.data[bid]['status'].itertuples():
                ref=row.Reference_Procedure_ID;cohort='IBM' if ref.startswith('IBM_') else 'HR_Primary';a=self.compute(self.data[bid]['pred'][self.data[bid]['pred'].Experiment_ID.eq(row.Procedure_ID)],row.Procedure_ID,cohort);b=self.compute(self.primary[self.primary.Experiment_ID.eq(ref)],ref,cohort);rows.extend(self.interval_rows(bid,row.Procedure_ID,ref,a,b))
            require(cb(pd.DataFrame(rows))==(folder/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv').read_bytes(),'Percentile reconstruction differs')
            parts.append(t);completion.append({'Branch':bid,'Status':e['Status'],'Procedures':e['Procedures']})
        require(parts,'No branch intervals calculated yet');allrows=pd.concat(parts,ignore_index=True)
        # Each finalization is a new immutable report; past supplements remain untouched.
        out=self.run/'Reports'/('REPORT_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6]);out.mkdir(parents=True,exist_ok=False)
        new(out/'Step4_Phase12_Conditional_Intervals_and_Contrasts.csv',cb(allrows));new(out/'Completion_Status.csv',cb(pd.DataFrame(completion)))
        show=allrows[allrows.Probability_Stream.eq('CALIBRATED')&allrows.Metric.isin(['Average_Precision','MCC','Brier_Score'])]
        copy='These are conditional 95% employee-bootstrap percentile intervals for the mean of three repetition-pooled scores. They are not intervals for the mean of 15 folds shown in the earlier report. Paired differences use the same employee samples and require all three matched repetitions. PENDING_SUPPORT_REVIEW and NOT_ESTIMABLE remain explicit; no adequacy cutoff has been invented. No classifier, calibrator or threshold was refitted. Primary models and original files remain unchanged. Diagnostic regressions are evaluation-only. These intervals do not include model-selection or retraining uncertainty and do not establish equivalence or automatically select winners.'
        h='<!doctype html><meta charset="utf-8"><title>Phase 12 uncertainty supplement</title><style>body{font:16px/1.6 system-ui;max-width:1200px;margin:40px auto;padding:20px;color:#183042}table{border-collapse:collapse;font-size:13px}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}.scroll{overflow:auto}h1{line-height:1.2}</style><h1>Phase 12: conditional uncertainty supplement</h1><p>'+html.escape(copy)+'</p><p>Validation location: '+html.escape(self.location)+'</p><h2>Branch completion</h2>'+pd.DataFrame(completion).to_html(index=False,escape=True)+'<h2>Calibrated AP, MCC and Brier results</h2><p>SENSITIVITY and REFERENCE show their own pooled point estimates. PAIRED_DIFFERENCE is sensitivity minus reference. Positive favors sensitivity for AP/MCC; negative favors sensitivity for Brier. All metrics and streams are in the accompanying CSV.</p><div class="scroll">'+show.to_html(index=False,escape=True,float_format=lambda v:format(v,'.5g'))+'</div>'
        new(out/'Explanatory_Report_With_Conditional_Intervals.html',h.encode('utf8'))
        outputs={p.name:digest(p) for p in out.iterdir() if p.is_file()}
        new(out/'Supplement_Evidence.json',jb({'Version':VERSION,'Source_SHA256':self.source_sha,'Validation_Location':self.location,'Python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'Branch_Completion':completion,'Outputs':outputs,'Sources':self.sources,'Training_Performed':False,'Calibrators_Refitted':False,'Thresholds_Reselected':False,'Methods':copy,'Original_Report_Overwritten':False}))
        print('REPORT FOLDER:',out,flush=True);print(pd.DataFrame(completion).to_string(index=False),flush=True);return out
