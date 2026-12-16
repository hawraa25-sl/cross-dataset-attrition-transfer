"""Versioned Phase4 repair: separate domain ranks, one source-fitted preprocessor.

No predictive estimator is defined or fitted. Configure the separately verified
source-rank class before using source_rank. Transductive references contain only
(Row_ID, monthly pay) pairs, in separately named domain tuples; never labels.
"""
import hashlib,json,importlib.util,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator,TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler,OneHotEncoder

RANK_CLASS=None
NUMERIC_ORDER=['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']
CAT_ORDER=['Sex_Gender','Marital_Status','Department_Common','Job_Role_Position_Common']
MODEL_PAY={'source_rank':'Compensation_Source_Rank','raw':'Compensation_Raw_Monthly','transductive':'Compensation_Within_Domain_Percentile'}

def require(ok,reason):
    if not ok:raise ValueError(reason)

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def configure_verified_source_rank(path,sha256):
    b=Path(path).read_bytes();require(hashlib.sha256(b).hexdigest()==sha256,'Source-rank code hash mismatch')
    name='step5_verified_rank_'+sha256[:16];spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
    try:spec.loader.exec_module(module)
    finally:sys.dont_write_bytecode=old
    global RANK_CLASS
    RANK_CLASS=module.SourceTrainingRank

def validated_references(reference_maps,reference_mode):
    require(reference_mode in ['REGISTERED_COMPLETE_DOMAIN','SYNTHETIC_ONLY'],'Unknown reference mode')
    require(isinstance(reference_maps,(tuple,list)) and len(reference_maps)==2,'Exactly two separate domain reference maps required')
    domains={};membership={};percentiles={};values={};meta={}
    for entry in reference_maps:
        require(isinstance(entry,(tuple,list)) and len(entry)==2,'Domain reference must be a (domain, pairs) record')
        domain,pairs=entry;require(domain in ['IBM','HR'] and domain not in domains,'Unknown or duplicate reference domain')
        require(isinstance(pairs,(tuple,list)) and len(pairs)>=2,'Reference requires at least two observations')
        if reference_mode=='REGISTERED_COMPLETE_DOMAIN':require(len(pairs)==(1470 if domain=='IBM' else 311),'Registered complete-domain reference count mismatch')
        ids=[];pay=[]
        for pair in pairs:
            require(isinstance(pair,(tuple,list)) and len(pair)==2,'Only (Row_ID, pay) pairs allowed; labels/extra fields prohibited')
            row,value=pair;require(isinstance(row,str) and row.strip() and row==row.strip(),'Missing/invalid reference Row_ID')
            require(row.startswith('SYN_') if reference_mode=='SYNTHETIC_ONLY' else row.startswith(domain+'_ROW_'),'Reference ID does not belong to declared domain/mode')
            require(row not in membership,'Ambiguous or duplicated reference membership: '+row)
            require(value is not None and not isinstance(value,(bool,np.bool_)),'Missing/boolean compensation')
            try:v=float(value)
            except (TypeError,ValueError,OverflowError) as exc:raise ValueError('Invalid reference compensation') from exc
            require(np.isfinite(v),'Nonfinite reference compensation')
            membership[row]=domain;ids.append(row);pay.append(v);values[row]=v
        ranks=pd.Series(pay).rank(method='average').to_numpy()
        pct=(ranks-.5)/len(pay) # Compute EACH domain independently. Never concatenate ranks.
        percentiles.update(zip(ids,pct.tolist()));domains[domain]=tuple(zip(ids,pay))
        meta[domain]={'N':len(ids),'Reference_IDs_SHA256':digest(ids),'Reference_ID_Pay_SHA256':digest(sorted(zip(ids,pay))),
            'Percentile_Map_SHA256':digest(sorted(zip(ids,pct.tolist()))),'Formula':'(midrank-0.5)/N'}
    require(set(domains)=={'IBM','HR'},'Both IBM and HR references required')
    return domains,membership,percentiles,values,meta

