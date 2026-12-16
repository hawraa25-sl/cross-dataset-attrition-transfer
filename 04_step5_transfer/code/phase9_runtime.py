"""Main-transfer pipelines and fit-state instrumentation. No fitting at module import."""
import json,hashlib,copy
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.calibration import CalibratedClassifierCV
from threadpoolctl import threadpool_limits
from step5_p7_verified_features import DomainAwarePreparedFeatures

REPRESENTATION=None
REFERENCE_MAPS=()
CONTEXT=None
TRACE=[]

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)

def begin_unit(unit,allowed,forbidden,columns,domain):
    global CONTEXT,TRACE
    CONTEXT={'Unit':unit,'Allowed':{digest(list(v)):list(v) for v in allowed},'Forbidden':set(forbidden),'Columns':list(columns),'Domain':domain};TRACE=[]

class AuditedPreparedFeatures(DomainAwarePreparedFeatures):
    def fit(self,X,y=None):
        need(CONTEXT is not None,'No registered fit-unit audit context')
        ids=list(X.index);key=digest(ids)
        need(list(X.columns)==CONTEXT['Columns'],'Registered feature/order mismatch')
        need(key in CONTEXT['Allowed'] and ids==CONTEXT['Allowed'][key],'Fitting IDs/order not in this unit registered source memberships')
        need(not set(ids)&CONTEXT['Forbidden'],'Forbidden threshold/calibration heldout or external employee entered fitting')
        need(self.representation in ['raw','transductive'] and self.representation==REPRESENTATION and self.source_domain==CONTEXT['Domain'],'Sensitivity representation/domain conflict')
        need(bool(self.reference_maps)==(self.representation=='transductive'),'Only transductive representation may access fixed domain references')
        super().fit(X,y)
        state=self.state();rank=state.get('Rank');pay=X.Compensation_Raw_Monthly.to_numpy(float)
        knots,counts=np.unique(pay,return_counts=True)
        represented=self.represent(self.clean(X,False));numeric=represented[self.num_].to_numpy(float)
        med=np.nanmedian(numeric,axis=0);filled=np.where(np.isnan(numeric),med,numeric);scale=np.std(filled,axis=0);scale[scale==0]=1.
        np.testing.assert_allclose(state['Medians'],med,rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(state['Mean'],np.mean(filled,axis=0),rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(state['Scale'],scale,rtol=1e-12,atol=1e-12)
        for c,observed in zip(self.cat_,state['Categories']):need(observed==sorted(represented[c].unique().tolist()),'Encoder vocabulary includes nontraining categories')
        record={'Unit':CONTEXT['Unit'],'Train_IDs':ids,'Train_Order_SHA256':key,'N_Train':len(ids),'Source_Min':float(pay.min()),'Source_Max':float(pay.max()),
            'Unique_Knots':len(knots),'Tied_Observations':int(sum(counts[counts>1])),'Rank_State':rank,'State':state,'State_SHA256':digest(state),
            'Source_Only_Imputer_Scaler_Encoder':'OBSERVED_PASS','Representation':self.representation,'Forbidden_Employee_Overlap':0}
        self.audit_record_=copy.deepcopy(record);TRACE.append(record)
        return self

def pipeline(columns,C,seed,settings,domain):
    return Pipeline([('preprocess',AuditedPreparedFeatures(tuple(columns),REPRESENTATION,domain,reference_maps=REFERENCE_MAPS)),
        ('lr',LogisticRegression(C=float(C),random_state=int(seed),**settings))])

def calibrated(columns,C,seed,settings,cv,domain):
    return CalibratedClassifierCV(estimator=pipeline(columns,C,seed,settings,domain),method='sigmoid',cv=cv,ensemble=False,n_jobs=1)

def positive_probability(model,X):
    need(list(model.classes_)==[0,1],'Unexpected positive-class orientation')
    with threadpool_limits(1):p=model.predict_proba(X)[:,1]
    need(len(p)==len(X) and np.isfinite(p).all() and np.all((p>=0)&(p<=1)),'Invalid prediction probability')
    return p

def fitted_preprocessor(model):
    if isinstance(model,Pipeline):return model.named_steps['preprocess']
    need(model.ensemble is False and model.method=='sigmoid' and len(model.calibrated_classifiers_)==1,'Unexpected calibration structure')
    return model.calibrated_classifiers_[0].estimator.named_steps['preprocess']

def calibration_state(model):
    if isinstance(model,Pipeline):return None
    c=model.calibrated_classifiers_[0];need(len(c.calibrators)==1,'Unexpected binary calibrator count')
    s=c.calibrators[0];need(np.isfinite([s.a_,s.b_]).all(),'Nonfinite sigmoid calibration')
    return {'method':'sigmoid','ensemble':False,'a':float(s.a_),'b':float(s.b_),'classes':model.classes_.tolist()}

def base_lr_state(model):
    pipe=model if isinstance(model,Pipeline) else model.calibrated_classifiers_[0].estimator
    lr=pipe.named_steps['lr'];need(np.isfinite(lr.coef_).all() and np.isfinite(lr.intercept_).all(),'Nonfinite fitted LR coefficients')
    return {'Parameters':{k:lr.get_params()[k] for k in ['C','penalty','solver','max_iter','class_weight','tol','fit_intercept','random_state']},
        'Observed_n_iter':lr.n_iter_.tolist(),'Classes':lr.classes_.tolist(),'Coefficient_SHA256':digest(lr.coef_.tolist()),'Intercept_SHA256':digest(lr.intercept_.tolist())}
