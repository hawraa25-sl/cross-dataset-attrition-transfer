"""Saved-explanation stability stages. No fitted-model deserialization or prediction."""
from stability_common import *
from stability_math import *
from stability_values import *
from stability_values import definition as construct_definition
import argparse,traceback,time
from collections import defaultdict

def base_fields(r,level='OUTER_UNIT'):
    m=r['Model'];return {'Unit':m['Fitting_Unit_ID'],'Procedure':m['Procedure_ID'],'Direction':m['Direction'],'Source_Cohort':m['Source_Cohort'],'External_Cohort':m['External_Cohort'],'Source_Target':m['Source_Target'],'External_Target':m['External_Target'],'Configuration':m['Configuration'],'Model_Family':m['Model_Family'],'Output_Scale':'RAW_POSITIVE_ATTRITION_CLASS_MARGIN','Repetition':int(m['Repetition']),'Fold':int(m['Outer_Fold']),'Level':level,'Fit_Scope':m['Fit_Scope']}
def output_rows_importance(base,pop,i,n,names,level=None):
    s=shares(i);rk=ranks(i)[0];top,valid,tie=top_mask(i,names,3 if len(names)==4 else 5);return [{**base,'Population':pop,'Construct':c,'Importance':float(i[j]),'Share':s[j],'Rank':rk[j],'Unique_Employees':n,'Top_Set_Member':bool(top[0,j]),'Boundary_Tie':bool(tie[0]),'Status':'DEFINED' if np.isfinite(s[j]) else 'UNDEFINED','Reason':'' if np.isfinite(s[j]) else 'ALL_ZERO_IMPORTANCE'} for j,c in enumerate(names)]
def comparison_row(base,a,b,names,source_n,external_n):
    values,extra=pair_metrics(a,b,names,3 if len(names)==4 else 5);row={**base,'Source_Unique_N':source_n,'External_Unique_N':external_n,'Evaluable_Constructs':len(names),'Source_Top_Set_JSON':json.dumps([c for j,c in enumerate(names) if extra['Source_Top'][0,j]]),'External_Top_Set_JSON':json.dumps([c for j,c in enumerate(names) if extra['External_Top'][0,j]]),'Source_Boundary_Tie':bool(extra['Source_Boundary_Tie'][0]),'External_Boundary_Tie':bool(extra['External_Boundary_Tie'][0])}
    st=set(json.loads(row['Source_Top_Set_JSON']));et=set(json.loads(row['External_Top_Set_JSON']));row.update(Only_Source_Top_JSON=json.dumps(sorted(st-et)),Only_External_Top_JSON=json.dumps(sorted(et-st)))
    for metric,array in values.items():
        value=array[0];reason='' if np.isfinite(value) else 'CONSTANT_RANK_VECTOR_OR_ALL_ZERO_IMPORTANCE' if metric in ['SPEARMAN_RANK','KENDALL_TAUB'] else 'ZERO_TOTAL_OR_ZERO_NORM';row[metric]=value;row[metric+'_Reason']=reason
    return row

def rules(run):
    reg=read(run/'private/Metric_Register.json');expected=read(run/'code/Expected_Metric_Definitions.json');actual={r['Metric_ID']:r for r in reg};gaps=[]
    for mid,fields in expected.items():
        need(mid in actual,'Required frozen metric absent: '+mid)
        for key,value in fields.items():need(actual[mid][key]==value,'Frozen metric definition differs from implemented rule: '+mid+'/'+key)
    if not any('COEFFICIENT' in key and ('SIGN_CHANGE' in key or 'REVERSAL' in key) for key in actual):gaps.append({'Check_ID':'LR_COEFFICIENT_SIGN_CHANGE_RULE_NOT_SPECIFIED','Status':'NOT VERIFIED','Critical':True,'Affected_Output':'Step6_LR_Coefficient_Sign_Changes.csv','Reason':'v6 LR_COEFFICIENT_OR specifies coefficients, coding/references and units, but no across-refit sign-change comparison/counting rule. Attribution SIGN_REVERSAL uses correlation/contrast and is not a coefficient rule. Raw per-term coefficient evidence and positive/negative/zero counts are supplied; no reversal rate is invented.'})
    return gaps

