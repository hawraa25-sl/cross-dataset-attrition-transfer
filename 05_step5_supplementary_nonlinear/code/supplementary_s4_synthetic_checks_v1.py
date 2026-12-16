"""Synthetic compatibility tests only; no actual IBM/HR input data is loaded."""
from pathlib import Path
import copy,json,hashlib,io,warnings,ast,pickle,contextlib
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.base import clone,is_classifier
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import average_precision_score
import joblib

LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
SEED=73119
ATOL=1e-10
RTOL=1e-8

def require(ok,msg):
    if not ok:raise AssertionError(msg)
def rejection(fn,reason):
    try:fn()
    except ValueError as exc:
        require(reason in str(exc),'Unexpected rejection reason: '+str(exc))
        return {'Expected_Exception':'ValueError','Observed_Message':str(exc)}
    raise AssertionError('Prohibited operation accepted: '+reason)
def fixture(columns,marital_mapping,source_domain='IBM'):
    rng=np.random.default_rng(SEED);n=144
    ids=np.array(['SYN_'+source_domain+'_SRC_'+str(i*7+11).zfill(5) for i in range(n)],object)
    rng.shuffle(ids)
    y=pd.Series((np.arange(n)%3==0).astype(int),index=ids)
    mapping=dict(marital_mapping);keys=list(mapping);require(len(keys)>=1,'Registered marital mapping empty')
    X=pd.DataFrame(index=ids)
    for c in columns:
        if c=='Age':X[c]=25+(np.arange(n)%25).astype(float)
        elif c=='Sex_Gender':X[c]=np.where(np.arange(n)%2,'F','M').astype(object)
        elif c=='Marital_Status':X[c]=[keys[i%len(keys)] for i in range(n)]
        elif c=='Compensation_Raw_Monthly':X[c]=1000+(np.arange(n)//3)*37.0
        elif c=='Department_Common':X[c]=np.where(np.arange(n)%3,'SYN_DEPT_A','SYN_DEPT_B').astype(object)
        elif c=='Job_Role_Position_Common':X[c]=np.where(np.arange(n)%4,'SYN_ROLE_A','SYN_ROLE_B').astype(object)
        elif c=='Satisfaction_Common':X[c]=(np.arange(n)%4)/3
        elif c=='Performance_Common':X[c]=(np.arange(n)%2).astype(float)
        else:raise AssertionError('Unregistered synthetic fixture column '+c)
    X.loc[X.index[::17],'Age']=np.nan
    X.loc[X.index[::19],'Sex_Gender']=''
    if 'Department_Common' in X:X.loc[X.index[::23],'Department_Common']=None
    X.attrs['Data_Role']='SOURCE'
    external=X.iloc[:12].copy();external.index=['SYN_'+source_domain+'_EXT_'+str(i*11) for i in range(12)]
    external.loc[:,'Compensation_Raw_Monthly']=np.linspace(-1000,1e9,len(external))
    external.loc[:,'Sex_Gender']='F'
    if 'Department_Common' in external:external.loc[:,'Department_Common']='SYN_EXTERNAL_ONLY'
    if 'Job_Role_Position_Common' in external:external.loc[:,'Job_Role_Position_Common']='SYN_EXTERNAL_ROLE'
    external.attrs['Data_Role']='EXTERNAL'
    return X,y,external
def cv_rows(ids,labels,n,seed):
    a=np.asarray([labels[i] for i in ids],int)
    return [(tuple(ids[i] for i in tr),tuple(ids[i] for i in va))
            for tr,va in StratifiedKFold(n_splits=n,shuffle=True,random_state=seed).split(np.zeros(len(ids)),a)]
def stop_entry(parent,labels,seed):
    rng=np.random.default_rng(seed);train=[];stop=[]
    for klass in [0,1]:
        ids=np.array([i for i in parent if labels[i]==klass],object);rng.shuffle(ids)
        ns=max(2,int(np.ceil(.2*len(ids))));require(len(ids)-ns>=2,'Synthetic stop support')
        stop.extend(ids[:ns]);train.extend(ids[ns:])
    # Preserve original employee order in each stored membership.
    st=set(stop);tr=set(train)
    return tuple(i for i in parent if i in tr),tuple(i for i in parent if i in st)
def plans(module,ids,labels):
    inner=cv_rows(ids,labels,4,SEED+1)
    final=cv_rows(ids,labels,3,SEED+2)
    threshold=cv_rows(ids,labels,4,SEED+3)
    nested={module.digest(sorted(tr)):cv_rows(tr,labels,3,SEED+10+k) for k,(tr,va) in enumerate(threshold)}
    parents=[tuple(ids),*(tr for tr,va in inner),*(tr for tr,va in final),*(tr for tr,va in threshold),
             *(tr for rows in nested.values() for tr,va in rows)]
    unique={module.digest(sorted(p)):p for p in parents}
    stopping=tuple((key,*stop_entry(p,labels,SEED+100+j)) for j,(key,p) in enumerate(unique.items()))
    return {'Inner':inner,'Final_Calibration':final,'Threshold':threshold,'Threshold_Calibration':nested,
            'Parents':tuple(unique.values()),'Stopping':stopping}
def positions(parent,rows):
    index={i:k for k,i in enumerate(parent)}
    return [(np.array([index[i] for i in tr],int),np.array([index[i] for i in va],int)) for tr,va in rows]

class CompatibilitySuite:
    def __init__(self,implementation,policy,out,write,save):
        self.m=implementation;self.policy=policy;self.out=Path(out);self.write=write;self.save=save
        self.checks=[];self.models={};self.fixtures={};self.log_start=len(self.m.EVENTS)
        self.required=[]
        for family in ['CB','LG']:
            for config in ['STRICT','EXPANDED']:
                self.required.extend((family,config,name) for name in [
                    'PREPROCESSING','NEGATIVE_GUARDS','RANK_POLICY','CATEGORY_POLICY','CLONE_FIT',
                    'RAW_MARGIN','WEIGHTING','CANDIDATE_STOPPING','CALIBRATION','NESTED_ISOLATION','PERSISTENCE','HR_DOMAIN_INTERFACE','EXTERNAL_ISOLATION'])
        self.required.extend([('LG','STRICT','NATIVE_EARLY_TERMINATION'),('CB','STRICT','PATIENCE_EARLY_STOPPING')])
    def prepare(self,family,config):
        key=(family,config)
        if key in self.fixtures:return self.fixtures[key]
        spec=self.policy[config];mapping=self.policy['Marital_Mappings'][self.policy['Fixture_Source_Domain']]
        X,y,E=fixture(spec['Columns'],mapping)
        labels=y.to_dict();p=plans(self.m,list(X.index),labels)
        state={'Identity':family+'_'+config+'_IBM','X':X,'y':y,'External':E,'Labels':labels,'Plans':p,'Spec':spec,'Mapping':mapping}
        self.fixtures[key]=state
        self.save(self.out/'fixtures'/f'{family}_{config}_Fixture_Definition.json',{
            'Analysis_Label':LABEL,'Fixture_Seed':SEED,'Synthetic_Only':True,
            'Source_Columns':spec['Columns'],'Source_IDs':list(X.index),'External_IDs':list(E.index),
            'Source_Target':{str(k):int(v) for k,v in labels.items()},
            'Source_Values':X.astype(object).where(pd.notna(X),None).to_dict(orient='split'),
            'External_Values':E.astype(object).where(pd.notna(E),None).to_dict(orient='split'),
            'Memberships':p,'Scope':'Artificial compatibility fixtures, not scientific candidate catalogs or real stopping memberships'})
        return state
    def scope(self,state,parents,forbidden=(),role='SYNTHETIC_COMPATIBILITY',tag='FIXTURE'):
        return self.m.fitting_scope(parents,set(forbidden)|set(state['External'].index),state['Labels'],role,state['Identity']+'/'+tag,synthetic=True)
    def preprocessor(self,family,state):
        spec=state['Spec']
        return self.m.SourcePrepared(family,tuple(spec['Columns']),tuple(spec['Numeric_Columns']),
            tuple(state['Mapping']),self.policy['Fixture_Source_Domain'])
    def procedure(self,family,state,mode='PILOT_REFIT',weighting=None,overrides=None):
        fp=dict(self.policy['Synthetic_Parameters'][family]);fp.update(overrides or {})
        return self.m.NonlinearProcedure(family,tuple(state['Spec']['Columns']),tuple(state['Spec']['Numeric_Columns']),
            tuple(state['Mapping']),self.policy['Fixture_Source_Domain'],tuple(self.policy['Fixed_Parameters'][family].items()),
            tuple(fp.items()),state['Plans']['Stopping'],seed=SEED,weighting=weighting,fit_mode=mode)
    def one(self,family,config,name):
        cid=f'S4_{family}_{config}_{name}'
        # The runner never retries completed tests under the same code/run.
        require(not any(x['Check_ID']==cid for x in self.checks),'Check already attempted')
        start=len(self.m.EVENTS);observed={};reason='';status='FAIL';captured=[]
        try:
            state=self.prepare(family,config)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                observed=getattr(self,'test_'+name.lower())(family,config,state)
                captured=[{'Category':w.category.__name__,'Message':str(w.message)} for w in caught]
            status='PASS'
        except Exception as exc:
            import traceback
            captured=[{'Category':w.category.__name__,'Message':str(w.message)} for w in locals().get('caught',[])]
            reason=str(exc);observed={'Exception':type(exc).__name__,'Failure_Reason':reason,'Traceback':traceback.format_exc()}
        evidence=self.save(self.out/'checks'/f'{cid}.json',{
            'Analysis_Label':LABEL,'Check_ID':cid,'Status':status,'Family':family,'Configuration':config,
            'Fixture_Seed':SEED,'Fixture_ID':family+'_'+config+'_SYNTHETIC_73119',
            'Actual_Assertion':name,'Requirement':'Executed synthetic '+name.lower().replace('_',' ')+' assertions; no planned PASS',
            'Expected_Behavior':self.expectation(name),'Observed':observed,
            'Tolerance':{'atol':ATOL,'rtol':RTOL},'Warnings':captured,
            'Fit_Events_Start':start,'Fit_Events_End':len(self.m.EVENTS),
            'Code_Identities':self.policy['Code_Identities'],'Failure_Reason':reason})
        row={'Analysis_Label':LABEL,'Check_ID':cid,'Family':family,'Configuration':config,
             'Requirement':self.expectation(name),'Fixture_ID':family+'_'+config+'_SYNTHETIC_73119','Fixture_Seed':SEED,
             'Actual_Assertion':name,'Status':status,'Observed_Result':json.dumps(observed,default=str),
             'Numerical_Tolerance':f'atol={ATOL};rtol={RTOL}','Evidence_Path':evidence['Path'],
             'Evidence_SHA256':evidence['SHA256'],'Warning_Count':len(captured),'Failure_Reason':reason}
        self.checks.append(row);print(cid,status,reason,flush=True)
        return row
    def expectation(self,name):
        return {'HR_DOMAIN_INTERFACE':'Registered HR marital mapping and source-domain identity work in the same cloneable procedure',
            'EXTERNAL_ISOLATION':'Changed synthetic external covariates/outcome metadata cannot mutate fitted state; external fitting rejected',
            'PREPROCESSING':'Source-only rank/imputation; no scaling; registered feature order and categories; row order retained',
            'NEGATIVE_GUARDS':'Specific prohibited schemas, IDs, missing/nonfinite predictors and external-role fits reject with expected reasons',
            'RANK_POLICY':'Actual released rank class matches registered ties, exact knots, interpolation and clipping; invalid/degenerate inputs stop',
            'CATEGORY_POLICY':'Native CatBoost strings or source-only deterministic int32 LightGBM maps; unseen/missing policy preserved; zero remains valid',
            'CLONE_FIT':'Sklearn clone/refit uses independent learned state and exact public parameters',
            'RAW_MARGIN':'Actual raw margin sigmoid agrees with positive-class probabilities; correct classifier tags and class orientation',
            'WEIGHTING':'Selected weighting is explicit and source-only; calibration remains unweighted',
            'CANDIDATE_STOPPING':'Four synthetic inner folds use allowed validation only, patience50 and correct best-model interfaces',
            'CALIBRATION':'Source-only three-fold sigmoid ensembleFalse and raw base reuse without duplicate fit',
            'NESTED_ISOLATION':'Four threshold-heldout folds excluded from all preprocessing, stopping, model and actual calibrator fits',
            'PERSISTENCE':'Raw/calibrated procedures reload with identical structural state and registered numerical tolerance',
            'NATIVE_EARLY_TERMINATION':'Shorter LightGBM fixed refit explained by native logs/counts; not equality-only acceptance',
            'PATIENCE_EARLY_STOPPING':'CatBoost actual stopping event, unweighted Logloss, useBestModel and saved count agree'}[name]
    def test_preprocessing(self,f,c,s):
        X=s['X'];p=self.preprocessor(f,s)
        with self.scope(s,[tuple(X.index)],role='PREPROCESSOR'):
            p.fit(X)
        Z=p.transform(X);before=copy.deepcopy(p.state());p.transform(s['External'])
        require(before==p.state(),'Prediction mutated source preprocessing')
        require(list(Z.index)==list(X.index) and tuple(Z.columns)==p.output_columns_,'Output ID/order mismatch')
        require('Compensation_Raw_Monthly' not in Z and 'Compensation_Source_Rank' in Z,'Compensation representation duplicated')
        require(p.medians_['Age']==float(np.nanmedian(X.Age)),'Numeric median not training-only')
        require(float(Z.Age.max())>10 and p.state()['Scaling']=='NONE','Unexpected scaling')
        require(p.cat_indices_==tuple(s['Spec']['Categorical_Indices']),'Categorical indices differ')
        shuffled=X.iloc[::-1];Q=p.transform(shuffled)
        pd.testing.assert_frame_equal(Z.loc[shuffled.index],Q)
        s['Prepared']=p
        return {'State_SHA256':self.m.digest(p.state()),'Feature_Order':list(Z.columns),'Categorical_Indices':list(p.cat_indices_),
                'Train_Median_Age':p.medians_['Age'],'External_State_Unchanged':True,'Shuffled_ID_Alignment':'PASS'}
    def test_negative_guards(self,f,c,s):
        X=s['X'];out=[]
        with self.scope(s,[tuple(X.index)]):
            for col in ['Observed_Target','Row_ID','Fold_ID','Compensation_Helper']:
                bad=X.copy();bad[col]=0
                out.append(rejection(lambda bad=bad:self.preprocessor(f,s).fit(bad),'FEATURE_SCHEMA_MISMATCH'))
            bad=X.copy();bad.index=[X.index[0]]*len(X)
            out.append(rejection(lambda:self.preprocessor(f,s).fit(bad),'DUPLICATE_OR_EMPTY_IDS'))
            bad=X.copy();bad.index=[None,*X.index[1:]]
            out.append(rejection(lambda:self.preprocessor(f,s).fit(bad),'MISSING_OR_INVALID_IDS'))
            for col,value,reason in [('Age',np.inf,'NONFINITE_NUMERIC'),('Age',np.nan,'ALL_MISSING_TRAINING_PREDICTOR'),
                                     ('Sex_Gender','','ALL_MISSING_TRAINING_PREDICTOR'),('Compensation_Raw_Monthly',np.nan,'INVALID_COMPENSATION')]:
                bad=X.copy();bad[col]=value
                out.append(rejection(lambda bad=bad:self.preprocessor(f,s).fit(bad),reason))
            bad=X.copy();bad.loc[bad.index[0],'Sex_Gender']='__MISSING__'
            out.append(rejection(lambda:self.preprocessor(f,s).fit(bad),'MISSING_TOKEN_COLLISION'))
            out.append(rejection(lambda:self.preprocessor(f,s).fit(s['External']),'EXTERNAL_OR_HELDOUT_ROLE_FIT_FORBIDDEN'))
            bady=s['y'].iloc[::-1]
            out.append(rejection(lambda:self.procedure(f,s).fit(X,bady),'LABEL_INDEX_ALIGNMENT'))
        return {'Expected_Rejections':out,'Negative_Tests_Require_Exact_Reason':True}
    def test_rank_policy(self,f,c,s):
        rank=self.m.RANK_CLASS().fit([10,10,20,40],['SYN_R1','SYN_R2','SYN_R3','SYN_R4'])
        values=[-1,10,15,20,30,40,100]
        expected=[0,1/6,5/12,2/3,5/6,1,1]
        np.testing.assert_allclose(rank.transform(values),expected,rtol=1e-12,atol=1e-12)
        before=rank.state();rank.transform([1e15,-1e15]);require(rank.state()==before,'Released rank mutated')
        errors=[]
        for values,reason in [([1,np.nan],'Missing/nonfinite'),([1,np.inf],'Missing/nonfinite'),([1,1],'Degenerate')]:
            errors.append(rejection(lambda values=values:self.m.RANK_CLASS().fit(values,['SYN_R1','SYN_R2']),reason))
        errors.append(rejection(lambda:self.m.RANK_CLASS().fit([1,2],['SYN_R1','SYN_R1']),'unique nonempty'))
        X=s['X'];p=self.preprocessor(f,s)
        with self.scope(s,[tuple(X.index)]):p.fit(X)
        direct=self.m.RANK_CLASS().fit(X.Compensation_Raw_Monthly,X.index)
        np.testing.assert_array_equal(p.transform(X).Compensation_Source_Rank,direct.transform(X.Compensation_Raw_Monthly))
        return {'Registered_Expected_Values':expected,'Released_Actual_Values':rank.transform([-1,10,15,20,30,40,100]).tolist(),
                'Direct_Released_Class_Agreement':'EXACT','Expected_Invalid_Rejections':errors}
    def test_category_policy(self,f,c,s):
        X=s['X'];p=self.preprocessor(f,s)
        with self.scope(s,[tuple(X.index)]):p.fit(X)
        E=s['External'];state=p.state();Z=p.transform(E)
        if f=='LG':
            for col,mapping in p.category_maps_.items():
                require(list(mapping)==sorted(mapping) and list(mapping.values())==list(range(len(mapping))),'Category map not deterministic')
                require(p.transform(X)[col].dtype==np.dtype('int32'),'Category dtype not int32')
                require(0 in mapping.values(),'Code zero lost')
            if c=='EXPANDED':require((Z.Department_Common==-1).all(),'Unseen external category not -1')
            require(dict(self.policy['Fixed_Parameters']['LG'])['zero_as_missing'] is False,'Valid zero treated as missing')
        else:
            if c=='EXPANDED':require(set(Z.Department_Common)=={'SYN_EXTERNAL_ONLY'},'CatBoost unseen string was recoded')
            require(not p.category_maps_,'CatBoost incorrectly uses learned integer map')
        # Missing-category-at-prediction policy with no missing sex token in training.
        B=X.copy();B['Sex_Gender']='M'
        with self.scope(s,[tuple(B.index)]):q=self.preprocessor(f,s).fit(B)
        V=B.iloc[:3].copy();V['Sex_Gender']=''
        result=q.transform(V)['Sex_Gender'].tolist()
        require(q.category_seen_['Sex_Gender']==['M'] and 'F' in p.category_seen_['Sex_Gender'],'Training-subset category state not independent')
        U=V.copy();U['Sex_Gender']='F';unseen=q.transform(U)['Sex_Gender'].tolist()
        require(unseen==([-1]*3 if f=='LG' else ['F']*3),'Previously unseen heldout category was learned or recoded')
        require(result==([-1]*3 if f=='LG' else ['__MISSING__']*3),'Missing/unseen category policy differs')
        other=X.iloc[:72]
        with self.scope(s,[tuple(other.index)]):q=self.preprocessor(f,s).fit(other)
        require(q is not p and q.rank_ is not p.rank_,'Separate fit shares rank state')
        require(p.state()==state,'Separate fit/prediction changed original source state')
        return {'Unknown_Policy':p.state()['Unknown_Policy'],'Missing_Only_At_Prediction':result,
                'Source_Category_State_SHA256':self.m.digest(p.state()),'Unseen_External_Not_Learned':True}
    def test_clone_fit(self,f,c,s):
        model=self.procedure(f,s);params=model.get_params(deep=True);copy_model=clone(model)
        require(is_classifier(copy_model),'Classifier tags not compatible with sklearn')
        require(copy_model.get_params()==params,'Clone parameters changed')
        copy_model.set_params(seed=SEED+1);require(model.seed==SEED,'set_params changed another object')
        with self.scope(s,s['Plans']['Parents'],role='CLONE_FINAL'):
            model.fit(s['X'],s['y']);copy_model.fit(s['X'],s['y'])
        require(model.preprocess_ is not copy_model.preprocess_ and model.model_ is not copy_model.model_,'Learned state shared')
        require(not hasattr(clone(model),'preprocess_'),'Clone retained fitted state')
        s['Model']=model
        self.models[(f,c)]=model
        return {'classes_':model.classes_.tolist(),'Independent_Preprocessor_Objects':True,
                'Final_Iteration_Audit':model.iteration_audit_,'Pilot_Preprocessor_Discarded':model.pilot_state_['Pilot_Fitted_Object_Discarded']}
    def test_raw_margin(self,f,c,s):
        require('Model' in s,'CLONE_FIT prerequisite did not pass')
        model=s['Model'];X=s['External'];margin=model.decision_function(X);prob=model.predict_proba(X)
        np.testing.assert_allclose(expit(margin),prob[:,1],atol=ATOL,rtol=RTOL)
        require(prob.shape==(len(X),2) and list(model.classes_)==[0,1],'Positive-class orientation mismatch')
        before=model.preprocess_.state();permuted=X.iloc[::-1]
        np.testing.assert_allclose(model.predict_proba(permuted),prob[::-1],atol=ATOL,rtol=RTOL)
        require(model.preprocess_.state()==before,'Prediction mutated preprocessing')
        return {'Maximum_Absolute_Logistic_Difference':float(np.max(abs(expit(margin)-prob[:,1]))),
                'Probability_Shape':list(prob.shape),'Positive_Class':1,'Prediction_Iteration_Count':model.iteration_audit_['Prediction_Iteration_Count']}
    def test_weighting(self,f,c,s):
        model=self.procedure(f,s,weighting='Balanced')
        with self.scope(s,s['Plans']['Parents'],role='WEIGHTING'):model.fit(s['X'],s['y'])
        counts=np.bincount(s['y'].to_numpy(),minlength=2)
        if f=='CB':
            actual=model.iteration_audit_['Effective_Class_Weights']
            expected=(counts.max()/counts).astype(np.float32).astype(float).tolist()
            np.testing.assert_array_equal(actual,expected)
            result={'Mechanism':'Native auto_class_weights=Balanced','Expected_Float32_Native_Weights':expected,'Observed':actual}
        else:
            actual=model.iteration_audit_['Training_Sample_Weights']
            expected=[len(s['y'])/(2*counts[int(v)]) for v in s['y']]
            np.testing.assert_array_equal(actual,expected)
            require(model.model_.get_params()['class_weight'] is None,'Double class weighting')
            result={'Mechanism':'Explicit binary balanced training sample weights','Class_Weight_Param':None,'Unweighted_Validation':True}
        weighted_cal=self.m.AuditedSigmoidCV(self.procedure(f,s,weighting='Balanced'),
            positions(list(s['X'].index),s['Plans']['Final_Calibration']))
        with self.scope(s,[tuple(s['X'].index),*(tr for tr,va in s['Plans']['Final_Calibration'])],role='WEIGHTED_BASE_UNWEIGHTED_CALIBRATOR'):
            weighted_cal.fit(s['X'],s['y'])
        require(weighted_cal.calibrator_fit_evidence_['Calibrator_Weights']=='NONE','Calibrator received base class weights')
        result['Actual_Weighted_Base_Unweighted_Calibration']='PASS'
        return result
    def test_candidate_stopping(self,f,c,s):
        values=[]
        for k,(tr,va) in enumerate(s['Plans']['Inner']):
            model=self.procedure(f,s,mode='CANDIDATE')
            with self.scope(s,[tr],role='INNER_CANDIDATE_'+str(k),tag='INNER_'+str(k)):
                model.fit(s['X'].loc[list(tr)],s['y'].loc[list(tr)],eval_set=[(s['X'].loc[list(va)],s['y'].loc[list(va)])])
            p=model.predict_proba(s['X'].loc[list(va)])[:,1]
            require(np.isfinite(p).all(),'Candidate probabilities invalid')
            values.append({'Inner_Fold':k,'Training_N':len(tr),'Validation_N':len(va),'Iteration_Audit':model.iteration_audit_,
                           'AP_API_Synthetic_Tuning_Only':float(average_precision_score(s['y'].loc[list(va)],p))})
        return {'Four_Inner_Folds':values,'No_Candidate_Catalog_Or_Search':'Only one fixed synthetic setting per fold; no winner selected'}
    def test_calibration(self,f,c,s):
        model=self.m.AuditedSigmoidCV(self.procedure(f,s),positions(list(s['X'].index),s['Plans']['Final_Calibration']))
        start=len(self.m.EVENTS)
        with self.scope(s,[tuple(s['X'].index),*(tr for tr,va in s['Plans']['Final_Calibration'])],role='FINAL_CALIBRATION'):
            model.fit(s['X'],s['y'])
        base=self.m.raw_final_estimator(model);before=len(self.m.EVENTS)
        raw=base.predict_proba(s['External']);cal=model.predict_proba(s['External'])
        require(len(self.m.EVENTS)==before,'Raw diagnostic required an extra fit')
        require(raw.shape==cal.shape==(len(s['External']),2),'Calibration API shape')
        require(model.calibrator_fit_evidence_['Training_IDs']==list(s['X'].index),'Actual calibrator training IDs differ')
        s['Calibrated']=model
        return {'Ensemble':False,'Method':'sigmoid','Final_Base_Link':'calibrated_classifiers_[0].estimator',
                'Raw_Diagnostic_Extra_Fits':0,'Fit_Events':len(self.m.EVENTS)-start,
                'Actual_Calibrator_IDs_SHA256':model.calibrator_fit_evidence_['Training_IDs_SHA256']}
    def test_nested_isolation(self,f,c,s):
        oof=[];all_events=[]
        for k,(parent,held) in enumerate(s['Plans']['Threshold']):
            rows=s['Plans']['Threshold_Calibration'][self.m.digest(sorted(parent))]
            cal=self.m.AuditedSigmoidCV(self.procedure(f,s),positions(parent,rows))
            start=len(self.m.EVENTS)
            with self.scope(s,[parent,*(tr for tr,va in rows)],forbidden=held,role='THRESHOLD_'+str(k),tag='THRESHOLD_'+str(k)):
                cal.fit(s['X'].loc[list(parent)],s['y'].loc[list(parent)])
            events=self.m.EVENTS[start:];all_events.extend(events)
            for rec in events:
                require(not set(rec['Training_IDs'])&set(held),'Threshold heldout in fit event')
                require(not set(rec.get('Stopping_Validation_IDs',[]))&set(held),'Threshold heldout chose stopping')
                require(rec['Forbidden_Overlap_N']==0,'Forbidden overlap recorded')
            require(any(r['Stage']=='CALIBRATOR_FIT' for r in events),'Actual calibrator fit not instrumented')
            p=cal.predict_proba(s['X'].loc[list(held)])[:,1]
            oof.extend({'Synthetic_Row_ID':i,'Threshold_Fold':k,'Synthetic_Observed_Target':int(s['y'].loc[i]),
                        'Synthetic_Calibrated_Probability':float(v),'Role':'TECHNICAL_THRESHOLD_OOF_NOT_UNBIASED_PERFORMANCE'} for i,v in zip(held,p))
        require(len(oof)==len({r['Synthetic_Row_ID'] for r in oof})==len(s['X']),'Synthetic threshold OOF coverage')
        self.save(self.out/'synthetic_predictions'/f'{f}_{c}_Threshold_OOF.json',{'Analysis_Label':LABEL,'Rows':oof,'Actual_Employee_Data':False})
        return {'Threshold_Folds':4,'OOF_Unique_Synthetic_Employees':len(oof),'Fit_Events_Inspected':len(all_events),
                'Threshold_Heldout_Excluded_From':['rank','imputation','category_maps','pilot_fit','pilot_validation','base_model','calibrator'],
                'Threshold_Selected':False,'Unbiased_Performance_Claimed':False}
    def test_persistence(self,f,c,s):
        require('Calibrated' in s and 'Model' in s,'Calibration/base model prerequisites unavailable')
        differences={}
        for kind,model in [('raw',s['Model']),('calibrated',s['Calibrated'])]:
            before=model.predict_proba(s['External'])
            base=model if kind=='raw' else self.m.raw_final_estimator(model)
            margin=base.decision_function(s['External']);state=base.preprocess_.state()
            buffer=io.BytesIO();joblib.dump(model,buffer,compress=3)
            ref=self.write(self.out/'synthetic_models'/f'{f}_{c}_{kind}.joblib',buffer.getvalue())
            reloaded=joblib.load(io.BytesIO(buffer.getvalue()));rb=reloaded if kind=='raw' else self.m.raw_final_estimator(reloaded)
            after=reloaded.predict_proba(s['External'])
            np.testing.assert_allclose(after,before,atol=ATOL,rtol=RTOL)
            np.testing.assert_allclose(rb.decision_function(s['External']),margin,atol=ATOL,rtol=RTOL)
            require(rb.preprocess_.state()==state and list(rb.classes_)==[0,1],'Reload state or orientation changed')
            differences[kind]={'Model':ref,'Preprocessing_State_SHA256':self.m.digest(state),
                'Maximum_Probability_Difference':float(np.max(abs(after-before))),
                'Maximum_Margin_Difference':float(np.max(abs(rb.decision_function(s['External'])-margin))),
                'Prediction_Iteration_Count':rb.iteration_audit_['Prediction_Iteration_Count']}
        return {'Save_Reload':differences,'Tolerance':{'atol':ATOL,'rtol':RTOL},'Model_Fits_For_Reload':0}
    def test_native_early_termination(self,f,c,s):
        X=s['X'].iloc[:40];y=s['y'].loc[X.index];p=self.preprocessor(f,s)
        with self.scope(s,[tuple(X.index)],role='CONTROLLED_NATIVE_ITERATION_DIAGNOSTIC'):
            p.fit(X);Z=p.transform(X);Z.attrs['Permitted_Parent_IDs']=list(X.index)
            params={**dict(self.policy['Fixed_Parameters']['LG']),**dict(self.policy['Synthetic_Parameters']['LG']),
                    'n_estimators':20,'min_child_samples':50}
            model,audit,record=self.m.train_tree('LG',params,Z,y,p.cat_indices_,'SYNTHETIC_FIXED_COUNT_DIAGNOSTIC',SEED,None)
        require(audit['Actual_Iterations']<audit['Requested_Iterations'],'Fixture did not exercise actual shorter fixed refit')
        require(audit['Resolution']=='EXPLAINED_NATIVE_NO_FURTHER_VALID_SPLIT_TERMINATION','Short model automatically accepted without explanation')
        return {'Iteration_Audit':audit,'Native_Logs':record['Native_Logs'],'Not_A_New_Scientific_Parameter_Set':True}
    def test_patience_early_stopping(self,f,c,s):
        tr,va=s['Plans']['Inner'][0];X=s['X'].loc[list(tr)].copy();V=s['X'].loc[list(va)].copy()
        # This special fixture intentionally makes validation labels uninformative;
        # the context still supplies the exact artificial labels actually used.
        trainy=s['y'].loc[list(tr)].copy();valy=1-s['y'].loc[list(va)]
        labels={**trainy.to_dict(),**valy.to_dict()}
        model=self.procedure('CB',s,mode='CANDIDATE',overrides={'iterations':100,'depth':3,'learning_rate':.1})
        with self.m.fitting_scope([tr],s['External'].index,labels,'PATIENCE_50_TEST','CB_PATIENCE_FIXTURE',synthetic=True):
            model.fit(X,trainy,eval_set=[(V,valy)])
        audit=model.iteration_audit_
        require(audit['Use_Best_Model'] and audit['Actual_Iterations']==audit['Best_Iteration_Zero_Based']+1,'CatBoost best-model settings differ')
        # Inspect actual per-iteration evaluation history, not only saved tree count.
        history=model.model_.get_evals_result()
        validation=next(v for k,v in history.items() if k!='learn')
        performed=max(len(v) for v in validation.values())
        require(performed<100 and performed>=50,'Fixture did not exercise patience-50 early termination')
        return {'Iteration_Audit':audit,'Actual_Monitored_Iterations':performed,'Patience':50,
                'Stopping_Metric':'Logloss:use_weights=false','Synthetic_Inverted_Validation_Labels':True}
    def test_hr_domain_interface(self,f,c,s):
        spec=s['Spec'];mapping=self.policy['Marital_Mappings']['HR']
        X,y,E=fixture(spec['Columns'],mapping,source_domain='HR')
        labels=y.to_dict();plan=plans(self.m,list(X.index),labels)
        model=self.m.NonlinearProcedure(f,tuple(spec['Columns']),tuple(spec['Numeric_Columns']),
            tuple(mapping),'HR',tuple(self.policy['Fixed_Parameters'][f].items()),
            tuple(self.policy['Synthetic_Parameters'][f].items()),plan['Stopping'],seed=SEED)
        with self.m.fitting_scope(plan['Parents'],E.index,labels,'HR_SOURCE_DOMAIN_TEST','HR_DOMAIN_'+f+'_'+c,synthetic=True):
            model.fit(X,y)
        require(model.preprocess_.state()['Source_Domain']=='HR','Wrong source-domain mapping')
        raw=model.predict_proba(E);margin=model.decision_function(E)
        np.testing.assert_allclose(expit(margin),raw[:,1],atol=ATOL,rtol=RTOL)
        return {'Source_Domain':'HR','Registered_Mapping_Applied':True,
                'Unseen_External_Allowed_Without_Fitting':True,
                'Source_State_SHA256':self.m.digest(model.preprocess_.state())}
    def test_external_isolation(self,f,c,s):
        require('Model' in s,'Base model prerequisite failed')
        model=s['Model'];E=s['External']
        state=model.preprocess_.state();before=model.predict_proba(E);n=len(self.m.EVENTS)
        external_outcomes=pd.Series(np.zeros(len(E),int),index=E.index)
        external_outcomes[:]=1
        after=model.predict_proba(E)
        np.testing.assert_array_equal(before,after)
        require(model.preprocess_.state()==state and len(self.m.EVENTS)==n,'External metadata caused fitted-state change')
        changed=E.copy();changed['Age']=1e12;changed['Compensation_Raw_Monthly']=1e15
        model.predict_proba(changed)
        require(model.preprocess_.state()==state,'Extreme external covariates changed source-fitted state')
        with self.scope(s,s['Plans']['Parents'],role='EXTERNAL_ROLE_NEGATIVE_TEST'):
            blocked=rejection(lambda:self.procedure(f,s).fit(E,pd.Series(np.arange(len(E))%2,index=E.index)),
                              'EXTERNAL_OR_HELDOUT_ROLE_FIT_FORBIDDEN')
        return {'External_Labels':'Only changed as unused synthetic metadata; never enter training or prediction APIs',
                'Changed_Outcome_Metadata_Predictions_Unchanged':True,'Extreme_Covariates_State_Unchanged':True,
                'Training_Interface_Rejects_External':blocked}
    def all(self):
        for f,c,name in self.required:self.one(f,c,name)
        return self.checks
