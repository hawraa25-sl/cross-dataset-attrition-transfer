"""Synthetic fixtures only. Never reads employee data or serialized research models."""
import argparse, csv, hashlib, importlib.metadata as metadata, json, os
import platform, sys, traceback, warnings
from pathlib import Path
from datetime import datetime, timezone

CHECKS = ['SYNTHETIC_ONLY','TOY_FIT','TRAIN_ONLY_PREPROCESSING','SOURCE_BACKGROUND_POLICY',
          'CLASS_ORIENTATION_RAW_SCALE','NATIVE_CATEGORY_SPLITS','CATEGORY_EFFECT',
          'MISSING_UNSEEN_PREDICTION','DECLARED_SHAP_API','FINITE_OUTPUTS','RAW_ADDITIVITY',
          'BACKGROUND_MEAN','BACKGROUND_CONTROL','REPRODUCIBILITY','ROW_ALIGNMENT',
          'BATCH_ALIGNMENT','MISSING_UNSEEN_SHAP','FIT_STATE_UNCHANGED']

def now(): return datetime.now(timezone.utc).isoformat()
def digest(data): return hashlib.sha256(data).hexdigest()
def put_json(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')

def run_fixture(family, configuration, n, missing_in_training, spec, out):
    import numpy as np
    import pandas as pd
    from scipy.special import expit
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    import shap

    tag=f'{family}_{configuration}_N{n}_MISSING{int(missing_in_training)}'
    folder=out/'fixtures'/tag;folder.mkdir(parents=True,exist_ok=True)
    rows={k:{'Family':family,'Fixture':tag,'Check':k,'Status':'NOT RUN',
             'Details':'Not executed; prerequisites pending','Observed':None,'Error_Type':'',
             'Decision_Needed':''} for k in CHECKS}
    if family=='LR':
        rows['NATIVE_CATEGORY_SPLITS']['Details']='Not applicable to LR; encoded categories are tested separately'
    atol=float(spec['SHAP_ATOL']);rtol=float(spec['SHAP_RTOL'])
    def mark(k,status,detail,obs=None,decision=''):
        rows[k].update(Status=status,Details=detail,Observed=obs,Decision_Needed=decision)
    def attempt(k,func):
        try:
            result=func();mark(k,'PASS','Observed synthetic test passed',result);return result
        except Exception as exc:
            decision=f'Review {family}: {spec["Methods"][family]}. '
            if family=='CATBOOST':
                decision+='Determine support for native CTR splits with the declared source reference_data and label-free evaluation inputs; record an explicit disposition if unsupported. '
            elif family=='LIGHTGBM':
                decision+='Determine support for interventional raw-margin attribution on actual native categorical splits; record an explicit disposition if additivity is unsupported. '
            else:
                decision+='Resolve the exact registered API or implementation issue. '
            decision+='Do not change background, estimand, method or tolerance silently.'
            mark(k,'FAIL',str(exc),decision=decision)
            rows[k]['Error_Type']=type(exc).__name__
            (folder/(k+'_traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8')
            return None
    def require(cond,msg):
        if not bool(cond):raise AssertionError(msg)
    def close(a,b,what):
        aa=np.asarray(a,dtype=float);bb=np.asarray(b,dtype=float)
        require(aa.shape==bb.shape,f'{what}: shape {aa.shape} != {bb.shape}')
        require(np.isfinite(aa).all() and np.isfinite(bb).all(),f'{what}: nonfinite')
        error=float(np.max(np.abs(aa-bb))) if aa.size else 0.
        require(np.allclose(aa,bb,atol=atol,rtol=rtol),f'{what}: max abs difference {error}, ATOL={atol}, RTOL={rtol}')
        return error

    try:
        rng=np.random.default_rng(61203+(0 if configuration=='STRICT' else 100))
        categorical=['Sex_Gender','Marital_Status']
        numeric=['Age','Compensation_Raw_Monthly']
        cols=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly']
        if configuration=='EXPANDED':
            categorical+=['Department_Common','Job_Role_Position_Common']
            numeric+=['Satisfaction_Common','Performance_Common']
            cols+=['Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common']
        def make_raw(count,prefix,training=False):
            index=[f'SYN_{prefix}_{i:04d}' for i in range(count)]
            sex=np.array(['G0','G1','G2','G3']*(count//4+1),dtype=object)[:count]
            if training:rng.shuffle(sex)
            x=pd.DataFrame({'Age':rng.normal(40,8,count),'Sex_Gender':sex,
                'Marital_Status':rng.choice(['M0','M1','M2'],count),
                'Compensation_Raw_Monthly':np.round(rng.lognormal(7.6,.3,count),0)},index=index)
            if configuration=='EXPANDED':
                x['Department_Common']=rng.choice(['D0','D1','D2','D3'],count)
                x['Job_Role_Position_Common']=rng.choice(['R0','R1','R2','R3'],count)
                x['Satisfaction_Common']=rng.choice([0.,.25,.5,.75,1.],count)
                x['Performance_Common']=rng.choice([0.,1.],count)
            x=x[cols]
            if training and missing_in_training:
                # Missing category is genuinely absent, not a literal token collision.
                x.loc[x.index[::19],'Marital_Status']=None
                if configuration=='EXPANDED':x.loc[x.index[::23],'Department_Common']=None
            if training:x.loc[x.index[::29],'Age']=np.nan
            return x
        train=make_raw(n,'TRAIN',True)
        held=make_raw(18,'SOURCE_HELDOUT')
        external=make_raw(18,'EXTERNAL')
        # Both evaluation populations contain missing and unseen categorical values.
        for frame in [held,external]:
            frame.loc[frame.index[0],'Sex_Gender']='SYN_UNSEEN_CATEGORY'
            frame.loc[frame.index[1],'Marital_Status']=None
            frame.loc[frame.index[2],'Age']=np.nan
            if configuration=='EXPANDED':
                frame.loc[frame.index[3],'Department_Common']='SYN_UNSEEN_DEPARTMENT'
                frame.loc[frame.index[4],'Job_Role_Position_Common']=None
        eval_raw=pd.concat([held,external])
        # Outcome is deliberately categorical so numeric-only trees cannot pass coverage.
        y=train['Sex_Gender'].isin(['G1','G3']).astype(int).to_numpy()
        if configuration=='EXPANDED':
            y=np.logical_or(y.astype(bool),train['Job_Role_Position_Common'].eq('R3').to_numpy()).astype(int)
        # No labels from either evaluation population enter any fitting operation.
        train.to_csv(folder/'Synthetic_Training.csv',index_label='Synthetic_ID')
        eval_raw.to_csv(folder/'Synthetic_Evaluation.csv',index_label='Synthetic_ID')
        pd.Series(y,index=train.index,name='Synthetic_Outcome').to_csv(folder/'Synthetic_Training_Outcome.csv',index_label='Synthetic_ID')
        require(all(str(i).startswith('SYN_') for i in list(train.index)+list(eval_raw.index)),'Non-synthetic ID')
        require(set(train.index).isdisjoint(eval_raw.index),'Synthetic training/evaluation overlap')
        require(set(y)=={0,1},'Toy outcome lacks both classes')
        mark('SYNTHETIC_ONLY','PASS','Generated from this test code; no project data or fitted-state reads',{'Ntrain':n,'Nsource_heldout':len(held),'Nexternal':len(external),'Configuration':configuration})

        # Source-only preparation mirrors the registered family-specific policies.
        for c in categorical:
            require(not train[c].dropna().eq('__MISSING__').any(),'Reserved missing-token collision')
        cat_train=train[categorical].fillna('__MISSING__').astype(str)
        cat_maps={c:{v:i for i,v in enumerate(sorted(cat_train[c].unique()))} for c in categorical}
        medians=train[numeric].median()
        pay=train['Compensation_Raw_Monthly'].to_numpy(dtype=float)
        require(np.isfinite(pay).all() and len(np.unique(pay))>=2,'Invalid synthetic source compensation')
        ranked=pd.Series(pay).rank(method='average').to_numpy()
        knots=pd.DataFrame({'pay':pay,'rank':(ranked-1)/(len(pay)-1)}).groupby('pay',sort=True)['rank'].first()
        def base_prepare(raw):
            require(set(cols).issubset(raw.columns),'Missing synthetic feature')
            x=raw.loc[:,cols].copy()
            x[numeric]=x[numeric].fillna(medians)
            x['Compensation_Raw_Monthly']=np.interp(x['Compensation_Raw_Monthly'].to_numpy(float),knots.index.to_numpy(float),knots.to_numpy(float),left=0.,right=1.)
            x[categorical]=x[categorical].fillna('__MISSING__').astype(str)
            if family=='LIGHTGBM':
                for c in categorical:x[c]=x[c].map(cat_maps[c]).fillna(-1).astype('int32')
            return x
        prepared_train=base_prepare(train)
        prepared_eval=base_prepare(eval_raw)
        prep_signature=digest(json.dumps({'Maps':cat_maps,'Medians':medians.to_dict(),'Knots':knots.to_dict()},sort_keys=True).encode())
        if family=='LR':
            preprocess=ColumnTransformer([
                ('numeric',make_pipeline(SimpleImputer(strategy='median'),StandardScaler()),numeric),
                ('categorical',OneHotEncoder(handle_unknown='ignore',sparse_output=False),categorical)],sparse_threshold=0)
            xtrain=preprocess.fit_transform(prepared_train)
            def transform(raw):return preprocess.transform(base_prepare(raw))
            model=LogisticRegression(C=1.,penalty='l2',solver='lbfgs',max_iter=5000,class_weight=None)
            model.fit(xtrain,y)
            feature_names=list(preprocess.get_feature_names_out())
            def raw_margin(x):return np.asarray(model.decision_function(x),dtype=float)
            def probability(x):return model.predict_proba(x)[:,int(np.flatnonzero(model.classes_==1)[0])]
            def state_bytes():
                return json.dumps({'Coef':model.coef_.tolist(),'Intercept':model.intercept_.tolist(),
                    'Prep':prep_signature,'Columns':feature_names,
                    'Cats':[x.tolist() for x in preprocess.named_transformers_['categorical'].categories_],
                    'ScalerMean':preprocess.named_transformers_['numeric'].named_steps['standardscaler'].mean_.tolist(),
                    'ScalerScale':preprocess.named_transformers_['numeric'].named_steps['standardscaler'].scale_.tolist()},sort_keys=True).encode()
        elif family=='CATBOOST':
            from catboost import CatBoostClassifier,Pool
            transform=base_prepare;xtrain=prepared_train
            model=CatBoostClassifier(iterations=40,depth=4,learning_rate=.15,random_seed=61203,
                loss_function='Logloss',boosting_type='Ordered',grow_policy='SymmetricTree',
                bootstrap_type='Bayesian',sampling_unit='Object',one_hot_max_size=1,
                max_ctr_complexity=1,counter_calc_method='SkipTest',thread_count=1,
                nan_mode='Forbidden',allow_writing_files=False,verbose=False)
            model.fit(Pool(xtrain,y,cat_features=categorical))
            feature_names=cols
            def raw_margin(x):return np.asarray(model.predict(Pool(x,cat_features=categorical),prediction_type='RawFormulaVal'),dtype=float)
            def probability(x):return model.predict_proba(Pool(x,cat_features=categorical))[:,int(np.flatnonzero(model.classes_==1)[0])]
            def state_bytes():
                path=folder/'Synthetic_CatBoost_State.json';model.save_model(str(path),format='json');return path.read_bytes()
        else:
            import lightgbm as lgb
            transform=base_prepare;xtrain=prepared_train
            model=lgb.LGBMClassifier(objective='binary',n_estimators=40,num_leaves=7,max_depth=4,
                learning_rate=.15,min_child_samples=4,min_data_per_group=1,cat_smooth=0.,cat_l2=1.,
                max_cat_to_onehot=1,random_state=61203,n_jobs=1,deterministic=True,
                force_col_wise=True,zero_as_missing=False,verbosity=-1)
            model.fit(xtrain,y,categorical_feature=categorical)
            feature_names=cols
            def raw_margin(x):return np.asarray(model.predict(x,raw_score=True),dtype=float)
            def probability(x):return model.predict_proba(x)[:,int(np.flatnonzero(model.classes_==1)[0])]
            def state_bytes():return model.booster_.model_to_string().encode()
        original_state=digest(state_bytes())
        xeval=transform(eval_raw)
        margin_before=raw_margin(xeval);prob_before=probability(xeval)
        mark('TOY_FIT','PASS','Only a newly generated toy classifier was fitted',{'Toy_Parameters':model.get_params(),'Feature_Order':feature_names})
        def prep_check():
            again=digest(json.dumps({'Maps':cat_maps,'Medians':medians.to_dict(),'Knots':knots.to_dict()},sort_keys=True).encode())
            require(again==prep_signature,'Source preparation changed')
            if family=='LIGHTGBM':
                require(prepared_eval.iloc[0]['Sex_Gender']==-1,'Unseen LightGBM value not mapped to -1')
                if not missing_in_training:require(prepared_eval.iloc[1]['Marital_Status']==-1,'Unseen missing token not mapped to -1')
            if family=='CATBOOST':
                require(prepared_eval.iloc[0]['Sex_Gender']=='SYN_UNSEEN_CATEGORY','CatBoost unseen string changed')
                require(prepared_eval.iloc[1]['Marital_Status']=='__MISSING__','CatBoost missing token incorrect')
            if family=='LR':
                encoder=preprocess.named_transformers_['categorical']
                require('SYN_UNSEEN_CATEGORY' not in encoder.categories_[0],'External category entered fitted encoder')
                block=encoder.transform(base_prepare(eval_raw)[categorical])
                require(np.all(block[0,:len(encoder.categories_[0])]==0),'LR unknown category not all-zero in its block')
            return {'Prepared_Only_On':'SYN_TRAIN','Vocabulary_Unchanged':True,'Missing_In_Source':missing_in_training}
        attempt('TRAIN_ONLY_PREPROCESSING',prep_check)

        ordered=np.array(sorted(train.index))
        seq=[int(spec['Background_Seed_Base']),1,1,1,1]
        sampler=np.random.Generator(np.random.PCG64(np.random.SeedSequence(seq)))
        ids=ordered if n<=100 else sampler.choice(ordered,size=100,replace=False)
        background_raw=train.loc[list(ids)].copy();background=transform(background_raw)
        background_raw.to_csv(folder/'Synthetic_Primary_Source_Background.csv',index_label='Synthetic_ID')
        require(len(ids)==min(100,n) and len(set(ids))==len(ids) and set(ids).issubset(train.index),'Background policy failed')
        mark('SOURCE_BACKGROUND_POLICY','PASS','Registered cap and deterministic source-only sampling',{'N':len(ids),'SeedSequence':seq,'IDs_SHA256':digest('\n'.join(ids).encode()),'All_Training_Rows_Used':n<=100})
        def orientation():
            require(list(model.classes_)==[0,1],'Unexpected positive-class orientation')
            diff=close(expit(margin_before),np.asarray(prob_before),'Raw margin vs positive probability')
            return {'Positive_Class':1,'Output':'RAW_BINARY_CLASS_1_MARGIN','Max_Sigmoid_Error':diff}
        attempt('CLASS_ORIENTATION_RAW_SCALE',orientation)

        if family=='CATBOOST':
            def native_split():
                data=json.loads(state_bytes());types=[split.get('split_type') for tree in data.get('oblivious_trees',[]) for split in (tree.get('splits') or [])]
                require('OnlineCtr' in types,'No actual native CTR categorical split; fixture cannot establish registered CTR compatibility')
                return {'Split_Type_Counts':{s:types.count(s) for s in sorted(set(types))},'Required':'OnlineCtr','one_hot_max_size':1}
            attempt('NATIVE_CATEGORY_SPLITS',native_split)
        elif family=='LIGHTGBM':
            def native_split():
                found=[]
                def visit(node):
                    if 'split_index' in node:
                        if node.get('decision_type')=='==':found.append({'Feature':cols[node['split_feature']],'Threshold':node['threshold']})
                        visit(node['left_child']);visit(node['right_child'])
                for tree in model.booster_.dump_model()['tree_info']:visit(tree['tree_structure'])
                require(found and any(x['Feature'] in categorical for x in found),'No actual native categorical equality/partition split')
                return {'Categorical_Split_Count':len(found),'Examples':found[:6]}
            attempt('NATIVE_CATEGORY_SPLITS',native_split)

        def cat_effect():
            pair=train.iloc[[0,0]].copy();pair.index=['SYN_CONTROL_G0','SYN_CONTROL_G1']
            pair.loc[:,'Sex_Gender']=['G0','G1']
            if configuration=='EXPANDED':pair.loc[:,'Job_Role_Position_Common']='R0'
            m=raw_margin(transform(pair));threshold=atol+rtol*float(np.max(np.abs(m)))
            require(float(m[1]-m[0])>threshold,'Toy categorical effect is not positive/identifiable')
            return {'Class1_Margin_G1_Minus_G0':float(m[1]-m[0]),'Control':'Equal numeric values; only categorical G0/G1 differs'}
        attempt('CATEGORY_EFFECT',cat_effect)
        attempt('MISSING_UNSEEN_PREDICTION',lambda: {'Finite':bool(np.isfinite(margin_before).all() and np.isfinite(prob_before).all())} if np.isfinite(margin_before).all() and np.isfinite(prob_before).all() else (_ for _ in ()).throw(AssertionError('Missing/unseen predictions nonfinite')))

        # Method calls are deliberately separate and never changed on failure.
        def explain_factory(bg):
            if family=='LR':
                explainer=shap.LinearExplainer(model,shap.maskers.Independent(bg,max_samples=len(bg)),link=shap.links.identity)
                def explain(x):
                    result=explainer(x)
                    values=np.asarray(result.values,dtype=float)
                    base=np.asarray(result.base_values,dtype=float)
                    require(values.ndim==2 and values.shape==(len(x),len(feature_names)),'Unexpected LR SHAP output shape')
                    if base.ndim==0:base=np.full(len(x),float(base))
                    require(base.shape==(len(x),),'Unexpected LR baseline shape')
                    return values,base
                return explain
            if family=='CATBOOST':
                from catboost import Pool
                # Unlabelled reference/evaluation inputs mirror explanation use.
                # Do not invent external labels to make a native CTR call pass.
                ref=Pool(bg,cat_features=categorical)
                def explain(x):
                    a=np.asarray(model.get_feature_importance(data=Pool(x,cat_features=categorical),reference_data=ref,type='ShapValues',thread_count=1),dtype=float)
                    require(a.ndim==2 and a.shape==(len(x),len(feature_names)+1),'Unexpected CatBoost native SHAP output shape')
                    return a[:,:-1],a[:,-1]
                return explain
            explainer=shap.TreeExplainer(model,data=bg,feature_perturbation='interventional',model_output='raw')
            require(explainer.feature_perturbation=='interventional','Requested interventional method silently changed')
            def explain(x):
                result=explainer(x,check_additivity=False,approximate=False)
                a=np.asarray(result.values,dtype=float);base=np.asarray(result.base_values,dtype=float)
                # Binary objective is expected to emit one raw-margin output, not class probabilities.
                require(a.ndim==2 and a.shape==(len(x),len(feature_names)),'Unexpected LightGBM binary raw SHAP shape')
                if base.ndim==0:base=np.full(len(x),float(base))
                require(base.shape==(len(x),),'Unexpected LightGBM baseline shape')
                return a,base
            return explain

        api_result={}
        def api_check():
            ex=explain_factory(background);phi,base=ex(xeval)
            api_result.update(ex=ex,phi=phi,base=base)
            return {'Method':spec['Methods'][family],'Phi_Shape':list(phi.shape),'ATOL':atol,'RTOL':rtol,'Fallback_Used':False}
        attempt('DECLARED_SHAP_API',api_check)
        if not api_result:
            for k in ['FINITE_OUTPUTS','RAW_ADDITIVITY','BACKGROUND_MEAN','BACKGROUND_CONTROL','REPRODUCIBILITY','ROW_ALIGNMENT','BATCH_ALIGNMENT','MISSING_UNSEEN_SHAP']:
                rows[k]['Details']='Blocked by declared SHAP API failure; no fallback attempted'
        else:
            ex=api_result['ex'];phi=api_result['phi'];base=api_result['base']
            def finite():
                require(np.isfinite(phi).all() and np.isfinite(base).all(),'SHAP/baseline contains nonfinite values')
                return {'Phi_Finite':True,'Baseline_Finite':True}
            attempt('FINITE_OUTPUTS',finite)
            attempt('RAW_ADDITIVITY',lambda:{'Maximum_Absolute_Residual':close(base+phi.sum(axis=1),margin_before,'Independent raw-margin additivity')})
            attempt('BACKGROUND_MEAN',lambda:{'Maximum_Error':close(base,np.full(len(base),float(raw_margin(background).mean())),'Declared source-background expected margin')})
            def background_control():
                # A deliberately different source-only reference is an API control, NOT a proposed analysis background.
                control_raw=train.loc[train['Sex_Gender'].eq('G1')].copy()
                require(len(control_raw)>0,'No source control rows')
                if configuration=='EXPANDED':
                    subset=control_raw[control_raw['Job_Role_Position_Common'].ne('R0')]
                    if len(subset):control_raw=subset
                control=transform(control_raw.iloc[:100]);phi2,base2=explain_factory(control)(xeval)
                expected=float(raw_margin(control).mean())
                err=close(base2,np.full(len(base2),expected),'Control background expected margin')
                change=float(np.max(np.abs(base2-base)))
                require(change>atol+rtol*float(np.max(np.abs(base))),'Control reference did not change the baseline')
                close(base2+phi2.sum(axis=1),margin_before,'Control-background additivity')
                return {'Control_Is_Synthetic_Source_Only':True,'Control_Is_Not_Analysis_Sampling':True,'Ncontrol':len(control),'Expected_Mean_Error':err,'Baseline_Change':change}
            attempt('BACKGROUND_CONTROL',background_control)
            def reproducibility():
                phi2,base2=explain_factory(background)(xeval)
                return {'Phi_Max_Difference':close(phi2,phi,'Rebuilt explainer reproducibility'),'Base_Max_Difference':close(base2,base,'Rebuilt baseline reproducibility')}
            attempt('REPRODUCIBILITY',reproducibility)
            def row_alignment():
                perm=np.random.default_rng(61203).permutation(len(eval_raw));inverse=np.argsort(perm)
                x=transform(eval_raw.iloc[perm]);v,b=ex(x)
                return {'Phi_Max_Difference':close(v[inverse],phi,'Row-ID aligned SHAP'),'Base_Max_Difference':close(b[inverse],base,'Row-ID aligned baseline'),'Prediction_Max_Difference':close(raw_margin(x)[inverse],margin_before,'Row-ID aligned margin')}
            attempt('ROW_ALIGNMENT',row_alignment)
            def batching():
                errors=[]
                for size in [1,7]:
                    vs=[];bs=[]
                    for start in range(0,len(eval_raw),size):
                        v,b=ex(transform(eval_raw.iloc[start:start+size]));vs.append(v);bs.append(b)
                    errors.append({'Batch_Size':size,'Phi_Max_Difference':close(np.vstack(vs),phi,'Batch SHAP'),'Base_Max_Difference':close(np.concatenate(bs),base,'Batch baseline')})
                return errors
            attempt('BATCH_ALIGNMENT',batching)
            def special_rows():
                v,b=ex(transform(eval_raw.iloc[[0,1,2,18,19,20]]))
                require(np.isfinite(v).all() and np.isfinite(b).all(),'Missing/unseen explanation not finite')
                return {'Rows':6,'Max_Additivity_Residual':close(b+v.sum(axis=1),margin_before[[0,1,2,18,19,20]],'Missing/unseen SHAP additivity')}
            attempt('MISSING_UNSEEN_SHAP',special_rows)
            pd.DataFrame(phi,index=eval_raw.index,columns=feature_names).assign(Synthetic_Baseline=base,Synthetic_Raw_Margin=margin_before).to_csv(folder/'Synthetic_Attributions.csv',index_label='Synthetic_ID')
        def unchanged():
            require(digest(state_bytes())==original_state,'Fitted synthetic state changed during explanation calls')
            return {'Learned_State_SHA256':original_state,'Margin_Error':close(raw_margin(xeval),margin_before,'Post-explanation margin'),'Probability_Error':close(probability(xeval),prob_before,'Post-explanation probability')}
        attempt('FIT_STATE_UNCHANGED',unchanged)
        for r in rows.values():
            if r['Status']=='FAIL' and r['Check']=='DECLARED_SHAP_API':
                r['Decision_Needed']=(f'The registered {spec["Methods"][family]} method failed on a toy model with actual native categorical behavior. Review an explicit compatible implementation/version or an attributed method/background or scope disposition. No employee explanations or freeze until resolved; no silent path-dependent/one-hot fallback.')
    except Exception as exc:
        pending=next((k for k in CHECKS if rows[k]['Status']=='NOT RUN' and not(k=='NATIVE_CATEGORY_SPLITS' and family=='LR')),'TOY_FIT')
        mark(pending,'FAIL','Fixture or toy-model prerequisite failed: '+str(exc),decision='Inspect the exact traceback and resolve the synthetic test/environment implementation before claiming method compatibility')
        rows[pending]['Error_Type']=type(exc).__name__
        (folder/'fixture_failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    required=[r for k,r in rows.items() if not(k=='NATIVE_CATEGORY_SPLITS' and family=='LR')]
    status='FAIL' if any(r['Status']=='FAIL' for r in required) else 'PASS' if all(r['Status']=='PASS' for r in required) else 'NOT RUN'
    result={'Family':family,'Fixture':tag,'Status':status,'Rows':list(rows.values()),'Synthetic_Only':True,'Employee_Records_Read':0,'Attrition_Models_Read_Or_Fitted':0}
    put_json(folder/'Fixture_Results.json',result)
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--spec',required=True);parser.add_argument('--output',required=True);parser.add_argument('--family',choices=['LR','CATBOOST','LIGHTGBM'],required=True);args=parser.parse_args()
    spec=json.loads(Path(args.spec).read_text());out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    started=now();family=args.family
    environment={'Python':platform.python_version(),'Executable':sys.executable,'Platform':platform.platform(),'Packages':{},'Purpose':'SYNTHETIC_COMPATIBILITY_ONLY'}
    errors=[]
    for name,expected in spec['Pins'].items():
        try:
            actual=metadata.version(name);environment['Packages'][name]={'Expected':expected,'Observed':actual,'Match':actual==expected}
            if actual!=expected:errors.append(f'{name}: {actual} != {expected}')
        except metadata.PackageNotFoundError:errors.append(f'{name}: missing')
    environment['Recorded_Phase0_Python_Reference']='3.13.18'
    environment['Target_Python_Minor_Matches']=sys.version_info[:2]==(3,13)
    environment['Python_Patch_Note']='Actual patch recorded; this toy test does not establish saved-model inference equivalence'
    if sys.version_info[:2]<(3,12):errors.append('SHAP0.54.1 test profile requires Python>=3.12')
    results=[]
    if not errors:
        for config,n,missing in [('STRICT',256,True),('EXPANDED',40 if family=='LR' else 256,False)]:
            results.append(run_fixture(family,config,n,missing,spec,out))
    allrows=[r for f in results for r in f['Rows']]
    status='FAIL' if errors or any(f['Status']=='FAIL' for f in results) else 'PASS' if results and all(f['Status']=='PASS' for f in results) else 'NOT RUN'
    result={'Family':family,'Started_UTC':started,'Ended_UTC':now(),'Status':status,'Environment':environment,'Environment_Errors':errors,'Fixture_Results':results,'Rows':allrows,
            'Target_Colab_Profile_Executed':environment['Target_Python_Minor_Matches'],
            'No_Employee_Data':True,'No_Research_Model_Loading':True,'No_Domain_Classifier':True,'No_Freeze':True}
    put_json(out/f'Synthetic_Results_{family}.json',result)
    print(f'{family}: {status}; '+', '.join(f'{f["Fixture"]}={f["Status"]}' for f in results),flush=True)
    for r in allrows:
        if r['Status']=='FAIL':print(f'  FAIL {r["Fixture"]}/{r["Check"]}: {r["Details"][:400]}',flush=True)
    # A method FAIL is an observed result; subsequent families must still execute.
    return 0

if __name__=='__main__':sys.exit(main())