def units(run):
    integrity(run);records=read(run/'private/Records.json');index={};unit_tables={};all_importance=[];all_directions=[];all_pairs=[];coefficients=[];gaps=rules(run)
    for number,(uid,record) in enumerate(records.items(),1):
        r=record['Receipt_Data'];names=record['Constructs'];folder=Path(record['Folder']);state=read(folder/'Fitted_State_BEFORE.json');base=base_fields(record,'OUTER_UNIT' if record['Model']['Fit_Scope']=='OUTER_SOURCE_REFIT' else 'FULL_SOURCE_EXTERNAL');datasets={}
        for filename in record['Attribution_Files']:
            data=pd.read_csv(folder/filename,dtype={'Row_ID':str},float_precision='round_trip');ids=data.Row_ID.tolist();need(len(ids)==len(set(ids)),'Duplicate explanation employees: '+uid);need(set(names)<=set(data),'Missing construct contribution: '+uid);phi=data[names].to_numpy(float);raw=data.Native_Raw_Margin.to_numpy(float);baseline=data.Baseline_Raw_Margin.to_numpy(float);need(np.isfinite(phi).all() and np.isfinite(raw).all() and np.isfinite(baseline).all(),'Nonfinite saved attribution: '+uid);need(np.allclose(baseline+phi.sum(1),raw,atol=1e-6,rtol=1e-6),'Saved raw reconstruction mismatch: '+uid);need(set(data.Model_SHA256)=={record['Model']['Model_Recorded_SHA256']},'Contribution model hash differs');need(set(data.Background_ID_Order_SHA256)=={r['Background_ID_Order_SHA256']},'Contribution background differs')
            pop='SOURCE_HELD_OUT' if ids==record['Held'] and ids else 'EXTERNAL' if ids==record['External'] else None;need(pop is not None,'Output employees do not match registered source/external membership: '+uid);datasets[pop]=(ids,phi)
        need(set(datasets)==({'SOURCE_HELD_OUT','EXTERNAL'} if record['Model']['Fit_Scope']=='OUTER_SOURCE_REFIT' else {'EXTERNAL'}),'Population mismatch: '+uid);srcids,srcphi=datasets.get('SOURCE_HELD_OUT',([],np.empty((0,len(names)))));extids,extphi=datasets['EXTERNAL'];need(not set(srcids)&set(extids),'Source/external employee overlap');need(len(srcids)==r['Source_N'] and len(extids)==r['External_N'],'Receipt/output counts differ')
        if srcids:need(len(srcids)==len(set(srcids)) and len(record['Parents'])+len(srcids)==int(record['Model']['Source_Eligible_N']),'Outer source partition count differs')
        need(len(record['Members']['Background'])==100 and set(record['Members']['Background'])<=set(record['Parents']) and not set(record['Members']['Background'])&set(srcids),'Saved background not source-training only')
        if record['Model']['Fit_Scope']=='FULL_SOURCE' and record['Model']['Procedure_ID'] not in ['CB01','LG01','CB01_RM','CB01_TP','LG01_RM','LG01_TP']:
            dest=run/'units'/uid;dest.mkdir();put(dest/'Inventory_Only.json',{'Status':'VERIFIED_INPUT_INVENTORY_ONLY','Receipt':record['Receipt'],'External_Unique_N':len(extids),'No_Extra_Comparison':True});index[uid]={'Inventory_Only':pin(dest/'Inventory_Only.json')};print('STABILITY INVENTORY ONLY',number,'/148',uid,flush=True);continue
        srcnum,srccat=represented_values(record,state,record['Request']['Source_Domain'],srcids);extnum,extcat=represented_values(record,state,record['Request']['External_Domain'],extids);definition=construct_definition(record,state,srccat,extcat)
        # LR signed encoded values must reproduce the already-grouped outputs.
        if record['Request']['Kind']=='LR':
            groups=read(folder/'Encoded_Construct_Groups.json')
            for pop,(ids,phi) in datasets.items():
                savedname=next(x['File'] for x in r['Outputs'] if x['File'].endswith('_Encoded_Attributions.npz') and (folder/x['File']).stem.startswith(Path(next(f for f in record['Attribution_Files'] if pd.read_csv(folder/f,usecols=['Row_ID'],dtype=str).Row_ID.tolist()==ids)).stem.replace('_Construct_Attributions','')))
                with np.load(folder/savedname,allow_pickle=False) as z:
                    need(z['row_ids'].tolist()==ids,'Encoded attribution ID order differs');summed=np.column_stack([z['values'][:,groups[c]].sum(1) for c in names]);need(np.allclose(summed,phi,atol=1e-6,rtol=1e-6),'Signed encoded/grouped contributions differ')
            if srcids:coefficients.extend(lr_evidence(record,state,definition))
        importance_rows=[];direction_rows=[];di={};point_imp={}
        for pop,(ids,phi) in datasets.items():
            i=importance(phi);point_imp[pop]=i;importance_rows.extend(output_rows_importance(base,pop,i,len(ids),names));n,c=(srcnum,srccat) if pop=='SOURCE_HELD_OUT' else (extnum,extcat);slots,vals,signs,dr=direction_slots(phi,n,c,definition);di[pop]=(slots,vals,signs)
            direction_rows.extend([{**base,'Population':pop,**row} for row in dr])
        pair=None
        if srcids:
            pair=comparison_row(base,point_imp['SOURCE_HELD_OUT'],point_imp['EXTERNAL'],names,len(srcids),len(extids));need(di['SOURCE_HELD_OUT'][0]==di['EXTERNAL'][0],'Direction slot/reference mismatch');dv,de=paired_direction(di['SOURCE_HELD_OUT'][2],di['EXTERNAL'][2]);slots=di['SOURCE_HELD_OUT'][0];reversed_slots=[list(slots[j]) for j in range(len(slots)) if de['Reversed'][0,j]];pair.update(DIRECTION_AGREEMENT=dv['DIRECTION_AGREEMENT'][0],DIRECTION_AGREEMENT_Reason='' if de['Eligible_Count'][0]>0 else 'NO_ELIGIBLE_NONZERO_DIRECTION_PAIRS',SIGN_REVERSAL_COUNT=dv['SIGN_REVERSAL_COUNT'][0],SIGN_REVERSAL_COUNT_Reason='' if de['Eligible_Count'][0]>0 else 'NO_ELIGIBLE_NONZERO_DIRECTION_PAIRS',Eligible_Direction_Slots=int(de['Eligible_Count'][0]),Eligible_Direction_Constructs=len({slots[j][0] for j in range(len(slots)) if de['Eligible'][0,j]}),Reversed_Constructs_JSON=json.dumps(sorted({s[0] for s in reversed_slots})),Reversed_Slots_JSON=json.dumps(reversed_slots),Both_Near_Zero_Slots=int(de['Both_Near_Zero'][0]),One_Near_Zero_Slots=int(de['One_Near_Zero'][0]),Unavailable_Direction_Slots=int(de['Unavailable'][0]));all_pairs.append(pair)
        dest=run/'units'/uid;dest.mkdir();np.savez_compressed(dest/'Prepared.npz',source_phi=srcphi,external_phi=extphi,source_numeric=srcnum,external_numeric=extnum,source_category=srccat,external_category=extcat,source_ids=np.asarray(srcids,dtype=str),external_ids=np.asarray(extids,dtype=str));put(dest/'Definition.json',definition);put(dest/'Record.json',{'Base':base,'Importance':{p:v.tolist() for p,v in point_imp.items()},'Source_N':len(srcids),'External_N':len(extids),'Background_IDs':record['Members']['Background'],'Receipt':record['Receipt']});index[uid]={'Prepared':pin(dest/'Prepared.npz'),'Definition':pin(dest/'Definition.json'),'Record':pin(dest/'Record.json')};all_importance.extend(importance_rows);all_directions.extend(direction_rows);print('STABILITY PREPARED',number,'/148',uid,flush=True)
    put(run/'private/Prepared_Index.json',index);table(run/'results/Step6_Construct_Source_External.csv',all_importance);table(run/'results/Step6_Direction_Details.csv',all_directions);table(run/'results/Step6_Outer_Unit_Stability.csv',all_pairs);table(run/'results/Step6_LR_Coefficient_Evidence.csv',coefficients);put(run/'private/Definition_Gaps.json',gaps);return {'Verified_Input_Units':len(index),'Analyzed_Units':141,'Inventory_Only_Units':7,'Outer_Stability_Rows':len(all_pairs),'Full_Source_Inventory':13,'Definition_Gaps':gaps}

