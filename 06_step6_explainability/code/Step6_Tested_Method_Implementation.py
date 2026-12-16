"""Proposed-method synthetic tests. No study estimators or employee records."""
import argparse,ast,hashlib,importlib.metadata as md,json,math,os,sys,time,traceback
from pathlib import Path
os.environ['MPLBACKEND']='Agg'

def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False,default=lambda x:x.item() if hasattr(x,'item') else x.tolist() if hasattr(x,'tolist') else str(x)),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fixture_setup(source,derived):
    tree=ast.parse(source.read_text(encoding='utf-8'));hits=[]
    class Capture(ast.NodeTransformer):
        def visit_FunctionDef(self,node):return None if node.name=='main' else self.generic_visit(node)
        def visit_Assign(self,node):
            if any(isinstance(t,ast.Name) and t.id=='api_result' for t in node.targets):
                hits.append(node.lineno)
                return ast.copy_location(ast.Return(ast.Call(ast.Name('_capture',ast.Load()),[ast.Call(ast.Name('locals',ast.Load()),[],[])],[])),node)
            return self.generic_visit(node)
    tree=Capture().visit(tree);tree.body=[n for n in tree.body if not(isinstance(n,ast.If) and '__name__' in ast.unparse(n.test))]
    assert len(hits)==1,'Inspected source boundary changed; do not guess toy setup'
    ast.fix_missing_locations(tree);derived.write_text(ast.unparse(tree)+'\n',encoding='utf-8')
    scope={'__name__':'captured_toy_setup','_capture':lambda x:x};exec(compile(tree,str(derived),'exec'),scope)
    return scope['run_fixture'],{'Original_SHA256':sha(source),'Derived_SHA256':sha(derived),'Hook_Line':hits[0]}

def placeholder_labels(ids,variant='A'):
    """Only immutable synthetic IDs enter this function; no feature or outcome."""
    import numpy as np
    values=np.array([hashlib.sha256(('S6_PLACEHOLDER_V1_20261203|'+str(i)).encode('utf-8')).digest()[0]&1 for i in ids],dtype=int)
    if variant=='B':return 1-values
    if variant!='A':raise ValueError('Unknown placeholder variant')
    return values

def exact_construct_shap(predict_raw,x,background,constructs,*,max_predict_rows=5000):
    """Uniform empirical-background interventional CONSTRUCT Shapley game.
    v_x(S)=mean_z f(x[S],z[not S]); all 2**D coalitions, no approximation.
    Each construct must be one intact raw/native input column in this test.
    """
    import numpy as np
    assert list(x.columns)==list(background.columns)==list(constructs)
    d=len(constructs);n=len(x);b=len(background)
    assert 1<=d<=8 and n>0 and b>0 and max_predict_rows>=b
    start=time.perf_counter();games=np.empty((n,1<<d));calls=0;prediction_rows=0
    # Keep native dtypes/category values; never coerce categorical columns to floats.
    template=background.iloc[np.tile(np.arange(b),n)].copy()
    for mask in range(1<<d):
        hybrids=template.copy()
        for j,c in enumerate(constructs):
            if mask&(1<<j):hybrids[c]=np.repeat(x[c].to_numpy(),b)
        scores=[]
        for offset in range(0,len(hybrids),max_predict_rows):
            block=hybrids.iloc[offset:offset+max_predict_rows]
            values=np.asarray(predict_raw(block),float)
            assert values.shape==(len(block),) and np.isfinite(values).all()
            scores.append(values);calls+=1;prediction_rows+=len(block)
        games[:,mask]=np.concatenate(scores).reshape(n,b).mean(1)
    values=np.zeros((n,d))
    for j in range(d):
        for mask in range(1<<d):
            if not mask&(1<<j):
                weight=1/(d*math.comb(d-1,mask.bit_count()))
                values[:,j]+=weight*(games[:,mask|(1<<j)]-games[:,mask])
    return values,games[:,0],{'Seconds':time.perf_counter()-start,'Constructs':d,'Coalitions_Per_Row':1<<d,'Explained_Rows':n,'Background_Rows':b,'Model_Prediction_Rows':prediction_rows,'Prediction_Calls':calls,'Max_Predict_Batch_Rows':max_predict_rows,'Approximation':False,'Definition':'Uniform empirical-background interventional construct Shapley; v(S)=mean_z f(x_S,z_notS)','Additivity_By_Construction':True}

