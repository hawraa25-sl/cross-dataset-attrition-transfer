import numpy as np
import pandas as pd
import json
EPS=1e-6
ATOL=1e-10
RTOL=1e-8
FAMILIES={'LR': 'LR', 'RF': 'RF', 'XGBoost': 'XGBoost', 'LightGBM': 'LightGBM', 'CatBoost': 'CatBoost'}
def require(ok,message):
    if not ok: raise RuntimeError(message)

def inner_tie_key(family,p,cid):
    if family=='LR':return (p['C'],cid)
    if family=='RF':return (p['max_depth'],-p['min_samples_leaf'],['sqrt',.5,1.].index(p['max_features']),cid)
    if family=='XGBoost':return (p['max_depth'],-p['min_child_weight'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    if family=='LightGBM':return (p['max_depth'],p['num_leaves'],-p['min_child_samples'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    return (p['depth'],-p['l2_leaf_reg'],p['iterations'],p['learning_rate'],cid)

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

def candidate_and_threshold_evidence(self):
        inner=self.tables['Inner_Candidate_Scores'];selected=self.tables['Selected_Candidates'];oof=self.tables['Calibration_Evidence'];curves=self.tables['Threshold_Register']
        require(len(selected)==self.expected_selected_count and not selected.duplicated(['Experiment_ID','Split_ID']).any(),'Selected candidate record count/key conflict.')
        require(inner.Status.eq('PASS').all() and not inner.duplicated(['Experiment_ID','Split_ID','Candidate_ID','Inner_Fold']).any(),'Incomplete or failed intended inner search.')
        means=inner.groupby(['Experiment_ID','Split_ID','Candidate_ID']).agg(N=('Inner_AP','size'),Mean=('Inner_AP','mean'));require(means.N.eq(4).all(),'Candidate missing four-fold scores.')
        for row in selected.itertuples():
            a=means.loc[(row.Experiment_ID,row.Split_ID,row.Candidate_ID),'Mean'];best=means.loc[(row.Experiment_ID,row.Split_ID),'Mean'].max()
            require(abs(a-row.Mean_Inner_AP)<=1e-12 and best-a<=1e-12+1e-15,'Selected inner AP mismatch.')
            choices=inner[(inner.Experiment_ID==row.Experiment_ID)&(inner.Split_ID==row.Split_ID)].groupby('Candidate_ID').agg(Score=('Inner_AP','mean'),Params=('Parameters_JSON','first'))
            tied=choices[(choices.Score-best).abs()<=1e-12];family=next(k for k in FAMILIES if row.Experiment_ID.endswith('_'+k+'_PRIMARY'))
            winner=min(tied.index,key=lambda cid:inner_tie_key(family,json.loads(tied.loc[cid,'Params']),cid))
            require(winner==row.Candidate_ID,'Prespecified inner simplicity tie rule mismatch.')
            pred=self.groups[row.Experiment_ID];g=pred[pred.Split_ID.eq(row.Split_ID)]
            require(g.Candidate_ID.eq(row.Candidate_ID).all() and g.Selected_Threshold.eq(row.Selected_Threshold).all(),'Prediction candidate or threshold binding differs.')
            training=oof[(oof.Experiment_ID==row.Experiment_ID)&(oof.Split_ID==row.Split_ID)]
            require(training.Row_ID.is_unique and set(training.Row_ID).isdisjoint(g.Row_ID),'Training OOF/outer-test overlap.')
            cohort='IBM' if row.Experiment_ID.startswith('IBM_') else 'HR_Primary';total=self.groups[row.Experiment_ID]
            allids=set(total.Row_ID);require(set(training.Row_ID)==allids-set(g.Row_ID),'Training OOF coverage differs.')
            target=total.drop_duplicates('Row_ID').set_index('Row_ID').Observed_Target
            require(np.array_equal(target.loc[training.Row_ID].to_numpy(),training.Observed_Target.to_numpy(int)),'Training OOF target orientation mismatch.')
            y=training.Observed_Target.to_numpy(int);prob=training.Calibrated_OOF_Probability.to_numpy(float)
            cc=curves[(curves.Experiment_ID==row.Experiment_ID)&(curves.Split_ID==row.Split_ID)];cut=cc.Cutoff.to_numpy(float)
            require(np.array_equal(cut,np.unique(np.r_[prob,0.,1.,np.nextafter(1.,np.inf)])),'Threshold grid differs.')
            order=np.argsort(prob);yy=y[order];prefix=np.r_[0,np.cumsum(yy)];where=np.searchsorted(prob[order],cut,side='left')
            fn=prefix[where];tn=where-fn;tp=y.sum()-fn;fp=len(y)-where-tp;den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn));values=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(cut)),where=den!=0)
            require(np.allclose(values,cc.MCC,atol=ATOL,rtol=RTOL),'Training threshold MCC mismatch.')
            require(row.Selected_Threshold==cut[values>=values.max()-1e-12].max(),'Higher-cutoff MCC tie rule mismatch.')
        return 'All 300 candidate choices and saved training-side calibrated MCC cutoffs agree with inner/OOF evidence; outer predictions use the saved settings without retuning.'
