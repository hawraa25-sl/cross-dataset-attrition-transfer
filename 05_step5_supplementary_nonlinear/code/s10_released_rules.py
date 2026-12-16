"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S5 preparation only. No estimator fitting, scoring or resampling of predictions.
"""
import ast,json,hashlib,math,re
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok,why):
    if not ok:raise ValueError(why)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def digest(x):return hashlib.sha256(jb(x)).hexdigest()
def s4digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def scalar(x):
    try:return ast.literal_eval(x)
    except (SyntaxError,ValueError):return x

class CatalogGenerationError(ValueError):
    def __init__(self,message,audit):
        super().__init__(message);self.audit=audit

def validate_catalog(catalog,accepted_rows,family,source):
    rr=[r for r in accepted_rows if r['Family']==family and r['Source_Domain']==source and r['Stage']=='SEARCH' and r['Rule_Type']=='SEARCH' and r['Distribution']!='PAIRED']
    integer_fields={'iterations','depth','border_count','n_estimators','max_depth','num_leaves','min_child_samples','min_data_per_group'}
    for row in catalog:
        values=json.loads(row['Sampled_Parameters_JSON'])
        for rule in rr:
            key=rule['Parameter'];v=values[key]
            need(type(v) in [int,float] and math.isfinite(v),'Invalid candidate numeric type '+key)
            if key in integer_fields:need(type(v) is int,'Integer candidate parameter required '+key)
            if rule['Distribution']=='DISCRETE_UNIFORM':
                need(v in ast.literal_eval(rule['Values_Or_Rule']),'Sample outside accepted discrete support '+key)
            elif rule['Distribution']=='LOG_UNIFORM':need(.01<=v<=.15,'Learning-rate bounds differ')
            elif key=='num_leaves':need(5<=v<=min(31 if source=='IBM' else 15,2**values['max_depth']),'Infeasible depth/leaf setting')
        native=json.loads(row['Parameters_JSON'])
        need(all(native[k]==v for k,v in values.items()),'Saved native and sampled parameters disagree')
        if family=='LG':need(native['subsample_freq']==1 and native['zero_as_missing'] is False,'Subsample/category missing controls inactive')
    return True

def draw_catalog(rows,family,source,np):
    selected=[r for r in rows if r['Family']==family and r['Source_Domain']==source]
    one=lambda p:next(r for r in selected if r['Parameter']==p)
    seed=int(one('catalog_seed')['Values_Or_Rule'])
    budget=32 if family=='CB' else 40;base_n=budget//2
    need(one('candidate_budget')['Values_Or_Rule']==f'{budget} candidates from {base_n} base combinations','Accepted candidate budget differs')
    rng=np.random.Generator(np.random.PCG64(seed))
    search=[r for r in selected if r['Stage']=='SEARCH' and r['Rule_Type']=='SEARCH' and r['Distribution']!='PAIRED']
    order=[r['Parameter'] for r in search]
    expected=['iterations','depth','learning_rate','l2_leaf_reg','random_strength','bagging_temperature','border_count'] if family=='CB' else ['n_estimators','learning_rate','max_depth','num_leaves','min_child_samples','subsample','colsample_bytree','reg_alpha','reg_lambda','min_data_per_group','cat_smooth']
    need(order==expected,'Registered parameter-draw order differs '+family+' '+source)
    policy=one('catalog_draw_policy')
    need('table order' in policy['Values_Or_Rule'] and '10000' in policy['Dependency_Or_Qualification'],'Draw policy not fully bound')
    fixed={r['Parameter']:scalar(r['Values_Or_Rule']) for r in selected if r['Stage']=='SEARCH' and r['Rule_Type']=='FIXED'}
    if family=='CB':
        need(fixed['nan_mode']=='Forbidden after source median imputation','CatBoost nan-mode rule changed')
        fixed['nan_mode']='Forbidden'
    else:need(fixed['subsample_freq']==1 and fixed['zero_as_missing'] is False,'Operational subsampling/category controls differ')
    catalog=[];audit=[];seen=set()
    for attempt in range(1,10001):
        params={}
        for r in search:
            p=r['Parameter'];rule=r['Distribution'];v=r['Values_Or_Rule']
            if rule=='DISCRETE_UNIFORM':
                values=ast.literal_eval(v);value=values[int(rng.integers(0,len(values)))]
            elif rule=='LOG_UNIFORM':
                need(v=='exp(U(log(0.01),log(0.15)))','Unrecognized log-uniform rule')
                value=math.exp(float(rng.uniform(math.log(.01),math.log(.15))))
            elif rule=='DISCRETE_UNIFORM_INTEGER' and p=='num_leaves':
                expected_rule='5..min('+('31' if source=='IBM' else '15')+',2^max_depth)'
                need(v==expected_rule,'Dependent leaf range differs')
                high=min(31 if source=='IBM' else 15,2**params['max_depth'])
                need(high>=5,'No feasible leaf count; no range relaxation')
                value=int(rng.integers(5,high+1))
            else:raise ValueError('Unimplemented accepted draw rule '+str(r))
            params[p]=value
        valid=True;reason=''
        if family=='CB':
            valid=params['depth'] in ([3,4,5,6] if source=='IBM' else [3,4,5])
        else:
            valid=params['max_depth'] in ([3,4,5,6] if source=='IBM' else [3,4]) and 5<=params['num_leaves']<=min(31 if source=='IBM' else 15,2**params['max_depth'])
        key=json.dumps(params,sort_keys=True,separators=(',',':'),allow_nan=False)
        if not valid:reason='INVALID_DEPENDENCY_OR_DOMAIN_RESTRICTION'
        elif key in seen:reason='DUPLICATE_BASE_PARAMETERS'
        accepted=not reason
        audit.append({'Family':family,'Source_Domain':source,'Attempt':attempt,'Catalog_Seed':seed,'Base_Parameters':key,'Status':'ACCEPTED' if accepted else 'REJECTED','Reason':reason})
        if not accepted:continue
        seen.add(key);ordinal=len(seen)
        for w in [None,'Balanced']:
            api_weight=w if family=='CB' else (None if w is None else 'balanced')
            parameter='auto_class_weights' if family=='CB' else 'class_weight'
            candidate_id=f'{family}_{source}_B{ordinal:03d}_'+('N' if w is None else 'W')
            native={**fixed,**params,parameter:api_weight}
            catalog.append({'Candidate_ID':candidate_id,'Catalog_ID':family+'_'+source,'Family':family,'Source_Domain':source,
                'Base_Candidate_Ordinal':ordinal,'Weighting':'None' if w is None else w,
                'Base_Parameter_SHA256':hashlib.sha256(key.encode()).hexdigest(),
                'Parameters_JSON':json.dumps(native,sort_keys=True,separators=(',',':'),allow_nan=False),
                'Sampled_Parameters_JSON':key,'Catalog_Seed':seed,'Draw_Attempt':attempt,
                'Inner_AP_Scores':'NOT_RUN','Selected':'NOT_RUN','Execution_Status':'NOT_RUN'})
        if ordinal==base_n:break
    if len(catalog)!=budget or len(seen)!=base_n:
        raise CatalogGenerationError('Registered 10000-draw limit exhausted without exact budget',audit)
    validate_catalog(catalog,rows,family,source)
    need(len({r['Candidate_ID'] for r in catalog})==budget,'Candidate identity collision')
    for b in range(1,base_n+1):
        pair=[r for r in catalog if r['Base_Candidate_Ordinal']==b]
        need([r['Weighting'] for r in pair]==['None','Balanced'] and len({r['Base_Parameter_SHA256'] for r in pair})==1,'Weight pairing differs')
    return catalog,audit,{'Parameter_Draw_Order':order,'RNG':'numpy.Generator(numpy.PCG64(integer_catalog_seed))',
        'Discrete_Draw':'values[int(rng.integers(0,len(values)))]','Log_Uniform_Draw':'math.exp(float(rng.uniform(math.log(.01),math.log(.15))))',
        'Dependent_Integer_Draw':'rng.integers(5,upper_inclusive+1)',
        'ID_Convention':'<family>_<source>_B<base ordinal,3 digits>_N then _W; lexical order preserves registered ordinal and pair order',
        'ID_Convention_Authority':'Implementation identifier formatting; registered earlier-candidate tie order preserved',
        'Fixed_Native_Parameters':fixed,'Catalog_Seed':seed,'Maximum_Base_Draws':10000}

def model_entropy(family,source,target,s,stage,i=9,k=9,j=9,candidate=0):
    return [20261116,{'CB':1,'LG':2}[family],{'IBM':1,'HR':2}[source],{'IBM':1,'HR_PRIMARY':2,'HR_A':3,'HR_B':4}[target],int(s),int(stage),int(i),int(k),int(j),int(candidate)]
def stop_entropy(source,target,s,stage,i=9,k=9,j=9):
    return [20261116,{'IBM':1,'HR':2}[source],{'IBM':1,'HR_PRIMARY':2,'HR_A':3,'HR_B':4}[target],int(s),int(stage),int(i),int(k),int(j),40]
def model_seed(entropy,np):
    return int(np.random.SeedSequence(entropy).generate_state(1,dtype=np.uint32)[0])%(2**31-1)

def stopping_split(parent,labels,entropy,np):
    need(len(parent)==len(set(parent)) and all(isinstance(i,str) and i for i in parent),'Invalid stopping-parent IDs')
    need(set(parent)<=set(labels),'Stopping parent has unknown source employee')
    rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(entropy)))
    chosen=set();counts={}
    for c in [0,1]:
        ids=sorted(i for i in parent if labels[i]==c);n=len(ids);nstop=max(2,math.ceil(.2*n))
        need(n-nstop>=2,'STOPPING_SUPPORT_INFEASIBLE: class='+str(c)+' n='+str(n)+' stop='+str(nstop))
        order=rng.permutation(len(ids))
        chosen.update(ids[int(q)] for q in order[:nstop])
        counts[str(c)]={'Parent_N':n,'Pilot_Training_N':n-nstop,'Stopping_N':nstop}
    train=[i for i in parent if i not in chosen];stop=[i for i in parent if i in chosen]
    need(set(train).isdisjoint(stop) and set(train)|set(stop)==set(parent),'Stopping partition invalid')
    return train,stop,counts

def validate_scope(rows,cohort,labels,np=None):
    from collections import defaultdict,Counter
    layers=defaultdict(list)
    for r in rows:layers[r['Layer']].append(r)
    expected={'INNER':4,'THRESHOLD':4,'FINAL_CALIBRATION':3,**{'THRESHOLD_CALIBRATION_'+str(k):3 for k in range(4)}}
    need(len(rows)==23 and {k:len(v) for k,v in layers.items()}==expected,'Inherited 23-split structure differs')
    root=sorted(layers['INNER'],key=lambda r:r['Fold_Zero_Based'])[0]['Parent_IDs']
    held=rows[0]['Source_Held_Out_IDs']
    need(set(root).isdisjoint(held) and set(root)|set(held)==set(labels),'Scope source applicability differs')
    for name,n in expected.items():
        group=sorted(layers[name],key=lambda r:r['Fold_Zero_Based'])
        need([r['Fold_Zero_Based'] for r in group]==list(range(n)),'Inherited fold-index coverage differs')
        parent=root if not name.startswith('THRESHOLD_CALIBRATION_') else next(r for r in layers['THRESHOLD'] if r['Fold_Zero_Based']==int(name.rsplit('_',1)[1]))['Train_IDs']
        coverage=[]
        for r in group:
            tr,va=r['Train_IDs'],r['Validation_IDs']
            need(r['Cohort']==cohort and r['Parent_IDs']==parent and r['Source_Held_Out_IDs']==held,'Inherited parent/cohort differs')
            need(len(tr)==len(set(tr)) and len(va)==len(set(va)) and set(tr).isdisjoint(va) and set(tr)|set(va)==set(parent),'Inherited split partition differs')
            need(not (set(tr)|set(va))&set(held),'Outer heldout overlap')
            for field,values in [('Parent_Order_SHA256',parent),('Train_Order_SHA256',tr),('Validation_Order_SHA256',va)]:
                need(digest(values)==r[field],'Inherited ordered hash differs '+r['Split_ID']+' '+field)
            need({labels[i] for i in tr}=={0,1} and {labels[i] for i in va}=={0,1},'Inherited fold lacks both source classes')
            coverage+=va
        need(Counter(coverage)==Counter(parent),'Inherited validation coverage not exactly once')
    return root,held,layers

def fitted_layers(unit,scope):
    root,outer,layers=scope
    out=[]
    def add(stage,i,k,j,train,validation,calibration_excluded,threshold_excluded,split_id,role):
        forbidden=set(outer)|set(calibration_excluded)|set(threshold_excluded)
        need(not set(train)&forbidden,'Forbidden row in planned fit training')
        out.append({'Stage':stage,'i':i,'k':k,'j':j,'Role':role,'Train_IDs':train,'Validation_IDs':validation,
                    'Outer_Heldout_IDs':outer,'Calibration_Heldout_IDs':calibration_excluded,
                    'Threshold_Heldout_IDs':threshold_excluded,'Inherited_Split_ID':split_id})
    for r in sorted(layers['INNER'],key=lambda r:r['Fold_Zero_Based']):
        add(10,r['Fold_Zero_Based'],9,9,r['Train_IDs'],r['Validation_IDs'],[],[],r['Split_ID'],'CANDIDATE_INNER')
    for t in sorted(layers['THRESHOLD'],key=lambda r:r['Fold_Zero_Based']):
        k=t['Fold_Zero_Based'];B=t['Train_IDs'];T=t['Validation_IDs']
        for c in sorted(layers['THRESHOLD_CALIBRATION_'+str(k)],key=lambda r:r['Fold_Zero_Based']):
            add(20,9,k,c['Fold_Zero_Based'],c['Train_IDs'],c['Validation_IDs'],c['Validation_IDs'],T,c['Split_ID'],'THRESHOLD_CALIBRATION_BASE')
        add(21,9,k,9,B,T,[],T,t['Split_ID'],'THRESHOLD_FINAL_BASE')
    for c in sorted(layers['FINAL_CALIBRATION'],key=lambda r:r['Fold_Zero_Based']):
        add(30,9,9,c['Fold_Zero_Based'],c['Train_IDs'],c['Validation_IDs'],c['Validation_IDs'],[],c['Split_ID'],'FINAL_CALIBRATION_BASE')
    add(31,9,9,9,root,outer,[],[],'SCOPE_ROOT','FINAL_BASE')
    need(len(out)==24 and sum(x['Stage']!=10 for x in out)==20,'Fitting-layer count differs')
    return out

def selection_protocol():
    return {'Inner_Folds':4,'Objective':'Arithmetic mean of four finite uncalibrated non-interpolated AP scores',
        'Four_Valid_Folds_Required':True,'AP_Tie_Tolerance':1e-12,
        'Tie_Sequence':['unweighted','smaller depth','smaller LightGBM num_leaves','smaller cap','smaller learning_rate','larger L2','earlier candidate ordinal/ID'],
        'L2_Parameter':{'CB':'l2_leaf_reg','LG':'reg_lambda'},
        'Ineligible':['any fold exception','invalid probability range/finiteness','class-or-ID mismatch','containment failure','substantive numerical-failure warning'],
        'Warnings':'Record expected no-positive-gain warnings and valid constant predictions; neither automatically invalidates a candidate',
        'Operational_Failure':'Missing intended folds or unexplained operational failures block unit release; preserve attempt; do not expand/reseed catalog',
        'No_Eligible_Candidate':'Block unit; no fallback or externally chosen candidate',
        'Candidate_Results':'NOT_RUN','Best_Unweighted_Diagnostic':'Use already executed source-only search; no unregistered extra external fit'}

def threshold_protocol():
    return {'Folds':4,'Probability_Stream':'OOF source-calibrated class-1 probabilities',
        'Cutoffs':'sorted unique OOF probabilities union {0,1,np.nextafter(1.0,+np.inf)}',
        'Comparison_Operator':'>=','All_Negative_Sentinel':'np.nextafter(1.0,+np.inf)',
        'Metric':'MCC=(TP*TN-FP*FN)/sqrt((TP+FP)*(TP+FN)*(TN+FP)*(TN+FN))',
        'Zero_Denominator':'MCC=0 with constant-prediction flag; retain counts; invalid source labels/probabilities block selection',
        'Tie_Tolerance':1e-12,'Tie_Break':'Higher cutoff among all candidates within tolerance of maximal MCC',
        'Parent_Candidate_Selection':'Retained at parent source scope; threshold optimization is not an unbiased validation estimate',
        'Heldout_Exclusions':['rank','imputation','category preparation','pilot training','pilot validation','base fitting','calibrator fitting'],
        'External_Rule':'Locked procedure, calibrator and selected source cutoff applied unchanged; external outcomes evaluation-only',
        'Selected_Threshold':'NOT_RUN'}
