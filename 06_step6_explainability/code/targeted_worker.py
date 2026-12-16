"""Targeted synthetic diagnostics. No LR execution or research-model reads."""
import argparse,ast,hashlib,importlib.metadata as md,inspect,json,os,sys,traceback
from pathlib import Path
os.environ['MPLBACKEND']='Agg'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False,default=lambda x:x.item() if hasattr(x,'item') else x.tolist() if hasattr(x,'tolist') else str(x)),encoding='utf-8')

def capture_setup(source,derived):
    """Keep original toy setup; replace only post-setup checks with a capture.
    The original is read-only. AST edits and resulting code are saved separately.
    """
    tree=ast.parse(source.read_text(encoding='utf-8'));hits=[]
    class Hook(ast.NodeTransformer):
        def visit_FunctionDef(self,node):
            if node.name=='main':return None  # Never call original family runner.
            return self.generic_visit(node)
        def visit_Assign(self,node):
            if any(isinstance(t,ast.Name) and t.id=='api_result' for t in node.targets):
                hits.append(node.lineno)
                return ast.copy_location(ast.Return(ast.Call(ast.Name('_capture',ast.Load()),[ast.Call(ast.Name('locals',ast.Load()),[],[])],[])),node)
            return self.generic_visit(node)
    tree=Hook().visit(tree)
    # Remove original CLI invocation, but retain inspected setup helper definitions.
    tree.body=[n for n in tree.body if not(isinstance(n,ast.If) and '__name__' in ast.unparse(n.test))]
    assert len(hits)==1,f'Unexpected fixture-hook count {len(hits)}; no guessed setup used'
    ast.fix_missing_locations(tree);code=ast.unparse(tree)+'\n';derived.write_text(code,encoding='utf-8')
    namespace={'__name__':'saved_toy_setup_only','_capture':lambda state:state}
    exec(compile(tree,str(derived),'exec'),namespace)
    return namespace['run_fixture'],{'Original_Source_SHA256':sha(source),'Derived_Source_SHA256':sha(derived),'Hook_Original_Line':hits[0],'Action':'Capture only inspected original synthetic setup before original SHAP execution; no LR call'}

