"""One registered FULL_SOURCE or OUTER_SOURCE_REFIT procedure; no other branches."""
from phase7_common import *
import copy,traceback,warnings,joblib
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

class SourceScope:
    def __init__(self,owner,scope):
        self.o=owner;self.s=scope;self.fit=scope['Fit_Unit_ID'];self.proc=scope['Procedure_ID'];self.domain=scope['Source_Domain'];self.rt=owner.rt;self.met=owner.met
        self.X,self.y=owner.source_data(scope['Source_Cohort'],scope['Configuration']);self.E=owner.external_features(scope)
        self.train=list(scope['Train_IDs']);self.held=list(scope['Heldout_IDs']);self.external_ids=list(self.E.index)
        self.columns=list(self.X.columns);self.seed=scope['LR_Seed'];self.grid=owner.grids[self.domain];self.settings=owner.lrsettings
        self.folder=owner.paths['source']/self.fit;self.folder.mkdir(exist_ok=True);self.indexpath=self.folder/'Component_Index.json'
        self.index=json.loads(self.indexpath.read_bytes()) if self.indexpath.is_file() else {};self.newfits=0;self.reused=0
        self.layers={k:sorted([r for r in owner.members[scope['Membership_Group']] if r['Layer']==k],key=lambda r:r['Fold_Zero_Based']) for k in owner.layer_names}
        self.identity=digest({'Execution':owner.identity,'Scope':owner.public_scope(scope),'Training_Order_SHA256':digest(self.train),'Heldout_Order_SHA256':digest(self.held)})

    def cv(self,layer,parent):
        rows=self.layers[layer];need(rows[0]['Parent_IDs']==list(parent),'Registered calibration parent/order conflict '+self.fit+' '+layer)
        pos={i:k for k,i in enumerate(parent)};return [(np.array([pos[i] for i in r['Train_IDs']],int),np.array([pos[i] for i in r['Validation_IDs']],int)) for r in rows]

    def evidence(self,entry):
        attempt=Path(entry['Attempt']);commitpath=attempt/'commit.json';need(commitpath.is_file(),'Incomplete component checkpoint: '+str(attempt))
        if entry['Status']=='COMMITTED':need(sha(commitpath)==entry['Commit_SHA256'],'Checkpoint commit hash differs: '+str(attempt))
        commit=json.loads(commitpath.read_bytes());need(commit['Scope_Identity']==self.identity and commit['Context']==entry['Context'],'Incompatible component checkpoint scope/context')
        for pin in commit['Files']:need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Changed/incomplete checkpoint member '+pin['Path'])
        data=json.loads(gzip.decompress((attempt/'data.json.gz').read_bytes()));return data

    def component(self,name,C,parent,validation=(),layer=None,search=False):
        self.o.progress(self.s,name);parent=list(parent);validation=list(validation)
        need(set(parent)<=set(self.train) and not set(parent)&set(self.held),'Component outside registered outer/full source training scope')
        allowed=[r['Train_IDs'] for r in self.layers[layer]]+[parent] if layer else [parent]
        context=digest({'Scope':self.identity,'Component':name,'C':float(C),'Parent':parent,'Validation':validation,'Allowed':allowed,'Layer':layer})
        prior=self.index.get(name)
        if prior:
            need(prior['Context']==context,'Checkpoint identity mismatch '+self.fit+'/'+name+'; preserved, no automatic substitution')
            if prior['Status']=='COMMITTED' or (prior['Status']=='RUNNING' and (Path(prior['Attempt'])/'commit.json').is_file()):
                data=self.evidence(prior);model=joblib.load(Path(prior['Attempt'])/'model.joblib')
                need(self.rt.digest(self.rt.fitted_preprocessor(model).state())==data['Meta']['Final_State_SHA256'],'Reload state checksum differs')
                if prior['Status']!='COMMITTED':prior.update(Status='COMMITTED',Commit_SHA256=sha(Path(prior['Attempt'])/'commit.json'));atomic(self.indexpath,jb(self.index))
                self.reused+=1;return model,data
            need(self.fit+'/'+name in self.o.retry,'Incomplete/failed '+self.fit+'/'+name+' at '+prior['Attempt']+'. Inspect then explicitly select that exact component for a new attempt; success is never restarted automatically.')
        attempt=self.folder/'cp'/name/('a'+uuid.uuid4().hex[:8]);attempt.mkdir(parents=True,exist_ok=False)
        entry={'Status':'RUNNING','Attempt':str(attempt),'Context':context,'Previous_Attempt':prior};self.index[name]=entry;atomic(self.indexpath,jb(self.index))
        self.rt.begin_unit(self.fit+'/'+name,allowed,set(validation)|set(self.held)|set(self.external_ids),self.columns,self.domain)
        need(set(self.y.loc[parent])=={0,1},'Source fitting parent must have both classes')
        model=self.rt.calibrated(self.columns,C,self.seed,self.settings,self.cv(layer,parent),self.domain) if layer else self.rt.pipeline(self.columns,C,self.seed,self.settings,self.domain)
        caught=[]
        try:
            with warnings.catch_warnings(record=True) as log,threadpool_limits(1):warnings.simplefilter('always');model.fit(self.X.loc[parent],self.y.loc[parent]);caught=log
            trace=copy.deepcopy(self.rt.TRACE);need(Counter(self.rt.digest(ids) for ids in allowed)==Counter(r['Train_Order_SHA256'] for r in trace),'Actual component fit containment/count mismatch')
            for r in trace:need(not set(r['Train_IDs'])&(set(self.held)|set(validation)|set(self.external_ids)),'Heldout/external employee in fitted state')
            warn=[{'Category':w.category.__name__,'Message':str(w.message),'Filename':str(w.filename),'Line':w.lineno,'Convergence':issubclass(w.category,ConvergenceWarning)} for w in caught]
            prep=self.rt.fitted_preprocessor(model);lr=self.rt.base_lr_state(model);need(lr['Parameters']=={'C':float(C),'random_state':self.seed,**self.settings},'Actual LR settings differ')
            p=self.rt.positive_probability(model,self.X.loc[validation]).tolist() if validation else []
            meta={'Fit_Unit_ID':self.fit,'Component':name,'Scope_Identity':self.identity,'Context':context,'C':float(C),'Parent_IDs':parent,'Validation_IDs':validation,
                'Calibration_Layer':layer,'Calibration_Splits':self.layers[layer] if layer else None,'Allowed':allowed,'Warnings':warn,'Converged':not any(w['Convergence'] for w in warn),
                'Actual_LR':lr,'Final_State_SHA256':self.rt.digest(prep.state()),'Calibration_State':self.rt.calibration_state(model),
                'Inner_AP':float(average_precision_score(self.y.loc[validation],p)) if search else None,'External_Outcomes_In_Fit_Interface':False}
            data={'Meta':meta,'Trace':trace,'Validation_Probabilities':p};atomic(attempt/'data.json.gz',gzip.compress(jb(data),mtime=0))
            tmp=attempt/'m.tmp';joblib.dump(model,tmp,compress=3);__import__('os').replace(tmp,attempt/'model.joblib')
            reloaded=joblib.load(attempt/'model.joblib');sample=validation or parent[:min(15,len(parent))]
            np.testing.assert_allclose(self.rt.positive_probability(model,self.X.loc[sample]),self.rt.positive_probability(reloaded,self.X.loc[sample]),rtol=0,atol=1e-12)
            need(self.rt.digest(self.rt.fitted_preprocessor(reloaded).state())==meta['Final_State_SHA256'],'Checkpoint state/reload mismatch')
            commit={'Scope_Identity':self.identity,'Context':context,'Files':[ref(attempt/'data.json.gz'),ref(attempt/'model.joblib')],'Reload_Atol':1e-12};atomic(attempt/'commit.json',jb(commit))
            entry.update(Status='COMMITTED',Commit_SHA256=sha(attempt/'commit.json'));atomic(self.indexpath,jb(self.index));self.newfits+=len(trace);self.o.session_base_fits+=len(trace)
            return model,data
        except BaseException as exc:
            atomic(attempt/'failure.json',jb({'Reason':str(exc),'Traceback':traceback.format_exc(),'Warnings':[{'Category':w.category.__name__,'Message':str(w.message)} for w in (caught or locals().get('log',[]))],'Partial_Trace':self.rt.TRACE}))
            entry.update(Status='FAILED',Failure_SHA256=sha(attempt/'failure.json'));atomic(self.indexpath,jb(self.index));raise

    def run(self):
        fixed=self.s['C_Rule']=='FIXED_C_1'
        if fixed:
            self.C=1.;self.candidate='FIXED_C_1';selected={'C':1.,'Rule':'REGISTERED_FIXED_C_1_NO_SEARCH'}
        else:
            candidate_rows=[];fold_rows=[]
            for ci,C in enumerate(self.grid):
                scores=[];eligible=True
                for k,r in enumerate(self.layers['INNER']):
                    _,data=self.component(f'INNER_C{ci:02d}_F{k}',C,r['Train_IDs'],r['Validation_IDs'],search=True);m=data['Meta'];scores.append(m['Inner_AP']);eligible=eligible and m['Converged']
                    fold_rows.append({'Procedure_ID':self.proc,'Fit_Unit_ID':self.fit,'Candidate_ID':ci,'C':C,'Fold':k,'AP':m['Inner_AP'],'Converged':m['Converged'],'Warning_Count':len(m['Warnings']),'Rejection_Reason':'' if m['Converged'] else 'ConvergenceWarning'})
                need(len(scores)==4 and np.isfinite(scores).all(),'Incomplete intended inner search');candidate_rows.append({'Candidate_ID':ci,'C':C,'Mean_Inner_AP':float(np.mean(scores)),'Eligible':eligible,'Fold_APs':scores,'Rejection_Reason':'' if eligible else 'At least one fold emitted ConvergenceWarning'})
            good=[r for r in candidate_rows if r['Eligible']];need(good,'No eligible C in '+self.fit+'; no automatic grid/solver/max_iter change')
            best=max(r['Mean_Inner_AP'] for r in good);selected=min((r for r in good if abs(r['Mean_Inner_AP']-best)<=1e-12),key=lambda r:(r['C'],r['Candidate_ID']));self.C=selected['C'];self.candidate=selected['Candidate_ID']
            self.o.save_scope(self.s,'Source_Search_Folds.csv',csvbytes(fold_rows),'source',True);self.o.save_scope(self.s,'Source_Candidate_Summary.json',jb(candidate_rows),'source',True)
        oof=[]
        for k,r in enumerate(self.layers['THRESHOLD']):
            _,data=self.component('THRESHOLD_F'+str(k),self.C,r['Train_IDs'],r['Validation_IDs'],'THRESHOLD_CALIBRATION_'+str(k));need(data['Meta']['Converged'],'Threshold/base calibration not converged; stop '+self.fit)
            oof.extend({'Source_Row_ID':i,'Observed_Source_Target':int(self.y.loc[i]),'Calibrated_Probability':p,'Threshold_Fold':k,'Evaluation_Scope':'THRESHOLD_OPTIMIZATION_ONLY_NOT_UNBIASED_VALIDATION'} for i,p in zip(r['Validation_IDs'],data['Validation_Probabilities']))
        o=pd.DataFrame(oof).set_index('Source_Row_ID');need(o.index.is_unique and set(o.index)==set(self.train),'Threshold OOF employee coverage differs');o=o.loc[self.train]
        self.threshold,curve=self.met.choose_threshold(o.Observed_Source_Target.to_numpy(int),o.Calibrated_Probability.to_numpy(float))
        self.o.save_scope(self.s,'Threshold_Optimization_Predictions.csv',o.reset_index().to_csv(index=False,lineterminator='\n').encode('utf-8-sig'),'calibration',False)
        self.o.save_scope(self.s,'Threshold_Candidates.csv',csvbytes(curve),'calibration',False)
        cal,caldata=self.component('FINAL_CALIBRATED',self.C,self.train,layer='FINAL_CALIBRATION');need(caldata['Meta']['Converged'],'Final calibrated unit not converged')
        raw,rawdata=self.component('FINAL_RAW',self.C,self.train);need(rawdata['Meta']['Converged'],'Final raw unit not converged')
        need(self.rt.fitted_preprocessor(cal).state()==self.rt.fitted_preprocessor(raw).state(),'Matched raw/calibrated preprocessing differs')
        procedure={'Scope':self.o.public_scope(self.s),'Scope_Identity':self.identity,'Selected_C':self.C,'Selected_Candidate_ID':self.candidate,'Source_Threshold':self.threshold,
            'Calibration':'sigmoid ensemble=False; registered3-folds','Component_Index':ref(self.indexpath),'Source_Root_IDs_SHA256':digest(self.train),'No_External_Outcomes_Used':True,
            'Threshold_Prediction_Role':'Optimization only; C selected on applicable source training before threshold OOF','Selected_C_Record':selected}
        procedurepath=self.o.save_scope(self.s,'Source_Selected_Procedure.json',jb(procedure),'source',True)
        rawp=self.rt.positive_probability(raw,self.E);calp=self.rt.positive_probability(cal,self.E)
        master=self.o.prediction_records(self.s,self.external_ids,rawp,calp,self.C,self.candidate,self.threshold,source_heldout=False,observed=None)
        masterpath=self.o.save_scope(self.s,'External_Master_Predictions.csv',csvbytes(master),'result',False)
        heldpath=None
        if self.held:
            held=self.o.prediction_records(self.s,self.held,self.rt.positive_probability(raw,self.X.loc[self.held]),self.rt.positive_probability(cal,self.X.loc[self.held]),self.C,self.candidate,self.threshold,source_heldout=True,observed=self.y.loc[self.held])
            heldpath=self.o.save_scope(self.s,'Source_Outer_Heldout_Predictions.csv',csvbytes(held),'source',False)
        lockpath=self.o.save_scope(self.s,'External_Prediction_Lock.json',jb({'Scope_Identity':self.identity,'Procedure':ref(procedurepath),'External_Master':ref(masterpath),'External_Targets_Parsed':False,'Created_UTC':self.o.stable_time(self.fit)}),'result',True)
        # This is the only external outcome interface and is called after both locks exist.
        labels=self.o.external_labels(self.s,lockpath);mf=pd.DataFrame(master).set_index('External_Row_ID');need(mf.index.is_unique and set(labels.index)==set(mf.index),'External master/outcome identity mismatch')
        eligible=labels.notna();ev=mf.loc[eligible.index[eligible]].copy();ev.index.name='External_Row_ID';ev['Observed_Target']=labels.loc[ev.index].astype(int)
        expected=self.o.target[self.s['External_Cohort']];need(len(ev)==int(expected['Eligible_N']) and int(ev.Observed_Target.sum())==int(expected['Positive_N']),'External eligible count/target mismatch')
        need(digest(sorted(ev.index.tolist()))==expected['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(ev.loc[i,'Observed_Target'])) for i in ev.index))==expected['Target_ID_Label_SHA256'],'External eligible label/ID hash mismatch')
        evalpath=self.o.save_scope(self.s,'External_Evaluation_Predictions.csv',ev.reset_index().to_csv(index=False,lineterminator='\n').encode('utf-8-sig'),'result',False)
        metrics=self.o.metric_records(self.s,ev.reset_index(),'EXTERNAL');source_metrics=[]
        if heldpath:source_metrics=self.o.metric_records(self.s,pd.read_csv(heldpath,float_precision='round_trip'),'SOURCE_OUTER_HELD_OUT')
        metricpath=self.o.save_scope(self.s,'Scope_Metrics.csv',csvbytes(metrics+source_metrics),'result',True)
        checks,audit,warningrows,base_count=self.verify(cal,raw,masterpath,evalpath,heldpath,metrics+source_metrics)
        auditpath=self.o.save_scope(self.s,'Source_Fitted_Compensation_Audit.csv',csvbytes(audit),'compensation',True)
        warningpath=self.o.save_scope(self.s,'Fit_Warnings.csv',csvbytes(warningrows,['Component','Category','Message','Convergence']),'source',True)
        need(all(checks.values()),'Scope technical check failed '+self.fit)
        return {'Fit_Unit_ID':self.fit,'Procedure_ID':self.proc,'Scope_Identity':self.identity,'Scope':self.o.public_scope(self.s),'Origin':'NEW_PHASE11_EXECUTION','Origin_Run_ID':self.o.id,
            'Selected_C':self.C,'Selected_Candidate_ID':self.candidate,'Source_Threshold':self.threshold,'Components':len(self.index),'Base_Fits':base_count,'External_Master_N':len(master),'External_Eligible_N':len(ev),'Source_Heldout_N':len(self.held),
            'Technical_Checks':checks,'Metrics':metrics+source_metrics,'Procedure':ref(procedurepath),'External_Master':ref(masterpath),'External_Evaluation':ref(evalpath),'Source_Heldout':ref(heldpath) if heldpath else None,
            'Metrics_File':ref(metricpath),'Component_Index':ref(self.indexpath),'Audit':ref(auditpath),'Warnings':ref(warningpath),'Warning_Count':len(warningrows),'Lock':ref(lockpath),'New_Base_Fits_This_Invocation':self.newfits,'Reused_Components_This_Invocation':self.reused}

    def verify(self,cal,raw,masterpath,evalpath,heldpath,metrics):
        base_count=0;audit=[];warn=[];expected=(0 if self.s['C_Rule']=='FIXED_C_1' else 4*len(self.grid))+6;need(len(self.index)==expected,'Wrong intended component count')
        pay=self.E.Compensation_Raw_Monthly.to_numpy(float)
        for name,entry in self.index.items():
            need(entry['Status']=='COMMITTED','Incomplete component remains '+name);data=self.evidence(entry);m=data['Meta'];trace=data['Trace'];base_count+=len(trace)
            need(Counter(self.rt.digest(i) for i in m['Allowed'])==Counter(r['Train_Order_SHA256'] for r in trace),'Actual fit-layer containment differs')
            if not name.startswith('INNER_'):need(m['Converged'],'Nonconverged selected calibration/final fitting')
            if m['Calibration_Layer']:need(m['Calibration_Splits']==self.layers[m['Calibration_Layer']],'Registered calibration memberships differ')
            if name.startswith('THRESHOLD_F'):
                k=int(name.rsplit('F',1)[1]);record=self.layers['THRESHOLD'][k]
                need(m['Parent_IDs']==record['Train_IDs'] and m['Validation_IDs']==record['Validation_IDs'] and not set(m['Parent_IDs'])&set(record['Validation_IDs']),'Threshold heldout entered base/calibrator fitting parent')
            for w in m['Warnings']:warn.append({'Component':name,**{k:w[k] for k in ['Category','Message','Convergence']}})
            for j,r in enumerate(trace):
                need(set(r['Train_IDs'])<=set(self.train) and not set(r['Train_IDs'])&(set(self.held)|set(m['Validation_IDs'])|set(self.external_ids)),'Forbidden rows in fit')
                need(self.rt.digest(r['State'])==r['State_SHA256'],'Saved fit state checksum differs')
                rank=r['Rank_State'];knots=np.array(rank['Value_Knots']);v=np.interp(pay,knots,rank['Rank_Knots'],left=0.,right=1.)
                audit.append({'Procedure_ID':self.proc,'Fit_Unit_ID':self.fit,'Component':name,'Base_Fit':j,'Source_N':r['N_Train'],'Source_Min':r['Source_Min'],'Source_Max':r['Source_Max'],'Source_ID_Hash':r['Train_Order_SHA256'],'State_SHA256':r['State_SHA256'],
                    'Private_Component_Evidence':str(Path(entry['Attempt'])/'data.json.gz'),'Private_Evidence_SHA256':sha(Path(entry['Attempt'])/'data.json.gz'),'External_N':len(pay),'External_Min':float(pay.min()),'External_Max':float(pay.max()),
                    'Below_Min':int(sum(pay<knots[0])),'Above_Max':int(sum(pay>knots[-1])),'Exact_Min':int(sum(pay==knots[0])),'Exact_Max':int(sum(pay==knots[-1])),'Rank_Zero':int(sum(v==0)),'Rank_One':int(sum(v==1)),
                    'Unique_Knots':r['Unique_Knots'],'Tied_Observations':r['Tied_Observations'],'Representation':'source_rank'})
        need(base_count==(0 if self.s['C_Rule']=='FIXED_C_1' else 4*len(self.grid))+21,'Unexpected number of actual base LR fits')
        for model in [cal,raw]:
            prep=self.rt.fitted_preprocessor(model);before=prep.state();prep.transform(self.E.iloc[::-1]);replace=self.E.copy();replace['Compensation_Raw_Monthly']=np.linspace(-1e12,1e12,len(replace));prep.transform(replace);need(prep.state()==before,'External data changed fitted source state')
        for model,stream,entry in [(cal,'Calibrated_Probability',self.index['FINAL_CALIBRATED']),(raw,'Uncalibrated_Probability',self.index['FINAL_RAW'])]:
            loaded=joblib.load(Path(entry['Attempt'])/'model.joblib');saved=pd.read_csv(masterpath,float_precision='round_trip').set_index('External_Row_ID').loc[self.E.index,stream].to_numpy(float)
            np.testing.assert_allclose(self.rt.positive_probability(loaded,self.E),saved,rtol=0,atol=1e-12)
            need(self.rt.fitted_preprocessor(loaded).state()==self.rt.fitted_preprocessor(model).state(),'Model reload state differs')
        external=pd.read_csv(evalpath,float_precision='round_trip');need(external.External_Row_ID.is_unique,'Duplicate external employee/fit prediction key')
        need(np.array_equal(external.Predicted_Class.to_numpy(int),(external.Calibrated_Probability>=self.threshold).to_numpy(int)) and np.all(external.Selected_Source_Threshold==self.threshold),'Transferred cutoff/classes changed')
        for path in [evalpath]+([heldpath] if heldpath else []):
            frame=pd.read_csv(path,float_precision='round_trip');evaluation='EXTERNAL' if path==evalpath else 'SOURCE_OUTER_HELD_OUT';y=frame.Observed_Target.to_numpy(int)
            for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
                row=next(r for r in metrics if r['Evaluation_Scope']==evaluation and r['Stream']==stream);fresh=self.met.evaluate(y,frame[col].to_numpy(float),self.threshold if stream=='CALIBRATED_PRINCIPAL' else None)
                for k,v in fresh.items():
                    if isinstance(v,(int,float,np.number)) and not isinstance(v,(bool,np.bool_)):need(np.isclose(v,row[k],rtol=1e-10,atol=1e-12),'Metric saved-prediction readback differs '+k)
            independent=self.met.independent_core(y,frame.Calibrated_Probability.to_numpy(float),self.threshold);row=next(r for r in metrics if r['Evaluation_Scope']==evaluation and r['Stream']=='CALIBRATED_PRINCIPAL')
            for k,v in independent.items():need((v is None and row[k] is None) or (v is not None and np.isclose(v,row[k],rtol=1e-10,atol=1e-12)),'Independent metric reconstruction differs '+k)
        checks={key:True for key in ['Exact_Component_Membership','Outer_Heldout_Excluded','Threshold_Heldout_Excluded','Source_Only_Preprocessing','External_Outcomes_Evaluation_Only','Unique_Prediction_Keys','Finite_Probabilities_Positive_Class1','Source_Threshold_Unchanged','Compensation_State_Range_Saturation','Saved_Metric_Reconstruction','Warnings_And_Convergence_Recorded','Checkpoint_Reload_Agreement']}
        return checks,audit,warn,base_count
