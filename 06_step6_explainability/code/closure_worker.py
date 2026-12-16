"""Only the accepted LightGBM exact-method synthetic blocker controls."""
import argparse,hashlib,importlib.util,importlib.metadata as md,json,os,sys,traceback
from pathlib import Path
os.environ['MPLBACKEND']='Agg'

def digest(raw):return hashlib.sha256(raw).hexdigest()
def sha(p):return digest(Path(p).read_bytes())
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False,default=lambda v:v.item() if hasattr(v,'item') else v.tolist() if hasattr(v,'tolist') else str(v)),encoding='utf-8')

def canonical_state(ctx):
    """Same full learned/native state + fitted preprocessing, before and after."""
    state={'Representation_Schema':'S6_LGB_FULL_FITTED_STATE_V1',
           'Native_Full_Model':ctx['model'].booster_.model_to_string(num_iteration=-1,start_iteration=0,importance_type='split').replace('\r\n','\n'),
           'Class_Order':ctx['model'].classes_.tolist(),'Feature_Order':ctx['model'].booster_.feature_name(),
           'Estimator_Parameters':ctx['model'].get_params(deep=True),
           'Source_Category_Maps':ctx['cat_maps'],'Source_Numeric_Medians':ctx['medians'].to_dict(),
           'Source_Compensation_Knots':[[float(k),float(v)] for k,v in ctx['knots'].items()]}
    return json.dumps(state,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False,default=lambda v:v.item()).encode('utf-8')