def diagnose(state,family,folder,old,spec):
    import numpy as np,pandas as pd
    from scipy.special import expit
    model=state['model'];train=state['train'];x=state['xeval'];bg=state['background'];y=state['y'];tag=state['tag'];atol=float(spec['SHAP_ATOL']);rtol=float(spec['SHAP_RTOL'])
    folder.mkdir(parents=True,exist_ok=True);checks=[]
    def compare(a,b):
        a=np.asarray(a,float);b=np.asarray(b,float)
        return {'Pass':a.shape==b.shape and bool(np.isfinite(a).all() and np.isfinite(b).all() and np.allclose(a,b,atol=atol,rtol=rtol)),
                'Max_Absolute_Difference':float(np.max(np.abs(a-b))) if a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all() else None,'ATOL':atol,'RTOL':rtol}
    def check(name,fn):
        try:
            result=fn();passed=result.get('Pass',True) if isinstance(result,dict) else bool(result)
            record={'Check':name,'Status':'PASS' if passed else 'FAIL','Observed':result}
        except Exception as e:
            record={'Check':name,'Status':'FAIL','Error':str(e),'Error_Type':type(e).__name__}
            (folder/(name+'_traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8')
        checks.append(record);return record
    # The captured setup must regenerate the exact original synthetic records/background.
    for name in ['Synthetic_Training.csv','Synthetic_Evaluation.csv','Synthetic_Primary_Source_Background.csv','Synthetic_Training_Outcome.csv']:
        generated=state['folder']/name;original=old/'results'/family/'fixtures'/tag/name
        check('REPRODUCE_'+name,lambda g=generated,o=original:{'Pass':g.read_bytes().replace(b'\r\n',b'\n')==o.read_bytes().replace(b'\r\n',b'\n'),'Generated_SHA256':sha(g),'Original_SHA256':sha(o),'Comparison':'Byte equality after CRLF-to-LF only; no values, field order or IDs changed'})
    put(folder/'Setup_Record_Reproduction.json',checks)
    assert all(r['Status']=='PASS' for r in checks),'Original synthetic records/background did not reproduce; do not diagnose on substituted records'
    before=hashlib.sha256(state['state_bytes']()).hexdigest();raw=state['raw_margin'](x)
    check('SOURCE_SETUP_PREREQUISITES',lambda:{'Pass':all(r['Status']=='PASS' for r in state['rows'].values() if r['Check'] in ['NATIVE_CATEGORY_SPLITS','SOURCE_BACKGROUND_POLICY','CLASS_ORIENTATION_RAW_SCALE','TRAIN_ONLY_PREPROCESSING']), 'Rows':[r for r in state['rows'].values() if r['Check'] in ['NATIVE_CATEGORY_SPLITS','SOURCE_BACKGROUND_POLICY','CLASS_ORIENTATION_RAW_SCALE','TRAIN_ONLY_PREPROCESSING']]})
    output={'Family':family,'Fixture':tag,'Registered_Method':spec['Methods'][family],'ATOL':atol,'RTOL':rtol,'Checks':checks,'Workaround_Adopted':False,'Registered_Method_Changed':False}
    if family=='CATBOOST':
        from catboost import Pool
        cats=state['categorical'];ref_y=pd.Series(y,index=train.index).loc[bg.index].to_numpy()
        vectors={'NONE':None,'PLACEHOLDER_A':np.arange(len(x))%2,'PLACEHOLDER_B':1-np.arange(len(x))%2}
        outputs={};matrix=[]
        (folder/'Installed_CatBoost_Explanation_Source.txt').write_text(inspect.getsource(type(model).get_feature_importance),encoding='utf-8')
        for ref_mode in ['NO_REFERENCE_LABELS','SOURCE_TRAINING_LABELS']:
            for eval_mode,eval_y in vectors.items():
                name=ref_mode+'__'+eval_mode
                record={'Reference_Labels':ref_mode,'Explained_Labels':eval_mode,'Status':'NOT RUN','API_Options':{'type':'ShapValues','thread_count':1,'reference_data':'Same registered source background rows'},'Adopted':False}
                try:
                    reference=Pool(bg,label=ref_y if ref_mode=='SOURCE_TRAINING_LABELS' else None,cat_features=cats)
                    explained=Pool(x,label=eval_y,cat_features=cats)
                    assert reference.get_cat_feature_indices()==explained.get_cat_feature_indices()==model.get_cat_feature_indices()
                    values=np.asarray(model.get_feature_importance(data=explained,reference_data=reference,type='ShapValues',thread_count=1),float)
                    assert values.shape==(len(x),len(x.columns)+1) and np.isfinite(values).all()
                    outputs[name]=values
                    record.update(Status='PASS',Raw_Additivity=compare(values[:,-1]+values[:,:-1].sum(1),raw),Background_Mean=compare(values[:,-1],np.repeat(state['raw_margin'](bg).mean(),len(x))),Prediction_Label_Invariance=compare(model.predict(explained,prediction_type='RawFormulaVal'),raw))
                    pd.DataFrame(values,index=x.index,columns=list(x.columns)+['Baseline']).to_csv(folder/(name+'_SHAP.csv'),index_label='Synthetic_ID')
                except Exception as e:
                    record.update(Status='FAIL',Error=str(e),Error_Type=type(e).__name__)
                    (folder/(name+'_traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8')
                matrix.append(record)
        invariance=[]
        for ref_mode in ['NO_REFERENCE_LABELS','SOURCE_TRAINING_LABELS']:
            a=outputs.get(ref_mode+'__PLACEHOLDER_A');b=outputs.get(ref_mode+'__PLACEHOLDER_B')
            invariance.append({'Reference_Labels':ref_mode,'Status':('PASS' if compare(a,b)['Pass'] else 'FAIL') if a is not None and b is not None else 'NOT RUN','Comparison':compare(a,b) if a is not None and b is not None else 'One or both placeholder calls failed; invariance not established','Adopted':False})
        success={(r['Reference_Labels'],r['Explained_Labels']):r['Status']=='PASS' for r in matrix}
        no_label=success[('NO_REFERENCE_LABELS','NONE')];ref_only=success[('SOURCE_TRAINING_LABELS','NONE')]
        explained_only=all(success[('NO_REFERENCE_LABELS',q)] for q in ['PLACEHOLDER_A','PLACEHOLDER_B']);both=all(success[('SOURCE_TRAINING_LABELS',q)] for q in ['PLACEHOLDER_A','PLACEHOLDER_B'])
        finding=('Original no-label call succeeds in this diagnostic' if no_label else 'Source-training reference labels suffice; explained outcomes not required by observed API' if ref_only else 'Explained-Pool labels are required by the observed API; reference labels alone do not resolve it' if explained_only else 'Both Pools require labels in the observed matrix' if both else 'Matrix does not isolate a sufficient label assignment; inspect full errors')
        output.update(Label_Matrix=matrix,Placeholder_Invariance=invariance,Observed_Label_Requirement=finding,Reference_Labels_Alone_Resolve=ref_only,Registered_No_Label_Retest='PASS' if no_label else 'FAIL',Label_Vectors_Use_True_Evaluation_Outcomes=False,Options_Require_Review=True)
    else:
        import lightgbm as lgb,shap
        from sklearn.base import clone
        runs=[]
        for name,m,xt,xx,bb,native in [('NATIVE_CATEGORICAL',model,state['xtrain'],x,bg,True),('NUMERIC_ONLY_CONTROL',clone(model),state['xtrain'].loc[:,state['numeric']],x.loc[:,state['numeric']],bg.loc[:,state['numeric']],False)]:
            part=folder/name;part.mkdir()
            if not native:m.fit(xt,y,categorical_feature=[])
            records=[]
            def record(k,fn):
                row=check(name+'__'+k,fn);records.append(row);return row
            margin=np.asarray(m.predict(xx,raw_score=True),float);proba=np.asarray(m.predict_proba(xx)[:,1],float)
            same_order=list(m.booster_.feature_name())==list(xx.columns)==list(bb.columns)==list(xt.columns)
            record('ROWS_FEATURE_ORDER_CLASS_SCALE',lambda:{'Pass':same_order and xx.index.is_unique and list(m.classes_)==[0,1] and compare(expit(margin),proba)['Pass'] and compare(margin,m.booster_.predict(xx,raw_score=True))['Pass'] and compare(margin,m.predict(xx.to_numpy(),raw_score=True))['Pass'],'Feature_Order':list(xx.columns),'Row_IDs':list(xx.index),'Class_Order':list(m.classes_.astype(int)),'Raw_vs_Booster':compare(margin,m.booster_.predict(xx,raw_score=True)),'Raw_Sigmoid_vs_Class1_Probability':compare(expit(margin),proba)})
            splits=[]
            def visit(node):
                if 'split_feature' in node:
                    if node.get('decision_type')=='==':splits.append(node['split_feature'])
                    visit(node['left_child']);visit(node['right_child'])
            for t in m.booster_.dump_model()['tree_info']:visit(t['tree_structure'])
            record('SPLIT_COVERAGE',lambda:{'Pass':bool(splits) if native else not splits,'Categorical_Split_Count':len(splits),'Numeric_Control_Same_Hyperparameters':m.get_params()==model.get_params(),'Same_Synthetic_Training_Labels':True,'Same_Source_Background_IDs':list(bb.index)==list(bg.index)})
            if native:
                output['Source_Category_Maps']=state['cat_maps'];output['Unseen_Missing_Evaluation_Examples']=xx.iloc[[0,1,3,4]].to_dict(orient='index')
            try:
                ex=shap.TreeExplainer(m,data=bb,feature_perturbation='interventional',model_output='raw')
                assert ex.feature_perturbation=='interventional' and ex.model.model_output=='raw'
                record('EXACT_BACKGROUND_USED',lambda:compare(ex.data,bb.to_numpy()))
                res=ex(xx,check_additivity=False,approximate=False);phi=np.asarray(res.values,float);base=np.asarray(res.base_values,float)
                if base.ndim==0:base=np.repeat(base,len(xx))
                assert phi.shape==xx.shape and base.shape==(len(xx),) and np.isfinite(phi).all() and np.isfinite(base).all()
                reconstruction=base+phi.sum(1);add=record('REGISTERED_RAW_ADDITIVITY',lambda:compare(reconstruction,margin))
                record('BASELINE_SOURCE_MEAN',lambda:compare(base,np.repeat(m.predict(bb,raw_score=True).mean(),len(xx))))
                # Independent probes of the SHAP loader, not an alternative explainer.
                try:
                    internal=np.asarray(ex.model.predict(xx.to_numpy()),float).reshape(-1)
                    record('SHAP_INTERNAL_PREDICTOR_VS_NATIVE',lambda:compare(internal,margin))
                    record('RECONSTRUCTION_VS_SHAP_INTERNAL',lambda:compare(reconstruction,internal))
                except Exception as e:records.append({'Check':name+'__SHAP_INTERNAL_PREDICTOR','Status':'NOT RUN','Error':str(e)})
                permutation=np.random.default_rng(61203).permutation(len(xx));inverse=np.argsort(permutation);rp=ex(xx.iloc[permutation],check_additivity=False,approximate=False)
                record('ROW_ALIGNMENT',lambda:compare(np.asarray(rp.values)[inverse],phi))
                parts=[ex(xx.iloc[start:start+7],check_additivity=False,approximate=False) for start in range(0,len(xx),7)]
                record('BATCH_ALIGNMENT',lambda:compare(np.concatenate([np.asarray(q.values) for q in parts]),phi))
                array_result=ex(xx.to_numpy(),check_additivity=False,approximate=False)
                record('DATAFRAME_VS_ARRAY_ATTRIBUTIONS',lambda:compare(array_result.values,phi))
                frame=pd.DataFrame(phi,index=xx.index,columns=xx.columns);frame['Baseline']=base;frame['Reconstructed_Raw']=reconstruction;frame['Native_Raw']=margin;frame['Residual']=reconstruction-margin;frame.to_csv(part/'Per_Row_Comparison.csv',index_label='Synthetic_ID')
                status=add['Status']
            except Exception as e:
                status='FAIL';records.append({'Check':name+'__DECLARED_API','Status':'FAIL','Error':str(e)})
                (part/'API_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
            runs.append({'Fixture_Type':name,'Raw_Additivity_Status':status,'Checks':records})
        native_status=runs[0]['Raw_Additivity_Status'];numeric_status=runs[1]['Raw_Additivity_Status']
        prerequisites=[r for r in checks if r['Check'].endswith(('ROWS_FEATURE_ORDER_CLASS_SCALE','EXACT_BACKGROUND_USED','SPLIT_COVERAGE'))]
        alignment_ok=all(r['Status']=='PASS' for r in prerequisites) and len(prerequisites)==6
        finding=('Native categorical mismatch persists while numeric-only control passes, with row/order/class/raw-scale/background checks passing: isolates a categorical-handling limitation in the declared interventional attribution path for these toy models, not an input-alignment explanation' if native_status=='FAIL' and numeric_status=='PASS' and alignment_ok else 'Both tests pass; investigate why original failure differs' if native_status==numeric_status=='PASS' else 'Not isolated to native categorical handling; inspect API, controls and alignment before attributing a library limitation')
        output.update(Controls=runs,Registered_Native_Retest=native_status,Numeric_Control=numeric_status,Attribution=finding,No_Alternative_Method_Executed=True)
    output['Checks']=checks
    output['Toy_State_Unchanged']=hashlib.sha256(state['state_bytes']()).hexdigest()==before
    put(folder/'Diagnostic_Results.json',output);return output

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--family',choices=['CATBOOST','LIGHTGBM'],required=True);args=p.parse_args()
    run=Path(args.run);config=json.loads((run/'Configuration.json').read_text());old=Path(config['Original_Run']);spec=json.loads((run/'snapshot/code/Test_Specification.json').read_text())
    out=run/'results'/args.family;out.mkdir(parents=True,exist_ok=True)
    observed={d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions() if d.metadata.get('Name')}
    assert all(observed.get(k)==v for k,v in spec['Pins'].items()),'Direct tested versions differ from original run'
    setup,change=capture_setup(run/'snapshot/code/synthetic_explainer_tests.py',out/'Derived_Synthetic_Setup.py');results=[]
    for configuration,missing in [('STRICT',True),('EXPANDED',False)]:
        state=setup(args.family,configuration,256,missing,spec,out/'setup')
        assert 'model' in state and state['family']==args.family,'Original synthetic setup failed; inspect fixture_failure.txt'
        results.append(diagnose(state,args.family,out/state['tag'],old,spec))
    put(out/'Family_Diagnostics.json',{'Family':args.family,'Diagnostic_Execution_Status':'PASS','Observed_Packages':observed,'Source_Setup_Derivation':change,'Fixtures':results,'LR_Rerun':False,'No_Workaround_Adopted':True,'Registered_Family_Status_Not_Overwritten':True})
    for result in results:print(args.family,result['Fixture'],result.get('Observed_Label_Requirement',result.get('Attribution')),flush=True)
    return 0
if __name__=='__main__':sys.exit(main())
