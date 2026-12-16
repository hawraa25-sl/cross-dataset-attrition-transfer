"""Conditional employee-cluster bootstrap from saved construct contributions."""
from stability_common import *
from stability_math import *
import numpy as np

def bootstrap(run,prepared):
    integrity(run);settings=read(run/'private/Accepted_Settings.json');spec=settings['Bootstrap'];need(spec['Draws']==2000 and spec['Seed']==61204 and spec['Min_Valid']==1900 and spec['Confidence_Level']==.95 and spec['Unit']=='UNIQUE_EMPLOYEE_CLUSTER_ALL_REFIT_RECORDS','Unrecognized frozen bootstrap');records=read(run/'private/Records.json');outer=[r for r in records.values() if r['Model']['Fit_Scope']=='OUTER_SOURCE_REFIT'];counts={};all_ids={};rng=np.random.default_rng(61204);rows=[];sampling=[];B=2000
    direction_key=lambda r:r['Model']['Source_Cohort']+'__TO__'+r['Model']['External_Cohort']
    for direction in sorted({direction_key(r) for r in outer}):
        group=[r for r in outer if direction_key(r)==direction];source=sorted(set(i for r in group for i in r['Held']));external=sorted(group[0]['External']);need(all(set(r['External'])==set(external) for r in group),'Matched model external bootstrap IDs differ')
        for pop,ids in [('SOURCE_HELD_OUT',source),('EXTERNAL',external)]:
            key=(direction,pop);all_ids[key]=ids;counts[key]=rng.multinomial(len(ids),np.full(len(ids),1/len(ids)),size=B).astype(np.int32);need(np.all(counts[key].sum(1)==len(ids)),'Invalid cluster resample counts');sampling.append({'Direction':direction,'Population':pop,'Unique_Employee_N':len(ids),'Draws':B,'Cluster_ID_Order_SHA256':digest(jb(ids)),'Count_Matrix_SHA256':digest(counts[key].tobytes()),'Same_Employee_Counts_Across_Matched_Models':True,'All_Refit_Records_Carried_Together':True,'Source_External_Resamples_Independent':True})
    np.savez_compressed(run/'private/Bootstrap_Cluster_Counts.npz',**{f'counts_{j}':a for j,a in enumerate(counts.values())});put(run/'private/Bootstrap_Sampling.json',{'Seed':61204,'RNG':'NumPy default_rng PCG64; deterministic direction/population order','Sampling':sampling,'Fold_Weights':'Fixed registered held-out cohort weights, shared on source/external; the fit schedule itself is not resampled','Intervals_Conditional_On':'Saved fitted models, backgrounds, selection and explanation definitions; excludes fitting/model-search/background uncertainty','No_Coefficient_Fitting_Confidence_Intervals':True})
    def interval(base,metric,values,reason,construct='',population='PAIRED',eligible=None):
        a=np.asarray(values,float);valid=np.isfinite(a);n=int(valid.sum());row={**base,'Metric':metric,'Construct':construct,'Population':population,'Draws_Requested':B,'Valid_Draws':n,'Undefined_Draws':B-n,'Lower_95':np.quantile(a[valid],.025,method='linear') if n>=1900 else np.nan,'Upper_95':np.quantile(a[valid],.975,method='linear') if n>=1900 else np.nan,'Status':'DEFINED' if n>=1900 else 'UNDEFINED','Reason':'' if n>=1900 else 'N/A_INSUFFICIENT_VALID_DRAWS','Undefined_Draw_Reason':reason if n<B else '', 'Seed':61204,'Cluster_Unit':'UNIQUE_EMPLOYEE_ALL_REFIT_RECORDS','Scope':'CONDITIONAL_SAVED_EVIDENCE_NOT_NEW_FITTING'}
        if eligible is not None:row.update(Min_Eligible_Direction_Slots=int(np.min(eligible)),Max_Eligible_Direction_Slots=int(np.max(eligible)))
        rows.append(row)
    for proc in PROCEDURES:
        group=sorted([r for r in outer if r['Model']['Procedure_ID']==proc],key=lambda r:(int(r['Model']['Repetition']),int(r['Model']['Outer_Fold'])));need(len(group)==15,'Missing bootstrap refit');names=group[0]['Constructs'];direction=direction_key(group[0]);ix={pop:{uid:i for i,uid in enumerate(all_ids[(direction,pop)])} for pop in ['SOURCE_HELD_OUT','EXTERNAL']};boot={pop:[] for pop in ix};bases=[]
        for r in group:
            uid=r['Model']['Fitting_Unit_ID'];data,de,meta=prepared(run,uid);base={**meta['Base'],'Bootstrap_Level':'OUTER_UNIT'};indices={pop:[ix[pop][i] for i in data['source_ids' if pop=='SOURCE_HELD_OUT' else 'external_ids'].tolist()] for pop in ix};I={pop:weighted_importance(data['source_phi' if pop=='SOURCE_HELD_OUT' else 'external_phi'],counts[(direction,pop)][:,indices[pop]]) for pop in ix};metric,_=pair_metrics(I['SOURCE_HELD_OUT'],I['EXTERNAL'],names,3 if len(names)==4 else 5);slot_vectors={}
            for pop in ix:
                prefix='source' if pop=='SOURCE_HELD_OUT' else 'external';w=counts[(direction,pop)][:,indices[pop]];slots,values,signs,_=direction_slots(data[prefix+'_phi'],data[prefix+'_numeric'],data[prefix+'_category'],de,counts=w);slot_vectors[pop]=(slots,signs);boot[pop].append(I[pop]);s=shares(I[pop])
                for j,c in enumerate(names):interval(base,'IMPORTANCE',I[pop][:,j],'No resampled employee in registered fit',c,pop);interval(base,'IMPORTANCE_SHARE',s[:,j],'Zero total importance or no resampled employee',c,pop)
            need(slot_vectors['SOURCE_HELD_OUT'][0]==slot_vectors['EXTERNAL'][0],'Bootstrap direction slots differ');dm,den=paired_direction(slot_vectors['SOURCE_HELD_OUT'][1],slot_vectors['EXTERNAL'][1]);metric.update(dm)
            for name,v in metric.items():interval(base,name,v,'No eligible nonzero direction pairs' if name in dm else 'Constant rank vector, zero total importance or zero norm',eligible=den['Eligible_Count'] if name in dm else None)
            for j,c in enumerate(names):interval(base,'IMPORTANCE_DIFFERENCE_EXTERNAL_MINUS_SOURCE',I['EXTERNAL'][:,j]-I['SOURCE_HELD_OUT'][:,j],'Missing resampled group',c);interval(base,'SHARE_DIFFERENCE_EXTERNAL_MINUS_SOURCE',shares(I['EXTERNAL'])[:,j]-shares(I['SOURCE_HELD_OUT'])[:,j],'Zero total importance or missing resampled group',c)
            bases.append(base);print('BOOTSTRAP',proc,uid,'2000 clustered draws calculated',flush=True)
        arrays={pop:np.stack(v,axis=1) for pop,v in boot.items()};rep_I={pop:[] for pop in ix}
        for rep in [1,2,3]:
            positions=[j for j,r in enumerate(group) if int(r['Model']['Repetition'])==rep];need(len(positions)==5,'Missing paired bootstrap fold');ns=np.asarray([len(group[j]['Held']) for j in positions],float);weights=ns/ns.sum();I={pop:np.sum(arrays[pop][:,positions,:]*weights[None,:,None],axis=1) for pop in ix}
            for pop in ix:rep_I[pop].append(I[pop])
            base={**bases[0],'Unit':proc+'_REP'+str(rep),'Repetition':rep,'Fold':0,'Bootstrap_Level':'REPETITION_WEIGHTED'};metric,_=pair_metrics(I['SOURCE_HELD_OUT'],I['EXTERNAL'],names,3 if len(names)==4 else 5)
            for name,v in metric.items():interval(base,name,v,'Constant rank vector, zero total or zero norm')
            for j,c in enumerate(names):
                for pop in ix:interval(base,'IMPORTANCE',I[pop][:,j],'Empty resampled group',c,pop);interval(base,'IMPORTANCE_SHARE',shares(I[pop])[:,j],'Zero total importance',c,pop)
                interval(base,'SHARE_DIFFERENCE_EXTERNAL_MINUS_SOURCE',shares(I['EXTERNAL'])[:,j]-shares(I['SOURCE_HELD_OUT'])[:,j],'Zero total importance',c)
        I={pop:np.mean(v,axis=0) for pop,v in rep_I.items()};base={**bases[0],'Unit':proc+'_OVERALL','Repetition':0,'Fold':0,'Bootstrap_Level':'OVERALL_EQUAL_THREE_REPETITIONS'};metric,_=pair_metrics(I['SOURCE_HELD_OUT'],I['EXTERNAL'],names,3 if len(names)==4 else 5)
        for name,v in metric.items():interval(base,name,v,'Constant rank vector, zero total or zero norm')
        for pop in ix:
            cv,n=cv_share(shares(arrays[pop]));top=[];valid=[]
            for j in range(15):m,v,_=top_mask(arrays[pop][:,j,:],names,3 if len(names)==4 else 5);top.append(m);valid.append(v)
            valid=np.stack(valid,axis=1);top=np.stack(top,axis=1);freq=np.divide(top.sum(1),valid.sum(1)[:,None],out=np.full((B,len(names)),np.nan),where=valid.sum(1)[:,None]>0)
            for j,c in enumerate(names):interval(base,'IMPORTANCE',I[pop][:,j],'Empty resampled group',c,pop);interval(base,'IMPORTANCE_SHARE',shares(I[pop])[:,j],'Zero total importance',c,pop);interval(base,'CV_IMPORTANCE_SHARE',cv[:,j],'Fewer than2 eligible fits or mean share<=1e-8',c,pop);interval(base,'TOP_SET_FREQUENCY',freq[:,j],'No eligible fit top set',c,pop)
        for j,c in enumerate(names):interval(base,'SHARE_DIFFERENCE_EXTERNAL_MINUS_SOURCE',shares(I['EXTERNAL'])[:,j]-shares(I['SOURCE_HELD_OUT'])[:,j],'Zero total importance',c)
    table(run/'results/Step6_Conditional_Employee_Bootstrap.csv',rows);return {'Draws':B,'Seed':61204,'Interval_Rows':len(rows),'Minimum_Valid':1900,'Refits_Resampled_As_Independent':False,'No_Model_Fits':True}
