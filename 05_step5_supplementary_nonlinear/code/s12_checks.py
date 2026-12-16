"""Resumable byte-integrity closure and reconstruction. No training or resampling."""
from s12_evidence import *
from s12_checkpoint_history import historical_reference,current_records
from s12_path_aliases import resolve_windows,imported_observations
from s12_relocation_aliases import resolve_relocation,historical_activation_leaf

def graph(o,maximum=None):
 s=o.state();known={};done={};metadata=[]
 def add(role,p,parent=''):
  if historical_reference(o,role,p,parent):return None
  p=resolve_windows(o,resolve_relocation(o,p))
  if not p['Path'].startswith('/content/drive/MyDrive/'):
   aa=[a for a in o.cfg.get('Runtime_Module_Aliases',[]) if a['Original_Module']['Path']==p['Path'] and a['Original_Module']['SHA256']==p['SHA256']]
   need(len(aa)==1,'Non-Drive required path has no exact byte-verified recorded alias: '+p['Path']);a=aa[0];q=a['Drive_Copy']
   need(a['Source_Environment_Check']['SHA256']=='d965b3ef87b8fd20fcd9268552f1c8028f3e786a5709fd7d1bfcc12062b362bb' and q['SHA256']==p['SHA256'] and Path(q['Path']).is_relative_to(o.out/'runtime_modules'),'Unapproved runtime dependency alias identity')
   read(q);p=q
  key=p['Path'];v={'Path':key,'SHA256':p['SHA256'],'Role':role,'Referenced_By':parent}
  need(key not in known or known[key]['SHA256']==v['SHA256'],'Conflicting expected hashes for '+key)
  if key not in known:known[key]=v;return v
 for role,root in sorted({**s['Roots'],**({'S12_RUNTIME_ALIAS_RECEIPT':o.cfg['Runtime_Module_Alias_Receipt']} if o.cfg.get('Runtime_Module_Alias_Receipt') else {}),**({'S12_CHECKPOINT_HISTORY_POLICY':o.cfg['Checkpoint_History_Policy'],'S12_CHECKPOINT_HISTORY_CROSSWALK':o.cfg['Checkpoint_History_Crosswalk']} if o.cfg.get('Checkpoint_History_Policy') else {}),**({'S12_WINDOWS_ALIAS_RECEIPT':o.cfg['Evidence_Path_Alias_Receipt'],'S12_WINDOWS_ALIAS_CROSSWALK':o.cfg['Evidence_Path_Alias_Crosswalk'],'S12_LEDGER_IMPORT_RECEIPT':o.cfg['Prior_Verification_Ledger_Receipt']} if o.cfg.get('Evidence_Path_Alias_Receipt') else {}),**({'S12_PHASE5_RELOCATION_RECEIPT':o.cfg['Phase5_Relocation_Alias_Receipt'],'S12_PHASE5_RELOCATION_CROSSWALK':o.cfg['Phase5_Relocation_Crosswalk']} if o.cfg.get('Phase5_Relocation_Alias_Receipt') else {})}.items()):
  for r,p in pins(root,role):add(r,p)
 ledger=o.out/'integrity_ledger';ledger.mkdir(exist_ok=True);seq=0
 while (ledger/('%06d.json.gz'%seq)).exists():
  c=json.loads(gzip.decompress((ledger/('%06d.json.gz'%seq)).read_bytes()));need(c['Configuration_SHA256']==o.identity,'Integrity-ledger identity changed')
  for r in c['Discovered']:add(r['Role'],r,r['Referenced_By'])
  for r in c['Verified']:done[r['Path']]=r
  seq+=1
 cache,seq=imported_observations(o,add,known,seq,ledger)
 queue=deque(k for k in known if k not in done);processed=[];discovered=[];new=0;failure=None;rechecked=0
 while queue and (maximum is None or new<maximum):
  key=queue.popleft();p=known[key]
  try:
   q=pin(p['Path']);need(q['SHA256']==p['SHA256'],'SHA256 mismatch '+key);b=None;prior=cache.get(key)
   if prior is not None:
    need(prior['SHA256']==q['SHA256'] and int(prior['Bytes'])==q['Bytes'],'Preserved observation/current bytes differ '+key);rechecked+=1
   elif Path(key).suffix.lower()=='.json' and not historical_activation_leaf(o,p) and not ('/Step5_Project/' in key and 'Completion_Receipt' in Path(key).name):
    b=Path(key).read_bytes();v=json.loads(b)
    # Current scientific bindings only. Historical Authority nesting and deliberately corrupt synthetic fixtures are contextual, not release dependencies.
    candidates=list(pins(v,p['Role']))
    if Path(key).name=='COMMIT.json' and isinstance(v.get('Members'),dict):
     need(v.get('Status') in [None,'COMMITTED','COMPLETE','PASS'],'Checkpoint commit not successful '+key)
     for name,m in v['Members'].items():need(safe(name),'Unsafe checkpoint member');candidates.append(('CHECKPOINT_PAYLOAD',{'Path':str(Path(key).parent/name),'SHA256':m['SHA256']}))
    for role,child in candidates:
     if child['Path']==key:continue
     if '/synthetic_checkpoints/' in child['Path'] or '/corrupt/' in child['Path']:continue
     r=add(role,child,key)
     if r is not None:discovered.append(r);queue.append(r['Path'])
   elif prior is None and Path(key).name in ['S9_Comparison_Source_Bindings.csv','Candidate_Fold_Results.csv']:
    for r in rows(Path(key).read_bytes()):
     child=json.loads(r['Checkpoint']) if Path(key).name=='Candidate_Fold_Results.csv' else {'Path':r['Path'],'SHA256':r['SHA256']};a=add('S9_BOUND_'+r.get('Role',''),child,key)
     if a is not None:discovered.append(a);queue.append(a['Path'])
   r={**p,'Bytes':q['Bytes'],'Verified_At_UTC':datetime.now(timezone.utc).isoformat(),**({'Original_Verified_At_UTC':prior['Verified_At_UTC'],'Original_Observation_Chunk':prior['Original_Observation_Chunk'],'Reuse_Condition':'FRESH_EXACT_SHA256_AND_SIZE_MATCH; previously discovered edges replayed'} if prior is not None else {})};done[key]=r;processed.append(r);new+=1
   if new%25==0:print('S12 verified dependency files',len(done),'pending',len(queue),'| no model deserialization',flush=True)
  except Exception as e:failure={'Path':key,'Expected_SHA256':p['SHA256'],'Reason':str(e)};break
  if len(processed)>=250:
   savechunk={'Configuration_SHA256':o.identity,'Verified':processed,'Discovered':discovered};put(ledger/('%06d.json.gz'%seq),gzip.compress(jb(savechunk),mtime=0));seq+=1;processed=[];discovered=[]
 if processed or discovered:put(ledger/('%06d.json.gz'%seq),gzip.compress(jb({'Configuration_SHA256':o.identity,'Verified':processed,'Discovered':discovered}),mtime=0))
 result={'Analysis_Label':LABEL,'Complete':not failure and len(done)==len(known),'Verified_Files':len(done),'Required_Files_Discovered':len(known),'Remaining':len(known)-len(done),'Blocker':failure,'No_Fitting_Or_Deserialization':True,'Prior_Observed_Files_Available':len(cache),'Prior_Observations_Rechecked_This_Launch':rechecked}
 save(o.out/'integrity_status'/('Status_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),result)
 if failure:o.mark('S12_DEPENDENCIES','FAIL',result,failure['Reason']);raise ValueError(json.dumps(failure))
 if result['Complete']:
  dep=table(o.out/'S12_Verified_Restricted_Dependency_Manifest.csv',[{k:v for k,v in r.items() if k!='Verified_At_UTC'} for r in sorted(done.values(),key=lambda r:r['Path'])]);result['Manifest']=dep;save(o.out/'S12_Dependency_Completion.json',result);o.mark('S12_DEPENDENCIES','PASS',result)
 return result

def persistence(o):
 s=o.state();o.require('S12_DEPENDENCIES');audits=[];recoveries=[];workload=[]
 for u in rows(read(s['Matrix'])):
  if u['Status']=='NOT_ACTIVATED':continue
  p=json.loads(u['Evidence']);d=obj(p)
  if d.get('Origin')=='INHERITED_S7_VERIFIED':d=obj(d['Source_Receipt'])
  fp=d.get('Fitting_Receipt');need(fp,'Missing fitting receipt '+u['Unit_ID']);fit=obj(fp);need(fit.get('External_Outcomes_Read',False) is False,'External outcomes used during fitting');lp=fit.get('Prediction_Lock');need(lp and obj(lp)['External_Outcomes_Read'] is False,'Missing outcome-free prediction lock');auditpin=fit.get('Actual_Fit_Evidence') or fit.get('Audit');need(auditpin,'Missing actual fit audit');a=obj(auditpin)
  journalfolder=Path(fp['Path']).parent/'journals';journalfiles=sorted(journalfolder.glob('*.jsonl'));need(journalfiles,'Missing actual fitting journals for '+u['Unit_ID']);jr=[];journalpins=[]
  for jf in journalfiles:
   journalpins.append(pin(jf))
   for line in jf.read_bytes().splitlines():
    try:jr.append(json.loads(line))
    except (json.JSONDecodeError,UnicodeDecodeError):jr.append({'Event':'INTERRUPTED_JOURNAL_LINE'})
  counts={}
  for mode in ['SYNTHETIC','SUBSTANTIVE']:
   rr=[r for r in jr if r.get('Mode')==mode];c={role:{ev:sum(r.get('Role')==role and r['Event']==ev for r in rr) for ev in ['START','SUCCESS','FAIL','REUSE']} for role in ['PREPROCESS','NATIVE_MODEL','CALIBRATED_CONTEXT','CANDIDATE_FOLD']};c['Native_By_Phase']={phase:{ev:sum(r.get('Role')=='NATIVE_MODEL' and r.get('Phase')==phase and r['Event']==ev for r in rr) for ev in ['START','SUCCESS','FAIL','REUSE']} for phase in ['CANDIDATE_MODEL','PILOT_MODEL','FIXED_REFIT_MODEL']};c['Interrupted_Journal_Lines']=sum(r['Event']=='INTERRUPTED_JOURNAL_LINE' for r in jr);counts[mode]=c
  need(counts==a.get('Actual_Counts',a.get('Counts')),'Actual fit journal/count reconstruction differs '+u['Unit_ID']);workload.append({'Unit_ID':u['Unit_ID'],'Phase':u['Phase'],'Current_Bound_Journal_Counts':counts,'Native_Start':counts['SUBSTANTIVE']['NATIVE_MODEL']['START'],'Native_Success':counts['SUBSTANTIVE']['NATIVE_MODEL']['SUCCESS'],'Native_Reuse':counts['SUBSTANTIVE']['NATIVE_MODEL']['REUSE'],'Native_Fail':counts['SUBSTANTIVE']['NATIVE_MODEL']['FAIL'],'Scope':'Current bound unit journals. Inherited predecessor training remains in source derivation provenance; not double-counted as new fitting.','Actual_Audit':auditpin});recoveries.extend({'Unit_ID':u['Unit_ID'],'Authority_Actual_Audit':auditpin,'Derivation':'Exact journal events reproduce bound Actual_Counts/Counts, including failures and reuses',**p} for p in journalpins)
  for event,field in [('NATIVE_EVIDENCE','Native'),('PREPROCESS_EVIDENCE','Preprocessing')]:
   observed={r['Evidence']['Checkpoint']['Path']:r['Evidence'] for r in jr if r['Event']==event};bound={r['Checkpoint']['Path']:r for r in a.get(field,[])};need(observed and set(observed)==set(bound),'Journal checkpoint-role coverage differs '+u['Unit_ID']);need(all(hb(jb(observed[k]))==hb(jb(bound[k])) for k in bound),'Journal event body differs from bound actual execution audit')
  if a.get('Fit_Events'):
   events={r['Evidence']['Event_ID']:r['Evidence'] for r in jr if r['Event']=='FROZEN_FIT_EVENT'};need(all(e['Event_ID'] in events and hb(jb(events[e['Event_ID']]))==hb(jb(e)) for e in a['Fit_Events']),'Journal fitting events differ from bound original execution evidence')
  # Per-event memberships/stop identities are verified by their original technical checks and rehashed evidence, never inferred from a comment.
  if u['Phase']=='S8':
   checks=d['Checks'];need(all(c['Status']=='PASS' for c in checks),'Technical fitting/reload check failed');ids={c['Check_ID'] for c in checks};need(any('RELOAD' in i or 'PERSIST' in i for i in ids) and any('ISOLATION' in i for i in ids),'Actual reload/isolation evidence missing')
   for c in checks:
    ep={'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']};need(obj(ep)['Status']=='PASS','Saved technical evidence failed')
  else:need(a['Status']=='PASS' and a['Native_Roles']==40 and a['No_Search'] and a['External_Isolation']=='PASS','Conditional actual isolation failed')
  contexts={}
  for c in a.get('Context_Models',a.get('Contexts',[])):
   if c.get('Context_Details'):
    detail=obj(c['Context_Details']);parent=detail['Source_IDs'];forbidden=detail['Forbidden_IDs']
   else:
    detail=obj(c.get('Commit',c.get('Checkpoint')))['Identity']['Details'];parent=detail['Parent_IDs'];forbidden=detail['Forbidden_IDs']
   need(not set(parent)&set(forbidden),'Context parent includes forbidden employees');contexts[c['Layer']]={'Parent':set(parent),'Forbidden':set(forbidden)}
  need(set(contexts)=={'FINAL','THRESHOLD_0','THRESHOLD_1','THRESHOLD_2','THRESHOLD_3'},'Missing actual threshold/calibration context evidence');root=contexts['FINAL']['Parent'];held=[root-contexts['THRESHOLD_'+str(k)]['Parent'] for k in range(4)];need(Counter(i for h in held for i in h)==Counter(root),'Actual threshold-heldout partition coverage differs')
  for e in a.get('Fit_Events',[]):
   branch=e['Task']['Branch'];context=contexts.get(branch,contexts['FINAL']);need(set(e['Training_IDs'])<=root and not set(e['Training_IDs'])&context['Forbidden'] and not set(e.get('Stopping_Validation_IDs',[]))&context['Forbidden'],'Actual fitting/stopping employee isolation failed')
  for n in current_records(o,a,auditpin,'Native'):
   detail=obj(n['Checkpoint'])['Identity']['Details'];context=contexts.get(n['Task']['Branch'],contexts['FINAL']);need(set(detail['Training_IDs'])<=root and not set(detail['Training_IDs'])&context['Forbidden'] and not set(detail.get('Stopping_IDs',[]))&context['Forbidden'],'Actual native checkpoint training/stopping isolation differs')
  # Native/preprocessing records bind actual checkpoints and role-specific seeds; no fitted objects are loaded.
  for role in ['Native','Preprocessing']:
   for r in a.get(role,[]):
    need(r.get('Forbidden_Overlap_N')==0,'Recorded forbidden fitting overlap')
    if role=='Native':need(r['Seed']==r['Expected_Seed'],'Actual model seed mismatch')
  audits.append({'Unit_ID':u['Unit_ID'],'Status':'PASS','Evidence':p,'Fitting_Receipt':fp,'Actual_Fit_Audit':auditpin,'Prediction_Lock':lp,'Prior_Reload_Checks_Reused':True,'State_Identity_Closure':'S12_DEPENDENCIES byte verified','No_Deserialization':True})
 need(len(audits)==144,'Expected144 distinct completed procedures, including120 outer +8basefull +16conditional');p=table(o.out/'S12_Execution_Identity_Isolation_Reload_Audit.csv',audits);table(o.out/'S12_Reconciled_Actual_Fit_Journal_Bindings.csv',recoveries);table(o.out/'S12_Actual_Workload_And_Recovery_Summary.csv',workload);return {'Audit':p,'Completed_Procedures':144,'No_Independent_Training_Repeat':True,'Previous_Warnings_And_Recovery_Records_Preserved':True,'Original_Training_Environment_Retained_In_Bindings':True}

def reconstruct(o):
 import numpy as np
 s=o.state();o.require('S12_DEPENDENCIES');spec=s['Spec'];env=obj(spec['S5_Environment']);need(np.__version__==env['Imported_Versions']['numpy'],'Use registered NumPy for reconstruction; do not change tolerances');source=o.roles['S9:S9_Comparison_State_Binding.json'];statepin=obj(source)['State'];state=json.loads(gzip.decompress(read(statepin)));ds=state['Datasets'];metricpin=o.roles['S9:S9_Per_Unit_Metrics.csv'];mm=rows(read(metricpin));by={(r['Dataset_Key'],r['Metric']):r for r in mm};need(len(ds)==744,'S9 saved dataset coverage differs');cfg11=json.loads(read(s['S11']['Mandatory_Checks'][0].get('Evidence') or {'Path':s['S11']['Mandatory_Checks'][0]['Evidence_Path'],'SHA256':s['S11']['Mandatory_Checks'][0]['Evidence_SHA256']}))['Configuration'];s11cfg=obj(cfg11);mp=s11cfg['Metric_Implementation'];module=loadmodule(put(o.out/'pure_dependencies'/'registered_metrics.py',read(mp))['Path'],'s12_registered_metrics');proof=[]
 def compare(value,expected,label):
  if expected in ['',None]:need(value is None,'Expected undefined '+label);return
  need(value is not None and math.isclose(float(value),float(expected),abs_tol=1e-10,rel_tol=1e-10),'Metric reconstruction differs '+label)
 for key,d in ds.items():
  need(len(d['IDs'])==len(set(d['IDs']))==len(d['Y'])==len(d['P']),'Dataset alignment differs '+key);m=module.metrics(d['Y'],d['P'],d['Cutoff'] if d['Stream']=='CALIBRATED' else None,lambda y,p:{'Intercept':None,'Slope':None,'Reason':'Final diagnostic fits not repeated; identity-matched saved reconstruction evidence reused'});m['AP_skill']=m['AP']-m['Prevalence']
  if d['Stream']=='CALIBRATED':need(float(by[(key,'AP')]['Transferred_Threshold'])==d['Cutoff'],'Recorded source cutoff differs '+key)
  for metric in ['AP','ROC_AUC','Brier','Log_Loss','AP_skill']+(['MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate','TP','TN','FP','FN'] if d['Stream']=='CALIBRATED' else []):
   r=by[(key,metric)];compare(m[metric],r['Estimate'],key+'/'+metric);proof.append({'Dataset':key,'Metric':metric,'Reconstructed':m[metric],'Saved':r['Estimate'],'ATOL':1e-10,'RTOL':1e-10,'Status':'PASS'})
 # Saved successful calibration-diagnostic reconstructions remain valid only with exact prediction, module/configuration and table identities.
 old=rows(read(o.roles['S9:S9_Metric_Reconstruction.csv']));need(old and all(r['Status']=='PASS' for r in old) and any(r['Metric']=='Calibration_Slope' for r in old),'Missing completed calibration diagnostic reconstruction')
 for r in rows(read(o.roles['S9:Supplementary_Model_Family_Comparison.csv'])):
  if r['Nonlinear_Estimate']!='' and r['LR_Estimate']!='':compare(float(r['Nonlinear_Estimate'])-float(r['LR_Estimate']),r['Delta_Family_Metric'],'Matched family difference')
 for name in ['S9_Transfer_Degradation.csv','S9_Strict_Expanded_Contrasts.csv']:
  for r in rows(read(o.roles['S9:'+name])):
   if r['Metric'].startswith('Calibration_'):continue
   def mean(field):
    keys=json.loads(r[field]);v=[by[(k,r['Metric'])]['Estimate'] for k in keys];return None if any(x=='' for x in v) else sum(float(x) for x in v)/len(v)
   a,b=mean('A'),mean('B');value=None if a is None or b is None else a-b
   if r.get('C') not in ['',None,'[]','null']:
    c,d=mean('C'),mean('D');value=None if value is None or c is None or d is None else value-c+d
   compare(value,r['Estimate'],name+'/'+r['Estimand_ID'])
 # Reconstruct activated saved compensation panels and paired differences without fitting diagnostics.
 conditional_metrics=rows(read(s['S10']['Outputs']['Compensation_Results']));conditional_ci=rows(read(s['S10']['Outputs']['Confidence_Intervals']))
 for unitpin in s['Conditional_Completions']:
  unit=obj(unitpin);data=json.loads(gzip.decompress(read(unit['Paired_Evaluation'])));uid=unit['Unit']['Unit_ID'];calculated={};identical=None
  for role,panel in data['Panels'].items():
   need(len(panel['IDs'])==len(set(panel['IDs']))==len(panel['Y'])==len(panel['P']),'Conditional employee alignment differs');signature=(panel['IDs'],panel['Y']);need(identical is None or signature==identical,'Conditional paired employees differ');identical=signature;m=module.metrics(panel['Y'],panel['P'],panel['Threshold'] if panel['Stream']=='CALIBRATED' else None,lambda y,p:{'Intercept':None,'Slope':None,'Reason':'Saved evaluation-only diagnostics reused'});m['AP_skill']=m['AP']-m['Prevalence'];calculated[role]=m
  for r in conditional_metrics:
   if r['Unit_ID']==uid and not r['Metric'].startswith('Calibration_'):compare(calculated['NEW_'+r['Probability_Stream']][r['Metric']],r['Value'],uid+'/'+r['Metric'])
  for r in conditional_ci:
   if r['Unit_ID']!=uid or r['Metric'].startswith('Calibration_'):continue
   value=calculated['NEW_'+r['Stream']][r['Metric']]
   if r['Kind']!='ESTIMATE':
    other=calculated[('PARENT_' if r['Kind']=='MINUS_SOURCE_RANK_PARENT' else 'LR_')+r['Stream']][r['Metric']];value=None if value is None or other is None else value-other
   compare(value,r['Point_Estimate'],uid+'/'+r['Kind']+'/'+r['Metric'])
 # Reuse original S10 trigger function only, without importing its context/runner.
 cfg10=json.loads(read(s['S10']['Mandatory_Checks'][0].get('Evidence') or {'Path':s['S10']['Mandatory_Checks'][0]['Evidence_Path'],'SHA256':s['S10']['Mandatory_Checks'][0]['Evidence_SHA256']}))['Configuration'];gov=obj(cfg10)['Code']['s10_governance.py'];text=read(gov).decode('utf-8-sig');tree=ast.parse(text);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='trigger_assess');ns={'math':math};exec(compile(ast.get_source_segment(text,fn),'registered_trigger_only.py','exec'),ns);metrics={}
 for r in mm:
  if r['Fit_Scope']=='FULL_SOURCE' and r['Population']=='EXTERNAL' and r['Metric'] in ['AP','Brier']:metrics.setdefault(r['Procedure_ID'],{}).setdefault(r['Probability_Stream'],{})[r['Metric']]=float(r['Estimate'])
 assessments,states=ns['trigger_assess'](metrics);need(states==s['S10']['Families'],'Reconstructed G1/G2/G3 activation differs');trigger=table(o.out/'S12_Trigger_Reconstruction.csv',assessments)
 # Registered full-source source-only selection, reconstructed from all15 existing outer scores.
 for r in s['Selection']:
  def scores(p):return [float(x['Estimate']) for x in mm if x['Procedure_ID']==p and x['Population']=='SOURCE_HELDOUT' and x['Fit_Scope']=='OUTER_SOURCE_REFIT' and x['Probability_Stream']=='CALIBRATED' and x['Metric']=='AP']
  a,b=scores(r['Strict_Procedure']),scores(r['Expanded_Procedure']);need(len(a)==len(b)==15,'Missing fairness source score');av,bv=sum(a)/15,sum(b)/15;compare(av,r['Strict_Mean_Source_Heldout_AP'],'Selection Strict');compare(bv,r['Expanded_Mean_Source_Heldout_AP'],'Selection Expanded');need(('STRICT' if bv-av<=1e-12 else 'EXPANDED')==r['Chosen_Configuration'],'Source-only branch selection conflict')
 p=table(o.out/'S12_Metric_Reconstruction.csv',proof);return {'Reconstruction':p,'Datasets':744,'Independent_Saved_Metric_Checks':len(proof),'Calibration_Diagnostics':'Reused original successful evaluation-only diagnostic reconstruction with exact bytes; no predictive recalibration','Conditional_Trigger_Reconstruction':trigger,'S10_S11_Additional_Checks':'Current immutable technical reconstructions and prediction identities retained and dependency-verified','Bootstrap_Repeated':False}

