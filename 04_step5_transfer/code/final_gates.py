"""Only final notebook and archive verification. No scientific code imported/executed."""
from check_uploaded import PaperChecker,need,hb,jb,cb,records,NS,W,para_text
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from copy import deepcopy
from contextlib import contextmanager
import ast,base64,csv,gzip,hashlib,html,io,json,os,re,shutil,sys,platform,threading,time,traceback,uuid,zipfile,xml.etree.ElementTree as E

CHECKS=['P13_AUTHORITY','P13_ENVIRONMENT','P13_RPT_P01','P13_RPT_P03','P13_EXPERIMENT_COVERAGE','P13_METRIC_READBACK','P13_UNCERTAINTY_FAIRNESS','P13_LINEAGE_PRESERVATION','P13_REPORTS_REGISTERS','P13_MANUSCRIPT','P13_EXECUTED_NOTEBOOK','P13_PACKAGES']
ROLES=['Step5_External_Predictions.csv','Step5_Primary_Transfer_Results.csv','Step5_Transfer_Degradation_Results.csv','Step5_Strict_Expanded_Comparison.csv','Step5_Compensation_Sensitivity_Results.csv','Step5_HR_Target_Sensitivity_Results.csv','Step5_External_Calibration_Results.csv','Step5_External_Confusion_Matrices.csv','Step5_Transfer_Fairness_Results.csv','Step5_Domain_Shift_Transfer_Interpretation.csv','Step5_Confidence_Intervals.csv','Step5_Verification_Report.csv','Step5_Transfer_Completion_Report.docx']
REGISTERS={'Step5_Input_Artifact_Manifest_v1.csv':'INPUT_MANIFEST','Step5_Transfer_Feature_Register_v1.csv':'FEATURE_REGISTER','Step5_Experiment_Register_v1.csv':'EXPERIMENT_REGISTER','Step5_Compensation_Transformation_Register_v1.csv':'COMPENSATION_REGISTER','Step5_Target_Register_v1.csv':'TARGET_REGISTER','Step5_Random_Seed_Register_v1.csv':'SEED_REGISTER','Step5_Change_and_Deviation_Register_v1.csv':'CHANGE_REGISTER'}
LIMITATIONS={'Unavailable_Phase11_Intervals':74,'Supplementary_HR':'Race, Hispanic/Latino identity and citizenship COUNTS_ONLY; Hawraa Slaiman, 2026-11-12; not supervisor approval','Uncertainty':'Conditional on saved fits; excludes source retraining','Overlapping_Refits':'15 descriptive correlated refits, not independent samples','Repeats':'After earlier result inspection','Interpretation':'Domain differences do not establish causes of transfer performance','Step6':'NOT RUN'}

def normal(s):return s.replace('\r\n','\n').rstrip()+'\n'
def cellsource(c):return ''.join(c.get('source',[])) if isinstance(c.get('source'),list) else c.get('source','')
def outputtext(c):
 out=[]
 for o in c.get('outputs',[]):
  for value in [o.get('text',''),o.get('data',{}).get('text/plain',''),o.get('data',{}).get('text/html','')]:out.append(''.join(value) if isinstance(value,list) else str(value))
 return '\n'.join(out)
def pins(obj):
 if isinstance(obj,dict):
  p=obj.get('Path',obj.get('Exact_Path'));h=obj.get('SHA256',obj.get('Recorded_SHA256'))
  if isinstance(p,str) and isinstance(h,str) and re.fullmatch('[a-fA-F0-9]{64}',h):yield {'Path':p,'SHA256':h.lower()}
  for value in obj.values():yield from pins(value)
 elif isinstance(obj,list):
  for value in obj:yield from pins(value)

