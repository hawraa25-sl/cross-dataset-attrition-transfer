"""S12 immutable notebook snapshot and self-excluding verified archives."""
from s12_evidence import *

def notebook(o,path,suffix):
 s=o.state();o.require('S12_REPORTS');need(Path(path).resolve().is_relative_to((o.root/'00_notebooks').resolve()),'Save/export the selected notebook under supplementary00_notebooks');p=Path(path);need(p.is_file(),'Missing exported notebook: '+str(p));b=p.read_bytes();nb=json.loads(b);need(nb.get('nbformat')==4,'Not an ipynb notebook');code=[c for c in nb['cells'] if c['cell_type']=='code'];need(code,'Notebook has no code');sources=[''.join(c.get('source',[])) for c in code];texts=[];errors=[]
 for i,c in enumerate(code):
  src=sources[i]
  try:ast.parse(src)
  except SyntaxError:
   lines=src.splitlines();magic=[l for l in lines if l.lstrip().startswith(('%','!'))];need(magic,'Notebook syntax error in Python cell '+str(i))
   if not any(l.lstrip().startswith('%%') for l in lines):ast.parse('\n'.join('pass' if l.lstrip().startswith(('%','!')) else l for l in lines))
  text=''
  for x in c.get('outputs',[]):
   if x.get('output_type')=='error':errors.append({'Code_Cell_Zero_Based':i,'Source_SHA256':hb(src.encode()),'Error_Name':x.get('ename'),'Error_Value_SHA256':hb(str(x.get('evalue','')).encode()),'Phase_Candidates':sorted(set(re.findall(r'(?i)\bS(1[012]|[1-9])(?:[_\-\s.]|$)',src))),'Status':'UNRESOLVED'})
   text+=''.join(x.get('text',[])) if isinstance(x.get('text',[]),list) else str(x.get('text',''))
   for k in ['text/plain','text/html']:text+=''.join(x.get('data',{}).get(k,[]))
  texts.append(text)
 suffix=sorted(suffix,key=lambda r:r['Order']);positions=[]
 for row in suffix:
  index=len(code)-len(suffix)+len(positions);need(index>=0 and hb(sources[index].encode())==row['Source_SHA256'],'Missing/edited exact finalization suffix cell '+row['Name']+' at the end of the notebook; preserve historical copies above it');positions.append(index)
 need(positions==list(range(len(code)-len(suffix),len(code))),'Finalization suffix must be the exact last code cells; preserve history before it');prefix_end=positions[0];need(any('S12_REPORTS PASS' in t for t in texts[:prefix_end]),'Save/export AFTER S12-7 reports passed, then run the notebook gate')
 # Actual code plus saved worker outputs, with exact contemporary run identities. Metrics-only regeneration cannot meet fitting-call coverage.
 cross=obj(s['Spec']['Authority_Crosswalk']);s6=obj(s['Base']['S6']);s5=obj(s6['Frozen_S5_Receipt']);roots={'S2':s['Spec']['Frozen_Plan_Composite']['Scientific_Decisions'],'S3':cross['S3'],'S4':cross['S4'],'S5':s5['Issued_Freeze'],'S6':s['Base']['S6'],'S7':s['Base']['S7'],'S8':s['S9']['S8_Completion'],'S9':s['S10']['Original_S9'],'S10':s['S11']['Authority_S10'],'S11':o.cfg['S11_Completion']};coverage=[];successful={}
 for phase,root in roots.items():
  pp=list(pins(root));tokens={Path(p['Path']).parent.name for _,p in pp};tokens|={part for _,p in pp for part in Path(p['Path']).parts if part.startswith(phase+'_')};candidates=[]
  for i,(src,t) in enumerate(zip(sources[:prefix_end],texts[:prefix_end])):
   if re.search(r'(?i)\b'+phase+r'(?:[_\-\s.]|$)',src) and t and any(x in t for x in tokens) and re.search(r'(?i)PASS|COMPLETE|VERIFIED|FREEZE',t):candidates.append(i)
  need(candidates,'Missing actual saved code/output linked to '+phase+'; restore the executed notebook/export, do not rerun training or paste regenerated metrics');successful[phase]=max(candidates);coverage.append({'Phase':phase,'Code_Cells':candidates,'Authoritative_Run_Identity_Tokens':sorted(tokens),'Bound_Code_Configuration_And_Receipts':root,'Status':'PASS','Interpretation':'Saved notebook wrapper code and actual worker outputs, linked to verified execution receipts; no uninterrupted-run claim'})
 calls={'S7':('s7_launch','fit'),'S8':('run_s8_batch',None),'S10':('run_s10_batch',None)}
 for phase,(name,arg) in calls.items():
  valid=[]
  for i,src in enumerate(sources[:prefix_end]):
   try:tree=ast.parse(src)
   except SyntaxError:continue
   if any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==name and (arg is None or n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value==arg) for n in ast.walk(tree)) and texts[i] and re.search(r'(?i)candidate|source.only|checkpoint|fitting|COMPLETE',texts[i]):valid.append(i)
  need(valid,'Missing saved substantive launcher execution output '+phase+'; status/metrics-only output is insufficient. Recover original executed cells/export; no model fitting is authorized.');coverage.append({'Phase':phase,'Observed_Fitting_Launcher_Cells':valid,'Status':'PASS','Historical_Scientific_Execution_Only':True})
 for e in errors:
  phases=['S'+x for x in e['Phase_Candidates']];later=[p for p in phases if p in successful and successful[p]>e['Code_Cell_Zero_Based']]
  if 'S12' in phases and any('S12_REPORTS PASS' in t for t in texts[e['Code_Cell_Zero_Based']+1:prefix_end]):later.append('S12')
  if later:e.update(Status='HISTORICAL_SUPERSEDED',Resolved_By_Later_Phases=later)
 ep=table(o.out/'S12_Notebook_Historical_Error_Audit.csv',errors);need(all(e['Status']=='HISTORICAL_SUPERSEDED' for e in errors),'Unresolved saved notebook errors: '+ep['Path']+'; supply exact successful recovery evidence/restore the correct executed snapshot, without deleting history')
 need(p.read_bytes()==b,'Notebook changed during snapshot capture; save/export a separate immutable file and retry');snap=put(o.root/'00_notebooks'/o.run/'Supplementary_Nonlinear_Transfer_Executed_Snapshot.ipynb',b);cp=table(o.out/'S12_Executed_Notebook_Coverage.csv',coverage);r=save(o.out/'S12_Notebook_Execution_Binding.json',{'Analysis_Label':LABEL,'Notebook':snap,'Selected_Export_Observed':pin(p),'Coverage':cp,'Historical_Errors':ep,'Post_Snapshot_Exact_Suffix':suffix,'Post_Snapshot_Execution_Evidence':'S12 worker Request/Invocation/Log/Exit/Response records and external verification/completion/delivery receipts','Clean_Uninterrupted_End_To_End_Claim':False,'Checkpoint_Resumption_Explicit':True,'Training_Rerun':False,'Frozen_Clause_Source':s['Spec']['Frozen_Plan_Composite']['Original_Plan_Unchanged']});return {'Notebook':snap,'Execution_Binding':r,'Current_Unresolved_Errors':0,'Historical_Errors':len(errors),'No_Uninterrupted_Run_Claim':True}

