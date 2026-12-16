"""Versioned parallel I/O verifier. Original v7 modules/config and scientific methods unchanged."""
from s12_evidence import *
from concurrent.futures import ThreadPoolExecutor
import threading
from s12_path_aliases import REGISTRY


def process_identity(pid):
 try:
  stat=Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()
  if stat[0]=='Z':return None
  return {'PID':pid,'Start':stat[19],'Boot':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (FileNotFoundError,ProcessLookupError,PermissionError):return None


def read_verified_file(p,keep=False):
 path=Path(p['Path']);before=path.stat();h=hashlib.sha256();parts=[];size=0
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):
   h.update(block);size+=len(block)
   if keep:parts.append(block)
 after=path.stat();need(before.st_size==after.st_size==size and before.st_mtime_ns==after.st_mtime_ns,'File changed while being read '+str(path));need(h.hexdigest()==p['SHA256'],'SHA256 mismatch '+str(path))
 return {'Bytes':size,'SHA256':h.hexdigest(),'Content':b''.join(parts) if keep else None}


def bounded_map(pool,fn,values,batch=16):
 for offset in range(0,len(values),batch):
  yield from pool.map(fn,values[offset:offset+batch])


def load_chunk(p,expected):
 c=json.loads(gzip.decompress(read(p) if 'SHA256' in p else Path(p['Path']).read_bytes()));need(c['Configuration_SHA256']==expected,'Ledger configuration mismatch '+p['Path']);need(isinstance(c['Verified'],list) and isinstance(c['Discovered'],list),'Invalid ledger schema '+p['Path']);return c


class ExactResolver:
 def __init__(self,o):
  self.o=o;self.memo={};self.history=set();self.relocation=None;self.leaves=set()
  if o.cfg.get('Checkpoint_History_Policy'):
   policy=obj(o.cfg['Checkpoint_History_Policy'])
   for e in policy['Entries']:
    p=e['Historical']['Recorded_Checkpoint'];self.history.add((e['Parent_Audit']['Path'],p['Path'],p['SHA256'],e['Field'],str(e['Historical_Index'])))
  if o.cfg.get('Phase5_Relocation_Alias_Receipt'):
   self.relocation=obj(o.cfg['Phase5_Relocation_Alias_Receipt']);p=self.relocation
   need(p['Old_Root']=='/content/drive/MyDrive/Step5_Project/05_source_folds_seeds_uncertainty' and p['New_Root']=='/content/drive/MyDrive/Step5_Project/17_source_folds_seeds_uncertainty','Unexpected relocation roots')
   rp=p['Relocation_Record'];need(rp['SHA256']=='fbb9d06f995b01d133cc25747d722aca770e9a12917368b3183ac7896d07a604','Unexpected relocation authority');r=obj(rp);expected={x['Old_Exact_Path']:{'Path':x['New_Exact_Path'],'SHA256':x['SHA256']} for x in r['Files']};need(expected==p['Mapping'] and len(expected)==len(r['Files']),'Relocation policy differs from released per-file table')
   self.leaves={(x['Path'],x['SHA256']) for x in p['Historical_Activation_And_Config']}
  self.windows={}
  for a in o.cfg.get('Evidence_Path_Aliases',[]):
   p=a['Recorded_Reference'];r=REGISTRY.get(p['Path']);need(r and r['SHA256']==p['SHA256']==a['Drive_Target']['SHA256'],'Unregistered Windows evidence mapping')
   expected=o.root/'01_governance/S2_SCIENTIFIC_20261118T205950887139Z_6116e6ba/selected_sources'/r['Name'] if r['Kind']=='S2_SELECTED_SOURCE' else o.out/'historical_draft_snapshots'/r['Name'];need(Path(a['Drive_Target']['Path'])==expected,'Unexpected Windows alias destination');self.windows[(p['Path'],p['SHA256'])]=a['Drive_Target']
  self.runtime={}
  for a in o.cfg.get('Runtime_Module_Aliases',[]):
   p=a['Original_Module'];q=a['Drive_Copy'];need(a['Source_Environment_Check']['SHA256']=='d965b3ef87b8fd20fcd9268552f1c8028f3e786a5709fd7d1bfcc12062b362bb' and q['SHA256']==p['SHA256'] and Path(q['Path']).is_relative_to(o.out/'runtime_modules'),'Unapproved runtime mapping');self.runtime[(p['Path'],p['SHA256'])]=q
 def historical(self,role,p,parent):
  parts=role.rsplit('/',3)
  return len(parts)>=3 and parts[-1]=='Checkpoint' and (parent,p['Path'],p['SHA256'],parts[-3],parts[-2]) in self.history
 def resolve(self,p):
  key=(p['Path'],p['SHA256'])
  if key in self.memo:return self.memo[key]
  q={'Path':p['Path'],'SHA256':p['SHA256']}
  if self.relocation and q['Path'].startswith(self.relocation['Old_Root']+'/'):
   target=self.relocation['Mapping'].get(q['Path']);need(target is not None and target['SHA256']==q['SHA256'] and target['Path']==self.relocation['New_Root']+q['Path'][len(self.relocation['Old_Root']):],'Unregistered/hash-conflicting relocation '+q['Path']);q={'Path':target['Path'],'SHA256':target['SHA256']}
  if not q['Path'].startswith('/content/drive/MyDrive/'):
   target=self.windows.get((q['Path'],q['SHA256'])) or self.runtime.get((q['Path'],q['SHA256']));need(target is not None,'Unmapped non-Drive evidence '+q['Path']);q={'Path':target['Path'],'SHA256':target['SHA256']}
  self.memo[key]=q;return q
 def leaf(self,p):return (p['Path'],p['SHA256']) in self.leaves


