"""Inference and explanations of exactly three frozen saved states. Never fit."""
import argparse,csv,gzip,hashlib,io,json,os,sys,time,traceback
from pathlib import Path
from batch_common import *
def dataframe(pin):
    import pandas as pd
    b=checked(pin);b=gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
    return pd.read_csv(io.BytesIO(b),dtype={'Row_ID':str,'Source_Row_ID':str,'External_Row_ID':str},keep_default_na=False,float_precision='round_trip')
def feature_frame(q,domain,external=False):
    import numpy as np,pandas as pd
    columns=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'];p=q['Inputs'][domain+'_EXPANDED']
    # Read predictors and IDs ONLY. Real attrition labels never enter explanation inputs.
    raw=pd.read_csv(io.BytesIO(checked(p)),dtype=str,keep_default_na=False,usecols=['Row_ID',*columns])
    shared(raw.Row_ID.is_unique and raw.Row_ID.map(lambda i:bool(i) and i==i.strip()).all(),'Missing/duplicate/invalid employee ID in '+domain)
    x=raw.set_index('Row_ID')[columns].copy()
    for c in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']:x[c]=x[c].map(lambda v:float(v) if v!='' else np.nan).astype(float)
    if q['Kind']=='LR':
        rows=list(csv.DictReader(io.StringIO(checked(q['Marital_Map']).decode('utf-8-sig'))));mapping={r['Source category']:r['Mapping B'] for r in rows if r['Source dataset']==domain}
        need(mapping,'Registered LR marital mapping absent')
        x['Marital_Status']=x.Marital_Status.map(lambda v:'' if v=='' else mapping[v])
    elif external:
        policy=obj(q['Policy']);sm=dict(policy['Marital_Mappings'][q['Source_Domain']]);em=dict(policy['Marital_Mappings'][domain]);reverse={}
        for k,v in sorted(sm.items()):reverse.setdefault(v,k)
        x['Marital_Status']=x.Marital_Status.map(lambda v:'' if v=='' else reverse[em[v]])
    x.attrs['Data_Role']='EXTERNAL' if external else 'SOURCE_HELD_OUT'
    return x
def prediction_ids(q,pin,external=False):
    df=dataframe(pin);col=('External_Row_ID' if external else 'Source_Row_ID') if q['Kind']=='LR' else 'Row_ID'
    if q['Kind']!='LR':
        shared(set(df.Probability_Stream)=={'RAW','CALIBRATED'},'Prediction stream coverage differs')
        sub=df[df.Probability_Stream=='CALIBRATED'];ids=sub[col].tolist()
        shared(df[df.Probability_Stream=='RAW'][col].tolist()==ids,'Saved raw/calibrated ID order differs')
    else:ids=df[col].tolist()
    shared(len(ids)==len(set(ids)) and all(isinstance(i,str) and i for i in ids),'Saved prediction IDs invalid/duplicated')
    return ids