def verification_rows(o,packaging='NOT RUN'):
 rr=[]
 for cid in GATES:
  if cid in o.checks:r=obj(o.checks[cid]);rr.append({'Check_ID':cid,'Status':r['Status'],'Evidence_Path':o.checks[cid]['Path'],'Evidence_SHA256':o.checks[cid]['SHA256'],'Failure_Reason':r['Failure_Reason']})
  else:rr.append({'Check_ID':cid,'Status':'NOT RUN','Failure_Reason':'No observed check yet'})
 return rr

def package(o):
 s=o.state();o.require(*GATES[:-1]);dep=obj(pin(o.out/'S12_Dependency_Completion.json'));need(dep['Complete'],'Dependency closure unfinished');reports=obj(pin(o.out/'S12_Report_Outputs.json'));nb=obj(pin(o.out/'S12_Notebook_Execution_Binding.json'));existing=o.out/'S12_Current_Delivery.json'
 if existing.exists():
  d=obj(pin(existing));[read(d[k]) for k in ['Completion','Delivery','Review_ZIP','Reproducibility_Index_ZIP']];return d
 requirementrows=rows((o.out/'S12_Requirement_Evidence_Crosswalk.csv').read_bytes())
 for r in requirementrows:
  inactive=r['Registered_Check_ID'] in ['S10_TARGETS','S10_JOINT_CLOSURE'];r['Observed_Status']='NOT_ACTIVATED' if inactive else 'PENDING_POST_ARCHIVE' if r['Registered_Check_ID']=='S12_PACKAGES' else 'VERIFIED_BY_IDENTITY_MATCHED_EVIDENCE';r['Observed_S12_Evidence']={cid:o.checks[cid] for cid in r['S12_Observed_Gates'].split(',') if cid in o.checks}
 table(o.out/'S12_Observed_Requirement_Evidence_Crosswalk.csv',requirementrows)
 tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];release=o.out/'releases'/tag;payload=release/'payload';payload.mkdir(parents=True,exist_ok=False);sources={}
 def include(p,name):need(safe(name),'Unsafe payload path');b=read(p);put(payload/name,b);sources[name]={**p,'Member_Path':name,'Bytes':len(b)}
 for n,p in o.cfg['Code'].items():include(p,'code/'+n)
 for role,p in sorted(o.roles.items()):
  name=Path(p['Path']).name
  # Only aggregate results; private normalized predictions/bootstrap values and the executed notebook stay referenced outside both ZIPs.
  if name.endswith('.csv') and name not in ['S9_Comparison_Source_Bindings.csv']:
   header=next(csv.reader(io.StringIO(read(p).decode('utf-8-sig'))),[]);need(not {'Row_ID','External_Row_ID','Employee_ID','Probability','Observed_Target'}&set(header),'Employee-level file cannot enter compact review: '+name);include(p,'results/'+role.split(':')[0]+'/'+name)
 for k,p in reports.items():include(p,'reports/'+Path(p['Path']).name)
 for name in ['S12_Phase5_Relocation_Path_Crosswalk.csv','S12_Phase5_Relocation_Alias_Receipt.json','S12_Windows_Evidence_Path_Aliases.csv','S12_Windows_Evidence_Alias_Receipt.json','S12_Verification_Ledger_Import_Receipt.json','S12_Checkpoint_History_Classification.csv','S12_Checkpoint_History_Policy.json','S12_Finalization_Change_Log.csv','S12_Run_Start.json','S12_Actual_Workload_And_Recovery_Summary.csv','S12_Observed_Requirement_Evidence_Crosswalk.csv','S12_Reconciled_Actual_Fit_Journal_Bindings.csv','S12_Configuration.json','S12_Governing_Deliverables.json','S12_Requirement_Evidence_Crosswalk.csv','S12_Consolidated_Experiment_Matrix.csv','S12_Verified_Restricted_Dependency_Manifest.csv','S12_Execution_Identity_Isolation_Reload_Audit.csv','S12_Metric_Reconstruction.csv','S12_Trigger_Reconstruction.csv','S12_Uncertainty_Status_Summary.csv','S12_Document_Validation.json','S12_Notebook_Execution_Binding.json','S12_Executed_Notebook_Coverage.csv','S12_Notebook_Historical_Error_Audit.csv']:
  include(pin(o.out/name),'verification/'+name)
 for cid in GATES[:-1]:include(o.checks[cid],'verification/checks/'+cid+'.json')
 previous=rows(read(s['S11']['Outputs']['Progress_Successor']));need(sum(r['Phase']=='S12' for r in previous)==1,'No unique S12 progress row');pending=[{**r,**({'Status':'FINAL_VERIFICATION_COMPLETE_DELIVERY_PENDING','Evidence':'External final receipt determines completion','Next_Action':'Archive read-back only; Step6 NOT STARTED'} if r['Phase']=='S12' else {})} for r in previous];table(payload/'Supplementary_Nonlinear_Phase_Progress_Register_Prearchive.csv',pending);table(payload/'Supplementary_Nonlinear_Final_Verification_Report.csv',verification_rows(o));cross=[{'Logical_Role':k,'Path':p['Path'],'SHA256':p['SHA256'],'Delivery':'Verified aggregate bytes or exact dependency reference','Original_Records_Preserved':True} for k,p in sorted(o.roles.items())];cross+=[{'Logical_Role':'EXECUTED_NOTEBOOK','Path':nb['Notebook']['Path'],'SHA256':nb['Notebook']['SHA256'],'Delivery':'Restricted Drive dependency; snapshot may contain employee-level outputs, so excluded from review bytes'}];crosspin=table(payload/'Supplementary_Nonlinear_Final_Artifact_Role_Crosswalk.csv',cross);save(payload/'S12_Packaging_Arrangement.json',{'Analysis_Label':LABEL,'Frozen_Clause':s['Frozen_Plan_Clauses'][2],'Review':'Aggregate review only','Reproducibility':'Index archive with exact verified restricted Drive dependencies; NOT self-contained. No access permissions changed. Required dependencies are not omitted or bundled indiscriminately.','Notebook':nb['Notebook'],'Dependency_Manifest':dep['Manifest'],'Final_Post_Write_Records':'External final verification, progress, completion and delivery; not embedded in the prearchive snapshot'});inv=table(payload/'Supplementary_Nonlinear_Final_Artifact_Inventory.csv',[{'Role':p.relative_to(payload).as_posix(),**pin(p),'Stage':'FINAL_PAYLOAD_BEFORE_HASH_LIST'} for p in sorted(payload.rglob('*')) if p.is_file()]+[{'Role':'RESTRICTED_DEPENDENCIES',**dep['Manifest'],'Stage':'EXTERNAL_REFERENCE'},{'Role':'EXECUTED_NOTEBOOK',**nb['Notebook'],'Stage':'EXTERNAL_REFERENCE'}]);entries=[{'Member_Path':p.relative_to(payload).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.rglob('*')) if p.is_file()];hp=save(payload/'S12_Payload_SHA256.json',{'Analysis_Label':LABEL,'Members':entries,'Excludes':'This hash list, archives and post-write external records'});archivefolder=o.out/'archives';archivefolder.mkdir(exist_ok=True);ap={}
 # The review contains aggregates. The separate index adds exact public governance bytes;
 # protected records, employee predictions, memberships and fitted objects stay referenced.
 hashpins={}
 for label in ['Review','Reproducibility_Index']:
  members={e['Member_Path']:payload/e['Member_Path'] for e in entries}
  if label=='Reproducibility_Index':
   extra=release/'reproducibility_governance';gov={'Frozen_Analysis_Plan.docx':s['Spec']['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'Frozen_Implementation_Specification.json':s['Base']['Spec'],'Researcher_Decisions.json':s['Spec']['Frozen_Plan_Composite']['Scientific_Decisions'],'Stopping_RNG_Clarification.json':s['Spec']['Frozen_Plan_Composite']['Current_Implementation_Clarification']}
   gov.update({Path(p['Path']).name:p for p in s['Spec']['Register_Successors'].values()})
   for name,p in gov.items():
    name='governance/'+name;path=extra/name;put(path,read(p));members[name]=path
   rp=extra/'S12_Reproducibility_Access_Index.json';save(rp,{'Analysis_Label':LABEL,'Governance':gov,'Required_Restricted_Dependencies':dep['Manifest'],'Notebook':nb['Notebook'],'Self_Contained':False,'Access':'Owner-managed original Drive locations; no access permissions changed','Original_Training_Code_Configuration_Environment_And_Membership_Identities':'Exact per-file paths/hashes in the verified dependency manifest; no training or package expansion'});members[rp.name]=rp
  memberrows=[{'Member_Path':name,'SHA256':pin(path)['SHA256'],'Bytes':path.stat().st_size} for name,path in sorted(members.items())];hp_label=save(release/('hashlists_'+label)/'S12_Payload_SHA256.json',{'Analysis_Label':LABEL,'Members':memberrows,'Excludes':'This hash list, archives and post-write external records'});hashpins[label]=hp_label;members['S12_Payload_SHA256.json']=Path(hp_label['Path']);archive=archivefolder/('S12_'+tag+'_'+label+'.zip')
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
   for name,path in sorted(members.items()):z.write(path,name)
  with zipfile.ZipFile(archive) as z:
   names=z.namelist();need(len(names)==len(set(names)) and all(safe(n) for n in names) and set(names)==set(members) and z.testzip() is None,'Archive coverage/CRC failed')
   for e in memberrows:need(hb(z.read(e['Member_Path']))==e['SHA256'] and len(z.read(e['Member_Path']))==e['Bytes'],'Archive member hash failed')
   need(hb(z.read('S12_Payload_SHA256.json'))==hp_label['SHA256'],'Archived hash list differs')
  ap[label]=pin(archive);print('S12 archive verified:',label,json.dumps(ap[label]),flush=True)
 pack=o.mark('S12_PACKAGES','PASS',{'Archives':ap,'Archive_Readback':'PASS','Required_Roles':len(cross),'Restricted_Dependencies':dep['Manifest'],'Self_Contained':False,'No_Nested_Historical_ZIPs':True});vf=table(release/'external'/'Supplementary_Nonlinear_Final_Verification_Report.csv',verification_rows(o));complete=all(r['Status']=='PASS' for r in verification_rows(o));need(complete,'A mandatory final gate is not PASS');progress=table(o.root/'01_governance'/o.run/tag/'Supplementary_Nonlinear_Phase_Progress_Register_S12.csv',[{**r,**({'Status':'COMPLETE','Evidence':json.dumps({'Verification':vf,'Archives':ap}),'Next_Action':'STOP; Step6 not started'} if r['Phase']=='S12' else {})} for r in previous]);finalcross=table(release/'external'/'Supplementary_Nonlinear_Final_Requirement_Evidence_Crosswalk.csv',[{**r,'Observed_Status':'VERIFIED_BY_IDENTITY_MATCHED_EVIDENCE' if r['Registered_Check_ID']=='S12_PACKAGES' else r['Observed_Status'],'Final_Packaging_Evidence':pack} for r in requirementrows]);finalinv=table(release/'external'/'Supplementary_Nonlinear_Final_Artifact_Inventory.csv',rows(read(inv))+[{'Role':'FINAL_EXTERNAL_VERIFICATION',**vf,'Stage':'POST_ARCHIVE'},{'Role':'FINAL_EXTERNAL_PROGRESS',**progress,'Stage':'POST_ARCHIVE'}]+[{'Role':k,**p,'Stage':'POST_ARCHIVE'} for k,p in ap.items()]);outputs={**reports,'Notebook':nb['Notebook'],'Comparison_Table':o.roles['S9:Supplementary_Model_Family_Comparison.csv'],'Final_Verification_Report':vf,'Final_Inventory':finalinv,'Payload_Inventory':inv,'Artifact_Crosswalk':crosspin,'Final_Requirement_Crosswalk':finalcross,'Payload_Hash_List':hashpins['Review'],'Reproducibility_Hash_List':hashpins['Reproducibility_Index'],'Progress_Successor':progress,'Restricted_Dependencies':dep['Manifest'],'Review_ZIP':ap['Review'],'Reproducibility_Index_ZIP':ap['Reproducibility_Index']};receipt=save(release/'external'/'Supplementary_Nonlinear_Final_Completion_Receipt.json',{'Analysis_Label':LABEL,'Run_ID':o.run,'S12_Complete':complete,'Supplementary_Nonlinear_Analysis_Complete':complete,'Mandatory_Checks':verification_rows(o),'Blockers':[],'Coverage':{'Base_Outer':120,'Base_Full':8,'Inherited_Prototypes':2,'Conditional_Full':16,'Inactive_Target_Joint':48,'Fairness_Nonlinear':4,'Fairness_LR':2},'Uncertainty':rows((o.out/'S12_Uncertainty_Status_Summary.csv').read_bytes()),'Outputs':outputs,'Finalization_Execution_Request':getattr(o,'request_pin',None),'Primary_LR_Completion_Modified':False,'Original_Checked_IEEE_Manuscript_Modified':False,'New_Model_Fits':0,'Bootstrap_Calculations_Repeated':False,'Document_Validation':obj(pin(o.out/'S12_Document_Validation.json')),'Limitations':__import__('s12_reports').LIMITS,'Historical_Limitations_As_Issued':{k:s[k].get('Limitations',[]) for k in ['S9','S10','S11']},'Authority':o.cfg['S11_Completion'],'Step6_Explainability':'NOT STARTED'});delivery=save(release/'external'/'S12_External_Delivery_Receipt.json',{'Analysis_Label':LABEL,'S12_Complete':complete,'Supplementary_Nonlinear_Analysis_Complete':complete,'Archive_Readback':'PASS','Completion':receipt,'Archives':ap,'Self_Contained':False,'Required_Dependencies':dep['Manifest'],'Post_Snapshot_Execution':'Exact S12 worker launch records and external final records; no self-referential notebook hash','New_Model_Fits':0,'Step6':'NOT STARTED'});d=save(o.out/'delivery_records'/('Delivery_'+tag+'.json'),{'Completion':receipt,'Delivery':delivery,**{k:outputs[k] for k in ['Review_ZIP','Reproducibility_Index_ZIP']}});t=o.out/('.delivery_'+uuid.uuid4().hex);t.write_bytes(read(d));os.replace(t,existing);return obj(d)

def status(o):
 rr=verification_rows(o);print('MANDATORY OBSERVED S12 CHECKS')
 for r in rr:print(r['Check_ID'],r['Status'],r['Failure_Reason'])
 p=o.out/'S12_Current_Delivery.json';blockers=[r for r in rr if r['Status']!='PASS']
 if p.exists():
  d=obj(pin(p));c=obj(d['Completion']);[read(d[k]) for k in ['Delivery','Review_ZIP','Reproducibility_Index_ZIP']];[read(p) for p in c['Outputs'].values()];print(json.dumps(c,indent=2));print('EXTERNAL RECEIPTS',json.dumps(d,indent=2));return c
 result={'S12_Complete':False,'Supplementary_Nonlinear_Analysis_Complete':False,'Blockers':blockers,'New_Model_Fits':0,'Step6':'NOT STARTED'};report=table(o.out/'status_snapshots'/('Verification_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.csv'),rr);print(json.dumps({**result,'Observed_Verification_Report':report,'Existing_Report_Outputs':obj(pin(o.out/'S12_Report_Outputs.json')) if (o.out/'S12_Report_Outputs.json').exists() else {},'Expected_Notebook_Export':o.cfg['Notebook_Path']},indent=2));return result