class DomainAwarePreparedFeatures(TransformerMixin,BaseEstimator):
    def __init__(self,columns,representation='source_rank',source_domain=None,reference_maps=(),reference_mode='REGISTERED_COMPLETE_DOMAIN'):
        self.columns=columns;self.representation=representation;self.source_domain=source_domain
        self.reference_maps=reference_maps;self.reference_mode=reference_mode

    def clean(self,X,training):
        require(isinstance(X,pd.DataFrame),'DataFrame with verified Row_ID index required')
        require(list(X.columns)==list(self.columns),'Feature schema/order mismatch; IDs/targets/helpers must be outside X')
        require(X.index.is_unique and not X.index.isna().any() and all(isinstance(v,str) and v.strip() and v==v.strip() for v in X.index),'Invalid or duplicate row identifiers')
        out=X.copy()
        for c in self.columns:
            missing=out[c].isna()|out[c].eq('')
            if training:require(not missing.all(),'Required predictor entirely missing; STOP '+c)
            if c in NUMERIC_ORDER:
                out[c]=pd.to_numeric(out[c].where(~missing,np.nan),errors='raise')
                require(not np.isinf(out[c].to_numpy(float)).any(),'Nonfinite numerical predictor '+c)
                if c=='Compensation_Raw_Monthly':require(np.isfinite(out[c].to_numpy(float)).all(),'Invalid compensation; never imputed')
            else:
                require(not out[c].eq('__MISSING__').any(),'Literal __MISSING__ collision '+c)
                out[c]=out[c].where(~missing,'__MISSING__').astype(str)
        return out

    def represent(self,x):
        out=x.copy()
        if self.representation=='source_rank':out['Compensation_Raw_Monthly']=self.rank_.transform(x.Compensation_Raw_Monthly)
        elif self.representation=='transductive':
            require(hasattr(self,'_domain_membership_'),'Fit the source preprocessor first')
            require(set(x.index)<=set(self._domain_membership_),'Row_ID missing from registered domain references')
            for i in x.index:
                # Phase3 accepted equivalent CSV serialization at this tolerance.
                # Use the pinned reference value for rank identity; do not rewrite X.
                require(np.isclose(float(x.loc[i,'Compensation_Raw_Monthly']),self._reference_values_[i],rtol=1e-12,atol=1e-12),'Reference compensation mismatch for '+i)
            out['Compensation_Raw_Monthly']=[self._domain_percentiles_[i] for i in x.index]
        else:require(self.representation=='raw','Unknown compensation representation')
        return out.rename(columns={'Compensation_Raw_Monthly':MODEL_PAY[self.representation]})

    def fit(self,X,y=None):
        require(not hasattr(self,'ct_'),'Already fitted; clone/new instance for each source-training layer')
        require(self.representation in MODEL_PAY,'Unknown representation')
        require(list(self.columns)==[c for c in ['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'] if c in self.columns] and 'Compensation_Raw_Monthly' in self.columns,'Noncanonical ingredient columns')
        x=self.clean(X,True)
        if self.representation=='source_rank':
            require(RANK_CLASS is not None,'Configure the hash-verified source-rank class')
            require(not self.reference_maps,'Principal source-rank branch cannot receive external/domain reference populations')
            self.rank_=RANK_CLASS().fit(x.Compensation_Raw_Monthly,list(x.index))
        elif self.representation=='transductive':
            require(self.source_domain in ['IBM','HR'],'Explicit source domain required')
            refs,membership,pct,values,meta=validated_references(self.reference_maps,self.reference_mode)
            require(all(membership.get(i)==self.source_domain for i in x.index),'Source fit includes unknown or external-domain IDs')
            self._reference_snapshot_=refs;self._domain_membership_=membership
            self._domain_percentiles_=pct;self._reference_values_=values;self.reference_metadata_=meta
        else:require(not self.reference_maps,'Raw branch does not use distribution references')
        x=self.represent(x);comp=MODEL_PAY[self.representation]
        self.model_columns_=[comp if c=='Compensation_Raw_Monthly' else c for c in self.columns]
        self.num_=[comp if c=='Compensation_Raw_Monthly' else c for c in NUMERIC_ORDER if c in self.columns]
        self.cat_=[c for c in CAT_ORDER if c in self.columns]
        self.ct_=ColumnTransformer([('numeric',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler(with_mean=True,with_std=True))]),self.num_),
            ('categorical',OneHotEncoder(handle_unknown='ignore',sparse_output=True,drop=None,categories='auto'),self.cat_)],remainder='drop',sparse_threshold=1.)
        self.ct_.fit(x);self.train_ids_=list(X.index)
        return self

    def transform(self,X):return self.ct_.transform(self.represent(self.clean(X,False)))

    def preprocessing_state(self):
        require(hasattr(self,'ct_'),'Not fitted')
        n=self.ct_.named_transformers_['numeric'];c=self.ct_.named_transformers_['categorical']
        return {'Canonical_Input_Columns':list(self.columns),'Model_Columns':self.model_columns_,'Numeric_Order':self.num_,'Categorical_Order':self.cat_,
            'Medians':n.named_steps['impute'].statistics_.tolist() if self.num_ else [],'Mean':n.named_steps['scale'].mean_.tolist() if self.num_ else [],
            'Scale':n.named_steps['scale'].scale_.tolist() if self.num_ else [],'Categories':[v.tolist() for v in c.categories_] if self.cat_ else [],
            'Train_IDs':self.train_ids_,'Representation':self.representation}

    def state(self):
        state=self.preprocessing_state();state.update(Source_Domain=self.source_domain,
            References=getattr(self,'reference_metadata_',None),Rank=self.rank_.state() if self.representation=='source_rank' else None)
        return state

    def route_audit(self,X):
        x=self.clean(X,False);r=self.represent(x)
        require(self.representation=='transductive','Route audit only applies to transductive branch')
        return [{'Row_ID':i,'Domain':self._domain_membership_[i],'Percentile':float(r.loc[i,'Compensation_Within_Domain_Percentile'])} for i in X.index]

def read_registered_reference_pairs(registered_references):
    """Verify and read raw reference pairs only; does not fit percentile states."""
    maps=[]
    for domain in ['IBM','HR']:
        pin=registered_references[domain];p=Path(pin['Path'])
        require(hashlib.sha256(p.read_bytes()).hexdigest()==pin['SHA256'],'Reference input changed '+domain)
        x=pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig')
        require(len(x)==pin['N'] and digest(x.Row_ID.tolist())==pin['Ordered_Row_ID_SHA256'],'Reference row identity changed '+domain)
        # Match the recorded canonical float conversion exactly. pd.to_numeric
        # can select a different last-bit decimal conversion for some CSV values.
        pairs=tuple(zip(x.Row_ID.tolist(),x.Compensation_Raw_Monthly.map(float).tolist()))
        require(digest(sorted(pairs))==pin['Row_ID_Pay_Pairs_SHA256'],'Reference pay identity changed '+domain)
        maps.append((domain,pairs))
    return tuple(maps)

def reference_maps_from_binding(binding_path):
    """Later modeling helper: only released, hash-pinned complete references.

    Returns immutable raw reference pairs. No percentile state is fitted here.
    The model class computes two independent fixed maps at source fit.
    """
    binding=json.loads(Path(binding_path).read_bytes())
    require(binding['Status']=='RELEASED_PHASE4_REPAIR','Implementation not released by all mandatory checks')
    return read_registered_reference_pairs(binding['Registered_References'])
