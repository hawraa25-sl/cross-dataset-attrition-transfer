"""Frozen-v5 metric rules, source threshold selection and independent readback."""
import numpy as np
from sklearn.metrics import average_precision_score,roc_auc_score,matthews_corrcoef,precision_score,f1_score,log_loss
from scipy.special import expit
from scipy.stats import rankdata

def need(ok,why):
    if not ok:raise ValueError(why)

def choose_threshold(y,p):
    y=np.asarray(y,int);p=np.asarray(p,float);need(set(y)=={0,1} and np.isfinite(p).all(),'Invalid source threshold data')
    candidates=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)])
    values=np.array([matthews_corrcoef(y,p>=t) for t in candidates]);best=values.max()
    chosen=float(max(t for t,v in zip(candidates,values) if abs(v-best)<=1e-12))
    return chosen,[{'Threshold':float(t),'MCC':float(v),'All_Negative_Sentinel':bool(t>1),'Selected':bool(t==chosen)} for t,v in zip(candidates,values)]

def diagnostic(y,p):
    y=np.asarray(y,float);z=np.log(np.clip(p,1e-6,1-1e-6)/(1-np.clip(p,1e-6,1-1e-6)))
    if len(set(y))<2 or np.ptp(z)<=1e-12:return {'Intercept':None,'Slope':None,'Reason':'Single class or constant scores'}
    if min(z[y==1])>=max(z[y==0]) or max(z[y==1])<=min(z[y==0]):return {'Intercept':None,'Slope':None,'Reason':'Separation'}
    X=np.c_[np.ones(len(z)),z];coef=np.array([np.log(y.mean()/(1-y.mean())),0.])
    for it in range(100):
        eta=X@coef;mu=expit(eta);H=X.T@((mu*(1-mu))[:,None]*X)
        if not np.isfinite(H).all() or np.linalg.cond(H)>1e12:return {'Intercept':None,'Slope':None,'Reason':'Singular/ill-conditioned diagnostic'}
        try:step=np.linalg.solve(H,X.T@(y-mu))
        except np.linalg.LinAlgError:return {'Intercept':None,'Slope':None,'Reason':'Singular diagnostic'}
        ll=float(np.sum(y*eta-np.logaddexp(0,eta)));factor=1.
        while factor>1e-10:
            proposal=coef+factor*step;neweta=X@proposal;newll=float(np.sum(y*neweta-np.logaddexp(0,neweta)))
            if newll>=ll-1e-12:break
            factor/=2
        if factor<=1e-10:return {'Intercept':None,'Slope':None,'Reason':'Diagnostic line-search failed'}
        coef=proposal
        if not np.isfinite(coef).all() or np.max(abs(coef))>100:return {'Intercept':None,'Slope':None,'Reason':'Separation or divergent diagnostic'}
        if np.max(abs(factor*step))<=1e-10:return {'Intercept':float(coef[0]),'Slope':float(coef[1]),'Reason':'','Iterations':it+1,'Diagnostic_Only_No_Model_Update':True}
    return {'Intercept':None,'Slope':None,'Reason':'No diagnostic convergence within100 iterations'}

def reliability(y,p):
    y=np.asarray(y,int);p=np.asarray(p,float);edges=np.unique(np.quantile(p,np.linspace(0,1,6),method='linear'))
    bins=np.searchsorted(edges[1:-1],p,side='left');rows=[]
    for b in np.unique(bins):
        mask=bins==b;rows.append({'Bin':int(b),'N':int(mask.sum()),'Mean_Probability':float(p[mask].mean()),'Event_Rate':float(y[mask].mean()),'Minimum':float(p[mask].min()),'Maximum':float(p[mask].max())})
    return rows

def evaluate(y,p,threshold=None):
    y=np.asarray(y,int);p=np.asarray(p,float);need(len(y)==len(p)>0 and set(y)<=set([0,1]) and np.isfinite(p).all() and np.all((0<=p)&(p<=1)),'Invalid metric inputs')
    out={'N':len(y),'Positive_N':int(y.sum()),'Prevalence':float(y.mean()),'AP':float(average_precision_score(y,p)),
        'ROC_AUC':float(roc_auc_score(y,p)) if len(set(y))==2 else None,'Brier':float(np.mean((y-p)**2)),
        'Log_Loss':float(log_loss(y,np.clip(p,1e-6,1-1e-6),labels=[0,1])),
        'AP_Prevalence_Benchmark':float(y.mean()),'Majority_Class_Accuracy_Benchmark':float(max(y.mean(),1-y.mean())),
        'Majority_Class_Balanced_Accuracy_Benchmark':.5 if len(set(y))==2 else None}
    d=diagnostic(y,p);out.update(Calibration_Intercept=d['Intercept'],Calibration_Slope=d['Slope'],Calibration_Diagnostic_Reason=d['Reason'])
    if threshold is not None:
        pred=p>=threshold;tp=int(sum((y==1)&pred));fp=int(sum((y==0)&pred));tn=int(sum((y==0)&~pred));fn=int(sum((y==1)&~pred))
        ratio=lambda a,b:float(a/b) if b else None
        tpr=ratio(tp,tp+fn);tnr=ratio(tn,tn+fp)
        out.update(Threshold=float(threshold),TP=tp,FP=fp,TN=tn,FN=fn,MCC=float(matthews_corrcoef(y,pred)),Balanced_Accuracy=(tpr+tnr)/2 if tpr is not None and tnr is not None else None,
            Recall=tpr,Precision=float(precision_score(y,pred,zero_division=0)),F1=float(f1_score(y,pred,zero_division=0)),Specificity=tnr,NPV=ratio(tn,tn+fn),Selection_Rate=float(pred.mean()),
            Zero_Positive_Predictions=not bool(pred.any()),Constant_Classification=bool(pred.all() or not pred.any()))
    return out

def independent_core(y,p,t):
    """Independent formulas on saved predictions; does not call evaluate/scorers."""
    y=np.asarray(y,int);p=np.asarray(p,float);order=np.argsort(-p,kind='stable');sy=y[order];sp=p[order]
    ends=np.r_[np.flatnonzero(np.diff(sp)!=0),len(sp)-1];cum=np.cumsum(sy);previous=0;ap=0.
    for k in ends:
        new=int(cum[k])-previous;ap+=new*float(cum[k]/(k+1));previous=int(cum[k])
    ap=ap/y.sum() if y.sum() else 0.
    ranks=rankdata(p,method='average');pos=int(y.sum());neg=len(y)-pos
    auc=float((sum(ranks[y==1])-pos*(pos+1)/2)/(pos*neg)) if pos and neg else None
    pred=p>=t;tp=int(sum(pred&(y==1)));tn=int(sum(~pred&(y==0)));fp=int(sum(pred&(y==0)));fn=int(sum(~pred&(y==1)))
    denom=(tp+fp)*(tp+fn)*(tn+fp)*(tn+fn);mcc=(tp*tn-fp*fn)/np.sqrt(denom) if denom else 0.
    clipped=np.clip(p,1e-6,1-1e-6)
    return {'AP':float(ap),'ROC_AUC':auc,'Brier':float(sum((y-p)**2)/len(y)),'Log_Loss':float(-sum(y*np.log(clipped)+(1-y)*np.log1p(-clipped))/len(y)),
        'TP':tp,'TN':tn,'FP':fp,'FN':fn,'MCC':float(mcc)}