def shared_stage(run):
    import numpy as np,pandas as pd
    from strict_backgrounds import compare_strict_backgrounds
    integrity(run);units=read(run/'private/Unit_Bindings.json');lr=units['P04']['Selected_Request'];targets=list(csv.DictReader(io.StringIO(checked(lr['Targets']).decode('utf-8-sig'))));eligible={};sets={};common=None
    for domain,cohort,n in [('HR','HR_Primary',279),('IBM','IBM',1470)]:
        t=[r for r in targets if r['Cohort']==cohort];shared(len(t)==1,'Ambiguous cohort registration');col=t[0]['Target'];data=pd.read_csv(io.BytesIO(checked(lr['Inputs'][domain+'_EXPANDED'])),dtype=str,keep_default_na=False,usecols=['Row_ID',col]);ids=data.loc[data[col]!='','Row_ID'].tolist();shared(len(ids)==len(set(ids))==n,'Eligible cohort count differs: '+cohort);eligible[domain]=ids
    # All three memberships are checked BEFORE sampling/sharing any background.
    for proc in ORDER:
        q=units[proc]['Selected_Request'];parent,held=memberships(q);shared(q['Configuration']=='EXPANDED' and q['Source_Domain']=='HR' and q['External_Domain']=='IBM','Wrong Expanded direction')
        if common is None:common=(parent,held)
        shared(set(parent)==set(common[0]) and set(held)==set(common[1]),'FOLD_MEMBERSHIP_MISMATCH: P04 CB04 LG04 differ; no shared background')
        meta=obj(q['Component']['Metadata']);meta=meta.get('Meta',meta);shared((meta['Parent_IDs'] if q['Kind']=='LR' else meta['Source_IDs'])==parent,'Fitted parent/order differs')
        src=feature_frame(q,'HR');ext=feature_frame(q,'IBM',True);shared(set(parent)|set(held)==set(eligible['HR']) and set(eligible['HR'])<=set(src.index),'HR Primary partition differs')
        shared(prediction_ids(q,q['Heldout'])==held,'Heldout saved ID order differs');master=prediction_ids(q,q['External'],True);shared(master==list(ext.index)==eligible['IBM'],'IBM external master/eligible IDs differ');sets[proc]={'Source_Training':parent,'Source_Held_Out':held,'External_Master':master}
    parent,held=common;external=prediction_ids(lr,lr['External_Eligible'],True);shared(external==eligible['IBM'],'IBM saved eligible ID order differs');seed=json.loads(units['P04']['Background']['SeedSequence_JSON']);rep=int(lr['Repetition']);fold=int(lr['Fold']);shared(seed==[61203,2,1,rep,fold] and all(json.loads(units[p]['Background']['SeedSequence_JSON'])==seed for p in ORDER),'Wrong HR source-training background seed')
    ordered=sorted(parent);rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed)));bg=ordered if len(ordered)<=100 else [ordered[i] for i in rng.choice(len(ordered),size=100,replace=False)];shared(set(bg)<=set(parent) and not set(bg)&(set(held)|set(external)) and len(bg)==len(set(bg))==min(100,len(parent)),'Background isolation/count failure')
    comparisons=compare_strict_backgrounds(units['P04']['Matched_Strict'],parent,held,bg);put(run/'private/Strict_Background_Comparisons.json',comparisons)
    shared(not any(v['Status']=='DIFFERENT_WITH_IDENTICAL_MEMBERSHIPS' for v in comparisons.values()),'MATCHED_STRICT_BACKGROUND_MISMATCH: see saved P03/CB03 comparisons')
    members={'Source_Training':parent,'Source_Held_Out':held,'External_Eligible':external,'Background':bg,'Per_Unit':sets,'Background_SeedSequence':seed};put(run/'private/Shared_Memberships.json',members);pd.DataFrame({'Row_ID':bg,'Role':'HR_TRAINING_EXPANDED_BACKGROUND','Sampling_Order':range(len(bg))}).to_csv(run/'private/Background_Employee_IDs.csv',index=False)
    put(run/'private/Shared_Receipt.json',{'Status':'PASS','Source_Training_N':len(parent),'Source_Held_Out_N':len(held),'External_Eligible_N':1470,'Background_N':len(bg),'Background_ID_Order_SHA256':digest(jb(bg)),'Memberships':file_pin(run/'private/Shared_Memberships.json'),'Background_ID_File':file_pin(run/'private/Background_Employee_IDs.csv'),'Strict_Background_Comparisons':file_pin(run/'private/Strict_Background_Comparisons.json'),'Three_Memberships_Match':True,'No_Model_Loads':True,'Study_Model_Fits':0});print('SHARED Expanded PASS:',len(held),'HR heldout;1470 IBM; HR training background',len(bg),flush=True)


def compare(a,b,atol,rtol):
    import numpy as np
    a=np.asarray(a,float);b=np.asarray(b,float);finite=a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all()
    return {'Status':'PASS' if finite and np.allclose(a,b,atol=atol,rtol=rtol) else 'FAIL','Maximum_Absolute_Difference':float(np.max(np.abs(a-b))) if finite and a.size else None,'ATOL':atol,'RTOL':rtol}
def check_close(a,b,atol,rtol,msg):
    r=compare(a,b,atol,rtol);need(r['Status']=='PASS',msg+': '+str(r));return r