def parallel_graph(o,request):
 s=o.state();binding=request['Verifier_Addendum'];engine=obj(binding['Binding']);need(engine['Original_Configuration']==o.config,'Verifier addendum/configuration mismatch');need(engine['Engine_Code']==binding['Code'],'Verifier engine binding differs');read(binding['Code']);workers=request.get('Workers',8);need(type(workers) is int and 1<=workers<=8,'Workers must be1..8');limit=request.get('Max_Files');need(limit is None or type(limit) is int and limit>0,'Invalid bounded file count')
 resolver=ExactResolver(o);known={};done={};cache={};newedges=[];started=time.monotonic()
 def add(role,p,parent=''):
  if resolver.historical(role,p,parent):return None
  q=resolver.resolve(p);key=q['Path'];v={**q,'Role':role,'Referenced_By':parent}
  need(key not in known or known[key]['SHA256']==q['SHA256'],'Conflicting expected hashes for '+key)
  if key not in known:known[key]=v;return v
 roots={**s['Roots']}
 for key,role in [('Runtime_Module_Alias_Receipt','S12_RUNTIME_ALIAS_RECEIPT'),('Checkpoint_History_Policy','S12_CHECKPOINT_HISTORY_POLICY'),('Checkpoint_History_Crosswalk','S12_CHECKPOINT_HISTORY_CROSSWALK'),('Evidence_Path_Alias_Receipt','S12_WINDOWS_ALIAS_RECEIPT'),('Evidence_Path_Alias_Crosswalk','S12_WINDOWS_ALIAS_CROSSWALK'),('Prior_Verification_Ledger_Receipt','S12_LEDGER_IMPORT_RECEIPT'),('Phase5_Relocation_Alias_Receipt','S12_PHASE5_RELOCATION_RECEIPT'),('Phase5_Relocation_Crosswalk','S12_PHASE5_RELOCATION_CROSSWALK')]:
  if o.cfg.get(key):roots[role]=o.cfg[key]
 for role,root in sorted(roots.items()):
  for r,p in pins(root,role):add(r,p)
 ledger=o.out/'integrity_ledger';paths=sorted(ledger.glob('*.json.gz'));need(paths and [p.name for p in paths]==[f'{i:06d}.json.gz' for i in range(len(paths))],'Existing contiguous v7 ledger required; never silently restart')
 print('Replaying',len(paths),'saved ledger chunks with bounded parallel reads; completed file bytes are NOT rehashed.',flush=True)
 with ThreadPoolExecutor(max_workers=min(workers,4)) as pool:
  for i,c in enumerate(bounded_map(pool,lambda p:load_chunk({'Path':str(p)},o.identity),paths),1):
   for r in c['Discovered']:add(r['Role'],r,r.get('Referenced_By',''))
   for r in c['Verified']:
    q=resolver.resolve(r);key=q['Path']
    if key not in known:add(r['Role'],q,r.get('Referenced_By',''))
    need(known[key]['SHA256']==q['SHA256'],'Committed observation conflicts with expected hash '+key);done[key]={**r,'Path':key}
   if i%50==0:print('Ledger chunks restored',i,'/',len(paths),'| committed files',len(done),flush=True)
 seq=len(paths)
 prior=o.cfg.get('Prior_Verification_Ledger')
 if prior:
  pc=obj(prior['Configuration']);need(pc['Run_ID']==prior.get('Expected_Predecessor_Run_ID','S12_FINAL_20261124_v5_journalhistory'),'Wrong prior ledger run')
  with ThreadPoolExecutor(max_workers=min(workers,4)) as pool:
   for cp,c in zip(prior['Chunks'],bounded_map(pool,lambda p:load_chunk(p,prior['Configuration']['SHA256']),prior['Chunks'])):
    for r in c['Discovered']:
     v=add(r['Role'],r,r.get('Referenced_By',''))
     if v:newedges.append(v)
    for r in c['Verified']:
     q=resolver.resolve(r);key=q['Path']
     if key not in known:
      v=add(r['Role'],q,r.get('Referenced_By',''))
      if v:newedges.append(v)
     need(known[key]['SHA256']==q['SHA256'],'Prior observation identity conflict '+key);cache[key]={**r,'Original_Observation_Chunk':cp}
 # New verifier code, binding and request are themselves hashed release dependencies.
 for role,p in [('PARALLEL_VERIFIER_CODE',binding['Code']),('PARALLEL_VERIFIER_BINDING',binding['Binding']),('PARALLEL_VERIFIER_REQUEST',o.request_pin)]:
  v=add(role,p)
  if v:newedges.append(v)
 queue=deque(k for k in known if k not in done);processed=[];discovered=newedges;new=0;failure=None;reused=len(done);reads=0
 def flush():
  nonlocal seq,processed,discovered
  if processed or discovered:
   put(ledger/f'{seq:06d}.json.gz',gzip.compress(jb({'Configuration_SHA256':o.identity,'Verified':processed,'Discovered':discovered,'Verification_Engine':binding}),mtime=0));seq+=1;processed=[];discovered=[]
 flush()
 print('RESTORED COMMITTED FILES:',reused,'| pending:',len(queue),'| read workers:',workers,'| new model fits:0',flush=True)
 def keep_content(p):
  return p['Path'] not in cache and ((Path(p['Path']).suffix.lower()=='.json' and not resolver.leaf(p) and not ('/Step5_Project/' in p['Path'] and 'Completion_Receipt' in Path(p['Path']).name)) or Path(p['Path']).name in ['S9_Comparison_Source_Bindings.csv','Candidate_Fold_Results.csv'])
 try:
  with ThreadPoolExecutor(max_workers=workers) as pool:
   while queue and (limit is None or new<limit):
    count=min(64,len(queue),limit-new if limit is not None else 64);batch=[queue.popleft() for _ in range(count)];futures=[pool.submit(read_verified_file,known[k],keep_content(known[k])) for k in batch]
    for key,future in zip(batch,futures):
     p=known[key]
     try:
      q=future.result();reads+=1;priorrecord=cache.get(key);body=q['Content']
      if priorrecord is not None:need(priorrecord['SHA256']==q['SHA256'] and int(priorrecord['Bytes'])==q['Bytes'],'Prior observed bytes differ '+key)
      elif body is not None and Path(key).suffix.lower()=='.json':
       v=json.loads(body);candidates=list(pins(v,p['Role']))
       if Path(key).name=='COMMIT.json' and isinstance(v.get('Members'),dict):
        need(v.get('Status') in [None,'COMMITTED','COMPLETE','PASS'],'Checkpoint commit not successful '+key)
        for name,m in v['Members'].items():need(safe(name),'Unsafe checkpoint member');candidates.append(('CHECKPOINT_PAYLOAD',{'Path':str(Path(key).parent/name),'SHA256':m['SHA256']}))
       for role,child in candidates:
        if child['Path']==key or '/synthetic_checkpoints/' in child['Path'] or '/corrupt/' in child['Path']:continue
        r=add(role,child,key)
        if r:discovered.append(r);queue.append(r['Path'])
      elif body is not None and Path(key).name in ['S9_Comparison_Source_Bindings.csv','Candidate_Fold_Results.csv']:
       for row in rows(body):
        child=json.loads(row['Checkpoint']) if Path(key).name=='Candidate_Fold_Results.csv' else {'Path':row['Path'],'SHA256':row['SHA256']};r=add('S9_BOUND_'+row.get('Role',''),child,key)
        if r:discovered.append(r);queue.append(r['Path'])
      record={**p,'Bytes':q['Bytes'],'Verified_At_UTC':datetime.now(timezone.utc).isoformat(),'Verification_Engine':binding['Code'],**({'Original_Verified_At_UTC':priorrecord['Verified_At_UTC'],'Original_Observation_Chunk':priorrecord['Original_Observation_Chunk'],'Reuse_Condition':'FRESH_EXACT_SHA256_AND_SIZE_MATCH; previously discovered edges replayed'} if priorrecord is not None else {})};done[key]=record;processed.append(record);new+=1
     except Exception as error:
      failure={'Path':key,'Expected_SHA256':p['SHA256'],'Reason':str(error)}
      for f in futures:f.cancel()
      break
    flush()
    elapsed=max(time.monotonic()-started,.001);print('S12 parallel verified',len(done),'| pending',len(queue),'| new this launch',new,'| elapsed %.1f min'%(elapsed/60),'| current file hashes unchanged',flush=True)
    if failure:break
 except BaseException:
  flush();raise
 result={'Analysis_Label':LABEL,'Complete':not failure and len(done)==len(known),'Verified_Files':len(done),'Required_Files_Discovered':len(known),'Remaining':len(known)-len(done),'Blocker':failure,'No_Fitting_Or_Deserialization':True,'Verification_Engine':binding,'Workers':workers,'Committed_Observations_Reused':reused,'New_Files_Verified':new,'Current_Reads':reads,'Prior_Observation_Timestamps_Preserved':True,'Scope_And_Expected_Hashes_Changed':False}
 save(o.out/'integrity_status'/('Parallel_Status_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),result)
 if failure:o.mark('S12_DEPENDENCIES','FAIL',result,failure['Reason']);raise ValueError(json.dumps(failure))
 if result['Complete']:
  dep=table(o.out/'S12_Verified_Restricted_Dependency_Manifest.csv',[{k:v for k,v in r.items() if k!='Verified_At_UTC'} for r in sorted(done.values(),key=lambda r:r['Path'])]);result['Manifest']=dep
  # This original filename should not exist without its successful gate; never overwrite an existing record.
  save(o.out/'S12_Dependency_Completion.json',result);o.mark('S12_DEPENDENCIES','PASS',result)
 return result


def main(request_path):
 request_path=Path(request_path);request=obj(pin(request_path));cfg=request['Configuration'];out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];need(cfg['Run_ID']=='S12_FINAL_20261124_v7_phase5relocation','This addendum resumes exact v7 only');who=process_identity(os.getpid());need(who,'Linux process identity unavailable');lock=out/'S12_Exclusive_Worker.json';record={**who,'Mode':'dependencies','Request':pin(request_path),'Verifier_Addendum':request['Verifier_Addendum']}
 if lock.exists():
  old=obj(pin(lock));live=process_identity(old['PID']);need(live is None or any(live[k]!=old[k] for k in ['Start','Boot']),'A verifier is still active; no duplicate launched');put(out/'expired_locks'/('parallel_'+hb(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x') as f:json.dump(record,f)
 owner=None
 try:
  need(hb(Path(__file__).read_bytes())==request['Verifier_Addendum']['Code']['SHA256'],'Executing parallel verifier differs from its bound code')
  for name,p in cfg['Code'].items():read(p);need(hb(Path(__file__).with_name(name).read_bytes())==p['SHA256'],'Original v7 code changed '+name)
  owner=Final(cfg);owner.request_pin=pin(request_path);owner.require('S12_AUTHORITY','S12_REQUIREMENTS','S12_COVERAGE')
  if 'S12_DEPENDENCIES' in owner.checks and obj(owner.checks['S12_DEPENDENCIES'])['Status']=='PASS':
   result=obj(owner.checks['S12_DEPENDENCIES'])['Observed'];complete=True
  else:result=parallel_graph(owner,request);complete=result['Complete']
  save(request['Response'],{'Analysis_Label':LABEL,'Mode':'dependencies','Completed':complete,'Result':result,'New_Model_Fits':0,'Step6':'NOT STARTED'});return 0
 except BaseException as error:
  failure={'Analysis_Label':LABEL,'Status':'FAIL','Reason':str(error),'Traceback':traceback.format_exc(),'New_Model_Fits':0,'Completion_Claimed':False};save(request_path.with_name('Failure.json'),failure);print('PARALLEL VERIFICATION STOP:',str(error),flush=True);return 1
 finally:
  if lock.exists() and obj(pin(lock))==record:lock.unlink()

if __name__=='__main__':sys.exit(main(sys.argv[1]))
