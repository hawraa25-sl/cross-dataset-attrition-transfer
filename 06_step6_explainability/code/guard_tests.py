"""No-training guard regression tests: fixed synthetic scores/class metadata only."""
import sys
from batch_common import *

def fixed_calibrated_procedure():
    import numpy as np
    from sklearn.base import ClassifierMixin,BaseEstimator
    from sklearn.calibration import CalibratedClassifierCV,_CalibratedClassifier,_SigmoidCalibration
    class FixedScoreEstimator(ClassifierMixin,BaseEstimator):
        def __init__(self):self.classes_=np.array([0,1]);self.n_features_in_=1
        def decision_function(self,x):return np.asarray(x,float)[:,0]*.25+.1
    base=FixedScoreEstimator();sig=_SigmoidCalibration();sig.a_=-.7;sig.b_=.2
    cc=_CalibratedClassifier(estimator=base,calibrators=[sig],classes=np.array([0,1]),method='sigmoid')
    cal=CalibratedClassifierCV(estimator=base,ensemble=False,method='sigmoid');cal.classes_=np.array([0,1]);cal.n_features_in_=1;cal.calibrated_classifiers_=[cc]
    return cal

def run_guard_tests():
    import numpy as np
    from scipy.special import expit
    from sklearn.preprocessing import LabelEncoder,StandardScaler,OneHotEncoder
    from sklearn.linear_model import LogisticRegression
    from sklearn.calibration import CalibratedClassifierCV,_SigmoidCalibration
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier,train
    rows=[];x=np.array([[-2.],[0.],[1.],[3.]]);y=np.array([0,0,1,1])
    cal=fixed_calibrated_procedure();register_verified_calibration(cal)
    previous=sys.getprofile();sys.setprofile(fit_guard)
    try:
        actual=cal.predict_proba(x);p=expit(.7*(x[:,0]*.25+.1)-.2)
        need(np.array_equal(actual,np.column_stack([1-p,p])),'Allowed inference changed calibrated predictions')
        need(sys.getprofile() is fit_guard,'Guard was removed during permitted inference')
        rows.append({'Check':'VERIFIED_CALIBRATED_PREDICT_PROBA_CLASS_METADATA','Status':'PASS','Maximum_Absolute_Prediction_Difference':0.0})
    finally:sys.setprofile(previous)
    def prohibited(name,fn):
        previous=sys.getprofile();sys.setprofile(fit_guard)
        try:
            try:fn()
            except RuntimeError as ex:
                need(str(ex).startswith('FITTING_PROHIBITED:'),'Unexpected failure did not prove guard protection: '+name)
                rows.append({'Check':name,'Status':'PASS','Expected_Fit_Attempt_Blocked':True})
            else:raise AssertionError('Forbidden operation escaped guard: '+name)
        finally:sys.setprofile(previous)
    lr=LogisticRegression();scaler=StandardScaler();sig=_SigmoidCalibration();cb=CatBoostClassifier(iterations=1,verbose=False);lg=LGBMClassifier(n_estimators=1,verbosity=-1)
    for name,fn in [
        ('BLOCK_LOGISTIC_MODEL_FIT',lambda:lr.fit(x,y)),
        ('BLOCK_PREPROCESSOR_FIT',lambda:scaler.fit(x)),
        ('BLOCK_ENCODER_FIT_TRANSFORM',lambda:OneHotEncoder().fit_transform(x)),
        ('BLOCK_CALIBRATED_PROCEDURE_FIT',lambda:CalibratedClassifierCV().fit(x,y)),
        ('BLOCK_CALIBRATOR_FIT',lambda:sig.fit(x[:,0],y)),
        ('BLOCK_CATBOOST_MODEL_FIT',lambda:cb.fit(x,y)),
        ('BLOCK_LIGHTGBM_MODEL_FIT',lambda:lg.fit(x,y)),
        ('BLOCK_LIGHTGBM_TRAIN_ENTRY',lambda:train({'objective':'binary'},None)),
        ('BLOCK_STANDALONE_LABEL_FIT_EVEN_BINARY_METADATA',lambda:LabelEncoder().fit([0,1])),
        ('BLOCK_STANDALONE_OUTCOME_SHAPED_LABEL_VECTOR',lambda:LabelEncoder().fit(np.arange(279)%2)),
        ('BLOCK_LABEL_FIT_TRANSFORM',lambda:LabelEncoder().fit_transform([0,1])),
        ('BLOCK_UNREGISTERED_CALIBRATED_CALLER',lambda:fixed_calibrated_procedure().predict_proba(x)),
    ]:prohibited(name,fn)
    cc=cal.calibrated_classifiers_[0];original=cc.classes;cc.classes=cc.classes.copy()
    prohibited('BLOCK_REPLACED_CLASS_METADATA_OBJECT',lambda:cal.predict_proba(x));cc.classes=original
    need(not hasattr(lr,'coef_') and not hasattr(scaler,'mean_') and not hasattr(sig,'a_') and not cb.is_fitted() and not hasattr(lg,'booster_'),'A prohibited test learned state')
    audit=guard_audit();need(audit['Allowed_Class_Metadata_Calls']==1 and len(audit['Blocked_Fitting_Calls'])==13,'Unexpected guard observation counts')
    return {'Status':'PASS','Tests':rows,'Guard_Audit':audit,'Saved_Study_Models_Loaded':False,'Employee_Data_Used':False,'Predictive_Models_Trained':0,'Explanation_Methods_Changed':False,'Fixtures':'Fixed arithmetic score and fixed sigmoid parameters; no synthetic predictive fitting either'}
