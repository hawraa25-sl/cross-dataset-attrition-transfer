"""Covariate values from hash-bound inputs and saved preprocessing JSON only."""
from stability_common import *
import numpy as np,pandas as pd
NUMERIC={'Age','Compensation','Satisfaction','Performance'}
_FRAMES={}
def frame(record,domain):
    q=record['Request'];cols=list(json.loads(record['Model']['Scientific_Construct_To_Native_Input_JSON']).values());ref=q['Inputs'][domain+'_'+q['Configuration']];key=(ref['Path'],ref['SHA256'],tuple(cols),q['Kind'],domain,q.get('Marital_Map',{}).get('SHA256'),q.get('Policy',{}).get('SHA256'))
    if key in _FRAMES:return _FRAMES[key][cols].copy()
    raw=pd.read_csv(check_file(ref),dtype=str,keep_default_na=False,usecols=['Row_ID',*cols]);need(raw.Row_ID.is_unique and raw.Row_ID.map(lambda v:bool(v) and v==v.strip()).all(),'Invalid/duplicate covariate IDs');x=raw.set_index('Row_ID')[cols].copy()
    for c in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']:
        if c in x:x[c]=x[c].map(lambda v:float(v) if v!='' else np.nan).astype(float);need(not np.isinf(x[c].to_numpy(float)).any(),'Nonfinite covariate: '+c)
    if q['Kind']=='LR':
        mp=csvrows(check_file(q['Marital_Map']));mapping={r['Source category']:r['Mapping B'] for r in mp if r['Source dataset']==domain}
    else:mapping=dict(obj(q['Policy'])['Marital_Mappings'][domain])
    need(mapping,'Missing registered marital mapping');need(all(v=='' or v in mapping for v in x.Marital_Status),'Unregistered marital category');x['Marital_Status']=x.Marital_Status.map(lambda v:mapping[v] if v else '')
    for col in x:
        if col not in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']:x[col]=x[col].replace('','__MISSING__')
    _FRAMES[key]=x.copy();return x

def represented_values(record,state,domain,ids):
    raw=frame(record,domain).loc[ids].copy();names=record['Constructs'];mapping=json.loads(record['Model']['Scientific_Construct_To_Native_Input_JSON']);numeric=np.full((len(ids),len(names)),np.nan);category=np.full((len(ids),len(names)),'',dtype=object);rank=state['Preprocessing']['Rank'];rep=record['Model']['Compensation_Representation'];comp=raw.Compensation_Raw_Monthly.to_numpy(float)
    need(np.isfinite(comp).all(),'Missing compensation; no invented direction values')
    if rep=='SOURCE_RANK':
        check_file(record['Request']['Rank_Code']);need(rank['Policy']['Formula']=='(average_rank - 1) / (n_source_training - 1)','Unrecognized saved rank convention');knots=np.asarray(rank['Value_Knots'],float);values=np.asarray(rank['Rank_Knots'],float);need(len(knots)==len(values)>=2 and np.all(np.diff(knots)>0),'Invalid saved compensation rank knots');comp=np.interp(comp,knots,values,left=0.,right=1.)
    elif rep=='TRANSDUCTIVE_PERCENTILE':
        ref=rank['Reference_Pins'][domain];f=pd.read_csv(check_file(ref),dtype=str,keep_default_na=False,usecols=['Row_ID','Compensation_Raw_Monthly']);need(f.Row_ID.is_unique,'Duplicate TP reference IDs');pay=f.Compensation_Raw_Monthly.map(float);pct=(pay.rank(method='average')-.5)/len(pay);pairs=sorted(zip(f.Row_ID,pct.tolist()));expected=rank['Reference_Meta'][domain]['Percentile_Map_SHA256'];need(digest(jb(pairs))==expected,'Saved TP map hash not reproducible from COMPLETE recorded references');s=pd.Series(pct.to_numpy(),index=f.Row_ID);need(set(ids)<=set(s.index),'TP direction IDs absent from saved reference');comp=s.loc[ids].to_numpy(float)
    else:need(rep=='RAW_MONTHLY','Unsupported registered compensation scale: '+rep)
    for j,c in enumerate(names):
        if c in NUMERIC:numeric[:,j]=comp if c=='Compensation' else raw[mapping[c]].to_numpy(float)
        else:category[:,j]=raw[mapping[c]].to_numpy(str)
    return numeric,np.asarray(category,dtype=str)

