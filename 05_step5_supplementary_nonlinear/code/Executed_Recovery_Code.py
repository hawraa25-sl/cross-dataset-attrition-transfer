"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Scoped S8 uncommitted-directory quarantine. No fitting, marker creation or code modification.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
import json,hashlib,uuid,os,csv,io,zipfile
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(v,s):
 if not v:raise ValueError(s)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(p):
 p=Path(p);h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def read(p):
 need(Path(p['Path']).is_file(),'Missing exact bound file '+p['Path']);need(pin(p['Path'])['SHA256']==p['SHA256'],'Bound hash conflict '+p['Path']);return Path(p['Path']).read_bytes()
def write(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.read_bytes()==b,'Preserve differing record '+str(p));return pin(p)
 t=p.with_name('.write_'+p.name+'_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(t.read_bytes()==b,'Temporary readback failed');os.replace(t,p);return pin(p)
def save(p,o):return write(p,jb({'Analysis_Label':LABEL,**o}))
def csvbytes(rows):
 fields=list(dict.fromkeys(k for r in rows for k in r)) or ['Status'];s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
 for r in rows:w.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(list,dict)) else v for k,v in r.items()})
 return s.getvalue().encode('utf-8-sig')
class Recovery:
 def __init__(self,root,run,unit,expected,partial):
  self.root=Path(root);self.run=run;self.unit=unit;self.expected=set(expected);self.partial=partial;self.fitting=self.root/'04_source_fitting'/run;self.unitroot=self.fitting/unit;self.cp=self.unitroot/'checkpoints';self.tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];self.out=self.root/'09_verification'/run/'checkpoint_recovery'/self.tag;self.out.mkdir(parents=True,exist_ok=False);self.moves=[];self.inspected=False;self.verified=False
 def safe(self,p,base):
  p=Path(p);need(not p.is_symlink(),'Symlink prohibited '+str(p));need(p.resolve().is_relative_to(Path(base).resolve()),'Path escaped intended project scope '+str(p));return p
 def no_workers(self):need(not list((self.fitting/'worker_locks').glob('*_ACTIVE.json')),'Active scientific worker lock exists; do not move checkpoints')
 def tree(self,folder):
  folder=self.safe(folder,self.root);files=[];dirs=[]
  for p in sorted(folder.rglob('*')):
   self.safe(p,folder)
   if p.is_file():files.append({'Relative_Path':p.relative_to(folder).as_posix(),'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size})
   elif p.is_dir():dirs.append(p.relative_to(folder).as_posix())
   else:raise ValueError('Unsupported filesystem entry '+str(p))
  return {'Files':files,'Directories':dirs}
 def authority(self):
  self.no_workers();need(self.cp.is_dir(),'Missing exact checkpoint root');h=self.unitroot/'Unit_Execution_Header.json';self.headerpin=pin(h);self.binding=json.loads(h.read_bytes())['Binding'];need(self.binding['Unit']['Unit_ID']==self.unit and self.binding['Unit']['Procedure_ID']=='LG02' and self.binding['Unit']['Fit_Scope']=='OUTER_SOURCE_REFIT','Wrong unit binding')
  cfg=json.loads(read(self.binding['Configuration']));need(cfg['Run_ID']==self.run and Path(cfg['Root']).resolve()==self.root.resolve(),'Wrong run/root configuration')
  need(self.binding['S6']['SHA256']=='25f09c91773ecbe825d0e669c96bb6e91a29d7637c2d6697a48f6996e064c40c' and self.binding['S7']['SHA256']=='b0998de9c8bd4431960fcc0c863cbc835352a0f2aa59ac8b124719143b240088','Wrong governing release')
  self.refs={'Header':self.headerpin,'Configuration':self.binding['Configuration'],'S6':self.binding['S6'],'S7':self.binding['S7']}
  for group in ['Code','Inputs']:
   for k,p in self.binding[group].items():read(p);self.refs[group+'_'+k]=p
  for k in ['Spec','Memberships','Stopping','Seeds','Routes','Rank','S6','S7']:read(self.binding[k]);self.refs[k]=self.binding[k]
  return self.binding
 def audit(self):
  result={};uncommitted={};pending={};roles={'PREPROCESS':{'preprocessor.pkl','state.json','membership.json'},'NATIVE_MODEL':{'model.pkl','audit.json','event.json'},'CANDIDATE_FOLD':{'result.json','source_validation_predictions.json'},'CALIBRATED_CONTEXT':{'calibrated.pkl','context.json'}}
  for d in sorted(self.cp.iterdir()):
   if not d.is_dir():continue
   self.safe(d,self.cp)
   if d.name.startswith('.pending_'):pending[d.name]=self.tree(d);continue
   if d.name.startswith('.'):raise ValueError('Unknown hidden directory '+d.name)
   commit=d/'COMMIT.json'
   if not commit.is_file():uncommitted[d.name]=self.tree(d);continue
   c=json.loads(commit.read_bytes());identity=c['Identity'];role=identity['Role'];need(role in roles and identity['Boundary']=='S8_SUBSTANTIVE' and identity['Bindings']==self.binding and identity['Task']['Unit_ID']==self.unit,'Incompatible committed identity '+d.name);need(c['Status']=='COMMITTED' and c['Identity_SHA256']==sha(jb(identity)) and d.name==role+'_'+sha(jb(identity))[:32],'Commit identity/name/hash differs '+d.name);need(roles[role]<=set(c['Required']) and set(c['Required'])<=set(c['Members']),'Commit required payload missing')
   for name,v in c['Members'].items():
    q=PurePosixPath(name);need(not q.is_absolute() and '..' not in q.parts and '\\' not in name and ':' not in name,'Unsafe member path');p=self.safe(d/name,d);need(p.is_file() and pin(p)['SHA256']==v['SHA256'] and p.stat().st_size==v['Bytes'],'Corrupt committed member '+str(p))
   result[d.name]={'Commit':pin(commit),'Tree':self.tree(d)}
   if len(result)%100==0:print('Committed checkpoint directories verified:',len(result),flush=True)
  return {'Committed':result,'Uncommitted':uncommitted,'Pending':pending}
 def inspect(self):
  self.authority();self.before=self.audit();unknown=set(self.before['Uncommitted'])-self.expected;need(not unknown,'Additional unreviewed uncommitted directories; stop and report '+repr(sorted(unknown)))
  for name,snapshot in self.before['Uncommitted'].items():
   if name in self.partial:
    actual={r['Relative_Path']:(r['SHA256'],r['Bytes']) for r in snapshot['Files']};expected={k:(v['SHA256'],v['Bytes']) for k,v in self.partial[name].items()};need(actual==expected and not snapshot['Directories'],'Partial payload differs from supplied diagnostic; stop '+name)
   else:need(not snapshot['Files'] and not snapshot['Directories'],'Previously empty directory now has content; stop '+name)
  self.beforepin=save(self.out/'Before_Recovery_Inventory.json',{'Unit_ID':self.unit,'References':self.refs,'Snapshot':self.before,'Reviewed_Uncommitted_Names':sorted(self.expected),'Frozen_Code_Inputs_Methods_Changed':False});self.inspected=True
  print('INSPECTION PASS:',len(self.before['Committed']),'verified committed;',len(self.before['Uncommitted']),'reviewed uncommitted;',len(self.before['Pending']),'pending left untouched.',flush=True);print('Evidence:',json.dumps(self.beforepin),flush=True);return self.beforepin
 def quarantine(self):
  need(self.inspected,'Run inspection first');self.authority();need(self.audit()==self.before,'Checkpoint state changed after inspection. Stop and inspect a new transaction.');destroot=self.out/'quarantine'/self.unit;destroot.mkdir(parents=True,exist_ok=True)
  try:
   for index,(name,snapshot) in enumerate(self.before['Uncommitted'].items(),1):
    self.no_workers();source=self.safe(self.cp/name,self.cp);destination=self.safe(destroot/name,destroot);need(not destination.exists() and not (source/'COMMIT.json').exists() and self.tree(source)==snapshot,'Directory changed before preservation '+name);source.rename(destination);need(not source.exists() and self.tree(destination)==snapshot,'Quarantined payload readback differs '+name);record={'Old_Path':str(source),'Quarantine_Path':str(destination),'Original_Snapshot':snapshot,'Payload_Bytes_Preserved':True,'COMMIT_Created':False,'Classification':'UNCOMMITTED_NOT_APPROVED_AS_REUSABLE','Reason':'Missing completion marker; preserve before unchanged runner recomputes only missing units'};self.moves.append(record);save(self.out/'moves'/('%03d.json'%index),record)
   self.movepin=save(self.out/'Uncommitted_Checkpoint_Relocations.json',{'Unit_ID':self.unit,'Moves':self.moves,'Pending_Directories_Moved':False,'Committed_Directories_Moved':False,'Training_Performed':False});print('Preserved uncommitted directories:',len(self.moves),'No deletions or training.',flush=True);return self.movepin
  except Exception as e:save(self.out/'Recovery_Transaction_Failure.json',{'Reason':str(e),'Moves_Already_Preserved':self.moves,'No_Automatic_Training':True,'Action':'Stop. Do not rerun inspection blindly; preserve this transaction and report it.'});raise
 def verify(self):
  need(self.inspected and hasattr(self,'movepin'),'Complete inspected relocation first');self.authority();after=self.audit();need(after['Committed']==self.before['Committed'],'A committed checkpoint changed');need(after['Pending']==self.before['Pending'],'Pending evidence changed');need(not after['Uncommitted'],'Uncommitted canonical directories remain')
  for r in self.moves:need(self.tree(Path(r['Quarantine_Path']))==r['Original_Snapshot'] and not Path(r['Old_Path']).exists(),'Quarantine identity/path verification failed')
  self.afterpin=save(self.out/'After_Recovery_Inventory.json',{'Unit_ID':self.unit,'Snapshot':after,'Committed_Identities_And_Bytes_Unchanged':True,'Pending_Evidence_Unchanged':True,'No_Commit_Marker_Invented':True});self.verified=True;payload=self.out/'review_payload';payload.mkdir(exist_ok=False)
  for name,p in [('Before_Recovery_Inventory.json',self.beforepin),('After_Recovery_Inventory.json',self.afterpin),('Uncommitted_Checkpoint_Relocations.json',self.movepin)]:write(payload/name,read(p))
  check=save(payload/'Recovery_Verification.json',{'Status':'PASS','Scope':'Filesystem integrity and readiness to resume ONLY; not unit completion','Verified_Committed_Checkpoints':len(after['Committed']),'Quarantined_Uncommitted_Directories':len(self.moves),'Pending_Directories_Untouched':len(after['Pending']),'Methods_Code_Inputs_Memberships_Seeds_Unchanged':True,'Training_Performed':False,'Partial_Outputs_Claimed_Verified':False,'Unit_Completion':'NOT ESTABLISHED','S8_Complete':False});members=[{'Member_Path':p.name,'SHA256':pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(payload.iterdir()) if p.is_file()];hashpin=save(payload/'Recovery_Payload_SHA256.json',{'Members':members,'Excluded':'This hash list and external archive/receipt'});archive=self.out/'Checkpoint_Recovery_Review.zip'
  with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
   for p in sorted(payload.iterdir()):z.write(p,p.name)
  with zipfile.ZipFile(archive) as z:
   need(set(z.namelist())=={r['Member_Path'] for r in members}|{'Recovery_Payload_SHA256.json'} and len(z.namelist())==len(members)+1 and z.testzip() is None,'Recovery archive coverage/CRC differs')
   for r in members:need(sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==r['Bytes'],'Recovery archive member changed')
  self.receipt=save(self.out/'Checkpoint_Recovery_External_Receipt.json',{'Unit_ID':self.unit,'Recovery_Integrity':'PASS','Ready_To_Resume_With_Unchanged_Runner':True,'Verified_Committed_Checkpoints':len(after['Committed']),'Quarantined_Uncommitted_Directories':len(self.moves),'Before_Inventory':self.beforepin,'After_Inventory':self.afterpin,'Relocations':self.movepin,'Verification':check,'Review_ZIP':pin(archive),'Payload_Hash_List':hashpin,'Training_Performed':False,'Unit_Complete':False,'S8_Complete':False,'Next_Action':'Explicitly resume LG02_R1_F2 using existing S8 controller. Valid committed states must be reused; missing/unverifiable stages may execute.','Supervisor_Approval_Asserted':False});print('RECOVERY INTEGRITY PASS. Unit and S8 completion remain unconfirmed.',flush=True);print('Receipt:',json.dumps(self.receipt),flush=True);print('Review ZIP:',json.dumps(pin(archive)),flush=True);return self.receipt
