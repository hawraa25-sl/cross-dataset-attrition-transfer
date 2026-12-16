"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S5 planned seed-routing adapter. No fit is executed in S5.
S6 MUST test clone/calibration/stopping integration before substantive use.
"""
import hashlib,json,sys,importlib.util
from pathlib import Path
from sklearn.base import BaseEstimator,ClassifierMixin
S4=None
def configure_tested_s4(path,sha256,rank_path,rank_sha256):
    global S4
    b=Path(path).read_bytes()
    if hashlib.sha256(b).hexdigest()!=sha256:raise ValueError('Tested S4 code identity differs')
    key='supp_s4_impl_'+sha256[:16]
    if key in sys.modules:S4=sys.modules[key]
    else:
        spec=importlib.util.spec_from_file_location(key,path);S4=importlib.util.module_from_spec(spec);sys.modules[key]=S4
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:spec.loader.exec_module(S4)
        finally:sys.dont_write_bytecode=old
    S4.configure_rank(rank_path,rank_sha256)
    return S4

class SeedRoutedProcedure(ClassifierMixin,BaseEstimator):
    def __init__(self,family,columns,numeric_columns,marital_mapping,source_domain,fixed_params,parameters,
                 stopping_plan,seed_routes,weighting=None,fit_mode='PILOT_REFIT'):
        self.family=family;self.columns=columns;self.numeric_columns=numeric_columns;self.marital_mapping=marital_mapping
        self.source_domain=source_domain;self.fixed_params=fixed_params;self.parameters=parameters
        self.stopping_plan=stopping_plan;self.seed_routes=seed_routes;self.weighting=weighting;self.fit_mode=fit_mode
    def fit(self,X,y,eval_set=None):
        if S4 is None:raise ValueError('Hash-verified S4 module must be configured first')
        key=S4.digest(sorted(str(i) for i in X.index))
        choices=[(parent,seed) for parent,seed in self.seed_routes if parent==key]
        if len(choices)!=1:raise ValueError('Missing/ambiguous seed route for actual permitted training employees')
        seed=int(choices[0][1])
        base=S4.NonlinearProcedure(
            family=self.family,columns=self.columns,numeric_columns=self.numeric_columns,marital_mapping=self.marital_mapping,
            source_domain=self.source_domain,fixed_params=self.fixed_params,fixture_params=self.parameters,
            stopping_plan=self.stopping_plan,seed=seed,weighting=self.weighting,fit_mode=self.fit_mode)
        base.fit(X,y,eval_set=eval_set)
        self.procedure_=base;self.classes_=base.classes_;self.n_features_in_=base.n_features_in_
        self.feature_names_in_=base.feature_names_in_;self.preprocess_=base.preprocess_;self.model_=base.model_
        self.iteration_audit_=base.iteration_audit_;self.fitted_state_sha256_=base.fitted_state_sha256_
        self.pilot_state_=base.pilot_state_;self.actual_model_seed_=seed
        return self
    def decision_function(self,X):return self.procedure_.decision_function(X)
    def predict_proba(self,X):return self.procedure_.predict_proba(X)
    def predict(self,X):return self.procedure_.predict(X)

def materialize_checkpoint_identity(planned_identity,frozen_spec_pin,selected_candidate,state_bindings):
    required=['Preprocessing_State_SHA256','Model_State_SHA256','Memberships_SHA256','Prediction_Record_Identity']
    if not all(state_bindings.get(k) for k in required):raise ValueError('Actual fitting/state/prediction bindings are incomplete')
    if not selected_candidate or selected_candidate.get('Candidate_ID','').startswith('PENDING'):raise ValueError('Actual source-selected candidate is required')
    for pin in [frozen_spec_pin]:
        if not Path(pin['Path']).is_file() or hashlib.sha256(Path(pin['Path']).read_bytes()).hexdigest()!=pin['SHA256']:
            raise ValueError('Final frozen specification identity differs')
    record={'Planned_Identity':planned_identity,'Final_Frozen_Specification':frozen_spec_pin,'Actual_Source_Selected_Candidate':selected_candidate,
            'Actual_State_And_Prediction_Bindings':state_bindings}
    record['Complete_Checkpoint_Identity_SHA256']=hashlib.sha256(json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return record

def build_registered_calibrator(unit,selected_catalog_row,parent_ids,inherited_three_fold_splits,
                                route_records,stopping_records,source_policy):
    """Construct only; caller must pass S6 before any substantive fit.
    No fold generation, candidate choice, model fitting or threshold selection occurs here.
    """
    if S4 is None:raise ValueError('Configure the exact tested S4 module first')
    if unit['Configuration'] not in ['STRICT','EXPANDED']:raise ValueError('Unregistered feature configuration')
    family=unit['Family_Code'];domain=unit['Source_Domain']
    if selected_catalog_row['Family']!=family or selected_catalog_row['Source_Domain']!=domain:
        raise ValueError('Selected candidate has incompatible family/domain')
    if len(inherited_three_fold_splits)!=3:raise ValueError('Exact three inherited calibration folds required')
    index={i:j for j,i in enumerate(parent_ids)}
    if len(index)!=len(parent_ids):raise ValueError('Duplicate calibration parent IDs')
    cv=[];seen=[];actual_parents=[]
    import numpy as np
    for record in sorted(inherited_three_fold_splits,key=lambda r:r['Fold_Zero_Based']):
        tr,va=record['Train_IDs'],record['Validation_IDs']
        if record['Parent_IDs']!=list(parent_ids) or set(tr)&set(va) or set(tr)|set(va)!=set(parent_ids):
            raise ValueError('Inherited calibration memberships do not partition the actual parent')
        cv.append((np.asarray([index[i] for i in tr],int),np.asarray([index[i] for i in va],int)))
        seen+=va;actual_parents.append(S4.digest(sorted(tr)))
    if sorted(seen)!=sorted(parent_ids):raise ValueError('Calibration validation coverage is not exactly once')
    actual_parents.append(S4.digest(sorted(parent_ids)))
    route_keys=[r['Parent_Set_SHA256_S4'] for r in route_records]
    if len(route_keys)!=4 or set(route_keys)!=set(actual_parents):raise ValueError('Seed routes do not match actual four calibration base-fitting parents')
    routes=tuple((r['Parent_Set_SHA256_S4'],int(r['Seed'])) for r in route_records)
    stops={r['Stopping_ID']:r for r in stopping_records}
    plans=[]
    for r in route_records:
        p=stops[r['Stopping_ID']]
        if p['Parent_Set_SHA256_S4']!=r['Parent_Set_SHA256_S4']:raise ValueError('Stopping plan has incompatible base parent')
        plans.append((p['Parent_Set_SHA256_S4'],tuple(p['Pilot_Training_IDs']),tuple(p['Stopping_Validation_IDs'])))
    features=source_policy[unit['Configuration']]
    parameters=json.loads(selected_catalog_row['Parameters_JSON'])
    parameters.pop('class_weight',None);parameters.pop('auto_class_weights',None)
    # Actual selected scientific caps/parameters are used. Never inherit S4's tiny Synthetic_Parameters.
    base=SeedRoutedProcedure(
        family=family,columns=tuple(features['Columns']),numeric_columns=tuple(features['Numeric_Columns']),
        marital_mapping=tuple(tuple(p) for p in source_policy['Marital_Mappings'][domain]),source_domain=domain,
        fixed_params=tuple(source_policy['Fixed_Parameters'][family].items()),parameters=tuple(parameters.items()),
        stopping_plan=tuple(plans),seed_routes=routes,weighting=None if selected_catalog_row['Weighting']=='None' else 'Balanced')
    return S4.AuditedSigmoidCV(estimator=base,cv=cv,n_jobs=1,method='sigmoid',ensemble=False)
