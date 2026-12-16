"""Frozen-v5 metrics on locked probabilities; no predictive fitting imports."""
import numpy as np

PROB=['AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope']
CLASS=['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate']
ALL=PROB+CLASS

def metrics(y,p,threshold,diagnostic):
 y=np.asarray(y,int);p=np.asarray(p,float);n=len(y)
 if not n:raise ValueError('No eligible evaluation rows')
 if set(y)-{0,1} or not np.isfinite(p).all() or not np.all((p>=0)&(p<=1)):raise ValueError('Invalid locked outcome/probability')
 pos=int(y.sum());neg=n-pos;order=np.argsort(-p,kind='stable');sy=y[order];sp=p[order];ends=np.r_[np.flatnonzero(np.diff(sp)),n-1]
 tp=np.cumsum(sy)[ends].astype(float);fp=ends+1-tp;dp=np.diff(np.r_[0,tp]);df=np.diff(np.r_[0,fp])
 ap=float(np.sum(dp*tp/(ends+1))/pos) if pos else 0.
 auc=float(np.sum(df*(tp+np.r_[0,tp[:-1]])*.5)/(pos*neg)) if pos and neg else None
 clip=np.clip(p,1e-6,1-1e-6);diag=diagnostic(y,p)
 r={'N':n,'Positive_N':pos,'Negative_N':neg,'Prevalence':pos/n,'AP':ap,'ROC_AUC':auc,'Brier':float(np.mean((y-p)**2)),'Log_Loss':float(-np.mean(y*np.log(clip)+(1-y)*np.log1p(-clip))),
    'Calibration_Intercept':diag['Intercept'],'Calibration_Slope':diag['Slope'],'Calibration_Diagnostic_Reason':diag['Reason'],'Single_Class_Outcome':not(pos and neg)}
 reasons={}
 if auc is None:reasons['ROC_AUC']='Single-class evaluation sample'
 for k in ['Calibration_Intercept','Calibration_Slope']:
  if r[k] is None:reasons[k]=diag['Reason']
 if threshold is not None:
  c=classification(y,p>=threshold);r.update(c)
  for k in CLASS:
   if r.get(k) is None:reasons[k]='Undefined class-conditional denominator'
 r['Undefined_Metric_Reasons']=reasons;return r

def classification(y,pred):
 y=np.asarray(y,int);pred=np.asarray(pred,bool);n=len(y);tp=int(np.sum((y==1)&pred));tn=int(np.sum((y==0)&~pred));fp=int(np.sum((y==0)&pred));fn=int(np.sum((y==1)&~pred))
 ratio=lambda a,b:float(a/b) if b else None
 recall=ratio(tp,tp+fn);specificity=ratio(tn,tn+fp);d=(tp+fp)*(tp+fn)*(tn+fp)*(tn+fn)
 return {'N':n,'Positive_N':int(y.sum()),'Negative_N':int(n-y.sum()),'Prevalence':float(y.mean()),'TP':tp,'FP':fp,'TN':tn,'FN':fn,'MCC':float((tp*tn-fp*fn)/np.sqrt(float(d))) if d else 0.,'Balanced_Accuracy':(recall+specificity)/2 if recall is not None and specificity is not None else None,
 'Recall':recall,'Precision':float(tp/(tp+fp)) if tp+fp else 0.,'F1':float(2*tp/(2*tp+fp+fn)) if 2*tp+fp+fn else 0.,'Specificity':specificity,'NPV':ratio(tn,tn+fn),'Selection_Rate':float(pred.mean()),'Constant_Classification':bool(pred.all() or not pred.any()),'Zero_Positive_Predictions':not bool(pred.any())}

def compare(a,b,tolerance=1e-8):
 keys=['N','Positive_N','Prevalence']+ALL+['TP','FP','TN','FN','Constant_Classification','Zero_Positive_Predictions']
 for k in keys:
  if k not in a or k not in b:continue
  x,y=a[k],b[k]
  if isinstance(y,str):
   if y in ['','N/A','None','nan']:y=None
   elif y in ['True','False']:y=y=='True'
   else:y=float(y)
  if x is None or y is None:
   if x is not None or y is not None:raise ValueError('Metric undefined-state mismatch: '+k)
  elif not np.isclose(float(x),float(y),rtol=tolerance,atol=1e-9):raise ValueError('Metric readback mismatch '+k+': '+str(x)+' vs '+str(y))

def direction(metric):
 if metric in ['AP','ROC_AUC','MCC','Balanced_Accuracy','Recall']:return 'Negative external-minus-source indicates lower observed performance; interpretation depends on populations/threshold'
 if metric in ['Brier','Log_Loss']:return 'Positive external-minus-source indicates greater observed probability error'
 if metric in ['Calibration_Intercept','Calibration_Slope']:return 'Assess against ideal intercept 0 / slope 1; sign of difference alone is not a deterioration rule'
 return 'Interpret with transferred threshold, support and selection rates; not a universal deterioration rule'
