"""Execute one fixed Phase 7 source snapshot in a fresh process, with pre-fit provenance."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,ast,hashlib,json,os,re,sys,traceback,uuid

TZ=ZoneInfo('Asia/Beirut')
def digest(data):return hashlib.sha256(data).hexdigest()
def file_hash(path):return digest(Path(path).read_bytes())
def encoded(value):return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def write_new(path,data):
    with Path(path).open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
def verify(condition,message):
    if not condition:raise RuntimeError(message)
def inventory(folder):
    folder=Path(folder).resolve();result={}
    for path in sorted(folder.rglob('*')):
        if path.is_file():
            verify(path.resolve().is_relative_to(folder),'Original-run symlink escapes its folder: '+str(path))
            result[str(path.relative_to(folder))]=file_hash(path)
    return result
def check_original(session):
    record=json.loads((session/'Original_Run_File_Hashes.json').read_text())
    verify(inventory(record['Original_Run_Directory'])==record['File_SHA256'],
           'Original run differs from the preserved baseline. Stop; no old evidence was repaired.')

def run_snapshot(session,label,test_display=None,expected_manifest_sha=None):
    """Only called by a deliberately launched new process, never automatically by an audit."""
    session=Path(session).resolve()
    manifest_path=session/'Source_Manifest.json'
    verify(expected_manifest_sha is not None and file_hash(manifest_path)==expected_manifest_sha,'Prepared source-manifest hash mismatch.')
    manifest=json.loads(manifest_path.read_text())
    original_manifest_sha=file_hash(session/'Original_Run_File_Hashes.json')
    source_path=Path(manifest['Model_Source_Path']);runner_path=Path(manifest['Runner_Path'])
    raw=source_path.read_bytes()
    verify(digest(raw)==manifest['Model_Source_SHA256'],'Fixed modeling source hash mismatch.')
    verify(file_hash(runner_path)==manifest['Runner_SHA256'],'Controlled runner hash mismatch.')
    verify(Path(__file__).resolve()==runner_path.resolve(),'Actual running worker differs from the recorded worker path.')
    check_original(session)
    execution_dir=session/'Executions'/label
    execution_dir.mkdir(parents=True,exist_ok=False)
    execution_id=str(uuid.uuid4())
    progress=execution_dir/'Execution_Progress.jsonl'
    def event(status,**extra):
        record=dict(Status=status,Execution_ID=execution_id,Label=label,Worker_PID=os.getpid(),Time=datetime.now(TZ).isoformat(),**extra)
        with progress.open('a',encoding='utf-8') as stream:stream.write(json.dumps(record,sort_keys=True)+'\n');stream.flush();os.fsync(stream.fileno())
    parts=[part.lstrip('\n') for part in re.split(r'(?m)^# %%\s*$',raw.decode('utf-8')) if part.strip()]
    verify(len(parts)==14,'Expected exactly 14 fixed Phase 7 modeling cells.')
    for number,part in enumerate(parts,1):
        verify(part.startswith(f'# Cell {number} '),'Modeling cell order changed.')
        ast.parse(part)
    namespace={'__name__':'__main__','__file__':str(source_path),'display':test_display}
    receipt=None;receipt_path=None;receipt_sha=None;original_writer=None
    def verify_fixed_sources():
        verify(file_hash(manifest_path)==expected_manifest_sha,'Source manifest changed during execution.')
        verify(file_hash(session/'Original_Run_File_Hashes.json')==original_manifest_sha,'Original preservation manifest changed during execution.')
        verify(file_hash(source_path)==manifest['Model_Source_SHA256'],'Modeling source changed during execution.')
        verify(file_hash(runner_path)==manifest['Runner_SHA256'],'Runner changed during execution.')
        check_original(session)
    def provenance_writer(path,data):
        # Transparent I/O wrapper only. Modeling function bodies are untouched.
        if Path(path).name=='Step4_IBM_Core_LR_Prototype_Run_Evidence.json':
            verify_fixed_sources()
            verify(receipt is not None and receipt_sha==file_hash(receipt_path),'Pre-fit receipt missing or changed.')
            final=json.loads(data.decode('utf-8'))
            verify(final.get('Status')=='PASSED_TECHNICAL_PROTOTYPE','Refuse successful provenance for an incomplete model run.')
            final['Executed_Source']=dict(Path=str(source_path),SHA256=manifest['Model_Source_SHA256'],
                Recorded_Before_Fitting=True,Execution_Method='HASHED_FILE_EXECUTED',
                Execution_ID=execution_id,Worker_PID=os.getpid(),
                Compilation='Each ordered cell compiled from the same captured verified source bytes in a fresh process',
                Pre_Fit_Receipt_Path=str(receipt_path),Pre_Fit_Receipt_SHA256=receipt_sha)
            final['Controlled_Execution']=dict(Control_Session=str(session),Label=label,Execution_ID=execution_id,
                Worker_PID=os.getpid(),Runner_Path=str(runner_path),Runner_SHA256=manifest['Runner_SHA256'],
                Fresh_Process=True,Original_Run_Directory=json.loads((session/'Original_Run_File_Hashes.json').read_text())['Original_Run_Directory'],
                Original_Run_Preservation_Checked=True)
            data=encoded(final)
        return original_writer(path,data)
    event('EXECUTION_STARTED',Model_Source_Path=str(source_path),Model_Source_SHA256=digest(raw))
    try:
        if test_display is None:
            import google.colab  # Make the original Colab guard true in this fresh process.
            from IPython.display import display
            namespace['display']=display
        for number,part in enumerate(parts,1):
            verify_fixed_sources()
            if number==11:
                verify(receipt is not None and receipt_sha==file_hash(receipt_path),'No new fitting without a fixed pre-fit source receipt.')
                namespace['SOURCE_HASHES'][str(source_path)]=manifest['Model_Source_SHA256']
                namespace['SOURCE_HASHES'][str(runner_path)]=manifest['Runner_SHA256']
                original_writer=namespace['atomic_new']
                namespace['atomic_new']=provenance_writer
                event('BEFORE_FIRST_FITTING_CELL',Pre_Fit_Receipt_SHA256=receipt_sha)
            event('CELL_START',Cell=number)
            # This executes the actual bytes whose full-file SHA256 was recorded,
            # not equivalent-looking code pasted separately into notebook cells.
            exec(compile(part,str(source_path)+f'::cell_{number}', 'exec'),namespace)
            if number==7:
                run_dir=Path(namespace['RUN_DIR']).resolve()
                verify(run_dir.is_relative_to(Path(namespace['PROJECT_DIR']).resolve()/'07_prototype/Runs'),
                       'New run path is outside the approved prototype Runs directory.')
                original=Path(json.loads((session/'Original_Run_File_Hashes.json').read_text())['Original_Run_Directory']).resolve()
                verify(run_dir!=original,'New execution cannot use the original output directory.')
                receipt_path=run_dir/'Step4_IBM_Core_LR_Prototype_Source_Execution_Receipt.json'
                receipt=dict(Status='SOURCE_RECORDED_BEFORE_FITTING',Execution_ID=execution_id,Label=label,
                    Worker_PID=os.getpid(),Recorded_At=datetime.now(TZ).isoformat(),Run_Directory=str(run_dir),
                    Recorded_Before_Fitting=True,Execution_Method='HASHED_FILE_EXECUTED',
                    Model_Source_Path=str(source_path),Model_Source_SHA256=manifest['Model_Source_SHA256'],
                    Runner_Path=str(runner_path),Runner_SHA256=manifest['Runner_SHA256'],
                    Source_Manifest_Path=str(session/'Source_Manifest.json'),Source_Manifest_SHA256=file_hash(session/'Source_Manifest.json'),
                    Approved_Modeling_Cells_3_14_AST_SHA256=manifest['Modeling_Cells_3_14_AST_SHA256'],
                    Frozen_Input_Source_Hashes=dict(namespace['SOURCE_HASHES']),
                    Original_Run_Preservation_Manifest=str(session/'Original_Run_File_Hashes.json'),
                    Original_Run_Preservation_Manifest_SHA256=file_hash(session/'Original_Run_File_Hashes.json'),
                    Note='New execution provenance only; no assertion that an old source hash was recorded previously.')
                write_new(receipt_path,encoded(receipt));receipt_sha=file_hash(receipt_path)
                event('SOURCE_RECEIPT_SAVED_BEFORE_FITTING',Run_Directory=str(run_dir),Receipt_SHA256=receipt_sha)
            verify_fixed_sources()
            event('CELL_COMPLETE',Cell=number)
        evidence_path=Path(namespace['RUN_DIR'])/'Step4_IBM_Core_LR_Prototype_Run_Evidence.json'
        evidence=json.loads(evidence_path.read_text())
        verify(evidence.get('Executed_Source',{}).get('SHA256')==manifest['Model_Source_SHA256'],'Final evidence omitted the executed source identity.')
        verify(evidence['Executed_Source']['Pre_Fit_Receipt_SHA256']==receipt_sha,'Final evidence and pre-fit receipt conflict.')
        verify_fixed_sources()
        event('EXECUTION_SUCCESS',Run_Directory=str(namespace['RUN_DIR']))
        summary=dict(Status='SUCCESS',Execution_ID=execution_id,Label=label,Worker_PID=os.getpid(),
            Run_Directory=str(namespace['RUN_DIR']),Run_Evidence_Path=str(evidence_path),Run_Evidence_SHA256=file_hash(evidence_path),
            Model_Source_Path=str(source_path),Model_Source_SHA256=manifest['Model_Source_SHA256'],
            Pre_Fit_Receipt_Path=str(receipt_path),Pre_Fit_Receipt_SHA256=receipt_sha,
            Original_Run_Unchanged=True,Execution_Progress_Path=str(progress),Execution_Progress_SHA256=file_hash(progress),
            Completed_At=datetime.now(TZ).isoformat())
        write_new(execution_dir/'Execution_Summary.json',encoded(summary))
        return summary
    except BaseException as error:
        event('EXECUTION_FAILED',Error=repr(error))
        write_new(execution_dir/'Failure.json',encoded(dict(Status='FAILED',Execution_ID=execution_id,Label=label,
            Error=repr(error),Traceback=traceback.format_exc(),Model_Source_SHA256=manifest['Model_Source_SHA256'],
            Run_Directory=str(namespace.get('RUN_DIR','Not created')),Time=datetime.now(TZ).isoformat())))
        raise

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--session',required=True);parser.add_argument('--label',choices=['A','B'],required=True)
    parser.add_argument('--manifest-sha',required=True)
    args=parser.parse_args()
    run_snapshot(args.session,args.label,expected_manifest_sha=args.manifest_sha)