def load_state(q,parent):
    import numpy as np
    if q['Kind']=='LR':
        features=loadmodule(q['Feature_Code'],q['Feature_Module_Name']);features.configure_verified_source_rank(q['Rank_Code']['Path'],q['Rank_Code']['SHA256']);sys.modules['step5_p7_verified_features']=features
        rt=loadmodule(q['Runtime_Code'],q['Runtime_Module_Name']);import joblib
        cal=joblib.load(q['Component']['Model']['Path']);pre=rt.fitted_preprocessor(cal);base=cal.calibrated_classifiers_[0].estimator;native=base.named_steps['lr']
        metadata=obj(q['Component']['Metadata']);metadata=metadata.get('Meta',metadata);state=metadata.get('Final_State_SHA256',metadata.get('Final_Preprocessor_State_SHA256'))
        shared(state and rt.digest(pre.state())==state,'Saved LR preprocessing state differs from fitting context')
        shared(list(pre.train_ids_)==parent,'Loaded LR preprocessing training IDs/order differ')
    else:
        routing=loadmodule(q['Routing_Code'],'s7_frozen_seed_routing');s4=routing.configure_tested_s4(q['Feature_Code']['Path'],q['Feature_Code']['SHA256'],q['Rank_Code']['Path'],q['Rank_Code']['SHA256']);import cloudpickle
        cal=cloudpickle.loads(checked(q['Component']['Model']));base=s4.raw_final_estimator(cal);pre=base.preprocess_;native=base.model_
        shared(pre.state()['Training_IDs_SHA256']==s4.ids_hash(parent),'Loaded nonlinear source-training membership differs')
        fit=obj(q['Fitting_Receipt']);flags=[fit[k] for k in ['External_Outcomes_Read',q['External_Domain']+'_Outcomes_Read'] if k in fit];shared(bool(flags) and all(v is False for v in flags),'Source-only historical fitting evidence missing')
        if hasattr(base,'procedure_'):need(base.procedure_.model_ is native and base.procedure_.preprocess_ is pre,'Saved seed-routing wrapper is not linked to its actual prediction state')
        need(list(base.columns)==['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'],'Native model is not registered Expanded schema')
    need(cal.ensemble is False and cal.method=='sigmoid' and len(cal.calibrated_classifiers_)==1,'Calibrated procedure is not the registered single final base')
    need(list(cal.classes_)==list(base.classes_)==list(native.classes_)==[0,1],'Positive attrition-class orientation differs')
    need(len(cal.calibrated_classifiers_[0].calibrators)==1,'Unexpected binary calibrator structure')
    register_verified_calibration(cal)
    return cal,base,pre,native
def canonical_state(cal,base,pre,native,proc):
    import numpy as np
    calibrator=cal.calibrated_classifiers_[0].calibrators[0]
    core={'Schema':'S6_FIRST_BATCH_FITTED_STATE_V1','Preprocessing':pre.state(),'Classes':list(base.classes_),'Calibrator':{'Class':type(calibrator).__name__,'a':float(calibrator.a_),'b':float(calibrator.b_)}}
    if proc=='P04':core['Native']={'coef':native.coef_.tolist(),'intercept':native.intercept_.tolist(),'Classes':native.classes_.tolist(),'Parameters':native.get_params(deep=False)}
    elif proc=='CB04':core['Native']={'Binary_State_SHA256':digest(native._serialize_model()),'Feature_Names':native.feature_names_,'Iteration_Audit':base.iteration_audit_}
    else:core['Native']={'Full_Model_Text':native.booster_.model_to_string(num_iteration=-1,start_iteration=0,importance_type='split').replace('\r\n','\n'),'Iteration_Audit':base.iteration_audit_}
    return jb(core)
def prediction_check(q,cal,base,x,ids,pin,external,folder):
    import numpy as np,pandas as pd
    from scipy.special import expit
    df=dataframe(pin);idcol=('External_Row_ID' if external else 'Source_Row_ID') if q['Kind']=='LR' else 'Row_ID';c=q['Component'];atol=c['ATOL'];rtol=c['RTOL'];checks=[]
    margin=np.asarray(base.decision_function(x),float).reshape(-1);raw=np.asarray(base.predict_proba(x),float)[:,1];prob=np.asarray(cal.predict_proba(x),float)[:,1]
    need(np.isfinite(margin).all() and np.isfinite(raw).all() and np.isfinite(prob).all(),'Nonfinite native margins/probabilities')
    checks.append({'Check':'RAW_MARGIN_TO_UNCALIBRATED_POSITIVE_PROBABILITY','Scale':'PROBABILITY_FROM_EXACT_FINAL_BASE','Observed':check_close(expit(margin),raw,atol,rtol,'Raw margin sigmoid differs from exact final base probability')})
    cc=cal.calibrated_classifiers_[0];linked=cc.calibrators[0].predict(margin)
    checks.append({'Check':'SAVED_CALIBRATOR_LINK_FROM_EXPLAINED_RAW_MARGIN','Scale':'CALIBRATED_PROBABILITY','Observed':check_close(linked,prob,atol,rtol,'Calibrator does not consume the explained raw margin')})
    streams=['CALIBRATED'] if q['Kind']=='LR' else ['RAW','CALIBRATED']
    for stream in streams:
        sub=df if q['Kind']=='LR' else df[df.Probability_Stream==stream]
        shared(sub[idcol].is_unique and set(ids)<=set(sub[idcol]),'Prediction evidence ID join failed')
        sub=sub.set_index(idcol).loc[ids];actual=prob if stream=='CALIBRATED' else raw;col='Calibrated_Probability' if q['Kind']=='LR' else 'Probability'
        if q['Kind']!='LR' and 'Model_State_SHA256' in sub:shared(set(sub.Model_State_SHA256)=={q['Component']['Model']['SHA256']},'Saved predictions bound to another fitted container')
        checks.append({'Check':'SAVED_'+stream+'_PREDICTION_AGREEMENT','Scale':stream+'_PROBABILITY','Observed':check_close(actual,sub[col].to_numpy(float),atol,rtol,'Saved '+stream+' prediction discrepancy')})
        # LR's saved RAW column belongs to the separate diagnostic model: never
        # compare this final-base margin with that stream, even after logit.
        if q['Kind']!='LR':
            margincol=next((k for k in ['Raw_Margin','Decision_Function','Margin'] if k in sub),None)
            if margincol:checks.append({'Check':'SAVED_RAW_MARGIN_AGREEMENT','Scale':'RAW_MARGIN','Observed':check_close(margin,sub[margincol].to_numpy(float),atol,rtol,'Saved raw margin discrepancy')})
    out=pd.DataFrame({'Row_ID':ids,'Final_Base_Raw_Margin':margin,'Final_Base_Probability':raw,'Calibrated_Probability':prob});out.to_csv(folder,index=False)
    limitation='No direct final-base held-out margin reference was saved for LR; agreement is established on the saved calibrated-probability scale through the exact fitted calibrator. The separate RAW diagnostic model was not loaded or used.' if q['Kind']=='LR' else 'Saved RAW probabilities are compared to sigmoid(raw margin); margins are never compared directly to probabilities. Direct saved margins are compared only where present.'
    return margin,checks,limitation
