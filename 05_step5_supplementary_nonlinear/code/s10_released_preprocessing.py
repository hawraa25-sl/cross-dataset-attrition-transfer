"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Family-specific preprocessing and raw-margin adapters. Import never fits a model.
"""
from pathlib import Path
from contextvars import ContextVar
from contextlib import contextmanager
import importlib.util,sys,copy,hashlib,json,math,uuid,warnings
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.base import BaseEstimator,TransformerMixin,ClassifierMixin
from sklearn.utils.validation import check_is_fitted
from sklearn.calibration import CalibratedClassifierCV
import sklearn.calibration as _cal
from threadpoolctl import threadpool_limits

ANALYSIS_LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
RANK_CLASS=None
RANK_IDENTITY=None
FIT_CONTEXT=ContextVar('supplementary_fit_scope',default=None)
CALIBRATION_CONTEXT=ContextVar('supplementary_calibration_scope',default=None)
EVENTS=[]
EVENT_SINK=None
def publish_event(record):
    if EVENT_SINK is not None:EVENT_SINK(copy.deepcopy(record))
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def ids_hash(ids):return digest(list(ids))
def configure_rank(path,expected):
    blob=Path(path).read_bytes();need(hashlib.sha256(blob).hexdigest()==expected,'RELEASED_RANK_HASH_MISMATCH')
    key='supplementary_verified_rank_'+expected[:16]
    spec=importlib.util.spec_from_file_location(key,path);mod=importlib.util.module_from_spec(spec);sys.modules[key]=mod
    old_bytecode=sys.dont_write_bytecode;sys.dont_write_bytecode=True
    try:spec.loader.exec_module(mod)
    finally:sys.dont_write_bytecode=old_bytecode
    global RANK_CLASS,RANK_IDENTITY
    RANK_CLASS=mod.SourceTrainingRank;RANK_IDENTITY={'Path':str(path),'SHA256':expected}
def checked_frame(X,columns):
    need(isinstance(X,pd.DataFrame),'DATAFRAME_REQUIRED')
    need(list(X.columns)==list(columns),'FEATURE_SCHEMA_MISMATCH')
    ids=list(X.index)
    need(len(ids)>0 and X.index.is_unique,'DUPLICATE_OR_EMPTY_IDS')
    need(all(isinstance(i,str) and i and i==i.strip() and i.lower() not in ['nan','<na>'] for i in ids),'MISSING_OR_INVALID_IDS')
    return ids
@contextmanager
def fitting_scope(allowed_parents,forbidden_ids,source_labels,role,scope_id,synthetic=True):
    """Callers supply the applicable registered parent memberships, never infer them."""
    parents={frozenset(p):tuple(p) for p in allowed_parents}
    need(parents and all(len(p)==len(set(p)) for p in allowed_parents),'INVALID_ALLOWED_PARENT_MEMBERSHIP')
    if synthetic:need(all(str(i).startswith('SYN_') for p in allowed_parents for i in p),'S4_SYNTHETIC_IDS_REQUIRED')
    context={'Allowed_Parents':parents,'Forbidden':frozenset(forbidden_ids),'Labels':dict(source_labels),
             'Role':role,'Scope_ID':scope_id,'Synthetic':synthetic}
    token=FIT_CONTEXT.set(context)
    try:yield context
    finally:FIT_CONTEXT.reset(token)
def guard(X,parent_ids=None,y=None):
    ctx=FIT_CONTEXT.get();need(ctx is not None,'FIT_CONTEXT_REQUIRED')
    need(X.attrs.get('Data_Role') not in ['EXTERNAL','OUTER_HELDOUT','THRESHOLD_HELDOUT'],'EXTERNAL_OR_HELDOUT_ROLE_FIT_FORBIDDEN')
    ids=list(X.index);parent=list(parent_ids if parent_ids is not None else ids)
    need(frozenset(parent) in ctx['Allowed_Parents'],'UNREGISTERED_FITTING_PARENT')
    need(set(ids)<=set(parent) and not set(parent)&ctx['Forbidden'],'FORBIDDEN_EMPLOYEE_IN_FIT')
    if ctx['Synthetic']:need(all(i.startswith('SYN_') for i in ids),'S4_SYNTHETIC_IDS_REQUIRED')
    if y is not None:
        if isinstance(y,pd.Series):need(list(y.index)==ids,'LABEL_INDEX_ALIGNMENT')
        yy=np.asarray(y)
        need(yy.ndim==1 and len(yy)==len(ids) and set(yy.tolist())=={0,1},'BINARY_CLASS_ORIENTATION')
        need(all(i in ctx['Labels'] and int(v)==int(ctx['Labels'][i]) for i,v in zip(ids,yy)),'SOURCE_LABEL_IDENTITY')
    return ctx,parent
def event(stage,ids,parent,**details):
    ctx=FIT_CONTEXT.get();need(ctx is not None,'FIT_CONTEXT_REQUIRED')
    need(set(ids)<=set(parent) and not set(ids)&ctx['Forbidden'],'FORBIDDEN_EMPLOYEE_IN_FIT')
    rec={'Analysis_Label':ANALYSIS_LABEL,'Event_ID':uuid.uuid4().hex,'Stage':stage,
         'Fitting_Role':ctx['Role'],'Parent_Layer_Identity':ctx['Scope_ID'],
         'Training_IDs':list(ids),'Training_IDs_SHA256':ids_hash(ids),'Parent_IDs_SHA256':ids_hash(parent),
         'Forbidden_Overlap_N':len(set(ids)&ctx['Forbidden']),'Synthetic':ctx['Synthetic'],**details}
    EVENTS.append(rec);publish_event(rec);return rec

class SourcePrepared(TransformerMixin,BaseEstimator):
    def __init__(self,family,columns,numeric_columns,marital_mapping,source_domain):
        self.family=family;self.columns=columns;self.numeric_columns=numeric_columns
        self.marital_mapping=marital_mapping;self.source_domain=source_domain
    def clean(self,X):
        ids=checked_frame(X,self.columns)
        out=X.copy(deep=True)
        for c in self.columns:
            if c in self.numeric_columns:
                try:values=pd.to_numeric(out[c].replace('',np.nan),errors='raise').to_numpy(dtype=float)
                except (TypeError,ValueError) as exc:raise ValueError('NUMERIC_VALUE_INVALID:'+c) from exc
                need(not np.isinf(values).any(),'NONFINITE_NUMERIC:'+c)
                if c=='Compensation_Raw_Monthly':need(np.isfinite(values).all(),'INVALID_COMPENSATION')
                out[c]=values
            else:
                values=out[c].astype(object);missing=values.isna()|(values=='')
                need(not any(v=='__MISSING__' for v in values[~missing]),'MISSING_TOKEN_COLLISION:'+c)
                need(all(isinstance(v,str) for v in values[~missing]),'CATEGORICAL_STRING_REQUIRED:'+c)
                if c=='Marital_Status':
                    mapping=dict(self.marital_mapping)
                    need(all(v in mapping for v in values[~missing]),'UNREGISTERED_MARITAL_MAPPING')
                    values=values.map(lambda v:mapping[v] if isinstance(v,str) and v else v)
                out[c]=values.where(~missing,'__MISSING__').astype(object)
        return out
    def fit(self,X,y=None,parent_ids=None,phase='SOURCE_PREPROCESS'):
        ids=checked_frame(X,self.columns);ctx,parent=guard(X,parent_ids)
        need(RANK_CLASS is not None,'RELEASED_RANK_NOT_CONFIGURED')
        clean=self.clean(X)
        for c in self.columns:
            if c in self.numeric_columns:
                need(not np.isnan(clean[c].to_numpy(float)).all(),'ALL_MISSING_TRAINING_PREDICTOR:'+c)
            else:need(not (clean[c]=='__MISSING__').all(),'ALL_MISSING_TRAINING_PREDICTOR:'+c)
        self.rank_=RANK_CLASS().fit(clean['Compensation_Raw_Monthly'].to_numpy(float),ids)
        represented=clean.copy();represented['Compensation_Raw_Monthly']=self.rank_.transform(clean['Compensation_Raw_Monthly'])
        self.medians_={c:float(np.nanmedian(represented[c].to_numpy(float))) for c in self.numeric_columns}
        self.category_seen_={c:sorted(represented[c].unique().tolist()) for c in self.columns if c not in self.numeric_columns}
        self.category_maps_={c:{v:i for i,v in enumerate(values)} for c,values in self.category_seen_.items()} if self.family=='LG' else {}
        self.output_columns_=tuple('Compensation_Source_Rank' if c=='Compensation_Raw_Monthly' else c for c in self.columns)
        self.cat_indices_=tuple(i for i,c in enumerate(self.columns) if c not in self.numeric_columns)
        expected=(1,2) if len(self.columns)==4 else (1,2,4,5)
        need(self.cat_indices_==expected,'CATEGORICAL_INDEX_MISMATCH')
        self.feature_names_in_=np.array(self.columns,object);self.n_features_in_=len(self.columns)
        self.training_ids_hash_=ids_hash(ids)
        event(phase,ids,parent,Family=self.family,Source_Domain=self.source_domain,
              Configuration='STRICT' if len(self.columns)==4 else 'EXPANDED',State_SHA256=digest(self.state()),Learned_Category_Source='TRAINING_SUBSET_ONLY')
        return self
    def transform(self,X):
        check_is_fitted(self,'rank_');clean=self.clean(X);out=pd.DataFrame(index=X.index.copy())
        for c in self.columns:
            name='Compensation_Source_Rank' if c=='Compensation_Raw_Monthly' else c
            if c in self.numeric_columns:
                values=self.rank_.transform(clean[c]) if c=='Compensation_Raw_Monthly' else clean[c].to_numpy(float)
                out[name]=np.where(np.isnan(values),self.medians_[c],values)
            elif self.family=='CB':out[name]=clean[c].astype(object)
            else:out[name]=clean[c].map(self.category_maps_[c]).fillna(-1).astype(np.int32)
        need(tuple(out.columns)==self.output_columns_ and list(out.index)==list(X.index),'TRANSFORM_ALIGNMENT')
        out.attrs['Source_Domain']=self.source_domain
        return out
    def get_feature_names_out(self,input_features=None):
        check_is_fitted(self,'rank_');return np.array(self.output_columns_,object)
    def state(self):
        check_is_fitted(self,'rank_')
        return {'Family':self.family,'Source_Domain':self.source_domain,'Input_Order':list(self.columns),
                'Output_Order':list(self.output_columns_),'Categorical_Indices':list(self.cat_indices_),
                'Medians':self.medians_,'Rank':self.rank_.state(),'Category_Seen':self.category_seen_,
                'Category_Maps':self.category_maps_,'Training_IDs_SHA256':self.training_ids_hash_,
                'Scaling':'NONE','Missing_Token':'__MISSING__','Unknown_Policy':'NATIVE_STRINGS' if self.family=='CB' else 'SOURCE_MAP_UNKNOWN_NEGATIVE_ONE'}

class _CaptureLogger:
    def __init__(self):self.messages=[]
    def info(self,message):self.messages.append({'Level':'INFO','Message':str(message)})
    def warning(self,message):self.messages.append({'Level':'WARNING','Message':str(message)})

def train_tree(family,params,Z,y,cat_indices,phase,seed,weighting,validation=None):
    ctx,parent=guard(Z,parent_ids=getattr(Z,'attrs',{}).get('Permitted_Parent_IDs',list(Z.index)),y=y)
    # Z holds transformed columns; guard uses identity/membership, not a new fit.
    ids=list(Z.index);validation_ids=list(validation[0].index) if validation is not None else []
    need(not set(ids)&set(validation_ids),'STOPPING_TRAIN_VALIDATION_OVERLAP')
    if validation is not None:need(not set(validation_ids)&ctx['Forbidden'],'FORBIDDEN_STOPPING_VALIDATION')
    record=event(phase,ids,parent,Family=family,Model_Fit_Attempt=True,Model_Fit_Success=False,Native_Fit_Completed=False,Model_Seed=int(seed),Configuration='STRICT' if Z.shape[1]==4 else 'EXPANDED',Source_Domain=Z.attrs.get('Source_Domain'),
                 Stopping_Validation_IDs=validation_ids,Parameters=copy.deepcopy(params),Weighting=weighting)
    native_logs=[];caught=[];sample_weights=None
    try:
        with warnings.catch_warnings(record=True) as warnings_seen,threadpool_limits(1):
            warnings.simplefilter('always')
            if family=='CB':
                from catboost import CatBoostClassifier
                pp={**params,'random_seed':int(seed),'cat_features':list(cat_indices),
                    'auto_class_weights':'Balanced' if weighting=='Balanced' else None}
                model=CatBoostClassifier(**pp)
                unit_weights=np.ones(len(y),float)
                record.update(Base_Object_Weights='EXPLICIT_UNIT_VECTOR',Base_Object_Weight_Sum=float(unit_weights.sum()),Base_Object_Weight_Count=len(unit_weights),Metric_Syntax='Logloss:use_weights=false' if validation is not None else 'No validation metric')
                if validation is not None:
                    model.fit(Z,np.asarray(y,int),sample_weight=unit_weights,eval_set=(validation[0],np.asarray(validation[1],int)),verbose=False)
                else:model.fit(Z,np.asarray(y,int),sample_weight=unit_weights,verbose=False)
            else:
                import lightgbm as lgb
                pp={**params,'random_state':int(seed),'class_weight':None}
                model=lgb.LGBMClassifier(**pp)
                if weighting=='Balanced':
                    yy=np.asarray(y,int);counts=np.bincount(yy,minlength=2);sample_weights=np.array([len(yy)/(2*counts[v]) for v in yy],float)
                logger=_CaptureLogger();old=lgb.basic._LOGGER
                old_info=getattr(lgb.basic,'_INFO_METHOD_NAME','info');old_warning=getattr(lgb.basic,'_WARNING_METHOD_NAME','warning')
                lgb.register_logger(logger)
                try:
                    kwargs={'categorical_feature':list(cat_indices),'sample_weight':sample_weights}
                    if validation is not None:
                        kwargs.update(eval_set=[(validation[0],np.asarray(validation[1],int))],
                            eval_sample_weight=[np.ones(len(validation[1]),float)],
                            eval_metric='binary_logloss',
                            callbacks=[lgb.early_stopping(50,first_metric_only=True,min_delta=0.0,verbose=False)])
                    model.fit(Z,np.asarray(y,int),**kwargs)
                finally:lgb.register_logger(old,info_method_name=old_info,warning_method_name=old_warning)
                native_logs=logger.messages
            record['Native_Fit_Completed']=True
            caught=[{'Category':w.category.__name__,'Message':str(w.message)} for w in warnings_seen]
        need(list(model.classes_)==[0,1],'BASE_MODEL_CLASS_ORIENTATION')
        if family=='CB':
            requested=int(params['iterations']);actual=int(model.tree_count_);raw_best=model.get_best_iteration();best=int(raw_best) if raw_best is not None else None
            if validation is not None:
                need(best is not None and best>=0 and actual==best+1 and actual<=requested,'CB_BEST_MODEL_TREE_COUNT')
                selected=best+1;resolution='BEST_MODEL_FROM_PERMITTED_STOPPING_SET'
            else:
                need(actual==requested,'CB_FIXED_REFIT_TREE_COUNT');selected=requested;resolution='VERIFIED_FIXED_TREE_COUNT'
            audit={'Requested_Iterations':requested,'Best_Iteration_Zero_Based':best,'Selected_Iterations':selected,
                   'Actual_Iterations':actual,'Saved_Tree_Count':actual,'Use_Best_Model':bool(params['use_best_model']),
                   'Resolution':resolution,'Prediction_Iteration_Count':actual,
                   'Effective_Class_Weights':model.get_all_params().get('class_weights')}
        else:
            requested=int(params['n_estimators']);booster=model.booster_
            actual=int(booster.current_iteration());trees=int(booster.num_trees());per=int(booster.num_model_per_iteration())
            need(actual>0 and actual==int(model.n_estimators_) and trees==actual*per and per==1 and actual<=requested,'LG_ITERATION_INTERFACE_INCONSISTENCY')
            leaves=[int(t['num_leaves']) for t in booster.dump_model()['tree_info']]
            best=int(model.best_iteration_ or 0)
            if validation is not None:
                need(best>0 and best<=requested,'LG_POSITIVE_SELECTED_BEST_ITERATION_REQUIRED')
                selected=best;resolution='PERMITTED_STOPPING_SELECTION'
            else:
                selected=requested
                if actual<requested:
                    explained=any('no more leaves that meet the split requirements' in x['Message'].lower() for x in native_logs)
                    need(explained and len(leaves)==trees and all(n>=1 for n in leaves),'LG_UNEXPLAINED_ITERATION_DISCREPANCY')
                    resolution='EXPLAINED_NATIVE_NO_FURTHER_VALID_SPLIT_TERMINATION'
                else:resolution='VERIFIED_REQUESTED_COUNT_WITH_CONSISTENT_NATIVE_STATE'
            audit={'Requested_Iterations':requested,'Best_Iteration':best,'Selected_Iterations':selected,
                   'Actual_Iterations':actual,'Saved_Tree_Count':trees,'Models_Per_Iteration':per,
                   'Leaf_Counts':leaves,'Resolution':resolution,'Prediction_Iteration_Count':actual,
                   'Training_Sample_Weights':None if sample_weights is None else sample_weights.tolist(),
                   'Class_Weight_Parameter':model.get_params()['class_weight'],'Validation_Weights':'ONES_UNWEIGHTED'}
        record.update(Model_Fit_Success=True,Iteration_Audit=audit,Warnings=caught,Native_Logs=native_logs)
        publish_event(record)
        return model,audit,record
    except Exception as exc:
        caught=[{'Category':w.category.__name__,'Message':str(w.message)} for w in locals().get('warnings_seen',[])]
        if family=='LG' and 'logger' in locals():native_logs=logger.messages
        record.update(Failure_Reason=str(exc),Warnings=caught,Native_Logs=native_logs);publish_event(record);raise

class NonlinearProcedure(ClassifierMixin,BaseEstimator):
    def __init__(self,family,columns,numeric_columns,marital_mapping,source_domain,fixed_params,fixture_params,
                 stopping_plan,seed=73119,weighting=None,fit_mode='PILOT_REFIT'):
        self.family=family;self.columns=columns;self.numeric_columns=numeric_columns;self.marital_mapping=marital_mapping
        self.source_domain=source_domain;self.fixed_params=fixed_params;self.fixture_params=fixture_params
        self.stopping_plan=stopping_plan;self.seed=seed;self.weighting=weighting;self.fit_mode=fit_mode
    def _preprocessor(self):
        return SourcePrepared(self.family,self.columns,self.numeric_columns,self.marital_mapping,self.source_domain)
    def _params(self,k,pilot):
        p={**dict(self.fixed_params),**dict(self.fixture_params)}
        if self.family=='CB':
            p.update(iterations=int(k),use_best_model=bool(pilot))
            if pilot:p.update(eval_metric='Logloss:use_weights=false',od_type='Iter',od_wait=50)
            else:
                for key in ['od_type','od_wait','early_stopping_rounds']:p.pop(key,None)
        else:p.update(n_estimators=int(k))
        return p
    def fit(self,X,y,eval_set=None):
        ids=checked_frame(X,self.columns);ctx,parent=guard(X,y=y)
        need(self.family in ['CB','LG'] and self.weighting in [None,'Balanced'],'UNREGISTERED_FAMILY_OR_WEIGHTING')
        cap=int(dict(self.fixture_params)['iterations' if self.family=='CB' else 'n_estimators'])
        self.n_features_in_=len(self.columns);self.feature_names_in_=np.array(self.columns,object)
        if self.fit_mode=='CANDIDATE':
            need(eval_set is not None and len(eval_set)==1,'CANDIDATE_PERMITTED_VALIDATION_REQUIRED')
            V,vy=eval_set[0];checked_frame(V,self.columns)
            need(set(V.index)<=set(ctx['Labels']) and not set(V.index)&ctx['Forbidden'],'FORBIDDEN_STOPPING_VALIDATION')
            need(not set(ids)&set(V.index),'STOPPING_TRAIN_VALIDATION_OVERLAP')
            need(all(int(v)==int(ctx['Labels'][i]) for i,v in zip(V.index,np.asarray(vy))),'STOPPING_LABEL_IDENTITY')
            self.preprocess_=self._preprocessor().fit(X,parent_ids=ids,phase='CANDIDATE_PREPROCESS')
            Z=self.preprocess_.transform(X);Z.attrs['Permitted_Parent_IDs']=ids
            W=self.preprocess_.transform(V)
            self.model_,self.iteration_audit_,_=train_tree(self.family,self._params(cap,True),Z,y,self.preprocess_.cat_indices_,'CANDIDATE_MODEL',self.seed,self.weighting,(W,vy))
            self.pilot_state_=None
        else:
            need(self.fit_mode=='PILOT_REFIT' and eval_set is None,'UNREGISTERED_FIT_MODE_OR_EXTERNAL_EVAL_SET')
            plan={p[0]:(tuple(p[1]),tuple(p[2])) for p in self.stopping_plan}
            key=digest(sorted(ids));need(key in plan,'REGISTERED_STOPPING_MEMBERSHIP_REQUIRED')
            bfit,bstop=plan[key]
            need(set(bfit).isdisjoint(bstop) and set(bfit)|set(bstop)==set(ids),'STOPPING_MEMBERSHIP_PARTITION')
            byid={i:int(v) for i,v in zip(ids,np.asarray(y))}
            for label in [0,1]:
                total=sum(v==label for v in byid.values());nstop=sum(byid[i]==label for i in bstop)
                need(nstop==max(2,math.ceil(.2*total)) and sum(byid[i]==label for i in bfit)>=2,'STOPPING_CLASS_ALLOCATION')
            B=X.loc[list(bfit)];S=X.loc[list(bstop)];by=np.array([byid[i] for i in bfit],int);sy=np.array([byid[i] for i in bstop],int)
            pilot=self._preprocessor().fit(B,parent_ids=ids,phase='PILOT_PREPROCESS')
            Z=pilot.transform(B);Z.attrs['Permitted_Parent_IDs']=ids;W=pilot.transform(S)
            _,pa,_=train_tree(self.family,self._params(cap,True),Z,by,pilot.cat_indices_,'PILOT_MODEL',self.seed,self.weighting,(W,sy))
            self.pilot_state_={'Preprocessing':pilot.state(),'Iteration_Audit':pa,'Pilot_Fitted_Object_Discarded':True,
                               'Pilot_Training_IDs_SHA256':ids_hash(bfit),'Pilot_Stop_IDs_SHA256':ids_hash(bstop)}
            k=pa['Selected_Iterations']
            self.preprocess_=self._preprocessor().fit(X,parent_ids=ids,phase='FIXED_REFIT_PREPROCESS')
            need(self.preprocess_ is not pilot,'PILOT_PREPROCESSOR_REUSED')
            Z=self.preprocess_.transform(X);Z.attrs['Permitted_Parent_IDs']=ids
            self.model_,self.iteration_audit_,_=train_tree(self.family,self._params(k,False),Z,y,self.preprocess_.cat_indices_,'FIXED_REFIT_MODEL',self.seed,self.weighting)
        self.classes_=np.array([0,1]);self.fitted_state_sha256_=digest(self.preprocess_.state())
        return self
    def decision_function(self,X):
        check_is_fitted(self,'model_');Z=self.preprocess_.transform(X);n=self.iteration_audit_['Prediction_Iteration_Count']
        if self.family=='CB':out=self.model_.predict(Z,prediction_type='RawFormulaVal',ntree_end=n)
        else:out=self.model_.predict(Z,raw_score=True,num_iteration=n)
        out=np.asarray(out,float).reshape(-1);need(np.isfinite(out).all(),'INVALID_MARGIN');return out
    def predict_proba(self,X):
        check_is_fitted(self,'model_');Z=self.preprocess_.transform(X);n=self.iteration_audit_['Prediction_Iteration_Count']
        p=self.model_.predict_proba(Z,ntree_end=n) if self.family=='CB' else self.model_.predict_proba(Z,num_iteration=n)
        p=np.asarray(p,float);need(p.shape==(len(X),2) and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'INVALID_PROBABILITIES')
        need(np.allclose(p.sum(axis=1),1.,rtol=0,atol=1e-12),'PROBABILITY_ROW_SUM');return p
    def predict(self,X):return self.classes_[(self.predict_proba(X)[:,1]>=.5).astype(int)]

class AuditedSigmoidCV(CalibratedClassifierCV):
    """Same sklearn sigmoid ensemble=False procedure, with fit-membership logging."""
    def __init__(self,estimator,cv,n_jobs=1,method='sigmoid',ensemble=False):
        super().__init__(estimator=estimator,method=method,cv=cv,n_jobs=n_jobs,ensemble=ensemble)
    def fit(self,X,y,sample_weight=None,**fit_params):
        ctx,parent=guard(X,y=y)
        need(self.ensemble is False and self.method=='sigmoid' and self.n_jobs==1 and sample_weight is None,'CALIBRATION_PROTOCOL_MISMATCH')
        original=_cal._SigmoidCalibration.fit
        captured=[]
        expected=np.asarray(y,int);ordered_ids=list(X.index)
        def traced(sig,values,labels,sample_weight=None):
            need(len(values)==len(ordered_ids) and np.array_equal(np.asarray(labels,int),expected),'CALIBRATOR_LABEL_ALIGNMENT')
            need(sample_weight is None,'CALIBRATOR_WEIGHTING_FORBIDDEN')
            captured.append(event('CALIBRATOR_FIT',ordered_ids,parent,Family=self.estimator.family,
                                  Raw_Margin_N=len(values),Calibrator_Weights='NONE',Synthetic_Actual_Labels_Checked=True,
                                  Calibrator_Fit_Attempt=True,Calibrator_Fit_Completed=False))
            try:
                result=original(sig,values,labels,sample_weight=sample_weight)
                captured[-1]['Calibrator_Fit_Completed']=True
                publish_event(captured[-1])
                return result
            except Exception as exc:
                captured[-1]['Failure_Reason']=str(exc);publish_event(captured[-1]);raise
        _cal._SigmoidCalibration.fit=traced
        try:
            with threadpool_limits(1):result=super().fit(X,y,sample_weight=None,**fit_params)
        finally:_cal._SigmoidCalibration.fit=original
        need(len(captured)==1 and len(self.calibrated_classifiers_)==1 and list(self.classes_)==[0,1],'CALIBRATOR_EXECUTION_COUNT_OR_ORIENTATION')
        self.calibrator_fit_evidence_=captured[0]
        return result

def raw_final_estimator(calibrated):
    need(calibrated.ensemble is False and len(calibrated.calibrated_classifiers_)==1,'RAW_BASE_LINKAGE')
    return calibrated.calibrated_classifiers_[0].estimator
