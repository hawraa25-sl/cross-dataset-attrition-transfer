"""Phase15 packaging only. No model imports, fits, predictions or fold generation."""
from pathlib import Path,PurePosixPath
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape
import ast,csv,hashlib,importlib.metadata,io,json,os,platform,re,shutil,sys,uuid,zipfile
import numpy as np
import pandas as pd

PINNED={'PROJECT': '/content/drive/MyDrive/Step4_Project', 'Receipt_Lineage_Closure': {'Status': 'PASS_RECEIPTS_AND_LOCAL_BOUND_ARTIFACTS', 'Verified_Date': '2026-10-28', 'Phase4_Receipt_SHA256': '5bb735960191312daeab967ddd65114aa2d24ae1a256b9c75a7979502d40fa00', 'Phase5_Receipt_SHA256': '0144137a01be3f2238f2315ca7ba2780aef4900eb083e52e15f1b0af9c191eb3', 'Both_Receipt_Bytes_Match_Previously_Recorded_Execution_Hashes': True, 'Source_Plan_SHA256': '757a7ab76c246a3365ed40a86fdecb2cbef9086b83b336d9a7d2b6f5df0eb2de', 'Frozen_Plan_SHA256': '86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33', 'Phase5_Binds_Exact_Phase4_Receipt': True, 'Phase5_Binds_Exact_Frozen_Plan': True, 'Register_Checks': [{'Register': 'Step4_Experiment_Register.csv', 'SHA256': '9645218c5b45cdd3377c1dbe41d1d5c56c2af1a8c3c7b38ee41e658a54cbcb47', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Experiment_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Experiment_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Hyperparameter_Search_Register.csv', 'SHA256': 'bcdc66e871cdb1c8b8b7672c5edd82743dc04cac5b3238c4dcf328d783e3a864', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Hyperparameter_Search_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Hyperparameter_Search_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Random_Seed_Register.csv', 'SHA256': '841347301106fb2cb395a45218109e4eec907e3c4473eb28db949a4a1bc81aef', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Random_Seed_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Random_Seed_Register.csv'], 'Local_Bytes_Checked': True}, {'Register': 'Step4_Change_and_Deviation_Register.csv', 'SHA256': 'dece10d51688e33231d2b362b062a89e226c32e9dd5c0d034dc496e10595b971', 'Phase4_Receipt_Matches': True, 'Phase5_Bound_Paths': ['/content/drive/MyDrive/Step4_Project/02_governance_registers/Step4_Change_and_Deviation_Register.csv', '/content/drive/MyDrive/Step4_Project/04_environment/Phase4_Audit/PHASE4_20261017T031510311636/Frozen_Artifact_Snapshot/Step4_Change_and_Deviation_Register.csv'], 'Local_Bytes_Checked': True}], 'Historical_Freeze_Record_Confirms_Transition': True, 'Previous_v1_Receipt_Missing_Status': 'SUPERSEDED_BY_THIS_ADDENDUM; v1 preserved unchanged', 'HR_Block_Correction': 'Reconciled in v1; copied unchanged into v2', 'Remaining_Limits': ['No fresh live Drive audit of full fold/input/environment files absent locally.', 'Final October5 full Step3 package inventory/hash-list not reacquired. Relevant HR input bytes already match executed Phase9 input.', 'No new implementation or branch-specific runtime checks performed; this closure does not enable training.'], 'Training_Repeated': False, 'Historical_Records_Altered': False}}
TZ=ZoneInfo('Asia/Beirut')
FOLDERS=['01_Plan_and_Governance','02_Input_and_Fold_Records','03_Predictions_and_Results','04_Comparisons_and_Robustness','05_Fairness','06_Reports','07_Code_and_Execution_Evidence','08_Final_Verification']
PRINCIPALS={'IBM':'IBM_Extended_LR_PRIMARY','HR_Primary':'HR_Primary_Core_LR_PRIMARY'}
INVENTORY_COLS=['Artifact_ID','Packaged_Relative_Path','Original_Source_Path','Role','Source_Phase','Dataset','Analysis_Scope','File_Size_Bytes','Rows','Columns','SHA256','Source_Evidence_Path','Packaging_Status']

def require(ok,message):
    if not ok:raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def sha(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def csvbytes(df):return df.to_csv(index=False,lineterminator='\n').encode('utf-8-sig')
def readcsv(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:cols=next(csv.reader(f))
    require(len(cols)==len(set(cols)),'Duplicate CSV headers: '+str(path))
    return pd.read_csv(path,dtype=str,keep_default_na=False)
def num(x):return pd.to_numeric(x,errors='coerce')
def token():return datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8]
def environment():
    d={'Python':platform.python_version()}
    for p in ['numpy','pandas','python-docx']:
        try:d[p]=importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:d[p]='MISSING'
    return d
def immutable(path,raw):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():require(path.read_bytes()==raw,'Existing package artifact differs; no overwrite: '+str(path));return path
    temp=path.parent/('.partial_'+uuid.uuid4().hex[:12])
    with temp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    # This directory belongs to one explicitly selected packaging run.
    require(not path.exists(),'Concurrent package writer detected: '+str(path));os.replace(temp,path);return path

class Consolidator:
    def __init__(self,config,package,source,source_sha):
        self.config=json.loads(json.dumps(config));self.root=Path(config['PROJECT_DIR']).resolve();self.package=Path(package).resolve()
        require(self.package.parent==(self.root/'Step4_Final_Submission').resolve(),'Package must be directly under Step4_Final_Submission')
        self.source=Path(source).resolve();require(digest(self.source)==source_sha,'Packaging source changed');self.source_sha=source_sha
        for name in FOLDERS:(self.package/name).mkdir(parents=True,exist_ok=True)
        self.control=self.package/'08_Final_Verification';self.work=self.control/'_packaging_work';self.work.mkdir(exist_ok=True)
        self.seal=self.control/'Step4_Phase15_Run_Evidence.json'
        self.nodes={};self.queue=[];self.evidence={};self.root_states={};self.checks=[];self.issues=[];self.mapping=[];self.derived=[];self.notebook_audits=[]
        self.env=environment();self.portable_map=None;self.resuming=self.seal.exists()
        cfg={k:v for k,v in self.config.items() if k not in ['EXISTING_PACKAGE_DIR','CREATE_ZIP']}
        immutable(self.work/'Configuration.json',jb(cfg))
        identity=self.work/'Creation.json'
        if identity.exists():self.created=json.loads(identity.read_text())['Created_At']
        else:self.created=datetime.now(TZ).isoformat();immutable(identity,jb({'Created_At':self.created,'Source_SHA256':source_sha}))
        immutable(self.work/'Consolidation_Environment.json',jb(self.env))
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Phase15_Consolidation_Source.py',self.source.read_bytes())
        immutable(self.package/'07_Code_and_Execution_Evidence/Phase15_Configuration.json',jb(cfg))
        immutable(self.package/'01_Plan_and_Governance/Receipt_Lineage_Closure_v2_PRESERVED.json',jb(PINNED['Receipt_Lineage_Closure']))
    def actual(self,logical):
        logical=str(logical).replace('\\','/')
        if self.portable_map is not None:
            require(logical in self.portable_map,'Original artifact not present in portable package: '+logical)
            return self.portable_root/self.portable_map[logical]
        prefix=PINNED['PROJECT']
        require(logical==prefix or logical.startswith(prefix+'/'),'Source is outside configured project: '+logical)
        p=(self.root/logical[len(prefix):].lstrip('/')).resolve();require(p.is_relative_to(self.root),'Source path escapes project')
        require(not p.is_relative_to(self.root/'Step4_Final_Submission'),'Submission cannot be its own source')
        return p
    def issue(self,key,detail,blocking=True,source=''):
        entry={'Issue_ID':key,'Status':'BLOCKING' if blocking else 'CAVEAT','Details':str(detail),'Source_Path':str(source)}
        if entry not in self.issues:self.issues.append(entry)
    def check(self,key,fn):
        try:details=fn();status='PASS'
        except Exception as exc:details=repr(exc);status='BLOCKED';self.issue(key,details)
        self.checks=[c for c in self.checks if c['Check_ID']!=key]
        self.checks.append({'Check_ID':key,'Status':status,'Scope':'PHASE15_PACKAGING_ONLY','Details':str(details)})
        print(key,status,str(details)[:230],flush=True);return status=='PASS'
    def add(self,logical,expected,phase,role,evidence='',required=True,binding='RECORDED_SHA256'):
        logical=str(logical).replace('\\','/')
        if not logical.startswith(PINNED['PROJECT']+'/'):
            if required:self.issue('OUTSIDE_PROJECT_SOURCE','Explicit relocation required for '+logical,True,evidence)
            return None
        if expected is not None:require(bool(re.fullmatch('[0-9a-fA-F]{64}',str(expected))),'Full SHA256 required: '+logical)
        expected=expected.lower() if expected else None
        reloc=self.config.get('HISTORICAL_HASH_RELOCATIONS',{}).get(logical+'|'+str(expected))
        source_logical=reloc or logical
        key=source_logical+'|'+str(expected)
        if key not in self.nodes:
            self.nodes[key]={'Logical_Path':source_logical,'Historical_Recorded_Paths':[logical],'Expected_SHA256':expected,'Source_Phases':[phase],'Roles':[role],'Evidence_Paths':[evidence] if evidence else [],'Required':required,'Binding':binding,'Status':'PENDING','Observed_SHA256':'','Packaged_Relative_Path':''};self.queue.append(key)
        else:
            n=self.nodes[key]
            for field,value in [('Historical_Recorded_Paths',logical),('Source_Phases',phase),('Roles',role),('Evidence_Paths',evidence)]:
                if value and value not in n[field]:n[field].append(value)
            n['Required']=n['Required'] or required
        return key
    def bind_entries(self,e,logical,phase):
        """Interpret only recognized hash/path schemas; never execute source content."""
        parent=str(PurePosixPath(logical).parent)
        for field in ['Source_Paths_And_Hashes','Observed_Source_Paths_And_Hashes','Input_Paths_And_Hashes','Source_Hashes','Sources','Input_Source_Hashes','Source_Paths_And_SHA256']:
            value=e.get(field,{})
            if isinstance(value,dict):
                for p,h in value.items():
                    if isinstance(h,str) and re.fullmatch('[0-9a-fA-F]{64}',h) and str(p).startswith(PINNED['PROJECT']+'/'):self.add(p,h,phase,'BOUND_SOURCE',logical)
        for field in ['Output_Files','Outputs']:
            value=e.get(field,{})
            if not isinstance(value,dict):continue
            for name,v in value.items():
                if isinstance(v,str) and re.fullmatch('[0-9a-fA-F]{64}',v):self.add(parent+'/'+name,v,phase,'SAVED_OUTPUT',logical)
                elif isinstance(v,dict):
                    p=v.get('Path',v.get('path'));h=v.get('SHA256',v.get('sha256'))
                    if p and h:self.add(p,h,phase,'SAVED_OUTPUT',logical)
        # Original IBM baseline evidence predates Output_Files schema.
        for name,p in e.get('Output_Paths',{}).items():
            h=e.get('Output_SHA256',{}).get(name)
            if h:self.add(p,h,phase,'SAVED_BASELINE_OUTPUT',logical)
        for field in ['Executed_Source','Code_Identity','Source_Identity_Receipt']:
            b=e.get(field)
            if isinstance(b,dict):
                p=b.get('Path',b.get('Source_Path'));h=b.get('SHA256',b.get('Source_SHA256'))
                if p and h:self.add(p,h,phase,'EXECUTED_SOURCE',logical)
        for v in e.get('Auxiliary_Files',[]):
            if isinstance(v,dict) and v.get('Path') and v.get('SHA256'):self.add(v['Path'],v['SHA256'],phase,'UNIT_AUXILIARY_EVIDENCE',logical)
        # Phase4 authoritative artifacts are the receipt-bound frozen snapshots.
        if 'Artifacts' in e and 'Execution_ID' in e:
            for name,b in e['Artifacts'].items():
                if isinstance(b,dict) and b.get('path') and b.get('sha256'):
                    frozen=PINNED['PROJECT']+'/04_environment/Phase4_Audit/'+e['Execution_ID']+'/Frozen_Artifact_Snapshot/'+PurePosixPath(b['path']).name
                    self.add(frozen,b['sha256'],'P4','FROZEN_'+name.upper(),logical)
    def discover(self):
        require(not self.resuming,'This package is sealed. Verify/read it or create a new package; do not alter a finalized Phase15 snapshot.')
        for label,spec in self.config['EVIDENCE'].items():self.add(spec['Path'],spec.get('SHA256'),label,'ROOT_EVIDENCE',required=True,binding='RECORDED_SHA256' if spec.get('SHA256') else 'EXPLICIT_PATH_AND_LINKED_IDENTITIES')
        for spec in self.config['AUTHORITIES']:self.add(spec['Path'],spec['SHA256'],spec['Phase'],spec['Role'])
        for path in self.config['MODELING_NOTEBOOK_PATHS']:self.add(path,None,'MODELING','HISTORICAL_MODELING_NOTEBOOK',binding='FIRST_PACKAGE_SNAPSHOT_OF_EXPLICIT_USER_PATH')
        if not self.config['MODELING_NOTEBOOK_PATHS']:self.issue('MODELING_NOTEBOOK_PATH_REQUIRED','Supply exact original modeling notebook path.')
        if self.config.get('INCLUDE_EXECUTION_HISTORY',True):
            for phase,logical_run in self.config['EXECUTION_RUNS'].items():
                folder=self.actual(logical_run)
                if not folder.is_dir():self.issue('MISSING_EXECUTION_RUN_'+phase,'Exact execution folder unavailable',True,logical_run);continue
                # Inventory all histories from this named run, never choose a latest attempt.
                for unit_name in ['Units','Blind_Units']:
                    units=folder/unit_name
                    if not units.exists():continue
                    for receipt in sorted(units.glob('*/Complete.json')):
                        logical=logical_run+'/'+str(receipt.relative_to(folder)).replace('\\','/')
                        self.add(logical,None,phase,'SAVED_UNIT_COMPLETION_RECEIPT',binding='OBSERVED_RECEIPT_LINKS_VALIDATED_DURING_PACKAGING')
                    for attempt in sorted(units.glob('*/Attempts/*')):
                        for path in sorted(attempt.iterdir()):
                            if path.is_file() and (path.suffix.lower()=='.log' or 'fail' in path.name.lower() or 'warning' in path.name.lower()):
                                logical=logical_run+'/'+str(path.relative_to(folder)).replace('\\','/')
                                self.add(logical,None,phase,'PRESERVED_ATTEMPT_HISTORY',binding='OBSERVED_HISTORY_SNAPSHOT_NOT_RETROSPECTIVE_APPROVAL')
        self._resolve_queue()
        # Frozen input manifest controls all model-ready and protected source copies.
        manifests=[n for n in self.nodes.values() if n['Status']=='VERIFIED' and PurePosixPath(n['Logical_Path']).name=='Step4_Input_Manifest.csv']
        for node in manifests:
            t=readcsv(self.actual(node['Logical_Path']))
            if {'Input_ID','Relative_Path','SHA256'}<=set(t):
                for r in t.to_dict('records'):self.add(r['Relative_Path'] if r['Relative_Path'].startswith('/') else PINNED['PROJECT']+'/'+r['Relative_Path'],r['SHA256'],'P3','VERIFIED_INPUT_'+r['Input_ID'],node['Logical_Path'])
        self._resolve_queue()
        # Preserve all outputs of discovered Complete.json receipts without repeating their fits.
        root_by_path={v['Path']:k for k,v in self.config['EVIDENCE'].items()}
        for node in self.nodes.values():
            if node['Status']=='VERIFIED' and node['Logical_Path'] in root_by_path:
                self.evidence[root_by_path[node['Logical_Path']]]=json.loads(self.actual(node['Logical_Path']).read_text(encoding='utf-8-sig'))
        return self.source_table()
    def _resolve_queue(self):
        processed=0
        while self.queue:
            key=self.queue.pop(0);n=self.nodes[key];p=None
            try:
                p=self.actual(n['Logical_Path']);require(p.is_file(),'Missing exact file: '+n['Logical_Path'])
                if p.stat().st_size>20*1024**2:print('HASH',p.name,f'{p.stat().st_size/1024**2:.1f} MB',flush=True)
                h=digest(p);expected=n['Expected_SHA256'];require(expected is None or h==expected,'SHA256 mismatch: '+n['Logical_Path']+' expected '+str(expected)+' actual '+h)
                old=self.work/'Source_Bindings'/((sha(n['Logical_Path'].encode()))+'.json')
                immutable(old,jb({'Path':n['Logical_Path'],'SHA256':h}))
                n.update(Status='VERIFIED',Observed_SHA256=h,File_Size_Bytes=p.stat().st_size)
                if p.suffix.lower()=='.json':
                    e=json.loads(p.read_text(encoding='utf-8-sig'))
                    if isinstance(e,dict):self.bind_entries(e,n['Logical_Path'],n['Source_Phases'][0])
                if p.suffix.lower()=='.ipynb':
                    b=json.loads(p.read_text(encoding='utf-8-sig'));codes=[c for c in b['cells'] if c['cell_type']=='code'];errors=sum(o.get('output_type')=='error' for c in codes for o in c.get('outputs',[]))
                    self.notebook_audits.append({'Source':n['Logical_Path'],'Code_Cells':len(codes),'Stored_Error_Outputs':errors,'Executed_By_Phase15':False,'Historical_Content_Modified':False})
                    self.issue('HISTORICAL_NOTEBOOK_EXECUTION_NOT_PROVEN','Stored errors='+str(errors)+'. Phase16 must distinguish historical output from a verified clean workflow run.',False,n['Logical_Path'])
            except Exception as exc:
                n.update(Status='MISSING_OR_INVALID',Failure=repr(exc))
                if n['Required']:self.issue('SOURCE_'+sha(key.encode())[:12],repr(exc),True,n['Logical_Path'])
            processed+=1
            if processed%100==0:print('SOURCE INVENTORY',processed,'checked;',len(self.queue),'queued',flush=True)
    def source_table(self):
        columns=['Original_Source_Path','Expected_SHA256','Observed_SHA256','Source_Phase','Role','Source_Evidence_Path','Required','Identity_Binding','Status','Details']
        return pd.DataFrame([{'Original_Source_Path':n['Logical_Path'],'Expected_SHA256':n['Expected_SHA256'] or 'NOT_PREVIOUSLY_PINNED; observed snapshot','Observed_SHA256':n['Observed_SHA256'],'Source_Phase':';'.join(sorted(n['Source_Phases'])),'Role':';'.join(sorted(n['Roles'])),'Source_Evidence_Path':';'.join(sorted(n['Evidence_Paths'])),'Required':n['Required'],'Identity_Binding':n['Binding'],'Status':n['Status'],'Details':n.get('Failure','')} for n in self.nodes.values()],columns=columns).sort_values(['Source_Phase','Original_Source_Path']).reset_index(drop=True)
    def output(self,label,name):
        require(label in self.evidence,'Missing verified evidence root: '+label)
        e=self.evidence[label];outs=e.get('Outputs',e.get('Output_Files',{}))
        candidates=[]
        for key,b in outs.items():
            if isinstance(b,dict):p=b.get('Path',b.get('path'))
            else:p=str(PurePosixPath(self.config['EVIDENCE'][label]['Path']).parent/PurePosixPath(key))
            if p and PurePosixPath(p).name==name:candidates.append(p)
        if not candidates and name in e.get('Output_Paths',{}):candidates=[e['Output_Paths'][name]]
        # Phase14 outputs contain historical versions as well as the final report.
        if label=='P14':
            exact=[p for p in candidates if str(PurePosixPath(p).parent)==e['Report_Directory']]
            if exact:candidates=exact
        require(len(set(candidates))==1,'Expected one exact evidence-bound artifact for '+label+'/'+name+'; candidates='+repr(candidates))
        logical=candidates[0];nodes=[n for n in self.nodes.values() if n['Logical_Path']==logical and n['Status']=='VERIFIED']
        require(nodes,'Artifact unavailable or invalid: '+logical);return self.actual(logical),logical
    def frame(self,label,name):return readcsv(self.output(label,name)[0])
    def validate_scopes(self):
        def primary():
            e=self.evidence['P9'];require(e['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE' and e['Completed_Outer_Evaluations']==300 and e['All_Phase9_Validation_Passed'] is True,'Primary evidence not complete')
            p=self.frame('P9','Step4_Primary_Experiment_Predictions.csv');status=self.frame('P9','Step4_Primary_Experiment_Status.csv')
            require(len(status)==20 and status.Status.eq('COMPLETE').all() and num(status.Validated_Outer_Evaluations).eq(15).all(),'Expected20 complete procedures/300 evaluations')
            require(len(p)==52470 and p.Experiment_ID.nunique()==20 and not p.duplicated(['Experiment_ID','Repetition','Row_ID']).any(),'Primary prediction scope/keys differ')
            require(set(p.Repetition)=={'1','2','3'} and p.Analysis_Role.eq('PRIMARY').all() and p.Weighting_Branch.eq('UNWEIGHTED').all(),'Primary table contaminated by another scope')
            require(p.groupby('Experiment_ID').Split_ID.nunique().eq(15).all(),'Expected15 outer evaluations per procedure')
            for _,g in p.groupby('Experiment_ID'):
                population=1470 if g.Dataset.iloc[0]=='IBM' else 279;positives=237 if g.Dataset.iloc[0]=='IBM' else 72
                require(g.groupby('Row_ID').size().eq(3).all() and g.Row_ID.nunique()==population,'Employee OOF multiplicity differs')
                require(g.groupby('Row_ID').Observed_Target.nunique().eq(1).all(),'Repeated employee targets disagree')
                require(num(g.drop_duplicates('Row_ID').Observed_Target).sum()==positives,'Primary target counts differ')
            for col in ['Uncalibrated_Probability','Calibrated_Probability']:
                x=num(p[col]);require(x.notna().all() and x.between(0,1).all(),'Invalid primary probabilities')
            require(np.array_equal(num(p.Predicted_Class).to_numpy(),(num(p.Calibrated_Probability)>=num(p.Selected_Threshold)).astype(int).to_numpy()),'Saved primary classes/thresholds differ')
            self.primary=p;return '20 procedures,300 outer evaluations,52470 main OOF rows; repetitions1â€“3 only; calibrated primary and raw comparison kept distinct.'
        self.check('PRIMARY_SCOPE',primary)
        def final_selection():
            require(self.evidence['P14']['Status']=='COMPLETE_RECORDED_INTERNAL_SELECTION','Phase14 not final')
            t=self.frame('P14','Step4_Final_Model_Selection_Register.csv');require(len(t)==2 and t.Status.eq('FINAL_RECORDED').all(),'Selection register not final')
            for c,p in PRINCIPALS.items():require(t[t.Cohort.eq(c)].Hierarchy_Selected_Procedure.tolist()==[p],'Principal selection conflict')
            self.final_selection=t;return 'Exact final principal procedures verified. Historical selection decision remains unchanged.'
        self.check('FINAL_PRINCIPAL_SELECTIONS',final_selection)
        def shortlist():
            e=self.evidence['P10_FINAL'];require(e['Status']=='READY_RECORDED_SHORTLIST' and e['Phase11_Allowed'] is True,'Shortlist not final')
            return 'Finalized shortlist remains distinct from Phase14 final principal selections.'
        self.check('FINAL_SHORTLIST',shortlist)
        def prototype():
            e=self.evidence['P8'];require(e['Status']=='VERIFIED' and e['Empirical_Reproducibility_Confirmed'] is True and not e['Missing_Or_Failed_Critical_Checks'],'Prototype verification incomplete')
            return 'Saved final prototype and independent-repeat evidence included; no prototype refit.'
        self.check('FINAL_PROTOTYPE_EVIDENCE',prototype)
        for bid,expected in [('12.1',300),('12.2',60),('12.3',300),('12.4',300),('12.5',300),('12.6',210),('12.7',30)]:
            def branch(bid=bid,expected=expected):
                e=self.evidence['P'+bid];require(e['Status'] in ['COMPLETE_VALIDATED','COMPLETE_VALIDATED_OUTER_RESULTS'] and e['Unique_Validated_Outer_Units']==expected,'Incomplete branch '+bid)
                if bid in ['12.1','12.4','12.5']:require(e['Interval_Status']=='COMPLETE_VALID_SUPPORT','Missing completed intervals for '+bid)
                return bid+': '+str(expected)+' saved validated outer evaluations; no rerun.'
            self.check('BRANCH_'+bid,branch)
        def supplement():
            e=self.evidence['P12_INTERVALS'];require(e['Training_Performed'] is False and e['Original_Report_Overwritten'] is False,'Unexpected interval refitting/overwrite')
            b={x['Branch']:x for x in e['Branch_Completion']};require(set(b)=={'12.2','12.3','12.6','12.7'} and all(x['Status']=='COMPLETE_VALID_SUPPORT' for x in b.values()),'Missing branch interval support')
            return 'All four later branches have a separate completed conditional interval supplement; no bootstrap recalculated.'
        self.check('PHASE12_INTERVAL_SUPPLEMENT',supplement)
        def fairness():
            e=self.evidence['P13'];require(e['Status']=='COMPLETE_EXPLORATORY_FAIRNESS' and e['Blind_Validated_Outer_Units']==30 and not e['Missing'],'Fairness not complete')
            counts=self.frame('P13','Step4_Fairness_Subgroup_Counts.csv');scope=self.frame('P13','Step4_Fairness_Scope_Register.csv');ap=self.frame('P13','Step4_Fairness_Aware_Predictions.csv');bp=self.frame('P13','Step4_Fairness_Blind_Predictions.csv')
            require(set(scope[scope.Attribute.eq('Sex_Gender_Category')].Reference_Group)=={'M'} and set(scope[scope.Attribute.eq('Age_Group')].Reference_Group)=={'30-39'},'Recorded reference groups differ')
            keys=['Reference_Procedure_ID','Repetition','Row_ID'];a=ap.sort_values(keys);b=bp.sort_values(keys);require(not a.duplicated(keys).any() and not b.duplicated(keys).any(),'Duplicate fairness prediction keys')
            for c in keys+['Outer_Fold','Split_ID','Observed_Target']:require(np.array_equal(a[c].to_numpy(),b[c].to_numpy()),'Unmatched fairness '+c)
            for c,n in [('IBM',1470),('HR_Primary',279)]:require(num(counts[counts.Cohort.eq(c)&counts.Attribute.eq('OVERALL')].Unique_Employees).tolist()==[n],'Fairness counts use repeated records')
            p=num(counts.Positive_Employees);n=num(counts.Negative_Employees);expected=np.where(np.minimum(p,n)<10,'COUNTS_ONLY',np.where(np.minimum(p,n)<20,'STRONG_INSTABILITY_WARNING','EXPLORATORY_WITH_UNCERTAINTY'));require(np.array_equal(expected,counts.Sufficiency_Tier),'Subgroup sufficiency rule mismatch')
            res=self.frame('P13','Step4_Fairness_Results.csv');small=res.Sufficiency_Tier.eq('COUNTS_ONLY');require(res.loc[small,'Point_Estimate'].eq('').all(),'Suppressed group contains performance estimate')
            return 'Matched1â€“3 repetitions, unique employee counts, recorded reference directions and subgroup suppression retained. No fairness certification.'
        self.check('FAIRNESS_SCOPE_AND_COUNTS',fairness)
        def linked():
            e=self.evidence['P14_FAIRNESS_SUPPLEMENT'];require(e['Phase14_Original_Evidence_SHA256']==self.config['EVIDENCE']['P14']['SHA256'] and e['Fairness_Evidence_SHA256']==self.config['EVIDENCE']['P13']['SHA256'] and e['Principal_Selections_Unchanged'] is True,'Phase14 fairness supplement links differ')
            return 'Separate fairness supplement linked to original principal selection; no historical rewrite.'
        self.check('FAIRNESS_SELECTION_LINK',linked)
        self.check('PLAN_LINEAGE',self.plan_lineage)
        print('Phase15 checks are packaging checks; no Phase16 methodological completion claimed.',flush=True)
        return pd.DataFrame(self.checks)
    def plan_lineage(self):
        p4=self.evidence['P4'];p5=self.evidence['P5'];c=PINNED['Receipt_Lineage_Closure']
        require(p4['Source_Plan_SHA256']==c['Source_Plan_SHA256'] and p4['Frozen_Plan_SHA256']==p5['Frozen_Plan_SHA256']==c['Frozen_Plan_SHA256'],'Historical source/frozen plan lineage conflict')
        return 'Source plan '+c['Source_Plan_SHA256']+' and governing frozen plan '+c['Frozen_Plan_SHA256']+' retained separately.'
    def origin_phase(self,logical,fallback='PHASE15'):
        rules=[('/08_primary_experiments/','P9'),('/09_shortlist_stability/','P11'),('/11_fairness/','P13'),('/12_results/PHASE14_','P14'),('/12_results/PHASE10_CONFIRMED_','P10_FINAL'),('/12_results/PHASE10_','P10_INITIAL'),('/06_baselines/','P6'),('/05_fold_manifests/','P5'),('/04_environment/','P4'),('/03_input_verification/','P3'),('/01_analysis_plan/','GOVERNANCE'),('/02_governance_registers/','GOVERNANCE'),('/07_prototype/','P7_P8')]
        for text,phase in rules:
            if text in logical:return phase
        m=re.search(r'/P12_12_([1-7])(?:_|/)',logical)
        if m:return 'P12.'+m.group(1)
        return 'P12_SHARED' if '/10_sensitivity_robustness/' in logical else fallback
    def destination(self,n):
        phase=self.origin_phase(n['Logical_Path'],sorted(n['Source_Phases'])[0]);p=n['Logical_Path'];name=PurePosixPath(p).name
        if name.endswith(('.py','.ipynb','.log')) or '/Attempts/' in p or '/Units/' in p or '/Blind_Units/' in p or 'Identity' in name or 'Failure' in name:return '07_Code_and_Execution_Evidence/'+phase+'/'+n['Observed_SHA256'][:16]+'/'+name
        if 'manifest' in name.lower() and ('fold' in name.lower() or 'input' in name.lower()) or '/Verified_Source_Copies/' in p:return '02_Input_and_Fold_Records/'+n['Observed_SHA256'][:16]+'/'+name
        if phase.startswith('P12.') or '/10_sensitivity_robustness/' in p:return '04_Comparisons_and_Robustness/'+phase+'/'+n['Observed_SHA256'][:16]+'/'+name
        if '/11_fairness/' in p:return '05_Fairness/'+n['Observed_SHA256'][:16]+'/'+name
        if phase in ['P4','P5'] or '/01_analysis_plan/' in p or '/02_governance_registers/' in p or '/04_environment/' in p:return '01_Plan_and_Governance/'+n['Observed_SHA256'][:16]+'/'+name
        if name.endswith(('.html','.md','.docx')) or 'Selection' in name or 'Decision' in name:return '06_Reports/'+phase+'/'+n['Observed_SHA256'][:16]+'/'+name
        return '03_Predictions_and_Results/'+phase+'/'+n['Observed_SHA256'][:16]+'/'+name
    def copy_sources(self):
        require(not self.seal.exists(),'Package already sealed; create a new package for changes')
        bybytes={};copied=0;total=sum(n['Status']=='VERIFIED' for n in self.nodes.values())
        for key,n in sorted(self.nodes.items()):
            if n['Status']!='VERIFIED':continue
            try:
                source=self.actual(n['Logical_Path']);h=n['Observed_SHA256'];require(digest(source)==h,'Source changed after readiness: '+n['Logical_Path'])
                dedup=(h,source.suffix.lower())
                relative=bybytes.get(dedup,self.destination(n));target=self.package/relative
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists():require(digest(target)==h,'Existing copied artifact changed: '+relative)
                else:
                    temp=target.parent/('.partial_'+uuid.uuid4().hex[:12]);shutil.copyfile(source,temp);require(digest(temp)==h,'Copy checksum mismatch');os.replace(temp,target)
                bybytes[dedup]=relative;n['Packaged_Relative_Path']=relative;copied+=1
            except Exception as exc:
                n.update(Status='COPY_FAILED',Failure=repr(exc));self.issue('COPY_'+sha(key.encode())[:12],repr(exc),True,n['Logical_Path']);continue
            if copied%100==0 or copied==total:print('COPIED',copied,'/',total,'verified source identities;',len(bybytes),'unique files',flush=True)
        self.write_source_map();return copied
    def write_source_map(self):
        rows=[]
        for n in self.nodes.values():
            rows.append({'Original_Source_Path':n['Logical_Path'],'Packaged_Relative_Path':n['Packaged_Relative_Path'],'Source_SHA256':n['Observed_SHA256'],'Role':';'.join(sorted(n['Roles'])),'Source_Phase':';'.join(sorted(n['Source_Phases'])),'Source_Evidence_Path':';'.join(sorted(n['Evidence_Paths'])),'Identity_Binding':n['Binding'],'Packaging_Status':'COPIED_VERIFIED' if n['Packaged_Relative_Path'] else n['Status']})
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv',csvbytes(pd.DataFrame(rows).sort_values(['Original_Source_Path','Source_SHA256'])))
    def role(self,requested,label,name,scope):
        try:
            _,logical=self.output(label,name);n=next(n for n in self.nodes.values() if n['Logical_Path']==logical and n['Status']=='VERIFIED');require(n['Packaged_Relative_Path'],'Copy authoritative artifacts first')
            row={'Requested_Artifact_Role':requested,'Actual_Packaged_Relative_Path':n['Packaged_Relative_Path'],'Original_Source_Path':logical,'Source_SHA256':n['Observed_SHA256'],'Source_Phase':label,'Analysis_Scope':scope,'Transformation':'BYTE_IDENTICAL_COPY','Status':'AVAILABLE'}
        except Exception as exc:self.issue('ROLE_'+requested+'_'+label,str(exc));row={'Requested_Artifact_Role':requested,'Actual_Packaged_Relative_Path':'','Original_Source_Path':'','Source_SHA256':'','Source_Phase':label,'Analysis_Scope':scope,'Transformation':'NONE','Status':'MISSING'}
        self.mapping.append(row)
    def authoritative_roles(self):
        specs=[('Step4_Statistical_Analysis_Plan_v3.docx',next(x['Path'] for x in self.config['AUTHORITIES'] if x['Role']=='GOVERNING_FROZEN_PLAN'),'Governing frozen plan; original source version and lineage preserved separately')]
        for name in ['Step4_Change_and_Deviation_Register.csv','Step4_Input_Manifest.csv','Step4_Experiment_Register.csv','Step4_Random_Seed_Register.csv','Step4_Hyperparameter_Search_Register.csv','Step4_Environment_Record.csv']:
            p4=self.evidence.get('P4',{});path=PINNED['PROJECT']+'/04_environment/Phase4_Audit/'+str(p4.get('Execution_ID','MISSING'))+'/Frozen_Artifact_Snapshot/'+name
            specs.append((name,path,'Receipt-bound frozen original; later supplements remain separate'))
        for name in ['Step4_Outer_Fold_Manifest.csv','Step4_Inner_Fold_Manifest.csv','Step4_Auxiliary_Fold_Manifest.csv']:specs.append((name,PINNED['PROJECT']+'/05_fold_manifests/'+name,'Frozen outer/inner or threshold/calibration auxiliary partitions'))
        for requested,logical,scope in specs:
            nodes=[n for n in self.nodes.values() if n['Logical_Path']==logical and n.get('Packaged_Relative_Path') and n['Status']=='VERIFIED']
            if nodes:
                require(len({n['Observed_SHA256'] for n in nodes})==1,'Conflicting authoritative identities: '+logical);n=nodes[0]
                self.mapping.append({'Requested_Artifact_Role':requested,'Actual_Packaged_Relative_Path':n['Packaged_Relative_Path'],'Original_Source_Path':logical,'Source_SHA256':n['Observed_SHA256'],'Source_Phase':'FROZEN_GOVERNANCE','Analysis_Scope':scope,'Transformation':'BYTE_IDENTICAL_COPY','Status':'AVAILABLE'})
            else:self.issue('AUTHORITATIVE_ROLE_'+requested,'Missing exact frozen artifact: '+logical)
    def derived_csv(self,name,table,sources,filters,keys,transform,folder='03_Predictions_and_Results'):
        path=self.package/folder/name;immutable(path,csvbytes(table))
        paths=[]
        for label,source_name in sources:
            try:p,logical=self.output(label,source_name);paths.append({'Path':logical,'SHA256':digest(p)})
            except Exception as exc:paths.append({'Unavailable':str(exc)})
        record={'Artifact':str(path.relative_to(self.package)),'Sources':paths,'Filters':filters,'Keys':keys,'Transformation':transform,'Models_Fitted':0,'Predictions_Generated':0,'Intervals_Recalculated':0}
        immutable(path.with_suffix('.provenance.json'),jb(record));self.derived.append(record)
        self.mapping.append({'Requested_Artifact_Role':name,'Actual_Packaged_Relative_Path':str(path.relative_to(self.package)),'Original_Source_Path':json.dumps(paths,sort_keys=True),'Source_SHA256':'N/A_DERIVED','Source_Phase':'PHASE15_DERIVED','Analysis_Scope':filters,'Transformation':transform,'Status':'AVAILABLE'})
        return path
    def consolidate(self):
        self.mapping=[];self.derived=[]
        recipes=[('Step4_Out_of_Fold_Predictions.csv','P9','Step4_Primary_Experiment_Predictions.csv','Primary20 procedures; repetitions1â€“3 only'),('Step4_Outer_Fold_Results.csv','P9','Step4_Primary_Outer_Fold_Results.csv','Primary saved outer-fold metric rows; streams explicit'),('Step4_Aggregated_Performance.csv','P10_INITIAL','Step4_Aggregated_Performance.csv','Saved common-three primary summaries; mean fold and repetition-pooled metrics distinct'),('Step4_Threshold_Register.csv','P9','Step4_Primary_Threshold_Register.csv','Primary training-selected per-outer-evaluation MCC thresholds'),('Step4_Shortlist_Stability_Results.csv','P11','Step4_Shortlist_Stability_Results.csv','Original three and conditional five repetition scopes remain separately labeled'),('Step4_Model_Selection_Register.csv','P10_FINAL','Step4_Model_Selection_Register.csv','Historical shortlist register, not final principal choice'),('Step4_Final_Model_Selection_Register.csv','P14','Step4_Final_Model_Selection_Register.csv','Final researcher principal decision; historical fairness status supplemented separately')]
        for role,label,name,scope in recipes:self.role(role,label,name,scope)
        for bid,name in [('12.1','Step4_HR_Target_Sensitivity_Results.csv'),('12.2','Step4_Elastic_Net_Sensitivity_Results.csv'),('12.3','Step4_Robustness_Results.csv'),('12.4','Step4_Robustness_Results.csv'),('12.5','Step4_Robustness_Results.csv'),('12.6','Step4_Feature_Block_Ablation_Results.csv'),('12.7','Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv')]:self.role(name,'P'+bid,name,'Branch'+bid+'; separate saved scope, no union with primary')
        for name in ['Step4_Fairness_Results.csv','Step4_Fairness_Aware_Blind_Comparison.csv','Step4_Fairness_Subgroup_Counts.csv','Step4_Fairness_Disparities.csv','Step4_Fairness_Verification.csv','Step4_Fairness_Scope_Register.csv','Step4_Fairness_Blind_Predictions.csv']:self.role(name,'P13',name,'Matched awareâ€“blind repetitions1â€“3; sparse groups suppressed; HR exploratory references withheld where absent')
        self.check('BASELINE_CONSOLIDATION',self.baselines)
        self.check('STABILITY_REPETITION_SEPARATION',self.stability)
        self.check('CORE_EXTENDED_COMPARISON',self.core_extended)
        self.check('CALIBRATION_RESULT_EXTRACTION',self.calibration)
        self.check('SAVED_BRANCH_REPORT_SUMMARIES',self.branch_summaries)
        self.check('RECORDED_REQUIREMENTS',self.requirements)
        self.check('DOCUMENTED_CHANGE_LOG',self.change_log)
        self.authoritative_roles()
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Requested_Result_Role_Map.csv',csvbytes(pd.DataFrame(self.mapping)))
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Derivation_Register.json',jb(self.derived))
        return pd.DataFrame(self.mapping)
    def baselines(self):
        for kind in ['Predictions','Results']:
            names=[('BASELINE_IBM','Step4_Baseline_'+kind+'.csv'),('BASELINE_HR','Step4_HR_Primary_Baseline_'+kind+'.csv')];parts=[]
            for label,name in names:
                t=self.frame(label,name).copy()
                if label=='BASELINE_IBM':require(t.Dataset.eq('IBM').all(),'IBM baseline scope differs');t['Target_Version']='IBM'
                else:require(t.Dataset.eq('HR').all() and t.Target_Version.eq('Primary').all(),'HR Primary baseline scope differs')
                t['Source_Phase']='PHASE6_REFERENCE_BASELINES';t['Source_Artifact']=self.output(label,name)[1];parts.append(t)
            t=pd.concat(parts,ignore_index=True,sort=False).fillna('')
            if kind=='Predictions':
                require(len(t)==15741 and not t.duplicated(['Dataset','Target_Version','Baseline_Type','Repetition','Row_ID']).any(),'Baseline count/key conflict')
                require(t.Analysis_Role.eq('Reference_Baseline').all(),'Baseline entered model-selection role')
            self.derived_csv('Step4_Baseline_'+kind+'.csv',t,names,'IBM and HR Primary cohort reference baselines only',['Dataset','Target_Version','Baseline_Type','Repetition','Row_ID'] if kind=='Predictions' else ['Dataset','Target_Version','Baseline_Type','Summary_Level','Repetition','Outer_Fold','Metric'],'Concatenate disjoint cohorts; add IBM Target_Version from verified evidence; preserve blank probabilities and N/A reasons. No duplication for Extended; applicability documented separately.')
        e=self.evidence['BASELINE_HR'];require(e['Core_Extended_Applicability'],'Missing HR baseline applicability evidence')
        p9=self.evidence['P9'];require(any(x['Check_ID']=='EXISTING_BASELINES' and x['Status']=='PASS' for x in p9['Readiness_Checks']),'Phase9 did not verify baseline applicability')
        immutable(self.package/'03_Predictions_and_Results/Baseline_Applicability.json',jb({'Phase9_Readiness':'EXISTING_BASELINES PASS','HR_Recorded_Applicability':e['Core_Extended_Applicability'],'Reuse':'Cohort baselines apply to verified matched Core/Extended populations; rows remain stored once, not duplicated.','Source_Evidence':self.config['EVIDENCE']['BASELINE_HR']}))
        return '15741 baseline prediction rows; cohorts disjoint; intentional N/A scores retained; no baseline rerun.'
    def stability(self):
        s=self.frame('P11','Step4_Shortlist_Stability_Predictions.csv');p=self.frame('P9','Step4_Primary_Experiment_Predictions.csv');keys=['Experiment_ID','Repetition','Outer_Fold','Row_ID'];require(not s.duplicated(keys).any(),'Duplicate stability prediction keys')
        overlap=s[num(s.Repetition).isin([1,2,3])]
        if len(overlap):
            merged=overlap.merge(p,on=keys,how='left',validate='one_to_one',suffixes=('_stability','_primary'),indicator=True);require(merged._merge.eq('both').all(),'Stability overlap absent from primary')
            for col in ['Split_ID','Observed_Target','Candidate_ID','Selected_Hyperparameters','Predicted_Class']:require(merged[col+'_stability'].equals(merged[col+'_primary']),'Overlapping stability/primary records disagree: '+col)
            for col in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Threshold']:require(np.allclose(num(merged[col+'_stability']),num(merged[col+'_primary']),atol=1e-12,rtol=1e-12),'Overlapping stability values differ: '+col)
        new=s[num(s.Repetition).isin([4,5])].copy();require(len(new)==6438 and new.Experiment_ID.nunique()==3 and set(new.Repetition)=={'4','5'},'Expected6438 additional shortlisted prediction rows')
        self.derived_csv('Step4_Stability_New_Repetitions_Only.csv',new,[('P11','Step4_Shortlist_Stability_Predictions.csv'),('P9','Step4_Primary_Experiment_Predictions.csv')],'Only additional repetitions4 and5; primary three repetitions not duplicated',keys,'Validate any overlapping rows for exact identity/numerical agreement before excluding them; retain only4/5. Primary prediction table is unchanged.')
        return '6438 new stability rows only; any original-three overlap checked before exclusion. No five-versus-three head-to-head ranking.'
    def core_extended(self):
        p=self.frame('P9','Step4_Primary_Experiment_Predictions.csv');idkeys=['Dataset','Target_Version','Model','Repetition','Outer_Fold','Row_ID'];core=p[p.Configuration.eq('Core')];ext=p[p.Configuration.eq('Extended')]
        require(not core.duplicated(idkeys).any() and not ext.duplicated(idkeys).any(),'Duplicate matched Core/Extended records')
        pair=core.merge(ext,on=idkeys,how='outer',validate='one_to_one',suffixes=('_Core','_Extended'),indicator=True);require(pair._merge.eq('both').all(),'Core/Extended cohorts not matched');require(pair.Observed_Target_Core.equals(pair.Observed_Target_Extended),'Matched target labels disagree')
        m=self.frame('P9','Step4_Primary_Outer_Fold_Results.csv');m=m[m.Summary_Level.eq('OUTER_SPLIT')];keys=['Dataset','Target_Version','Model','Repetition','Outer_Fold','Probability_Stream','Metric'];a=m[m.Configuration.eq('Core')];b=m[m.Configuration.eq('Extended')]
        require(not a.duplicated(keys).any() and not b.duplicated(keys).any(),'Duplicate matched fold metrics')
        t=a.merge(b,on=keys,how='outer',validate='one_to_one',suffixes=('_Core','_Extended'),indicator=True);require(t._merge.eq('both').all(),'Matched fold metric keys differ')
        t['Extended_Minus_Core']=num(t.Value_Extended)-num(t.Value_Core);t['Difference_Status']=np.where(t.Status_Core.eq('OK')&t.Status_Extended.eq('OK'),'OK','UNAVAILABLE_PRESERVE_SOURCE_REASON');t.loc[t.Difference_Status.ne('OK'),'Extended_Minus_Core']=np.nan
        t['Analysis_Role']='PRIMARY_CONFIGURATION_COMPARISON';t['Difference_Direction']='EXTENDED_MINUS_CORE';t['Inference']='Descriptive matched-fold differences only; no new tests, intervals or equivalence claim';t=t.drop(columns='_merge')
        self.derived_csv('Step4_Core_Extended_Comparison.csv',t,[('P9','Step4_Primary_Outer_Fold_Results.csv'),('P9','Step4_Primary_Experiment_Predictions.csv')],'Matched primary common three repetitions; all metric/stream identifiers retained',keys,'One-to-one Core/Extended join and Extended minus Core for available metrics only; no cross-cohort AP ranking.',folder='04_Comparisons_and_Robustness')
        return 'Matched employee/target agreement and per-fold configuration differences verified.'
    def calibration(self):
        t=self.frame('P10_INITIAL','Step4_Aggregated_Performance.csv');t=t[t.Metric.isin(['Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept'])].copy();require(len(t)>0,'Missing saved calibration summaries')
        self.derived_csv('Step4_Calibration_Results.csv',t,[('P10_INITIAL','Step4_Aggregated_Performance.csv')],'Primary common-three saved calibration diagnostics; raw/calibrated distinct',['Procedure_ID','Probability_Stream','Metric'],'Filter saved diagnostic rows without recomputing calibration or intervals. Training-side OOF calibration evidence remains separately copied.')
        return 'Saved calibration diagnostics extracted; no fitted calibrator or outcome-driven probability-stream switch.'
    def branch_summaries(self):
        frames=[];sources=[]
        for bid,name in [('12.1','Step4_HR_Target_Sensitivity_Results.csv'),('12.2','Step4_Elastic_Net_Sensitivity_Results.csv'),('12.3','Step4_Robustness_Results.csv'),('12.4','Step4_Robustness_Results.csv'),('12.5','Step4_Robustness_Results.csv'),('12.6','Step4_Feature_Block_Ablation_Results.csv'),('12.7','Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv')]:
            try:t=self.frame('P'+bid,name)
            except Exception as exc:self.issue('BRANCH_SUMMARY_'+bid,str(exc));continue
            sources.append(('P'+bid,name));t=t[t.Probability_Stream.eq('CALIBRATED')].copy()
            keys=[c for c in ['Procedure_ID','Variant','Dataset','Target_Version','Configuration','Model','Probability_Stream','Metric'] if c in t]
            saved=t[t.Summary_Level.isin(['MEAN','FOLD_MEAN'])].copy()
            if len(saved):
                saved=saved[keys+['Value','Status']];saved['Summary_Estimand']='SAVED_MEAN_OUTER_FOLD';saved['Branch_ID']=bid;frames.append(saved)
            else:
                pooled=t[t.Summary_Level.eq('REPETITION_POOLED')]
                for identity,g in pooled.groupby(keys,dropna=False):
                    require(not g.duplicated('Repetition').any(),'Duplicate saved pooled branch metric')
                    available=set(g.Repetition)=={'1','2','3'} and g.Status.eq('OK').all() and num(g.Value).notna().all()
                    row=dict(zip(keys,identity));row.update(Value=float(num(g.Value).mean()) if available else '',Status='OK' if available else 'UNAVAILABLE_PRESERVE_SOURCE_REASON',Summary_Estimand='MEAN_OF_SAVED_REPETITION_POOLED_VALUES',Branch_ID=bid);frames.append(pd.DataFrame([row]))
        require(frames,'No saved branch summaries available');combined=pd.concat(frames,ignore_index=True,sort=False).fillna('')
        self.derived_csv('Step4_Seven_Branch_Report_Summaries.csv',combined,sources,'Calibrated saved branch means; where absent, descriptive mean of all three valid saved repetition-pooled metrics',['Branch_ID','Procedure_ID','Variant','Probability_Stream','Metric'],'Retain saved fold means or average three saved pooled values with explicit estimand. No new predictions, hypothesis tests or uncertainty calculations.',folder='04_Comparisons_and_Robustness')
        return 'All branch report summary estimands explicitly labeled; no expensive analysis repeated.'
    def requirements(self):
        versions=self.evidence['P9']['Software'];text='# Recorded Phase9 modeling environment, not the Phase15 runtime\n# Historical Python '+versions['Python']+'; phase-specific records preserve documented patch changes.\n'
        for name in ['numpy','pandas','scipy','scikit-learn','xgboost','lightgbm','catboost','joblib','threadpoolctl']:
            require(versions.get(name) not in [None,'MISSING'],'Unrecorded modeling package: '+name);text+=name+'=='+versions[name]+'\n'
        immutable(self.package/'requirements.txt',text.encode());records={}
        for label,e in self.evidence.items():
            for field in ['Software','Package_Versions','Environment','Actual_Observed_Software','Required_Environment']:
                if isinstance(e.get(field),dict):records.setdefault(label,{})[field]=e[field]
            if 'Python' in e:records.setdefault(label,{})['Python']=e['Python']
            if 'Optimization_Amendment' in e:records.setdefault(label,{})['Optimization_Amendment']=e['Optimization_Amendment']
        records['PHASE15_CONSOLIDATION_ONLY']=self.env
        immutable(self.package/'07_Code_and_Execution_Evidence/Phase_Specific_Environment_Records.json',jb(records))
        return 'requirements.txt uses recorded nine-package Phase9 model versions; phase-specific and consolidation environments preserved separately.'
    def change_log(self):
        rows=[]
        for n in self.nodes.values():
            if n['Status']!='VERIFIED':continue
            name=PurePosixPath(n['Logical_Path']).name
            if name=='Step4_Change_and_Deviation_Register.csv':
                for i,r in enumerate(readcsv(self.actual(n['Logical_Path'])).to_dict('records')):
                    rows.append({'Change_ID':'FROZEN_'+n['Observed_SHA256'][:8]+'_'+str(i),'Category':'FROZEN_METHODOLOGICAL_AND_GOVERNANCE_RECORD','Documented_Date':r.get('Date',r.get('Decision_Date',r.get('Change_Date',''))),'Attribution':r.get('Requested_By',r.get('Changed_By',r.get('Recorded_By',''))),'Approval_Claim':'AS_ORIGINALLY_RECORDED; no new authentication','Source_Path':n['Logical_Path'],'Source_SHA256':n['Observed_SHA256'],'Original_Record_JSON':json.dumps(r,sort_keys=True,ensure_ascii=False)})
            if name.endswith('.json') and ('Decision' in name or 'Compatibility' in name or 'Amendment' in name or 'Clarification' in name):
                e=json.loads(self.actual(n['Logical_Path']).read_text(encoding='utf-8-sig'))
                if isinstance(e,dict):rows.append({'Change_ID':'DOCUMENTED_'+n['Observed_SHA256'][:16],'Category':'ENVIRONMENT_CHANGE' if any(x in name for x in ['Compatibility','Runtime','Python']) else 'IMPLEMENTATION_CLARIFICATION' if 'Clarification' in name else 'RECORDED_RESEARCHER_DECISION_OR_AMENDMENT','Documented_Date':e.get('Decision_Date',e.get('Actual_Decision_Date',e.get('Confirmation_Date',e.get('Recorded_At','')))),'Attribution':e.get('Decision_Maker',e.get('Decided_By',e.get('Researcher',''))),'Approval_Claim':'Preserve source attribution; packaging adds no approval','Source_Path':n['Logical_Path'],'Source_SHA256':n['Observed_SHA256'],'Original_Record_JSON':json.dumps(e,sort_keys=True,ensure_ascii=False)})
        rows.append({'Change_ID':'PHASE15_PACKAGE','Category':'PACKAGING_ONLY','Documented_Date':self.created,'Attribution':'Phase15 consolidation notebook executed by researcher','Approval_Claim':'No scientific change or supervisor approval claimed','Source_Path':str(self.source),'Source_SHA256':self.source_sha,'Original_Record_JSON':json.dumps({'Copies_Only':True,'Models_Fitted':0,'Historical_Changes':0})})
        t=pd.DataFrame(rows).drop_duplicates('Change_ID').sort_values('Change_ID');immutable(self.package/'01_Plan_and_Governance/Step4_Change_Log.csv',csvbytes(t));return str(len(t))+' documented source records and packaging operations; original dates preserved where supplied.'

"""Report and package-finalization methods; appended to the packaging-only source."""

class SubmissionConsolidator(Consolidator):
    def sections(self):
        sections=[]
        def add(title,text):sections.append({'Heading':title,'Paragraphs':[text],'Tables':[]})
        def tab(t,cols,caption):
            if len(t):sections[-1]['Tables'].append({'Caption':caption,'Columns':cols,'Rows':t[cols].fillna('').astype(str).values.tolist()})
        def get(label,name):
            try:return self.frame(label,name)
            except Exception as exc:self.issue('REPORT_'+label+'_'+name,str(exc));return pd.DataFrame()
        add('Purpose and principal decisions','This report brings together the saved internal modeling evidence for supervisor review. Hawraa Slaiman recorded IBM Extended standard L2 logistic regression and HR Primary Core standard L2 logistic regression as the principal procedures on 1 November 2026. Fairness findings qualify practical interpretation without rewriting these performance-based selections. Phase15 prepares artifacts only; Step4 completion and permission to proceed to Step5 remain subject to Phase16.')
        add('Study populations and targets','IBM contains1470 employees and237 positive Attrition records. HR Primary contains279 employees and72 positives, using the approved clear-voluntary-resignation definition. HR sensitivity A uses295 employees and88 positives; sensitivity B uses311 employees and104 positives. IBM cannot distinguish voluntary and involuntary departures. These target definitions and eligible cohorts differ: cross-dataset AP is not a common-cohort ranking and complete target equivalence is not assumed.')
        add('Feature configurations and internal compensation','IBM Core and Extended use12 and30 approved source predictors; HR Core and Extended use6 and11. MonthlyIncome for IBM and Salary for HR retain their natural internal definitions. No Step5 compensation mapping or transfer transformation is introduced. Identifiers, outcomes and protected-file-only attributes are excluded from X. The verified predictor lists, plan and approved preprocessing clarifications are included; no new preprocessing map is fabricated.')
        add('Nested validation and leakage controls','The main comparison uses three repetitions of five outer folds, with outer seeds42,142 and242. Candidates are evaluated using four inner folds, uncalibrated mean Average Precision and frozen eligibility and tie rules. Training-only preprocessing is fitted inside each partition. Candidate selection precedes three-fold sigmoid calibration with ensemble=False. Four-fold training-side calibrated OOF predictions support the MCC threshold. Each held-out threshold fold is excluded from base-model and calibrator fitting. MCC ties within1e-12 prefer the higher cutoff. Outer-test outcomes evaluate the procedure only. Phase15 preserves the saved evidence; Phase16 must finish the final methodological verification.')
        add('Reference baselines','The saved majority-class, training-prevalence and stratified-random baselines are reference procedures, not eligible principal competitors. Baselines are stored once per cohort. Core/Extended applicability must come from verified cohort/fold alignment. Majority-class probability metrics are intentionally unavailable; missing score fields and reasons are preserved.')
        try:
            b=readcsv(self.package/'03_Predictions_and_Results/Step4_Baseline_Results.csv');b=b[b.Summary_Level.eq('FOLD_MEAN')&b.Metric.isin(['Average_Precision','MCC','Brier_Score'])];tab(b,['Dataset','Baseline_Type','Metric','Value','Metric_Status'],'Saved mean outer-fold baseline metrics. N/A is not replaced by zero.')
        except Exception as exc:sections[-1]['Paragraphs'].append('Baseline summary unavailable: '+str(exc))
        primary=get('P10_INITIAL','Step4_Aggregated_Performance.csv')
        add('Primary model comparison','The primary experiment suite contains20 procedures and300 outer evaluations. Calibrated probabilities remain primary; raw probabilities are a separate comparison. AP is the non-interpolated Average Precision definition, not trapezoidal PR-AUC. Mean outer-fold AP and mean repetition-pooled AP estimate different quantities. Conditional intervals describe saved-prediction repetition-pooled metrics and exclude retraining and model-selection uncertainty.')
        if len(primary):
            p=primary[primary.Probability_Stream.eq('CALIBRATED')&primary.Metric.eq('Average_Precision')].copy();p['_rank']=num(p.Mean);p=p.sort_values(['Dataset','_rank'],ascending=[True,False]);tab(p,['Dataset','Configuration','Model_Family','Mean','SD','Mean_Repetition_Pooled'],'Saved calibrated AP within each cohort. Mean and SD are fold statistics; pooled AP is separate.')
        add('Core and Extended comparison','Core and Extended are paired by cohort, target, family, repetition, fold, stream and metric after employee and target alignment checks. The descriptive difference is Extended minus Core. Overlapping folds are not independent observations; these differences are not a new hypothesis test or equivalence claim. The selected IBM procedure uses Extended; the selected HR procedure uses Core. The full comparison table preserves diagnostic unavailability.')
        stability=get('P11','Step4_Shortlist_Stability_Descriptive_Summaries.csv')
        add('Shortlist and five repetition stability','The finalized Phase10 shortlist is distinct from the final Phase14 selection. Phase11 adds repetitions4 and5, with outer seeds342 and442, only for the recorded shortlist. Original three-repetition results remain identifiable. Additional stability predictions are separate from the main OOF table. Five-repetition shortlist evidence is conditional on selection and cannot be used as an equal-schedule comparison against procedures run only three times.')
        if len(stability):tab(stability[stability.Probability_Stream.eq('CALIBRATED')&stability.Metric.eq('Average_Precision')],['Procedure_ID','Analysis_Scope','Mean','SD','Worst_Fold_Value'],'Saved AP stability summaries with the original and extended schedules explicitly identified.')
        add('Calibration and thresholds','Calibration findings are mixed. They assess the prescribed sigmoid stream and do not authorize retrospective stream switching. Every outer evaluation retains its own training-selected MCC cutoff. No global or subgroup-specific cutoff is selected during consolidation. Raw diagnostics, calibration-training evidence, threshold curves, warnings and unavailable diagnostic reasons remain in the package.')
        if len(primary):tab(primary[primary.Procedure_ID.isin(PRINCIPALS.values())&primary.Metric.isin(['Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept'])],['Procedure_ID','Probability_Stream','Metric','Mean','Mean_Repetition_Pooled'],'Saved probability diagnostics for the principal procedures; fold and pooled means remain distinct.')
        branches=[('12.1','HR target A and B','Step4_HR_Target_Sensitivity_Results.csv','Alternate HR targets assess target robustness and do not replace HR Primary.'),('12.2','Elastic Net','Step4_Elastic_Net_Sensitivity_Results.csv','Four configurations use the registered12 combinations. Inner AP ties within1e-12 prefer smaller C, then larger l1_ratio, then candidate order. The recorded selected-refit convergence amendment and failed attempts are preserved separately from standard L2 principal models.'),('12.3','Class weighting','Step4_Robustness_Results.csv','All20 primary procedures have matched weighted variants. Data-dependent weights are calculated within estimator training fits without resampling.'),('12.4','Raw and calibrated probabilities','Step4_Robustness_Results.csv','Saved raw and calibrated streams assess the prescribed probability rule; they do not retrospectively choose a new primary stream.'),('12.5','Cost threshold scenarios','Step4_Robustness_Results.csv','Saved scenarios assess decision consequences using registered training-side threshold rules. They do not redefine the primary winner.'),('12.6','Feature block ablation','Step4_Feature_Block_Ablation_Results.csv','IBM Extended LR and XGBoost and exploratory HR Primary Extended LR use recorded scope amendments and verified block membership. One block is removed at a time with training-side tuning, calibration and threshold selection repeated. HR Core LR remains the principal HR procedure.'),('12.7','Ordinal representation','Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv','IBM Extended LR and XGBoost change only Education, JobLevel and StockOptionLevel to one-hot categories. LR checks equal-step log-odds effects; XGBoost checks representation sensitivity.')]
        for bid,title,name,text in branches:
            add('Sensitivity '+bid.replace('.',' ')+' '+title,text+' Both favorable and unfavorable saved findings are retained outside principal selection.')
            get('P'+bid,name)
            try:t=readcsv(self.package/'04_Comparisons_and_Robustness/Step4_Seven_Branch_Report_Summaries.csv');t=t[t.Branch_ID.eq(bid)]
            except Exception:t=pd.DataFrame()
            if len(t):
                metrics=['Average_Precision','Brier_Score','Log_Loss','MCC'] if bid=='12.4' else ['Hypothetical_Cost_Per_Employee','MCC','Recall'] if bid=='12.5' else ['Average_Precision']
                a=t[t.Metric.isin(metrics)]
                if bid=='12.1':a=a[a.Procedure_ID.str.contains('_LR_',regex=False)]
                elif bid in ['12.3','12.4','12.5']:a=a[a.Procedure_ID.map(lambda p:any(p.startswith(q) for q in PRINCIPALS.values()))]
                cols=[c for c in ['Procedure_ID','Variant','Metric','Value','Summary_Estimand','Status'] if c in a]
                if len(a):tab(a,cols,'Selected source-bound calibrated summaries. Summary_Estimand identifies saved fold means versus mean saved repetition-pooled values; complete results remain in branch tables.')
                else:sections[-1]['Paragraphs'].append('The complete branch table retains its original summary structure; no incompatible summary is invented here.')
        add('Sensitivity uncertainty','Branches12.1,12.4 and12.5 retain their original interval reports. A separate completed supplement supplies the later four branches using2000 employee-level resamples and seed9000. Every sampled employee retains all three repetition records; reference contrasts use matched samples. These are conditional95 percent percentile intervals for mean repetition-pooled saved metrics, not mean fold values. They exclude retraining and model-selection uncertainty and do not establish equivalence. No uncertainty calculation is rerun in Phase15.')
        get('P12_INTERVALS','Step4_Phase12_Conditional_Intervals_and_Contrasts.csv')
        fair=get('P13','Step4_Fairness_Disparities.csv');fc=get('P13','Step4_Fairness_Subgroup_Counts.csv');fb=get('P13','Step4_Fairness_Aware_Blind_Comparison.csv')
        add('Completed fairness audit and subgroup limitations','The required main fairness audit compares the two selected aware procedures with matched blind variants over repetitions1â€“3. Recorded references are Male (M) and ages30â€“39. Selection rate is the proportion flagged attrition-positive, not a hiring or promotion decision. Disparities are subgroup minus reference; branch changes are blind minus aware. Signed changes are distinct from changes in absolute disparity. Excluding protected predictors does not establish fairness or causal discrimination.')
        if len(fair):tab(fair[fair.Attribute.eq('Sex_Gender_Category')&fair.Group.eq('F')&fair.Metric.isin(['Selection_Rate_Difference','True_Positive_Rate_Difference','False_Positive_Rate_Difference'])],['Cohort','Fairness_Branch','Metric','Point_Estimate','Conditional_95_Lower','Conditional_95_Upper'],'Female-minus-male conditional disparities. No universal fairness pass/fail cutoff is imposed.')
        if len(fb):tab(fb[fb.Attribute.eq('OVERALL')&fb.Fairness_Branch.eq('BLIND_MINUS_AWARE')&fb.Metric.isin(['Average_Precision','Brier_Score','Recall','Precision'])],['Cohort','Metric','Point_Estimate','Conditional_95_Lower','Conditional_95_Upper'],'Matched overall blind-minus-aware changes with saved conditional intervals.')
        if len(fc):tab(fc[fc.Sufficiency_Tier.ne('EXPLORATORY_WITH_UNCERTAINTY')],['Cohort','Attribute','Group','Unique_Employees','Positive_Employees','Negative_Employees','Sufficiency_Tier'],'Counts-only and unstable subgroup evidence, using unique employees.')
        sections[-1]['Paragraphs'].append('Fewer than10 positive or negative unique employees permits counts and feasibility reporting only. Both counts at least10 with either below20 requires a strong instability warning. Both subgroup and reference must qualify for a disparity estimate. Race, Hispanic/Latino and citizenship remain HR-only exploratory attributes. Directional contrasts without recorded reference groups remain withheld. Social groups are not merged to improve counts. Completion of the main matched audit does not remove these limitations.')
        add('Final principal selections and hierarchy','IBM Extended LR is the sole IBM principal. It led original observed mean fold AP, while the close AP screen retained Extended XGBoost as a comparator. The researcher recorded uncertainty and stability as the first decisive criterion: LR retained its descriptive advantage across five repetitions, with lower variability and better lowest-fold AP. Calibration was mixed and simpler LR structure supported the choice. The original paired pooled AP interval spans zero; definitive superiority and equivalence are not claimed. HR Primary Core LR is the sole HR principal: it led original mean fold AP, was the only finalized HR shortlist procedure and uses fewer predictors than Extended. Substantial HR uncertainty remains. Sensitivities and fairness do not retrospectively replace either principal.')
        t=get('P14','Step4_Final_Model_Selection_Register.csv')
        if len(t):tab(t,['Cohort','Hierarchy_Selected_Procedure','First_Decisive_Criterion','Decision_Maker','Actual_Decision_Date'],'Original principal decisions are preserved. Current fairness completion is linked separately.')
        add('Changes warnings and environment differences','Frozen registers remain unchanged. A separate change log links documented clarifications, researcher decisions, environment changes and packaging operations. Phase9 used Python3.13.16; the specific later Python3.13.18 patch change remains documented where applicable. The Elastic Net selected-refit iteration amendment is not a change to standard L2 principal models. Convergence warnings and failed attempts are preserved even after successful completion. requirements.txt records the modeling environment; phase-specific and consolidation records describe differences. No new approval or approval date is invented.')
        add('Limitations and outstanding verification','These retrospective internal results involve repeated employees, overlapping folds and procedure-selection uncertainty. Cohorts and target definitions differ. Conditional saved-prediction intervals do not include full retraining uncertainty. Historical notebooks are copied unchanged, including stored errors; clearing outputs would not establish a clean rerun. Phase15 verifies packaging identity and scope. Phase16 must resolve final methodological checks, inspect rendered report pages, assess reproducibility and finalize the artifact inventory and hashes after all edits.')
        if self.issues:
            sections[-1]['Paragraphs'].append(str(len(self.issues))+' packaging gaps/caveats are recorded in the complete handoff. The table below is a bounded excerpt; missing required sources keep Phase15 incomplete.')
            tab(pd.DataFrame(self.issues).head(10),['Issue_ID','Status','Details'],'First10 packaging gaps/caveats only. The complete list is in the Phase16 handoff.')
        add('Proposed Step5 handoff','Proceed only after Phase16 confirms technical validity, reproducible predictions/metrics, hierarchy-compliant selection, documented calibration and training-only thresholds, reported fairness limits and no unresolved leakage or alignment failure. Step5 must use only approved Strict and Expanded transfer inputs and its separately governed compensation protocol. This package does not approve Step5, deployment or employee-level decisions.')
        add('Evidence navigation','Step4_Requested_Artifact_Role_Map.csv connects requested deliverables to actual packaged filenames. Step4_Source_Artifact_Map.csv preserves original paths, full hashes and relative locations. Derived tables have provenance sidecars listing sources, filters, keys and transformations. The Phase15 hash list is provisional. Phase16 finalizes complete coverage after all files are settled, with explicit self-hash exclusions.')
        # Normalize prose spacing without altering source identifiers or numerical values.
        for section in sections:
            for field in ['Heading']:
                section[field]=re.sub(r'(?<=[A-Za-z])(?=\d+\b)|(?<=\d)(?=[A-Za-z])(?![eE][-+]?\d)',' ',section[field])
            section['Paragraphs']=[re.sub(r'(?<=[A-Za-z])(?=\d+\b)|(?<=\d)(?=[A-Za-z])(?![eE][-+]?\d)',' ',p) for p in section['Paragraphs']]
        return sections

    @staticmethod
    def display(v):
        s=str(v)
        if re.fullmatch(r'-?\d+\.\d+(?:[eE][-+]?\d+)?',s):return f'{float(s):.4f}'
        return s

    def create_report(self):
        try:import docx
        except ImportError:
            self.report_format='HTML_SUBSTITUTION_PYTHON_DOCX_UNAVAILABLE';self.issue('REPORT_FORMAT_SUBSTITUTION','python-docx unavailable; explicitly labeled HTML supplied under authorized fallback.',False)
        else:self.report_format='DOCX_AND_HTML'
        sections=self.sections();reportdir=self.package/'06_Reports';semantic=sha(jb(sections))
        immutable(reportdir/'Report_Content_And_Source_Design.json',jb({'Narrative_SHA256':semantic,'Sections':sections,'Original_Decision_Date':'2026-11-01','Phase15_Created_At':self.created,'No_Model_Fitting':True}))
        html=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Step4 Final Internal Modeling Report</title><style>body{font:16px/1.65 system-ui,sans-serif;color:#17313a;max-width:1150px;margin:40px auto;padding:0 24px}h1{font-size:34px}h2{margin-top:36px}table{display:block;overflow:auto;max-width:100%;border-collapse:collapse;font-size:12px}th,td{padding:8px 10px;border:1px solid #d9dfe3;text-align:left;vertical-align:top}th{background:#eaf2f5}caption{text-align:left;font-size:14px;margin:14px 0 8px}p{overflow-wrap:anywhere}</style><body><h1>Step4 Final Internal Modeling Report</h1><p>Researcher Hawraa Slaiman. Prepared for supervisor review. Phase15 packaging snapshot; Phase16 final verification remains outstanding.</p>']
        for s in sections:
            html.append('<h2>'+escape(s['Heading'])+'</h2>')
            html.extend('<p>'+escape(p)+'</p>' for p in s['Paragraphs'])
            for t in s['Tables']:
                html.append('<table><caption>'+escape(t['Caption'])+'</caption><thead><tr>'+''.join('<th>'+escape(c)+'</th>' for c in t['Columns'])+'</tr></thead><tbody>')
                for row in t['Rows']:html.append('<tr>'+''.join('<td>'+escape(self.display(v))+'</td>' for v in row)+'</tr>')
                html.append('</tbody></table>')
        html.append('</body></html>');immutable(reportdir/'Step4_Final_Internal_Modeling_Report.html',''.join(html).encode())
        if self.report_format=='DOCX_AND_HTML':self.docx_report(sections,semantic)
        immutable(reportdir/'Report_Format_Record.json',jb({'Format':self.report_format,'Narrative_SHA256':semantic,'Render_Inspection':'PENDING_PHASE16_ACTUAL_FINAL_OUTPUT','Reason':'Paragraph/table integrity is checked here. Actual final rendered pages must be inspected in Phase16.'}))
        self.create_replay_notebook();self.readme()
        maps=list(self.mapping)
        for role,relative in [('Step4_Final_Internal_Modeling_Report.docx','06_Reports/Step4_Final_Internal_Modeling_Report.docx' if self.report_format=='DOCX_AND_HTML' else '06_Reports/Step4_Final_Internal_Modeling_Report.html'),('Step4_Final_Consolidation.ipynb','07_Code_and_Execution_Evidence/Step4_Final_Consolidation.ipynb'),('Step4_Change_Log.csv','01_Plan_and_Governance/Step4_Change_Log.csv'),('requirements.txt','requirements.txt'),('README.txt','README.txt')]:
            p=self.package/relative
            if p.is_file():maps.append({'Requested_Artifact_Role':role,'Actual_Packaged_Relative_Path':relative,'Original_Source_Path':'PHASE15_DERIVED','Source_SHA256':digest(p),'Source_Phase':'PHASE15','Analysis_Scope':'Saved-result consolidation; no modeling','Transformation':self.report_format if role.endswith('.docx') else 'GENERATED_FROM_DOCUMENTED_SOURCES','Status':'AVAILABLE'})
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Requested_Artifact_Role_Map.csv',csvbytes(pd.DataFrame(maps)))
        return self.report_format

    def docx_report(self,sections,semantic):
        from docx import Document
        from docx.shared import Inches,Pt,RGBColor
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
        path=self.package/'06_Reports/Step4_Final_Internal_Modeling_Report.docx'
        if path.exists():require(Document(path).core_properties.identifier==semantic,'Existing DOCX narrative differs');return
        d=Document();s=d.sections[0];s.page_width=Inches(8.5);s.page_height=Inches(11);s.top_margin=s.bottom_margin=Inches(.7);s.left_margin=s.right_margin=Inches(.7)
        for name in ['Normal','Title','Heading 1']:
            st=d.styles[name];st.font.name='Arial';st.font.color.rgb=RGBColor(0,0,0);st.font.size=Pt(11 if name=='Normal' else 25 if name=='Title' else 15)
        d.styles['Normal'].paragraph_format.space_after=Pt(7);d.styles['Normal'].paragraph_format.line_spacing=1.12
        d.add_paragraph('Step4 Final Internal Modeling Report','Title');d.add_paragraph('Hawraa Slaiman\nPrepared for supervisor review\nPhase15 packaging with Phase16 verification pending')
        d.core_properties.author='Hawraa Slaiman';d.core_properties.title='Step4 Final Internal Modeling Report';d.core_properties.identifier=semantic
        for s in sections:
            d.add_heading(s['Heading'],1)
            for p in s['Paragraphs']:d.add_paragraph(p)
            for t in s['Tables']:
                d.add_paragraph(t['Caption']);tab=d.add_table(rows=1,cols=len(t['Columns']));tab.alignment=WD_TABLE_ALIGNMENT.CENTER
                for i,c in enumerate(t['Columns']):tab.rows[0].cells[i].text=c.replace('_',' ')
                repeat=OxmlElement('w:tblHeader');tab.rows[0]._tr.get_or_add_trPr().append(repeat)
                borders=OxmlElement('w:tblBorders')
                for edge in ['top','left','bottom','right','insideH','insideV']:
                    node=OxmlElement('w:'+edge);node.set(qn('w:val'),'single');node.set(qn('w:sz'),'4');node.set(qn('w:color'),'D9D9D9');borders.append(node)
                tab._tbl.tblPr.append(borders)
                for row in t['Rows']:
                    cells=tab.add_row().cells
                    for i,v in enumerate(row):cells[i].text=self.display(v)
                for j,row in enumerate(tab.rows):
                    for cell in row.cells:
                        cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER;pr=cell._tc.get_or_add_tcPr();marg=OxmlElement('w:tcMar')
                        for edge in ['top','left','bottom','right']:
                            node=OxmlElement('w:'+edge);node.set(qn('w:w'),'90');node.set(qn('w:type'),'dxa');marg.append(node)
                        pr.append(marg)
                        if j==0:sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E5EEF3');pr.append(sh)
                        for p in cell.paragraphs:
                            p.paragraph_format.space_after=Pt(3)
                            for run in p.runs:run.font.size=Pt(10);run.bold=j==0
                d.add_paragraph('')
        stream=io.BytesIO();d.save(stream);immutable(path,stream.getvalue());check=Document(path)
        require(check.core_properties.identifier==semantic,'DOCX identity missing');require(len(check.tables)==sum(len(s['Tables']) for s in sections),'DOCX table count differs')
        require([p.text for p in check.paragraphs if p.style.name=='Heading 1']==[s['Heading'] for s in sections],'DOCX headings differ')

    def create_replay_notebook(self):
        code1="from pathlib import Path\nimport hashlib,json\nPACKAGE_DIR=Path("+repr(str(self.package))+")\nassert PACKAGE_DIR.is_dir(),'Set the exact package path; no latest-folder search.'\n"
        code2="source=PACKAGE_DIR/'07_Code_and_Execution_Evidence/Step4_Phase15_Consolidation_Source.py'\nassert hashlib.sha256(source.read_bytes()).hexdigest()=="+repr(self.source_sha)+"\nns={'__name__':'step4_saved_artifact_rebuild','__file__':str(source)}\nexec(compile(source.read_bytes(),str(source),'exec'),ns)\njob=ns['SubmissionConsolidator'].from_package(PACKAGE_DIR)\nprint('Verified original package; new output:',job.package)\n"
        code3="job.consolidate()\njob.create_report()\nprint('Saved-evidence summaries/report rebuilt:',job.package)\nprint('No fitting, predictions, folds or bootstrap intervals generated. Original package unchanged. Not Phase16 approval.')\n"
        cells=[]
        def md(x):cells.append({'cell_type':'markdown','id':sha(x.encode())[:8],'metadata':{},'source':x})
        def code(x):ast.parse(x);cells.append({'cell_type':'code','id':sha(x.encode())[:8],'metadata':{},'source':x,'execution_count':None,'outputs':[]})
        md('# Step4 Final Consolidation\n\nVerify packaged saved evidence and regenerate summaries/report in a **new sibling folder**. This notebook does not reproduce modeling or approve Step5. In Colab mount Drive before these cells. Set the exact package path in Cell1, including after moving the package. Requirements: pandas/numpy; python-docx optional with an explicitly recorded HTML fallback.')
        for x in [code1,code2,code3]:code(x)
        md('Historical modeling notebooks/scripts are separate and may train. They are never executed here. This new notebook starts unexecuted and without stored errors; this is not a claim that the historical modeling workflow was rerun. Phase16 must assess execution and inspect final reports.')
        nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python3','language':'python','name':'python3'},'language_info':{'name':'python'}},'cells':cells}
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Final_Consolidation.ipynb',jb(nb))

    @classmethod
    def from_package(cls,package):
        original=Path(package).resolve();e=json.loads((original/'08_Final_Verification/Step4_Phase15_Run_Evidence.json').read_text())
        for relative,h in e['Stable_Content_Hashes'].items():require(digest(original/relative)==h,'Packaged content changed: '+relative)
        m=readcsv(original/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv');good=m[m.Packaging_Status.eq('COPIED_VERIFIED')]
        self=cls.__new__(cls);self.portable_root=original;self.portable_map=dict(zip(good.Original_Source_Path,good.Packaged_Relative_Path));self.root=original.parent;self.package=original.parent/('REGENERATED_REPORT_'+token());self.package.mkdir(exist_ok=False)
        for folder in FOLDERS:(self.package/folder).mkdir()
        self.config=json.loads((original/'07_Code_and_Execution_Evidence/Phase15_Configuration.json').read_text());self.env=environment();self.created=e['Created_At'];self.source=original/'07_Code_and_Execution_Evidence/Step4_Phase15_Consolidation_Source.py';self.source_sha=digest(self.source);self.nodes={};self.evidence={};self.issues=list(e.get('Issues',[]));self.checks=[];self.mapping=[];self.derived=[];self.notebook_audits=[]
        for row in good.to_dict('records'):self.nodes[row['Original_Source_Path']]={'Logical_Path':row['Original_Source_Path'],'Status':'VERIFIED','Observed_SHA256':row['Source_SHA256'],'Packaged_Relative_Path':str(Path('..')/original.name/row['Packaged_Relative_Path'])}
        for label,spec in self.config['EVIDENCE'].items():
            if spec['Path'] in self.portable_map:self.evidence[label]=json.loads(self.actual(spec['Path']).read_text(encoding='utf-8-sig'))
        self.seal=self.package/'08_Final_Verification/Step4_Phase15_Run_Evidence.json'
        immutable(self.package/'07_Code_and_Execution_Evidence/Step4_Phase15_Consolidation_Source.py',self.source.read_bytes())
        immutable(self.package/'07_Code_and_Execution_Evidence/Phase15_Configuration.json',jb(self.config));return self

    def readme(self):
        text='''STEP4 SUBMISSION FOR SUPERVISOR REVIEW
Phase15 packages saved artifacts only. It does not mark Step4 complete or approve Step5.

READ FIRST
06_Reports/Step4_Final_Internal_Modeling_Report.docx when generation is available
06_Reports/Step4_Final_Internal_Modeling_Report.html equivalent or explicit fallback
08_Final_Verification/Step4_Phase15_Packaging_Verification.csv
08_Final_Verification/Step4_Phase16_Handoff.csv

PRINCIPALS
IBM_Extended_LR_PRIMARY and HR_Primary_Core_LR_PRIMARY.
Hawraa Slaiman recorded the decisions on1November2026. The calibrated primary probability stream and original training-selected MCC thresholds remain unchanged. Completed exploratory fairness is not certification or deployment approval.

FOLDERS
01 plan/governance, frozen registers and separate change log
02 verified inputs and frozen outer/inner/threshold/calibration manifests
03 baseline and primary predictions/results and derived summaries
04 all seven separate sensitivity branches and interval supplements
05 fairness scope, counts, results, disparities, blind predictions and evidence
06 final report and preserved source reports/decisions
07 actual historical code, execution evidence, source/role maps and new consolidation notebook
08 packaging verification, inventory, handoff and provisional coverage

CODE EXECUTION
Historical modeling notebooks/scripts may train. Phase15 copies them as evidence and NEVER imports or executes them.
Step4_Final_Consolidation.ipynb verifies the packaged data and regenerates summaries/report in a NEW sibling folder. It is not renamed as an end-to-end modeling notebook.
Use requirements.txt for recorded model packages. Separate phase-specific and consolidation environments describe changes.

SOURCE PATHS AND DATA
07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv maps original paths/full hashes to package-relative files. Identical bytes may be stored once with multiple source mappings.
Step4_Requested_Artifact_Role_Map.csv maps requested roles to actual filenames without unnecessary duplicates. Derived CSVs have source/transform provenance sidecars.
Verified model/protected data and employee-level predictions are included when available. Restrict access to the intended supervisor. Missing inputs are explicitly listed; no unseen external dependency is claimed satisfied.

SCOPES
Primary Phase9 has20 procedures,300 outer evaluations and52470 OOF rows over repetitions1â€“3. Stability4â€“5 remains separate. Sensitivity, weighting, ablation and fairness-blind procedures are never merged into primary results. Baselines are stored once per cohort with verified Core/Extended applicability. Their intentional N/A score fields are retained.
Fairness matches1â€“3. Counts use unique employees. References are M and30â€“39. Sparse groups remain counts-only; HR-only unrecorded reference contrasts are withheld.
Mean fold AP and mean repetition-pooled AP are distinct. AP is not trapezoidal PR-AUC. Saved conditional intervals exclude retraining and selection uncertainty. Overlapping folds are not independent observations.

PHASE16 REMAINS REQUIRED
Resolve blocking package gaps; independently verify methodology, leakage and alignment; reconcile final text/tables; inspect final rendered pages; assess notebook reproducibility. Do not clear historical errors and claim a rerun.
Finalize inventory and Step4_Final_Hashes.csv AFTER all files and final checks are settled, excluding the hash list itself with documented coverage. Phase15 supplies provisional hashes only.
Step5 must use approved Strict/Expanded inputs under its separately governed transfer protocol. No Step5 approval is granted here.
'''
        immutable(self.package/'README.txt',text.encode())

    def inventory_rows(self):
        byrel={}
        for n in self.nodes.values():
            rel=n.get('Packaged_Relative_Path','')
            if rel and not rel.startswith('..'):byrel.setdefault(rel,[]).append(n)
        rows=[]
        for p in sorted(self.package.rglob('*')):
            if not p.is_file():continue
            rel=p.relative_to(self.package).as_posix()
            if rel.startswith('08_Final_Verification/') or '.partial_' in p.name:continue
            ns=byrel.get(rel,[]);nr=nc='N/A';datasets=set();scopes=set()
            if p.suffix.lower()=='.csv':
                try:
                    with p.open(encoding='utf-8-sig',newline='') as f:
                        r=csv.reader(f);header=next(r);nc=len(header);nr=0
                        ds=[header.index(c) for c in ['Dataset','Cohort','Dataset_Domain'] if c in header]
                        sc=[header.index(c) for c in ['Analysis_Role','Analysis_Scope','Summary_Level'] if c in header]
                        for values in r:
                            nr+=1
                            for i in ds:
                                if i<len(values) and values[i] and len(datasets)<25:datasets.add(values[i])
                            for i in sc:
                                if i<len(values) and values[i] and len(scopes)<25:scopes.add(values[i])
                except Exception as exc:self.issue('CSV_INVENTORY_'+sha(rel.encode())[:8],repr(exc),True,rel)
            rows.append({'Artifact_ID':'A_'+sha(rel.encode())[:20],'Packaged_Relative_Path':rel,'Original_Source_Path':json.dumps(sorted({n['Logical_Path'] for n in ns})) if ns else 'PHASE15_DERIVED_OR_HELPER','Role':';'.join(sorted({x for n in ns for x in n.get('Roles',[])})) if ns else 'GENERATED_CONSOLIDATION_ARTIFACT','Source_Phase':';'.join(sorted({self.origin_phase(n['Logical_Path'],sorted(n.get('Source_Phases',['MODELING_OR_HISTORICAL']))[0]) for n in ns})) if ns else 'PHASE15','Dataset':';'.join(sorted(datasets)) if datasets else 'N/A_NO_DATASET_FIELD','Analysis_Scope':';'.join(sorted(scopes)) if scopes else 'Historical byte-preserved source' if ns else 'Saved-result consolidation only','File_Size_Bytes':p.stat().st_size,'Rows':nr,'Columns':nc,'SHA256':digest(p),'Source_Evidence_Path':json.dumps(sorted({x for n in ns for x in n.get('Evidence_Paths',[])})) if ns else 'Provenance sidecars / Phase15 source','Packaging_Status':'COPIED_VERIFIED' if ns else 'GENERATED_NO_TRAINING'})
        return rows

    def finalize(self):
        require(not self.seal.exists(),'Package already finalized. Use verify_sealed(), not another finalization.')
        required_checks=['PRIMARY_SCOPE','FINAL_PRINCIPAL_SELECTIONS','FINAL_SHORTLIST','FINAL_PROTOTYPE_EVIDENCE','PHASE12_INTERVAL_SUPPLEMENT','FAIRNESS_SCOPE_AND_COUNTS','FAIRNESS_SELECTION_LINK','PLAN_LINEAGE','BASELINE_CONSOLIDATION','STABILITY_REPETITION_SEPARATION','CORE_EXTENDED_COMPARISON','CALIBRATION_RESULT_EXTRACTION','SAVED_BRANCH_REPORT_SUMMARIES','RECORDED_REQUIREMENTS','DOCUMENTED_CHANGE_LOG']+['BRANCH_'+b for b in ['12.1','12.2','12.3','12.4','12.5','12.6','12.7']]
        for key in required_checks:
            if not any(c['Check_ID']==key and c['Status']=='PASS' for c in self.checks):self.issue('REQUIRED_PACKAGING_CHECK_'+key,'Required packaging check was not run successfully. Complete source inventory and consolidation before finalization.')
        for relative in ['README.txt','requirements.txt','07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv','07_Code_and_Execution_Evidence/Step4_Requested_Artifact_Role_Map.csv','07_Code_and_Execution_Evidence/Step4_Final_Consolidation.ipynb','06_Reports/Report_Format_Record.json','06_Reports/Step4_Final_Internal_Modeling_Report.html']:
            if not (self.package/relative).is_file():self.issue('MISSING_GENERATED_ARTIFACT_'+sha(relative.encode())[:12],relative)
        if not self.nodes:self.issue('SOURCE_INVENTORY_NOT_RUN','No source inventory exists; a source-free package cannot be READY_FOR_PHASE16.')
        rows=self.inventory_rows();inventory=pd.DataFrame(rows,columns=INVENTORY_COLS);require(inventory.Packaged_Relative_Path.is_unique,'Duplicate physical inventory rows')
        immutable(self.control/'Step4_Phase15_Source_Identity_Checks.csv',csvbytes(self.source_table()))
        immutable(self.control/'Historical_Notebook_Inspection.json',jb(self.notebook_audits))
        for n in self.nodes.values():
            if n['Status']=='VERIFIED' and not n['Packaged_Relative_Path']:self.issue('VERIFIED_SOURCE_NOT_COPIED',n['Logical_Path'])
        self.checks.append({'Check_ID':'NO_PREDICTIVE_EXECUTION','Status':'PASS','Scope':'PHASE15_PACKAGING_ONLY','Details':'No model scripts executed, estimators/calibrators fitted, predictions generated, folds regenerated or bootstrap intervals recomputed.'})
        status='INCOMPLETE' if any(x['Status']=='BLOCKING' for x in self.issues) else 'READY_FOR_PHASE16'
        handoff=[{'Check_ID':x['Issue_ID'],'Status':x['Status'],'Required_Phase':'16','Details':x['Details'],'Source':x['Source_Path']} for x in self.issues]
        for key,detail in [('INPUT_AND_FOLD_HASHES','Verify final input/manifests and source coverage.'),('NO_LEAKAGE_AND_TRAINING_ONLY_OPERATIONS','Verify train/test separation and training-only preprocessing, inner AP, post-selection calibration and thresholds.'),('OOF_AND_BASELINES','Verify prediction multiplicity, probability validity and reproducible cohort baselines.'),('PRIMARY_SENSITIVITY_SELECTION','Verify scope separation, frozen hierarchy and recorded final choices.'),('FAIRNESS_LIMITATIONS','Check unique counts, matched scopes, subgroup suppression and withheld exploratory references.'),('NOTEBOOK_EXECUTION','Run the new consolidation notebook; assess historical modeling workflow claims honestly without automatically retraining.'),('REPORT_RENDER_AND_RECONCILIATION','Render actual final DOCX/HTML and inspect pages; reconcile text/tables with saved results.'),('FINAL_INVENTORY_AND_HASHES','Finalize all artifacts and controls, then full inventory and final hash list with explicit self-exclusions.'),('STEP5_INPUTS','Confirm only approved Strict/Expanded transfer inputs under separately governed Step5 rules.')]:handoff.append({'Check_ID':key,'Status':'PENDING_PHASE16','Required_Phase':'16','Details':detail,'Source':'Phase16 checklist'})
        immutable(self.control/'Step4_Phase16_Handoff.csv',csvbytes(pd.DataFrame(handoff)))
        immutable(self.control/'Step4_Phase15_Packaging_Verification.csv',csvbytes(pd.DataFrame(self.checks)))
        immutable(self.control/'Step4_Final_Artifact_Inventory.csv',csvbytes(inventory))
        coverage={'Status':'PROVISIONAL_PHASE15_NOT_FINAL','Included':'Stable content outside08_Final_Verification; one inventory row per physical file.','Excluded':['08_Final_Verification including inventory/evidence/handoff/provisional hashes and mutable checkpoints','The submission ZIP itself'],'Reason':'Avoid self/circular hashes. Phase16 finalizes complete inventory and hashes after edits.','Step4_Complete':False,'Step5_Approved':False}
        immutable(self.control/'Hash_Coverage_And_Exclusions.json',jb(coverage));immutable(self.control/'Step4_Phase15_Provisional_Hashes.csv',csvbytes(inventory[['Packaged_Relative_Path','SHA256','File_Size_Bytes']]))
        content={r['Packaged_Relative_Path']:r['SHA256'] for r in rows};controls={p.name:digest(p) for p in self.control.iterdir() if p.is_file() and p!=self.seal}
        e={'Status':status,'Phase':'15_ARTIFACT_CONSOLIDATION_ONLY','Created_At':self.created,'Package_Directory':str(self.package),'Stable_Content_Hashes':content,'Final_Control_Hashes_Excluding_This_Evidence':controls,'Hash_Coverage':coverage,'Sources_Verified':sum(n['Status']=='VERIFIED' for n in self.nodes.values()),'Source_Identities_Copied':sum(bool(n['Packaged_Relative_Path']) for n in self.nodes.values()),'Unique_Stable_Artifacts':len(rows),'Derived_Tables':self.derived,'Consolidation_Source':{'Path':'07_Code_and_Execution_Evidence/Step4_Phase15_Consolidation_Source.py','SHA256':self.source_sha},'Principal_Procedures':PRINCIPALS,'Consolidation_Environment':self.env,'Report_Format':getattr(self,'report_format','NOT_GENERATED'),'Issues':self.issues,'Model_Fits':0,'Calibrator_Fits':0,'New_Predictions':0,'Folds_Regenerated':False,'Historical_Files_Modified':False,'Expensive_Intervals_Recomputed':False,'Step4_Complete':False,'Step5_Approved':False,'Validation_Location':self.config.get('VALIDATION_LOCATION','ACTUAL_GOOGLE_DRIVE_FILES')}
        immutable(self.seal,jb(e));print('PHASE15:',status,'\nPACKAGE:',self.package,'\nPhase16 remains required. Step4 is not marked complete; Step5 is not approved.',flush=True);return e

    def verify_sealed(self):
        e=json.loads(self.seal.read_text())
        for rel,h in e['Stable_Content_Hashes'].items():require(digest(self.package/rel)==h,'Sealed content changed: '+rel)
        for name,h in e['Final_Control_Hashes_Excluding_This_Evidence'].items():require(digest(self.control/name)==h,'Sealed control changed: '+name)
        print('PASS package hash readback; Phase15 status:',e['Status']);return e

    def archive(self):
        e=self.verify_sealed();out=self.package.parent/(self.package.name+'_'+e['Status']+'.zip')
        if out.exists():
            with zipfile.ZipFile(out) as z:
                for rel,h in e['Stable_Content_Hashes'].items():require(sha(z.read(self.package.name+'/'+rel))==h,'Existing ZIP content differs')
                require(sha(z.read(self.package.name+'/08_Final_Verification/Step4_Phase15_Run_Evidence.json'))==digest(self.seal),'ZIP evidence differs')
            print('REUSED ZIP:',out);return out
        temporary=out.with_name(out.name+'.partial_'+uuid.uuid4().hex)
        with zipfile.ZipFile(temporary,'x',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
            for p in sorted(self.package.rglob('*')):
                if p.is_file() and '_packaging_work' not in p.parts and '.partial_' not in p.name:z.write(p,self.package.name+'/'+p.relative_to(self.package).as_posix())
        require(not out.exists(),'Concurrent archive writer detected');os.replace(temporary,out)
        print('ZIP:',out,'\nZIP_SHA256:',digest(out),flush=True);return out