_PREPARED_CACHE={}
def prepared(run,uid):
    key=(str(run),uid)
    if key in _PREPARED_CACHE:return _PREPARED_CACHE[key]
    rec=read(run/'private/Prepared_Index.json')[uid];[check_file(p) for p in rec.values()]
    with np.load(rec['Prepared']['Path'],allow_pickle=False) as z:data={k:z[k] for k in z.files}
    value=data,obj(rec['Definition']),obj(rec['Record']);_PREPARED_CACHE[key]=value;return value

def summary(run):
    integrity(run);records=read(run/'private/Records.json');outer=[r for r in records.values() if r['Model']['Fit_Scope']=='OUTER_SOURCE_REFIT'];weights=[];construct_rows=[];metric_rows=[];variations=[];direction_rows=csvrows(run/'results/Step6_Direction_Details.csv');unstable=[];unit_metrics=pd.read_csv(run/'results/Step6_Outer_Unit_Stability.csv');descriptive=[]
    for proc in PROCEDURES:
        units=[r for r in outer if r['Model']['Procedure_ID']==proc];need(len(units)==15,'Missing refit schedule');names=units[0]['Constructs'];repetition_importance=defaultdict(list);population_ids={}
        for rep in [1,2,3]:
            group=sorted([r for r in units if int(r['Model']['Repetition'])==rep],key=lambda r:int(r['Model']['Outer_Fold']));need(len(group)==5,'INCOMPLETE_MATCHED_SUMMARY: missing paired fold');source_sets=[set(r['Held']) for r in group];need(sum(map(len,source_sets))==len(set.union(*source_sets))==int(group[0]['Model']['Source_Eligible_N']),'Repeated/missing OOF source employee');external=group[0]['External'];need(all(r['External']==external for r in group),'External cohort differs across fold states');n=sum(len(r['Held']) for r in group);w=np.asarray([len(r['Held'])/n for r in group]);need(abs(w.sum()-1)<1e-12,'Invalid fold weights');I={p:sum(w[j]*np.asarray(prepared(run,r['Model']['Fitting_Unit_ID'])[2]['Importance'][p]) for j,r in enumerate(group)) for p in ['SOURCE_HELD_OUT','EXTERNAL']}
            for j,r in enumerate(group):weights.append({'Procedure':proc,'Repetition':rep,'Fold':int(r['Model']['Outer_Fold']),'Unit':r['Model']['Fitting_Unit_ID'],'Source_Heldout_Unique_N':len(r['Held']),'Source_Repetition_Unique_N':n,'Weight':w[j],'Same_Weight_For_External':True,'External_Unique_N':len(external),'External_Duplicated_As_Employees':False})
            base={**base_fields(group[0]),'Unit':proc+'_REP'+str(rep),'Fold':0,'Level':'REPETITION_WEIGHTED'}
            for p in I:construct_rows.extend(output_rows_importance(base,p,I[p],n if p=='SOURCE_HELD_OUT' else len(external),names));repetition_importance[p].append(I[p])
            metric_rows.append(comparison_row(base,I['SOURCE_HELD_OUT'],I['EXTERNAL'],names,n,len(external)))
        base={**base_fields(units[0]),'Unit':proc+'_OVERALL','Repetition':0,'Fold':0,'Level':'OVERALL_EQUAL_THREE_REPETITIONS'};I={p:np.mean(v,axis=0) for p,v in repetition_importance.items()}
        for p in I:construct_rows.extend(output_rows_importance(base,p,I[p],int(units[0]['Model']['Source_Eligible_N']) if p=='SOURCE_HELD_OUT' else int(units[0]['Model']['External_Eligible_N']),names))
        metric_rows.append(comparison_row(base,I['SOURCE_HELD_OUT'],I['EXTERNAL'],names,int(units[0]['Model']['Source_Eligible_N']),int(units[0]['Model']['External_Eligible_N'])))
        for pop in ['SOURCE_HELD_OUT','EXTERNAL']:
            ss=np.asarray([shares(np.asarray(prepared(run,r['Model']['Fitting_Unit_ID'])[2]['Importance'][pop])) for r in units]);cv,nn=cv_share(ss[None,:,:]);masks,eligible,_=top_mask(np.asarray([prepared(run,r['Model']['Fitting_Unit_ID'])[2]['Importance'][pop] for r in units]),names,3 if len(names)==4 else 5)
            for j,c in enumerate(names):variations.append({'Procedure':proc,'Population':pop,'Construct':c,'CV_Importance_Share':cv[0,j],'CV_Eligible_Fits':int(nn[0,j]),'CV_Reason':'' if np.isfinite(cv[0,j]) else 'Fewer than2 fits or mean share<=1e-8','Top_Set_Count':int(masks[eligible,j].sum()),'Top_Set_Eligible_Fits':int(eligible.sum()),'Top_Set_Frequency':masks[eligible,j].mean() if eligible.any() else np.nan,'Registered_Fit_Slots':15,'Missing_Or_Undefined_Fits':int(15-eligible.sum())})
        for key,df in pd.DataFrame([r for r in direction_rows if r['Procedure']==proc and r['Fit_Scope']=='OUTER_SOURCE_REFIT']).groupby(['Population','Construct','Category','Reference_Category'],dropna=False):
            signs=pd.to_numeric(df.Direction_Sign,errors='coerce');valid=signs.notna();n=int(valid.sum());positive=int((signs[valid]>0).sum());negative=int((signs[valid]<0).sum());zero=int((signs[valid]==0).sum());unstable.append(dict(zip(['Population','Construct','Category','Reference_Category'],key),Procedure=proc,Estimable_Refits=n,Positive=positive,Negative=negative,Near_Zero=zero,Positive_Fraction=positive/n if n else np.nan,Negative_Fraction=negative/n if n else np.nan,Registered_Refits=15,Status='NOT_ESTIMABLE' if n<10 else 'UNSTABLE_DIRECTION' if positive/n>=.2 and negative/n>=.2 else 'UNSTABLE_DIRECTION_RULE_NOT_TRIGGERED',Reason='Fewer than10 comparable estimable refit statistics' if n<10 else ''))
        for metric in ['SPEARMAN_RANK','KENDALL_TAUB','JACCARD','COSINE_IMPORTANCE','DIRECTION_AGREEMENT','SIGN_REVERSAL_COUNT']:
            a=unit_metrics.loc[unit_metrics.Procedure==proc,metric].dropna();descriptive.append({'Procedure':proc,'Metric':metric,'Registered_Refits':15,'Valid_Refits':len(a),'Undefined_Refits':15-len(a),'Mean':a.mean() if len(a) else np.nan,'SD_DDOF1':a.std(ddof=1) if len(a)>1 else np.nan,'Median':a.median() if len(a) else np.nan,'Minimum':a.min() if len(a) else np.nan,'Maximum':a.max() if len(a) else np.nan,'Interpretation':'DESCRIPTIVE_OVERLAPPING_REFITS; not15 independent studies'})
    table(run/'results/Step6_Fold_Weights.csv',weights);table(run/'results/Step6_Repetition_Overall_Constructs.csv',construct_rows);table(run/'results/Step6_Repetition_Overall_Stability.csv',metric_rows);table(run/'results/Step6_Refit_Descriptive_Summary.csv',descriptive);table(run/'results/Step6_Refit_CV_And_Top_Frequency.csv',variations);table(run/'results/Step6_Refit_Direction_Stability.csv',unstable)
    coeff=pd.read_csv(run/'results/Step6_LR_Coefficient_Evidence.csv',keep_default_na=False);coef_summary=[]
    for key,df in coeff.groupby(['Procedure','Encoded_Term','Coding','Reference_Category','Category_Levels_JSON'],dropna=False):
        valid=df[df.Status=='VERIFIED_COEFFICIENT_EVIDENCE'];signs=pd.to_numeric(valid.Observed_Coefficient_Sign);coef_summary.append(dict(zip(['Procedure','Encoded_Term','Coding','Reference_Category','Category_Levels_JSON'],key),Available_Comparable_Refits=len(valid),Absent_Or_Noncomparable_Refits=15-len(valid),Positive_Fits=int((signs>0).sum()),Negative_Fits=int((signs<0).sum()),Zero_Fits=int((signs==0).sum()),Minimum_Per_Unit_Coefficient=pd.to_numeric(valid.Coefficient_Per_Represented_Unit).min() if len(valid) else np.nan,Maximum_Per_Unit_Coefficient=pd.to_numeric(valid.Coefficient_Per_Represented_Unit).max() if len(valid) else np.nan,Sign_Change_Count=np.nan,Status='NOT VERIFIED',Reason='Frozen across-refit coefficient sign-change counting/comparison rule not specified; no attribution-direction rule substituted'))
    table(run/'results/Step6_LR_Coefficient_Sign_Changes.csv',coef_summary)
    comparability=[]
    for proc in ['P01','P02','P03','P04']:
        df=coeff[coeff.Procedure==proc];schedule=[r['Model']['Fitting_Unit_ID'] for r in outer if r['Model']['Procedure_ID']==proc]
        for term in sorted(set(df.Encoded_Term)):
            variants=df[df.Encoded_Term==term];schemes={tuple(v) for v in variants[['Coding','Reference_Category','Category_Levels_JSON']].to_numpy()}
            for uid in schedule:
                found=variants[variants.Unit==uid];comparability.append({'Procedure':proc,'Unit':uid,'Encoded_Term':term,'Present':len(found)==1,'Coding_Variants_Across_Refits':len(schemes),'Coding':found.iloc[0].Coding if len(found) else '', 'Reference_Category':found.iloc[0].Reference_Category if len(found) else '', 'Status':'ABSENT_TERM' if not len(found) else found.iloc[0].Status if found.iloc[0].Status=='NO_TRAINING_VARIATION' else 'CODING_OR_REFERENCE_VARIANT_COMPARE_WITHIN_MATCHING_GROUP_ONLY' if len(schemes)>1 else 'COMPARABLE_RECORDED_CODING','Reason':'No zero coefficient imputed for an absent term; no comparisons across differing coding/reference schemes'})
    table(run/'results/Step6_LR_Term_Comparability.csv',comparability)
    full=[];others=[]
    for family in ['CB01','LG01']:
        selected={r['Model']['Procedure_ID']:r for r in records.values() if r['Model']['Fit_Scope']=='FULL_SOURCE' and r['Model']['Procedure_ID'] in [family,family+'_RM',family+'_TP']};need(len(selected)==3,'Missing compensation representation');reference=selected[family];base_data,base_def,base_rec=prepared(run,reference['Model']['Fitting_Unit_ID']);j=reference['Constructs'].index('Compensation');refi=np.asarray(base_rec['Importance']['EXTERNAL']);refslots,refvalues,_,_=direction_slots(base_data['external_phi'],base_data['external_numeric'],base_data['external_category'],base_def);refdir=refvalues[0,refslots.index(('Compensation','',''))]
        for proc,r in selected.items():
            need(r['External']==reference['External'] and len(r['External'])==279 and r['Members']['Background']==reference['Members']['Background'] and set(r['Parents'])==set(reference['Parents']),'Full-source compensation input/background match failed');need(r['Model']['Configuration']=='STRICT' and r['Model']['Source_Cohort']=='IBM' and r['Model']['External_Cohort']=='HR_PRIMARY','Unsupported compensation comparison');data,de,rec=prepared(run,r['Model']['Fitting_Unit_ID']);i=np.asarray(rec['Importance']['EXTERNAL']);slot,values,signs,_=direction_slots(data['external_phi'],data['external_numeric'],data['external_category'],de);jj=slot.index(('Compensation','',''));full.append({'Family_Reference':family,'Unit':r['Model']['Fitting_Unit_ID'],'Procedure':proc,'Representation':r['Model']['Compensation_Representation'],'Fit_Scope':'FULL_SOURCE','Population':'EXTERNAL','External_Unique_N':279,'Source_Explanations':False,'Matched_Background':True,'Compensation_Importance':i[j],'Compensation_Share':shares(i)[j],'Compensation_Rank':ranks(i)[0,j],'Importance_Difference_From_Source_Rank':i[j]-refi[j],'Share_Difference_From_Source_Rank':shares(i)[j]-shares(refi)[j],'Rank_Difference_From_Source_Rank':ranks(i)[0,j]-ranks(refi)[0,j],'Direction_Value':values[0,jj],'Direction_Sign':signs[0,jj],'Reference_Direction_Value':refdir,'TP_Unlabelled_Target_Covariates':r['Model']['Compensation_Representation']=='TRANSDUCTIVE_PERCENTILE','Interpretation':'WITHIN_FAMILY_DESCRIPTIVE_FULL_SOURCE; each model matched its OWN predictions; raw magnitudes not interchangeable across families'})
    table(run/'results/Step6_Full_Source_Compensation_Comparison.csv',full);table(run/'results/Step6_Full_Source_Coverage_Inventory.csv',[{'Unit':r['Model']['Fitting_Unit_ID'],'Procedure':r['Model']['Procedure_ID'],'Role':'COMPENSATION_COMPARISON' if r['Model']['Procedure_ID'] in ['CB01','LG01','CB01_RM','CB01_TP','LG01_RM','LG01_TP'] else 'INVENTORY_ONLY_NO_EXTRA_COMPARISON','Status':'VERIFIED_SAVED_OUTPUT','Fit_Scope':'FULL_SOURCE'} for r in records.values() if r['Model']['Fit_Scope']=='FULL_SOURCE']);return {'Outer_Unit_Rows':135,'Fold_Weights':len(weights),'Repetition_And_Overall_Pairs':len(metric_rows),'Compensation_Comparisons':len(full),'LR_Sign_Change_Rule':'NOT VERIFIED'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);parser.add_argument('--stage',choices=['units','summary','bootstrap','finish'],required=True);args=parser.parse_args();run=Path(args.run);blocked=[];started=time.perf_counter();before={str(p) for d in ['results','private','units'] for p in (run/d).rglob('*') if p.is_file()};result={};status='FAILED'
    def no_fitting(frame,event,arg):
        if event=='call' and frame.f_code.co_name in {'fit','fit_transform','fit_predict','partial_fit','train','_fit','_train','_fit_and_score','_fit_calibrator'}:
            blocked.append({'Function':frame.f_code.co_name,'File':frame.f_code.co_filename});raise RuntimeError('FITTING_PROHIBITED_IN_STABILITY_ANALYSIS')
    try:
        integrity(run);import platform,scipy
        expected=obj(read(run/'environment/Environment_Receipt.json')['Actual']);need(platform.python_version()==expected['Python'],'Analysis worker Python differs')
        for name,module in [('numpy',np),('pandas',pd),('scipy',scipy)]:need(module.__version__==expected['Packages'][name]['Version'] and Path(module.__file__).resolve().is_relative_to(Path(expected['Prefix']).resolve()),'Imported numeric environment differs: '+name)
        if args.stage in ['summary','bootstrap','finish']:need(read(run/'reports/Stage_units.json')['Status']=='COMPUTED','Unit preparation must complete first')
        if args.stage in ['bootstrap','finish']:need(read(run/'reports/Stage_summary.json')['Status']=='COMPUTED','Point summaries must complete first')
        if args.stage=='finish':need(read(run/'reports/Stage_bootstrap.json')['Status']=='COMPUTED','Registered bootstrap must complete first')
        sys.setprofile(no_fitting)
        if args.stage=='units':result=units(run)
        elif args.stage=='summary':result=summary(run)
        elif args.stage=='bootstrap':
            from stability_bootstrap import bootstrap
            result=bootstrap(run,prepared)
        else:
            from stability_finish import finish
            result=finish(run)
        need(not blocked,'A fitting call was attempted');need(not any(m in sys.modules for m in ['shap','catboost','lightgbm','cloudpickle','joblib']),'Unexpected explainer/model deserialization library imported');integrity(run);status='COMPUTED'
    except Exception as ex:
        result={'Reason':type(ex).__name__+': '+str(ex)};(run/'logs'/(args.stage+'_Traceback.txt')).write_text(traceback.format_exc(),encoding='utf-8');print('STABILITY FAILED',args.stage,result,flush=True)
    finally:
        sys.setprofile(None);outputs=[pin(p) for d in ['results','private','units'] for p in (run/d).rglob('*') if p.is_file() and str(p) not in before];guard={'Status':'PASS' if not blocked else 'FAIL','Blocked_Fitting_Calls':blocked,'Model_Deserializations':0,'SHAP_Calls':0};put(run/'reports'/('Analysis_Guard_'+args.stage+'.json'),guard);put(run/'reports'/('Stage_'+args.stage+'.json'),{'Status':status,'Result':result,'Runtime_Seconds':time.perf_counter()-started,'Outputs':outputs,'Guard':guard});print('STABILITY STAGE',args.stage,status,'seconds',round(time.perf_counter()-started,2),flush=True)
if __name__=='__main__':main()