def main():
    import numpy as np,pandas as pd,shap
    from catboost import Pool
    import inspect
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();run=Path(args.run)
    conf=json.loads((run/'Configuration.json').read_text());old=Path(conf['Original_Run']);spec=json.loads((run/'snapshot/code/Test_Specification.json').read_text())
    atol=float(spec['SHAP_ATOL']);rtol=float(spec['SHAP_RTOL']);assert atol==rtol==1e-6
    observed={d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions() if d.metadata.get('Name')};assert all(observed.get(k)==v for k,v in spec['Pins'].items())
    out=run/'results';out.mkdir(exist_ok=True);setup,derivation=fixture_setup(run/'snapshot/code/synthetic_explainer_tests.py',out/'Derived_Toy_Setup.py')
    checks=[]
    def compare(a,b):
        a=np.asarray(a,float);b=np.asarray(b,float);finite=bool(np.isfinite(a).all() and np.isfinite(b).all())
        return {'Pass':a.shape==b.shape and finite and bool(np.allclose(a,b,atol=atol,rtol=rtol)), 'Max_Absolute_Difference':float(np.max(np.abs(a-b))) if a.shape==b.shape and finite else None,'ATOL':atol,'RTOL':rtol}
    def check(fixture,name,fn):
        try:
            val=fn();record={'Fixture':fixture,'Check':name,'Status':'PASS' if val.get('Pass',True) else 'FAIL','Observed':val}
        except Exception as e:
            record={'Fixture':fixture,'Check':name,'Status':'FAIL','Error':str(e),'Error_Type':type(e).__name__}
            (out/(fixture+'__'+name+'_traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8')
        checks.append(record);return record
    # Analytic control is independent of enumerator weights: a correlated empirical
    # background, a genuine interaction, a categorical effect and a dummy construct.
    known_bg=pd.DataFrame({'A':[-2.,0.,1.,3.],'B':[1.,-1.,2.,0.],'Category':['yes','no','yes','no'],'Unused':[0.,1.,2.,3.]})
    known_x=pd.DataFrame({'A':[2.,-1.,.5],'B':[3.,2.,-2.],'Category':['yes','no','yes'],'Unused':[20.,30.,40.]})
    def known_f(q):return 1.25+2*q['A'].to_numpy()-3*q['B'].to_numpy()+.7*q['Category'].eq('yes').to_numpy()+1.5*q['A'].to_numpy()*q['B'].to_numpy()
    kphi,kbase,ktime=exact_construct_shap(known_f,known_x,known_bg,list(known_x))
    a=known_x['A'].to_numpy();b=known_x['B'].to_numpy();ma=known_bg['A'].mean();mb=known_bg['B'].mean();mab=(known_bg['A']*known_bg['B']).mean()
    expected=np.column_stack([2*(a-ma)+.75*(a*mb-mab+a*b-b*ma),-3*(b-mb)+.75*(b*ma-mab+a*b-a*mb),.7*(known_x['Category'].eq('yes').to_numpy()-known_bg['Category'].eq('yes').mean()),np.zeros(len(a))])
    known=check('KNOWN_ANALYTIC_TOY','EXACT_KNOWN_CONTRIBUTIONS',lambda:compare(kphi,expected))
    check('KNOWN_ANALYTIC_TOY','EXPECTED_BASELINE',lambda:compare(kbase,np.repeat(known_f(known_bg).mean(),len(known_x))))
    check('KNOWN_ANALYTIC_TOY','RECONSTRUCTION_SANITY_ONLY',lambda:compare(kbase+kphi.sum(1),known_f(known_x)))
    put(out/'Known_Contribution_Toy.json',{'Checks':[r for r in checks if r['Fixture']=='KNOWN_ANALYTIC_TOY'],'Expected':expected.tolist(),'Observed':kphi.tolist(),'Runtime':ktime,'Substantive_Evidence':'Hand-derived interaction/categorical/dummy contributions; additivity alone is not evidence of correctness'})
    if known['Status']!='PASS':raise RuntimeError('Exact enumerator failed the analytic control; no proposed method may be claimed verified')
    allfixtures=[]
    for configuration,missing in [('STRICT',True),('EXPANDED',False)]:
        contexts={};common=None;mapping=[]
        for family in ['CATBOOST','LIGHTGBM','LR']:
            # Same N256 data/background for cross-method comparison. LR here is
            # a NEW comparability toy, not a rerun/overwrite of its original PASS.
            ctx=setup(family,configuration,256,missing,spec,out/'setup'/configuration)
            assert 'model' in ctx and ctx['family']==family,'Toy setup failed'
            contexts[family]=ctx
            signatures={n:hashlib.sha256((ctx['folder']/n).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for n in ['Synthetic_Training.csv','Synthetic_Evaluation.csv','Synthetic_Primary_Source_Background.csv','Synthetic_Training_Outcome.csv']}
            if common is None:common=signatures
            assert signatures==common,'Cross-family synthetic records or primary source background differ'
            if family!='LR':
                for n,h in signatures.items():assert hashlib.sha256((old/'results'/family/'fixtures'/ctx['tag']/n).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==h,'Saved native fixture/background changed'
            rawcols=list(ctx['train'].columns)
            if family!='LR':
                assert list(ctx['xtrain'].columns)==rawcols and list(ctx['background'].columns)==rawcols
                actual_model_columns=list(ctx['model'].feature_names_) if family=='CATBOOST' else list(ctx['model'].booster_.feature_name())
                assert actual_model_columns==rawcols,'Constructs do not map one-to-one to actual native model inputs'
                for c in rawcols:mapping.append({'Family':family,'Construct':c,'Input_Column':c,'Input_Column_Count':1})
        result={'Configuration':configuration,'Same_Raw_Training_Evaluation_Background_Across_Families':True,'Raw_Input_File_Fingerprints':common,'Construct_Mapping':mapping,'Tests':[]}
        cb=contexts['CATBOOST'];model=cb['model'];cats=cb['categorical'];x=cb['xeval'];background=cb['background'];tag=cb['tag'];before=hashlib.sha256(cb['state_bytes']()).hexdigest();raw=cb['raw_margin'](x)
        # Carry forward all inspected setup-side checks from these new toy fits.
        for name in ['SYNTHETIC_ONLY','TOY_FIT','TRAIN_ONLY_PREPROCESSING','SOURCE_BACKGROUND_POLICY','CLASS_ORIENTATION_RAW_SCALE','NATIVE_CATEGORY_SPLITS','CATEGORY_EFFECT','MISSING_UNSEEN_PREDICTION']:
            rec=cb['rows'][name];checks.append({'Fixture':tag,'Check':name,'Status':rec['Status'],'Observed':rec.get('Observed'),'Details':rec.get('Details')})
        def cb_explain(xx,bg=background,variant='A'):
            labels=placeholder_labels(xx.index,variant)
            values=np.asarray(model.get_feature_importance(data=Pool(xx,label=labels,cat_features=cats),reference_data=Pool(bg,cat_features=cats),type='ShapValues',thread_count=1),float)
            assert values.shape==(len(xx),len(xx.columns)+1)
            return values[:,:-1],values[:,-1]
        try:
            phi,base=cb_explain(x);check(tag,'DECLARED_SHAP_API_WITH_PROPOSED_PLACEHOLDER_FIELD',lambda:{'Pass':True,'Change':'Only explained-Pool placeholder label field; explicit source reference Pool remains unlabelled'})
            check(tag,'FINITE_OUTPUTS',lambda:{'Pass':bool(np.isfinite(phi).all() and np.isfinite(base).all())})
            check(tag,'RAW_ADDITIVITY',lambda:compare(base+phi.sum(1),raw))
            check(tag,'BACKGROUND_MEAN',lambda:compare(base,np.repeat(cb['raw_margin'](background).mean(),len(x))))
            p2,b2=cb_explain(x,variant='B');inv_phi=check(tag,'PLACEHOLDER_ATTRIBUTION_INVARIANCE',lambda:compare(p2,phi));inv_base=check(tag,'PLACEHOLDER_BASELINE_INVARIANCE',lambda:compare(b2,base))
            check(tag,'PLACEHOLDERS_READ_IDS_ONLY',lambda:{'Pass':placeholder_labels.__code__.co_varnames[:placeholder_labels.__code__.co_argcount]==('ids','variant'),'Inputs':'Synthetic IDs and fixed variant only; no labels, features or outcome files','A_Labels':placeholder_labels(x.index).tolist(),'B_Labels':placeholder_labels(x.index,'B').tolist()})
            p2,b2=cb_explain(x);check(tag,'REPRODUCIBILITY',lambda:{'Pass':compare(p2,phi)['Pass'] and compare(b2,base)['Pass'],'Attributions':compare(p2,phi),'Baseline':compare(b2,base)})
            perm=np.random.default_rng(61203).permutation(len(x));inv=np.argsort(perm);p2,b2=cb_explain(x.iloc[perm]);check(tag,'ROW_ALIGNMENT',lambda:{'Pass':compare(p2[inv],phi)['Pass'] and compare(b2[inv],base)['Pass'],'Attributions':compare(p2[inv],phi),'Baseline':compare(b2[inv],base)})
            for size in [1,7]:
                parts=[cb_explain(x.iloc[start:start+size]) for start in range(0,len(x),size)]
                check(tag,'BATCH_ALIGNMENT_'+str(size),lambda parts=parts:{'Pass':compare(np.concatenate([v for v,b in parts]),phi)['Pass'] and compare(np.concatenate([b for v,b in parts]),base)['Pass'],'Attributions':compare(np.concatenate([v for v,b in parts]),phi),'Baseline':compare(np.concatenate([b for v,b in parts]),base)})
            rows=[0,1,2,3,4,18,19,20,21,22];p2,b2=cb_explain(x.iloc[rows]);check(tag,'MISSING_UNSEEN_SHAP',lambda:compare(b2+p2.sum(1),raw[rows]))
            control_raw=cb['train'].loc[cb['train']['Sex_Gender'].eq('G1')].copy()
            if configuration=='EXPANDED':
                selected=control_raw[control_raw['Job_Role_Position_Common'].ne('R0')]
                if len(selected):control_raw=selected
            control=cb['transform'](control_raw.iloc[:100]);p2,b2=cb_explain(x,bg=control)
            check(tag,'BACKGROUND_CONTROL',lambda:{'Pass':compare(b2+p2.sum(1),raw)['Pass'] and compare(b2,np.repeat(cb['raw_margin'](control).mean(),len(x)))['Pass'] and float(np.max(np.abs(b2-base)))>atol+rtol*float(np.max(np.abs(base))),'Reconstruction':compare(b2+p2.sum(1),raw),'Mean':compare(b2,np.repeat(cb['raw_margin'](control).mean(),len(x))),'Baseline_Change':float(np.max(np.abs(b2-base))),'Different_Source_Background_Is_API_Control_Only':True})
            control_phi,control_base=cb_explain(x,bg=control,variant='B')
            check(tag,'CONTROL_BACKGROUND_PLACEHOLDER_INVARIANCE',lambda:{'Pass':compare(control_phi,p2)['Pass'] and compare(control_base,b2)['Pass'],'Attributions':compare(control_phi,p2),'Baseline':compare(control_base,b2)})
            check(tag,'FIT_STATE_UNCHANGED',lambda:{'Pass':hashlib.sha256(cb['state_bytes']()).hexdigest()==before,'State_SHA256':before})
            cb_native=(phi,base)
        except Exception as e:
            cb_native=None;check(tag,'PROPOSED_CATBOOST_API_FAILURE',lambda:(_ for _ in ()).throw(e))
        expected_cb=['SYNTHETIC_ONLY','TOY_FIT','TRAIN_ONLY_PREPROCESSING','SOURCE_BACKGROUND_POLICY','CLASS_ORIENTATION_RAW_SCALE','NATIVE_CATEGORY_SPLITS','CATEGORY_EFFECT','MISSING_UNSEEN_PREDICTION','DECLARED_SHAP_API_WITH_PROPOSED_PLACEHOLDER_FIELD','FINITE_OUTPUTS','RAW_ADDITIVITY','BACKGROUND_MEAN','PLACEHOLDER_ATTRIBUTION_INVARIANCE','PLACEHOLDER_BASELINE_INVARIANCE','PLACEHOLDERS_READ_IDS_ONLY','REPRODUCIBILITY','ROW_ALIGNMENT','BATCH_ALIGNMENT_1','BATCH_ALIGNMENT_7','MISSING_UNSEEN_SHAP','BACKGROUND_CONTROL','CONTROL_BACKGROUND_PLACEHOLDER_INVARIANCE','FIT_STATE_UNCHANGED']
        observed_cb={r['Check'] for r in checks if r['Fixture']==tag}
        for name in expected_cb:
            if name not in observed_cb:checks.append({'Fixture':tag,'Check':name,'Status':'NOT RUN','Reason':'Earlier proposed API/check prerequisite failed; no fallback'})
        result['Families']={}
        for family,ctx in contexts.items():
            family_tag=family+'_'+configuration;constructs=list(ctx['train'].columns);eval_raw=ctx['eval_raw'];bg_raw=ctx['background_raw']
            check(family_tag,'SAVED_SETUP_CLASS_BACKGROUND_AND_CATEGORY_CHECKS',lambda ctx=ctx:{'Pass':all(ctx['rows'][k]['Status']=='PASS' for k in ['CLASS_ORIENTATION_RAW_SCALE','SOURCE_BACKGROUND_POLICY','TRAIN_ONLY_PREPROCESSING']+(['NATIVE_CATEGORY_SPLITS'] if family!='LR' else [])),'Inherited_New_Toy_Checks':[ctx['rows'][k] for k in ['CLASS_ORIENTATION_RAW_SCALE','SOURCE_BACKGROUND_POLICY','TRAIN_ONLY_PREPROCESSING']+(['NATIVE_CATEGORY_SPLITS'] if family!='LR' else [])]})
            if family!='LR':check(family_tag,'ONE_CONSTRUCT_ONE_NATIVE_INPUT_COLUMN',lambda ctx=ctx:{'Pass':list(ctx['xtrain'].columns)==constructs and len(set(constructs))==len(constructs),'Mapping':{c:[c] for c in constructs}})
            raw_callable=lambda q,ctx=ctx:ctx['raw_margin'](ctx['transform'](q))
            exact,baseline,runtime=exact_construct_shap(raw_callable,eval_raw,bg_raw,constructs)
            check(family_tag,'EXACT_FINITE',lambda:{'Pass':bool(np.isfinite(exact).all() and np.isfinite(baseline).all())})
            check(family_tag,'EXACT_RECONSTRUCTION_SANITY_BY_CONSTRUCTION',lambda:compare(baseline+exact.sum(1),raw_callable(eval_raw)))
            check(family_tag,'EXACT_BACKGROUND_MEAN',lambda:compare(baseline,np.repeat(raw_callable(bg_raw).mean(),len(eval_raw))))
            compare_info=None
            if family=='CATBOOST' and cb_native is not None:
                target_values,target_base=cb_native;compare_info={'Attributions':compare(exact,target_values),'Baseline':compare(baseline,target_base)}
                check(family_tag,'SUBSTANTIVE_EXACT_VS_NATIVE_CATBOOST',lambda:{'Pass':compare_info['Attributions']['Pass'] and compare_info['Baseline']['Pass'],**compare_info})
            elif family=='CATBOOST':checks.append({'Fixture':family_tag,'Check':'SUBSTANTIVE_EXACT_VS_NATIVE_CATBOOST','Status':'NOT RUN','Reason':'Proposed native CatBoost call failed; exact values are not a silent fallback'})
            elif family=='LR':
                prep=ctx['preprocess'];encoded_bg=ctx['transform'](bg_raw);encoded_x=ctx['transform'](eval_raw)
                linear=shap.LinearExplainer(ctx['model'],shap.maskers.Independent(encoded_bg,max_samples=len(encoded_bg)),link=shap.links.identity)(encoded_x)
                encoded_phi=np.asarray(linear.values,float);linear_base=np.asarray(linear.base_values,float)
                if linear_base.ndim==0:linear_base=np.repeat(linear_base,len(eval_raw))
                groups={c:[] for c in constructs};num_start=prep.output_indices_['numeric'].start
                for j,c in enumerate(ctx['numeric']):groups[c].append(num_start+j)
                offset=prep.output_indices_['categorical'].start
                for c,levels in zip(ctx['categorical'],prep.named_transformers_['categorical'].categories_):groups[c]=list(range(offset,offset+len(levels)));offset+=len(levels)
                assert sorted(i for g in groups.values() for i in g)==list(range(encoded_phi.shape[1])),'LR encoded columns not assigned exactly once'
                summed=np.column_stack([encoded_phi[:,groups[c]].sum(1) for c in constructs]);compare_info={'Attributions':compare(exact,summed),'Baseline':compare(baseline,linear_base)}
                check(family_tag,'SUBSTANTIVE_EXACT_VS_CONSTRUCT_SUMMED_LINEAR_SHAP',lambda:{'Pass':compare_info['Attributions']['Pass'] and compare_info['Baseline']['Pass'],**compare_info})
                result['LR_Encoded_Column_Groups']=groups
            # Reordering diagnostic on selected rows keeps enumeration cost bounded.
            indices=[2,0,1];rr,rb,_=exact_construct_shap(raw_callable,eval_raw.iloc[indices],bg_raw,constructs)
            check(family_tag,'EXACT_ROW_REORDER_ALIGNMENT',lambda:{'Pass':compare(rr,exact[indices])['Pass'] and compare(rb,baseline[indices])['Pass']})
            repeated,repeated_base,_=exact_construct_shap(raw_callable,eval_raw.iloc[indices],bg_raw,constructs,max_predict_rows=len(bg_raw))
            check(family_tag,'EXACT_REPRODUCIBILITY_AND_PREDICTION_BATCHING',lambda:{'Pass':compare(repeated,rr)['Pass'] and compare(repeated_base,rb)['Pass']})
            pd.DataFrame(exact,index=eval_raw.index,columns=constructs).assign(Baseline=baseline,Native_Raw=raw_callable(eval_raw)).to_csv(out/(family_tag+'_Exact_Construct_Values.csv'),index_label='Synthetic_ID')
            result['Families'][family]={'Exact_Runtime':runtime,'Exact_Comparison_With_Family_Method':compare_info,'Constructs':constructs,'Background_IDs':list(bg_raw.index),'Evaluation_IDs':list(eval_raw.index)}
        result['Checks']=[r for r in checks if r['Fixture'].endswith(configuration) or r['Fixture']==tag]
        allfixtures.append(result)
    cb_checks=[r for r in checks if r['Fixture'].startswith('CATBOOST_') and '_N256_' in r['Fixture']]
    agreements=[r for r in checks if r['Check'].startswith('SUBSTANTIVE_')]
    summary={'Status':'SYNTHETIC_TESTS_COMPLETED','Environment':{'Python':sys.version,'Packages':observed},'Source_Derivation':derivation,'Known_Contribution_Test':known['Status'],'Proposed_CatBoost_Complete_Checks':'PASS' if cb_checks and all(r['Status']=='PASS' for r in cb_checks) else 'FAIL','Substantive_Method_Agreements':'PASS' if len(agreements)==4 and all(r['Status']=='PASS' for r in agreements) else 'FAIL','Fixtures':allfixtures,'Checks':checks,'Definition_Comparability':'Same raw construct set, empirical source background and class1 raw-margin output permit like-for-like method definitions. Agreement tests compare methods within the SAME fitted toy model, not values across different models. LR encoded contributions are summed once per construct. Native categorical fixtures have exactly one input column per construct.','Limits':['Additivity follows by construction and is only a sanity check.','Substantive evidence is the independent known-contribution toy plus exact/native and exact/Linear within-model agreements.','Interventional hybrids may be off-support; values are not causal or employee advice.','Raw-margin magnitudes can differ across models; common definitions do not imply equal model explanations.','Placeholder invariance here covers these synthetic fixtures only, not all possible saved study estimators.','Runtime is toy-only; employee/fifteen-refit execution is NOT RUN.'],'Original_LR_PASS_Preserved':True,'Original_Failures_Preserved':True,'New_LR_Fit_Is_Synthetic_Comparability_Control_Only':True,'Amendment_Status':'DRAFT_PROPOSED_NOT_ADOPTED','Plan_Frozen':False,'Employee_Data_Used':False,'Study_Models_Trained':False}
    put(out/'Amendment_Synthetic_Results.json',summary)
    (out/'Placeholder_Generator_Source.txt').write_text(inspect.getsource(placeholder_labels),encoding='utf-8')
    print('CATBOOST PROPOSED COMPLETE CHECKS:',summary['Proposed_CatBoost_Complete_Checks']);print('KNOWN-CONTRIBUTION TOY:',summary['Known_Contribution_Test']);print('WITHIN-MODEL AGREEMENTS:',summary['Substantive_Method_Agreements'])
    for f in allfixtures:
        for fam,r in f['Families'].items():print(f['Configuration'],fam,'exact seconds',r['Exact_Runtime']['Seconds'],'agreement',r['Exact_Comparison_With_Family_Method'])
    return 0
if __name__=='__main__':sys.exit(main())
