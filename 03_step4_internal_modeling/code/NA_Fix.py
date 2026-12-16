"""Audited supplemental correction for Phase 12's literal N/A CSV status.

Preserves the original source, branch identity, all scientific methods and CSV
bytes. Registers this additional executed source before corrected validation.
No fitting is performed by install_and_recover().
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,os,uuid
import pandas as _pandas

CORRECTION_ID='P12_CSV_LITERAL_NA_STATUS_V1'
EXPECTED_ORIGINAL_SOURCE_SHA256='5c3964cddef9e3efd4e53df3c44f306c0c96b202716af2ab2fe0d878e7518c1e'
EXPERIMENT_ID='HR_Sensitivity_A_Extended_XGBoost_TARGET_SENSITIVITY'
SPLIT_ID='HR_Sensitivity_A__MAIN_r1__OUTER_f1'
FAILED_ATTEMPT='ATTEMPT_20261027T025125171146_d0238b'

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for b in iter(lambda:stream.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def encoded(obj):return (json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()

def checked_write(path,data,root):
    path=Path(path).resolve();root=Path(root).resolve()
    if not path.is_relative_to(root):raise RuntimeError('Correction write outside explicit run.')
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=data:raise RuntimeError('Existing immutable correction file differs: '+str(path))
    else:
        with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())

class StatusPreservingPandas:
    """Delegate pandas unchanged, except preserving literal N/A in Status.

    Numeric missingness, probability values and other text columns retain the
    original parser behavior. The actual pandas module is never monkey-patched.
    """
    def __init__(self,module):self.module=module
    def __getattr__(self,name):return getattr(self.module,name)
    def read_csv(self,path,*args,**kwargs):
        table=self.module.read_csv(path,*args,**kwargs)
        if kwargs.get('float_precision')=='round_trip' and isinstance(table,self.module.DataFrame) and 'Status' in table and table.Status.isna().any():
            if not isinstance(path,(str,os.PathLike)):raise RuntimeError('Status correction requires a named, auditable CSV file.')
            literal=self.module.read_csv(path,usecols=['Status'],dtype=str,keep_default_na=False)
            if len(literal)!=len(table):raise RuntimeError('Status reread changed row count.')
            restore=table.Status.isna() & literal.Status.eq('N/A')
            if restore.any():
                if self.module.api.types.is_numeric_dtype(table.Status.dtype):
                    table['Status']=table.Status.astype(self.module.Series(['N/A']).dtype)
                table.loc[restore,'Status']='N/A'
        return table

def register(hub,namespace,repair_path,repair_sha,run_dir):
    root=hub.root.resolve();run=Path(run_dir).resolve();repair_path=Path(repair_path).resolve()
    if not hub.ready:raise RuntimeError('Run Phase 12 Cells 1–5 first; shared checks must pass.')
    if run.parent!=(root/'10_sensitivity_robustness').resolve():raise RuntimeError('Wrong explicit branch folder.')
    if digest(repair_path)!=repair_sha or not repair_path.is_relative_to(run/'Implementation_Corrections'):raise RuntimeError('Corrective executable source identity/path differs.')
    identity_path=run/'Branch_Identity_Before_Execution.json';identity=json.loads(identity_path.read_text(encoding='utf-8'))
    original_sha=identity['Code_SHA256']
    if original_sha!=EXPECTED_ORIGINAL_SOURCE_SHA256 or hub.source_sha!=original_sha or digest(run/'Step4_Phase12_Executed_Source.py')!=original_sha:raise RuntimeError('Original implementation identity differs; no unreviewed compatibility assumption.')
    if identity['Branch_ID']!='12.1':raise RuntimeError('Correction recovery is restricted to branch 12.1.')
    if digest(hub.source_path)!=original_sha:raise RuntimeError('Rebuilt shared source differs.')
    folder=repair_path.parent;registration_path=folder/'Registered_Before_Corrected_Execution.json'
    stable=dict(Correction_ID=CORRECTION_ID,Additional_Executed_Source=dict(Path=str(repair_path),SHA256=repair_sha),Original_Source_SHA256=original_sha,Original_Branch_Identity_SHA256=digest(identity_path),Exact_Run_Directory=str(run),Change='CSV decoding only: preserve literal N/A in Status; numeric missingness and all predictive/calibration/threshold/metric methods unchanged.',Original_Source_And_Identity_Overwritten=False,New_Predictive_Fits_For_Recovery=0)
    if registration_path.exists():
        registration=json.loads(registration_path.read_text(encoding='utf-8'))
        if any(registration.get(k)!=v for k,v in stable.items()):raise RuntimeError('Registered correction conflicts.')
    else:
        registration=dict(stable,Recorded_Before_Corrected_Execution=True,Recorded_At=datetime.now(ZoneInfo('Asia/Beirut')).isoformat())
        checked_write(registration_path,encoded(registration),run)
    context=dict(stable,Registration=dict(Path=str(registration_path),SHA256=digest(registration_path)))
    installed=namespace.get('_P12_LITERAL_NA_CORRECTION')
    if installed:
        if installed!=context:raise RuntimeError('Different correction already installed in this namespace.')
        return context
    original_branch=namespace['SensitivityBranch']
    if namespace['pd'] is not _pandas:raise RuntimeError('Unexpected preexisting pandas adapter; no nested patching.')
    namespace['pd']=StatusPreservingPandas(_pandas)

    class CorrectedSensitivityBranch(original_branch):
        def __init__(self,*args,**kwargs):
            self.supplemental_correction=context
            super().__init__(*args,**kwargs)
            if self.run.resolve()!=run:raise RuntimeError('Corrected class is bound to the exact saved branch only.')
            self.sources[str(repair_path)]=repair_sha
            self.sources[str(registration_path)]=context['Registration']['SHA256']
            self.verify_sources()
        def verify_correction(self):
            if digest(repair_path)!=repair_sha or digest(registration_path)!=context['Registration']['SHA256']:raise RuntimeError('Registered corrective source/record changed.')
            if digest(identity_path)!=context['Original_Branch_Identity_SHA256']:raise RuntimeError('Original immutable branch identity changed.')
        def verify_sources(self):
            self.verify_correction();return super().verify_sources()
        def unit_gate(self):
            self.verify_correction();return super().unit_gate()
        def new(self,path,data):
            name=Path(path).name
            if name in {'Complete.json','Started_Before_Execution.json','Failure.json','Step4_Phase12_Branch_Run_Evidence.json','Step4_Phase12_Branch_Run_Evidence_With_Intervals.json'} or (name.startswith('ACTION_') and name.endswith('.json')):
                record=json.loads(data.decode('utf-8'))
                record['Supplemental_Implementation_Correction']=context
                if 'Code_Identity' in record:
                    record['Code_Identity']['Additional_Executed_Source']=context['Additional_Executed_Source']
                    record['Code_Identity']['Full_Execution_Requires_Original_And_Corrective_Source']=True
                data=encoded(record)
            return super().new(path,data)
    def corrected_branch_factory(hub,bid,mode,run_dir,retry_failed,release_stale_lock):
        if bid!='12.1' or run_dir is None or Path(run_dir).resolve()!=run or mode not in {'RECOVER_ONLY','RESUME_FITTING'}:
            raise RuntimeError('This recorded correction is restricted to recovery/resume of the exact old 12.1 run. For other branches rebuild the original namespace using Phase 12 Cells 1–5 first.')
        return CorrectedSensitivityBranch(hub,bid,mode,run_dir,retry_failed,release_stale_lock)
    namespace['SensitivityBranch']=corrected_branch_factory
    namespace['_P12_LITERAL_NA_CORRECTION']=context
    return context

def install_and_recover(hub,namespace,repair_path,repair_sha,run_dir):
    correction=register(hub,namespace,repair_path,repair_sha,run_dir)
    worker=namespace['SensitivityBranch'](hub,'12.1','RECOVER_ONLY',str(run_dir),False,False)
    hub.branch_runs['12.1']=worker
    if (worker.run/'.Active_Branch_Lock').exists():raise RuntimeError('Active/stale fitting lock exists. Do not validate/commit recovery until no fitting session is active; no automatic lock removal.')
    experiment=next(e for e in worker.experiments if e['Experiment_ID']==EXPERIMENT_ID)
    context=next(c for c in worker.contexts['HR_Sensitivity_A'] if c['split']==SPLIT_ID)
    key,unit=worker.branch_unit(experiment,context)
    recovered=False
    if not (unit/'Complete.json').exists():
        attempt=unit/'Attempts'/FAILED_ATTEMPT
        failure_path=attempt/'Failure.json';failure=json.loads(failure_path.read_text(encoding='utf-8'))
        if 'Saved metric keys/availability differ.' not in failure.get('Error',''):raise RuntimeError('Failed attempt is not the confirmed status-parser failure.')
        started_path=attempt/'Started_Before_Execution.json';started=json.loads(started_path.read_text(encoding='utf-8'))
        if started['Unit_ID']!=key or started['Branch_Identity_SHA256']!=worker.identity_sha or started['Code_SHA256']!=worker.source_sha:raise RuntimeError('Original pre-execution receipt differs.')
        names=['predictions','metrics','inner','selected','calibration','thresholds','runtime','warnings','audit']
        paths={name:attempt/(name+'.csv') for name in names}
        if not all(p.is_file() for p in paths.values()):raise RuntimeError('An output is missing; no completion is inferred from partial files.')
        hashes={name:digest(path) for name,path in paths.items()}
        default=_pandas.read_csv(paths['metrics'],float_precision='round_trip');literal=_pandas.read_csv(paths['metrics'],dtype=str,keep_default_na=False)
        mask=default.Status.isna() & literal.Status.eq('N/A')
        rows=literal.loc[mask]
        if len(rows)!=2 or set(rows.Metric)!={'Calibration_Slope','Calibration_Intercept'} or not rows.Probability_Stream.eq('CALIBRATED').all() or not rows.NA_Reason.str.startswith('N/A:').all():raise RuntimeError('Unexpected metric mismatch; the narrow confirmed repair is not applicable.')
        tables={name:namespace['pd'].read_csv(path,float_precision='round_trip') for name,path in paths.items()}
        if not tables['metrics'].loc[mask,'Value'].isna().all():raise RuntimeError('Unavailable diagnostics unexpectedly have numeric values.')
        cat=worker.catalogs['HR_Sensitivity_A_'+experiment['Family']+'_'+context['split']]
        worker.validated_model_tables(tables,experiment,context,cat)
        if hashes!={name:digest(path) for name,path in paths.items()}:raise RuntimeError('Saved failed-attempt outputs changed during validation.')
        recovery=unit/'Attempts'/('RECOVERED_WITHOUT_REFIT_'+datetime.now(ZoneInfo('Asia/Beirut')).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:6])
        recovery.mkdir(parents=True,exist_ok=False)
        before=recovery/'Recorded_Before_Recovery_Commit.json'
        proof=dict(Status='VALIDATED_SAVED_OUTPUTS_NO_REFIT',Unit_ID=key,Original_Failed_Attempt=str(attempt),Original_Failure_SHA256=digest(failure_path),Original_Outputs_SHA256=hashes,Unavailable_Diagnostics_Remain_NA=rows[['Probability_Stream','Metric','Status','NA_Reason']].to_dict('records'),Supplemental_Implementation_Correction=correction,Predictive_Fits=0,Calibrator_Refits=0,Retuned_Candidates=0,Resampled_Candidate_Lists=0,Recorded_At=datetime.now(ZoneInfo('Asia/Beirut')).isoformat())
        worker.new(before,encoded(proof))
        outputs={}
        for name,path in paths.items():
            destination=recovery/path.name;worker.new(destination,path.read_bytes())
            if digest(destination)!=hashes[name]:raise RuntimeError('Recovery copy differs from its preserved original.')
            outputs[name]=dict(Path=str(destination),SHA256=hashes[name])
        copied={name:namespace['pd'].read_csv(entry['Path'],float_precision='round_trip') for name,entry in outputs.items()}
        worker.validated_model_tables(copied,experiment,context,cat);worker.verify_sources()
        auxiliaries=[before,failure_path,started_path,attempt/'Execution_Console.log']
        receipt=dict(Branch_ID='12.1',Unit_ID=key,Status='VALIDATED_COMPLETE',Branch_Identity_SHA256=worker.identity_sha,Code_SHA256=worker.source_sha,Catalog_SHA256=cat['sha'],Reference_Receipt_SHA256=None,Outputs=outputs,Auxiliary_Files=[dict(Path=str(p),SHA256=digest(p)) for p in auxiliaries],Completed_At=datetime.now(ZoneInfo('Asia/Beirut')).isoformat(),Recovered_From_Validated_Saved_Outputs=True,Predictive_Fits_For_Recovery=0,Original_Failed_Attempt_Preserved=True)
        worker.new(unit/'Complete.json',encoded(receipt));recovered=True
    worker.read_branch_unit(experiment,context)
    status=worker.aggregate()
    completed=int(status.Validated_Outer_Units.sum())
    failed=int((status.Status=='FAIL').sum())
    print('Saved evaluations validated:',completed,'/ 300')
    print('Recovered XGBoost saved outputs without refitting:',recovered)
    print('Unavailable calibration slope/intercept remain N/A.')
    print('New predictive fits in this recovery: 0')
    print('Original failed attempt retained; recovery is recorded as a separate attempt.')
    print('Exact existing run:',worker.run)
    print('Recovery report:',worker.report)
    print('READY_TO_RESUME:',failed==0)
    if failed:raise RuntimeError('A saved unit failed verification. No training launched; inspect the recovery verification report.')
    return status
