"""Complete interrupted pre-fit catalog preparation; no predictive fitting."""
from pathlib import Path
import hashlib,json
from datetime import datetime
from zoneinfo import ZoneInfo

RUN_NAME='P12_12_7_V2_20261030T161451518826_7b6d53ae'
SOURCE_SHA='19c01ceeed2aba4da8894e9bf19af1abcd9e96f93578e237cb96d5456347da25'
REPAIR_ID='P12_12_7_COMPLETE_INTERRUPTED_PREPARATION_V1_20261030'
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def encoded(obj):return (json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()

def recover_preparation(hub,ns,run,repair_source,repair_sha):
    run=Path(run).resolve();repair_source=Path(repair_source).resolve();require=ns['require']
    require(hub.ready,'Run corrected setupCells1–6 if this runtime has been restarted.')
    require(run.name==RUN_NAME and run.parent==(hub.root/'10_sensitivity_robustness').resolve(),'Wrong explicit interrupted preparation folder.')
    require(digest(repair_source)==repair_sha and repair_source.is_relative_to(run/'Preparation_Recovery'),'Recovery executable path/hash differs.')
    require(hub.source_sha==SOURCE_SHA==digest(hub.source_path)==digest(run/'Step4_Phase12_Executed_Source.py'),'Original executed source identity differs; no source substitution.')
    require(not (run/'.Active_Lock').exists(),'Active/interrupted fitting lock present. This cell will not remove locks.')
    require(not list(run.glob('Units/*/Attempts/*/Started_Before_Fitting.json')) and not list(run.glob('Units/*/Complete.json')),'Fitting history exists; this preparation-only repair is inapplicable.')
    hub.check_api('12.7')
    identity_path=run/'Branch_Identity_Before_Execution.json';identity=json.loads(identity_path.read_text())
    require(identity['Branch_ID']=='12.7' and identity['Code_SHA256']==SOURCE_SHA and identity['Experiments']==hub.remaining_specs['12.7'] and identity['Required_Software']==hub.required_environment('12.7'),'Original branch scope/source/software differs.')
    require(len(identity['Experiments'])==2,'Expected two ordinal-sensitivity procedures.')
    identity_sha=digest(identity_path)
    expected={};references={}
    for exp in identity['Experiments']:
        require(exp['Reference_ID'] in ['IBM_Extended_LR_PRIMARY','IBM_Extended_XGBoost_PRIMARY'],'Unregistered reference.')
        refexp=next(e for e in hub.primary_experiments if e['Experiment_ID']==exp['Reference_ID'])
        for ctx in hub.contexts[hub.data[exp['Input_ID']]['cohort']]:
            ref=hub.reference_unit(refexp,ctx)
            require(digest(ref['catalog']['path'])==ref['catalog']['sha'] and digest(ref['receipt'])==ref['receipt_sha'],'Saved Phase9 catalog/reference changed.')
            key=exp['Experiment_ID']+'__'+ctx['split'];path=run/'Candidate_Catalogs'/(hashlib.sha256(key.encode()).hexdigest()+'.json')
            payload=dict(Candidates=ref['catalog']['rows'],Candidate_List_SHA256=ns['sha'](ns['jb'](ref['catalog']['rows'])),Reference_Catalog_SHA256=ref['catalog']['sha'],Reference_Receipt_SHA256=ref['receipt_sha'],Identity_SHA256=identity_sha,Created_Before_Fitting=True)
            expected[path]=ns['jb'](payload);references[str(ref['catalog']['path'])]=ref['catalog']['sha']
    require(len(expected)==30,'Expected30exact candidate catalogs.')
    existing=set((run/'Candidate_Catalogs').glob('*.json'));require(existing<=set(expected),'Unexpected candidate file; do not alter existing preparation.')
    for path in existing:require(path.read_bytes()==expected[path],'Existing candidate catalog conflicts: '+str(path))
    before={str(path):digest(path) for path in existing};missing=[str(path) for path in expected if path not in existing]
    registration=repair_source.parent/'Registered_Before_Preparation_Completion.json'
    if registration.exists():
        record=json.loads(registration.read_text());require(record['Repair_Source_SHA256']==repair_sha and record['Original_Identity_SHA256']==identity_sha,'Existing preparation repair registration differs.')
        for path,h in record['Preserved_Catalogs'].items():require(digest(path)==h,'Previously present catalog changed.')
    else:
        record=dict(Repair_ID=REPAIR_ID,Repair_Source_SHA256=repair_sha,Original_Source_SHA256=SOURCE_SHA,Original_Identity_SHA256=identity_sha,Exact_Run=str(run),Preserved_Catalogs=before,Missing_Catalogs_To_Copy=missing,Verified_Phase9_Catalogs=references,New_Candidates_Sampled=False,Predictive_Fits=0,Recorded_At=datetime.now(ZoneInfo('Asia/Beirut')).isoformat())
        with registration.open('xb') as f:f.write(encoded(record))
    probe=ns['RemainingWorker'].api_probe(hub,'12.7')
    probe.root=hub.root;probe.run=run;probe.identity_sha=identity_sha;probe.catalogs={};probe.contexts=hub.contexts;probe.experiments=identity['Experiments']
    original_write=probe.new
    def progress_write(path,data):
        print(('CHECK existing: ' if Path(path).exists() else 'SAVE missing: ')+str(path),flush=True)
        return original_write(path,data)
    probe.new=progress_write
    # Use the original preparation method: identical payloads, no resampling.
    probe.freeze_catalogs(False)
    require(digest(identity_path)==identity_sha and all(digest(path)==h for path,h in before.items()),'Historical identity/catalog changed.')
    receipt=run/'Candidate_Freeze_Receipt.json';saved=json.loads(receipt.read_text())
    require(saved['Identity_SHA256']==identity_sha and len(saved['Artifacts'])==30,'Candidate freeze receipt incomplete.')
    for path,h in saved['Artifacts'].items():require(Path(path) in expected and digest(path)==h and Path(path).read_bytes()==expected[Path(path)],'Final catalog mismatch.')
    final=dict(Repair_ID=REPAIR_ID,Status='PREPARATION_COMPLETE_NO_FITTING',Candidate_Catalogs=30,Original_Catalogs_Preserved=len(before),Missing_Catalogs_Copied=len(missing),Candidate_Freeze_Receipt_SHA256=digest(receipt),Repair_Source_SHA256=repair_sha,Registration_SHA256=digest(registration),Predictive_Fits=0,New_Candidates_Sampled=False)
    result=repair_source.parent/'Preparation_Completion_Evidence.json'
    if not result.exists():
        with result.open('xb') as f:f.write(encoded(final))
    print('PREPARATION_READY_TO_RESUME: True. Catalogs30/30. No training performed.',flush=True)
    return final
