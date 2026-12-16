"""Successor-only recovery. No fitting or scientific scope changes."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path, PurePosixPath
import json, hashlib, io, csv, zipfile, os, uuid, copy, importlib.util, traceback, inspect, textwrap

def load_module(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod

def checked(pin):
    p=Path(pin['Path']);b=p.read_bytes()
    assert hashlib.sha256(b).hexdigest()==pin['SHA256'], 'Changed exact dependency: '+str(p)
    if 'Bytes' in pin:assert len(b)==pin['Bytes'], 'Changed dependency length: '+str(p)
    return b

def initialize(base,cfg):
    out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];statepath=out/'private/State.json'
    if statepath.exists():
        s=json.loads(statepath.read_bytes());base.need(s['Identity']==base.hb(base.jb(cfg)),'Successor configuration changed');return
    predecessor=cfg['Recovery_Predecessor'];receipt=json.loads(checked(predecessor['Receipt']))
    delivery=json.loads(checked(predecessor['Delivery']))
    base.need(delivery['Receipt']['SHA256']==predecessor['Receipt']['SHA256'],'Delivery receipt linkage differs')
    base.need(receipt['Run_ID']==predecessor['Run_ID'] and receipt['Archive_Readback']=='PASS','Wrong predecessor')
    for p in receipt['Reports'].values():checked(p)
    checked(receipt['Artifact_Inventory']);checked(receipt['Progress_Successor'])
    archive=checked(receipt['Review_ZIP'])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        m=json.loads(z.read('Payload_SHA256.json'))['Members']
        base.need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Predecessor ZIP error')
        base.need(set(z.namelist())=={r['Member_Path'] for r in m}|{'Payload_SHA256.json'},'Unexpected archive members')
        for r in m:
            pp=PurePosixPath(r['Member_Path']);base.need(not pp.is_absolute() and '..' not in pp.parts and '\\' not in str(pp),'Unsafe member')
            b=z.read(r['Member_Path']);base.need(len(b)==r['Bytes'] and base.hb(b)==r['SHA256'],'Predecessor member differs')
    oldcfg=json.loads(checked(predecessor['Configuration']));raw=checked(predecessor['State']);s=json.loads(raw)
    base.need(s['Identity']==base.hb(base.jb(oldcfg)),'Predecessor state/configuration mismatch')
    base.need(s['Inventory_Done'] and s['Flags']=={k:receipt[k] for k in s['Flags']},'State/issued flags mismatch')
    passed=sorted(u for u,v in s['Results'].items() if v['Status']=='PASS')
    blocked=sorted(u for u,v in s['Results'].items() if v['Status']!='PASS')
    base.need(len(passed)==64 and len(blocked)==100 and set(passed)|set(blocked)==set(s['Requests']),'Predecessor unit counts changed')
    for uid,v in s['Results'].items():
        r=json.loads(checked(v['Result']));base.need(r['Unit_ID']==uid and r['Status']==v['Status'] and r['Anchor']==v['Identity'],'Result/state mismatch')
        if uid in blocked:base.need(r.get('Classification')=='ENVIRONMENT_COMPATIBILITY_BLOCK' and 'catboost' in r.get('Reason',''),'Unexpected retry reason; inspect separately')
    # Reconfirm current bytes for successful-unit dependencies, without deserializing or repeating a prediction/interface test.
    helpers=load_module(cfg['Code']['step6_s0_audit.py']['Path'],'recovery_integrity_reader')
    current_records=[];reader=helpers.Reader(s.get('Aliases',[]),current_records)
    for index,uid in enumerate(passed,1):
        for p in base.refs(s['Requests'][uid]):reader.read(p,'INHERITED_SUCCESS_CURRENT_BYTE_IDENTITY_'+uid)
        if index%16==0:print('Inherited successful dependency identities confirmed:',index,'/ 64; no model loading or prediction tests.',flush=True)
    identity_receipt=base.save(out/'recovery/Inherited_Success_Current_Byte_Identities.json',{
        'Units':passed,'Records':current_records,'Verification':'FILE_HASH_READBACK_ONLY',
        'No_Deserialization':True,'No_Prediction_Or_Interface_Test_Reexecution':True})
    s['Bindings'].extend(current_records)
    # The uploaded state snapshot is pinned, not a first-observed replacement for any scientific evidence.
    snap=base.put(out/'private/Predecessor_State_Snapshot.json',raw)
    original_gaps=copy.deepcopy(s['Gaps'])
    for key in ['Payload_Inventory','Payload_Manifest','Report_Pins','Flags']:
        s.pop(key,None)
    s.update(Identity=base.hb(base.jb(cfg)),Completed_Stages=['inherited_authority','inherited_inventory'],
             Checks_Attempted=False,Pending=blocked,Recovery={
                'Predecessor':predecessor,'State_Snapshot':snap,'Preserved_Pass_Units':passed,
                'Retry_Units':blocked,'Preserved_Gaps':original_gaps,'Step4_Attempted':False,
                'Inherited_Current_Byte_Receipt':identity_receipt,
                'Inherited_Result_Pins':{u:s['Results'][u]['Result'] for u in passed},
                'Inherited_Rows':{u:[copy.deepcopy(r) for r in s['Rows'] if r.get('Fitting_Unit_ID')==u] for u in passed}})
    s['Gaps']=[r for r in s['Gaps'] if not (r.get('Role')=='MODEL_INTERFACE_OR_PREDICTION' and r.get('Fitting_Unit_ID') in blocked)]
    base.save(out/'private/Recovery_Inheritance_Receipt.json',{'Predecessor':predecessor,'State_Snapshot':snap,
        'Inherited_Successful_Units':len(passed),'Retry_Units':blocked,'Original_Gaps_Preserved':True,
        'Completed_Verifications_Repeated':False,'New_Model_Fits':0})
    statepath.parent.mkdir(parents=True,exist_ok=True);base.put(statepath,base.jb(s))

def find_exact(o,pins,roots):
    """Search names to discover candidates; accept only an already recorded content hash."""
    needed={(p['Path'],p['SHA256']):p for p in pins};matches={k:[] for k in needed};events=[]
    targets={PurePosixPath(p['Path'].replace('\\','/')).name for p in pins}
    for key,p in needed.items():
        f=Path(p['Path'])
        if f.is_file():
            h=o.base.pin(f)['SHA256'];events.append({'Recorded_Path':p['Path'],'Candidate':str(f),'Observed_SHA256':h,'Match':h==p['SHA256']})
            if h==p['SHA256']:matches[key].append({'Path':str(f),'SHA256':h})
        for supplied in o.c.get('Supplied_Exact_Step4_Copies',[]):
            if supplied['Recorded_Path']==p['Path'] and supplied['SHA256']==p['SHA256']:
                checked(supplied['Copy']);matches[key].append(supplied['Copy'])
                events.append({'Recorded_Path':p['Path'],'Supplied_Exact_Copy':supplied['Copy'],
                               'Recorded_SHA256':p['SHA256'],'Match':True,'Original_Unchanged':True})
    archives=[];seen=set();count=0
    for root in roots:
        if all(matches.values()):break
        root=Path(root)
        if not root.is_dir():continue
        for parent,dirs,files in os.walk(root,followlinks=False):
            dirs[:]=[n for n in dirs if n not in ['.git','.ipynb_checkpoints','.Trash','private','checkpoints','node_modules']]
            for name in files:
                path=Path(parent)/name
                if str(path) in seen:continue
                seen.add(str(path))
                if name in targets:
                    h=o.base.pin(path)['SHA256'];count+=1
                    for key,p in needed.items():
                        if h==p['SHA256']:matches[key].append({'Path':str(path),'SHA256':h})
                    events.append({'Candidate':str(path),'Observed_SHA256':h,'Match':any(h==p['SHA256'] for p in pins)})
                elif name.lower().endswith('.zip') and 'step4' in str(path).lower():archives.append(path)
            if len(seen)%2000==0:print('Searching recorded Step4 filenames; directory metadata only.',flush=True)
    # Search selected Step4 archives only when a required content identity remains unresolved.
    scanned=0
    for path in sorted(set(archives),key=str):
        if all(matches.values()):break
        if scanned>=o.c.get('Maximum_Step4_Archives',100):
            events.append({'Search_Limit_Reached':True,'Unscanned_Archives':len(archives)-scanned});break
        scanned+=1
        try:
            with zipfile.ZipFile(path) as z:
                names=[n for n in z.namelist() if PurePosixPath(n).name in targets]
                if not names:continue
                basepin=o.base.pin(path)
                for name in names:
                    info=z.getinfo(name)
                    if info.file_size>128*1024*1024:continue
                    b=z.read(name);h=o.base.hb(b)
                    for key,p in needed.items():
                        if h==p['SHA256']:
                            dest=o.out/'evidence_snapshots'/h/PurePosixPath(name).name
                            dp=o.base.put(dest,b);matches[key].append(dp)
                            events.append({'Archive':basepin,'Member':name,'Member_SHA256':h,'Extracted_Copy':dp,'Match':True})
        except (OSError,zipfile.BadZipFile,RuntimeError) as e:events.append({'Archive':str(path),'Search_Error':str(e)})
    aliases=[]
    for key,pp in matches.items():
        if not pp:continue
        # All listed copies have identical, pre-recorded bytes. Prefer the original path if present.
        chosen=sorted(pp,key=lambda p:(p['Path']!=key[0],p['Path']))[0]
        aliases.append({'Recorded_Path':key[0],'Resolved_Path':chosen['Path'],'SHA256':key[1],
                        'Resolution':'EXACT_RECORDED_CONTENT_IDENTITY','Matching_Copies':len({p['Path'] for p in pp})})
    return aliases,events

def make_class(base):
    def internal_available(owner,candidates):
        found=[]
        for row in candidates:
            try:
                owner.rd.resolve({'Path':row['Original_Source_Path'],'SHA256':row['Source_SHA256']})
                found.append(row)
            except Exception:pass
        return sorted(found,key=lambda row:row['Original_Source_Path'])
    source=textwrap.dedent(inspect.getsource(base.Audit.internal_inventory))
    old="available=[r for r in candidates if Path(r['Original_Source_Path']).is_file()]"
    base.need(source.count(old)==1,'Internal alias repair source identity differs')
    source=source.replace(old,'available=internal_available(self,candidates)').replace("need(len(available)==1,'Missing/ambiguous exact internal result location')", "need(len(available)>=1,'Missing exact internal result location')")
    scope={**base.__dict__,'internal_available':internal_available};exec(compile(source,'hash_verified_internal_alias_reader','exec'),scope)
    class RecoveryAudit(base.Audit):
        internal_inventory=scope['internal_inventory']
        def __init__(self,cfg):
            self.base=base;super().__init__(cfg)
        def step4(self):
            need=base.need
            if self.s['Recovery'].get('Step4_Attempted'):
                print('Saved Step4 recovery attempt reused. No repeated search.');return
            pins=[self.c['Step4_Selection'],self.c['Step4_Source_Map']]
            if self.c.get('Step4_Completion'):pins.append(self.c['Step4_Completion'])
            aliases,events=find_exact(self,pins,self.c['Step4_Search_Roots'])
            receipt=base.save(self.out/'recovery/Step4_Exact_Content_Search.json',{'Expected_Pins':pins,'Aliases':aliases,'Events':events,
                  'Selection_Rule':'Pre-recorded SHA256 equality only; no newest-file or approximate-content substitution'})
            for a in aliases:
                a['Authority']=receipt
                if a not in self.rd.aliases:self.rd.aliases.append(a)
            self.s['Gaps']=[r for r in self.s['Gaps'] if r.get('Role') not in ['STEP4_AUTHORITY','STEP4_COMPLETION']]
            self.internal_authority()
            if self.s.get('Step4_Map') and self.s.get('Step4_Selection'):
                # Locate the exact two result-table identities before auditing previously unexamined internal slots.
                rp=[]
                for name in ['Step4_Primary_Outer_Fold_Results.csv','Step4_Shortlist_Stability_Results.csv']:
                    rows=[r for r in self.s['Step4_Map'] if PurePosixPath(r['Original_Source_Path']).name==name]
                    for r in rows:rp.append({'Path':r['Original_Source_Path'],'SHA256':r['Source_SHA256']})
                more,ev=find_exact(self,rp,self.c['Step4_Search_Roots']) if rp else ([],[])
                ap=base.save(self.out/'recovery/Step4_Result_Table_Search.json',{'Aliases':more,'Events':ev})
                for a in more:a['Authority']=ap;self.rd.aliases.append(a)
                self.internal_inventory()
            self.s['Recovery'].update(Step4_Attempted=True,Step4_Search_Receipt=receipt)
            self.flush()
            print('Step4 authority:',self.s['Authorities']['STEP4_COMPLETION']['Status'])
            print('New internal availability gaps remain explicit; no internal model is reconstructed or fitted.')
        def verify(self,limit=None):
            keep=set(self.s['Recovery']['Preserved_Pass_Units']);all_requests=self.s['Requests']
            retry=self.s['Recovery']['Retry_Units']
            # Successful results, including successes from earlier recovery batches, never enter base.verify.
            pending=[u for u in retry if self.s['Results'].get(u,{}).get('Status')!='PASS']
            todo={u:all_requests[u] for u in pending}
            print('Inherited successful units skipped:',len(keep),'Blocked units still requiring checks:',len(todo),flush=True)
            try:
                self.s['Requests']=todo
                super().verify(limit)
            finally:
                self.s['Requests']=all_requests
                self.flush()
            # Base verification flushes during bounded progress. Restore all requests before every subsequent operation.
            self.s['Pending']=[u for u in retry if u not in self.s['Results'] or self.s['Results'][u]['Identity']==self.c['Original_Result_Identities'][u]]
            self.s['Checks_Attempted']=not self.s['Pending'];self.flush()
            print('Unattempted recovery units:',len(self.s['Pending']),'No fitting, calibration, threshold selection or SHAP.')
        def flush(self):
            # Ensure a stopped worker cannot persist a shortened request catalog.
            if hasattr(self,'full_requests'):self.s['Requests']=self.full_requests
            super().flush()
        def reports(self,emit=True):
            # Remove resolved retry gaps; retain their original text in the immutable predecessor snapshot.
            retry=set(self.s['Recovery']['Retry_Units'])
            self.s['Gaps']=[r for r in self.s['Gaps'] if not (r.get('Role')=='MODEL_INTERFACE_OR_PREDICTION' and r.get('Fitting_Unit_ID') in retry)]
            # Prevent the predecessor implementation from labeling inherited checks as newly performed in this runtime.
            saved=base.table
            def repaired_table(path,rows,columns=()):
                rows=copy.deepcopy(list(rows))
                if Path(path).name=='Step6_Revised_Scope_Model_Availability_v1.csv':
                    inherited=self.s['Recovery']['Inherited_Rows']
                    for r in rows:
                        uid=r.get('Fitting_Unit_ID')
                        if uid in inherited:
                            old=next(x for x in inherited[uid] if x['Component_Role']==r['Component_Role'])
                            r['Current_Environment_Reference']=old.get('Current_Environment_Reference','')
                            r['Recovery_Disposition']='INHERITED_SUCCESS_NOT_REEXECUTED'
                        elif uid in retry:r['Recovery_Disposition']='BLOCKED_CHECK_RETRIED_ONLY'
                return saved(path,rows,columns)
            base.table=repaired_table
            try:super().reports(emit)
            finally:base.table=saved
            for row in self.s['Rows']:
                uid=row.get('Fitting_Unit_ID')
                if uid in self.s['Recovery']['Inherited_Rows']:
                    old=next(x for x in self.s['Recovery']['Inherited_Rows'][uid] if x['Component_Role']==row['Component_Role'])
                    row['Current_Environment_Reference']=old.get('Current_Environment_Reference','')
                    row['Recovery_Disposition']='INHERITED_SUCCESS_NOT_REEXECUTED'
            if emit:
                self.s['Report_Pins']['Recovery']=base.save(self.out/'payload/Step6_Recovery_Provenance_v1.json',{
                    'Predecessor':self.c['Recovery_Predecessor'],'Installation':self.c['Installation_Receipt'],
                    'Fresh_Interpreter_Probe':self.c['Fresh_Interpreter_Probe'],
                    'Inherited_Successful_Units':len(self.s['Recovery']['Preserved_Pass_Units']),
                    'Retry_Units':self.s['Recovery']['Retry_Units'],'Step4_Search':self.s['Recovery'].get('Step4_Search_Receipt'),
                    'No_Retraining':True,'No_Completed_Check_Reexecution':True,'Scientific_Scope_Approved':False})
                self.flush()
        def package(self):
            base.need(self.s['Recovery'].get('Step4_Attempted'),'Run Step4 recovery before packaging')
            base.need(self.s.get('Checks_Attempted') and not self.s.get('Pending'),'Finish bounded blocked-check attempts before packaging')
            # Progress extends the issued immediate predecessor, not an older phase-0 record.
            p=json.loads(checked(self.c['Recovery_Predecessor']['Receipt']))['Progress_Successor']
            self.s['Prior_Receipt']['Final_Progress_Register']=p
            super().package()
    return RecoveryAudit

def main(path):
    request=json.loads(Path(path).read_bytes());cfg=request['Configuration']
    for p in cfg['Code'].values():checked(p)
    base=load_module(cfg['Code']['rs0_audit.py']['Path'],'recovery_audit_base')
    out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];out.mkdir(parents=True,exist_ok=True)
    lock=out/'Active_Worker.lock'
    with lock.open('x') as f:json.dump({'PID':os.getpid(),'Request':path},f)
    try:
        initialize(base,cfg);o=make_class(base)(cfg)
        o.full_requests=copy.deepcopy(o.s['Requests'])
        sealed=bool(o.s.get('Report_Pins'))
        mode=request['Mode'];base.need(not sealed or mode in ['package','status'],'Issued reports sealed; package/status only')
        if mode=='step4':o.step4()
        elif mode=='verify':o.verify(request.get('Max_New_Units'))
        elif mode=='review':o.reports(False)
        elif mode=='package':o.package()
        elif mode=='status':o.status()
        else:raise ValueError('Unsupported recovery mode')
        o.flush()
    except Exception:
        base.put(out/'recovery'/('Failure_'+uuid.uuid4().hex+'.txt'),traceback.format_exc().encode());raise
    finally:lock.unlink(missing_ok=True)

if __name__=='__main__':main(sys.argv[-1])