def definition(record,state,src_cat,ext_cat):
    names=record['Constructs'];mapping=json.loads(record['Model']['Scientific_Construct_To_Native_Input_JSON']);train=frame(record,record['Request']['Source_Domain']).loc[record['Parents']];references={};universes={};source_counts={};pre=state['Preprocessing'];declared=pre.get('References');dropped=False
    for j,c in enumerate(names):
        if c in NUMERIC:continue
        counts=train[mapping[c]].value_counts().to_dict();source_counts[c]={str(k):int(v) for k,v in counts.items()};need(bool(counts),'No source category reference evidence')
        if isinstance(declared,dict) and c in declared:ref=declared[c]
        elif isinstance(declared,dict) and mapping[c] in declared:ref=declared[mapping[c]]
        else:ref=sorted(counts,key=lambda x:(-counts[x],str(x)))[0]
        references[c]=str(ref);universes[c]=sorted(set(map(str,counts))|set(src_cat[:,j])|set(ext_cat[:,j]))
    return {'Constructs':names,'Numeric_Constructs':[c for c in names if c in NUMERIC],'References':references,'Source_Training_Category_Counts':source_counts,'Category_Universes':universes,'Reference_Rule':'Recorded reference; otherwise modal source-training category with lexicographic ties','Missing_Category_Handling':'Use the recorded fitted __MISSING__ category token, not an arbitrary numeric code','Numeric_Direction_Values':'Represented construct scale, before imputation; saved rank knots/TP map hash used; no fitting','Population_Directions_Level':'PER_FIT_ONLY; no unregistered repetition sign aggregation'}

def lr_evidence(record,state,definition):
    folder=Path(record['Folder']);pre=state['Preprocessing'];coef=np.asarray(state['Native']['coef'],float);need(coef.shape[0]==1,'Unexpected LR coefficient shape');groups=read(folder/'Encoded_Construct_Groups.json');numeric=pre['Numeric_Order'];categorical=pre['Categorical_Order'];levels=pre['Categories'];names=[];descriptors=[]
    for j,col in enumerate(numeric):names.append('numeric__'+col);descriptors.append(('NUMERIC',col,'',float(pre['Scale'][j])))
    for col,cats in zip(categorical,levels):
        for level in cats:names.append('categorical__'+col+'_'+str(level));descriptors.append(('FULL_ONE_HOT',col,str(level),1.))
    need(len(names)==coef.shape[1] and sorted(i for g in groups.values() for i in g)==list(range(len(names))),'Saved LR coding/group width differs');cmap={i:c for c,ix in groups.items() for i in ix};rows=[]
    training_numeric,_=represented_values(record,state,record['Request']['Source_Domain'],record['Parents'])
    for j,(name,(coding,col,level,scale)) in enumerate(zip(names,descriptors)):
        c=cmap[j];ref=definition['References'].get(c,'');beta=float(coef[0,j]);need(scale>0 and np.isfinite(scale),'Invalid coefficient scale');values=training_numeric[:,record['Constructs'].index(c)];variation=len(np.unique(values[np.isfinite(values)])) if coding=='NUMERIC' else len(levels[categorical.index(col)]);rows.append({'Unit':record['Model']['Fitting_Unit_ID'],'Procedure':record['Model']['Procedure_ID'],'Repetition':int(record['Model']['Repetition']),'Fold':int(record['Model']['Outer_Fold']),'Encoded_Index':j,'Encoded_Term':name,'Construct':c,'Coding':coding,'Category':level,'Reference_Category':ref,'Category_Levels_JSON':json.dumps(levels[categorical.index(col)]) if coding=='FULL_ONE_HOT' else '', 'Coefficient_Encoded':beta,'Fitted_Numeric_Scale':scale,'Coefficient_Per_Represented_Unit':beta/scale,'Observed_Coefficient_Sign':int(np.sign(beta)),'Source_Training_Distinct_Values':variation,'Evidence':'HASH_VERIFIED_FITTED_STATE_JSON; no estimator loaded','Status':'VERIFIED_COEFFICIENT_EVIDENCE' if variation>1 else 'NO_TRAINING_VARIATION'})
    return rows