def main():
    import numpy as np,pandas as pd
    from scipy.special import expit
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();run=Path(args.run)
    cfg=json.loads((run/'Configuration.json').read_text());binding=json.loads((run/'reports/Input_Binding.json').read_text());root=run/'inputs/v6'
    assert binding['Status']=='PASS','Input identities not verified'
    impl_path=run/'accepted_evidence/code/amendment_worker.py'
    assert sha(impl_path)==binding['Accepted_Implementation_SHA256'],'Accepted exact implementation changed'
    module_spec=importlib.util.spec_from_file_location('accepted_unmodified_exact_implementation',impl_path)
    accepted=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(accepted)
    # Importing does not invoke the accepted module's main; only setup and exact
    # callable are used. There are no LR/CatBoost fits or old suite executions.
    spec=json.loads((run/'accepted_evidence/snapshot/code/Test_Specification.json').read_text())
    settings=json.loads((root/'Step6_Accepted_Design_Settings_v6.json').read_text())
    assert float(spec['SHAP_ATOL'])==float(spec['SHAP_RTOL'])==1e-6
    atol=float(spec['SHAP_ATOL']);rtol=float(spec['SHAP_RTOL'])
    packages={d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions() if d.metadata.get('Name')}
    assert all(packages.get(k)==v for k,v in spec['Pins'].items()),'Direct tested package versions differ'
    out=run/'results';out.mkdir(exist_ok=True)
    setup,derivation=accepted.fixture_setup(run/'accepted_evidence/snapshot/code/synthetic_explainer_tests.py',out/'Derived_Accepted_Synthetic_Setup.py')
    fixtures=[]
    for configuration,missing in [('STRICT',True),('EXPANDED',False)]:
        folder=out/configuration;folder.mkdir(exist_ok=True);checks=[]
        def close(a,b):
            a=np.asarray(a,float);b=np.asarray(b,float);finite=bool(np.isfinite(a).all() and np.isfinite(b).all())
            return {'Pass':a.shape==b.shape and finite and bool(np.allclose(a,b,atol=atol,rtol=rtol)),
                    'Max_Absolute_Difference':float(np.max(np.abs(a-b))) if a.shape==b.shape and finite else None,'ATOL':atol,'RTOL':rtol}
        def check(name,fn):
            try:
                observed=fn();row={'Check':name,'Status':'PASS' if observed.get('Pass',True) else 'FAIL','Observed':observed}
            except Exception as e:
                row={'Check':name,'Status':'FAIL','Error':str(e)}
                (folder/(name+'_traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8')
            checks.append(row);return row
        try:
            ctx=setup('LIGHTGBM',configuration,256,missing,spec,folder/'setup')
            assert 'model' in ctx and ctx['family']=='LIGHTGBM','Accepted synthetic setup failed'
            tag=ctx['tag'];train=ctx['train'];evaluation=ctx['eval_raw'];primary=ctx['background_raw'];constructs=list(train.columns)
            for name in ['Synthetic_Training.csv','Synthetic_Evaluation.csv','Synthetic_Primary_Source_Background.csv','Synthetic_Training_Outcome.csv']:
                old=run/'accepted_evidence/results/setup'/configuration/'fixtures'/tag/name
                fresh=ctx['folder']/name
                assert fresh.read_bytes().replace(b'\r\n',b'\n')==old.read_bytes().replace(b'\r\n',b'\n'),'Original synthetic fixture/background differs: '+name
            # This is the source-only CONTROL selector already recorded in the
            # accepted implementation's BACKGROUND_CONTROL test. It is not a new
            # primary-analysis sampling rule and never uses external outcomes.
            control=train.loc[train['Sex_Gender'].eq('G1')].copy()
            if configuration=='EXPANDED':
                selected=control[control['Job_Role_Position_Common'].ne('R0')]
                if len(selected):control=selected
            control=control.iloc[:100].copy()
            assert len(control)>0 and control['Sex_Gender'].nunique(dropna=False)==1 and control['Sex_Gender'].eq('G1').all()
            assert set(control.index).issubset(train.index) and set(primary.index).issubset(train.index)
            assert set(train.index).isdisjoint(evaluation.index)
            assert all(str(i).startswith('SYN_') for frame in [train,evaluation,primary,control] for i in frame.index)
            assert ctx['model'].booster_.feature_name()==constructs and all(v['Status']=='PASS' for k,v in ctx['rows'].items() if k in ['TRAIN_ONLY_PREPROCESSING','NATIVE_CATEGORY_SPLITS','CLASS_ORIENTATION_RAW_SCALE','SOURCE_BACKGROUND_POLICY'])
            inverse={v:k for k,v in settings['Scientific_Construct_To_Native_Input'].items()}
            assert len(constructs)==(4 if configuration=='STRICT' else 8) and all(c in inverse for c in constructs)
            check('REGISTERED_SOURCE_BACKGROUND_AND_CONTROL_IDENTITIES',lambda:{'Pass':True,'Primary_IDs':list(primary.index),'Control_IDs':list(control.index),'Control_Selector':'training Sex_Gender==G1; Expanded Job_Role_Position_Common!=R0 when nonempty; first100 source rows; same accepted test policy','Constant_Category':{'Column':'Sex_Gender','Value':'G1','Unique_Levels':1},'External_Or_Heldout_Rows_In_Backgrounds':False,'Scientific_Construct_To_Native_Column':{inverse[c]:c for c in constructs},'Primary_Selection_Unchanged':True})
            primary.to_csv(folder/'Primary_Source_Background.csv',index_label='Synthetic_ID');control.to_csv(folder/'Registered_Source_Control_Background.csv',index_label='Synthetic_ID')
            evaluation.to_csv(folder/'Fixed_Evaluation_Rows.csv',index_label='Synthetic_ID')
            eval_fingerprint=digest(evaluation.to_csv().encode())
            prepared_eval=ctx['transform'](evaluation)
            native=lambda frame:np.asarray(ctx['model'].booster_.predict(ctx['transform'](frame),raw_score=True),float)
            callable_raw=lambda frame:ctx['raw_margin'](ctx['transform'](frame))
            raw_eval=native(evaluation)
            assert list(ctx['model'].classes_)==[0,1]
            assert close(raw_eval,callable_raw(evaluation))['Pass'] and close(expit(raw_eval),ctx['model'].predict_proba(prepared_eval)[:,1])['Pass']
            fixed=pd.concat([evaluation,primary,control]);fixed_roles=['EVALUATION']*len(evaluation)+['PRIMARY_SOURCE_BG']*len(primary)+['CONTROL_SOURCE_BG']*len(control)
            fixed_fingerprint=digest(fixed.to_csv().encode())
            global_initial=canonical_state(ctx)
            outputs={};preservation=[];backgrounds=[('PRIMARY',primary),('REGISTERED_CONSTANT_CATEGORY_CONTROL',control)]
            independent_means={name:float(native(bg).mean()) for name,bg in backgrounds}
            for name,bg in backgrounds:
                # Predictions then canonical state immediately bracket the SAME
                # accepted exact callable; no fitting, mutation or other explainer.
                before_prediction=native(fixed)
                before_state=canonical_state(ctx)
                phi,base,runtime=accepted.exact_construct_shap(callable_raw,evaluation,bg,constructs,max_predict_rows=5000)
                after_state=canonical_state(ctx)
                after_prediction=native(fixed)
                (folder/(name+'_Fitted_State_BEFORE.json')).write_bytes(before_state)
                (folder/(name+'_Fitted_State_AFTER.json')).write_bytes(after_state)
                prediction_check=close(before_prediction,after_prediction)
                pair={'Background':name,'Representation':'S6_LGB_FULL_FITTED_STATE_V1; full native model_to_string(num_iteration=-1,start_iteration=0,importance_type=split), class/order/parameters and frozen preprocessing; canonical sorted compact UTF8 JSON','Before_SHA256':digest(before_state),'After_SHA256':digest(after_state),'State_Bytes_Equal':before_state==after_state,'Fixed_Input_SHA256':fixed_fingerprint,'Predictions':prediction_check,'Status':'PASS' if before_state==after_state and prediction_check['Pass'] else 'FAIL'}
                preservation.append(pair)
                pd.DataFrame({'Role':fixed_roles,'Synthetic_ID':fixed.index,'Raw_BEFORE':before_prediction,'Raw_AFTER':after_prediction,'Difference':after_prediction-before_prediction}).to_csv(folder/(name+'_Native_Prediction_Preservation.csv'),index=False)
                check(name+'_BASELINE_VS_INDEPENDENT_NATIVE_MEAN',lambda base=base,name=name:close(base,np.repeat(independent_means[name],len(evaluation))))
                check(name+'_FINITE_AND_RECONSTRUCTION',lambda phi=phi,base=base:{'Pass':bool(np.isfinite(phi).all() and np.isfinite(base).all()) and close(base+phi.sum(1),raw_eval)['Pass'],'Raw_Reconstruction':close(base+phi.sum(1),raw_eval),'Additivity_Is_Construction_Sanity_Not_Oracle':True})
                check(name+'_STATE_AND_PREDICTION_PRESERVATION',lambda pair=pair:{'Pass':pair['Status']=='PASS',**pair})
                pd.DataFrame(phi,index=evaluation.index,columns=constructs).assign(Baseline=base,Native_Raw=raw_eval).to_csv(folder/(name+'_Exact_Construct_Values.csv'),index_label='Synthetic_ID')
                outputs[name]={'phi':phi,'base':base,'Runtime':runtime}
            a=outputs['PRIMARY'];b=outputs['REGISTERED_CONSTANT_CATEGORY_CONTROL'];delta=independent_means['REGISTERED_CONSTANT_CATEGORY_CONTROL']-independent_means['PRIMARY']
            check('DESIGNED_SOURCE_BACKGROUND_CONTRAST',lambda:{'Pass':abs(delta)>atol+rtol*max(abs(v) for v in independent_means.values()),'Independently_Predicted_Background_Means':independent_means,'Expected_Baseline_Change':delta,'Design':'Synthetic class depends on categorical Sex_Gender; G1 source control is positive-class-enriched; SAME fitted model/evaluation rows are retained'})
            baseline_response=close(b['base']-a['base'],np.repeat(delta,len(evaluation)))
            total_response=close(b['phi'].sum(1)-a['phi'].sum(1),np.repeat(-delta,len(evaluation)))
            check('EXPECTED_BASELINE_AND_CONTRIBUTION_RESPONSE',lambda:{'Pass':baseline_response['Pass'] and total_response['Pass'] and float(np.max(np.abs(b['phi']-a['phi'])))>atol,'Baseline_Response':baseline_response,'Total_Attribution_Response':total_response,'Maximum_Attribution_Change':float(np.max(np.abs(b['phi']-a['phi']))),'Interpretation':'A fixed score redistributes contributions when the empirical source reference changes; no score/model/evaluation-row change'})
            check('CONSTANT_CATEGORY_MISSING_UNSEEN_COVERAGE',lambda:{'Pass':control['Sex_Gender'].nunique(dropna=False)==1 and evaluation['Sex_Gender'].eq('SYN_UNSEEN_CATEGORY').any() and evaluation['Marital_Status'].isna().any() and bool(np.isfinite(b['phi']).all()) and close(b['base']+b['phi'].sum(1),raw_eval)['Pass'],'Constant_Source_Control_Level':'G1','Evaluation_Has_Unseen_Category':True,'Evaluation_Has_Missing_Category':True,'Same_Actual_Native_Category_Mapping':True})
            check('FIXED_MODEL_EVALUATION_AND_PREPROCESSING_THROUGH_BOTH_BACKGROUNDS',lambda:{'Pass':canonical_state(ctx)==global_initial and digest(evaluation.to_csv().encode())==eval_fingerprint and digest(fixed.to_csv().encode())==fixed_fingerprint,'Initial_State_SHA256':digest(global_initial),'Final_State_SHA256':digest(canonical_state(ctx)),'Evaluation_SHA256':eval_fingerprint})
            required_background=[r for r in checks if 'STATE_AND_PREDICTION_PRESERVATION' not in r['Check']]
            bg_status='PASS' if required_background and all(r['Status']=='PASS' for r in required_background) else 'FAIL'
            state_status='PASS' if len(preservation)==2 and all(p['Status']=='PASS' for p in preservation) and canonical_state(ctx)==global_initial else 'FAIL'
            result={'Configuration':configuration,'Status':'PASS' if bg_status==state_status=='PASS' else 'FAIL','Changed_Background_And_Constant_Category_Control':bg_status,'State_And_Prediction_Preservation':state_status,'Checks':checks,'Preservation':preservation,'Registered_Tolerances':{'ATOL':atol,'RTOL':rtol},'Exact_Runtimes':{k:v['Runtime'] for k,v in outputs.items()},'No_Employee_Data':True,'Study_Model_Fits':0,'Toy_Models_Fitted':1}
        except Exception as e:
            (folder/'Fixture_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
            result={'Configuration':configuration,'Status':'FAIL','Changed_Background_And_Constant_Category_Control':'NOT RUN','State_And_Prediction_Preservation':'NOT RUN','Error':str(e),'Checks':checks}
        put(folder/'Blocker_Control_Results.json',result);fixtures.append(result)
        print(configuration,result['Status'],'background:',result['Changed_Background_And_Constant_Category_Control'],'state:',result['State_And_Prediction_Preservation'],flush=True)
    status='PASS' if len(fixtures)==2 and all(f['Status']=='PASS' for f in fixtures) else 'FAIL'
    result={'Status':status,'Scope':'ONLY_TWO_LIGHTGBM_PREFREEZE_BLOCKERS','Fixtures':fixtures,'Accepted_Exact_Implementation_SHA256':sha(impl_path),'Synthetic_Setup_Derivation':derivation,'Environment':{'Python':sys.version,'Packages':packages},'Existing_93_Checks_Rerun':False,'LR_Or_CatBoost_Fitted':False,'Employee_Explanation':'NOT RUN','Domain_Classifier':'NOT RUN','Study_Model_Training':'NOT RUN'}
    put(out/'Two_Blocker_Closure_Results.json',result);print('TWO BLOCKER RESULTS:',status,flush=True);return 0
if __name__=='__main__':sys.exit(main())
