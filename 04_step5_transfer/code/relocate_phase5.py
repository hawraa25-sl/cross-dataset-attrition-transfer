"""One-folder relocation, provenance-preserving path adapter and read-only checks."""
from pathlib import Path
from datetime import datetime,timezone
import os,json,csv,io,hashlib,uuid,ast,re,base64,gzip,types,sys,traceback,zipfile

def norm(p):return Path(p).as_posix().rstrip('/')
def sha(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def need(v,s):
 if not v:raise ValueError(s)
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
def cb(rs):
 rs=list(rs);fields=list(dict.fromkeys(k for r in rs for k in r)) or ['Status','Reason'];s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rs);return s.getvalue().encode('utf-8-sig')
def atomic(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.parent/(uuid.uuid4().hex+'.tmp')
 with t.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 os.replace(t,p)
def newfile(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
def utc():return datetime.now(timezone.utc).isoformat()
def notebook_source_identity(b):
 book=json.loads(b);need(book.get('nbformat')==4,'Expected nbformat4 notebook')
 # Outputs, execution counts, UI metadata and JSON formatting are autosaved by
 # Colab. Preserve their original bytes in a snapshot; compare actual sources.
 return sha(jb({'nbformat':book['nbformat'],'cells':[{'cell_type':c['cell_type'],'source':''.join(c.get('source',[])) if isinstance(c.get('source',[]),list) else c.get('source',''),'attachments':c.get('attachments',{})} for c in book['cells']]}))

RESOLVER_CODE=r'''from pathlib import Path
import json,hashlib,types
def hashfile(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
class RelocatedPaths:
 def __init__(self,config_path,expected_config_sha256,require_release=True):
  b=Path(config_path).read_bytes()
  if hashlib.sha256(b).hexdigest()!=expected_config_sha256:raise ValueError('Relocation configuration identity mismatch')
  self.config=json.loads(b);self.old=self.config['Old_Root'];self.new=self.config['New_Root'];self.files={r['Relative_Path']:r for r in self.config['Files']}
  if require_release:
   receipt=json.loads(Path(self.config['Activation_Receipt']).read_bytes())
   if receipt['Status']!='VERIFIED_RELOCATION' or receipt['Active_Config_SHA256']!=expected_config_sha256:raise ValueError('Relocation is not released')
   report=Path(receipt['Verification_Report']['Path'])
   if hashfile(report)!=receipt['Verification_Report']['SHA256']:raise ValueError('Relocation verification report changed')
 def path(self,recorded_path):
  s=Path(recorded_path).as_posix().rstrip('/')
  if s==self.old:return Path(self.new)
  if s.startswith(self.old+'/'):return Path(self.new)/s[len(self.old)+1:]
  return Path(recorded_path)
 def verified(self,recorded_path,expected_sha256=None):
  p=self.path(recorded_path);s=p.as_posix();rel=s[len(self.new)+1:] if s.startswith(self.new+'/') else None
  if rel is not None:
   if rel not in self.files:raise ValueError('Unregistered relocated file: '+rel)
   registered=self.files[rel]['SHA256']
   if expected_sha256 and expected_sha256!=registered:raise ValueError('Recorded hash conflicts with relocation inventory')
   expected_sha256=registered
  if expected_sha256 and hashfile(p)!=expected_sha256:raise ValueError('Relocated file identity mismatch: '+str(p))
  if not p.exists():raise FileNotFoundError(str(p))
  return p
 def bind(self,obj):
  if getattr(obj,'_step5_relocation_id',None)==self.config['Relocation_ID']:return obj
  original=obj.path;resolver=self
  def mapped(instance,value):return resolver.path(original(value))
  obj.path=types.MethodType(mapped,obj);obj._step5_relocation_id=self.config['Relocation_ID'];return obj
 def install(self,namespace):
  attached=[]
  for name,obj in list(namespace.items()):
   if getattr(type(obj),'__name__','') in self.config['Supported_Consumer_Classes'] and callable(getattr(obj,'path',None)):
    self.bind(obj);attached.append(name)
  return attached
'''

class RelocatePhase5:
 def __init__(self,project,pins,notebooks,code,extra_active_json=(),folder_guides=()):
  self.root=Path(project);self.old=self.root/'05_source_folds_seeds_uncertainty';self.new=self.root/'17_source_folds_seeds_uncertainty';self.pins=pins;self.notebooks=[Path(p) for p in notebooks];self.extra=[Path(p) for p in extra_active_json];self.guides=[Path(p) for p in folder_guides];self.code=code;self.checks={};self.before={};self.staged=[];self.files=[];self.moved=False;self.released=False
  self.snapshots={};self.prior_failure_hashes={}
  self.id='RELOCATE_PHASE5_AUTOSAVE_REPAIR_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
  self.out=self.root/'14_step5_verification'/self.id;self.gov=self.root/'02_transfer_governance'/self.id
 def stage(self,name,fn,depends=()):
  try:
   bad=[d for d in depends if self.checks.get(d,{}).get('Status')!='PASS'];need(not bad,'Required checks not PASS: '+','.join(bad));v=fn();r={'Check_ID':name,'Status':'PASS','Observed':v,'At':utc()}
  except Exception as e:r={'Check_ID':name,'Status':'BLOCKED' if any(self.checks.get(d,{}).get('Status')!='PASS' for d in depends) else 'FAIL','Observed':{'Reason':str(e),'Traceback':traceback.format_exc()},'At':utc()}
  self.checks[name]=r
  # The destination-exists precondition leaves the filesystem untouched.
  if self.out.is_dir():
   atomic(self.out/'checks'/(name+'.json'),jb(r))
   if not self.released:self.report()
  print(name,r['Status'],r['Observed'].get('Reason',''),flush=True);return r
 def report(self):
  atomic(self.out/'Step5_Folder_Relocation_Verification.csv',cb([{'Check_ID':k,'Status':r['Status'],'Observed':json.dumps(r['Observed']),'Evidence_Path':str(self.out/'checks'/(k+'.json')),'Evidence_SHA256':sha(jb(r))} for k,r in self.checks.items()]))
 def inventory(self):
  need(not self.new.exists(),'STOP: destination already exists. Nothing moved; never merge or overwrite it.')
  need(self.old.is_dir() and not self.old.is_symlink(),'Exact source directory missing or is a symlink')
  need(self.root.resolve()==self.old.resolve().parent and self.root.resolve()==self.new.resolve().parent,'Rename targets must be the two exact sibling folders inside the project')
  for p in self.notebooks+self.extra+self.guides:need(p.is_file(),'Missing explicitly selected active file/guide: '+str(p))
  for p in self.guides:need(p.suffix.lower() in ['.md','.txt'],'Selected folder guide must be plaintext; original is never modified')
  need(self.notebooks,'Select at least one exact active notebook; no latest-notebook fallback')
  self.other_project_folders=[p.name for p in self.root.iterdir() if p.is_dir() and p.name!=self.old.name]
  self.out.mkdir(parents=True,exist_ok=False);self.gov.mkdir(parents=True,exist_ok=False);newfile(self.out/'relocate_phase5.py',self.code);self.started=utc();self.dirs=[]
  for parent,dirs,files in os.walk(self.old):
   for name in dirs:need(not (Path(parent)/name).is_symlink(),'Source symlink directory is unsupported; stop')
   self.dirs.append(Path(parent).relative_to(self.old).as_posix())
   for name in sorted(files):
    p=Path(parent)/name;need(not p.is_symlink(),'Source symlink file is unsupported; stop');rel=p.relative_to(self.old).as_posix();self.files.append({'Relative_Path':rel,'Old_Exact_Path':norm(p),'New_Exact_Path':norm(self.new/rel),'Bytes':p.stat().st_size,'SHA256':filehash(p)})
  need(self.files,'Source folder is empty; do not relocate missing evidence')
  self.files.sort(key=lambda r:r['Relative_Path']);self.byrel={r['Relative_Path']:r for r in self.files}
  for role,pin in self.pins.items():
   p=Path(pin['Path']);need(norm(p).startswith(norm(self.old)+'/'),'Pinned Phase5 source outside exact source folder');rel=p.relative_to(self.old).as_posix();need(rel in self.byrel and self.byrel[rel]['SHA256']==pin['SHA256'],'Existing Phase5 governing identity mismatch: '+role)
  for p in self.notebooks:
   b=p.read_bytes();h=sha(b);snapshot=self.out/'notebook_snapshots'/(h[:16]+'_'+p.name);newfile(snapshot,b);self.before[norm(p)]=h;self.snapshots[norm(p)]={'Bytes':b,'SHA256':h,'Source_Identity_SHA256':notebook_source_identity(b),'Snapshot_Path':norm(snapshot)}
  for p in self.extra+self.guides:self.before[norm(p)]=filehash(p)
  newfile(self.out/'Notebook_Snapshot_Identities.json',jb({p:{k:v for k,v in r.items() if k!='Bytes'} for p,r in self.snapshots.items()}))
  if getattr(self,'previous_failed_run',None):
   prior=Path(self.previous_failed_run);prior_gov=self.root/'02_transfer_governance'/prior.name
   original_inventory=prior/'Before_Move_File_Inventory.csv';need(original_inventory.is_file(),'Missing earlier successful source inventory; do not reset its evidence baseline')
   oldrows=list(csv.DictReader(io.StringIO(original_inventory.read_text(encoding='utf-8-sig'))));oldpins={r['Relative_Path']:(r['SHA256'],int(r['Bytes'])) for r in oldrows};currentpins={r['Relative_Path']:(r['SHA256'],int(r['Bytes'])) for r in self.files}
   need(oldpins==currentpins,'Phase5 source file set/content changed since the earlier successful inventory. Notebook autosave repair cannot bypass this conflict.')
   for directory in [prior,prior_gov]:
    need(directory.is_dir(),'Missing exact earlier failed transaction: '+str(directory))
    for p in directory.rglob('*'):
     if p.is_file():self.prior_failure_hashes[norm(p)]=filehash(p)
   newfile(self.out/'Previous_Failed_Transaction_Identities.json',jb({'Previous_Failed_Run':norm(prior),'Previous_Failed_Governance':norm(prior_gov),'Files':self.prior_failure_hashes,'Earlier_Source_Inventory_SHA256':filehash(original_inventory),'Phase5_Source_Inventory_Matches_Earlier_Successful_Check':True,'Repair':'Treat Colab output/UI autosaves separately from source edits; preserve earlier records unchanged. Preserve source evidence baseline from prior successful inventory.'}))
  newfile(self.out/'Before_Move_File_Inventory.csv',cb(self.files));newfile(self.out/'Before_Move_Directories.json',jb(self.dirs));newfile(self.out/'Selected_Active_Files.json',jb({'Notebooks':[norm(p) for p in self.notebooks],'Active_JSON_Configurations':[norm(p) for p in self.extra],'Existing_Folder_Guides':[norm(p) for p in self.guides],'Source_Identities':self.before}))
  return {'Source':norm(self.old),'Destination':norm(self.new),'Files':len(self.files),'Directories':len(self.dirs),'Bytes':sum(r['Bytes'] for r in self.files),'No_File_Content_Changes':True,'Inventory':str(self.out/'Before_Move_File_Inventory.csv')}
 def check_selected_inputs(self,stage):
  observed=[]
  for key,s in self.snapshots.items():
   need(filehash(s['Snapshot_Path'])==s['SHA256'],'Preserved notebook snapshot changed')
   b=Path(key).read_bytes();current=notebook_source_identity(b);need(current==s['Source_Identity_SHA256'],'Active notebook SOURCE CELLS changed during '+stage+': '+key+'. Output-only autosaves are allowed; source edits require a new transaction.')
   observed.append({'Notebook':key,'Snapshot_Path':s['Snapshot_Path'],'Snapshot_Raw_SHA256':s['SHA256'],'Current_Raw_SHA256':sha(b),'Source_Identity_SHA256':current,'Status':'SOURCE_MATCH','Change_Class':'IDENTICAL_BYTES' if sha(b)==s['SHA256'] else 'OUTPUT_EXECUTION_UI_OR_JSON_FORMATTING_ONLY'})
  for p in self.extra+self.guides:need(filehash(p)==self.before[norm(p)],'Selected configuration/guide changed during '+stage+': '+str(p))
  for p,h in self.prior_failure_hashes.items():need(filehash(p)==h,'Earlier failed relocation record changed: '+p)
  newfile(self.out/('Selected_Input_Check_'+stage+'_'+uuid.uuid4().hex[:6]+'.json'),jb(observed));return observed
 def hits(self,text):
  direct=text.count(self.old.name);embedded=0;decodes=[]
  try:strings=[n.value for n in ast.walk(ast.parse(text)) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
  except Exception:strings=[]
  for s in strings:
   if len(s)<256 or len(s)>16*1024*1024 or not re.fullmatch(r'[A-Za-z0-9+/=\r\n]+',s):continue
   try:
    b=base64.b64decode(s,validate=False)
    if b[:2]==b'\x1f\x8b':b=gzip.GzipFile(fileobj=io.BytesIO(b)).read(32*1024*1024+1)
    if len(b)>32*1024*1024:raise ValueError('Decoded source bundle exceeds safe scan limit')
    txt=b.decode('utf-8');n=txt.count(self.old.name)
    if n:embedded+=n;decodes.append(sha(b))
   except (UnicodeError,ValueError,OSError,EOFError):continue
  return direct,embedded,decodes
 def scan(self):
  self.check_selected_inputs('REFERENCE_SCAN')
  selected=set(self.before);candidates={norm(p):p for p in self.notebooks+self.extra+self.guides};prune={'cp','.git','node_modules','datasets','memberships'}
  for parent,dirs,files in os.walk(self.root):
   dirs[:]=[d for d in dirs if d not in prune and not (Path(parent)/d).is_symlink() and Path(parent)/d not in [self.out,self.gov,self.new]]
   for name in files:
    p=Path(parent)/name
    if p.suffix.lower() in ['.ipynb','.py','.json','.md','.txt'] and not p.is_symlink():candidates[norm(p)]=p
  need(len(candidates)<=10000,'Reference scan exceeds 10,000 code/control files; supply targeted scope before moving')
  references=[];scanrows=[]
  for key,p in sorted(candidates.items()):
   size=p.stat().st_size
   if size>48*1024*1024:
    need(key not in selected,'Selected active notebook/config too large for safe scan');scanrows.append({'File_Path':key,'Status':'SKIPPED_LARGE_HISTORICAL_TEXT','Bytes':size});continue
   b=self.snapshots[key]['Bytes'] if key in self.snapshots else p.read_bytes();h=sha(b);kind='SELECTED_ACTIVE_NOTEBOOK_SNAPSHOT' if p in self.notebooks else 'SELECTED_ACTIVE_JSON' if p in self.extra else 'SELECTED_FOLDER_GUIDE' if p in self.guides else 'HISTORICAL_OR_UNSELECTED_REFERENCE_ONLY'
   try:
    if p.suffix=='.ipynb':
     book=json.loads(b);parts=[('cell:'+str(i),''.join(c.get('source',[]))) for i,c in enumerate(book.get('cells',[]))]
    else:parts=[('file',b.decode('utf-8-sig'))]
    for location,text in parts:
     direct,embedded,decoded=self.hits(text)
     if direct or embedded:references.append({'File_Path':key,'File_SHA256':h,'Classification':kind,'Location':location,'Direct_Mentions':direct,'Embedded_Bundle_Mentions':embedded,'Decoded_Bundle_SHA256':json.dumps(decoded),'Action':'Versioned notebook gains path adapter; recorded source/code bundles preserved' if p in self.notebooks else 'Versioned active resolver/config view; recorded hashes preserved' if p in self.extra else 'Versioned guide update' if p in self.guides else 'Historical record unchanged; resolver translates recorded paths'})
    scanrows.append({'File_Path':key,'File_SHA256':h,'Status':'SCANNED_CODE_AND_EMBEDDED_BUNDLES','Bytes':size})
   except Exception as e:need(key not in selected,'Cannot inspect selected active file: '+str(e));scanrows.append({'File_Path':key,'Status':'UNREADABLE_HISTORICAL_TEXT','Reason':str(e)})
  self.references=references;newfile(self.out/'Old_Path_Reference_Register.csv',cb(references));newfile(self.out/'Reference_Scan_Coverage.csv',cb(scanrows))
  return {'Scanned_Text_Files':len(scanrows),'Reference_Entries':len(references),'Selected_Active_Reference_Entries':sum(r['Classification'].startswith('SELECTED_ACTIVE') for r in references),'Historical_Records_Rewritten':0,'Old_Paths_In_Embedded_Code':'Retained as provenance; new adapter handles physical lookup'}
 def stage_versions(self):
  need(not self.new.exists(),'Destination already exists; stop before staging or moving')
  self.check_selected_inputs('STAGE_ACTIVE_VERSIONS')
  self.configpath=self.gov/'Step5_Active_Path_Configuration.json';self.resolverpath=self.gov/'Step5_Path_Relocation_Resolver.py';self.activation=self.gov/'Relocation_Activation_Receipt.json'
  self.config={'Relocation_ID':self.id,'Prepared_UTC':utc(),'Old_Root':norm(self.old),'New_Root':norm(self.new),'Files':self.files,'Activation_Receipt':norm(self.activation),'Supported_Consumer_Classes':['MainTransfer','ReviewExisting','Prototype'],'Phase5_Evidence':[{'Role':role,'Recorded_Path':pin['Path'],'Resolved_Path':norm(self.new/Path(pin['Path']).relative_to(self.old)),'SHA256':pin['SHA256']} for role,pin in self.pins.items()],'Provenance_Rule':'Recorded paths, code/specification hashes and scientific identities stay unchanged; this versioned adapter changes only filesystem lookup.'}
  self.configbytes=jb(self.config);self.configsha=sha(self.configbytes);newfile(self.configpath,self.configbytes);self.resolverbytes=RESOLVER_CODE.encode();newfile(self.resolverpath,self.resolverbytes)
  loader='''# Path relocation adapter only: no model fitting or phase execution.
from pathlib import Path
import hashlib,types
STEP5_RELOCATION_CONFIG = __CONFIG_PATH__
STEP5_RELOCATION_CONFIG_SHA256 = __CONFIG_SHA__
STEP5_RELOCATION_MODULE_PATH = __MODULE_PATH__
STEP5_RELOCATION_MODULE_SHA256 = __MODULE_SHA__
_step5_bytes=Path(STEP5_RELOCATION_MODULE_PATH).read_bytes()
assert hashlib.sha256(_step5_bytes).hexdigest()==STEP5_RELOCATION_MODULE_SHA256
_step5_module=types.ModuleType('step5_verified_path_relocation')
exec(compile(_step5_bytes,STEP5_RELOCATION_MODULE_PATH,'exec'),_step5_module.__dict__)
STEP5_PATHS=_step5_module.RelocatedPaths(STEP5_RELOCATION_CONFIG,STEP5_RELOCATION_CONFIG_SHA256)
STEP5_RESOLVE_RECORDED_PATH=STEP5_PATHS.verified
STEP5_BIND_RELOCATION=STEP5_PATHS.install
print('Verified path relocation installed:',STEP5_PATHS.config['Relocation_ID'])
print('Attached existing objects:',STEP5_BIND_RELOCATION(globals()))
'''.replace('__CONFIG_PATH__',repr(norm(self.configpath))).replace('__CONFIG_SHA__',repr(self.configsha)).replace('__MODULE_PATH__',repr(norm(self.resolverpath))).replace('__MODULE_SHA__',repr(sha(self.resolverbytes)))
  # Replace exact placeholder tokens, never scientific code or bundle strings.
  ast.parse(loader);self.loader=loader;provenance=[];hooks=0
  def cell(kind,text):
   c={'cell_type':kind,'id':uuid.uuid4().hex[:8],'metadata':{'step5_path_relocation':self.id},'source':text.splitlines(True)}
   if kind=='code':ast.parse(text);c.update(execution_count=None,outputs=[])
   return c
  for original in self.notebooks:
   b=self.snapshots[norm(original)]['Bytes'];need(sha(b)==self.before[norm(original)],'Preserved notebook snapshot changed');book=json.loads(b);need(book.get('nbformat')==4,'Expected nbformat4 notebook');prior=book['cells'];newcells=[cell('markdown','## Active path relocation — verified Phase 5 evidence location\nRun the next adapter cell before using active workflow cells. Original recorded paths and embedded code hashes remain provenance. New consumers must use STEP5_RESOLVE_RECORDED_PATH. Do not Run all historical phases.\n'),cell('code',loader)]
   for i,c in enumerate(prior):
    newcells.append(c)
    if c['cell_type']!='code':continue
    text=''.join(c['source']);targets=[]
    try:
     tree=ast.parse(text)
     for n in ast.walk(tree):
      if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr in self.config['Supported_Consumer_Classes']:
       need(not any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr in ['preflight','execute','stage','fit'] for x in ast.walk(tree)),'Initializer and execution share a cell; separate them before relocation: '+str(original)+' cell '+str(i));targets.extend(t.id for t in n.targets if isinstance(t,ast.Name))
    except SyntaxError:pass  # Colab shell/magic cells are preserved unchanged.
    if targets:
     newcells.append(cell('code',"# Attach path lookup only; do not fit or rerun any phase.\nprint('Relocation hooks:', STEP5_BIND_RELOCATION(globals()))\n"));hooks+=1
    provenance.append({'Original_Notebook':norm(original),'Original_Notebook_SHA256':sha(b),'Original_Cell_Index':i,'Original_Cell_ID':c.get('id',''),'Original_Source_SHA256':sha(text.encode()),'Copied_Source_SHA256':sha(text.encode()),'Embedded_Code_Changed':False,'Added_Consumer_Path_Hook':','.join(targets)})
   book['cells']=newcells;copied=[c for c in newcells if c.get('metadata',{}).get('step5_path_relocation')!=self.id];need(copied==prior,'Original notebook cells changed during versioning')
   target=self.root/'00_notebooks'/(original.stem+'_PathRelocated_'+self.id+'.ipynb');self.staged.append({'Original':norm(original),'New':norm(target),'Bytes':(json.dumps(book,indent=1,ensure_ascii=False)+'\n').encode()})
  for original in self.extra:
   b=original.read_bytes();need(sha(b)==self.before[norm(original)],'Selected active configuration changed');data=json.loads(b);target=self.gov/(original.stem+'_Relocated_Active_View.json')
   view={'Original_Configuration':{'Exact_Path':norm(original),'SHA256':sha(b)},'Original_Configuration_Content_Unchanged':data,'Path_Relocation_Configuration':{'Path':norm(self.configpath),'SHA256':self.configsha},'Usage':'Load original recorded configuration; resolve file access through the verified relocation adapter. Do not replace scientific identity hashes.'};self.staged.append({'Original':norm(original),'New':norm(target),'Bytes':jb(view)})
  for item in self.staged:newfile(item['New'],item['Bytes']);item['SHA256']=sha(item.pop('Bytes'))
  if hooks==0:
   candidates=[]
   for directory in [self.root/'00_notebooks',self.notebooks[0].parent]:
    if directory.is_dir():candidates.extend(norm(p) for p in directory.glob('Step5_Transfer_Development*.ipynb'))
   raise ValueError('No supported active workflow initializer found; NO MOVE performed. Set ACTIVE_NOTEBOOKS to the actual current working notebook, not its installer-only original. Exact available candidates: '+json.dumps(sorted(set(candidates))))
  self.hooks=hooks;newfile(self.out/'Active_Notebook_Code_Provenance.csv',cb(provenance));newfile(self.out/'Versioned_Active_Files.json',jb(self.staged))
  return {'Versioned_Active_Files':self.staged,'Path_Hooks':hooks,'Original_Code_Cells_And_Outputs_Changed':False,'Frozen_And_Executed_Module_Bytes_Changed':False,'Active_Config':norm(self.configpath),'Config_SHA256':self.configsha,'Activation':'Blocked until post-move verification passes'}
 def move(self):
  need(not self.new.exists(),'STOP: destination already exists. Do not merge or rerun the move cell. If this run already moved it, continue with verification only.')
  need(self.old.is_dir(),'Exact old folder is missing');need(self.old.resolve().parent==self.new.resolve().parent==self.root.resolve(),'Unsafe rename targets')
  observed=[];observed_dirs=[]
  for parent,dirs,files in os.walk(self.old):
   observed_dirs.append(Path(parent).relative_to(self.old).as_posix())
   for name in files:observed.append((Path(parent)/name).relative_to(self.old).as_posix())
  need(set(observed)==set(self.byrel) and set(observed_dirs)==set(self.dirs),'Source file/directory set changed since inventory')
  for r in self.files:need(filehash(r['Old_Exact_Path'])==r['SHA256'],'Source file changed before rename: '+r['Relative_Path'])
  self.check_selected_inputs('BEFORE_RENAME')
  newfile(self.out/'Rename_Intent.json',jb({'Old_Path':norm(self.old),'New_Path':norm(self.new),'At':utc(),'Only_Folder_To_Rename':self.old.name,'Inventory_SHA256':filehash(self.out/'Before_Move_File_Inventory.csv')}))
  os.rename(self.old,self.new);self.moved=True
  newfile(self.out/'Rename_Observed.json',jb({'Old_Path_Exists':self.old.exists(),'New_Path_Exists':self.new.is_dir(),'At':utc(),'Methods_Changed':False,'Training_Executed':False}))
  return {'Renamed':norm(self.old)+' -> '+norm(self.new),'Other_Folders_Renumbered':0,'File_Content_Changes':0}
 def verify(self):
  need(self.moved and self.new.is_dir() and not self.old.exists(),'This run must have completed the exact rename before verification')
  for name in self.other_project_folders:need((self.root/name).is_dir(),'An unrelated original project folder is no longer at its original path: '+name)
  actual=[];dirs=[];result=[]
  for parent,ds,fs in os.walk(self.new):
   dirs.append(Path(parent).relative_to(self.new).as_posix())
   for name in fs:actual.append((Path(parent)/name).relative_to(self.new).as_posix())
  need(set(actual)==set(self.byrel) and set(dirs)==set(self.dirs),'Post-move file/directory set differs')
  for r in self.files:
   p=Path(r['New_Exact_Path']);h=filehash(p);result.append({**r,'Observed_After_Move_SHA256':h,'Observed_Bytes':p.stat().st_size,'Status':'MATCH' if h==r['SHA256'] and p.stat().st_size==r['Bytes'] else 'FAIL'})
  newfile(self.out/'After_Move_File_Verification.csv',cb(result));need(all(r['Status']=='MATCH' for r in result),'Moved content hash mismatch; do not release active configuration')
  self.check_selected_inputs('AFTER_RENAME')
  module=types.ModuleType('step5_relocation_verification');exec(compile(self.resolverbytes,'Step5_Path_Relocation_Resolver.py','exec'),module.__dict__);resolver=module.RelocatedPaths(self.configpath,self.configsha,require_release=False);evidence=[]
  for role,pin in self.pins.items():
   p=resolver.verified(pin['Path'],pin['SHA256']);evidence.append({'Role':role,'Recorded_Historical_Path':pin['Path'],'Resolved_Current_Path':norm(p),'Recorded_SHA256':pin['SHA256'],'Observed_SHA256':filehash(p),'Status':'MATCH'})
   if role=='P5_BINDING':need(json.loads(p.read_bytes())['Status']=='VERIFIED_PHASE5_IMPLEMENTATION','Phase5 implementation binding not verified')
   if role=='P5_SUMMARY':need(json.loads(p.read_bytes())['Phase5_Status']=='COMPLETE_PRETRAINING_VERIFICATION','Phase5 evidence not complete')
   if role=='P5_REPORT':need(all(r['Status']=='PASS' for r in csv.DictReader(io.StringIO(p.read_text(encoding='utf-8-sig')))),'Existing Phase5 report includes non-PASS check')
  # Exercise the same .path(recorded_path) interface as active Phase7 readers.
  Consumer=type('MainTransfer',(),{'path':lambda obj,p:Path(p)});consumer=Consumer();resolver.bind(consumer)
  for pin in self.pins.values():need(norm(consumer.path(pin['Path']))==norm(resolver.verified(pin['Path'],pin['SHA256'])),'Consumer path binding did not resolve Phase5 evidence')
  for item in self.staged:
   need(filehash(item['New'])==item['SHA256'],'Versioned active copy changed before release')
   if item['New'].endswith('.ipynb'):
    book=json.loads(Path(item['New']).read_bytes())
    for c in book['cells']:
     if c.get('metadata',{}).get('step5_path_relocation')==self.id and c['cell_type']=='code':ast.parse(''.join(c['source']))
  newfile(self.out/'Active_Workflow_Phase5_Resolution_Test.csv',cb(evidence));self.resolver=resolver
  return {'All_Moved_File_Hashes_Preserved':len(result),'Original_Notebook_Source_Identities_Preserved':len(self.snapshots),'Strict_Config_And_Guide_Hashes_Preserved':len(self.extra)+len(self.guides),'Earlier_Failed_Transaction_Files_Unchanged':len(self.prior_failure_hashes),'Exact_Phase5_Evidence_Resolved':len(evidence),'Consumer_Interface_Test':'MainTransfer-style .path interface with original pinned paths and hashes; no phase executed','Code_Provenance':'Baseline notebook bytes snapshotted; source cells and executed modules unchanged. Output/UI autosaves tracked separately. Adapter separately hashed.'}
 def release(self):
  required=['BEFORE_MOVE_INVENTORY','REFERENCE_SCAN','STAGE_ACTIVE_VERSIONS','RENAME_ONE_FOLDER','POST_MOVE_VERIFICATION'];need(all(self.checks.get(k,{}).get('Status')=='PASS' for k in required),'Mandatory relocation checks incomplete; activation blocked')
  self.report();report=self.out/'Step5_Folder_Relocation_Verification.csv'
  relocation={'Relocation_ID':self.id,'Dated_UTC':utc(),'Old_Path':norm(self.old),'New_Path':norm(self.new),'Files':self.files,'Active_Path_Config':{'Path':norm(self.configpath),'SHA256':self.configsha},'Historical_Records':'Original file bytes and hashes retained. Old recorded paths remain provenance and resolve through the active adapter.','Versioned_Active_Files':self.staged,'Code_Provenance_Report':{'Path':norm(self.out/'Active_Notebook_Code_Provenance.csv'),'SHA256':filehash(self.out/'Active_Notebook_Code_Provenance.csv')},'Methods_Changed':False,'Models_Trained':0,'Other_Folders_Renumbered':0}
  self.relocation=self.gov/'Step5_Folder_Relocation_Record.json';newfile(self.relocation,jb(relocation))
  change={'Change_ID':self.id,'Date_UTC':utc(),'Change_Type':'Filesystem relocation only','Old_Path':norm(self.old),'New_Path':norm(self.new),'Affected_Files':len(self.files),'Original_File_Hashes_Preserved':True,'Frozen_Records_Modified':False,'Scientific_Methods_Changed':False,'Model_Fitting_Executed':False,'Other_Folders_Renumbered':0,'Relocation_Record':norm(self.relocation),'Relocation_Record_SHA256':filehash(self.relocation),'Verification_Report':norm(report),'Active_Configuration':norm(self.configpath),'Versioned_Notebooks':json.dumps([r['New'] for r in self.staged if r['New'].endswith('.ipynb')])}
  self.change=self.root/'16_change_log'/('Step5_Change_and_Deviation_Register_'+self.id+'.csv');newfile(self.change,cb([change]));newfile(self.gov/'Step5_Relocation_Change_Record.csv',cb([change]))
  lines=['# Step 5 project folder guide — '+self.id,'','Dated UTC: '+utc(),'', 'Only this folder was renamed:','', '`'+self.old.name+'` → `'+self.new.name+'`','', 'All other folder numbers and methods remain unchanged. Frozen historical paths are preserved as provenance. Use the verified path adapter rather than editing old records.','', 'Active path configuration: `'+norm(self.configpath)+'`', 'Relocation record: `'+norm(self.relocation)+'`','', '## Active notebook versions','']
  lines += ['- `'+r['New']+'`' for r in self.staged if r['New'].endswith('.ipynb')]
  lines += ['', 'Execute the first relocation adapter cell before later active workflow cells. Hooks are inserted after supported reader initializers; original notebook cells and embedded code bundles are unchanged. Do not Run all historical phases. New code should resolve recorded file references through STEP5_RESOLVE_RECORDED_PATH(path, expected_sha256).','', '## Current folder names','']+[ '- `'+p.name+'`' for p in sorted(self.root.iterdir(),key=lambda p:p.name) if p.is_dir()]
  for p in self.guides:
   b=p.read_bytes();need(p.suffix.lower() in ['.md','.txt'],'Selected guide must be plaintext; original left unchanged');text=b.decode('utf-8-sig').replace(norm(self.old),norm(self.new)).replace('`'+self.old.name+'`','`'+self.new.name+'`');lines+=['','## Versioned continuation of '+norm(p),'','Original SHA-256: `'+sha(b)+'`','',text]
  self.guide=self.root/('Step5_Project_Folder_Guide_'+self.id+'.md');newfile(self.guide,('\n'.join(lines)+'\n').encode())
  # Activation is the last commit, after documentation is present and verified.
  newfile(self.activation,jb({'Status':'VERIFIED_RELOCATION','Relocation_ID':self.id,'At':utc(),'Active_Config_Path':norm(self.configpath),'Active_Config_SHA256':self.configsha,'Verification_Report':{'Path':norm(report),'SHA256':filehash(report)},'Old_Root':norm(self.old),'New_Root':norm(self.new),'Scientific_Methods_Changed':False,'Training_Executed':False,'Relocation_Record':{'Path':norm(self.relocation),'SHA256':filehash(self.relocation)},'Change_Log':{'Path':norm(self.change),'SHA256':filehash(self.change)},'Folder_Guide':{'Path':norm(self.guide),'SHA256':filehash(self.guide)}}))
  module=types.ModuleType('step5_relocation_release_test');exec(compile(self.resolverbytes,'resolver','exec'),module.__dict__);active=module.RelocatedPaths(self.configpath,self.configsha)
  for pin in self.pins.values():active.verified(pin['Path'],pin['SHA256'])
  self.active=active;self.released=True
  return {'Activation':norm(self.activation),'Relocation_Record':norm(self.relocation),'Versioned_Change_Log':norm(self.change),'Versioned_Folder_Guide':norm(self.guide),'Versioned_Active_Notebooks':[r['New'] for r in self.staged if r['New'].endswith('.ipynb')],'Originals_Overwritten':False}
 def install_current_workflow(self,namespace):
  need(self.released,'Cannot attach an unreleased relocation adapter')
  attached=self.active.install(namespace);namespace['STEP5_PATHS']=self.active;namespace['STEP5_RESOLVE_RECORDED_PATH']=self.active.verified;namespace['STEP5_BIND_RELOCATION']=self.active.install
  newfile(self.gov/('Current_Runtime_Path_Attachments_'+uuid.uuid4().hex[:6]+'.json'),jb({'Relocation_ID':self.id,'At':utc(),'Attached_Existing_Reader_Objects':attached,'Active_Config_SHA256':self.configsha,'Resolver_Code_SHA256':sha(self.resolverbytes),'Model_Execution':False}))
  return attached
 def finish(self):
  if not self.out.is_dir():print('STOPPED before inventory: no move or output files created.');return None
  final=self.out/'Final_Relocation_Review_Receipt.json'
  if final.is_file():
   receipt=json.loads(final.read_bytes());need(filehash(receipt['ZIP_Path'])==receipt['ZIP_SHA256'],'Completed relocation review ZIP changed');print(json.dumps(receipt,indent=2));return Path(receipt['ZIP_Path'])
  # Do not rewrite the activation-pinned report after release.
  if not self.released:self.report()
  summary={'Relocation_ID':self.id,'Relocation_Complete':self.released,'Old_Path':norm(self.old),'New_Path':norm(self.new),'Old_Path_Exists':self.old.exists(),'New_Path_Exists':self.new.exists(),'Checks':{k:r['Status'] for k,r in self.checks.items()},'Moved_By_This_Run':self.moved,'Active_Files':self.staged,'Methods_Changed':False,'Models_Trained':0,'Other_Folders_Renumbered':0,'Failure_Recovery':'If the rename already happened but verification failed, preserve both evidence and this transaction folder. Do not rerun move or recreate the old folder. Use the saved inventory to verify the exact destination before releasing references.','Output_Folder':norm(self.out)}
  atomic(self.out/'Relocation_Run_Summary.json',jb(summary));package=self.out/(self.id+'_Review.zip');entries=[]
  with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED) as z:
   for category,paths in [('verification',list(self.out.glob('*.csv'))+list(self.out.glob('*.json'))+list((self.out/'checks').glob('*.json'))),('governance',list(self.gov.glob('*.json'))+list(self.gov.glob('*.py'))+list(self.gov.glob('*.csv'))),('documentation',[p for p in [getattr(self,'guide',None),getattr(self,'change',None)] if p])]:
    for p in paths:
     arc=category+'/'+('checks/' if p.parent.name=='checks' else '')+p.name;b=p.read_bytes();z.writestr(arc,b);entries.append({'Archive_Path':arc,'Exact_Path':norm(p),'SHA256':sha(b)})
   z.writestr('Review_Member_Manifest.json',jb({'Members':entries,'Excluded':'Original/moved Phase5 evidence files and notebook outputs stay in Drive; inventories and exact paths/hashes are included.'}))
  with zipfile.ZipFile(package) as z:
   need(z.testzip() is None,'Review archive CRC error')
   for e in entries:need(sha(z.read(e['Archive_Path']))==e['SHA256'],'Review archive member identity mismatch')
  receipt={'Relocation_ID':self.id,'Relocation_Complete':self.released,'ZIP_Path':norm(package),'ZIP_SHA256':filehash(package),'Summary_Path':norm(self.out/'Relocation_Run_Summary.json'),'Summary_SHA256':filehash(self.out/'Relocation_Run_Summary.json')}
  if self.released:newfile(final,jb(receipt))
  print(json.dumps(summary,indent=2));print('Review ZIP:',package,'SHA256:',filehash(package));print('No training or later phase executed.');return package
