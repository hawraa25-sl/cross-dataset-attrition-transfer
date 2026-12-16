"""Audited branch-bound optimization amendment, not a historical-source edit."""
from pathlib import Path
import hashlib,json,uuid
from datetime import datetime
from zoneinfo import ZoneInfo

AMENDMENT_ID='P12_12_2_SELECTED_REFIT_MAXITER_20000_20261029_V1'
ORIGINAL_SOURCE_SHA256='19c01ceeed2aba4da8894e9bf19af1abcd9e96f93578e237cb96d5456347da25'
EXACT_RUN_NAME='P12_12_2_V2_20261029T152810937750_f6854ebc'
DECISION=dict(Decided_By='Hawraa Slaiman',Decision_Date='2026-10-29',Confirmation='User confirmed: if that what it need then let up it to20000',Approval_Status='RESEARCHER_CONFIRMED; NO_SUPERVISOR_APPROVAL_CLAIMED',Relevant_Results_Already_Examined=True,Change='Selected-model threshold/raw/calibration/final refits: max_iter5000->20000. Inner candidate search stays at5000, preserving frozen candidate eligibility/selection and safe reuse of completed evaluations.',Unchanged='C,l1_ratio,penalty,solver,tol,12candidategrid/order,innermeanAP,tie1e-12,folds,seeds,preprocessing,sigmoidcalibration,MCCthreshold. Convergence warnings remain failures.',Scientific_Limit='Optimization allowance changed after partial results. No guarantee of convergence or bitwise-identical future predictions. This is not a new primary selection rule.')

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def encoded(v):return (json.dumps(v,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode()

def install(hub,ns,path,expected_sha,run_dir):
    run=Path(run_dir).resolve();path=Path(path).resolve()
    require=ns['require'];require(hub.ready,'Run shared setup first.')
    require(run.name==EXACT_RUN_NAME and run.parent==(hub.root/'10_sensitivity_robustness').resolve(),'Amendment is bound to the exact interrupted12.2run.')
    require(path.is_relative_to(run/'Optimization_Amendments') and digest(path)==expected_sha,'Amendment executable path/hash differs.')
    identity_path=run/'Branch_Identity_Before_Execution.json';identity=json.loads(identity_path.read_text())
    require(identity['Branch_ID']=='12.2' and identity['Code_SHA256']==ORIGINAL_SOURCE_SHA256==hub.source_sha and digest(hub.source_path)==ORIGINAL_SOURCE_SHA256 and digest(run/'Step4_Phase12_Executed_Source.py')==ORIGINAL_SOURCE_SHA256,'Original executed source identity differs; no source replacement allowed.')
    require(not (run/'.Active_Lock').exists(),'A branch lock exists; confirm no active fitting session. No automatic lock removal.')
    failed=run/'Units/5a6c57153d0a6928d20f9578/Attempts/ATTEMPT_20261029T160638847836_08a0fd'
    require((failed/'Failure.json').is_file() and 'NONCONVERGED_INELIGIBLE' in (failed/'Failure.json').read_text(),'Expected original convergence failure is missing/different.')
    failure_hashes={str(p):digest(p) for p in failed.iterdir() if p.is_file()}
    registry=path.parent/'Registered_Before_Amended_Fitting.json'
    stable=dict(Amendment_ID=AMENDMENT_ID,Decision=DECISION,Original_Source_SHA256=ORIGINAL_SOURCE_SHA256,Original_Branch_Identity_SHA256=digest(identity_path),Run_Directory=str(run),Additional_Executed_Source=dict(Path=str(path),SHA256=expected_sha),Preserved_Failed_Attempt='Units/5a6c57153d0a6928d20f9578/Attempts/ATTEMPT_20261029T160638847836_08a0fd',Preserved_Failure_File_Hashes=failure_hashes,Old_Complete_Receipts_Unchanged=True)
    if registry.exists():
        record=json.loads(registry.read_text());require(all(record.get(k)==v for k,v in stable.items()),'Amendment registration conflicts.')
    else:
        record=dict(stable,Recorded_Before_Amended_Fitting=True,Recorded_At=datetime.now(ZoneInfo('Asia/Beirut')).isoformat())
        with registry.open('xb') as f:f.write(encoded(record))
    context=dict(stable,Registration=dict(Path=str(registry),SHA256=digest(registry)))
    context['Full_Execution_Identity_SHA256']=hashlib.sha256((ORIGINAL_SOURCE_SHA256+'\n'+expected_sha+'\n'+digest(registry)).encode()).hexdigest()
    if ns.get('_P12_EN_20000_AMENDMENT'):
        require(ns['_P12_EN_20000_AMENDMENT']==context,'Different optimizer amendment already installed.');return context
    Base=ns['RemainingWorker']
    class AmendedWorker(Base):
        def __init__(self,hub,bid,mode,run_dir,retry_failed,release_stale_lock):
            self.amendment_applies=bid=='12.2';self.amended_fitting=False
            if self.amendment_applies:
                require(run_dir is not None and Path(run_dir).resolve()==run and mode in ['RECOVER_ONLY','RESUME_FITTING'],'12.2amendment only permits recovery/resume of its exact existing run. Do not use FIT_NEW.')
            super().__init__(hub,bid,mode,run_dir,retry_failed,release_stale_lock)
            if self.amendment_applies:self.verify_amendment()
        def verify_amendment(self):
            require(digest(path)==expected_sha and digest(registry)==context['Registration']['SHA256'] and digest(identity_path)==context['Original_Branch_Identity_SHA256'],'Amendment/source/originalidentity changed.')
            require(all(digest(p)==h for p,h in failure_hashes.items()),'Original failed-attempt evidence changed.')
        def verify_sources(self):
            if getattr(self,'amendment_applies',False):self.verify_amendment()
            return super().verify_sources()
        def pipeline(self,experiment,params,ids,forbidden,stage,seed,calibration_cv=None):
            changed=bool(getattr(self,'amendment_applies',False) and getattr(self,'amended_fitting',False) and '/INNER_' not in stage)
            effective=dict(params,max_iter=20000) if changed else params
            pipe=super().pipeline(experiment,effective,ids,forbidden,stage,seed,calibration_cv)
            return pipe
        def scoped_methods(self,cat):
            runner,validator=super().scoped_methods(cat)
            if not getattr(self,'amendment_applies',False):return runner,validator
            def amended_runner(worker,exp,ctx,attempt,catalog):
                worker.verify_amendment();worker.amended_fitting=True
                try:tables=runner(worker,exp,ctx,attempt,catalog)
                finally:worker.amended_fitting=False
                tables['optimization']=ns['pd'].DataFrame([dict(Amendment_ID=AMENDMENT_ID,Inner_Search_Max_Iter=5000,Selected_Refit_Max_Iter=20000,Supplement_SHA256=expected_sha,Convergence_Warnings_Remain_Failures=True)])
                return tables
            return amended_runner,validator
        def validate(self,tables,exp,ctx,cat):
            result=super().validate(tables,exp,ctx,cat)
            if getattr(self,'amendment_applies',False):
                effective=json.loads(tables['selected'].Effective_Estimator_Parameters_JSON.iloc[0])
                if 'optimization' in tables:
                    row=tables['optimization'].iloc[0]
                    require(row.Amendment_ID==AMENDMENT_ID and int(row.Inner_Search_Max_Iter)==5000 and int(row.Selected_Refit_Max_Iter)==20000 and row.Supplement_SHA256==expected_sha and effective['max_iter']==20000,'Amended optimization cap provenance differs.')
                else:require(effective['max_iter']==5000,'Historical converged evaluation cap differs.')
                require(all(json.loads(c['Parameters_JSON'])['max_iter']==5000 for c in cat['rows']),'Frozen inner search/candidate catalog changed.')
            return result
        def read_unit(self,exp,ctx):
            if not getattr(self,'amendment_applies',False):return super().read_unit(exp,ctx)
            key,folder=self.unit(exp,ctx);receipt=folder/'Complete.json'
            if not receipt.exists():return None
            rec=json.loads(receipt.read_text())
            if rec['Code_SHA256']==ORIGINAL_SOURCE_SHA256:
                require('Optimization_Amendment' not in rec,'Amended completion incorrectly uses original-only code identity.')
                return super().read_unit(exp,ctx)
            require(rec['Code_SHA256']==context['Full_Execution_Identity_SHA256'] and rec.get('Optimization_Amendment')==context,'Amended completion lacks exact combined source identity.')
            cat=self.catalogs[key]
            require(rec['Status']=='VALIDATED_COMPLETE' and rec['Identity_SHA256']==self.identity_sha and rec['Catalog_SHA256']==cat['sha'] and rec['Reference_Receipt_SHA256']==self.reference(exp,ctx)['receipt_sha'],'Amended unit identity/catalog/reference changed.')
            require(digest(cat['path'])==cat['sha'],'Frozen catalog changed.')
            tables={}
            for name,entry in rec['Outputs'].items():
                p=Path(entry['Path']).resolve();require(p.is_relative_to(folder.resolve()) and digest(p)==entry['SHA256'],'Amended output fingerprint changed: '+str(p));tables[name]=ns['pd'].read_csv(p,float_precision='round_trip')
            for entry in rec['Auxiliary']:
                p=Path(entry['Path']).resolve();require(p.is_relative_to(folder.resolve()) and digest(p)==entry['SHA256'],'Amended auxiliary fingerprint changed.')
            require('optimization' in tables,'Amended unit optimization audit missing.');self.validate(tables,exp,ctx,cat);return tables
        def new(self,p,data):
            p=Path(p)
            if getattr(self,'amendment_applies',False):
                if p.name in ['Started_Before_Fitting.json','Complete.json','Failure.json','Step4_Phase12_Branch_Run_Evidence.json']:
                    record=json.loads(data.decode('utf-8'));record['Optimization_Amendment']=context;data=encoded(record)
                    if p.name=='Complete.json':
                        record['Original_Code_SHA256']=record['Code_SHA256'];record['Code_SHA256']=context['Full_Execution_Identity_SHA256'];data=encoded(record)
                elif p.parent.name=='Inner_Candidate_Checkpoints' and p.suffix=='.json':
                    record=json.loads(data.decode('utf-8'));record['Inner_Search_Max_Iter_Unchanged']=5000;record['Selected_Refit_Amendment_ID']=AMENDMENT_ID;data=encoded(record)
                elif p.name=='Branch_Report.txt':data+=('\nOptimization amendment: '+AMENDMENT_ID+'\nResearcher decision29October2026; innersearch remains5000; selectedrefits20000; mixed numerical caps explicitly recorded. Original completedunits retained without refitting.\nAdditional sourceSHA256: '+expected_sha+'\n').encode()
            return super().new(p,data)
    ns['RemainingWorker']=AmendedWorker;ns['_P12_EN_20000_AMENDMENT']=context
    return context

def recover(hub,ns,path,expected_sha,run_dir):
    context=install(hub,ns,path,expected_sha,run_dir)
    worker=ns['RemainingWorker'](hub,'12.2','RECOVER_ONLY',str(run_dir),False,False)
    hub.remaining_workers['12.2']=worker;status=worker.aggregate()
    require=ns['require'];require(not status.Validation_Failures.gt(0).any(),'A saved unit failed validation; do not fit.')
    require(int(status.Validated_Outer_Units.sum())>=33,'Expected33savedunits were not validated. Investigate before fitting.')
    original=[]
    for exp in worker.experiments:
        for ctx in worker.contexts[worker.data[exp['Input_ID']]['cohort']]:
            _,folder=worker.unit(exp,ctx);p=folder/'Complete.json'
            if p.exists():original.append(dict(Path=str(p),SHA256=digest(p)))
    snapshot=Path(run_dir)/'Optimization_Amendments'/AMENDMENT_ID/'Preserved_Complete_Receipts_Before_Resume.json'
    if not snapshot.exists():
        with snapshot.open('xb') as f:f.write(encoded(original))
    print('READY_TO_RESUME: True. Validated savedunits:',int(status.Validated_Outer_Units.sum()),'/60. No fitting performed.')
    return status

def resume(hub,ns,run_dir):
    context=ns.get('_P12_EN_20000_AMENDMENT');ns['require'](context is not None,'Run amendment recovery cell first.')
    worker=hub.remaining_workers.get('12.2');ns['require'](worker is not None and not worker.status_table.Validation_Failures.gt(0).any(),'Saved-unit validation must pass.')
    # retry_failed explicitly authorized for the preserved nonconverged attempt.
    pins=Path(run_dir)/'Optimization_Amendments'/AMENDMENT_ID/'Preserved_Complete_Receipts_Before_Resume.json'
    saved=json.loads(pins.read_text());ns['require'](all(digest(x['Path'])==x['SHA256'] for x in saved),'Previously complete receipt changed; do not fit.')
    result=hub.launch_remaining('12.2',mode='RESUME_FITTING',run_dir=str(run_dir),retry_failed=True,release_stale_lock=False)
    ns['require'](all(digest(x['Path'])==x['SHA256'] for x in saved),'A preserved completion receipt changed.')
    return result
