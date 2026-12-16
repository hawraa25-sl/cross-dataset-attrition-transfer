"""Versioned compensation-only adaptation of the released S4 preprocessing.
Numeric imputation and native-category handling remain in the original source-fit methods.
"""
import ast,copy,hashlib,json
import numpy as np
import pandas as pd
CONFIG=None

def need(ok,msg):
 if not ok:raise ValueError(msg)
def compact(o):return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

class CompensationAdapter:
 def __init__(self):
  need(CONFIG is not None,'Configure a verified compensation branch before fitting');self.config=copy.deepcopy(CONFIG)
 def fit(self,values,ids):
  a=np.asarray(values,float);need(len(a)==len(ids)>0 and len(set(ids))==len(ids) and np.isfinite(a).all() and (a>0).all(),'Invalid compensation fitting values or IDs');c=self.config;self.representation=c['Representation'];self.source_domain=c['Source_Domain'];self.membership=c['Membership'];need(all(self.membership.get(i)==self.source_domain for i in ids),'Unknown/external employee in compensation fit');self.training_ids=tuple(ids);self.knots,self.counts=np.unique(a,return_counts=True)
  if self.representation=='TRANSDUCTIVE_PERCENTILE':self.percentiles=c['Percentiles'];self.reference_values=c['Reference_Values'];self.reference_meta=c['Reference_Meta'];self.reference_pins=c['Reference_Pins']
  else:need(self.representation=='RAW_MONTHLY','Only activated raw/transductive adapters fit in S10');self.reference_meta={};self.reference_pins={}
  self.config=None;return self
 def transform(self,values):
  need(isinstance(values,pd.Series) and values.index.is_unique,'Compensation requires unambiguous Row_ID-indexed series');a=values.to_numpy(float);need(np.isfinite(a).all() and (a>0).all(),'Invalid compensation; no imputation');need(all(i in self.membership for i in values.index),'Unknown reference membership')
  if self.representation=='RAW_MONTHLY':return a.copy()
  for i,v in zip(values.index,a):need(np.isclose(v,self.reference_values[i],rtol=1e-12,atol=1e-12),'Registered reference compensation mismatch '+i)
  return np.asarray([self.percentiles[i] for i in values.index],float)
 def state(self):
  return {'Representation':self.representation,'N_Source_Training':len(self.training_ids),'Value_Knots':self.knots.tolist(),'Counts':self.counts.astype(int).tolist(),'Fitted_Source_IDs_SHA256':compact(list(self.training_ids)),'Source_Domain':self.source_domain,'Reference_Meta':self.reference_meta,'Reference_Pins':self.reference_pins,'Complete_Domain_Transductive_Exception':self.representation=='TRANSDUCTIVE_PERCENTILE','Formula':'(midrank-0.5)/N separately by domain; all other preprocessing source-fit' if self.representation=='TRANSDUCTIVE_PERCENTILE' else 'Untransformed monthly compensation; no scaling','External_Outcomes_Used':False}

def configure(S4,source_bytes,P4,representation,source_domain,reference_maps,reference_pins,synthetic=False):
 global CONFIG
 domains,membership,pct,values,meta=P4.validated_references(reference_maps,'SYNTHETIC_ONLY' if synthetic else 'REGISTERED_COMPLETE_DOMAIN')
 need(representation in ['RAW_MONTHLY','TRANSDUCTIVE_PERCENTILE'],'S10 does not refit source-rank parents')
 CONFIG={'Representation':representation,'Source_Domain':source_domain,'Membership':membership}
 if representation=='TRANSDUCTIVE_PERCENTILE':CONFIG.update(Percentiles=pct,Reference_Values=values,Reference_Meta=meta,Reference_Pins=reference_pins)
 # Preserve the byte-hashed original module; construct a derived class only in this worker.
 if not hasattr(S4,'_S10_ORIGINAL_PREP'):
  S4._S10_ORIGINAL_PREP=S4.SourcePrepared;tree=ast.parse(source_bytes.decode('utf-8-sig'));cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SourcePrepared');methods={n.name:ast.get_source_segment(source_bytes.decode('utf-8-sig'),n) for n in cls.body if isinstance(n,ast.FunctionDef)}
  fit=methods['fit'].replace("        ids=checked_frame(X,self.columns);", "        self.representation_=_S10_CURRENT_REP\n        ids=checked_frame(X,self.columns);")
  for text in [fit,methods['transform']]:need('Compensation_Source_Rank' in text,'Released preprocessing schema differs')
  fit=fit.replace("'Compensation_Source_Rank'","self.compensation_name()")
  transform=methods['transform'].replace("'Compensation_Source_Rank'","self.compensation_name()")
  source='class S10Prepared(_S10_ORIGINAL_PREP):\n'+''.join('    '+line+'\n' for text in [fit,transform] for line in text.splitlines())
  source+='    def compensation_name(self):\n        return "Compensation_Raw_Monthly" if self.representation_=="RAW_MONTHLY" else "Compensation_Within_Domain_Percentile"\n'
  source+='    def state(self):\n        r=_S10_ORIGINAL_PREP.state(self);r["Compensation_Representation"]=self.representation_;r["Transductive_Exception"]=self.representation_=="TRANSDUCTIVE_PERCENTILE";return r\n'
  ast.parse(source);S4._S10_DERIVED_PREP_SOURCE=source;exec(compile(source,'s10_derived_preprocessing.py','exec'),S4.__dict__)
 S4._S10_CURRENT_REP=representation;S4.RANK_CLASS=CompensationAdapter;S4.SourcePrepared=S4.S10Prepared
 return {'Original_Preprocessing_SHA256':hashlib.sha256(source_bytes).hexdigest(),'Derived_Class_Code_SHA256':hashlib.sha256(S4._S10_DERIVED_PREP_SOURCE.encode()).hexdigest(),'Representation':representation,'Source_Domain':source_domain,'Reference_Meta':meta if representation=='TRANSDUCTIVE_PERCENTILE' else {},'Inductive':'All fitting states source-only' if representation=='RAW_MONTHLY' else 'Explicit complete-domain unlabeled compensation reference exception','Original_Source_Module_Overwritten':False}
