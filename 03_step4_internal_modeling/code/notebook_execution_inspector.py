"""Execution evidence checks when Colab saves outputs without execution counters.

No counters are written, repaired or inferred. No modeling code is executed.
The assessment caller separately verifies stage outputs and consumed-source hashes.
"""
from pathlib import Path
from datetime import datetime
import hashlib, json, re

STAGES=['identify','predictions','baselines','fairness','summaries','coverage']

def need(ok,reason):
    if not ok:raise ValueError(reason)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def normalized(text):
    text=text.replace('\r\n','\n').replace('\r','\n')
    return re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',text).strip()

def stdout(cell):
    return normalized(''.join(''.join(o.get('text',[])) for o in cell.get('outputs',[]) if o.get('output_type')=='stream'))

def inspect(path,code_hashes,run):
    path=Path(path);run=Path(run);raw=path.read_bytes();notebook=json.loads(raw)
    code=[c for c in notebook['cells'] if c['cell_type']=='code' and ''.join(c.get('source',[])).strip()]
    need(len(code)==10 and len(code_hashes)==10,'Expected the clean ten-cell corrected final notebook')
    hashes=[hashlib.sha256(''.join(c['source']).encode('utf-8')).hexdigest() for c in code]
    need(hashes==code_hashes,'Saved notebook code differs from the issued corrected workflow')
    need(all(c.get('outputs') for c in code),'One or more code cells lack saved outputs; locate the executed notebook copy')
    need(not any(o.get('output_type')=='error' for c in code for o in c.get('outputs',[])),'Saved notebook contains an error output')
    counters=[c.get('execution_count') for c in code]
    numbered=counters==list(range(1,11));unavailable=all(v is None for v in counters)
    need(numbered or unavailable,'Saved counters are partially populated or inconsistent; inspect execution history before acceptance')
    config_path=run/'Configuration.json';config=json.loads(config_path.read_text(encoding='utf-8'))
    need(config['ALLOW_PREDICTIVE_TRAINING'] is False and config['ALLOW_MODEL_FITTING'] is False,'Training controls differ')
    source=run/'reconstruction_workflow.py';need(sha(source)==config['SOURCE_SHA256'],'Executed workflow source changed')
    session_path=run/'Session_Start.json';session=json.loads(session_path.read_text(encoding='utf-8'))
    need(session['First_Cell_Execution_Count']==1 and session['Predictive_Training_Enabled'] is False,'Fresh-runtime first-cell evidence missing/conflicting')
    session_start=datetime.fromisoformat(session['Started_UTC']);need(session_start.tzinfo is not None,'Unqualified session timestamp')
    texts=[stdout(c) for c in code]
    need('Fresh-session first cell confirmed. Predictive training is disabled.' in texts[0],'First saved cell does not confirm the guarded fresh session')
    need('Missing verification dependencies: []' in texts[1] and 'Ready: True' in texts[1],'Saved dependency/mount cell does not show ready status')
    need('EXACT WORKFLOW RUN: '+str(run) in texts[2] and 'SOURCE SHA256: '+config['SOURCE_SHA256'] in texts[2],'Saved notebook is not linked to this exact run/source')
    receipts=[];logs=[];previous_end=session_start
    for i,name in enumerate(STAGES,3):
        receipt_path=run/(name+'_Receipt.json');r=json.loads(receipt_path.read_text(encoding='utf-8'))
        need(r['Stage']==name and r['Source_SHA256']==config['SOURCE_SHA256'] and r['Configuration_SHA256']==sha(config_path),'Stage receipt identity conflict: '+name)
        need(r['Model_Fits']==0 and r['New_Predictions']==0,'Unexpected fitting/prediction scope: '+name)
        start=datetime.fromisoformat(r['Started_UTC']);end=datetime.fromisoformat(r['Ended_UTC'])
        need(start.tzinfo is not None and end.tzinfo is not None and previous_end<=start<=end,'Session/stage chronology conflict: '+name)
        previous_end=end
        log_path=run/(name+'_Console.log');need(log_path.is_file(),'Missing stage console log: '+name)
        console=normalized(log_path.read_text(encoding='utf-8'))
        need(console and texts[i]==console,'Saved cell output does not match its stage console log: '+name+'; no execution-order assumption made')
        receipts.append({'Stage':name,'Path':str(receipt_path),'SHA256':sha(receipt_path),'Started_UTC':r['Started_UTC'],'Ended_UTC':r['Ended_UTC']})
        logs.append({'Stage':name,'Path':str(log_path),'SHA256':sha(log_path),'Saved_Cell':i+1,'Comparison':'EXACT_AFTER_LINE_ENDING_AND_ANSI_NORMALIZATION'})
    need('EXACT WORKFLOW RUN: '+str(run) in texts[9] and 'Save this executed notebook, close it' in texts[9],'Final saved cell does not identify completed workflow coverage')
    need(path.read_bytes()==raw,'Saved notebook changed during inspection; save and close it before verification')
    record={'Status':'PASS','Notebook_Path':str(path),'Notebook_SHA256':hashlib.sha256(raw).hexdigest(),'Code_Cell_Count':len(code),'Code_Cell_SHA256':hashes,'Stored_Execution_Counts':counters,'Counter_Metadata_Status':'PRESENT_AND_ORDERED' if numbered else 'UNAVAILABLE_IN_SAVED_NOTEBOOK','Counter_Values_Modified':False,'Stored_Error_Outputs':0,'Session_Record_Path':str(session_path),'Session_Record_SHA256':sha(session_path),'Fresh_Runtime_First_Cell_Execution_Count':session['First_Cell_Execution_Count'],'Workflow_Source_SHA256':sha(source),'Configuration_SHA256':sha(config_path),'Ordered_Stage_Receipts':receipts,'Notebook_Output_To_Console_Log_Matches':logs,'Verification_Basis':'Exact code and run/source identity, guarded session start, chronological stage receipts, and all six saved stage outputs matching their console logs. Assessment also validates every receipt-bound output and consumed source.','Limitations':'Blank saved counters are preserved as unavailable metadata. This does not establish independent full model refitting; completed predictive training is reused. No predictive training, notebook editing or invented counters occurred.'}
    return raw,record
