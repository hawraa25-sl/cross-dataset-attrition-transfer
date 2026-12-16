"""Final evidence-only successor: four compensation checks, corrected slots, Step4 evidence discovery."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path,PurePosixPath
import json,hashlib,zipfile,io,os,copy,uuid,traceback,importlib.util,csv,re

def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def checked(p):
    b=Path(p['Path']).read_bytes();assert hashlib.sha256(b).hexdigest()==p['SHA256'],'Changed exact dependency: '+p['Path']
    if 'Bytes' in p:assert len(b)==p['Bytes'],'Dependency length changed'
    return b

def initialize(base,cfg):
    out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];sp=out/'private/State.json'
    if sp.exists():
        base.need(json.loads(sp.read_bytes())['Identity']==base.hb(base.jb(cfg)),'Successor configuration changed');return
    p=cfg['Recovery_Predecessor'];r=json.loads(checked(p['Receipt']));d=json.loads(checked(p['Delivery']))
    base.need(r['Run_ID']==p['Run_ID'] and r['Archive_Readback']=='PASS' and d['Receipt']['SHA256']==p['Receipt']['SHA256'],'Predecessor receipt linkage differs')
    for pin in [*r['Reports'].values(),r['Artifact_Inventory'],r['Progress_Successor']]:checked(pin)
    with zipfile.ZipFile(io.BytesIO(checked(r['Review_ZIP']))) as z:
        entries=json.loads(z.read('Payload_SHA256.json'))['Members']
        base.need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Predecessor ZIP CRC/duplicate failure')
        base.need(set(z.namelist())=={e['Member_Path'] for e in entries}|{'Payload_SHA256.json'},'Unexpected predecessor members')
        for e in entries:
            b=z.read(e['Member_Path']);base.need(len(b)==e['Bytes'] and base.hb(b)==e['SHA256'],'Changed predecessor payload')
    raw=checked(p['State']);s=json.loads(raw);oldcfg=json.loads(checked(p['Configuration']))
    base.need(s['Identity']==base.hb(base.jb(oldcfg)) and s['Flags']=={k:r[k] for k in s['Flags']},'State/configuration/receipt mismatch')
    keep=sorted(u for u,v in s['Results'].items() if v['Status']=='PASS');retry=sorted(u for u,v in s['Results'].items() if v['Status']!='PASS')
    expected=['CB01_RM_FULL','CB01_TP_FULL','LG01_RM_FULL','LG01_TP_FULL']
    base.need(len(keep)==160 and retry==expected,'Predecessor does not have the audited 160 successes and four compensation gaps')
    inherited_rows={u:[copy.deepcopy(x) for x in s['Rows'] if x.get('Fitting_Unit_ID')==u] for u in keep}
    helpers=module(cfg['Code']['step6_s0_audit.py']['Path'],'step4_success_identity_reader');records=[];reader=helpers.Reader(s.get('Aliases',[]),records)
    for index,(uid,v) in enumerate(s['Results'].items(),1):
        rr=json.loads(checked(v['Result']));base.need(rr['Anchor']==v['Identity'] and rr['Unit_ID']==uid and rr['Status']==v['Status'],'Saved result identity differs')
        if uid in keep:
            # Only artifact identity read-back: no model loading or successful test repetition.
            for pin in base.refs(s['Requests'][uid]):reader.read(pin,'PRESERVED_SUCCESS_CURRENT_BYTES_'+uid)
        else:base.need("No module named 's10_released_routing'" in rr.get('Reason',''),'Unexpected blocked-check reason')
        if index%32==0:print('Preserved result identities checked:',index,'/164; no inference or fitting.',flush=True)
    snapshot=base.put(out/'private/Immediate_Predecessor_State.json',raw)
    identity=base.save(out/'recovery/Preserved_Success_Identity_Readback.json',{'Success_Units':keep,'Records':records,'No_Deserialization':True,'No_Successful_Check_Reexecution':True})
    for key in ['Payload_Inventory','Payload_Manifest','Report_Pins','Flags']:s.pop(key,None)
    old_recovery=copy.deepcopy(s.get('Recovery',{}));old_gaps=copy.deepcopy(s['Gaps'])
    s.update(Identity=base.hb(base.jb(cfg)),Checks_Attempted=False,Pending=retry,
             Recovery={'Predecessor':p,'State_Snapshot':snapshot,'Preserved_Pass_Units':keep,'Retry_Units':retry,
             'Inherited_Rows':inherited_rows,'Inherited_Result_Pins':{u:s['Results'][u]['Result'] for u in keep},
             'Inherited_Current_Byte_Receipt':identity,'Preserved_Gaps':old_gaps,'Prior_Recovery_Record':old_recovery,'Step4_Attempted':False})
    s['Bindings'].extend(records)
    s['Gaps']=[g for g in s['Gaps'] if not (g.get('Role')=='MODEL_INTERFACE_OR_PREDICTION' and g.get('Fitting_Unit_ID') in retry)]
    sp.parent.mkdir(parents=True,exist_ok=True);base.put(sp,base.jb(s))

def corrected_slots(rows):
    """An evaluation summary with a blank fold is not a fitted outer unit."""
    keep=[];excluded=[]
    for row in rows:
        if row.get('Scope_Group')=='E_ADDITIONAL' and (str(row.get('Outer_Fold','')) not in ['1','2','3','4','5'] or str(row.get('Repetition','')) not in ['4','5']):
            excluded.append({**row,'Exclusion_Reason':'Summary/non-fold row; not a registered outer refit'})
        else:keep.append(row)
    valid=[r for r in keep if r.get('Scope_Group')=='E_ADDITIONAL']
    expected={(p,str(rep),str(f)) for p in ['IBM_Extended_LR_PRIMARY','HR_Primary_Core_LR_PRIMARY'] for rep in [4,5] for f in [1,2,3,4,5]}
    actual=[(r['Procedure_ID'],str(r['Repetition']),str(r['Outer_Fold'])) for r in valid]
    assert len(actual)==20 and len(set(actual))==20 and set(actual)==expected,'Internal additional unit identities do not equal the registered 20 slots'
    original=[r for r in keep if r.get('Scope_Group')=='E_ORIGINAL']
    assert len(original)==30 and len({(r['Procedure_ID'],str(r['Repetition']),str(r['Outer_Fold'])) for r in original})==30,'Original 30 slots changed'
    return keep,excluded

def make_class(base,legacy):
    Parent=legacy.make_class(base)
    class Successor(Parent):
        def resolve_control(self,p):
            try:self.rd.read(p,'STEP4_SEALED_CONTROL');return self.rd.resolved_pin(p,'STEP4_SEALED_CONTROL')
            except Exception:
                # Existing changed files are never silently bypassed by an archived copy.
                if Path(p['Path']).is_file():raise
            external=json.loads(self.rd.read(self.c['Step4_External_Seal'],'STEP4_EXTERNAL_SEAL'))
            archive={'Path':external['Archive'],'SHA256':external['SHA256']}
            if not Path(archive['Path']).is_file():raise FileNotFoundError('Exact Step4 control and its sealed archive unavailable: '+p['Path'])
            cached=self.s['Recovery'].get('Archive_Hash_Checked')
            stat=Path(archive['Path']).stat();key=[archive['SHA256'],stat.st_size,stat.st_mtime_ns]
            if cached!=key:
                base.need(base.pin(archive['Path'])['SHA256']==archive['SHA256'],'Step4 sealed archive differs');self.s['Recovery']['Archive_Hash_Checked']=key;self.flush()
            relative=PurePosixPath(p['Path']).relative_to(PurePosixPath(self.c['Step4_Handoff_Root']))
            member='Current_Amendment_and_Handoff/'+str(relative)
            with zipfile.ZipFile(archive['Path']) as z:b=z.read(member)
            base.need(base.hb(b)==p['SHA256'],'Step4 archive member differs')
            dest=base.put(self.out/'evidence_snapshots'/p['SHA256']/Path(p['Path']).name,b)
            self.rd.aliases.append({'Recorded_Path':p['Path'],'Resolved_Path':dest['Path'],'SHA256':p['SHA256'],'Authority':archive,'Archive_Member':member})
            return dest
        def closure(self):
            ext=self.rd.obj(self.c['Step4_External_Seal'],'STEP4_RECORDED_EXTERNAL_SEAL')
            base.need(ext['Step4']=='VERIFIED' and ext['No_Training'] is True,'Recorded Step4 seal is not verified')
            sealpin={'Path':self.c['Step4_Handoff_Root']+'/Final_Seal.json','SHA256':ext['Supplement_Seal_SHA256']}
            self.resolve_control(sealpin);seal=self.rd.obj(sealpin,'STEP4_BOUND_FINAL_SEAL');self.s['Step4_Current_Seal']=seal
            # Bind this closure to the active Step4 lineage already consumed by completed Step5.
            reg=self.s['Helper_Roles']['MAPPING_CORRECTION_REGISTRATION']
            base.need(seal['Files']['IBM_Corrected_Master_Active_Registration.json']==reg['SHA256'],'Step4 closure differs from the accepted active Step5 lineage')
            self.rd.read(reg,'STEP4_MATCHING_ACTIVE_REGISTRATION')
            names=['Final_Amendment_Assessment.json','Step4_Execution_Amendment_Result.json','Supervisor_Seven_Conditions.csv','Amendment_Verification_Checks.csv','Step4_Governance_Amendment_20261104.json']
            pins={};data={}
            for name in names:
                p={'Path':self.c['Step4_Handoff_Root']+'/'+name,'SHA256':seal['Files'][name]};self.resolve_control(p);pins[name]=p
                data[name]=self.rd.csv(p,'STEP4_CLOSURE_CONDITIONS') if name.endswith('.csv') else self.rd.obj(p,'STEP4_CLOSURE_RECORD')
            assess=data[names[0]];result=data[names[1]]
            for obj in [assess,result]:base.need(obj['Step4_Technical_Status']=='VERIFIED' and obj['Execution_Requirement']=='CLOSED_UNDER_ACCEPTED_AMENDMENT','Step4 technical closure is not recorded')
            base.need(result['Seven_Conditions_All_Pass'] is True and result['Models_Retrained'] is False,'Recorded amendment conditions differ')
            conditions=data['Supervisor_Seven_Conditions.csv'];required={'FROZEN_INPUTS','HASHES','CONFIGURATIONS','FOLD_MANIFESTS','SAVED_PREDICTIONS','SELECTED_HYPERPARAMETERS','RECONSTRUCTED_METRICS'}
            base.need(len(conditions)==7 and {r['Condition'] for r in conditions}==required and all(r['Status']=='PASS' for r in conditions),'Seven governing conditions not all PASS')
            checks=data['Amendment_Verification_Checks.csv'];sc=[r for r in checks if r.get('Scope')=='STEP4']
            base.need(sc and all(r['Status']=='PASS' for r in sc),'Recorded Step4 amendment verification has missing/non-PASS checks')
            gp=data['Step4_Governance_Amendment_20261104.json']
            base.need(gp['Execution_Requirement_Status']=='CLOSED_UNDER_ACCEPTED_AMENDMENT','Governance amendment is not closed')
            proof=base.save(self.out/'recovery/Step4_Closure_Schema_Reconciliation.json',{
                'External_Seal':self.c['Step4_External_Seal'],'Final_Seal':sealpin,'Controls':pins,
                'Schema':'Actual sealed governance-amendment closure, not a nonexistent Step4_Complete boolean',
                'Step4_Technical_Status':'VERIFIED','Execution_Requirement':'CLOSED_UNDER_ACCEPTED_AMENDMENT',
                'No_New_Supervisor_Approval':True,'No_Retraining':True,
                'Interpretation':'Technical closure under the recorded accepted amendment. Does not establish availability of serialized internal model states.'})
            self.s['Authorities']['STEP4_COMPLETION']={'Status':'PASS','Receipt':pins['Final_Amendment_Assessment.json'],'Verification_Mode':'REUSED_SEALED_AMENDMENT_CLOSURE','Closure_Reconciliation':proof,'Scope':'Recorded technical closure; serialized-state availability assessed separately.'}
            return proof
        def find_models(self):
            # Candidate discovery is separated from recorded identity and fitted-unit scope verification.
            model_suffixes={'.joblib','.pkl','.pickle','.cloudpickle','.skops'};claims=[];candidates={};metadata=[]
            for row in self.s.get('Step4_Map',[]):
                p=row.get('Original_Source_Path','');sha=row.get('Source_SHA256','')
                if Path(p).suffix.lower() in model_suffixes and re.fullmatch('[0-9a-f]{64}',sha):claims.append({'Path':p,'SHA256':sha,'Origin':self.c['Step4_Source_Map']})
                if Path(p).suffix.lower() in ['.json','.csv'] and any(t in Path(p).name.lower() for t in ['model_state','model_metadata','fit_metadata','checkpoint_index','model_index','model_manifest','fit_manifest']):metadata.append({'Path':p,'SHA256':sha,'Origin':self.c['Step4_Source_Map']})
            for name,sha in self.s.get('Step4_Current_Seal',{}).get('Files',{}).items():
                if Path(name).suffix.lower() in model_suffixes:claims.append({'Path':self.c['Step4_Handoff_Root']+'/'+name,'SHA256':sha,'Origin':self.c['Step4_External_Seal']})
            rows=[]
            for p in metadata:
                try:
                    obj=self.rd.csv(p,'STEP4_SAVED_MODEL_METADATA') if p['Path'].endswith('.csv') else self.rd.obj(p,'STEP4_SAVED_MODEL_METADATA')
                    for q in base.refs(obj):
                        if Path(q['Path']).suffix.lower() in model_suffixes:claims.append({**q,'Origin':{'Path':p['Path'],'SHA256':p['SHA256']}})
                except Exception as e:rows.append({'Status':'METADATA_UNAVAILABLE','Path':p['Path'],'Recorded_SHA256':p['SHA256'],'Reason':base.safe(e)})
            claim_by_path={}
            for p in claims:claim_by_path.setdefault(p['Path'],[]).append(p)
            for path,pp in claim_by_path.items():
                hashes={p['SHA256'] for p in pp}
                if len(hashes)!=1:
                    rows.append({'Status':'CONFLICTING_RECORDED_MODEL_HASHES','Path':path,'Reason':'Do not choose a version by filename or recency.'});continue
                p=pp[0]
                try:
                    self.rd.read(p,'STEP4_BOUND_SERIALIZED_STATE_CANDIDATE');current=self.rd.resolved_pin(p,'STEP4_BOUND_STATE')
                    rows.append({'Status':'BOUND_STATE_CANDIDATE_SCOPE_OR_INTERFACE_UNRESOLVED','Path':path,'Resolved_Path':current['Path'],'Recorded_SHA256':p['SHA256'],'Origin':p['Origin'],'Reason':'Exact serialized bytes are available; selected-procedure/fold/component/environment/prediction crosswalk still required. No model deserialized.'})
                    candidates[path]=True
                except Exception as e:rows.append({'Status':'RECORDED_STATE_UNAVAILABLE','Path':path,'Recorded_SHA256':p['SHA256'],'Origin':p['Origin'],'Reason':base.safe(e)})
            walked=0;unbound=[]
            for root in self.c['Step4_Model_Search_Roots']:
                root=Path(root)
                if not root.is_dir():continue
                for parent,dirs,files in os.walk(root,followlinks=False):
                    dirs[:]=[d for d in dirs if d not in ['.git','__pycache__','.ipynb_checkpoints','node_modules']]
                    walked+=1
                    if walked>self.c.get('Maximum_Model_Search_Directories',20000):break
                    for name in files:
                        p=Path(parent)/name
                        if p.suffix.lower() not in model_suffixes or str(p) in claim_by_path:continue
                        # A newly observed hash is a discovery fact, never a replacement for a prior expected hash.
                        observed=base.pin(p)
                        row={'Status':'DISCOVERED_UNBOUND_STATE_NOT_APPROVED','Path':str(p),'Observed_SHA256':observed['SHA256'],'Bytes':observed['Bytes'],'Reason':'No governing recorded state hash and exact selected-unit crosswalk found; no deserialization or automatic reuse.'}
                        rows.append(row);unbound.append(row)
            if not rows:rows=[{'Status':'NO_SERIALIZED_STATE_IDENTITIES_FOUND_IN_SEARCH_SCOPE','Reason':'No serialized-state role in the verified inventories or eligible files under the listed search roots. This does not establish absence outside that scope.'}]
            pin=base.table(self.out/'recovery/Step4_Model_Evidence_Search.csv',rows)
            summary=base.save(self.out/'recovery/Step4_Model_Evidence_Search_Summary.json',{'Report':pin,'Search_Roots':self.c['Step4_Model_Search_Roots'],'Directories_Visited':walked,
                'Directory_Limit_Reached':walked>self.c.get('Maximum_Model_Search_Directories',20000),'Bound_State_Candidates':len(candidates),'Unbound_Discovered_States':len(unbound),
                'Selected_Internal_Models_Approved_For_Explanation':0,'No_Deserialization':True,'No_Retraining':True})
            # Availability stays separate from technical completion; do not promote unbound discoveries.
            for row in self.s['Rows']:
                if row.get('Scope_Group') in ['E_ORIGINAL','E_ADDITIONAL']:
                    row['Step4_Model_Evidence_Search']=summary
                    row['Failure_or_Limitation_Reason']='No exact selected internal fit/state/component/prediction crosswalk established by this evidence search. Recorded technical closure is separate from model availability.'
            self.s['Recovery']['Step4_Model_Search']=summary
        def step4(self):
            if self.s['Recovery'].get('Step4_Attempted'):print('Saved Step4 recovery evidence reused; no repeated discovery.');return
            oldrows=copy.deepcopy(self.s['Rows']);self.s['Rows'],excluded=corrected_slots(self.s['Rows'])
            count=base.save(self.out/'recovery/Step4_Refit_Slot_Correction.json',{'Before_Additional_Rows':sum(r.get('Scope_Group')=='E_ADDITIONAL' for r in oldrows),
                'After_Additional_Valid_Slots':20,'Original_Valid_Slots':30,'Excluded_Summary_Rows':excluded,
                'Rule':'Repetitions 4 and 5, folds 1 through 5, separately for the two selected internal procedures. Blank fold rows are summaries, not fits.',
                'Scientific_Results_Changed':False,'No_New_Fitted_Unit_IDs':True})
            self.s['Recovery']['Slot_Correction']=count
            for a in self.c['Step4_Control_Copies']:
                checked(a['Copy'])
                self.rd.aliases.append({'Recorded_Path':a['Recorded_Path'],'Resolved_Path':a['Copy']['Path'],'SHA256':a['SHA256'],'Authority':self.c['Step4_Origin_Proof']})
            self.s['Gaps']=[g for g in self.s['Gaps'] if g.get('Role') not in ['STEP4_COMPLETION','STEP4_AUTHORITY']]
            try:self.s['Recovery']['Step4_Closure']=self.closure()
            except Exception as e:
                self.s['Authorities']['STEP4_COMPLETION']={'Status':'BLOCKED','Reason':base.safe(e),'Meaning':'No new completion or approval is inferred.'};self.gap('STEP4_COMPLETION',e,'E')
            self.find_models();self.s['Recovery']['Step4_Attempted']=True;self.flush()
            print('Additional internal slots: 20; original slots: 30. Step4 authority:',self.s['Authorities']['STEP4_COMPLETION']['Status'])
        def reports(self,emit=True):
            super().reports(emit)
            if emit:
                pins={}
                for name in ['Step4_Refit_Slot_Correction.json','Step4_Closure_Schema_Reconciliation.json','Step4_Model_Evidence_Search.csv','Step4_Model_Evidence_Search_Summary.json']:
                    p=self.out/'recovery'/name
                    if p.is_file():pins[name]=base.put(self.out/'payload'/name,p.read_bytes())
                self.s['Report_Pins']['Targeted_Recovery']=base.save(self.out/'payload/Step6_Targeted_Recovery_Evidence.json',{
                    'Predecessor':self.c['Recovery_Predecessor'],'Preserved_Successful_Units':160,
                    'Only_Retry_Units':self.s['Recovery']['Retry_Units'],'Additional_Recovery_Reports':pins,
                    'Exact_Model_Bytes_Unchanged':True,'No_Retraining':True,'No_Scientific_Scope_Approval':True,
                    'Routing_Loading_Repair':'Register exact frozen routing source as s10_released_routing, as recorded in the original S10 runner.'})
                self.flush()
    return Successor

def main(path):
    request=json.loads(Path(path).read_bytes());cfg=request['Configuration']
    for p in cfg['Code'].values():checked(p)
    base=module(cfg['Code']['rs0_audit.py']['Path'],'targeted_audit_base');legacy=module(cfg['Code']['rs0_recovery.py']['Path'],'targeted_legacy_recovery')
    out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];out.mkdir(parents=True,exist_ok=True);lock=out/'Active_Worker.lock'
    with lock.open('x') as f:json.dump({'PID':os.getpid(),'Request':path},f)
    try:
        initialize(base,cfg);o=make_class(base,legacy)(cfg);o.full_requests=copy.deepcopy(o.s['Requests'])
        mode=request['Mode'];base.need(not o.s.get('Report_Pins') or mode in ['package','status'],'Reports sealed; use package/status or a successor')
        if mode=='step4':o.step4()
        elif mode=='verify':o.verify(request.get('Max_New_Units'))
        elif mode=='review':o.reports(False)
        elif mode=='package':o.package()
        elif mode=='status':o.status()
        else:raise ValueError('Unsupported verification-only mode')
        o.flush()
    except Exception:
        base.put(out/'recovery'/('Failure_'+uuid.uuid4().hex+'.txt'),traceback.format_exc().encode());raise
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main(sys.argv[-1])
