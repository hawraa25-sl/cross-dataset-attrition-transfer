"""Read-only Step4 selected-state forensics; writes a NEW evidence-only Phase0 successor locally.
Never imports or executes the modeling code, loads estimators, scans directories, or fits models.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
import ast,csv,io,json,hashlib,zipfile,html,shutil,collections,re
csv.field_size_limit(64*1024*1024)
T=Path(__file__).resolve().parent
SELECTED=['IBM_Extended_LR_PRIMARY','HR_Primary_Core_LR_PRIMARY']
H=lambda b:hashlib.sha256(b).hexdigest()
def jb(v):return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def pin(p):
 p=Path(p);return {'Path':str(p.resolve()),'Bytes':p.stat().st_size,'SHA256':H(p.read_bytes())}
def write(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():assert p.read_bytes()==b,'Immutable successor artifact differs: '+str(p)
 else:p.write_bytes(b)
 return pin(p)
def table(p,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r));buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=fields,lineterminator='\n');w.writeheader()
 for r in rows:w.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in r.items()})
 return write(p,buf.getvalue().encode('utf-8-sig'))
def checked_file(name,expected):
 p=T/name;b=p.read_bytes();assert H(b)==expected,'Changed source evidence: '+name;return b

def main():
 predecessor_zip=Path('C:/Users/user/Downloads/S6_0_FINAL_EVIDENCE_RECOVERY_20261202T133520738475Z_db6c17eb-20261202T134936Z-1-001.zip')
 with zipfile.ZipFile(predecessor_zip) as z:
  root=z.namelist()[0].split('/')[0]+'/'
  raw=z.read(root+'external/Step6_Revised_Scope_Handoff_Receipt_v1.json');assert H(raw)=='90e88d77d3636778577db07b876ed79187a7e828e6f283c07e5022044eb24d65'
  predecessor=json.loads(raw);state=json.loads(z.read(root+'private/State.json'))
  assert len(state['Results'])==164 and all(v['Status']=='PASS' for v in state['Results'].values())
  progress_pin=predecessor['Progress_Successor'];progress_raw=z.read(root+progress_pin['Path'].split(root,1)[1]);assert H(progress_raw)==progress_pin['SHA256']
  previous_progress=list(csv.DictReader(io.StringIO(progress_raw.decode('utf-8-sig'))))
 source_map=state['Step4_Map'];lookup={r['Original_Source_Path']:r for r in source_map}
 code_names=['Step4_Phase9_Executed_Source.py','Step4_Phase11_Executed_Source.py','Step4_Phase14_Executed_Source.py']
 code_pins={};code_text={};code_paths={}
 for name in code_names:
  matches=[r for r in source_map if PurePosixPath(r['Original_Source_Path']).name==name]
  assert len({r['Source_SHA256'] for r in matches})==1
  row=matches[0];b=checked_file(name,row['Source_SHA256']);ast.parse(b.decode('utf-8'))
  code_pins[name]={'Recorded_Path':row['Original_Source_Path'],'SHA256':row['Source_SHA256'],'Local_Verified_Copy':str((T/name).resolve()),'Packaged_Relative_Path':row['Packaged_Relative_Path']}
  code_text[name]=b.decode('utf-8');code_paths[name]=row['Original_Source_Path']
 p9_e=json.loads(checked_file('Step4_Primary_Run_Evidence.json','6561d5d770876fe97c79ffa5b4c10ae011b13a1fd7cac335f6aaf3fd0d522116'))
 p11_e=json.loads(checked_file('Step4_Phase11_Run_Evidence_With_Intervals.json','88f3a623b5b680f6e7508b96e409c41b998625ee4dc3530fcd1b22bf6f119abf'))
 assert p9_e['Executed_Source']['SHA256']==code_pins[code_names[0]]['SHA256']
 assert p11_e['Executed_Source']['SHA256']==code_pins[code_names[1]]['SHA256']
 identities={}
 for phase,run in [('P9',p9_e['Run_Directory']),('P11',p11_e['Run_Directory'])]:
  p=run+'/Fitting_Identity.json';b=checked_file(phase+'_Fitting_Identity.json',lookup[p]['Source_SHA256']);d=json.loads(b);identities[phase]=d
  assert all(s in d.get('Experiment_IDs',d.get('Procedures',[])) for s in SELECTED)
  assert d.get('Code_SHA256',d.get('Source_SHA256'))==code_pins['Step4_Phase9_Executed_Source.py' if phase=='P9' else 'Step4_Phase11_Executed_Source.py']['SHA256']
 p15_raw=checked_file('Step4_Phase15_Run_Evidence.json','37fd37c54ee93e58696e465f53126a7fdef7813ed0d9333838ed1e8d7d0aa50c');p15=json.loads(p15_raw)
 inventory_raw=checked_file('Step4_Final_Artifact_Inventory.csv',p15['Final_Control_Hashes_Excluding_This_Evidence']['Step4_Final_Artifact_Inventory.csv'])
 inventory=list(csv.DictReader(io.StringIO(inventory_raw.decode('utf-8-sig'))))
 assert len(inventory)==len(p15['Stable_Content_Hashes'])==15944
 assert {r['Packaged_Relative_Path']:r['SHA256'] for r in inventory}==p15['Stable_Content_Hashes']
 origin=Path('C:/Users/user/Downloads/SOURCE_RESOLUTION_20261105T235516954017Z_dcbb90ed.zip');assert H(origin.read_bytes())=='96940cd57db5d6281b36c8b69623122b320ec8ec0507b98271243acac8ac70cc'
 with zipfile.ZipFile(origin) as z:
  seal_raw=z.read('evidence/aeaa4e0bfcb1d6c9/Final_Seal.json');ext_raw=z.read('evidence/5fa3d0d3a3f84f9c/EXPANDED_GATE_UPDATE_20261104T235651696682Z_b5c2cdf2_FULL_SUBMISSION.zip.seal.json')
 assert H(ext_raw)=='5fa3d0d3a3f84f9cf652c28eafc4297786f430e6cf08d097c639aa3f91a0f61d'
 ext=json.loads(ext_raw);seal=json.loads(seal_raw);assert H(seal_raw)==ext['Supplement_Seal_SHA256']
 # Reconstruct ONLY the recorded member inventory from the hash-bound packaging inputs.
 combined=[{'Archive_Member':'Preserved_Phase15_Package/'+n,'SHA256':h,'Origin':'PHASE15_STABLE_CONTENT'} for n,h in p15['Stable_Content_Hashes'].items()]
 combined += [{'Archive_Member':'Preserved_Phase15_Package/08_Final_Verification/'+n,'SHA256':h,'Origin':'PHASE15_FINAL_CONTROL'} for n,h in p15['Final_Control_Hashes_Excluding_This_Evidence'].items()]
 combined.append({'Archive_Member':'Preserved_Phase15_Package/08_Final_Verification/Step4_Phase15_Run_Evidence.json','SHA256':H(p15_raw),'Origin':'PHASE15_RECEIPT'})
 combined += [{'Archive_Member':'Current_Amendment_and_Handoff/'+n,'SHA256':h,'Origin':'SEALED_AMENDMENT'} for n,h in seal['Files'].items()]
 combined.append({'Archive_Member':'Current_Amendment_and_Handoff/Final_Seal.json','SHA256':H(seal_raw),'Origin':'AMENDMENT_SEAL'})
 combined.append({'Archive_Member':'CURRENT_README.txt','SHA256':'BOUND_BY_PREVIOUS_ARCHIVE_READBACK','Origin':'PACKAGING_README'})
 assert len(combined)==ext['Payload_Artifacts']==16195 and len({r['Archive_Member'] for r in combined})==16195
 model_suffixes={'.pkl','.pickle','.joblib','.cloudpickle','.skops','.cbm','.onnx','.h5','.hdf5','.pt','.pth'}
 assert not [r for r in combined if PurePosixPath(r['Archive_Member']).suffix.lower() in model_suffixes]
 assert not [r for r in combined if not PurePosixPath(r['Archive_Member']).suffix]
 assert not [r for r in source_map if PurePosixPath(r['Original_Source_Path']).suffix.lower() in model_suffixes]
 serializers={'pickle.dump','pickle.dumps','cloudpickle.dump','cloudpickle.dumps','joblib.dump','torch.save','dill.dump','dill.dumps'}
 findings=[];excerpts=[]
 def excerpt(name,label,start,end,meaning):
  lines=code_text[name].splitlines();text='\n'.join(lines[start-1:end])
  excerpts.append({'Source_File':name,'Source_SHA256':code_pins[name]['SHA256'],'Recorded_Path':code_paths[name],'Evidence_Label':label,'Line_Start':start,'Line_End':end,'Code':text,'Interpretation':meaning})
 for name in code_names:
  tree=ast.parse(code_text[name]);calls=[(n.lineno,ast.unparse(n.func)) for n in ast.walk(tree) if isinstance(n,ast.Call)]
  assert not [r for r in calls if r[1] in serializers or r[1].endswith(('.save_model','.to_pickle'))]
  findings.append({'Source_File':name,'Source_SHA256':code_pins[name]['SHA256'],'Estimator_Serialization_API_Calls':0,'LightGBM_dump_model_Is_Serialization':False,'Original_Source_Executed_By_This_Audit':False})
 excerpt(code_names[0],'In-memory final raw and calibrated estimators',676,685,'Fits final_raw and final_cal on the permitted source outer-training partition and uses them for held-out predictions; neither object is written here.')
 excerpt(code_names[0],'Returned persistence payload',687,695,'Only prediction, metric, candidate, calibration-probability, threshold, runtime, warning and fit-audit DataFrames are returned. No fitted estimator or preprocessing/calibrator state is returned.')
 excerpt(code_names[0],'Primary outer-unit writer',789,800,'Every returned table is written as name.csv; Complete.json binds those CSVs plus console/started records.')
 excerpt(code_names[0],'Candidate checkpoint meaning',659,664,'Inner_Candidate_Checkpoints stores parameter choices, AP scores and eligibility in JSON, not a fitted candidate model.')
 excerpt(code_names[0],'Calibrator construction',592,597,'CalibratedClassifierCV uses sigmoid, explicit CV and ensemble=False. A fitted calibrated wrapper contains its own final base and sigmoid calibrators; these objects are not persisted.')
 excerpt(code_names[1],'Shared Phase9 implementation',995,1005,'StabilityRun inherits PrimaryRun, including run_unit and its table-only return payload.')
 excerpt(code_names[1],'Additional-repetition unit writer',1275,1282,'Phase11 repeats the same table-to-CSV writer and receipt structure for repetitions 4 and 5; it does not serialize fitted models.')
 excerpt(code_names[1],'Compressed bootstrap arrays are not models',1378,1385,'The .npz data are employee bootstrap frequencies/IDs/seeds, loaded with allow_pickle=False; they are not fitted estimators.')
 excerpt(code_names[2],'Selection does not fit/export a full-cohort estimator',505,509,'Final selection evidence explicitly records Predictive_Model_Fits=0, Calibrator_Fits=0, New_Predictions=0 and Full_Cohort_Refits=0.')
 # Confirm exact selected unit identities in the verified source map; do not invent a physical model filename.
 units=[]
 for phase,run,expected_count,scope in [('P9',p9_e['Run_Directory'],15,'ORIGINAL_THREE_REPETITIONS'),('P11',p11_e['Run_Directory'],10,'ADDITIONAL_TWO_REPETITIONS_SCOPE_PENDING')]:
  for proc in SELECTED:
   matching_records=[r for r in source_map if r['Original_Source_Path'].startswith(run+'/Units/'+proc+'__') and r['Original_Source_Path'].endswith('/Complete.json')]
   by_path={}
   for r in matching_records:
    if r['Original_Source_Path'] in by_path:assert by_path[r['Original_Source_Path']]['Source_SHA256']==r['Source_SHA256'],'Conflicting recorded completion identities'
    by_path[r['Original_Source_Path']]=r
   matching=list(by_path.values())
   assert len(matching)==expected_count
   for row in matching:
    path=row['Original_Source_Path'];uid=PurePosixPath(path).parent.name
    related=[r for r in source_map if r['Original_Source_Path'].startswith(str(PurePosixPath(path).parent)+'/')]
    assert not [r for r in related if PurePosixPath(r['Original_Source_Path']).suffix.lower() in model_suffixes]
    units.append({'Procedure_ID':proc,'Evaluation_Schedule':scope,'Fitting_Unit_ID':uid,'Completion_Receipt_Path':path,
      'Recorded_Completion_SHA256':row['Source_SHA256'],'Packaged_Completion_Member':row['Packaged_Relative_Path'],
      'Recorded_Selected_Unit_Artifact_Count':len({(r['Original_Source_Path'],r['Source_SHA256']) for r in related}),'Serialized_Estimator_Artifact_Identities':0,
      'Expected_Model_File_From_Executed_Writer':'NONE_IMPLEMENTED','Fitted_State_Evidence_Status':'BLOCKED_NOT_SERIALIZED_BY_EXECUTED_WRITER'})
 samples=[]
 for name in ['P9IBM_Complete.json','P9HRUnit_Complete.json','P11IBMUnit_Complete.json','P11HRUnit_Complete.json']:
  b=(T/name).read_bytes();d=json.loads(b);u=next(u for u in units if u['Fitting_Unit_ID']==d['Unit_ID']);assert H(b)==u['Recorded_Completion_SHA256']
  assert d['Status']=='VALIDATED_COMPLETE' and len(d['Outputs'])==9 and all(e['Path'].endswith('.csv') for e in d['Outputs'].values())
  samples.append({'Sample_File':name,'Unit_ID':d['Unit_ID'],'Recorded_SHA256':H(b),'Output_Roles':sorted(d['Outputs']),
       'Every_Output_Is_CSV':True,'Serialized_Estimator_Reference_Present':False})
 assert len(units)==50
 exports=[]
 for path in [r'C:/Users/user/OneDrive/Desktop/EmployeeAtritionThesis/Step4/2 notebook together/Step4_Internal_Modeling_Final (1).ipynb',
              r'C:/Users/user/Downloads/Step4_Internal_Modeling_Final.ipynb',r'C:/Users/user/Downloads/Step4_Phase11_Shortlist_Stability.ipynb',
              r'C:/Users/user/Downloads/Step4_Internal_Modeling_Development.ipynb']:
  f=Path(path);row={'Documented_Local_Export':path,'Accessible':f.is_file(),'Role':'NOTEBOOK_CODE_AND_OUTPUT_EXPORT_NOT_A_SERIALIZED_ESTIMATOR'}
  if f.is_file():row.update(SHA256=H(f.read_bytes()),Bytes=f.stat().st_size)
  exports.append(row)
 run_id='S6_0_STEP4_STATE_FORENSICS_20261202_'+datetime.now(timezone.utc).strftime('%H%M%S%fZ')
 out=T/'successors'/run_id;payload=out/'payload';payload.mkdir(parents=True)
 source_bindings=[]
 for name,info in code_pins.items():
  source_bindings.append({'Role':'EXECUTED_CODE','Local_Artifact':name,**info});write(payload/'executed_sources'/name,(T/name).read_bytes())
 for name in ['Step4_Primary_Run_Evidence.json','Step4_Phase11_Run_Evidence_With_Intervals.json','P9_Fitting_Identity.json','P11_Fitting_Identity.json','Step4_Final_Artifact_Inventory.csv','Step4_Phase15_Run_Evidence.json']:
  source_bindings.append({'Role':'HASH_VERIFIED_RECORDED_EVIDENCE','Local_Artifact':name,**pin(T/name)})
 inv_summary={
  'Source_Map_Entries':len(source_map),'Phase15_Inventory_Entries':len(inventory),'Phase15_Inventory_SHA256':H(inventory_raw),
  'Phase15_Inventory_Record_Binding':'Final_Control_Hashes_Excluding_This_Evidence in exact Phase15 Run Evidence',
  'Source_Map_Serialized_State_Extension_References':0,'Phase15_Inventory_Serialized_State_Extension_References':0,
  'Phase15_Inventory_Extensionless_Entries':0,'Phase15_Inventory_Extension_Counts':dict(collections.Counter(PurePosixPath(r['Packaged_Relative_Path']).suffix.lower() for r in inventory)),
  'Current_Amendment_Seal_Files':len(seal['Files']),'Current_Amendment_Seal_SHA256':H(seal_raw),
  'Recorded_Combined_Submission_Payload_Members':len(combined),'External_Seal_Payload_Count':ext['Payload_Artifacts'],
  'Additional_Archive_Root_Control_Members':3,'Combined_Member_Inventory_Derived_From':'Hash-bound preserved-package and amendment member inventories plus the recorded packaging layout',
  'Full_Submission_Archive':{'Path':ext['Archive'],'Recorded_SHA256':ext['SHA256'],'Drive_File_ID':'1VrkchpeykbPcdOr5AVpJfX35F3OSc-T7','Size_Bytes':336771025},
  'Full_Submission_Binary_Redownload_This_Run':'NOT_PERFORMED: Drive connector rejected size above 268435456 bytes. Recorded verified inventories and seals inspected instead.',
  'Compressed_Artifacts':[{'Member':r['Packaged_Relative_Path'],'Role':r['Role'],'Source_Phase':r['Source_Phase'],'SHA256':r['SHA256'],
      'Interpretation':'Employee bootstrap-frequency array, not an estimator' if r['Packaged_Relative_Path'].endswith('.npz') else 'Recorded Phase12 governance/scope package, not a selected-estimator export'} for r in inventory if r['Packaged_Relative_Path'].endswith(('.npz','.zip'))],
  'No_Compressed_Or_Extensionless_Estimator_Output_Specified_By_Verified_Writers':True,
  'Selected_Unit_Completion_Records_In_Inventory':50,'Unit_Counting_Rule':'Distinct exact recorded completion path and SHA256; repeated logical-role rows are not new fitting units.','Completion_Bodies_Individually_Read_As_Samples':4,
  'Model_Archive_Omission_Claim':'NOT_SUPPORTED: governing writers did not create serialized estimator outputs in the first place.',
  'Recorded_Model_Files_Missing_Claim':'NOT_APPLICABLE: no selected-estimator output path/hash was registered by these writers.'}
 summary={
  'Run_ID':run_id,'Scope':SELECTED,'Finding':'SELECTED_ESTIMATOR_SERIALIZATION_NOT_IMPLEMENTED_IN_VERIFIED_EXECUTED_WRITERS',
  'Fitted_State_Gap_Status':'BLOCKED_NOT_SERIALIZED','Forensic_Investigation_Complete':True,
  'Original_Required_Internal_Evaluation_Slots':30,'Additional_Conditional_Internal_Evaluation_Slots':20,
  'State_Components_Not_Persisted':['final raw fitted Pipeline and learned preprocessing','final calibrated classifier and its fitted base Pipeline','fitted sigmoid calibrator parameters/objects'],
  'Saved_Instead':['outer held-out raw/calibrated probabilities','training-side OOF probability evidence','selected hyperparameters and MCC thresholds','fit membership hashes/logs','candidate-score checkpoints','CSV artifact hashes and completion JSON'],
  'No_Selected_Full_Cohort_Refit_Export':'Exact Phase14 code records Full_Cohort_Refits=0; a selected evaluation procedure is not a saved full-source estimator.',
  'Recorded_P9_Model_Loading_Environment':p9_e['Software'],'Recorded_P11_Model_Loading_Environment':p11_e['Software'],
  'Model_States_Found':0,'Models_Deserialized':0,'Predictions_Reconstructed':0,'Predictive_Model_Fits':0,'Calibrator_Fits':0,
  'Broad_Directory_Scans':0,'Previously_Completed_Phase0_Checks_Reexecuted':0,'Inherited_Successful_Phase0_Units':164,
  'No_Model_Substitution':True,'No_Gap_Pass_Claim':True,'Scientific_Scope_Approved':False,'Ready_For_Explanation_Execution':False,
  'Necessary_Future_Decision':'The missing selected internal estimators cannot be recovered from these table-only outputs. Any new reconstruction fitting or altered explanation scope requires a separate explicit decision and specification; neither was performed.',
  'Limit':'Conclusion concerns the governing recorded code, inventories, exact referenced artifacts and documented accessible notebook exports. It does not claim a scan of unrecorded personal storage.'}
 report_pins={}
 for name,data in [('Step4_State_Forensic_Findings.json',summary),('Step4_Archive_Inventory_Findings.json',inv_summary),('Step4_Executed_Code_Analysis.json',findings),('Step4_Source_Bindings.json',source_bindings),('Step4_Local_Export_Checks.json',exports),('Step4_Completion_Receipt_Samples.json',samples)]:report_pins[name]=write(payload/name,jb(data))
 report_pins['Step4_Serialization_Code_Evidence.csv']=table(payload/'Step4_Serialization_Code_Evidence.csv',excerpts)
 report_pins['Step4_Selected_Unit_Persistence_Inventory.csv']=table(payload/'Step4_Selected_Unit_Persistence_Inventory.csv',units)
 # Machine-checkable line excerpts and compact human report; original source bytes are included separately.
 blocks=[]
 for e in excerpts:blocks.append('<h3>'+html.escape(e['Evidence_Label'])+'</h3><p>'+html.escape(e['Source_File'])+' · lines '+str(e['Line_Start'])+'–'+str(e['Line_End'])+'</p><pre>'+html.escape(e['Code'])+'</pre><p>'+html.escape(e['Interpretation'])+'</p>')
 body='''<!doctype html><html><head><meta charset="utf-8"><title>Step 4 selected fitted-state forensics</title><style>body{font:16px/1.5 system-ui;margin:40px auto;max-width:1050px;padding:0 24px;color:#172b3a}h1,h2{color:#123b58}pre{font:12px/1.5 monospace;white-space:pre-wrap;background:#f2f5f7;padding:18px;overflow-wrap:anywhere}.status{background:#fff1d1;padding:20px;border-left:5px solid #b87900}table{border-collapse:collapse;width:100%}td,th{padding:9px;border:1px solid #ccd4da;text-align:left}</style></head><body>'''
 body+='<h1>Step 4 selected fitted-state evidence</h1><p>'+html.escape(run_id)+'</p><div class="status"><strong>Finding: estimator serialization was not implemented in the verified training writers.</strong><br>The investigation is complete. The fitted-state evidence gap remains BLOCKED; no model fitting or substitution was performed.</div>'
 body+='<h2>What happened</h2><p>For IBM Extended LR and HR Primary Core LR, the exact Phase 9 and Phase 11 code fits final raw pipelines and calibrated classifiers in memory. It computes saved predictions, then returns and writes tables. The estimator objects, learned preprocessing state and fitted sigmoid calibrators are not exported. Phase 14 selects a procedure from saved evaluation evidence and records zero full-cohort refits.</p>'
 body+='<p>Candidate checkpoints contain settings and inner-fold scores. Calibration evidence contains training-side probabilities. Complete.json lists CSV outputs and log/started records. These files establish evaluation provenance, but they do not contain an executable fitted estimator.</p>'
 body+='<h2>Evidence coverage</h2><table><tr><th>Evidence</th><th>Observed result</th></tr><tr><td>Executed source</td><td>Exact Phase 9, 11 and 14 source hashes match the governing source-artifact map.</td></tr><tr><td>Configurations</td><td>Both selected procedures occur in the hash-verified fitting identities; the recorded environments are retained separately.</td></tr><tr><td>Inventories</td><td>23,813 source-map entries and 15,944 preserved-package entries inspected; 241 amendment files and the combined 16,195 payload-member accounting reconciled.</td></tr><tr><td>Selected evaluations</td><td>30 original slots and 20 additional conditional slots; no serialized-estimator output identity is registered.</td></tr><tr><td>Completion receipts</td><td>50 recorded selected-unit identities; four receipt bodies individually sampled and hash-verified, all listing only nine CSV roles.</td></tr><tr><td>Compressed or extensionless states</td><td>No estimator serialization path of either kind is specified. The four .npz artifacts are bootstrap-frequency arrays; the two nested ZIPs are Phase 12 governance/scope packages. No extensionless inventory entry exists.</td></tr><tr><td>Existing Phase 0</td><td>All 164 successful units inherited. No successful check, broad directory scan or scientific calculation repeated.</td></tr></table>'
 body+='<h2>Classification</h2><p><strong>Not implemented:</strong> supported by the complete fit-to-write paths. <strong>Omitted from archive:</strong> not supported, because no estimator file was produced by those paths. <strong>Recorded model file missing:</strong> no such selected-model output path/hash exists in the governing records examined.</p>'
 body+='<h2>Limits and next decision</h2><p>The 337 MB submission archive exceeds the connector download limit, so this run inspected its recorded hash-bound member inventories and seals rather than repeating whole-archive download/read-back. The recorded payload count reconciles exactly. No broad search of unrecorded personal storage was performed.</p><p>Without a separately saved state export, reconstructing these estimators would require new fitting. That was not authorized or performed. The remaining explanation-scope or reconstruction decision must be explicit; this report does not freeze the Step 6 plan or approve another model as a substitute.</p>'
 body+='<h2>Supporting executed code</h2>'+''.join(blocks)+'</body></html>'
 report_pins['Step4_Fitted_State_Forensic_Report.html']=write(payload/'Step4_Fitted_State_Forensic_Report.html',body.encode('utf-8'))
 write(payload/'forensic_audit.py',Path(__file__).read_bytes())
 previous_progress.append({'Phase':'S6-0 STEP4 FITTED-STATE FORENSICS','Run_ID':run_id,'Status':'FORENSIC_AUDIT_COMPLETE_GAP_BLOCKED_NOT_SERIALIZED','Explanation_Execution':False})
 progress=table(out/'external/Step6_Phase_Progress_Register_Step4_Forensics_v1.csv',previous_progress)
 files=sorted(p for p in payload.rglob('*') if p.is_file());inventory_pin=table(payload/'Artifact_Inventory.csv',[{'Member':p.relative_to(payload).as_posix(),'Bytes':p.stat().st_size,'SHA256':H(p.read_bytes())} for p in files])
 files=sorted(p for p in payload.rglob('*') if p.is_file());manifest={'Members':[{'Member':p.relative_to(payload).as_posix(),'Bytes':p.stat().st_size,'SHA256':H(p.read_bytes())} for p in files]}
 write(payload/'Payload_SHA256.json',jb(manifest));archive=out/'archives'/(run_id+'_Review.zip');archive.parent.mkdir()
 with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(payload.rglob('*')):
   if p.is_file():z.write(p,p.relative_to(payload).as_posix())
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
  assert set(z.namelist())=={m['Member'] for m in manifest['Members']}|{'Payload_SHA256.json'}
  for m in manifest['Members']:
   b=z.read(m['Member']);assert len(b)==m['Bytes'] and H(b)==m['SHA256']
 receipt={'Run_ID':run_id,'Phase0_Step4_Forensic_Audit_Complete':True,'Fitted_State_Gap_Status':'BLOCKED_NOT_SERIALIZED',
  'Immediate_Predecessor':{'Run_ID':predecessor['Run_ID'],'Receipt_SHA256':H(raw),'Review_ZIP':predecessor['Review_ZIP']},
  'Inherited_Successful_Phase0_Units':164,'Prior_Checks_Reexecuted':0,'Broad_Directory_Scans':0,'Model_Fits':0,'Models_Deserialized':0,'Predictions_Reconstructed':0,
  'Revised_Scope_Audit_Executed':True,'Confirmed_Scope_Evidence_Ready':False,'Ready_For_Updated_Plan_Drafting':True,'Ready_For_Explanation_Execution':False,
  'Step6_Plan_Frozen':False,'Scientific_Scope_Approved':False,'Reports':report_pins,'Artifact_Inventory':inventory_pin,
  'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Progress_Successor':progress,
  'Recorded_State_File_Disposition':'No serialized selected-estimator output was implemented in the verified execution paths. No gap PASS or model substitution claimed.'}
 rp=write(out/'external/Step6_Step4_State_Forensic_Receipt_v1.json',jb(receipt))
 delivery=write(out/'external/Step6_Step4_State_Forensic_Delivery_v1.json',jb({'Run_ID':run_id,'Receipt':rp,'Review_ZIP':pin(archive),'Archive_Readback':'PASS','Fitted_State_Gap_Status':'BLOCKED_NOT_SERIALIZED'}))
 write(T/'Latest_Forensic_Successor.json',jb({'Run_ID':run_id,'Directory':str(out.resolve()),'Receipt':rp,'Delivery':delivery,'Review_ZIP':pin(archive)}))
 print(json.dumps({'Run_ID':run_id,'Finding':summary['Finding'],'Fitted_State_Gap_Status':summary['Fitted_State_Gap_Status'],'Archive':pin(archive),'Receipt':rp,'Delivery':delivery},indent=2))

if __name__=='__main__':main()
