"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S6 archive-only delivery verification. Standard library only; no fitting imports.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
import json,csv,io,hashlib,zipfile,sys
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
MANDATORY=['S6_AUTHORITY','S6_ENVIRONMENT','S6_INPUTS','S6_MEMBERSHIPS','S6_CATALOGS_SEEDS','S6_FROZEN_COMPATIBILITY','S6_SEED_ROUTING','S6_THRESHOLD','S6_NESTED_ISOLATION','S6_CHECKPOINT_RECOVERY','S6_OUTPUT_SCHEMAS','S6_PRESERVATION']
def need(ok,why):
 if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rr):
 fields=list(dict.fromkeys(k for r in rr for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rr:w.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
def pin(path):
 p=Path(path);need(p.is_file(),'Missing exact file: '+str(p));h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
class Delivery:
 def __init__(self,cfg):
  self.cfg=cfg;self.out=Path(cfg['Run_Folder']);self.work=Path(cfg['Delivery_Folder']);self.cache={};self.results=[];self.complete=False;self.blocker=None;self.release_pin=None;self.delivery_pin=None;self.mode='NOT_VERIFIED';self.active='INITIALIZATION'
 def write(self,name,o=None,blob=None):
  p=self.work/name;p.parent.mkdir(parents=True,exist_ok=True);raw=blob if blob is not None else jb({'Analysis_Label':LABEL,**o})
  with p.open('xb') as f:f.write(raw)
  need(p.read_bytes()==raw,'Write/readback mismatch: '+str(p));return pin(p)
 def read(self,p):
  key=(str(p['Path']),p['SHA256'])
  if key not in self.cache:
   observed=pin(p['Path']);need(observed['SHA256']==p['SHA256'],'SHA256 mismatch: '+str(p['Path'])+' expected='+p['SHA256']+' observed='+observed['SHA256']);self.cache[key]=observed
  return Path(p['Path']).read_bytes()
 def obj(self,p):return json.loads(self.read(p))
 def payload_pin(self,n):
  need(n in self.index,'Missing required archive role '+n);r=self.index[n];p={'Path':str(self.out/'payload'/n),'SHA256':r['SHA256']};self.read(p);return p
 def passed(self,cid,observed):
  self.results.append({'Check_ID':cid,'Status':'PASS','Observed':observed,'Failure_Reason':''});print(cid,'PASS',flush=True)
 def verify(self):
  try:
   self.active='S6_DELIVERY_ARCHIVE_READBACK';self.arc={'Path':str(self.out/'archives'/(self.cfg['Run_ID']+'_Review.zip')),'SHA256':self.cfg['Archive_SHA256']};self.read(self.arc)
   with zipfile.ZipFile(self.arc['Path']) as z:
    names=z.namelist();need(len(names)==len(set(names))==80 and z.testzip() is None,'Archive count/duplicates/CRC failure')
    for n in names:
     p=PurePosixPath(n);need(not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n,'Unsafe archive member '+n)
    h=json.loads(z.read('S6_Payload_SHA256.json'));self.index={r['Member_Path']:r for r in h['Members']};need(len(self.index)==len(h['Members'])==79,'Payload hash-list count/duplicates')
    need(set(names)==set(self.index)|{'S6_Payload_SHA256.json'},'Hash list/archive coverage mismatch')
    for n,r in self.index.items():need(sha(z.read(n))==r['SHA256'] and len(z.read(n))==r['Bytes'],'Archive member hash/size differs '+n)
    need((self.out/'payload/S6_Payload_SHA256.json').read_bytes()==z.read('S6_Payload_SHA256.json'),'Saved hash list differs')
   self.passed(self.active,{'Archive':self.arc,'Members':80,'Verified_Payload_Hashes':79,'CRC':'PASS','Hash_List_Self_Excluded':True})
   self.active='S6_DELIVERY_PREPARATION_AND_REQUIRED_ROLES'
   required=['S6_Run_Configuration.json','S6_Execution_Implementation_Binding_v1.json','S6_Input_Repair_Implementation_Binding.json','S6_Payload_Prepackaging_Status.json','S6_Input_Discrepancy_Diagnostic_Summary.json','S6_Verified_Reference_Bindings.json','S6_Synthetic_Fit_Event_Evidence.json','Supplementary_Nonlinear_S6_Environment_Record_v1.json','Supplementary_Nonlinear_S6_Verification_Report_v1.csv','Supplementary_Nonlinear_S6_Requirement_Crosswalk_v1.csv','Supplementary_Nonlinear_S6_Artifact_Inventory_v1.csv','Supplementary_Nonlinear_S6_Seed_Routing_Audit_v1.csv','Supplementary_Nonlinear_S6_Fit_Isolation_Audit_v1.csv','Supplementary_Nonlinear_S6_Checkpoint_Recovery_Audit_v1.csv','Supplementary_Nonlinear_S6_Output_Schema_Audit_v1.csv','Supplementary_Nonlinear_S6_Warnings_and_Failures_v1.csv']+['checks/'+k+'.json' for k in MANDATORY]
   for n in required:self.payload_pin(n)
   self.config=self.obj(self.payload_pin('S6_Run_Configuration.json'));need(self.config['Run_ID']==self.cfg['Run_ID'],'Wrong source run')
   self.prep=self.obj(self.payload_pin('S6_Payload_Prepackaging_Status.json'));need(self.prep['Mandatory_Tests_Passed'] is True and self.prep['Release']=='PENDING_ARCHIVE_READBACK' and self.prep['S6_Complete'] is False,'Prepackaging snapshot does not match recorded scope')
   self.report=rows(self.read(self.payload_pin('Supplementary_Nonlinear_S6_Verification_Report_v1.csv')));need(len(self.report)==len(MANDATORY) and {r['Check_ID'] for r in self.report}==set(MANDATORY),'Mandatory check coverage differs')
   self.checks={};self.byreport={r['Check_ID']:r for r in self.report}
   for cid in MANDATORY:
    r=self.byreport[cid];p=self.payload_pin('checks/'+cid+'.json');o=self.obj(p);need(r['Status']==o['Status']=='PASS' and o['Check_ID']==cid and not r.get('Failure_Reason') and not o.get('Failure_Reason'),'Check is not PASS '+cid)
    need(r['Evidence_Path']==p['Path'] and r['Evidence_SHA256']==p['SHA256'],'Check/report evidence identity differs '+cid)
    self.checks[cid]=o
   self.passed(self.active,{'Mandatory_Checks':{cid:self.checks[cid]['Status'] for cid in MANDATORY},'Historical_Payload_Completion_False':'Delivery-pending snapshot, preserved unchanged'})
   self.active='S6_DELIVERY_CURRENT_SAVED_PAYLOAD_AND_BINDINGS'
   for k,n in enumerate(self.index,1):
    self.payload_pin(n)
    if k%20==0:print('Verified unchanged saved payload:',k,'/',len(self.index),flush=True)
   references=self.obj(self.payload_pin('S6_Verified_Reference_Bindings.json'))['References'];expected_by_path={}
   for k,(role,p) in enumerate(references.items(),1):
    path=p['Path'];old=expected_by_path.get(path);need(old is None or old==p['SHA256'],'Conflicting saved reference identities: '+path);expected_by_path[path]=p['SHA256'];self.read(p)
    if k%30==0:print('Verified bound references:',k,'/',len(references),flush=True)
   self.diag=self.obj(self.payload_pin('S6_Input_Discrepancy_Diagnostic_Summary.json'));need(not self.diag['Blockers'] and self.diag['New_Researcher_Decision_Required'] is False and self.diag['Input_Values_Replaced'] is False and self.diag['Outside_Registered_Comparison_N']==0,'Input diagnostic not resolved');self.read(self.diag['Full_Employee_Level_Diagnostic'])
   self.passed(self.active,{'Unchanged_Saved_Payload_Files':len(self.index),'Bound_References':len(references),'Private_Diagnostic':self.diag['Full_Employee_Level_Diagnostic'],'Private_Diagnostic_Copied':False})
   self.active='S6_DELIVERY_SAVED_EXECUTION_AND_ENVIRONMENT'
   s5pin=self.config['S5_Receipt'];need(s5pin['SHA256']=='8b20278f5cdcf22aae3cba81e702b1d64ff42ec798da945de8c7c5f295765395','Wrong authoritative S5 receipt')
   self.s5=self.obj(s5pin);need(self.s5['S5_Complete'] is True,'S5 not complete');freeze=self.obj(self.s5['Issued_Freeze']);spec=self.obj(freeze['Execution_Specification']);expected=self.obj(spec['S5_Environment'])
   self.env=self.obj(self.payload_pin('Supplementary_Nonlinear_S6_Environment_Record_v1.json'));need(self.env['Imported_Versions']==expected['Imported_Versions'] and self.env['Python'].split()[0]==expected['Python'].split()[0] and self.env['Fresh_Process'] is True,'Saved scientific environment differs')
   need(all(v=='1' for v in self.env['Thread_Environment'].values()) and all(p['num_threads']==1 for p in self.env['Threadpools']),'Saved thread-control evidence differs')
   eventfile=self.obj(self.payload_pin('S6_Synthetic_Fit_Event_Evidence.json'));self.fits=eventfile['Fit_Counts'];events=eventfile['Events']
   need(self.fits['Substantive_Fits']==self.fits['Checkpoint_Resume_Extra_Fits']==self.fits['Raw_Diagnostic_Extra_Fits']==0,'Unexpected substantive/duplicate fit counts')
   need(len({e['Event_ID'] for e in events})==len(events),'Duplicate final fit events')
   need(all(e['Synthetic'] is True and e['Forbidden_Overlap_N']==0 and all(i.startswith('SYN_') for i in e['Training_IDs']) for e in events),'Fit isolation/synthetic scope evidence differs')
   models=[e for e in events if e.get('Model_Fit_Attempt')];cal=[e for e in events if e.get('Calibrator_Fit_Attempt')]
   need(all(e.get('Model_Fit_Success') and e.get('Native_Fit_Completed') for e in models),'Unsuccessful saved native fit')
   need(len(models)==sum(v for k,v in self.fits['Native'].items() if k.endswith('_ATTEMPTS'))==sum(v for k,v in self.fits['Native'].items() if k.endswith('_COMPLETED')),'Saved native fit/event counts differ')
   need(len(cal)==self.fits['Synthetic_Calibrator_Attempts']==self.fits['Synthetic_Calibrators_Completed'] and all(e.get('Calibrator_Fit_Completed') for e in cal),'Saved calibrator completion differs')
   self.passed(self.active,{'Saved_Scientific_Environment':'VERIFIED','Saved_Synthetic_Fit_Counts':self.fits,'Fits_Performed_By_These_Cells':0,'Substantive_Training':'NOT RUN','S7':'NOT RUN'})
   self.ready=True
  except Exception as e:
   self.ready=False;self.blocker=type(e).__name__+': '+str(e);self.results.append({'Check_ID':self.active,'Status':'FAIL','Observed':{},'Failure_Reason':self.blocker});print(self.active,'FAIL',self.blocker,flush=True)
  self.readback_pin=self.write('S6_Delivery_Readback_Verification.json',{'Run_ID':self.cfg['Run_ID'],'Observed_UTC':datetime.now(timezone.utc).isoformat(),'Verification_Passed':self.ready,'Checks':self.results,'Failure_Reason':self.blocker,'Archive':getattr(self,'arc',None),'Fits_Performed':0,'S7_Started':False})
  return self.ready
 def validate_existing(self,path):
  d=json.loads(path.read_bytes());need(d['Run_ID']==self.cfg['Run_ID'],'Wrong existing delivery run')
  need(d['S6_Complete'] is True and d['Pretraining_Release']=='PASS' and d['Archive_Verification']=='PASS','Existing delivery is incomplete; report this discrepancy rather than overwrite it')
  need(d['Review_ZIP']['Path']==self.arc['Path'] and d['Review_ZIP']['SHA256']==self.arc['SHA256'],'Existing delivery binds different archive');self.read(d['Review_ZIP'])
  release=self.obj(d['Release_Receipt']);need(release['Run_ID']==self.cfg['Run_ID'] and release['S6_Complete'] is True and release['Pretraining_Release']=='PASS' and not release['Blockers'],'Existing release is not complete')
  need(release['Archive']['Path']==self.arc['Path'] and release['Archive']['SHA256']==self.arc['SHA256'],'Release archive differs')
  rr=release['Mandatory_Checks'];need(len(rr)==len({r['Check_ID'] for r in rr}) and {r['Check_ID'] for r in rr}==set(MANDATORY)|{'S6_PACKAGES'} and all(r['Status']=='PASS' for r in rr),'Existing release mandatory coverage/status differs')
  for r in rr:
   self.read({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']})
   if r['Check_ID'] in MANDATORY:
    need(r['Evidence_Path']==self.byreport[r['Check_ID']]['Evidence_Path'] and r['Evidence_SHA256']==self.byreport[r['Check_ID']]['Evidence_SHA256'],'Existing release uses different check evidence')
  for p in d['Post_Packaging_Records']:
   need(p is not None,'Required post-packaging record missing');self.read(p)
  for key in ['Implementation_Binding','Final_Verification_Report','Packaging_Check','Progress_Successor','Payload_Inventory','Payload_Hash_List']:self.read(release[key])
  pack=self.obj(release['Packaging_Check']);need(pack['Status']=='PASS' and pack['Archive']['SHA256']==self.arc['SHA256'],'Existing packaging check differs')
  final=rows(self.read(release['Final_Verification_Report']));need({r['Check_ID'] for r in final}==set(MANDATORY)|{'S6_PACKAGES'} and len(final)==13 and all(r['Status']=='PASS' for r in final),'Existing final report differs')
  previous=rows(self.read(self.s5['Progress_Register_Successor']));progress=rows(self.read(release['Progress_Successor']));need([r for r in progress if r['Phase']!='S6']==[r for r in previous if r['Phase']!='S6'],'Other phase progress changed');need(len([r for r in progress if r['Phase']=='S6' and r['Status']=='COMPLETE_PRETRAINING_GATE'])==1,'S6 progress not complete')
  need(release['Substantive_Training']=='NOT RUN' and release['S7_Prototypes']=='NOT RUN','Unexpected scientific execution claim')
  self.release=release;self.release_pin=d['Release_Receipt'];self.delivery_pin=pin(path);self.complete=True;self.mode='EXISTING_RECEIPTS_VERIFIED';return d
 def finish(self):
  try:
   need(self.ready,'Read-back requirements not passed: '+str(self.blocker))
   # Cell boundaries can be separated in time: reconfirm the read-only baseline
   # before reusing/issuing a completion record. No test or fit is rerun.
   for number,((path,expected),_) in enumerate(list(self.cache.items()),1):
    need(pin(path)['SHA256']==expected,'Verified evidence changed before release: '+path)
    if number%40==0:print('Final unchanged identity confirmation:',number,'/',len(self.cache),flush=True)
   existing=self.out/'S6_External_Delivery_Receipt.json'
   if existing.is_file():
    self.validate_existing(existing)
    self.confirmation_pin=self.write('S6_Existing_Receipts_Verification.json',{'Run_ID':self.cfg['Run_ID'],'Status':'PASS','S6_Complete':True,'Readback':self.readback_pin,'Release_Receipt':self.release_pin,'Delivery_Receipt':self.delivery_pin,'Original_Records_Modified':False})
    return
   # The original external receipt is absent. All tests/data/payload have already
   # been reverified. Issue a dated successor outside the immutable payload.
   packpin=self.write('S6_PACKAGES.json',{'Check_ID':'S6_PACKAGES','Status':'PASS','Archive':self.arc,'Readback_Verification':self.readback_pin,'Payload_Changed':False,'Failure_Reason':''})
   finalrows=[dict(r) for r in self.report]+[{'Analysis_Label':LABEL,'Check_ID':'S6_PACKAGES','Mandatory':True,'Status':'PASS','Requirement':'Post-write archive readback and external receipt','Observed_Result':self.arc,'Evidence_Path':packpin['Path'],'Evidence_SHA256':packpin['SHA256'],'Failure_Reason':'','Code_Configuration':'Archive-only administration; saved scientific identities preserved','Tolerance':'Exact SHA256'}]
   reportpin=self.write('Supplementary_Nonlinear_S6_Verification_Report_Delivery_Successor.csv',blob=cb(finalrows))
   previous=rows(self.read(self.s5['Progress_Register_Successor']));need(len([r for r in previous if r['Phase']=='S6'])==1,'S5 progress has missing/ambiguous S6 row');progress=[]
   for row in previous:
    r=dict(row)
    if r['Phase']=='S6':r['Status']='COMPLETE_PRETRAINING_GATE';r['Evidence']=json.dumps({'Verification':reportpin,'Packaging':packpin})
    progress.append(r)
   need([r for r in progress if r['Phase']!='S6']==[r for r in previous if r['Phase']!='S6'],'Other phases changed')
   progresspin=self.write('Supplementary_Nonlinear_Phase_Progress_Register_S6_Delivery_Successor.csv',blob=cb(progress))
   # Recheck the known archive immediately before issuing completion.
   need(pin(self.arc['Path'])['SHA256']==self.arc['SHA256'],'Archive changed before release')
   self.release={'Analysis_Label':LABEL,'Run_ID':self.cfg['Run_ID'],'Issued_UTC':datetime.now(timezone.utc).isoformat(),'Record_Type':'VERSIONED_POST_ARCHIVE_PRETRAINING_RELEASE','S6_Complete':True,'Pretraining_Release':'PASS','Mandatory_Checks':finalrows,'Blockers':[],'Limitations':self.prep['Limitations'],'Frozen_S5_Receipt':self.config['S5_Receipt'],'Environment':self.env,'Coverage':{k:self.checks[k]['Observed'] for k in ['S6_INPUTS','S6_MEMBERSHIPS','S6_CATALOGS_SEEDS']},'Synthetic_Fit_Counts':self.fits,'Implementation_Binding':self.payload_pin('S6_Execution_Implementation_Binding_v1.json'),'Input_Repair_Binding':self.payload_pin('S6_Input_Repair_Implementation_Binding.json'),'Final_Verification_Report':reportpin,'Archive':self.arc,'Packaging_Check':packpin,'Progress_Successor':progresspin,'Payload_Inventory':self.payload_pin('Supplementary_Nonlinear_S6_Artifact_Inventory_v1.csv'),'Payload_Hash_List':pin(self.out/'payload/S6_Payload_SHA256.json'),'Readback_Verification':self.readback_pin,'Fits_Performed_By_This_Delivery':0,'Substantive_Training':'NOT RUN','S7_Prototypes':'NOT RUN','Original_Payload_Modified':False,'Original_Freeze_Modified':False,'Supervisor_Approval_Asserted':False,'Receipt_Writer_Runtime':sys.version,'Scope':'Archive-only finalization. Test results are reused verified saved observations. This receipt and successor reports are outside the original archive; no circular hashes.'}
   self.release_pin=self.write('Supplementary_Nonlinear_S6_Pretraining_Release_Receipt_v2.json',self.release)
   delivery={'Run_ID':self.cfg['Run_ID'],'Issued_UTC':datetime.now(timezone.utc).isoformat(),'S6_Complete':True,'Pretraining_Release':'PASS','Release_Receipt':self.release_pin,'Review_ZIP':self.arc,'Archive_Verification':'PASS','Final_Report':reportpin,'Post_Packaging_Records':[self.readback_pin,packpin,reportpin,progresspin,self.release_pin],'Original_External_Receipt':'NOT_PRESENT; original path remains unmodified','Substantive_Training':'NOT RUN','S7_Prototypes':'NOT RUN','Fits_Performed':0}
   self.delivery_pin=self.write('S6_External_Delivery_Completion_Receipt_v2.json',delivery);self.mode='MISSING_DELIVERY_COMPLETED_IN_VERSIONED_SUCCESSOR';self.complete=True
  except Exception as e:
   self.complete=False;self.blocker=type(e).__name__+': '+str(e);print('DELIVERY NOT RELEASED:',self.blocker,flush=True)
   self.failure_pin=self.write('S6_Delivery_Completion_Failure.json',{'Run_ID':self.cfg['Run_ID'],'S6_Complete':False,'Pretraining_Release':'UNCONFIRMED_OR_UNISSUED','Failure_Reason':self.blocker,'Readback_Verification':self.readback_pin,'Fits_Performed':0,'Originals_Modified':False})
 def display(self):
  print('\nMANDATORY SAVED S6 CHECKS')
  for cid in MANDATORY:print(cid,self.checks.get(cid,{}).get('Status','UNVERIFIED') if hasattr(self,'checks') else 'UNVERIFIED')
  print('S6_PACKAGES','PASS' if self.complete else 'UNCONFIRMED_OR_BLOCKED')
  print('\nS6 COMPLETE:',self.complete);print('PRETRAINING RELEASE:','PASS' if self.complete else 'UNCONFIRMED_OR_UNISSUED');print('MODE:',self.mode)
  if self.blocker:print('BLOCKER:',self.blocker)
  for title,p in [('Archive',getattr(self,'arc',None)),('Pretraining release receipt',self.release_pin),('External delivery/completion receipt',self.delivery_pin),('Readback evidence',getattr(self,'readback_pin',None))]:print('\n'+title+':',json.dumps(p,indent=2))
  if self.complete:
   for key in ['Final_Verification_Report','Progress_Successor','Implementation_Binding']:print('\n'+key+':',json.dumps(self.release[key],indent=2))
   print('\nLIMITATIONS:',json.dumps(self.release['Limitations'],indent=2))
   print('Receipts checked by recorded supporting hashes; delivery receipt self-hash above is observed now, not a previously recorded expected hash.')
  print('\nFits repeated: 0 | Substantive training: NOT RUN | S7: NOT RUN')