def lr_groups(pre,native,mapping):
    import numpy as np
    ct=pre.ct_;need(ct.remainder=='drop','Unexpected LR remainder transformation');enc=ct.named_transformers_['categorical'];need(enc.drop is None,'Unexpected LR one-hot dropped columns')
    groups={k:[] for k in mapping};raw_to_construct={v:k for k,v in mapping.items()};represented_to_raw=dict(zip(pre.model_columns_,pre.columns));start=ct.output_indices_['numeric'].start
    for j,col in enumerate(pre.num_):groups[raw_to_construct[represented_to_raw[col]]].append(start+j)
    offset=ct.output_indices_['categorical'].start
    for col,levels in zip(pre.cat_,enc.categories_):groups[raw_to_construct[col]]=list(range(offset,offset+len(levels)));offset+=len(levels)
    need(sorted(i for g in groups.values() for i in g)==list(range(native.coef_.shape[1])) and all(groups.values()),'LR encoded columns must belong to exactly one registered construct')
    return groups
def family_stage(run,proc):
    import numpy as np,pandas as pd,shap
    from scipy.special import expit
    need(proc in ORDER,'Only P04 CB04 LG04 Expanded outer units are authorized')
    started=time.perf_counter();folder=run/'families'/proc;folder.mkdir(exist_ok=True);receipt={'Unit':proc,'Status':'FAIL','Verified_Outputs':False,'Checks':[]}
    try:
        integrity(run);sr=read(run/'private/Shared_Receipt.json');shared(sr['Status']=='PASS','Shared check is not PASS');checked(sr['Memberships']);checked(sr['Background_ID_File']);members=read(run/'private/Shared_Memberships.json');u=read(run/'private/Unit_Bindings.json')[proc];q=u['Selected_Request'];settings=read(run/'private/Accepted_Settings.json');atol=settings['SHAP_Residual_Tolerance']['ATOL'];rtol=settings['SHAP_Residual_Tolerance']['RTOL']
        source=feature_frame(q,'HR');ext=feature_frame(q,'IBM',True);sourceids=members['Per_Unit'][proc]['Source_Held_Out'];externalids=members['External_Eligible'];bgids=members['Background'];parent=members['Per_Unit'][proc]['Source_Training']
        shared(len(sourceids)==sr['Source_Held_Out_N'] and len(externalids)==1470,'Explanation population count differs');mapping=json.loads(u['Model']['Scientific_Construct_To_Native_Input_JSON']);constructs=json.loads(u['Model']['Constructs_JSON']);need(constructs==list(mapping) and len(constructs)==8,'Construct/input map differs')
        cal,base,pre,native=load_state(q,parent);receipt.update(Unit=q['Unit_ID'],Source_N=len(sourceids),External_N=len(externalids),Background_N=len(bgids),Signed_Construct_Count=8,Matched_Strict_Backgrounds=obj(sr['Strict_Background_Comparisons']))
        background=source.loc[bgids].copy();populations={'SOURCE_HELD_OUT':source.loc[sourceids].copy(),'EXTERNAL_IBM':ext.loc[externalids].copy()}
        background.to_csv(folder/'Background_Raw_Registered_Inputs.csv',index_label='Row_ID');zbg=pre.transform(background)
        if proc=='P04':
            zbg=zbg.toarray() if hasattr(zbg,'toarray') else np.asarray(zbg,float);groups=lr_groups(pre,native,mapping);put(folder/'Encoded_Construct_Groups.json',groups)
            names=pre.ct_.get_feature_names_out().tolist();need(len(names)==native.coef_.shape[1],'Encoded name/coefficient width differs')
            emap=[{'Encoded_Index':j,'Fitted_Encoded_Predictor':names[j],'Registered_Construct':c,'Registered_Raw_Input':mapping[c]} for c,indices in groups.items() for j in indices]
            need(len(emap)==len({r['Encoded_Index'] for r in emap})==len(names),'Every encoded predictor must map exactly once')
            pd.DataFrame(sorted(emap,key=lambda r:r['Encoded_Index'])).to_csv(folder/'Encoded_Predictor_Construct_Map.csv',index=False)
            receipt['All_Encoded_Predictors_Mapped_Exactly_Once']=True
        else:
            need(list(zbg.columns)==list(pre.output_columns_) and len(zbg.columns)==8,'Each native construct must map to exactly one fitted input column')
            expectednames=list(native.feature_names_) if proc=='CB04' else list(native.booster_.feature_name());need(list(zbg.columns)==expectednames,'Native fitted feature order differs from saved preprocessing')
            put(folder/'Native_Construct_Groups.json',{c:[str(zbg.columns[list(pre.columns).index(mapping[c])])] for c in constructs})
            # Native-category transformations are column-separable. Exercise the
            # actual saved transform: changing one construct must not alter any
            # other transformed column. This permits the same exact construct
            # game after frozen preprocessing without duplicate hybrid IDs being
            # sent through an employee-ID-checked preprocessor.
            sample=pd.concat(list(populations.values())).iloc[:6].copy();zs=pre.transform(sample)
            for c in pre.columns:
                trial=sample.copy();trial[c]=background.iloc[0][c];zt=pre.transform(trial);other=[v for j,v in enumerate(zs.columns) if pre.columns[j]!=c]
                need(zs[other].equals(zt[other]),'Saved transform couples constructs: '+c)
            receipt['Construct_Separable_Saved_Preprocessing_Check']='PASS'
        if proc=='P04':pd.DataFrame(zbg,index=bgids).to_csv(folder/'Background_Fitted_Transformation.csv',index_label='Row_ID')
        else:zbg.to_csv(folder/'Background_Fitted_Transformation.csv',index_label='Row_ID')
        need(sha(run/'method/accepted_method.py')==read(run/'reports/Input_Binding.json')['Accepted_Implementation_SHA256'],'Accepted exact method changed')
        accepted=loadmodule(file_pin(run/'method/accepted_method.py'),'s6_accepted_method')
        full_state=canonical_state(cal,base,pre,native,proc);(folder/'Fitted_State_BEFORE.json').write_bytes(full_state);fixed=pd.concat([*list(populations.values()),background]);shared(fixed.index.is_unique,'Source/background/external IDs overlap');rawbefore=np.asarray(base.decision_function(fixed),float)
        prediction_records=[];methodchecks=[];runtime_records=[];maxerror=0.;references=[];limitations=[]
        if proc=='P04':explainer=shap.LinearExplainer(native,shap.maskers.Independent(zbg,max_samples=len(zbg)),link=shap.links.identity)
        elif proc=='CB04':
            from catboost import Pool
            n=int(base.iteration_audit_['Prediction_Iteration_Count']);need(n==int(native.tree_count_),'Native CatBoost SHAP would explain a different tree range; stop; no truncation/substitution')
            need(list(native.get_cat_feature_indices())==list(pre.cat_indices_),'Actual CatBoost categorical indices differ')
            reference_pool=Pool(zbg,cat_features=list(pre.cat_indices_))
        else:
            iteration=int(base.iteration_audit_['Prediction_Iteration_Count'])
            def native_raw(z):return np.asarray(native.predict(z,raw_score=True,num_iteration=iteration,validate_features=True),float).reshape(-1)
            check_close(native_raw(zbg),base.decision_function(background),atol,rtol,'Native LightGBM score differs from exact saved procedure')
        def explain(xx,variant='A'):
            t=time.perf_counter();z=pre.transform(xx)
            if proc=='P04':
                z=z.toarray() if hasattr(z,'toarray') else np.asarray(z,float);e=explainer(z);encoded=np.asarray(e.values,float);v=np.column_stack([encoded[:,groups[c]].sum(1) for c in constructs]);b=np.asarray(e.base_values,float)
                need(encoded.shape==(len(xx),native.coef_.shape[1]) and np.isfinite(encoded).all(),'Invalid encoded attribution shape/values')
                check_close(v.sum(1),encoded.sum(1),atol,rtol,'Signed eight-construct total differs from encoded total')
                if b.ndim==0:b=np.repeat(b,len(xx))
                extra={'Encoded':encoded,'Transformed':z}
            elif proc=='CB04':
                # Only employee IDs enter the accepted placeholder function;
                # no target vector, labels, eligibility values or features do.
                labels=accepted.placeholder_labels(xx.index,variant);a=np.asarray(native.get_feature_importance(data=Pool(z,label=labels,cat_features=list(pre.cat_indices_)),reference_data=reference_pool,type='ShapValues',thread_count=1),float)
                need(a.shape==(len(xx),9),'Unexpected binary native CatBoost SHAP shape');v=np.column_stack([a[:,list(pre.columns).index(mapping[c])] for c in constructs]);b=a[:,-1];extra={'Placeholder_Variant':variant,'Labels_From':'ID_HASH_ONLY','Reference_Pool_Label':'ABSENT'}
            else:
                # This is the UNCHANGED accepted exact enumerator. Inputs are the
                # eight intact native columns, using this model's own fitted
                # source-only transform and its recorded prediction tree range.
                parts=[];bases=[];details=[];chunk_size=32
                for offset in range(0,len(z),chunk_size):
                    block=z.iloc[offset:offset+chunk_size]
                    aa,bb,st=accepted.exact_construct_shap(native_raw,block,zbg,list(z.columns),max_predict_rows=5000)
                    need(st['Coalitions_Per_Row']==256 and st['Approximation'] is False and st['Background_Rows']==len(zbg),'Exact256-subset/background contract changed')
                    parts.append(aa);bases.append(bb);details.append(st)
                    print('LG04 exact256 subsets: rows',offset+1,'to',offset+len(block),'of',len(z),'same HR background',len(zbg),'seconds',round(st['Seconds'],3),flush=True)
                a=np.vstack(parts);b=np.concatenate(bases);v=np.column_stack([a[:,list(pre.columns).index(mapping[c])] for c in constructs])
                extra={'Definition':'Exact empirical-background construct Shapley, unchanged accepted implementation per bounded employee chunk','Constructs':8,'Coalitions_Per_Row':256,'Employee_Chunk_Size':chunk_size,'Background_Rows':len(zbg),'Explained_Rows':len(z),'Seconds':sum(d['Seconds'] for d in details),'Model_Prediction_Rows':sum(d['Model_Prediction_Rows'] for d in details),'Prediction_Calls':sum(d['Prediction_Calls'] for d in details),'Approximation':False,'Chunks':details,'Coalition_Weights_Changed':False,'Background_Changed':False}
            return v,b,extra,time.perf_counter()-t
        for pop,x in populations.items():
            ids=list(x.index);pin=q['Heldout'] if pop=='SOURCE_HELD_OUT' else q['External'];raw,pchecks,lim=prediction_check(q,cal,base,x,ids,pin,pop!='SOURCE_HELD_OUT',folder/(pop+'_Prediction_Agreement.csv'));prediction_records.append({'Population':pop,'Checks':pchecks});limitations.append(lim)
            if pop!='SOURCE_HELD_OUT' and q['Kind']=='LR':prediction_check(q,cal,base,x,ids,q['External_Eligible'],True,folder/(pop+'_Eligible_Prediction_Agreement.csv'))
            if proc=='LG04':check_close(native_raw(pre.transform(x)),raw,atol,rtol,'Native LightGBM evaluation prediction interface differs')
            before=canonical_state(cal,base,pre,native,proc);v,b,extra,seconds=explain(x);after=canonical_state(cal,base,pre,native,proc);need(before==after,'Explanation mutated fitted state')
            need(v.shape==(len(ids),8) and b.shape==(len(ids),) and np.isfinite(v).all() and np.isfinite(b).all(),'Nonfinite or misaligned attribution outputs')
            reconstruction=check_close(b+v.sum(1),raw,atol,rtol,'Construct contributions fail raw-margin reconstruction');maxerror=max(maxerror,reconstruction['Maximum_Absolute_Difference'])
            baseline=check_close(b,np.repeat(np.asarray(base.decision_function(background),float).mean(),len(ids)),atol,rtol,'Baseline differs from native raw source-background mean')
            checks={'Population':pop,'N':len(ids),'Employee_ID_Order_SHA256':digest(jb(ids)),'Reconstruction':reconstruction,'Background_Mean':baseline,'State_BEFORE_SHA256':digest(before),'State_AFTER_SHA256':digest(after),'Same_Background_IDs_SHA256':digest(jb(bgids))}
            if proc=='CB04':
                vv,bb,_,ss=explain(x,'B');checks['Placeholder_Attribution_Invariance']=check_close(vv,v,atol,rtol,'Actual-state placeholder attribution invariance failed');checks['Placeholder_Baseline_Invariance']=check_close(bb,b,atol,rtol,'Actual-state placeholder baseline invariance failed');runtime_records.append({'Population':pop,'Role':'ALL_EMPLOYEES_PLACEHOLDER_B_INVARIANCE','Seconds':ss})
            # A bounded repeat/reorder check of the same employees in this unit.
            order=list(range(min(3,len(x))))[::-1];sv,sb,_,ss=explain(x.iloc[order]);checks['Repeat_Reorder_Attributions']=check_close(sv,v[order],atol,rtol,'Reproducibility/row ordering failed');checks['Repeat_Reorder_Baselines']=check_close(sb,b[order],atol,rtol,'Reordered baselines differ');runtime_records.append({'Population':pop,'Role':'REPEAT_REORDER_FIRST3','Seconds':ss})
            records=pd.DataFrame(v,columns=constructs);records.insert(0,'Row_ID',ids);records['Population']=pop;records['Baseline_Raw_Margin']=b;records['Native_Raw_Margin']=raw;records['Reconstructed_Raw_Margin']=b+v.sum(1);records['Reconstruction_Error']=b+v.sum(1)-raw;records['Model_SHA256']=q['Component']['Model']['SHA256'];records['Background_ID_Order_SHA256']=digest(jb(bgids));path=folder/(pop+'_Construct_Attributions.csv');records.to_csv(path,index=False,float_format='%.17g')
            reloaded=pd.read_csv(path,dtype={'Row_ID':str},float_precision='round_trip');shared(reloaded.Row_ID.tolist()==ids,'Saved explanation employee order changed');check_close(reloaded[constructs].to_numpy(float),v,atol,rtol,'Saved contribution CSV differs')
            if proc=='P04':np.savez_compressed(folder/(pop+'_Encoded_Attributions.npz'),values=extra['Encoded'],row_ids=np.array(ids,dtype=str),transformed=extra['Transformed'])
            runtime_records.append({'Population':pop,'Role':'PRIMARY_EXPLANATION','Seconds':seconds,'Exact_Statistics':extra if proc=='LG04' else None});methodchecks.append(checks);references.append(file_pin(path));print(proc,pop,len(ids),'employees; reconstruction max',reconstruction['Maximum_Absolute_Difference'],'seconds',round(seconds,3),flush=True)
        final_state=canonical_state(cal,base,pre,native,proc);(folder/'Fitted_State_AFTER.json').write_bytes(final_state);need(final_state==full_state,'Fitted state changed across family execution');preservation=check_close(base.decision_function(fixed),rawbefore,0,0,'Raw predictions changed after explanation');integrity(run)
        pd.DataFrame({'Row_ID':fixed.index,'Raw_BEFORE':rawbefore,'Raw_AFTER':np.asarray(base.decision_function(fixed),float)}).to_csv(folder/'State_Prediction_Preservation.csv',index=False)
        put(folder/'Prediction_Checks.json',prediction_records);put(folder/'Method_Checks.json',methodchecks);put(folder/'Runtime_Records.json',runtime_records)
        files=[p for p in folder.iterdir() if p.is_file()];receipt.update(Status='VERIFIED',Verified_Outputs=True,Max_Reconstruction_Error=maxerror,Prediction_Check='PASS',Family_Method_Check='PASS',State_Preservation='PASS',State_BEFORE_SHA256=digest(full_state),State_AFTER_SHA256=digest(final_state),Prediction_Preservation=preservation,Family_Method_ID=u['Explainer']['Method_ID'],Model_Container=q['Component']['Model'],Exact_Final_Base_Only=True,Separate_Raw_Diagnostic_Loaded=False,Background_ID_Order_SHA256=digest(jb(bgids)),Prediction_Comparison_Limitations=list(dict.fromkeys(limitations)),Outputs=[{'File':p.name,'SHA256':sha(p),'Bytes':p.stat().st_size} for p in files],Raw_Scale='POSITIVE_ATTRITION_CLASS_MARGIN',ATOL=atol,RTOL=rtol,Study_Model_Fits=0,Single_Fold_Is_Not_Stability_Evidence=True,Frozen_Receipt_SHA256=RECEIPT_SHA,Batch_Input_Binding=file_pin(run/'reports/Input_Binding.json'),Shared_Receipt=file_pin(run/'private/Shared_Receipt.json'),Accepted_Method_Code=file_pin(run/'method/accepted_method.py'),Environment_Receipt=file_pin(run/'environment/Environment_Receipt.json'),Imported_Environment=file_pin(run/'environment'/('Actual_Imported_'+proc+'.json')))
    except Exception as ex:
        receipt.update(Status='FAIL',Verified_Outputs=False,Reason=type(ex).__name__+': '+str(ex));(folder/'Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
        if isinstance(ex,SharedFailure) and not (run/'reports/Batch_Stop.json').exists():put(run/'reports/Batch_Stop.json',{'Reason':str(ex),'Scope':'SHARED_INPUT_OR_MEMBERSHIP','Stop_Further_Families':True})
    finally:
        put(folder/'Fitting_Guard_Audit.json',guard_audit());receipt['Fitting_Guard_Audit']=file_pin(folder/'Fitting_Guard_Audit.json')
        receipt['Observed_Runtime_Seconds']=time.perf_counter()-started;put(folder/'Verification_Receipt.json',receipt);print(proc,receipt['Status'],receipt.get('Reason',''),flush=True)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);parser.add_argument('--stage',choices=['GUARD_SELF_TEST','SHARED',*ORDER],required=True);a=parser.parse_args();run=Path(a.run)
    # Imports finish before applying the no-fitting guard. Importing never fits
    # study models; all runtime fit/fit_transform/train calls are prohibited.
    try:
        import numpy,pandas,scipy,sklearn,shap,catboost,lightgbm,joblib,cloudpickle,threadpoolctl,platform
        from threadpoolctl import threadpool_limits
        er=read(run/'environment/Environment_Receipt.json');actual=obj(er['Actual']);shared(platform.python_version()==actual['Python'],'Worker Python changed after environment binding')
        imported={}
        for name,module in {'numpy':numpy,'pandas':pandas,'scipy':scipy,'scikit-learn':sklearn,'shap':shap,'catboost':catboost,'lightgbm':lightgbm,'joblib':joblib,'cloudpickle':cloudpickle,'threadpoolctl':threadpoolctl}.items():
            version=str(getattr(module,'__version__',md.version(name)));location=Path(module.__file__).resolve()
            shared(version==actual['Packages'][name]['Version'] and location.is_relative_to(Path(actual['Prefix']).resolve()),'Actual imported package identity differs: '+name)
            imported[name]={'Version':version,'Location':str(location)}
        put(run/'environment'/('Actual_Imported_'+a.stage+'.json'),{'Python':platform.python_version(),'Packages':imported})
    except Exception as ex:
        result={'Status':'NOT RUN','Reason':'Shared worker environment identity failure: '+str(ex),'Verified_Outputs':False}
        dest=run/'reports/Fitting_Guard_SelfTest.json' if a.stage=='GUARD_SELF_TEST' else run/'private/Shared_Receipt.json' if a.stage=='SHARED' else run/'families'/a.stage/'Verification_Receipt.json';put(dest,result)
        if not (run/'reports/Batch_Stop.json').exists():put(run/'reports/Batch_Stop.json',{'Reason':result['Reason'],'Scope':'SHARED_ENVIRONMENT_IDENTITY','Stop_Further_Families':True})
        print(result['Reason'],flush=True);return
    initialize_inference_guard();sys.setprofile(fit_guard)
    try:
        with threadpool_limits(1):
            if a.stage=='GUARD_SELF_TEST':
                from guard_tests import run_guard_tests
                try:result=run_guard_tests()
                except Exception as ex:
                    result={'Status':'FAIL','Reason':str(ex),'Guard_Audit':guard_audit()};put(run/'reports/Batch_Stop.json',{'Reason':'Fitting guard regression tests failed: '+str(ex),'Scope':'SHARED_GUARD_POLICY','Stop_Further_Families':True})
                    (run/'reports/Guard_SelfTest_Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
                put(run/'reports/Fitting_Guard_SelfTest.json',result);print('GUARD SELF-TEST:',result['Status'],flush=True)
            elif a.stage=='SHARED':
                try:shared_stage(run)
                except Exception as ex:
                    put(run/'private/Shared_Receipt.json',{'Status':'FAIL','Reason':str(ex)});put(run/'reports/Batch_Stop.json',{'Reason':str(ex),'Scope':'SHARED_MEMBERSHIP_OR_INPUT','Stop_Further_Families':True});(run/'reports/Shared_Traceback.txt').write_text(traceback.format_exc(),encoding='utf-8');print('SHARED FAIL:',ex,flush=True)
            else:family_stage(run,a.stage)
    finally:sys.setprofile(None)
if __name__=='__main__':main()