def uncertainty(o):
 s=o.state();o.require('S12_DEPENDENCIES');summary=[]
 for phase,role,expected in [('S9','S9:Supplementary_Nonlinear_S9_Confidence_Intervals.csv',116),('S10',None,12),('S11',None,89)]:
  p=o.roles[role] if role else s[phase]['Outputs']['Confidence_Intervals'] if phase=='S10' else s[phase]['Outputs']['Supplementary_Nonlinear_S11_Confidence_Intervals.csv'];rr=rows(read(p));counts=Counter(r['Interval_Status'] for r in rr);need(sum(v for k,v in counts.items() if k!='REPORTED')==expected,phase+' unavailable/suppressed count conflict')
  for r in rr:
   valid=int(r['Valid_Draws']);invalid=int(r['Invalid_Draws']);need(valid+invalid==2000,'Draw count differs');need((r['Interval_Status']=='REPORTED')==(valid>=1900),'Interval validity/status conflict')
   if r['Interval_Status']=='REPORTED':need(r['Lower_95']!='' and r['Upper_95']!='' and float(r['Lower_95'])<=float(r['Upper_95']),'Missing interval bounds')
   else:need(r['Lower_95']==r['Upper_95']=='','Unavailable interval was forced')
  for status,n in sorted(counts.items()):summary.append({'Phase':phase,'Interval_Status':status,'N':n,'Source':p,'Interpretation':'Original support suppression' if status=='SUPPRESSED_COUNTS_ONLY' else 'Insufficient valid draws' if status!='REPORTED' else 'Conditional saved-model interval'})
  if phase=='S11':need(counts['REPORTED']==551,'S11 available count differs')
  boot=obj(o.roles[phase+':'+('Bootstrap_Completion.json' if phase=='S9' else 'S10_Bootstrap_Completion.json' if phase=='S10' else 'S11_Bootstrap_Completion.json')]);config=obj(o.roles['S9:Bootstrap_Configuration.json']) if phase=='S9' else boot;need(boot['Draws']==2000 and config['Seed']==542 and config['Minimum_Valid']==1900 and boot['No_Redraw'] is True,'Frozen bootstrap settings conflict');reasons=rows(read(boot['Invalid_Reasons']));totals=Counter();[totals.update({r['Estimand_ID']:int(r['Invalid_Draws'])}) for r in reasons];need(all(totals[r['Estimand_ID']]==int(r['Invalid_Draws']) for r in rr),'Invalid-draw reason accounting differs '+phase)
  if phase=='S9':framepin=config['Frames'];drawpin=config['Indices']
  else:framepin=boot['Frames'];drawpin=boot.get('Draw_Indices') or boot.get('Indices')
  if phase=='S9':expectedframes=framepin;expecteddraws=drawpin
  else:need(framepin['SHA256']==expectedframes['SHA256'] and drawpin['SHA256']==expecteddraws['SHA256'],'Cross-phase employee/draw identities differ')
  # Chunk payloads are byte-verified through the dependency ledger; they are never resampled.
  chunks=boot.get('Chunks',[]);need(chunks or phase=='S9','Missing completed uncertainty chunks')
 original=s['S11']['Original_74'];old=rows(read(original['Source']));need(sum(r['Interval_Status']!='REPORTED' for r in old)==74 and original['Unavailable_N']==74,'Original74 changed');summary.append({'Phase':'PRIMARY_STEP5','Interval_Status':'ORIGINAL_UNAVAILABLE_PRESERVED','N':74,'Source':original['Source'],'Interpretation':'Separate historical primary result; not recomputed'});p=table(o.out/'S12_Uncertainty_Status_Summary.csv',summary);return {'Summary':p,'Counts':summary,'New_Resampling':0,'Suppressed_And_Insufficient_Valid_Separated':True,'Conditional_Not_Training_Selection_Or_Provenance_Uncertainty':True}