class FinalGates(PaperChecker):
 def __init__(self,cfg,code_files):
  super().__init__(cfg);self.relocation=None;self.dependencies={};self.verified={};self.open_references=[];self.non_drive_refs=[];self.roles=[];self.checks={k:{'Status':'NOT_RUN'} for k in CHECKS};self.control_state='NOT_RUN';self.archive_state='NOT_RUN';self.code_files=code_files
  self.tag='P13_FINAL_GATES_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6];self.out=self.project/'14_step5_verification'/self.tag;self.paper=self.project/'15_paper_update'/self.tag;self.gov=self.project/'02_transfer_governance'/self.tag
  for p in [self.out,self.paper,self.gov]:self.physical(p).mkdir(parents=True,exist_ok=False)
  self.save(self.out/'Finalization_Configuration.json',jb(cfg))
  self.save(self.out/'Finalization_Runtime.json',jb({'Python':sys.version,'Platform':platform.platform(),'Scope':'Standard-library evidence verification and packaging only. Scientific fitting environments are preserved from original execution; this is not a replacement D0 scientific-environment gate.'}))
  for name,blob in code_files.items():self.save(self.out/'code'/name,blob)
 def physical(self,path):
  path=str(path)
  if self.relocation:
   old,new=self.relocation
   if path==old or path.startswith(old+'/'):path=new+path[len(old):]
  return Path(path)
 def register(self,pin,role='EXACT_RECORDED_DEPENDENCY'):
  p=str(pin['Path']);h=pin['SHA256'].lower();need('..' not in PurePosixPath(p).parts and ';' not in p,'Not one exact governed path: '+p);need(re.fullmatch('[a-f0-9]{64}',h),'Invalid recorded SHA256 '+p)
  if p.lower().endswith('.zip'):
   item={'Path':p,'SHA256':h,'Disposition':'PRIOR_ARCHIVE_REFERENCE_ONLY_NOT_EMBEDDED'}
   if item not in self.open_references:self.open_references.append(item)
   return
  if p.lower().endswith('.ipynb') and p!=getattr(self,'notebook_pin',{}).get('Path'):
   item={'Path':p,'SHA256':h,'Disposition':'HISTORICAL_NOTEBOOK_REFERENCE_NOT_CURRENT_EXECUTED_SNAPSHOT','Reason':'The one required final executed notebook is separately verified and snapshotted. Historical/working-notebook identities remain references; their historical hashes are not asserted to describe the mutable current file.'}
   if item not in self.open_references:self.open_references.append(item)
   return
  if not p.startswith('/content/drive/MyDrive/'):
   item={'Path':p,'SHA256':h,'Role':role}
   if item not in self.non_drive_refs:self.non_drive_refs.append(item)
   return
  actual=str(self.physical(p));previous=self.dependencies.get(actual)
  need(previous is None or previous['SHA256']==h,'Conflicting recorded identities for '+actual)
  if previous:previous['Roles']=sorted(set(previous['Roles']+[role]));previous['Recorded_Paths']=sorted(set(previous['Recorded_Paths']+[p]))
  else:self.dependencies[actual]={'Path':actual,'SHA256':h,'Recorded_Paths':[p],'Roles':[role]}
 def published_identity_pin(self,pin):
  # Publication inventory is itself hash-verified by recover_saved_checks().
  # Only an exact recorded hash AND the complete archive-member suffix can relocate a local path.
  path=str(pin['Path']);expected=pin['SHA256']
  if path.startswith('/content/drive/MyDrive/') or not getattr(self,'publication_rows',None):return {'Path':path,'SHA256':expected}
  normalized=path.replace(chr(92),'/');matches={}
  for row in self.publication_rows:
   member=str(row.get('Archive_Member','')).replace(chr(92),'/').lstrip('/')
   published=row.get('Published_Path','');recorded=row.get('Expected_SHA256','')
   if row.get('Status')=='PASS' and recorded==expected and member and normalized.endswith('/'+member):
    need(row.get('Observed_SHA256',recorded)==recorded,'Publication inventory has conflicting observed/recorded identities')
    need(published.startswith('/content/drive/MyDrive/'),'Published alias is not an exact Drive location')
    matches[published]={'Path':published,'SHA256':expected}
  need(len(matches)<=1,'Ambiguous published identity relocation: '+path)
  return next(iter(matches.values())) if matches else {'Path':path,'SHA256':expected}
 def read(self,path,expected=None):
  original_path=str(path);bound=self.published_identity_pin({'Path':original_path,'SHA256':expected}) if expected is not None else {'Path':original_path,'SHA256':expected}
  path=bound['Path'];actual=str(self.physical(path));blob=super().read(actual,expected)
  if expected is not None:self.register({'Path':path,'SHA256':expected},'HASH_VERIFIED_SUPPORT');self.verified[(actual,expected)]=len(blob)
  if path!=original_path:
   record={'Original_Pin':{'Path':original_path,'SHA256':expected},'Published_Pin':bound,'Authority':self.spec['Publication_Receipt'],'Resolution':'Hash-verified published inventory and exact archive-member suffix; observed bytes match recorded hash','Original_Record_Changed':False,'New_Scientific_Execution':False}
   evidence=self.out/'published_identity_aliases'/(hb(jb(record['Original_Pin']))+'.json');data=jb(record)
   if str(evidence) not in self.new_files:self.save(evidence,data)
   else:need(self.new_files[str(evidence)]==hb(data),'Existing alias evidence differs')
   print('Verified published evidence alias:',original_path,'->',path,'SHA256',expected,flush=True)
  return blob
 def read_registered(self,pin,role='SUPPORT'):
  self.register(pin,role);return self.pinread(pin)
 def stage(self,key,fn,prerequisites=()):
  missing=[k for k in prerequisites if self.checks.get(k,{}).get('Status')!='PASS']
  try:
   need(not missing,'Prerequisites not PASS: '+','.join(missing));observed=fn();status='PASS'
  except Exception as exc:observed={'Failure_Reason':str(exc),'Traceback':traceback.format_exc(),'Remedy':'Inspect the specific evidence gap; preserve this failed run. No scientific execution is performed by these cells.'};status='BLOCKED' if missing else 'FAIL'
  pin=self.save(self.out/'checks'/(key+'_'+uuid.uuid4().hex[:8]+'.json'),jb({'Check_ID':key,'Status':status,'Observed':observed,'At_UTC':datetime.now(timezone.utc).isoformat()}));self.checks[key]={'Status':status,'Observed':observed,'Evidence':pin};print(key,status,observed.get('Failure_Reason',''),flush=True);return status
 def catalog(self,phase,name):
  found=[r for r in self.spec['Archive_Catalog'][phase] if r['Path'].endswith('/'+name)];unique={(r['Path'],r['SHA256']) for r in found};need(len(unique)==1,'Missing/ambiguous exact catalog role '+phase+' '+name);p,h=next(iter(unique));return {'Path':p,'SHA256':h}
 def recover(self):
  receipt=json.loads(self.read_registered(self.cfg['Recovery_Receipt'],'RECOVERY_AUTHORITY'));need(receipt['P13_MANUSCRIPT']=='PASS' and receipt['P13_REPORTS_REGISTERS']=='PASS_REUSED_VERIFIED_SAVED_RECORD','Reporting recovery not PASS')
  need(receipt['Verification_Report']==self.cfg['Recovery_Report'] and receipt['Manuscript']==self.cfg['Checked_Manuscript'] and receipt['Provenance']==self.cfg['Checked_Provenance'],'Recovery receipt/pinned checked outputs differ')
  current=records(self.read_registered(receipt['Verification_Report'],'CURRENT_CONSOLIDATED_REPORT'));currentby={r['Check_ID']:r for r in current};need(len(currentby)==len(current),'Duplicate current check IDs');self.recovery=receipt;self.current_report=current;self.current_by=currentby
  binding=json.loads(self.read_registered(receipt['Active_Manuscript_Binding'],'CURRENT_MANUSCRIPT_BINDING'));need(binding['Manuscript']==receipt['Manuscript'] and binding['Provenance']==receipt['Provenance'] and binding['Verification_Report']==receipt['Verification_Report'],'Active binding differs')
  # Reuse historical checks, compare exact records to the successor; no engine imports.
  self.recover_saved_checks()
  for name in ['Run_Started.json','Phase13_Specification.json']+['code/'+n for n in ['phase13_core.py','phase13_final.py','phase13_worker.py','phase7_common.py','phase7_engine.py','phase7_scope.py','phase7_runtime.py','phase7_metrics.py']]:
   raw=self.read(self.source_run/name);self.register({'Path':str(self.source_run/name),'SHA256':hb(raw)},'ORIGINAL_PHASE13_CODE_CONFIG_ANCHORED_BY_RUN_IDENTITY')
  need(binding['Original_Phase13_Report']==self.old_report_pin,'Recovered predecessor report changed since reporting recovery')
  for key in CHECKS[:9]:
   r=currentby[key];saved=self.saved[key];need(r['Status']=='PASS' and r['Evidence_File']==saved['Evidence']['Path'] and r['Evidence_SHA256']==saved['Evidence']['SHA256'] and json.loads(r['Observed'])==saved['Observed'],'Recovered/old check disagreement '+key);self.checks[key]=deepcopy(saved)
  r=currentby['P13_MANUSCRIPT'];need(r['Status']=='PASS','Recovered manuscript check not PASS');pin={'Path':r['Evidence_File'],'SHA256':r['Evidence_SHA256']};record=json.loads(self.read_registered(pin,'MANUSCRIPT_CHECK'));need(record['Check_ID']=='P13_MANUSCRIPT' and record['Status']=='PASS' and record['Observed']['Manuscript']==receipt['Manuscript'] and record['Observed']['Provenance']==receipt['Provenance'],'Manuscript check binding differs');self.checks['P13_MANUSCRIPT']={'Status':'PASS','Observed':record['Observed'],'Evidence':pin,'Mode':'REUSED_OBSERVED_MANUSCRIPT_CHECK'}
  self.manuscript=receipt['Manuscript'];self.provenance=receipt['Provenance'];prov=json.loads(self.pinread(self.provenance));self.check_claims(self.pinread(self.manuscript),prov);need(prov['Updated_Manuscript']==self.manuscript,'Checked provenance is for a different document')
  # Verify the released old-to-new Phase5 path mapping, preserving original recorded paths.
  activation=json.loads(self.pinread(self.spec['Pins']['RELOCATION_ACTIVATION']));need(activation['Status']=='VERIFIED_RELOCATION' and activation['Scientific_Methods_Changed'] is False,'Unreleased relocation');relocation_record=json.loads(self.pinread(activation['Relocation_Record']));active_cfg=json.loads(self.read(activation['Active_Config_Path'],activation['Active_Config_SHA256']));need(relocation_record['Old_Path']==active_cfg['Old_Root'] and relocation_record['New_Path']==active_cfg['New_Root'],'Relocation authority conflict');self.relocation=(active_cfg['Old_Root'],active_cfg['New_Root'])
  for pin in pins(activation):self.register(pin,'RELOCATION_AUTHORITY')
  plan=self.pinread(self.spec['Pins']['FROZEN_PLAN']);doc=E.fromstring(zipfile.ZipFile(io.BytesIO(plan)).read('word/document.xml'));paragraphs=[para_text(p) for p in doc.findall('.//w:p',NS)]
  requirements=[]
  for entry in self.spec['Requirement_Extracts']:
   need(paragraphs[entry['Paragraph_Index']]==entry['Exact_Text'],'Frozen requirement text differs');requirements.append(entry)
  need(paragraphs[930]=='One executed Step5_Transfer_Development.ipynb with checkpoint/coverage records.','Frozen notebook requirement differs; no retrospective reinterpretation')
  self.save(self.out/'Frozen_Notebook_And_Delivery_Requirements.json',jb({'Source':self.spec['Pins']['FROZEN_PLAN'],'Requirements':requirements,'Notebook_Requirement_Paragraph':930,'Notebook_Requirement':paragraphs[930],'Step4_Amendment_Applied':False,'Execution_Interpretation':'Actual Step5 fits with registered checkpoint recovery and independent repeats; metrics-only reconstruction is insufficient. Clean uninterrupted full-notebook execution is not inferred.'}))
  for pin in self.spec['Pins'].values():self.register(pin,'FROZEN_OR_REVIEWED_CONTROL')
  for phase,cat in self.spec['Archive_Catalog'].items():
   for pin in cat:self.register(pin,'SELECTED_'+phase+'_CATALOG')
  for phase,cat in self.spec['Prior']['Published_Aggregates'].items():
   for pin in cat:self.register(pin,'SAVED_'+phase+'_AGGREGATE_OR_EXECUTION')
  # Inspect bound supporting check JSONs and manifests, not unrelated folders.
  for key,value in self.checks.items():
   if value.get('Status')=='PASS':
    for pin in pins(value['Observed']):self.register(pin,'SUPPORT_'+key)
  self.prior_passes={}
  for phase in range(2,12):
   reportpin=self.spec['Pins']['P'+str(phase)+'_REPORT'];report=records(self.pinread(reportpin))
   for row in report:
    if row['Status']=='PASS' and row.get('Evidence_File') and row.get('Evidence_SHA256'):
     checkpin={'Path':row['Evidence_File'],'SHA256':row['Evidence_SHA256']};blob=self.read_registered(checkpin,'PREPARATION_OR_PHASE_CHECK');obj=json.loads(blob) if checkpin['Path'].endswith('.json') else {}
     if isinstance(obj,dict) and obj.get('Check_ID'):
      need(obj['Check_ID']==row['Check_ID'] and obj.get('Status')=='PASS','Prior check JSON contradicts reviewed report '+str(phase)+' '+row['Check_ID']);self.prior_passes[row['Check_ID']]=checkpin
     else:
      need(not isinstance(obj,dict) or obj.get('Status') not in ['FAIL','BLOCKED','NOT_RUN','NOT_VERIFIED'],'Supporting artifact contradicts prior PASS '+row['Check_ID']);self.prior_passes[row['Check_ID']]=reportpin
     for pin in pins(obj):self.register(pin,'PRIOR_PHASE_CHECK_SUPPORT')
  self.progress_pin=next(({'Path':r['Published_Path'],'SHA256':r['Expected_SHA256']} for r in self.publication_rows if r['Archive_Member']=='interpretation/Step5_Phase_Progress_Register_v16_Phase12.csv'),None);need(self.progress_pin,'Missing reviewed 13-phase progress register');self.progress=records(self.pinread(self.progress_pin));need(len(self.progress)==13 and all(r['Status'].startswith('COMPLETE') for r in self.progress[:12]),'Prior phases are not verified complete')
  for r in self.publication_rows:
   if r['Status']=='PASS':self.register({'Path':r['Published_Path'],'SHA256':r['Expected_SHA256']},'PUBLISHED_CURRENT_P12')
  p12report=next(({'Path':r['Published_Path'],'SHA256':r['Expected_SHA256']} for r in self.publication_rows if r['Archive_Member']=='verification/Step5_Verification_Report.csv'),None);need(p12report,'Missing current P12 verification report')
  for row in records(self.pinread(p12report)):
   if row['Status']=='PASS' and row.get('Evidence_File') and row.get('Evidence_SHA256'):
    pin={'Path':row['Evidence_File'],'SHA256':row['Evidence_SHA256']};blob=self.pinread(pin);obj=json.loads(blob) if pin['Path'].endswith('.json') else {}
    if isinstance(obj,dict) and obj.get('Check_ID'):need(obj['Check_ID']==row['Check_ID'] and obj.get('Status')=='PASS','Current P12 PASS has conflicting check evidence');self.prior_passes[row['Check_ID']]=pin
    else:need(not isinstance(obj,dict) or obj.get('Status') not in ['FAIL','BLOCKED','NOT_RUN','NOT_VERIFIED'],'Current P12 supporting evidence contradicts report');self.prior_passes[row['Check_ID']]=p12report
    for p in pins(obj):self.register(p,'CURRENT_P12_CHECK_SUPPORT')
  lineage=self.checks['P13_LINEAGE_PRESERVATION']['Observed']['Crosswalk'];self.lineage_rows=records(self.pinread(lineage))
  for r in self.lineage_rows:self.register({'Path':r['Recorded_Path'] if r.get('Recorded_Path') else r['Path'],'SHA256':r['SHA256']},'PREVIOUSLY_VERIFIED_FITTED_ARTIFACT_LINEAGE')
  for path,h in list(self.new_files.items()):self.register({'Path':path,'SHA256':h},'THIS_FINALIZATION_CODE_OR_RECORD')
  self.prior_passes={key:self.published_identity_pin(pin) for key,pin in self.prior_passes.items()}
  self.execution_coverage();self.build_crosswalk();self.close_dependencies()
  self.control_state='PASS';result={'Status':'PASS','Completed_Mandatory_Checks_Reused':CHECKS[:10],'Actual_Scientific_Scope_Count':len(self.scopes),'No_Fitting':True,'No_Calibration_Tuning_Threshold_Or_Bootstrap':True,'Dependency_Files':len(self.dependencies),'Dependencies_Rehashed_During_Archive_Stream':True,'Frozen_Notebook_Requirement':paragraphs[930],'Not_A_Clean_Uninterrupted_Run_Claim':True};self.save(self.out/'Recovered_Evidence_Verification.json',jb(result));print(json.dumps(result,indent=2),flush=True);print('SAVE/EXPORT your current notebook WITH outputs now, then run Cell3. Do not Run all.',flush=True);return result
 def execution_coverage(self):
  coverage=records(self.pinread(self.checks['P13_EXPERIMENT_COVERAGE']['Observed']['Coverage']));need(len(coverage)==112 and len({r['Fit_ID'] for r in coverage})==112,'Saved execution coverage differs');self.coverage=coverage;self.scopes={};self.reuse={};self.repeat_receipts={}
  frozen=records(self.pinread(self.spec['Pins']['EXPERIMENT_REGISTER']));self.frozen_roles={r['Fit_ID']:r for r in frozen};need(set(self.frozen_roles)=={r['Fit_ID'] for r in coverage},'Coverage/register identities differ')
  for row in coverage:
   fid=row['Fit_ID'];pin={'Path':row['Execution_Evidence'],'SHA256':row['Execution_SHA256']}
   if fid.startswith('RPT_'):
    need(fid in ['RPT_P01','RPT_P03'],'Unregistered repeat in coverage '+fid)
    observed=self.checks['P13_'+fid]['Observed'];need(pin==observed['Comparison'],'Coverage/repeat comparison binding differs '+fid)
    compared=records(self.pinread(pin));need(len(compared)==int(observed['Observed_Comparisons']) and compared and all(r.get('Status')=='PASS' for r in compared),'Recorded repeat comparison CSV not complete/PASS '+fid)
    thresholds=[r for r in compared if r.get('Quantity')=='Source_Threshold'];need(len(thresholds)==1 and thresholds[0]['Rule']=='EXACT' and float(thresholds[0]['Maximum_Absolute_Difference'])==0,'Recorded repeat exact-threshold check differs '+fid)
    print('Verified saved repeat comparison as CSV:',fid,pin['Path'],flush=True)
    continue
   try:obj=json.loads(self.pinread(pin))
   except (ValueError,UnicodeDecodeError) as exc:raise ValueError('Expected scientific/reuse receipt JSON for '+fid+' at '+pin['Path']+' recorded SHA256 '+pin['SHA256']+': '+str(exc)) from exc
   need(obj['Status']=='VERIFIED_COMPLETE','No actual verified completion receipt for '+fid)
   if self.frozen_roles[fid]['Scope']=='REUSE_EVALUATION':self.reuse[fid]=obj
   else:
    need(obj.get('Technical_Checks') and all(v is True for v in obj['Technical_Checks'].values()),'Actual scope isolation/technical checks incomplete '+fid);self.scopes[fid]=obj;procedure=json.loads(self.pinread(obj['Procedure']))
    if fid=='P01' and obj.get('Origin')=='VERIFIED_PHASE6_REUSE':
     need(procedure.get('All26_Checkpoint_Files_Rebound') is True and procedure.get('Scope_IDs_Match') is True and procedure.get('New_Predictive_Fits')==0 and procedure.get('P6_Procedure')==self.spec['Pins']['P6_PROCEDURE'],'Original P01 Phase6 reuse proof differs')
     index=json.loads(self.pinread(obj['Original_P6_Checkpoint_Index']));need(len(index)==26,'P01 original checkpoint set differs');base_fits=0
     for entry in index.values():
      need(entry['Status']=='COMMITTED','P01 original component incomplete');commit=json.loads(self.read(str(PurePosixPath(entry['Attempt'])/'Commit.json'),entry['Commit_SHA256']));metadata=next((p for p in commit['Files'] if p['Path'].endswith('/Unit_Metadata.json')),None);need(metadata,'Missing original P01 source-layer metadata');meta=json.loads(self.pinread(metadata));need(meta['External_Labels_Available_To_Fit'] is False,'Original P01 external labels entered fit');base_fits+=meta['Actual_Base_Fits']
      for pin in commit['Files']:self.register(pin,'P01_ACTUAL_ORIGINAL_COMPONENT')
     need(base_fits==41,'Original P01 actual base-fit coverage differs')
    else:need(procedure.get('No_External_Outcomes_Used') is True,'Missing source-only procedure evidence '+fid)
   for pin in pins(obj):self.register(pin,'ACTUAL_FIT_OR_EVALUATION_'+fid)
   if len(self.scopes) and len(self.scopes)%10==0:print('Verified actual completed scientific receipts:',len(self.scopes),flush=True)
  need(len(self.scopes)==98 and len(self.reuse)==12 and sum(bool(r.get('Source_Heldout')) for r in self.scopes.values())==60,'Scientific source-heldout/reuse scope coverage differs')
  for fid in ['P01','P02','P03','P04']:need(fid in self.scopes and self.frozen_roles[fid]['Scope']=='FULL_SOURCE' and self.frozen_roles[fid]['Representation']=='source_rank','Registered primary results replaced '+fid)
  for rid in ['RPT_P01','RPT_P03']:
   observed=self.checks['P13_'+rid]['Observed'];receipt=json.loads(self.pinread(observed['Independent']));self.repeat_receipts[rid]=receipt
   donepath=self.source_run/'independent_repeats'/rid/'Repeat_Completed.json';raw=self.read(donepath);done=json.loads(raw);need(done['Receipt']==observed['Independent'] and done['Process']==observed['Fresh_Process'] and done['Fresh_Full_Pipeline'] is True and done['Original_Fitted_Checkpoints_Loaded'] is False and done['Reused_Component_Count']==0,'Independent-repeat checkpoint provenance differs '+rid)
   self.register({'Path':str(donepath),'SHA256':hb(raw)},'OBSERVED_EXISTING_COMPLETION_METADATA_ANCHORED_TO_PREVIOUSLY_PINNED_REPEAT_RECEIPT')
   for p,h in done['Output_Hashes'].items():self.register({'Path':p,'SHA256':h},'ACTUAL_INDEPENDENT_REPEAT_DEPENDENCY')
   for pin in pins(receipt):self.register(pin,'ACTUAL_REPEAT_RECEIPT_SUPPORT')
  self.save(self.out/'Actual_Step5_Execution_And_Isolation.json',jb({'Coverage':self.checks['P13_EXPERIMENT_COVERAGE']['Observed']['Coverage'],'Actual_Scientific_Receipts':98,'Source_Heldout_Scopes':60,'Reuse_Evaluations':12,'Independent_Repeats':2,'External_Isolation':'Source-only flags and all technical checks verified in actual saved fit receipts; primary source-rank roles unchanged; transductive exception remains a distinct sensitivity','Metrics_Reconstruction_Substituted_For_Fits':False,'New_Scientific_Execution':False}))
 def build_crosswalk(self):
  old=records(self.pinread(self.checks['P13_REPORTS_REGISTERS']['Observed']['Artifact_Crosswalk']))
  for row in old:
   pin={'Path':row['Actual_Path'],'SHA256':row['SHA256']};self.register(pin,'VERIFIED_LOGICAL_OUTPUT');self.roles.append({'Logical_Artifact':row['Logical_Artifact'],'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Fit_ID':row.get('Fit_ID',''),'Mode':row.get('Mode',''),'Scope_Note':'Preserved original file/cohort/stream; never concatenated'})
  # Earlier duplicate catalog names are resolved by exact partition bindings, not filename selection.
  strict='/content/drive/MyDrive/Step5_Project/06_primary_transfer_results/P8_20261110T105729Z_98b397/Step5_Transfer_Degradation_Results.csv';expanded=strict.replace('/06_primary_transfer_results/','/07_expanded_transfer_results/')
  for path,sha,scope in [(strict,'6523cf7aa09f1b45467fc64511f7974a500fe20a84bb2df8af17b09661f0898b','STRICT'),(expanded,'d6ab2411f589ce1c016b1c45708ea94d52f5186f8c90eeac84d2545b974196cb','EXPANDED')]:self.add_role('Step5_Transfer_Degradation_Results.csv',{'Path':path,'SHA256':sha},scope)
  for fid,obj in {**self.scopes,**self.reuse,**self.repeat_receipts}.items():
   if obj.get('External_Evaluation'):self.add_role('Step5_External_Predictions.csv',obj['External_Evaluation'],fid)
   if obj.get('Source_Heldout'):self.add_role('Source-held-out predictions',obj['Source_Heldout'],fid)
   if obj.get('Audit'):self.add_role('Step5_Source_Fitted_Compensation_Audit.csv',obj['Audit'],fid)
  for logical,key in REGISTERS.items():self.add_role(logical,self.spec['Pins'][key],'GOVERNING_REGISTER')
  for logical,pin in [('Updated IEEE manuscript',self.manuscript),('Checked manuscript provenance',self.provenance),('Environment file',self.spec['Pins']['D0_ENVIRONMENT']),('Change log',self.spec['Pins']['CHANGE_REGISTER'])]:self.add_role(logical,pin,'CURRENT_OR_REUSED')
  # Record governing decision/configuration and exact primary/target-sensitivity source tables.
  for phase,cat in self.spec['Prior']['Published_Aggregates'].items():
   for pin in cat:
    name=PurePosixPath(pin['Path']).name
    if name in ROLES and name!='Step5_Verification_Report.csv':self.add_role(name,pin,phase)
  need(all(any(r['Logical_Artifact']==name for r in self.roles) for name in ROLES if name not in ['Step5_Verification_Report.csv','Step5_Transfer_Completion_Report.docx']),'Genuine missing required logical output')
 def add_role(self,logical,pin,note):
  self.register(pin,'LOGICAL_'+logical);row={'Logical_Artifact':logical,'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Fit_ID':note,'Mode':'EXACT_SAVED_PARTITION_OR_DEPENDENCY','Scope_Note':'Cohorts, probability streams and fitting scopes remain separate'}
  if row not in self.roles:self.roles.append(row)
 def close_dependencies(self):
  # Only follow exact already-recorded metadata, never a recursive filesystem scan.
  visited=set();cursor=0
  while True:
   candidates=[(p,r) for p,r in self.dependencies.items() if p not in visited and (p.endswith('.json') or p.endswith('.csv'))]
   if not candidates:break
   for path,entry in candidates:
    visited.add(path);p=self.physical(path)
    if not p.is_file():continue
    # Employee/prediction CSVs and fitted-state metadata are copied/hashed during packaging, never interpreted as new results.
    name=p.name.lower();metadata=path.endswith('.json') and not any(t in name for t in ['metadata','state','data.json'])
    manifest=path.endswith('.csv') and any(t in name for t in ['manifest','inventory','crosswalk','consumed','identities'])
    if not (metadata or manifest):continue
    if p.stat().st_size>20*1024*1024:continue
    blob=self.read(path,entry['SHA256']);cursor+=1
    if metadata:
     try:obj=json.loads(blob)
     except ValueError:continue
     for pin in pins(obj):self.register(pin,'BOUND_METADATA_DEPENDENCY')
     # Component index commits name their directory and a recorded commit hash.
     entries=obj.values() if isinstance(obj,dict) else []
     for value in entries:
      if isinstance(value,dict) and value.get('Status')=='COMMITTED' and value.get('Attempt') and value.get('Commit_SHA256'):
       folder=PurePosixPath(value['Attempt']);existing=[n for n in ['Commit.json','commit.json'] if self.physical(folder/n).is_file()];need(len(existing)==1,'Ambiguous/missing exact committed checkpoint metadata '+str(folder));self.register({'Path':str(folder/existing[0]),'SHA256':value['Commit_SHA256']},'ATOMIC_COMMIT_METADATA')
    else:
     for row in records(blob):
      pth=row.get('Path') or row.get('Exact_Path') or row.get('Actual_Path') or row.get('Recorded_Path');sha=row.get('SHA256') or row.get('Recorded_SHA256') or row.get('Observed_SHA256')
      if pth and sha and re.fullmatch('[a-fA-F0-9]{64}',sha):self.register({'Path':pth,'SHA256':sha},'RECORDED_MANIFEST_DEPENDENCY')
    if cursor%50==0:print('Targeted metadata records read:',cursor,'| recorded dependencies:',len(self.dependencies),flush=True)
  missing=[p for p in self.dependencies if not self.physical(p).is_file()];self.save(self.out/'Dependency_Availability.csv',cb([{'Path':p,'SHA256':r['SHA256'],'Exists':self.physical(p).is_file(),'Roles':';'.join(r['Roles'])} for p,r in sorted(self.dependencies.items())]));need(not missing,'Missing recorded dependencies (no archive release): '+json.dumps(missing[:25])+'; full list: '+str(self.out/'Dependency_Availability.csv'))
  aliases=[];unresolved=[]
  for item in self.non_drive_refs:
   matches=[{'Path':p,'SHA256':r['SHA256']} for p,r in self.dependencies.items() if r['SHA256']==item['SHA256']]
   if matches:aliases.append({**item,'Verified_Byte_Identical_Drive_Alternatives':matches})
   else:unresolved.append(item)
  self.save(self.out/'NonDrive_Identity_Aliases.json',jb({'Resolved':aliases,'Unresolved':unresolved,'Rule':'A byte-identical copy may satisfy a temporary/local code or authoring dependency; filenames alone cannot.'}));need(not unresolved,'Unresolved non-Drive recorded dependencies; see '+str(self.out/'NonDrive_Identity_Aliases.json')+'; supply exact byte-identical files/bindings, not new hashes')
  self.save(self.out/'Reference_Only_Artifacts_Not_Embedded.json',jb(self.open_references))
  categories={
   'Executed scientific code':lambda p:p.endswith('.py') and '/code/' in p,
   'Actual environment records':lambda p:'environment' in p.lower() and p.endswith('.json'),
   'Memberships':lambda p:'membership' in p.lower() and p.endswith(('.json','.jsonl.gz','.csv')),
   'Source held-out predictions':lambda p:('heldout' in p.lower() or 'held_out' in p.lower()) and 'prediction' in p.lower(),
   'Candidate search evidence':lambda p:'candidate' in p.lower() or 'search_folds' in p.lower(),
   'Calibration and threshold evidence':lambda p:'threshold' in p.lower() and p.endswith(('.csv','.json')),
   'Actual fit state/calibration traces':lambda p:p.endswith(('data.json.gz','Unit_Metadata.json')),
   'Fitted checkpoints':lambda p:p.endswith(('.joblib','.pkl','.pickle')),
   'C5 conditional extension gate':lambda p:PurePosixPath(p).name=='Step5_Conditional_Extension_Gate.csv',
  }
  category_rows=[]
  for name,test in categories.items():
   matches=[p for p in self.dependencies if test(p)];category_rows.append({'Required_Category':name,'Recorded_File_Count':len(matches),'Exact_Paths_And_Hashes':'Final_Artifact_Inventory.csv','Status':'PASS' if matches else 'FAIL'})
  self.save(self.out/'Reproducibility_Dependency_Category_Coverage.csv',cb(category_rows));need(all(r['Status']=='PASS' for r in category_rows),'Missing required reproducibility dependency categories: '+','.join(r['Required_Category'] for r in category_rows if r['Status']!='PASS'))

 def notebook(self,path,historical_resolutions):
  need(self.control_state=='PASS','Evidence recovery must PASS first');p=Path(path);need(p.is_file(),'Save/export the current notebook WITH outputs at this exact path first: '+str(p));blob=p.read_bytes();nb=json.loads(blob);need(nb.get('nbformat')==4 and isinstance(nb.get('cells'),list),'Invalid ipynb');cells=nb['cells'];need(all(c.get('cell_type') in ['code','markdown','raw'] for c in cells),'Unknown notebook cell type');audit=[];executed=[];errors=[];tail=[];phase_matches={str(i):[] for i in range(6,14)};embedded=set();p13_text=[];hashes=self.cfg['Post_Snapshot_Cell_Source_SHA256'];source_full='';phase_links=[]
  for i,c in enumerate(cells):
   if c['cell_type']!='code':continue
   source=cellsource(c);cid=c.get('id',c.get('metadata',{}).get('id','INDEX_'+str(i)));h=hb(normal(source).encode());is_tail='# STEP5_FINALIZATION_POST_SNAPSHOT' in source
   if is_tail:need(h in hashes,'Post-snapshot cell source changed; no unverified exclusion: '+cid);tail.append({'Cell_ID':cid,'Index':i,'Source_SHA256':h,'Execution_Count':c.get('execution_count')});continue
   outputs=c.get('outputs',[]);need(isinstance(outputs,list),'Invalid notebook outputs '+cid);count=c.get('execution_count');need(count is None or isinstance(count,int) and not isinstance(count,bool) and count>=0,'Invalid notebook execution_count '+cid);colab_status=c.get('metadata',{}).get('executionInfo',{}).get('status');colab_success=colab_status=='ok' and bool(outputs) and not any(o.get('output_type')=='error' for o in outputs);executed_now=count is not None or colab_success
   evidence_basis='JUPYTER_EXECUTION_COUNT' if count is not None else 'COLAB_EXECUTION_INFO_OK_WITH_SAVED_OUTPUTS' if colab_success else 'NO_EXECUTION_METADATA'
   if executed_now:executed.append(cid)
   text=outputtext(c);source_full+=source+'\n';self.embedded_identities(source,embedded)
   row={'Cell_ID':cid,'Index':i,'Source_SHA256':h,'Execution_Count':c.get('execution_count'),'Colab_Execution_Status':colab_status,'Execution_Evidence_Basis':evidence_basis,'Output_SHA256':hb(jb(outputs)),'Output_Count':len(outputs),'Has_Error':any(o.get('output_type')=='error' for o in outputs),'Disposition':'EXECUTED_SAVED' if executed_now else 'NOT_EXECUTED_SAVED_SOURCE'};audit.append(row)
   if executed_now and outputs and not row['Has_Error']:
    matches=self.saved_phase_matches(source,text,colab_status)
    for phase,proofs in matches.items():
     phase_matches[phase].append(cid);phase_links.append({'Cell_ID':cid,'Phase':phase,'Execution_Evidence_Basis':evidence_basis,'Execution_Count_Unchanged':count,'Colab_Status':colab_status,'Verified_Recorded_Checks':proofs})
    if 'P13' in source or 'IEEE_CHECK' in source:p13_text.append(text)
   if row['Has_Error']:errors.append((cid,source,[o for o in outputs if o.get('output_type')=='error']))
  self.save(self.out/'Notebook_Phase_Output_Evidence_Linkage.json',jb({'Matches':phase_links,'Rule':'Saved execution metadata plus source runner calls and PASS outputs corroborated by exact previously verified reports/checks. No execution_count is changed; no clean uninterrupted execution is inferred.'}));
  self.save(self.out/'Notebook_Cell_Execution_Audit.csv',cb(audit));self.save(self.out/'Notebook_Post_Snapshot_Cell_Boundary.json',jb({'Excluded_Later_Verification_Cells':tail,'Reason':'These exact source cells perform notebook verification and packaging after this snapshot. Their immutable source is packaged now; actual execution outputs are external check JSONs/receipt. No requirement for the notebook to contain its own hash or archive results.','Snapshot_Bytes_Are_Immutable':True}))
  resolved=[];unresolved=[]
  for cid,source,outs in errors:
   explicit=historical_resolutions.get(cid)
   stage=re.findall(r"(?:stage\s*\(\s*['\"])([A-Z][A-Z0-9_]+)",source)
   match=next((key for key in stage if self.current_by.get(key,{}).get('Status')=='PASS'),None)
   if match:
    row=self.current_by[match];resolved.append({'Cell_ID':cid,'Reason':'Historical failed stage superseded by verified current PASS','Check_ID':match,'Evidence':{'Path':row['Evidence_File'],'SHA256':row['Evidence_SHA256']}});continue
   prior=next((key for key in stage if key in getattr(self,'prior_passes',{})),None)
   if prior:resolved.append({'Cell_ID':cid,'Reason':'Historical phase-stage failure superseded by exact reviewed PASS evidence','Check_ID':prior,'Evidence':self.prior_passes[prior]});continue
   if "'P13' in globals()" in source or '"P13" in globals()' in source:
    if all(o.get('ename')=='AssertionError' for o in outs):resolved.append({'Cell_ID':cid,'Reason':'Historical missing-runtime assertion superseded by this exact successful standalone recovery','Evidence':self.cfg['Recovery_Receipt']});continue
   if explicit:
    need(explicit.get('Reason') and explicit.get('Evidence') and explicit.get('Check_ID'),'Incomplete historical resolution for '+cid);pin=explicit['Evidence'];need((str(self.physical(pin['Path'])),pin['SHA256']) in {(p,r['SHA256']) for p,r in self.dependencies.items()},'Historical resolution source is not a verified governed dependency');raw=self.pinread(pin)
    if pin['Path'].endswith('.csv'):
     matched=[r for r in records(raw) if r.get('Check_ID')==explicit['Check_ID']];need(len(matched)==1 and matched[0]['Status']=='PASS','Historical resolution CSV lacks one exact observed PASS')
    else:obj=json.loads(raw);need(obj.get('Status')=='PASS' and obj.get('Check_ID')==explicit['Check_ID'],'Historical resolution evidence not an observed PASS')
    resolved.append({'Cell_ID':cid,**explicit});continue
   unresolved.append({'Cell_ID':cid,'Error_Types':[o.get('ename') for o in outs],'Error_Messages':[o.get('evalue') for o in outs],'Specific_Remedy':'Preserve historical notebook; supply an exact verified successor Check_ID/Evidence Path/SHA256/Reason in HISTORICAL_ERROR_RESOLUTIONS, or resolve the actual remaining failure without retraining completed work.'})
  diagnostic={'Saved_Executed_Code_Cells':len(executed),'Scientific_Phase_Code_And_Output_Coverage':phase_matches,'Historical_Errors_With_Verified_Successors':resolved,'Unresolved_Errors':unresolved,'Unexecuted_Code_Cells':sum(r['Disposition']=='NOT_EXECUTED_SAVED_SOURCE' for r in audit),'Clean_Uninterrupted_End_To_End_Execution_Claimed':False,'Execution_Regime':'Actual Step5 fits/checkpoint recovery plus independent repeats; preserved notebook log with explicit superseded failures','Notebook_Cell_Timing_Limitation':'Saved outputs alone cannot prove that every present cell source was executed unchanged or in one uninterrupted kernel. Scientific execution is bound by the original sealed modules/configurations, actual fit receipts and independent-repeat records, not by that inference.','Remedy_For_Missing_Phase_Cells':'Restore the actual executed cells/outputs from an existing notebook backup/export and save one Step5 notebook. A newly printed metric table or fabricated execution_count is not execution evidence. No training starts here.'}
  modules=[]
  for n in ['phase13_core.py','phase13_final.py','phase13_worker.py','phase7_common.py','phase7_engine.py','phase7_scope.py','phase7_runtime.py','phase7_metrics.py']:
   path=self.source_run/'code'/n;h=hb(self.read(path));modules.append({'Module':n,'Path':str(path),'SHA256':h,'Notebook_Linked':h in embedded or (n in source_full and h in source_full)})
  config_path=self.source_run/'Phase13_Specification.json';exact_config=self.read(config_path);modules.append({'Module':'Phase13_Specification.json','Path':str(config_path),'SHA256':hb(exact_config),'Canonical_JSON_SHA256':hb(jb(self.spec)),'Notebook_Linked':hb(jb(self.spec)) in embedded,'Link_Rule':'Canonical JSON equality with saved executed configuration; exact saved file bytes/hash remain separately preserved'})
  diagnostic['Phase13_Executed_Module_Identity_Links']=modules;diagnostic['Frozen_Notebook_Requirement']=930;diagnostic['Actual_Fit_Receipts']=len(self.scopes);diagnostic['Independent_Repeats_Verified']=list(self.repeat_receipts)
  self.save(self.out/'Notebook_Verification_Diagnostics.json',jb(diagnostic));self.save(self.out/'Notebook_Module_Configuration_Links.csv',cb(modules))
  need(executed,'Notebook has no saved executed cells');need(not unresolved,'Unresolved notebook errors: '+json.dumps([r['Cell_ID'] for r in unresolved])+'; see '+str(self.out/'Notebook_Verification_Diagnostics.json'))
  need(all(phase_matches.values()),'Missing actual saved code/output coverage for phases '+','.join(k for k,v in phase_matches.items() if not v)+'; see diagnostic remedy; no training automatically authorized')
  need(all(r['Notebook_Linked'] for r in modules),'Notebook lacks exact Phase13 module/configuration linkage; preserve/restore the actual setup cells including the executed code bundle')
  joined='\n'.join(p13_text);need(self.manuscript['Path'] in joined and self.manuscript['SHA256'] in joined and self.provenance['SHA256'] in joined,'Save the three successful manuscript-recovery cells WITH their actual outputs before verifying the notebook')
  need(any('# STEP5_FINALIZATION_POST_SNAPSHOT' in cellsource(c) for c in cells),'Append the finalization cells before saving; explicit post-snapshot boundary missing')
  self.notebook_pin=self.save(self.paper/'Step5_Transfer_Development_Executed_Snapshot.ipynb',blob);self.notebook_original={'Path':str(p),'SHA256':hb(blob)};self.add_role('Executed Step5 notebook',self.notebook_pin,'IMMUTABLE_EXACT_SNAPSHOT');return {'Snapshot':self.notebook_pin,'Original_Notebook':self.notebook_original,'Diagnostics':{'Path':str(self.out/'Notebook_Verification_Diagnostics.json'),'SHA256':hb(self.read(self.out/'Notebook_Verification_Diagnostics.json'))},'Scientific_Execution_Evidence':'98 actual completed fit receipts; 60 source-heldout scopes; 12 reuse evaluations; two independent repeats','Clean_Uninterrupted_Run_Claimed':False,'Historical_Errors_Explicitly_Resolved':len(resolved),'Unresolved_Errors':0,'Post_Snapshot_Boundary':str(self.out/'Notebook_Post_Snapshot_Cell_Boundary.json'),'No_New_Scientific_Execution':True}
 def saved_phase_matches(self,source,text,colab_status):
  if colab_status in ['error','aborted']:return {}
  try:tree=ast.parse(source)
  except SyntaxError:return {}
  receiver_phases=set();stage_ids=set()
  for node in ast.walk(tree):
   if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute) or not isinstance(node.func.value,ast.Name):continue
   matched=re.fullmatch(r'P(6|7|8|9|10|11|12|13)(?:_RUN)?',node.func.value.id)
   if not matched:continue
   receiver_phases.add(matched.group(1))
   if node.func.attr in ['stage','step'] and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):stage_ids.add(node.args[0].value)
  output_statuses=re.findall(r'\b(P(?:6|7|8|9|10|11|12|13)_[A-Z0-9_]+)[ ]+(PASS|FAIL|BLOCKED)\b',text)
  result={}
  for phase in receiver_phases:
   links=[]
   for key,status in output_statuses:
    if status!='PASS' or not key.startswith('P'+phase+'_'):continue
    if stage_ids and key not in stage_ids:continue
    pin=getattr(self,'prior_passes',{}).get(key)
    current=getattr(self,'current_by',{}).get(key)
    if not pin and current and current.get('Status')=='PASS' and current.get('Evidence_File') and current.get('Evidence_SHA256'):pin={'Path':current['Evidence_File'],'SHA256':current['Evidence_SHA256']}
    if not pin:continue
    link={'Check_ID':key,'Observed_Saved_Output_Status':'PASS','Verified_Evidence':pin}
    if link not in links:links.append(link)
   if links:result[phase]=links
  return result
 def embedded_identities(self,source,result):
  # Inspect literal bundle bytes without executing installer or model code.
  try:tree=ast.parse(source)
  except SyntaxError:return
  strings=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and len(n.value)>200 and re.fullmatch('[A-Za-z0-9+/=\r\n]+',n.value)]
  def inspect(blob,depth=0):
   if len(blob)>24*1024*1024 or depth>3:return
   result.add(hb(blob))
   if blob.lstrip().startswith((b'{',b'[')):
    try:result.add(hb(jb(json.loads(blob))))
    except (ValueError,UnicodeDecodeError):pass
   if blob.startswith(b'PK'):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
     for entry in z.infolist():
      if not entry.is_dir() and entry.file_size<12*1024*1024:inspect(z.read(entry),depth+1)
   elif blob.startswith(b'\x1f\x8b'):
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as g:unpacked=g.read(24*1024*1024+1)
    inspect(unpacked,depth+1)
  for s in strings:
   try:inspect(base64.b64decode(s,validate=False))
   except (ValueError,OSError,zipfile.BadZipFile):continue

 def report_rows(self,package_status=None):
  rows=[]
  for key in CHECKS:
   value=self.checks[key];observed=value.get('Observed',{});status=value['Status']
   if key=='P13_PACKAGES' and package_status:status=package_status;observed={'Reason':'Actual archive check is generated AFTER the immutable payload boundary; consult external final receipt and consolidated successor report. No archive PASS is asserted inside its own hashing scope.'}
   rows.append({'Check_ID':key,'Domain':'PHASE13_FINAL','Check':key,'Expected':'Observed mandatory evidence passes','Observed':json.dumps(observed,ensure_ascii=False),'Status':status,'Evidence_File':value.get('Evidence',{}).get('Path',''),'Comments':'Inherited observed check, not reexecuted' if key in CHECKS[:10] else 'Finalization-only observed evidence','Evidence_SHA256':value.get('Evidence',{}).get('SHA256',''),'Check_Scope':'REUSED_SAVED_CHECK' if key in CHECKS[:10] else 'FINAL_GATES_ONLY'})
  return rows
 def progress_rows(self,status,reportpin):
  out=deepcopy(self.progress);r=out[12];r.update(Status=status,Work_Actually_Performed='Verified saved independent-repeat and scientific evidence; notebook snapshot; final archive identity verification only. No scientific rerun.',Substantive_Model_Execution_Status='RPT_P01='+self.checks['P13_RPT_P01']['Status']+'; RPT_P03='+self.checks['P13_RPT_P03']['Status']+'; no new execution',Missing_Deliverables='' if status=='COMPLETE_PHASE13_AND_STEP5' else '; '.join(k+'='+self.checks[k]['Status'] for k in CHECKS if self.checks[k]['Status']!='PASS'),Next_Action='Step6 NOT RUN' if status=='COMPLETE_PHASE13_AND_STEP5' else 'Consult exact blockers in external finalization receipt; no scientific rerun',Phase13_Verification_Path=reportpin['Path'],Phase13_Verification_SHA256=reportpin['SHA256']);return out
 def prepare_payload(self):
  need(self.control_state=='PASS' and all(self.checks[k]['Status']=='PASS' for k in CHECKS[:-1]),'All non-packaging checks must PASS before payload preparation');need(not hasattr(self,'payload'),'Payload already prepared; create a new finalization transaction to change it')
  self.payload=self.out/'payload';self.physical(self.payload).mkdir(parents=True,exist_ok=False)
  report=self.save(self.payload/'records/Step5_Verification_Report.csv',cb(self.report_rows('PENDING_EXTERNAL_ARCHIVE_VERIFICATION')));self.payload_report=report
  self.save(self.payload/'records/Step5_Phase_Progress_Register_PreArchive.csv',cb(self.progress_rows('FINAL_ARCHIVE_VERIFICATION_PENDING',report)))
  if hasattr(self,'frozen_roles') and hasattr(self,'coverage'):
   coverage={r['Fit_ID']:r for r in self.coverage};observed=[]
   for fit,original in self.frozen_roles.items():
    entry=dict(original);proof=coverage[fit];entry.update(Historical_Frozen_Status=original.get('Status',''),Status=proof['Status'],Observed_Evidence_Path=proof['Execution_Evidence'],Observed_Evidence_SHA256=proof['Execution_SHA256'],Finalization_Mode='REUSED_VERIFIED_EXECUTION_NO_RETRAINING');observed.append(entry)
   pin=self.save(self.payload/'records/Step5_Experiment_Register_Final_Observed.csv',cb(observed));self.add_role('Step5_Experiment_Register_v1.csv',pin,'CURRENT_OBSERVED_SUCCESSOR_FROZEN_METHODS_UNCHANGED')
  oldchanges=records(self.pinread(self.spec['Pins']['CHANGE_REGISTER']));oldchanges.append({'Record_Type':'REPORTING_AND_PACKAGING_ONLY','Record_Date_UTC':datetime.now(timezone.utc).isoformat(),'Description':'Observed finalization of saved Step5 evidence. No scientific methods or researcher/supervisor approvals added. Earlier decisions/deviations preserved.','Evidence_Path':report['Path'],'Evidence_SHA256':report['SHA256'],'Scientific_Methods_Changed':False});changepin=self.save(self.payload/'records/Step5_Change_and_Deviation_Register_Final_Successor.csv',cb(oldchanges));self.add_role('Step5_Change_and_Deviation_Register_v1.csv',changepin,'CONTROLLED_REPORTING_SUCCESSOR_ORIGINAL_ROWS_PRESERVED')
  decision=self.spec['Pins']['REPORTING_DECISION'];self.save(self.payload/'records/Step5_Finalization_Change_Log.json',jb({'Event':'Verification/packaging of existing Step5 evidence; not a scientific or supervisor decision','At_UTC':datetime.now(timezone.utc).isoformat(),'Reporting_Decision':decision,'Preserves':LIMITATIONS,'Phase13_Packaging_Status':'External observed check after payload freeze','No_Training':True,'No_Step4_Execution_Amendment':True,'Completion_Receipt_Expected_Path':str(self.out/'Step5_Final_Completion_Receipt.json')}))
  original=self.checks['P13_REPORTS_REGISTERS']['Observed']['Completion_Report'];self.final_report=self.completion_successor(self.pinread(original));self.add_role('Step5_Transfer_Completion_Report.docx',self.final_report,'CONTROLLED_REPORT_STATUS_SUCCESSOR');self.add_role('Step5_Verification_Report.csv',report,'PAYLOAD_BOUNDARY_REPORT_FINAL_GATE_EXTERNAL')
  for pin in [self.manuscript,self.provenance,self.notebook_pin,self.spec['Pins']['FROZEN_PLAN'],self.spec['Pins']['REPORTING_DECISION']]:self.register(pin,'MANDATORY_RELEASE_ARTIFACT')
  # Add all finalization source/configuration, observed checks and diagnostic files already written, not directories or old archives.
  for path,h in list(self.new_files.items()):self.register({'Path':path,'SHA256':h},'THIS_FINALIZATION_PAYLOAD')
  need(all(any(r['Logical_Artifact']==role for r in self.roles) for role in ROLES),'Required artifact crosswalk is incomplete')
  self.role_pin=self.save(self.payload/'records/Final_Artifact_Logical_Role_Crosswalk.csv',cb(self.roles));self.register(self.role_pin,'FINAL_LOGICAL_ROLE_CROSSWALK')
  availability=[]
  for path,row in sorted(self.dependencies.items()):
   p=self.physical(path);need(p.is_file(),'Missing payload dependency '+path);availability.append({'Path':path,'SHA256':row['SHA256'],'Bytes':p.stat().st_size,'Recorded_Paths_JSON':json.dumps(row['Recorded_Paths']),'Roles_JSON':json.dumps(row['Roles']),'Archive_Scope':'COMPLETE_SUBMISSION_REPRODUCIBILITY_PAYLOAD'})
  # Inventory is finalized before the payload hash list. It intentionally does not list/hash itself.
  self.inventory_pin=self.save(self.payload/'records/Final_Artifact_Inventory.csv',cb(availability));self.register(self.inventory_pin,'PAYLOAD_INVENTORY_EXCLUDES_ITSELF')
  self.payload_list=[{'Path':p,'SHA256':r['SHA256'],'Bytes':self.physical(p).stat().st_size,'Member':'files/'+str(i).zfill(6)+'_'+PurePosixPath(p).name} for i,(p,r) in enumerate(sorted(self.dependencies.items()))]
  self.hashlist=self.save(self.out/'Payload_SHA256_List.json',jb({'Members':self.payload_list,'Own_File_Excluded_From_Hashing_Scope':True,'Payload_Boundary':'Report contents/registers/crosswalk/inventory finalized first; final package PASS and completion receipt external','Referenced_Archives_And_Historical_Notebooks_Not_Embedded':self.open_references}));self.payload_frozen=True
  self.archive_state='PAYLOAD_PREPARED';print('Payload finalized:',len(self.payload_list),'files;',sum(r['Bytes'] for r in self.payload_list),'bytes. Archives will be outside payload. No prior ZIPs are embedded.',flush=True);return {'Payload_Hash_List':self.hashlist,'Inventory':self.inventory_pin,'Logical_Role_Crosswalk':self.role_pin,'Full_Submission_Members':len(self.payload_list)}
 def completion_successor(self,blob):
  source=zipfile.ZipFile(io.BytesIO(blob));xml=source.read('word/document.xml')
  for _,(prefix,uri) in E.iterparse(io.BytesIO(xml),events=['start-ns']):
   if prefix and not re.fullmatch('ns[0-9]+',prefix):E.register_namespace(prefix,uri)
  root=E.fromstring(xml);body=root.find('w:body',NS)
  for p in body.findall('w:p',NS):
   text=para_text(p)
   if text.startswith('Status:') or any(text.startswith(k+':') for k in CHECKS):
    if text.startswith('Status:'):value='Status: scientific/document/notebook gates verified; final release is governed solely by the external observed completion receipt.'
    else:
     key=text.split(':',1)[0];value=key+': '+('external archive verification after immutable payload boundary' if key=='P13_PACKAGES' else self.checks[key]['Status'])
    for child in list(p):
     if child.tag!='{'+W+'}pPr':p.remove(child)
    E.SubElement(E.SubElement(p,'{'+W+'}r'),'{'+W+'}t').text=value
  paragraphs=['Finalization status successor — '+self.tag,'Frozen v5 and original methods are unchanged. Actual Step5 fits, checkpoint recovery, both independent repeats, Checked manuscript and executed notebook are verified from their exact saved evidence. This report does not infer clean uninterrupted execution from visible output.','Final completion is determined by '+str(self.out/'Step5_Final_Completion_Receipt.json')+'. Its external archive check and hashes are issued after the immutable payload; an archive cannot contain its own final hash.','Checked IEEE manuscript: '+self.manuscript['Path']+' SHA256 '+self.manuscript['SHA256'],'Executed notebook: '+self.notebook_pin['Path']+' SHA256 '+self.notebook_pin['SHA256'],'Preserved limitations: '+json.dumps(LIMITATIONS,ensure_ascii=False)]
  for i,text in enumerate(paragraphs):
   p=E.Element('{'+W+'}p');E.SubElement(E.SubElement(p,'{'+W+'}r'),'{'+W+'}t').text=text;body.insert(i,p)
  out=io.BytesIO()
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
   for entry in source.infolist():z.writestr(deepcopy(entry),E.tostring(root,encoding='utf-8',xml_declaration=True) if entry.filename=='word/document.xml' else source.read(entry.filename))
  return self.save(self.payload/'report/Step5_Transfer_Completion_Report.docx',out.getvalue())
 @contextmanager
 def heartbeat(self,label):
  stopped=threading.Event();self.activity=label
  def beat():
   while not stopped.wait(20):print(label,'|',getattr(self,'activity','working'),'|',datetime.now(timezone.utc).isoformat(),flush=True)
  thread=threading.Thread(target=beat,daemon=True);thread.start()
  try:yield
  finally:stopped.set();thread.join(timeout=1)
 def write_archive(self,label,selected,extra):
  path=self.out/'archives'/(self.tag+'_'+label+'.zip');self.physical(path).parent.mkdir(parents=True,exist_ok=True);members=[]
  with self.heartbeat(label):
   with zipfile.ZipFile(self.physical(path),'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
    for i,row in enumerate(selected,1):
     self.activity=str(i)+'/'+str(len(selected))+' '+row['Member'];need(not row['Path'].lower().endswith('.zip'),'Prior ZIP cannot enter payload');digest=hashlib.sha256();count=0
     with self.physical(row['Path']).open('rb') as source,z.open(row['Member'],'w',force_zip64=True) as dest:
      for chunk in iter(lambda:source.read(1024*1024),b''):digest.update(chunk);count+=len(chunk);dest.write(chunk)
     need(digest.hexdigest()==row['SHA256'] and count==row['Bytes'],'Payload changed or hash differs during archive writing: '+row['Path']);members.append(row)
    manifest=jb({'Package_Type':label,'Members':members,'Own_Final_Archive_Hash_External':True,**extra});z.writestr('Archive_Member_Manifest.json',manifest)
   with zipfile.ZipFile(self.physical(path)) as z:
    names=z.namelist();need(len(names)==len(set(names)) and set(names)=={r['Member'] for r in members}|{'Archive_Member_Manifest.json'},'Unexpected/duplicate ZIP members')
    for i,row in enumerate(members,1):
     name=row['Member'];need(not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts and '\\' not in name,'Unsafe archive member path');self.activity='readback '+str(i)+'/'+str(len(members))+' '+name;digest=hashlib.sha256()
     with z.open(name) as f:
      for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
     need(digest.hexdigest()==row['SHA256'],'Archive readback mismatch '+name)
   digest=hashlib.sha256()
   with self.physical(path).open('rb') as f:
    for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
  return {'Path':str(path),'SHA256':digest.hexdigest(),'Member_Count':len(members),'Manifest_SHA256':hb(manifest),'Bytes':self.physical(path).stat().st_size}
 def packages(self):
  need(getattr(self,'payload_frozen',False),'Prepare/freeze payload first');need(all(self.checks[k]['Status']=='PASS' for k in CHECKS[:-1]),'Non-packaging checks not all PASS');need(hb(self.read(self.hashlist['Path']))==self.hashlist['SHA256'],'Payload hash list changed')
  # Full archive includes every recorded consumed active dependency: employee inputs, predictions,
  # memberships, fitted checkpoints, code/configs, environments and original/independent execution receipts.
  full=self.write_archive('Complete_Submission',self.payload_list,{'Self_Contained_Recorded_Dependency_Payload':True,'May_Contain_Employee_Level_Records_And_Fitted_States':True,'No_Unrelated_Recursive_Discovery':True,'External_Completion_Records_After_Payload':True})
  # Compact is allowlisted; notebooks, raw evidence/checkpoint metadata and arbitrary JSON never enter it.
  aggregate_names=set(ROLES)-{'Step5_External_Predictions.csv','Step5_Verification_Report.csv','Step5_Transfer_Completion_Report.docx'}
  allowed={(r['Actual_Path'],r['SHA256']) for r in self.roles if r['Logical_Artifact'] in aggregate_names}
  allowed|={(self.manuscript['Path'],self.manuscript['SHA256']),(self.provenance['Path'],self.provenance['SHA256']),(self.final_report['Path'],self.final_report['SHA256']),(self.payload_report['Path'],self.payload_report['SHA256']),(self.role_pin['Path'],self.role_pin['SHA256']),(self.inventory_pin['Path'],self.inventory_pin['SHA256']),(self.spec['Pins']['FROZEN_PLAN']['Path'],self.spec['Pins']['FROZEN_PLAN']['SHA256']),(self.spec['Pins']['REPORTING_DECISION']['Path'],self.spec['Pins']['REPORTING_DECISION']['SHA256'])}
  review=[r for r in self.payload_list if (r['Path'],r['SHA256']) in allowed]
  need(review and not any(r['Path'].endswith(('.ipynb','.joblib','.pkl','.pickle','.npz','.npy','.gz')) for r in review),'Private/employee/fitted state artifact entered compact review')
  for row in review:
   if row['Path'].endswith('.csv'):
    table=records(self.read(row['Path'],row['SHA256']));headers=set(table[0]) if table else set();need(not headers&{'Row_ID','External_Row_ID','Source_Row_ID','EmployeeNumber','Employee_Name','EmployeeID'} and not any(re.search(r'(?:^|_)(?:row_ids?|employee_ids?)$',h,re.I) for h in headers),'Employee-level table entered compact review')
  reviewzip=self.write_archive('Compact_Review',review,{'Employee_Level_Records_And_Fitted_States_Embedded':False,'Notebook_Embedded':False,'Exact_Excluded_Locations_And_Hashes_In_Inventory':self.inventory_pin,'Complete_Submission_Separate':full,'No_New_Analysis':True})
  with self.heartbeat('Final payload-source identity check'):
   for i,row in enumerate(self.payload_list,1):
    self.activity=str(i)+'/'+str(len(self.payload_list))+' '+row['Member'];digest=hashlib.sha256()
    with self.physical(row['Path']).open('rb') as source:
     for chunk in iter(lambda:source.read(1024*1024),b''):digest.update(chunk)
    need(digest.hexdigest()==row['SHA256'],'Payload source changed after hash-list freeze; preserve failed archives and create a corrected versioned transaction after reconciling the exact file: '+row['Path'])
  self.archives={'Complete_Submission':full,'Compact_Review':reviewzip};self.archive_state='PASS';return {'Archives':self.archives,'All_Required_Logical_Roles':ROLES,'Payload_Hash_List':self.hashlist,'Full_Dependencies_Embedded':len(self.payload_list),'Compact_Review_Private_Records':False,'Every_Member_Stream_Hash_And_Archive_Readback':'PASS','Original_Numerical_Results_Changed':False,'Counts_Only_And_74_Intervals_Preserved':True}
 def finish(self):
  complete=self.control_state=='PASS' and all(self.checks[k]['Status']=='PASS' for k in CHECKS);finalreport=self.save(self.out/'release/Step5_Verification_Report.csv',cb(self.report_rows()));progress=None;crosswalk=None;inventory=None
  if hasattr(self,'progress'):
   progress=self.save(self.gov/'Step5_Phase_Progress_Register_Final_Gates.csv',cb(self.progress_rows('COMPLETE_PHASE13_AND_STEP5' if complete else 'INCOMPLETE_PHASE13_FINAL_VERIFICATION',finalreport)))
  if hasattr(self,'roles'):
   actual=[r for r in self.roles if r['Logical_Artifact']!='Step5_Verification_Report.csv'];actual.append({'Logical_Artifact':'Step5_Verification_Report.csv','Actual_Path':finalreport['Path'],'SHA256':finalreport['SHA256'],'Mode':'POST_PAYLOAD_OBSERVED_ARCHIVE_CHECK_SUCCESSOR','Scope_Note':'External to archives to avoid circular hashes'})
   crosswalk=self.save(self.out/'release/Final_Artifact_Logical_Role_Crosswalk.csv',cb(actual))
  known=[{'Path':p,'SHA256':h,'Scope':'FINALIZATION_OUTPUT_OR_POST_PAYLOAD_RECORD','Hash_Basis':'OBSERVED_WRITE_AND_READBACK'} for p,h in self.new_files.items()];known.extend({'Path':p,'SHA256':r['SHA256'],'Scope':'RECORDED_DEPENDENCY','Hash_Basis':'VERIFIED_ARCHIVE_AND_FINAL_SOURCE_HASH' if complete else 'RECORDED_EXPECTED_IDENTITY; consult failed/not-run checks, not a PASS'} for p,r in self.dependencies.items())
  for label,pin in getattr(self,'archives',{}).items():known.append({'Path':pin['Path'],'SHA256':pin['SHA256'],'Scope':'VERIFIED_ARCHIVE_'+label})
  inventory=self.save(self.out/'release/Final_Artifact_Inventory.csv',cb(known))
  blockers={k:v.get('Observed',{}).get('Failure_Reason',v['Status']) for k,v in self.checks.items() if v['Status']!='PASS'}
  if self.control_state!='PASS':blockers['EVIDENCE_RECOVERY']=getattr(self,'recovery_error','Not verified')
  receipt={'Phase13_Complete':complete,'Step5_Complete':complete,'Mandatory_Checks':self.checks,'Remaining_Blockers':blockers,'Limitations':LIMITATIONS,'Notebook':getattr(self,'notebook_pin',None),'Checked_Manuscript':getattr(self,'manuscript',None),'Checked_Provenance':getattr(self,'provenance',None),'Final_Completion_Report':getattr(self,'final_report',None),'Final_Verification_Report':finalreport,'Progress_Register':progress,'Final_Artifact_Crosswalk':crosswalk,'Final_Artifact_Inventory':inventory,'Archives':getattr(self,'archives',{}),'Payload_Hash_List':getattr(self,'hashlist',None),'Recovery_Receipt':self.cfg['Recovery_Receipt'],'Originals_Preserved':True,'No_Training_Calibration_Tuning_Threshold_Or_Bootstrap':True,'Step4_Amendment_Applied':False,'Clean_Uninterrupted_Notebook_Run_Claimed':False,'Step6_Executed':False,'Finalization_Order':'Immutable notebook snapshot, reports/registers/crosswalk/inventory, external hash list, archive writing/readback verification, external observed package check, external consolidated report/progress/inventory, this external receipt. No payload was modified after its hash list.','Post_Payload_Records':'This receipt, actual P13_PACKAGES check, final verification/progress/inventory successors. These are external to archives; they reference the immutable payload and archive hashes without self-hashing.'}
  pin=self.save(self.out/'Step5_Final_Completion_Receipt.json',jb(receipt));print('\nMANDATORY PHASE13 CHECKS',flush=True)
  for key in CHECKS:print(key,self.checks[key]['Status'],flush=True)
  print(json.dumps(receipt,indent=2,ensure_ascii=False),flush=True);print('EXTERNAL COMPLETION RECEIPT:',json.dumps(pin),flush=True);print('STOP. Step6 NOT RUN.',flush=True);return receipt,pin
