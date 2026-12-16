import math
"""S3 evidence binding only. No model, transformer, bootstrap, or training-code execution."""
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from collections import defaultdict, Counter
from decimal import Decimal
import csv,io,json,hashlib,gzip,zipfile,uuid,os,re,sys,platform,ast,traceback,base64
import importlib.metadata as md

LABEL = 'Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok, why):
    if not ok: raise ValueError(why)
def hb(b): return hashlib.sha256(b).hexdigest()
def jb(x): return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def digest(x): return hb(jb(x))
def table(b):
    reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))
    need(reader.fieldnames and len(reader.fieldnames)==len(set(reader.fieldnames)), 'Missing/duplicate CSV headers')
    rows=list(reader)
    need(all(None not in r and all(v is not None for v in r.values()) for r in rows),'Malformed CSV width')
    return rows
def cb(rows, fields=()):
    columns=list(dict.fromkeys(['Analysis_Label',*fields,*(k for r in rows for k in r)]))
    out=io.StringIO(newline='');w=csv.DictWriter(out,columns,lineterminator='\n');w.writeheader()
    w.writerows({'Analysis_Label':LABEL,**r} for r in rows)
    return ('\ufeff'+out.getvalue()).encode()
def pins(obj):
    """Extract only explicit path/hash pairs, also inside JSON-valued CSV fields."""
    if isinstance(obj,str) and obj.lstrip().startswith(('{','[')):
        try: obj=json.loads(obj)
        except (ValueError,TypeError): return
    if isinstance(obj,dict):
        pkeys=['Path','Exact_Path','Exact_Original_Path','Original_Path','Resolved_Path','Recorded_Path','Source_Path','Exact_Drive_Path','Evidence_Path','Evidence_File']
        hashkeys=['SHA256','Recorded_SHA256','Expected_SHA256','Source_SHA256','Evidence_SHA256','Observed_SHA256']
        hs={str(obj[k]).lower() for k in hashkeys if re.fullmatch('[a-fA-F0-9]{64}',str(obj.get(k,'')))}
        paths=[str(obj[k]) for k in pkeys if isinstance(obj.get(k),str) and obj[k]]
        if len(hs)==1:
            for p in paths:
                # Lists require per-file hash associations; never copy one hash to all paths.
                if ';' not in p: yield {'Path':p,'SHA256':next(iter(hs))}
        for v in obj.values(): yield from pins(v)
    elif isinstance(obj,list):
        for v in obj: yield from pins(v)
def decimal(v):
    x=Decimal(v);need(x.is_finite(),'Nonfinite numeric input');return x

CHECKS = [
 ('S3_S2_AUTHORITY',()),
 ('S3_STEP5_AUTHORITY',('S3_S2_AUTHORITY',)),
 ('S3_RELOCATION',('S3_STEP5_AUTHORITY',)),
 ('S3_INPUTS_TARGETS_FEATURES',('S3_STEP5_AUTHORITY','S3_RELOCATION')),
 ('S3_MEMBERSHIPS',('S3_INPUTS_TARGETS_FEATURES',)),
 ('S3_COMPENSATION',('S3_INPUTS_TARGETS_FEATURES',)),
 ('S3_SEEDS_ENVIRONMENT',('S3_MEMBERSHIPS',)),
 ('S3_LR_COMPARATORS',('S3_MEMBERSHIPS','S3_COMPENSATION','S3_SEEDS_ENVIRONMENT')),
 ('S3_PRESERVATION',('S3_S2_AUTHORITY',)),
]
class S3:
    def __init__(self,cfg,code):
        self.cfg=cfg;self.root=Path(cfg['Supplementary_Root'])
        for folder in ['02_input_bindings','09_verification']:
            need((self.root/folder).is_dir(),'Missing existing S1 folder: '+str(self.root/folder))
        self.id='S3_BIND_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
        self.bind=self.root/'02_input_bindings'/self.id
        self.out=self.root/'09_verification'/self.id
        self.bind.mkdir();self.out.mkdir()
        self.checks={};self.bindings=[];self.issues=[];self.schema=[];self.membership_audit=[];self.lr_crosswalk=[]
        self.catalog=defaultdict(list);self.cache={};self.originals={};self.aliases={};self.products=[]
        self.refs={};self.data={};self.labels={};self.groups={};self.scopes={}
        self.put(self.out/'code/supplementary_s3_bindings_v1.py',code)
        self.save(self.out/'code/S3_Configuration.json',cfg)
        self.runtime={'Python':sys.version,'Platform':platform.platform(),'UTC':datetime.now(timezone.utc).isoformat(),
            'Asia_Beirut':datetime.now(ZoneInfo('Asia/Beirut')).isoformat(),
            'Packages':dict(sorted((d.metadata['Name'],d.version) for d in md.distributions() if d.metadata.get('Name'))),
            'Scope':'S3 administration only; not pinned or tested nonlinear training environment'}
        self.save(self.out/'S3_Administration_Runtime.json',self.runtime)
        self.flush()
        print('New S3 run:',self.id,'\nEvidence:',self.out,flush=True)
    def physical(self,path):
        return Path(str(path))
    def put(self,path,b):
        path=Path(path)
        need(any(path.resolve().is_relative_to(p.resolve()) for p in [self.bind,self.out]),'Write outside new S3 run forbidden: '+str(path))
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():need(path.read_bytes()==b,'Immutable output differs; start a new S3 transaction: '+str(path))
        else:
            tmp=path.with_name('.s3_'+uuid.uuid4().hex+'.tmp')
            with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
            # Destination unique and guarded above; no original is replaced.
            os.replace(tmp,path)
        need(path.read_bytes()==b,'Output read-back mismatch: '+str(path))
        if path not in self.products:self.products.append(path)
        return {'Path':str(path),'SHA256':hb(b),'Bytes':len(b)}
    def save(self,path,x):return self.put(path,jb({'Analysis_Label':LABEL,**x}))
    def issue(self,role,classification,reason,needed='',evidence=None):
        self.issues.append({'Role':role,'Classification':classification,'Reason':reason,
                            'Missing_Information_Needed':needed,'Evidence':json.dumps(evidence or {})})
    def add_catalog(self,obj,authority):
        for record in pins(obj):
            item={**record,'Authority':authority}
            if item not in self.catalog[record['Path']]: self.catalog[record['Path']].append(item)
    def getpin(self,path):
        rr=self.catalog.get(str(path),[])
        need(rr,'No recorded hash association for exact file: '+str(path)+'. Supply EXTRA_EXACT_BINDINGS with a verified governing Path/SHA256 and locator.')
        hashes={r['SHA256'] for r in rr}
        need(len(hashes)==1,'Conflicting recorded hashes for '+str(path)+': '+str(sorted(hashes)))
        return rr[0]
    def nearby(self,parent,name):
        # Exact full path under an already recorded output directory, not a Drive scan.
        return self.getpin(str(PurePosixPath(str(parent))/name))
    def read(self,record,role,authority=None,classification='VERIFIED_REQUIRED_EVIDENCE'):
        recorded=record.get('Path',record.get('Recorded_Path',''))
        expected=record.get('SHA256',record.get('Recorded_SHA256',''))
        origin=authority or record.get('Authority',{})
        row={'Logical_Role':role,'Governing_Record':json.dumps(origin,ensure_ascii=False),
             'Historical_Recorded_Path':recorded,'Resolved_Current_Path':'','Recorded_Expected_SHA256':expected,
             'Observed_SHA256':'','Schema_Version':('Filename schema/version: '+PurePosixPath(recorded).suffix+' '+str(re.findall(r'_v[0-9]+',PurePosixPath(recorded).name))+'; structural/semantic checks recorded separately'),
             'Cohort_Procedure':role,'Resolution_Rationale':'',
             'Classification':'UNRESOLVED_REQUIRED_IDENTITY','Status':'FAIL','Failure_Reason':''}
        try:
            need(recorded and re.fullmatch('[a-fA-F0-9]{64}',expected),'Missing exact path or recorded SHA256 for '+role)
            need(';' not in recorded,'Semicolon path list requires individual hashes; provide one binding per path: '+recorded)
            candidates=[]
            if PurePosixPath(recorded).is_absolute():candidates.append((recorded,'Exact recorded path'))
            elif not re.match(r'^[A-Za-z]:',recorded):
                bases=record.get('Base_Directories',[])
                if origin.get('Path','').startswith('/content/'):bases=[str(PurePosixPath(origin['Path']).parent),*bases]
                need(bases,'Relative reference needs its documented base: '+recorded)
                candidates.extend((str(PurePosixPath(base)/recorded),'Origin/documented base '+base) for base in bases)
            if recorded in self.aliases:
                alias=self.aliases[recorded]
                need(alias['SHA256']==expected,'Relocation hash conflicts for '+recorded)
                candidates.append((alias['Path'],'Verified relocation/equivalence record '+str(alias.get('Authority'))))
            existing=[]
            for path,rationale in dict(candidates).items():
                p=self.physical(path)
                if p.is_file():existing.append((path,p,rationale))
            need(existing,'Missing exact required file '+recorded+'; expected SHA256='+expected+
                 '. No filename/latest-version fallback. Supply exact current path plus recorded equivalence/relocation evidence.')
            observed=[]
            for path,p,why in existing:
                if path not in self.cache:
                    if len(self.cache)%20==0: print('Reading bound evidence:',role,path,flush=True)
                    b=p.read_bytes();self.cache[path]=b;self.originals[str(p)]=hb(b)
                b=self.cache[path];observed.append((path,p,why,b,hb(b)))
            need(all(x[4]==expected for x in observed),'Hash conflict '+role+': '+str([(x[0],x[4]) for x in observed]))
            path,p,why,b,actual=observed[-1] if recorded in self.aliases else observed[0]
            row.update(Resolved_Current_Path=path,Observed_SHA256=actual,Status='PASS',
                       Classification=classification,Resolution_Rationale=why)
            self.refs[role]={'Path':path,'SHA256':actual,'Recorded_Path':recorded,'Authority':origin}
            return b
        except Exception as exc:
            row['Failure_Reason']=str(exc)
            self.issue(role,'UNRESOLVED_REQUIRED_IDENTITY',str(exc),str(exc),origin)
            raise
        finally:self.bindings.append(row)
    def control(self,role):
        record=self.p7['Controls'][role]
        return self.read(record,role,self.refs['P7_SPEC'])
    def parsed(self,record,role,authority=None):
        b=self.read(record,role,authority)
        x=table(b) if str(record['Path']).lower().endswith('.csv') else json.loads(b)
        self.add_catalog(x,self.refs[role])
        return x
    def stage(self,cid,fn):
        need(cid in dict(CHECKS),'Unknown S3 check '+cid)
        need(cid not in self.checks,'Check already attempted in this run. Continue remaining cells; start a new run to retry.')
        depends=dict(CHECKS)[cid];missing=[x for x in depends if self.checks.get(x,{}).get('Status')!='PASS']
        try:
            need(not missing,'Prerequisites not PASS: '+','.join(missing))
            observed=fn();status='PASS';reason=''
        except Exception as exc:
            status='BLOCKED' if missing else 'FAIL';reason=str(exc)
            observed={'Failure_Reason':reason,'Traceback':traceback.format_exc()}
            self.issue(cid,'UNRESOLVED_REQUIRED_IDENTITY' if not missing else 'BLOCKED_CHECK',reason,reason)
        ev=self.save(self.out/'checks'/f'{cid}.json',{'Check_ID':cid,'Status':status,'Observed':observed,
             'Observed_At_UTC':datetime.now(timezone.utc).isoformat(),'Bound_Source_Roles':sorted(self.refs)})
        self.checks[cid]={'Status':status,'Observed':observed,'Evidence':ev,'Failure_Reason':reason}
        self.flush();print(cid,status,reason,flush=True);return status
    def flush(self):
        # Versioned snapshots rather than mutating previously issued reports.
        name='progress/S3_Progress_'+str(len(self.checks)).zfill(2)+'_'+uuid.uuid4().hex[:6]+'.json'
        self.save(self.out/name,{'Run':self.id,'Checks':self.checks,'S3_Complete':False,
                                'S4':'NOT_RUN','Training':'NOT_RUN','Implementation_Freeze':'PENDING'})

    def s2_authority(self):
        package=self.read(self.cfg['S2_Review_ZIP'],'S2_REVIEW_ZIP',{'Authority':'User-reported expected archive identity; verified now'})
        with zipfile.ZipFile(io.BytesIO(package)) as z:
            names=z.namelist()
            need(len(names)==len(set(names)) and z.testzip() is None,'Invalid S2 ZIP')
            need(all(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts and '\\' not in n for n in names),'Unsafe S2 member path')
            m=json.loads(z.read('verification/S2_Payload_SHA256.json'))
            for r in m['Entries']:
                b=z.read(r['Member_Path']);need(hb(b)==r['SHA256'] and len(b)==r['Bytes'],'S2 embedded hash mismatch '+r['Member_Path'])
            inv=table(z.read('verification/S2_Artifact_Inventory.csv'))
            self.add_catalog([{'Path':r['Exact_Drive_Path'],'SHA256':r['SHA256']} for r in inv],self.refs['S2_REVIEW_ZIP'])
        ext=self.parsed(self.cfg['S2_External_Receipt'],'S2_EXTERNAL_RECEIPT')
        need(ext['S2_Complete'] and ext['Packaging_Verification']=='PASS' and ext['Review_Archive']['SHA256']==self.cfg['S2_Review_ZIP']['SHA256'],'S2 external receipt does not establish completed S2')
        receipt=self.parsed(ext['Scientific_Finalization_Receipt'],'S2_FINALIZATION',self.refs['S2_EXTERNAL_RECEIPT'])
        need(receipt['Scientific_Choices']=='FINALIZED' and receipt['S2_Register_Consistency']=='PASS','S2 scientific finalization missing')
        need(receipt['Final_Implementation_Pretraining_Freeze']=='PENDING' and receipt['Substantive_Model_Training']=='NOT_RUN','Unexpected S2 release/training claim')
        self.supp_plan=self.read(receipt['Governing_Plan'],'SUPPLEMENTARY_V3',self.refs['S2_FINALIZATION'])
        self.supp_decision=self.parsed(receipt['Decisions'],'SUPPLEMENTARY_DECISIONS',self.refs['S2_FINALIZATION'])
        self.supp_regs={}
        for name,record in receipt['Registers'].items():self.supp_regs[name]=self.parsed(record,'S2_REGISTER_'+name,self.refs['S2_FINALIZATION'])
        self.supp_exp=next(x for name,x in self.supp_regs.items() if 'Experiment_Register' in name)
        self.supp_seeds=next(x for name,x in self.supp_regs.items() if 'Seed_Register' in name)
        self.supp_hyper=next(x for name,x in self.supp_regs.items() if 'Hyperparameter_Register' in name)
        self.parsed(receipt['Source_Bindings'],'S2_SOURCE_BINDINGS',self.refs['S2_FINALIZATION'])
        self.extract=self.parsed(receipt['Extracted_Specification'],'V3_EXTRACT',self.refs['S2_FINALIZATION'])
        self.reviewed_refs=[]
        pp=self.extract['Paragraphs']
        for i,p in enumerate(pp[:-1]):
            if p.startswith('/content/drive/MyDrive/') and re.fullmatch(r'SHA256\s+[a-fA-F0-9]{64}',pp[i+1]):
                self.reviewed_refs.append({'Path':p,'SHA256':pp[i+1].split()[-1],
                                          'Authority':{**self.refs['SUPPLEMENTARY_V3'],'Locator':'paragraph:'+str(i)}})
        self.add_catalog(self.reviewed_refs,self.refs['SUPPLEMENTARY_V3'])
        self.exp_base=[r for r in self.supp_exp if r['Activation_Rule']=='ALWAYS']
        need(len(self.exp_base)==128 and all(r['Execution_Status']=='NOT_RUN' for r in self.supp_exp),'S2 scope/execution status conflict')
        need([d['ID'] for d in self.supp_decision['Decisions']]==[f'D{i:02d}' for i in range(1,14)],'D01-D13 changed')
        self.save(self.out/'S2_Observed_Identity_Reuse.json',{'Source':self.refs['S2_FINALIZATION'],'Prior_Decisions':self.supp_decision['Decisions'],
                 'Scientific_Choices':'FINALIZED','Implementation_Freeze':'PENDING','S2_Source_Dates_Preserved':True})
        # Targeted namespace check: only direct existing experiment-register files.
        chosen={r['Unit_ID']:r for r in self.supp_exp}
        namespace=[]
        for path in sorted((self.root/'01_governance').glob('Supplementary_Nonlinear_Experiment_Register_v*.csv')):
            rows=table(path.read_bytes())
            for row in rows:
                if row.get('Unit_ID') in chosen:
                    current=chosen[row['Unit_ID']]
                    for key in ['Family','Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']:
                        need(key in row and row[key]==current[key],'Existing supplementary ID has incompatible/incomplete definition: '+str(path)+' '+row['Unit_ID']+' '+key)
            namespace.append({'Path':str(path),'Observed_SHA256':hb(path.read_bytes()),'Rows':len(rows),
                              'Status':'NO_CONFLICT_IN_INSPECTED_REGISTER_NOT_ADDITIONAL_AUTHORITY'})
        self.save(self.out/'S3_Targeted_Namespace_Check.json',{'Inspected_Direct_Root_Registers':namespace,
            'Selected_S2_Registered_Units':len(chosen),'Search_Scope':'Named experiment registers in 01_governance, not a recursive Drive search'})
        return {'S2_Records_Verified':len(self.refs),'Supplementary_Base_Units':128,'Employee_Data_Read':False,
                'Other_Direct_Experiment_Registers_Inspected':len(namespace)}
    def recorded_name(self,name):
        found=[r for r in self.reviewed_refs if PurePosixPath(r['Path']).name==name]
        need(len({(r['Path'],r['SHA256']) for r in found})==1,'Missing/ambiguous v3 reference '+name)
        return found[0]
    def primary_authority(self):
        self.primary_plan=self.read(self.recorded_name('Step5_Transfer_Analysis_Plan_v5_C5_Accepted_20261108.docx'),'FROZEN_V5')
        need(hb(self.primary_plan)==self.cfg['Expected_Frozen_v5_SHA256'],'Frozen v5 expected identity conflict')
        self.p7=self.parsed(self.recorded_name('Phase7_Specification.json'),'P7_SPEC')
        need(self.p7['Plan_SHA256']==hb(self.primary_plan),'P7 configuration binds another plan')
        primary=self.recorded_name('Step5_Final_Completion_Receipt.json')
        need(primary['SHA256']==self.cfg['Expected_Step5_Completion_SHA256'],'Primary completion reference conflicts')
        self.primary_receipt=self.parsed(primary,'STEP5_COMPLETION')
        need(self.primary_receipt['Step5_Complete'] and self.primary_receipt['Phase13_Complete'],'Primary analysis is not complete')
        if self.primary_receipt.get('Notebook'):
            self.read(self.primary_receipt['Notebook'],'PRIMARY_EXECUTED_NOTEBOOK_SNAPSHOT',self.refs['STEP5_COMPLETION'])
        for name,check in self.primary_receipt['Mandatory_Checks'].items():
            need(check['Status']=='PASS','Primary mandatory check not PASS: '+name)
            evidence=self.parsed(check['Evidence'],'PRIMARY_CHECK_'+name,self.refs['STEP5_COMPLETION'])
            need(evidence.get('Status')=='PASS','Primary saved check not PASS: '+name)
        for key in ['Final_Verification_Report','Final_Artifact_Crosswalk','Final_Artifact_Inventory']:
            obj=self.parsed(self.primary_receipt[key],key,self.refs['STEP5_COMPLETION'])
            if key=='Final_Verification_Report':self.primary_verification=obj
        self.frozen_receipt=json.loads(self.control('FREEZE_RECEIPT'))
        self.frozen_commit=json.loads(self.control('FREEZE_COMMIT'))
        need(self.frozen_commit['Status']=='VERIFIED_RESEARCHER_FREEZE' and
             self.frozen_receipt['Selected_Plan_SHA256']==hb(self.primary_plan),'Frozen primary receipt conflicts')
        self.governance={}
        for role in ['INPUT_MANIFEST','FEATURE_REGISTER','COMPENSATION_REGISTER','TARGET_REGISTER','EXPERIMENT_REGISTER','SEED_REGISTER','CHANGE_REGISTER','D0_MODEL_CONFIG','D0_ENVIRONMENT','OUTER_VALIDATION','P2_REPORT','P3_REPORT']:
            b=self.control(role);obj=table(b) if self.p7['Controls'][role]['Path'].endswith('.csv') else json.loads(b)
            self.add_catalog(obj,self.refs[role]);self.governance[role]=obj
        self.input_pins={r['Input_Role']:{'Path':r['Path'],'SHA256':r['Recorded_SHA256'],'Authority':self.refs['INPUT_MANIFEST']}
                         for r in self.governance['INPUT_MANIFEST']}
        self.canonical=[r['Canonical input'] for r in sorted(self.governance['FEATURE_REGISTER'],key=lambda r:int(r['Order']))]
        need(len(self.canonical)==8 and self.canonical[3]=='Compensation_Raw_Monthly','Unexpected canonical feature register')
        self.targets={r['Cohort']:r for r in self.governance['TARGET_REGISTER']}
        self.save(self.out/'governance/Binding_Authority_Records.json',{'Completed_Primary_Receipt':self.primary_receipt,'Primary_Frozen_Plan':self.refs['FROZEN_V5'],'Supplementary_S2_Finalization':self.refs['S2_FINALIZATION'],'No_New_Approval':True})
        self.roles={r['Fit_ID']:r for r in self.governance['EXPERIMENT_REGISTER'] if r.get('Procedure_ID') in ['P01','P02','P03','P04'] and r['Scope'] in ['FULL_SOURCE','NESTED']}
        need(len(self.roles)==64,'Primary full/outer scope must contain 64 roles')
        # Current researcher decisions are retained as current amendments, never
        # represented as original frozen-plan or supervisor decisions.
        for name in ['Step5_Reporting_Scope_Decision_v1_20261112.json']:
            decision=self.parsed(self.recorded_name(name),'REPORTING_DECISION')
            self.save(self.out/'governance/Primary_Reporting_Decision.json',{'Source':self.refs['REPORTING_DECISION'],'Record':decision,
                 '74_Original_Unavailable_Intervals':'Preserved; no recalculation or replacement'})
        self.p7_inventory=self.parsed(self.recorded_name('Phase7_Artifact_Inventory.csv'),'P7_INVENTORY')
        self.readonly_code={}
        codeparent=PurePosixPath(self.refs['P7_SPEC']['Path']).parent
        for key,name in [('Engine','phase7_engine.py'),('Common','phase7_common.py'),('Runtime','phase7_runtime.py'),('Scope','phase7_scope.py'),('Metrics','phase7_metrics.py')]:
            b=self.read({'Path':str(codeparent/name),'SHA256':self.p7[key+'_SHA256']},'EXECUTED_P7_CODE_'+key,self.refs['P7_SPEC'])
            ast.parse(b.decode('utf-8-sig'),filename=name)
        configs=[r for r in self.p7_inventory if '/P7_20261110T070709Z_f1378b/' in r['Exact_Path'] and PurePosixPath(r['Exact_Path']).name=='Phase7_Execution_Configuration.json']
        need(len(configs)==1,'Missing/ambiguous exact P7 execution configuration')
        execution=self.parsed({'Path':configs[0]['Exact_Path'],'SHA256':configs[0]['SHA256']},'P7_EXECUTION_CONFIG',self.refs['P7_INVENTORY'])
        need(execution['LR']==self.governance['D0_MODEL_CONFIG']['LR'],'P7 executed LR configuration differs from frozen D0 model rules')
        self.matrix=self.parsed(self.recorded_name('Phase7_Required_Execution_Matrix.csv'),'P7_MATRIX')
        need(len(self.matrix)==64,'P7 matrix not 64 distinct scopes')
        return {'Frozen_v5':self.refs['FROZEN_V5'],'Completed_Primary':self.refs['STEP5_COMPLETION'],
                'Frozen_Registers':7,'LR_Principal_Scopes':64,'Supplementary_Plan':self.refs['SUPPLEMENTARY_V3']}
    def relocation(self):
        rr=self.parsed(self.recorded_name('Relocation_Activation_Receipt.json'),'RELOCATION_ACTIVATION')
        need(rr['Status']=='VERIFIED_RELOCATION' and rr['Scientific_Methods_Changed'] is False,'Unreleased or method-changing relocation')
        record=self.parsed(rr['Relocation_Record'],'RELOCATION_RECORD',self.refs['RELOCATION_ACTIVATION'])
        config=self.parsed({'Path':rr['Active_Config_Path'],'SHA256':rr['Active_Config_SHA256']},'RELOCATION_CONFIG',self.refs['RELOCATION_ACTIVATION'])
        rows=record['Files'];need(rows,'Relocation has no per-file hash associations')
        for r in rows:
            old,new=r['Old_Exact_Path'],r['New_Exact_Path']
            need(old.startswith(rr['Old_Root']+'/') and new.startswith(rr['New_Root']+'/'),'Relocation escapes recorded roots')
            need(old[len(rr['Old_Root']):]==new[len(rr['New_Root']):],'Relocation changes relative file path')
            self.aliases[old]={'Path':new,'SHA256':r['SHA256'],'Authority':self.refs['RELOCATION_RECORD']}
        # Only files needed by S3 are read; old ZIPs and unrelated historical files
        # remain untouched, and are not requirements merely because listed.
        for extra in self.cfg.get('EXTRA_EXACT_BINDINGS',[]):
            authority=self.parsed(extra['Authority'],'EXTRA_ALIAS_AUTHORITY_'+str(len(self.aliases)))
            matches=[p for p in pins(authority) if p['Path']==extra['Path'] and p['SHA256']==extra['SHA256']]
            need(matches,'Extra binding lacks path/hash association in its governing evidence: '+str(extra))
            self.catalog[extra['Path']].append({**extra,'Authority':extra['Authority']})
        self.p5=json.loads(self.control('P5_BINDING'));self.p4=json.loads(self.control('P4_BINDING'))
        need(self.p5['Status']=='VERIFIED_PHASE5_IMPLEMENTATION','P5 binding not released')
        self.read(self.p5['Uncertainty_Code'],'UNCERTAINTY_IMPLEMENTATION',self.refs['P5_BINDING'])
        self.save(self.out/'Verified_Relocation_Aliases.json',{'Activation':self.refs['RELOCATION_ACTIVATION'],'Aliases':self.aliases,
             'Old_Records_Rewritten':False,'Read_Only_Targeted_Resolution':True})
        self.issue('Unreferenced historical relocation entries','VERIFIED_HISTORICAL_OPTIONAL_REFERENCE',
                   'Relocation table is verified; unrelated files and old ZIPs are outside S3 required scope.',
                   evidence=self.refs['RELOCATION_RECORD'])
        return {'Relocation_Entries':len(self.aliases),'P5_Current_Binding':self.refs['P5_BINDING'],'Uncertainty_Code':self.refs['UNCERTAINTY_IMPLEMENTATION']}

    def inputs(self):
        need(all(r['Status']=='PASS' for r in self.governance['P2_REPORT']) and all(r['Status']=='PASS' for r in self.governance['P3_REPORT']),'Completed input/alignment report has a non-PASS check')
        self.parsed(self.input_pins['COMPENSATION_CLARIFICATION'],'REGISTERED_COMPENSATION_UNITS',self.refs['INPUT_MANIFEST'])
        roles=['IBM_STRICT','IBM_EXPANDED','IBM_CORRECTED_MASTER','HR_STRICT','HR_EXPANDED']
        for role in roles:
            need(role in self.input_pins,'Missing frozen input role '+role)
            self.data[role]=table(self.read(self.input_pins[role],role))
            rows=self.data[role];need(rows,'Empty registered input '+role)
            ids=[r.get('Row_ID','') for r in rows]
            need(all(ids) and len(ids)==len(set(ids)),'Blank/duplicate Row_ID in '+role)
            expected=1470 if role.startswith('IBM') else 311
            need(len(rows)==expected,'Registered domain count differs '+role)
            if role.endswith(('_STRICT','_EXPANDED')):
                config='Strict' if role.endswith('STRICT') else 'Expanded'
                cols=self.canonical[:4] if config=='Strict' else self.canonical
                need(all(c in rows[0] for c in cols),'Missing canonical ingredient '+role)
                for c in cols:
                    values=[r[c] for r in rows]
                    if c in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']:
                        nonmissing=[decimal(v) for v in values if v!='']
                        need(nonmissing,'All-missing required numeric column '+role+' '+c)
                        if c=='Compensation_Raw_Monthly':
                            need(len(nonmissing)==len(rows),'Missing compensation is not imputable: '+role)
                    else:
                        need(any(v!='' for v in values),'All-missing required categorical column '+role+' '+c)
                        need('__MISSING__' not in values,'Reserved-token collision '+role+' '+c)
                need(set(r['Sex_Gender'] for r in rows)-{''} <= {'F','M'},'Sex/gender encoding differs from registered rule')
                self.schema.append({'Role':role,'Domain':role.split('_')[0],'Configuration':config,
                    'N':len(rows),'Unique_Row_IDs':len(set(ids)),'Canonical_Ingredient_Order':json.dumps(cols),
                    'Model_X_Order_Not_Materialized':json.dumps([('Compensation_Source_Rank' if c=='Compensation_Raw_Monthly' else c) for c in cols]),
                    'Status':'PASS','Evidence':json.dumps(self.refs[role]),
                    'Mode':'CSV schema/type/identity inspection; no preprocessing fit'})
        for domain in ['IBM','HR']:
            strict={r['Row_ID']:r for r in self.data[domain+'_STRICT']}
            expanded={r['Row_ID']:r for r in self.data[domain+'_EXPANDED']}
            need(set(strict)==set(expanded),'Strict/Expanded employee alignment differs '+domain)
            for i in strict:
                for col in self.canonical[:4]:
                    a,b=strict[i][col],expanded[i][col]
                    need((math.isclose(float(decimal(a)),float(decimal(b)),rel_tol=1e-12,abs_tol=1e-12) if col in ['Age','Compensation_Raw_Monthly'] and a and b else a==b),
                         'Strict/Expanded common ingredient mismatch '+domain+' '+col+' Row_ID='+i)
        master={r['Row_ID']:r for r in self.data['IBM_CORRECTED_MASTER']}
        expanded={r['Row_ID']:r for r in self.data['IBM_EXPANDED']}
        need(set(master)==set(expanded),'Corrected IBM master/Expanded employee alignment differs')
        if 'Performance_Common' in next(iter(master.values())):
            need(all(decimal(master[i]['Performance_Common'])==decimal(expanded[i]['Performance_Common']) for i in master),'Corrected master/Expanded performance values differ')
        for cohort,t in self.targets.items():
            rows=self.data[t['Source_Role']]
            need(t['Target'] in rows[0],'Missing registered target '+t['Target'])
            eligible={}
            for r in rows:
                raw=r[t['Target']]
                if raw=='':continue  # Exact frozen missing-label rule; never impute.
                value=decimal(raw);need(value in [0,1],'Target must encode negative=0,positive=1: '+cohort)
                eligible[r['Row_ID']]=int(value)
            need(len(eligible)==int(t['Eligible_N']) and sum(eligible.values())==int(t['Positive_N']),'Target count conflict '+cohort)
            need(digest(sorted(eligible))==t['Eligible_ID_Set_SHA256'],'Eligible ID identity conflict '+cohort+'; Row_ID strings and recorded D0 JSON serialization are retained')
            need(digest(sorted((i,v) for i,v in eligible.items()))==t['Target_ID_Label_SHA256'],'Target ID/label identity conflict '+cohort)
            self.labels[cohort]=eligible
            self.schema.append({'Role':'TARGET_'+cohort,'N':len(eligible),'Positive_N':sum(eligible.values()),
                'Negative_N':len(eligible)-sum(eligible.values()),'Target':t['Target'],'Positive_Class':1,
                'Missing_Label_Rule':t['Missing_Label_Rule'],'Status':'PASS',
                'Eligible_ID_SHA256':digest(sorted(eligible)),'Evidence':json.dumps(self.refs['TARGET_REGISTER'])})
        need(len(self.labels['IBM'])==1470 and len(self.labels['HR_Primary'])==279,'Primary cohort count mismatch')
        # Reuse the completed Phase 3 mapping audit only after rebinding its
        # exact inputs, original-variable sources and governing mapping files.
        p3parent=PurePosixPath(self.p7['Controls']['P3_REPORT']['Path']).parent
        audit=self.parsed(self.nearby(p3parent,'Step5_Approved_Mapping_Comparison.csv'),'APPROVED_MAPPING_AUDIT')
        schema=self.parsed(self.nearby(p3parent,'Step5_Canonical_Feature_Schema.csv'),'REGISTERED_CANONICAL_SCHEMA')
        self.parsed(self.recorded_name('Step5_Unknown_Category_Policy_Audit.json'),'REGISTERED_UNKNOWN_POLICY')
        self.mapping_files={}
        for name in ['Department_Mapping_Table_v1.csv','Job_Role_Mapping_Table_v1.csv','Marital_Status_Mapping_Table_v1.csv','FEATURE_DICTIONARY','Scale_Harmonization_Table_v1.csv','CORRECTION_REGISTRATION']:
            self.mapping_files[name]=self.parsed(self.input_pins[name],'MAPPING_'+name)
        for row in audit:
            need(row['Cohort'] in self.targets and row['Configuration'] in ['Strict','Expanded'],'Unregistered mapping-audit cohort/configuration')
            source_role=self.targets[row['Cohort']]['Source_Role']
            need(source_role in ['IBM_EXPANDED','HR_EXPANDED'],'Unregistered target source role in mapping audit')
            domain=source_role.split('_',1)[0]
            need(int(row['Rows'])==int(self.targets[row['Cohort']]['Eligible_N']),'Mapping audit cohort size differs from target register')
            need(row['Status']=='PASS' and int(row['Mismatch_N'])==int(row['Unsupported_N'])==0,'Existing approved mapping audit not clean')
            active=json.loads(row['Active_Source']);orig=json.loads(row['Original_Source'])
            role=domain+('_STRICT' if row['Configuration']=='Strict' else '_EXPANDED')
            need(active['SHA256']==self.refs[role]['SHA256'],'Prior mapping check covers different active file '+role)
            self.read(orig,'ORIGINAL_TRACE_'+row['Cohort']+'_'+row['Configuration']+'_'+row['Feature'],self.refs['APPROVED_MAPPING_AUDIT'])
        required_trace={(d,c,f) for d in self.targets for c in ['Strict','Expanded'] for f in (self.canonical[:4] if c=='Strict' else self.canonical)}
        observed={(r['Cohort'],r['Configuration'],r['Feature']) for r in audit if r['Status']=='PASS'}
        need(len(observed)==len(audit),'Duplicate mapping-audit cohort/configuration/feature keys')
        need(required_trace<=observed,'Approved mapping coverage is incomplete; exact missing keys: '+str(sorted(required_trace-observed)))
        need(any(r['Cohort']=='IBM' and r['Configuration']=='Expanded' and r['Feature']=='Performance_Common'
                 and r['Execution_Mode']=='NEW_ORIGINAL_MAPPING_COMPARISON' for r in audit),
             'Corrected IBM performance mapping comparison not recorded')
        need({decimal(r['Performance_Common']) for r in self.data['IBM_EXPANDED'] if r['Performance_Common']}<={Decimal(0),Decimal(1)},
             'Corrected IBM performance representation contains unregistered values')
        for role in self.roles.values():
            cols=self.canonical[:4] if role['Feature_Configuration']=='Strict' else self.canonical
            need(json.loads(role['Columns'])==cols,'Frozen experiment feature order differs '+role['Fit_ID'])
            contracts=[r for r in schema if r['Fit_ID']==role['Fit_ID']]
            need(len(contracts)==1 and json.loads(contracts[0]['Ingredient_Columns'])==cols and contracts[0]['Status']=='PASS',
                 'Registered canonical schema missing/conflicting '+role['Fit_ID'])
            modelcols=json.loads(contracts[0]['Model_X_Columns'])
            need('Row_ID' not in modelcols and not any(t['Target'] in modelcols for t in self.targets.values()) and
                 'Compensation_Raw_Monthly' not in modelcols and modelcols[3]=='Compensation_Source_Rank','Invalid X exclusions/schema')
        p2parent=PurePosixPath(self.p7['Controls']['P2_REPORT']['Path']).parent
        protected=self.parsed(self.nearby(p2parent,'Protected_Identity_Bindings.json'),'PROTECTED_BINDINGS')
        for co in ['IBM','HR_Primary']:
            matches=[r for r in protected if r['Cohort']==co];need(len(matches)==1,'Protected identity role missing '+co)
            rows=table(self.read(matches[0],'PROTECTED_'+co,self.refs['PROTECTED_BINDINGS']))
            ids=[r['Row_ID'] for r in rows]
            need(len(ids)==len(set(ids)) and set(ids)==set(self.labels[co]),'Protected coverage differs '+co)
        self.save(self.out/'Input_Validation_Summary.json',{'Active_Inputs':[self.refs[r] for r in roles],
            'Mappings_Reused_After_Fresh_Identity_Verification':self.refs['APPROVED_MAPPING_AUDIT'],
            'Corrected_IBM_Performance':'Recorded original-variable comparison retained; current corrected bytes verified',
            'No_Feature_Matrix_Or_Imputer_Fitted':True,'Eligibility_Only_No_Model_Metrics':True})
        groups=defaultdict(list)
        for role in roles:groups[self.refs[role]['SHA256']].append(role)
        for h,rr in groups.items():
            if len(rr)>1:self.issue('|'.join(rr),'REQUIRED_EVIDENCE_COVERED_BY_DOCUMENTED_EQUIVALENT',
                                   'Intentional byte-identical logical roles in the verified governing manifest.',
                                   evidence={'Roles':rr,'SHA256':h})
        return {'IBM':1470,'HR_Master':311,'HR_Primary':279,'Primary_Positive_Counts':{co:sum(self.labels[co].values()) for co in ['IBM','HR_Primary']},
                'Mapping_Trace_Coverage':len(required_trace),'Protected_Employees':'Unique and fully covered'}
    def memberships(self):
        for role in ['Step4_Outer_Fold_Manifest.csv','Step4_Fold_Input_Bindings.csv','Step4_Fold_Validation_Report.csv']:
            self.read(self.input_pins[role],'ORIGINAL_OUTER_AUTHORITY_'+role,self.refs['INPUT_MANIFEST'])
        raw=self.read(self.p5['Memberships'],'REGISTERED_MEMBERSHIPS',self.refs['P5_BINDING'])
        records=[json.loads(line) for line in gzip.decompress(raw).decode().splitlines() if line.strip()]
        cfg=self.governance['D0_MODEL_CONFIG']
        fitindex=self.parsed(cfg['Membership_Index'],'REGISTERED_FIT_INDEX',self.refs['D0_MODEL_CONFIG'])
        byfit={r['Fit_ID']:r for r in fitindex};need(len(byfit)==len(fitindex),'Duplicate fit-index identity')
        for r in records:self.groups.setdefault(r['Membership_Group'],[]).append(r)
        outer_validation={(r['Cohort'],int(r['Repetition']),int(r['Fold'])):r for r in self.governance['OUTER_VALIDATION']}
        seeds={(r['Fit_ID'],r['Component']):r for r in self.governance['SEED_REGISTER']}
        matrix={r['Fit_Unit_ID']:r for r in self.matrix};need(len(matrix)==64,'P7 matrix duplicate unit identity')
        unique_groups=set()
        for fit,role in self.roles.items():
            idx=byfit[fit];group=role['Membership_Group'];rows=self.groups[group];co=role['Cohort']
            need(idx['Membership_Group']==group and idx['Cohort']==co and len(rows)==23,'Membership group/role/count mismatch '+fit)
            roots=[r for r in rows if r['Layer']=='INNER'];need(len(roots)==4,'Need four inner folds')
            root=roots[0]['Parent_IDs'];held=roots[0]['Source_Held_Out_IDs'];source=set(self.labels[co])
            need(len(root)==len(set(root)) and len(held)==len(set(held)) and not set(root)&set(held)
                 and set(root)|set(held)==source,'Source root/heldout identity or overlap conflict '+fit)
            need(digest(root)==idx['Source_Train_Order_SHA256'] and digest(held)==idx['Source_Held_Out_Order_SHA256'],'Fit index ordered hashes differ '+fit)
            s=int(role['s']);repetition=role['Repetition'];fold=role['Outer_Fold']
            need(int(role['Alternative_Offset'])==0,'Principal scope uses alternate seeds '+fit)
            if role['Scope']=='NESTED':
                ov=outer_validation[(co,int(repetition),int(fold))]
                need(s==5*(int(repetition)-1)+int(fold)-1 and ov['Train_SHA256']==digest(root) and ov['Test_SHA256']==digest(held),'Original outer partition mismatch '+fit)
            else:need(s==100 and not held and set(root)==source,'Invalid full-source scope '+fit)
            expected={'INNER':(4,51000+s),'THRESHOLD':(4,54000+s),'FINAL_CALIBRATION':(3,57000+s),
                      **{'THRESHOLD_CALIBRATION_'+str(k):(3,56000+10*s+k) for k in range(4)}}
            layers=defaultdict(list)
            for r in rows:layers[r['Layer']].append(r)
            need(set(layers)==set(expected),'Unexpected membership layers '+fit)
            for layer,(n,seed) in expected.items():
                splits=sorted(layers[layer],key=lambda r:r['Fold_Zero_Based'])
                need(len(splits)==n and {r['Fold_Zero_Based'] for r in splits}==set(range(n)),'Missing/duplicate folds '+fit+' '+layer)
                parent=root if not layer.startswith('THRESHOLD_CALIBRATION_') else next(r for r in layers['THRESHOLD'] if r['Fold_Zero_Based']==int(layer.rsplit('_',1)[1]))['Train_IDs']
                coverage=[]
                for split in splits:
                    tr,va,pa=split['Train_IDs'],split['Validation_IDs'],split['Parent_IDs']
                    need(split['Cohort']==co and split['Seed']==seed and split['Source_Held_Out_IDs']==held,'Seed/cohort/heldout mismatch '+fit)
                    need(pa==parent and len(tr)==len(set(tr)) and len(va)==len(set(va))
                         and not set(tr)&set(va) and set(tr)|set(va)==set(parent)
                         and not (set(tr)|set(va))&set(held),'Membership nesting/disjointness/coverage failure '+fit+' '+layer)
                    need(digest(pa)==split['Parent_Order_SHA256'] and digest(tr)==split['Train_Order_SHA256']
                         and digest(va)==split['Validation_Order_SHA256'],'Membership ordered hash mismatch '+split['Split_ID'])
                    for ids in [tr,va]:need({self.labels[co][i] for i in ids}=={0,1},'Insufficient class support '+split['Split_ID'])
                    if layer.startswith('THRESHOLD_CALIBRATION_'):
                        k=int(layer.rsplit('_',1)[1]);blocked=next(r for r in layers['THRESHOLD'] if r['Fold_Zero_Based']==k)['Validation_IDs']
                        need(not (set(tr)|set(va))&set(blocked),'Threshold-heldout employee in calibration/preprocessing training parent')
                    coverage.extend(va)
                need(Counter(coverage)==Counter(parent),'Validation coverage is not exactly once '+fit+' '+layer)
                sr=seeds[(fit,layer)];need(int(sr['Seed'])==seed and sr['Membership_Group']==group,'Seed register/group conflict '+fit)
            need(int(seeds[(fit,'LR_INITIALIZATION')]['Seed'])==53000+s,'LR initialization seed conflict')
            mm=matrix[fit];need(mm['Membership_Group']==group and int(mm['Train_N'])==len(root) and int(mm['Heldout_N'])==len(held),'P7 execution matrix applicability differs '+fit)
            self.scopes[fit]={'Role':role,'Train':root,'Heldout':held,'Group':group,'Layers':layers}
            unique_groups.add(group)
        # Crosswalk every nonlinear base unit to the exact inherited LR source scope.
        for unit in self.exp_base:
            parent=unit['LR_Primary_Parent_ID']
            fit=parent if unit['Fit_Scope']=='FULL_SOURCE' else parent+'_r'+unit['Repetition']+'_f'+unit['Outer_Fold']
            need(fit in self.scopes,'No matched original source scope for '+unit['Unit_ID'])
            x=self.scopes[fit];co=x['Role']['Cohort']
            need((co=='IBM')==(unit['Source_Domain']=='IBM') and unit['Configuration'].title()==x['Role']['Feature_Configuration'],'Supplementary cohort/config mismatch')
            self.membership_audit.append({'Supplementary_Unit_ID':unit['Unit_ID'],'LR_Fit_ID':fit,'Cohort':co,'Membership_Group':x['Group'],
                'Membership_Path':self.refs['REGISTERED_MEMBERSHIPS']['Path'],'Membership_SHA256':self.refs['REGISTERED_MEMBERSHIPS']['SHA256'],
                'Train_N':len(x['Train']),'Heldout_N':len(x['Heldout']),'Train_Order_SHA256':digest(x['Train']),
                'Heldout_Order_SHA256':digest(x['Heldout']),'Layers':json.dumps({k:len(v) for k,v in x['Layers'].items()}),
                'Status':'PASS','New_Stopping_Pilots':'LATER_IMPLEMENTATION_DEPENDENCY_NOT_GENERATED'})
        for proc in ['P01','P02','P03','P04']:
            for repetition in range(1,4):
                held=[i for fit,x in self.scopes.items() if x['Role']['Procedure_ID']==proc and x['Role']['Scope']=='NESTED' and int(x['Role']['Repetition'])==repetition for i in x['Heldout']]
                co='IBM' if proc in ['P01','P02'] else 'HR_Primary'
                need(Counter(held)==Counter(self.labels[co].keys()),'Outer validation coverage differs '+proc)
        self.issue('NONLINEAR_STOPPING_PILOTS','LATER_IMPLEMENTATION_DEPENDENCY',
            'Accepted source-only stopping-pilot memberships are new nonlinear implementation dependencies, not existing Step5 folds.',
            'Generate and verify at the registered later stage, using the accepted seed rules; do not regenerate valid inherited folds.')
        return {'Registered_Splits_In_Archive':len(records),'Matched_Principal_Groups':len(unique_groups),
                'Matched_Principal_Splits':sum(len(self.groups[g]) for g in unique_groups),
                'LR_Outer_Scopes':60,'LR_Full_Source_Scopes':4,'Nonlinear_Unit_Crosswalk':len(self.membership_audit),
                'Regenerated_Memberships':0}

    def compensation(self):
        need(self.p4['Status']=='RELEASED_PHASE4_REPAIR' and self.p4['Frozen_Plan_SHA256']==hb(self.primary_plan),'Released compensation/plan conflict')
        implementation=self.read(self.p4['Implementation'],'RELEASED_COMPENSATION_IMPLEMENTATION',self.refs['P4_BINDING'])
        rank=self.read(self.p4['Source_Rank_Code'],'REGISTERED_SOURCE_RANK_CODE',self.refs['P4_BINDING'])
        history=self.p4.get('Historical_D0')
        if history:
            old=self.physical(history['Path']);actual=hb(old.read_bytes()) if old.is_file() else ''
            matched=actual==history['SHA256']
            self.bindings.append({'Logical_Role':'HISTORICAL_D0_CONTEXT_NOT_RELEASED_DEPENDENCY',
                'Governing_Record':json.dumps(self.refs['P4_BINDING']),'Historical_Recorded_Path':history['Path'],
                'Resolved_Current_Path':history['Path'] if old.is_file() else '',
                'Recorded_Expected_SHA256':history['SHA256'],'Observed_SHA256':actual,
                'Schema_Version':'Historical Python source','Cohort_Procedure':'Historical D0',
                'Resolution_Rationale':'Released Phase4 source has no D0 import; retain context without selecting it for nonlinear preprocessing.',
                'Classification':'VERIFIED_HISTORICAL_OPTIONAL_REFERENCE' if matched else 'NONBLOCKING_HISTORICAL_REFERENCE',
                'Status':'PASS' if matched else 'UNVERIFIED_OPTIONAL',
                'Failure_Reason':'' if matched else 'Historical optional file absent or differs; not a released dependency'})
            self.issue('HISTORICAL_D0_CONTEXT','VERIFIED_HISTORICAL_OPTIONAL_REFERENCE' if matched else 'NONBLOCKING_HISTORICAL_REFERENCE',
                'Historical D0 implementation retained as context only; released Phase4 code and rank implementation govern.',
                evidence={'Recorded':history,'Observed_SHA256':actual,'Identity_Verified':matched})
        for name,blob in [('released',implementation),('rank',rank)]:
            ast.parse(blob.decode('utf-8-sig'),filename=name)
        report=table(self.control('P4_REPORT'));need(report and all(r['Status']=='PASS' for r in report),'Released compensation checks are not all PASS')
        for dom,record in self.p4['Registered_References'].items():
            self.read(record,'COMPENSATION_DOMAIN_REFERENCE_'+dom,self.refs['P4_BINDING'])
        self.save(self.out/'Released_Compensation_Rules_And_Identities.json',{
            'Released_Binding':self.refs['P4_BINDING'],'Implementation':self.refs['RELEASED_COMPENSATION_IMPLEMENTATION'],
            'Source_Rank_Code':self.refs['REGISTERED_SOURCE_RANK_CODE'],
            'Registered_Rules':self.governance['COMPENSATION_REGISTER'],
            'Complete_Domain_Exception':self.p4['Complete_Domain_Transductive_Exception'],
            'Later_Modeling_Must_Use':self.p4['Later_Modeling_Must_Use'],
            'Registered_Reference_Identities':self.p4['Registered_References'],
            'New_Transformer_Fits':0,'New_Compatibility_Tests':'NOT_RUN',
            'Dependency_Packages':'Recorded imports/version requirements are checked during later implementation; no training-code imports executed in S3'})
        return {'Released_Implementation':self.refs['RELEASED_COMPENSATION_IMPLEMENTATION'],
                'Source_Rank_Implementation':self.refs['REGISTERED_SOURCE_RANK_CODE'],'Prior_Release_Checks':len(report),
                'Rule_Changes':False,'Compatibility':'NOT_RUN'}
    def seeds_environment(self):
        self.p7_environment=self.parsed(self.recorded_name('Actual_Phase7_Environment.json'),'PRIMARY_EXECUTION_ENVIRONMENT')
        need(not self.p7_environment.get('Drift'),'Recorded Step5 execution environment has unresolved drift')
        proposed=[{'Family':r['Family'],'Source_Domain':r['Source_Domain'],'Requested_Version':r['Values_Or_Rule'],
                   'Status':'NOT_RUN_SUBJECT_TO_COMPATIBILITY'} for r in self.supp_hyper if r['Parameter']=='requested_version']
        need(len(proposed)==4,'Missing family/source runtime requirements')
        need(all(r['Generation_Status']=='NOT_RUN' for r in self.supp_seeds),'S2 seed definitions are not unexecuted rules')
        self.save(self.out/'Seed_Environment_Binding_And_Differences.json',{
            'Completed_Step5_Execution':self.refs['PRIMARY_EXECUTION_ENVIRONMENT'],'Step5_Record':self.p7_environment,
            'Inherited_D0_Environment':self.refs['D0_ENVIRONMENT'],
            'Supplementary_Accepted_Requirements':proposed,'Actual_S3_Administration':self.runtime,
            'S3_Runtime_May_Differ':True,
            'Implication':'Administration does not establish nonlinear training compatibility; exact accepted versions and adapters require later observed checks.',
            'Membership_And_Seed_Check':'Actual inherited memberships were checked against the Step5 register; no seed replay or regeneration.',
            'Supplementary_Seed_Rules':self.supp_seeds,'New_Stopping_Memberships':'LATER_IMPLEMENTATION_DEPENDENCY'})
        frames=self.parsed(self.recorded_name('Employee_Frames.json'),'SAVED_EMPLOYEE_FRAMES')
        for co,key in [('IBM','IBM'),('HR_Primary','HR')]:
            need(key in frames and isinstance(frames[key],list) and len(frames[key])==len(set(frames[key]))
                 and set(frames[key])==set(self.labels[co]),'Saved uncertainty employee frame conflicts '+key)
        draw=self.read(self.recorded_name('Employee_Draw_Indices.npz'),'SAVED_BOOTSTRAP_INDICES')
        # Read only NPY headers to bind saved shapes, not run or regenerate bootstrap.
        shapes={}
        with zipfile.ZipFile(io.BytesIO(draw)) as z:
            need(z.testzip() is None,'Saved NPZ corrupt')
            for name in z.namelist():
                raw=z.read(name);need(raw[:6]==b'\x93NUMPY','Unknown NPZ array format')
                major=raw[6];n=int.from_bytes(raw[8:10] if major==1 else raw[8:12],'little');offset=10 if major==1 else 12
                header=ast.literal_eval(raw[offset:offset+n].decode('latin1').strip())
                shapes[PurePosixPath(name).stem]=header['shape']
        need(shapes.get('IBM')==(2000,1470) and shapes.get('HR')==(2000,279),'Saved employee-bootstrap index shapes differ')
        ci=self.parsed(self.recorded_name('Step5_Confidence_Intervals.csv'),'SAVED_LR_UNCERTAINTY')
        self.save(self.out/'Saved_Uncertainty_Binding.json',{'Frames':self.refs['SAVED_EMPLOYEE_FRAMES'],
            'Indices':self.refs['SAVED_BOOTSTRAP_INDICES'],'Index_Shapes':shapes,'Interval_Table':self.refs['SAVED_LR_UNCERTAINTY'],
            'Released_Procedure':self.refs['UNCERTAINTY_IMPLEMENTATION'],
            'Intervals_Read_Not_Recalculated':len(ci),'New_Draws':0,
            'Scope':'Existing LR uncertainty retained; nonlinear differences need future paired comparisons after authorized fitting.'})
        return {'Primary_Environment':self.refs['PRIMARY_EXECUTION_ENVIRONMENT'],'Proposed_Training_Requirements':proposed,
                'Actual_S3_Runtime':'Recorded separately; no equality requirement or model compatibility PASS',
                'Inherited_Seeds_And_Memberships':'Verified','Saved_Draw_Shapes':shapes}
    def artifact(self,fit,name,optional=False):
        # Filter the verified P7 inventory by both exact run and exact fit directory.
        root='/P7_20261110T070709Z_f1378b/'
        matches=[{'Path':r['Exact_Path'],'SHA256':r['SHA256'],'Authority':self.refs['P7_INVENTORY']}
                 for r in self.p7_inventory if root in r['Exact_Path']
                 and PurePosixPath(r['Exact_Path']).parent.name==fit
                 and PurePosixPath(r['Exact_Path']).name==name]
        unique={(r['Path'],r['SHA256']) for r in matches}
        if optional and not unique:return None
        need(len(unique)==1,'Ambiguous/missing exact LR artifact '+fit+'/'+name+
             '. Required parent: selected P7 run and exact fit directory; no filename-only fallback.')
        return matches[0]
    def predicted(self,record,role,ids,labelmap,fit,C,threshold,source=False):
        rows=table(self.read(record,role,record.get('Authority',self.refs['P7_INVENTORY'])))
        key='Source_Row_ID' if source else 'External_Row_ID'
        need(rows and key in rows[0],'Prediction schema lacks '+key+' for '+fit)
        if fit in self.scopes:
            sr=self.scopes[fit]['Role'];co=sr['Cohort'];ext='HR_Primary' if co=='IBM' else 'IBM'
            target_co=co if source else ext
            target_version=target_co+'::'+self.targets[target_co]['Target']+'::'+self.refs['TARGET_REGISTER']['SHA256']
            for rr in rows:
                need(rr['Procedure_ID']==sr['Procedure_ID'] and rr['Configuration']==sr['Feature_Configuration']
                     and rr['Fit_Scope']==('FULL_SOURCE' if sr['Scope']=='FULL_SOURCE' else 'OUTER_SOURCE_REFIT')
                     and rr['Evaluation_Target_Version']==target_version and rr['Prediction_Comparison']=='>=',
                     'Saved prediction procedure/configuration/target/stream identity differs '+fit)
        observed=[r[key] for r in rows]
        need(len(observed)==len(set(observed)) and set(observed)==set(ids),'Prediction employee alignment/keys differ '+fit+' '+role)
        for r in rows:
            need(r['Fit_Unit_ID']==fit and r['Compensation_Representation']=='source_rank','Prediction procedure/representation mismatch')
            need(float(r['Selected_C'])==float(C) and float(r['Selected_Source_Threshold'])==float(threshold),'Saved C/threshold provenance differs '+fit)
            for col in ['Uncalibrated_Probability','Calibrated_Probability']:
                p=decimal(r[col]);need(0<=p<=1,'Nonfinite/out-of-range probability '+fit)
            need(int(r['Predicted_Class'])==int(decimal(r['Calibrated_Probability'])>=Decimal(str(threshold))),'Saved threshold classification differs '+fit)
            if labelmap is not None:need(int(decimal(r['Observed_Target']))==labelmap[r[key]],'Saved outcome/employee identity differs '+fit)
        return {r[key]:r for r in rows}
    def component_evidence(self,fit,scope,index,C):
        root=scope['Train'];held=set(scope['Heldout']);co=scope['Role']['Cohort']
        external=set(self.labels['HR_Primary' if co=='IBM' else 'IBM'])
        for name in ['THRESHOLD_F0','THRESHOLD_F1','THRESHOLD_F2','THRESHOLD_F3','FINAL_CALIBRATED','FINAL_RAW']:
            need(name in index and index[name]['Status']=='COMMITTED','Incomplete LR selected component '+fit+'/'+name)
            item=index[name];cp=str(PurePosixPath(item['Attempt'])/'commit.json')
            commit=self.parsed({'Path':cp,'SHA256':item['Commit_SHA256']},
                               'LR_COMMIT_'+fit+'_'+name,self.refs['LR_INDEX_'+fit])
            need(commit['Context']==item['Context'],'LR component context differs '+fit+'/'+name)
            files=[r for r in commit['Files'] if PurePosixPath(r['Path']).name=='data.json.gz']
            need(len(files)==1,'Missing selected LR metadata '+fit+'/'+name)
            raw=self.read(files[0],'LR_METADATA_'+fit+'_'+name,self.refs['LR_COMMIT_'+fit+'_'+name])
            data=json.loads(gzip.decompress(raw));meta=data['Meta']
            parent=root;blocked=held|external
            if name.startswith('THRESHOLD_F'):
                k=int(name[-1]);split=next(r for r in scope['Layers']['THRESHOLD'] if r['Fold_Zero_Based']==k)
                parent=split['Train_IDs'];blocked|=set(split['Validation_IDs'])
                need(meta['Validation_IDs']==split['Validation_IDs'],'LR threshold heldout mismatch')
                expected=sorted(scope['Layers']['THRESHOLD_CALIBRATION_'+str(k)],key=lambda r:r['Fold_Zero_Based'])
                need(meta['Calibration_Splits']==expected,'Threshold-nested LR calibration identities differ')
            elif name=='FINAL_CALIBRATED':
                expected=sorted(scope['Layers']['FINAL_CALIBRATION'],key=lambda r:r['Fold_Zero_Based'])
                need(meta['Calibration_Splits']==expected,'Final LR calibration identities differ')
            need(meta['Parent_IDs']==parent and meta['External_Outcomes_In_Fit_Interface'] is False,'Selected LR fitting parent/isolation differs')
            expected_params={'C':float(C),'random_state':53000+int(scope['Role']['s']),**self.governance['D0_MODEL_CONFIG']['LR']}
            need(meta['Actual_LR']['Parameters']==expected_params and meta['Actual_LR']['Classes']==[0,1] and meta['Converged'],'Actual saved LR settings/class orientation/convergence differ')
            allowed=[parent] if name=='FINAL_RAW' else [r['Train_IDs'] for r in expected]+[parent]
            need(Counter(digest(t['Train_IDs']) for t in data['Trace'])==Counter(digest(ids) for ids in allowed),'Actual LR fit memberships/counts differ from registered calibration parent')
            if name!='FINAL_RAW':
                state=meta['Calibration_State']
                need(state['method']=='sigmoid' and state['ensemble'] is False and state['classes']==[0,1],'Saved calibration interface differs')
            need(all(set(t['Train_IDs'])<=set(parent) and not set(t['Train_IDs'])&blocked for t in data['Trace']),'Heldout/external employee in saved LR fitting trace')
    def lr_comparators(self):
        need(len(self.scopes)==64,'Principal scope bindings incomplete')
        self.lr_evidence={}
        for ordinal,(fit,scope) in enumerate(sorted(self.scopes.items()),1):
            print('Binding saved LR scope',ordinal,'/64:',fit,flush=True)
            role=scope['Role'];co=role['Cohort'];domain='IBM' if co=='IBM' else 'HR';externalco='HR_Primary' if co=='IBM' else 'IBM'
            if fit=='P01':
                procedure=json.loads(self.control('P6_PROCEDURE'));selection=json.loads(self.control('P6_SELECTED_C'));thr=json.loads(self.control('P6_THRESHOLD'))
                C=selection['Selected_C'];threshold=thr['Selected_Threshold']
                need(float(procedure['C'])==float(C) and float(procedure['Threshold'])==float(threshold),'P01 inherited C/threshold mismatch')
                config=json.loads(self.control('P6_CONFIG'))
                need(config['Memberships']['SHA256']==self.refs['REGISTERED_MEMBERSHIPS']['SHA256'] and config['Features']==self.canonical[:4],'P01 inherited memberships/features differ')
                index=json.loads(self.control('P6_CHECKPOINT_INDEX'))
                for component in ['FINAL_CALIBRATED','FINAL_RAW']:
                    item=index[component];need(item['Status']=='COMMITTED','P6 final component not committed')
                    cp=str(PurePosixPath(item['Attempt'])/'Commit.json')
                    commit=self.parsed({'Path':cp,'SHA256':item['Commit_SHA256']},'P6_COMMIT_'+component,self.refs['P6_CHECKPOINT_INDEX'])
                    records=[p for p in commit['Files'] if PurePosixPath(p['Path']).name=='Unit_Metadata.json']
                    need(len(records)==1,'Missing P6 final metadata')
                    meta=self.parsed(records[0],'P6_METADATA_'+component,self.refs['P6_COMMIT_'+component])
                    need(meta['Parent_IDs']==scope['Train'] and meta['External_Labels_Available_To_Fit'] is False
                         and float(meta['C'])==float(C) and meta['Eligible_Converged'],'P01 metadata fitting/isolation mismatch')
                sourceproc=self.refs['P6_PROCEDURE'];selectionpin=self.refs['P6_SELECTED_C'];thresholdpin=self.refs['P6_THRESHOLD']
                calibrationpin=self.refs['P6_CHECKPOINT_INDEX']
            else:
                proc=self.parsed(self.artifact(fit,'Source_Selected_Procedure.json'),'LR_PROCEDURE_'+fit)
                need(proc['Scope']['Fit_Unit_ID']==fit and proc['Source_Root_IDs_SHA256']==digest(scope['Train'])
                     and proc['No_External_Outcomes_Used'] is True,'LR selected procedure scope/isolation conflict '+fit)
                C=proc['Selected_C'];threshold=proc['Source_Threshold']
                summary=self.parsed(self.artifact(fit,'Source_Candidate_Summary.json'),'LR_CANDIDATES_'+fit)
                foldrows=self.parsed(self.artifact(fit,'Source_Search_Folds.csv'),'LR_INNER_SCORES_'+fit)
                selected=[r for r in summary if float(r['C'])==float(C)]
                need(len(selected)==1 and len(selected[0]['Fold_APs'])==4 and selected[0]['Eligible'],
                     'Selected LR candidate lacks four valid inner scores')
                need(sum(float(r['C'])==float(C) for r in foldrows)==4,'Selected candidate fold evidence incomplete')
                for r in foldrows:need(0<=decimal(r['AP'])<=1,'Invalid saved inner AP')
                optimization=self.parsed(self.artifact(fit,'Threshold_Optimization_Predictions.csv'),'LR_THRESHOLD_OOF_'+fit)
                need({r['Source_Row_ID'] for r in optimization}==set(scope['Train']) and len(optimization)==len(scope['Train']),'LR threshold OOF coverage differs')
                for r in optimization:
                    split=next(x for x in scope['Layers']['THRESHOLD'] if x['Fold_Zero_Based']==int(r['Threshold_Fold']))
                    need(r['Source_Row_ID'] in split['Validation_IDs'] and int(r['Observed_Source_Target'])==self.labels[co][r['Source_Row_ID']],'Threshold OOF membership/outcome link differs')
                self.read(self.artifact(fit,'Threshold_Candidates.csv'),'LR_THRESHOLD_CURVE_'+fit)
                idx=self.parsed(proc['Component_Index'],'LR_INDEX_'+fit,self.refs['LR_PROCEDURE_'+fit])
                self.component_evidence(fit,scope,idx,C)
                sourceproc=self.refs['LR_PROCEDURE_'+fit];selectionpin=self.refs['LR_CANDIDATES_'+fit]
                thresholdpin=self.refs['LR_THRESHOLD_OOF_'+fit];calibrationpin=self.refs['LR_INDEX_'+fit]
            master_ids=[r['Row_ID'] for r in self.data[('HR' if domain=='IBM' else 'IBM')+'_EXPANDED']]
            master=self.predicted(self.artifact(fit,'External_Master_Predictions.csv'),'LR_MASTER_'+fit,master_ids,None,fit,C,threshold)
            ev=self.predicted(self.artifact(fit,'External_Evaluation_Predictions.csv'),'LR_EXTERNAL_'+fit,self.labels[externalco],self.labels[externalco],fit,C,threshold)
            for i,r in ev.items():
                need(all(r[c]==master[i][c] for c in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Source_Threshold','Predicted_Class']),
                     'External evaluation values differ from locked master '+fit)
            if fit!='P01':
                lock=self.parsed(self.artifact(fit,'External_Prediction_Lock.json'),'LR_PREDICTION_LOCK_'+fit)
                need(lock['External_Targets_Parsed'] is False and lock['External_Master']['SHA256']==self.refs['LR_MASTER_'+fit]['SHA256'],'External prediction lock differs '+fit)
            else:
                self.control('P6_PREDICTION_LOCK');self.control('P6_OUTCOME_JOIN')
            heldpin=None
            if scope['Heldout']:
                self.predicted(self.artifact(fit,'Source_Outer_Heldout_Predictions.csv'),'LR_HELDOUT_'+fit,scope['Heldout'],self.labels[co],fit,C,threshold,True)
                heldpin=self.refs['LR_HELDOUT_'+fit]
            metrics=self.parsed(self.artifact(fit,'Scope_Metrics.csv'),'LR_METRICS_'+fit)
            streams={'CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR'}
            need({r['Stream'] for r in metrics if r['Evaluation_Scope']=='EXTERNAL'}==streams,'External saved metric streams incomplete '+fit)
            for r in metrics:
                need(r['Fit_Unit_ID']==fit and r['Evaluation_Scope'] in ['EXTERNAL','SOURCE_OUTER_HELD_OUT'],'Saved metric fit/scope identity differs '+fit)
                expected=len(ev) if r['Evaluation_Scope']=='EXTERNAL' else len(scope['Heldout'])
                need(int(r['N'])==expected and float(r['Selected_C'])==float(C) and float(r['Selected_Source_Threshold'])==float(threshold),'Metric/evaluation/C/threshold linkage differs '+fit)
            self.lr_evidence[fit]={'Source_Selected_Procedure':sourceproc,'Selected_Parameters':selectionpin,'Threshold_Evidence':thresholdpin,
                'Calibration_Records':calibrationpin,'Source_Heldout':heldpin,'External_Master':self.refs['LR_MASTER_'+fit],
                'External_Eligible':self.refs['LR_EXTERNAL_'+fit],'Saved_Metrics':self.refs['LR_METRICS_'+fit],
                'LR_Raw_Stream':'Separate FINAL_RAW estimator with matched selected C and source preprocessing; no raw cutoff',
                'LR_Principal_Stream':'FINAL_CALIBRATED sigmoid ensemble=False; source-selected threshold',
                'Nonlinear_Raw_Definition':'Registered raw diagnostics reuse the calibrated procedure final base; this differs from LR raw comparator fitting',
                'Uncertainty_Table':self.refs['SAVED_LR_UNCERTAINTY'],'Employee_Frames':self.refs['SAVED_EMPLOYEE_FRAMES'],
                'Saved_Draw_Indices':self.refs['SAVED_BOOTSTRAP_INDICES'],'Execution_Configuration':self.refs['P7_SPEC'],
                'Verification_Identity':self.refs['PRIMARY_CHECK_P13_METRIC_READBACK']}
        for unit in self.supp_exp:
            base=unit['Activation_Rule']=='ALWAYS'
            if base:
                fit=unit['LR_Primary_Parent_ID'] if unit['Fit_Scope']=='FULL_SOURCE' else unit['LR_Primary_Parent_ID']+'_r'+unit['Repetition']+'_f'+unit['Outer_Fold']
                evidence=self.lr_evidence[fit]
                row={'Supplementary_Unit_ID':unit['Unit_ID'],'Family':unit['Family'],'LR_Fit_ID':fit,'Status':'PASS',
                     'Direction':unit['Direction'],'Source_Target':unit['Source_Target'],'External_Target':unit['External_Target'],
                     'Configuration':unit['Configuration'],'Compensation':unit['Compensation'],'Fit_Scope':unit['Fit_Scope'],
                     'Evidence':json.dumps(evidence),'Interpretation':'Full-source and outer metrics remain separate; unique employees per saved prediction scope; no metrics recalculated'}
            else:
                row={'Supplementary_Unit_ID':unit['Unit_ID'],'Family':unit['Family'],'LR_Fit_ID':'',
                     'Status':'LATER_CONDITIONAL_BINDING_NOT_ACTIVATED','Evidence':'',
                     'Interpretation':'Conditional compensation/target comparator binding is required only if the registered trigger activates; never substitute the primary target or parent representation.'}
            self.lr_crosswalk.append(row)
        self.save(self.out/'LR_Principal_Binding_Summary.json',{'Bound_Scopes':len(self.lr_evidence),'Full_Source':4,'Outer':60,
             'Matched_Nonlinear_Base_Units':128,'Conditional_Roles_Not_Activated':len(self.supp_exp)-128,
             'Raw_And_Calibrated_Streams_Separate':True,'Metrics_Recalculated':False,'Predictions_Combined_Or_Averaged':False})
        return {'Bound_Principal_LR_Scopes':64,'Full_Source':4,'Outer_Units':60,'Nonlinear_Base_Crosswalk':128,
                'Predictions_Or_Metrics_Recomputed':False,'Source_Fitting_Scores_Used_As_Unbiased_Evaluation':False}
    def preservation(self):
        changed=[]
        for k,(p,h) in enumerate(self.originals.items(),1):
            if k%50==0:print('Preservation check',k,'/',len(self.originals),flush=True)
            if not Path(p).is_file() or hb(Path(p).read_bytes())!=h:changed.append(p)
        need(not changed,'Bound original changed during S3: '+str(changed))
        return {'Original_Files_Rehashed_Unchanged':len(self.originals),'Writes':'Only this new S3 binding and verification run',
                'Models_Fitted':0,'Preprocessing_Fitted':0,'Folds_Regenerated':0,'Bootstrap_Calculations':0,'S4_Executed':False}

    def finish(self):
        report=[]
        for cid,deps in CHECKS:
            r=self.checks.get(cid,{})
            report.append({'Check_ID':cid,'Mandatory':'YES','Status':r.get('Status','NOT_RUN'),
                'Failure_Reason':r.get('Failure_Reason','Not executed' if not r else ''),
                'Evidence_Path':r.get('Evidence',{}).get('Path',''),'Evidence_SHA256':r.get('Evidence',{}).get('SHA256','')})
        required_issues=[r for r in self.issues if r['Classification']=='UNRESOLVED_REQUIRED_IDENTITY']
        ok=all(r['Status']=='PASS' for r in report) and not required_issues
        files={}
        outputs=[
            ('Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv',self.bindings,['Logical_Role','Governing_Record','Historical_Recorded_Path','Resolved_Current_Path','Recorded_Expected_SHA256','Observed_SHA256','Classification','Status','Failure_Reason']),
            ('Supplementary_Nonlinear_Input_Schema_Target_Audit_v1.csv',self.schema,['Role','N','Positive_N','Negative_N','Status']),
            ('Supplementary_Nonlinear_Membership_Binding_Audit_v1.csv',self.membership_audit,['Supplementary_Unit_ID','LR_Fit_ID','Membership_Group','Status']),
            ('Supplementary_Nonlinear_LR_Comparison_Crosswalk_v1.csv',self.lr_crosswalk,['Supplementary_Unit_ID','LR_Fit_ID','Status','Evidence']),
            ('Supplementary_Nonlinear_S3_Issues_v1.csv',self.issues,['Role','Classification','Reason','Missing_Information_Needed','Evidence']),
        ]
        for name,rows,fields in outputs:files[name]=self.put(self.bind/name,cb(rows,fields))
        files['Verification_Report']=self.put(self.out/'Supplementary_Nonlinear_S3_Verification_Report_v1.csv',cb(report,['Check_ID','Mandatory','Status','Failure_Reason','Evidence_Path','Evidence_SHA256']))
        receipt={
            'Run_ID':self.id,'Issued_UTC':datetime.now(timezone.utc).isoformat(),'S3_Complete':ok,
            'Mandatory_Checks':report,'Unresolved_Required_Identities':required_issues,
            'Inputs':[r for r in self.schema if r['Role'] in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','TARGET_IBM','TARGET_HR_Primary']],
            'Membership_Base_Unit_Coverage':len(self.membership_audit),
            'LR_Principal_Scopes_Bound':len(getattr(self,'lr_evidence',{})),
            'Historical_Optional_And_Later_Dependencies':[r for r in self.issues if r['Classification'] not in ['UNRESOLVED_REQUIRED_IDENTITY','BLOCKED_CHECK']],
            'Reports':files,'Scientific_Choices':'Use verified S2 finalized choices only',
            'S4_Compatibility':'NOT_RUN','Candidate_Catalog_Generation':'NOT_RUN',
            'Implementation_Freeze':'PENDING','Training_Release':False,'Substantive_Training':'NOT_RUN',
            'Employee_Data_In_Review_ZIP':False,'Original_74_Intervals':'Unmodified; original reasons retained',
            'Supplementary_HR_Reporting':'Counts-only decision retained; no reference groups invented',
        }
        receiptpin=self.save(self.bind/'Supplementary_Nonlinear_S3_Binding_Receipt_v1.json',receipt)
        # All reports and binding receipt finalized before payload hashing.
        payload=list(self.products)
        arc=lambda p: ('bindings/' if p.is_relative_to(self.bind) else 'verification/')+p.relative_to(self.bind if p.is_relative_to(self.bind) else self.out).as_posix()
        entries=[{'Member_Path':arc(p),'Exact_Path':str(p),'SHA256':hb(p.read_bytes()),'Bytes':p.stat().st_size} for p in payload]
        invpath=self.out/'Supplementary_Nonlinear_S3_Artifact_Inventory_v1.csv'
        invpin=self.put(invpath,cb(entries,['Member_Path','Exact_Path','SHA256','Bytes']))
        covered=payload+[invpath]
        hashespath=self.out/'S3_Payload_SHA256.json'
        hashpin=self.save(hashespath,{'Scope':'Explicit S3 outputs plus inventory; excludes this list, ZIP and external receipt',
            'Entries':[{'Member_Path':arc(p),'SHA256':hb(p.read_bytes()),'Bytes':p.stat().st_size} for p in covered]})
        include=covered+[hashespath]
        archive=self.out/'archives'/(self.id+'_Review.zip')
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
            for p in include:
                need(p.suffix not in ['.joblib','.pkl','.npz','.gz','.zip'],'Private/old archive in S3 payload')
                z.writestr(arc(p),p.read_bytes())
        archivepin=self.put(archive,buffer.getvalue())
        with zipfile.ZipFile(archive) as z:
            names=z.namelist()
            need(len(names)==len(set(names))==len(include) and z.testzip() is None,'S3 ZIP member/CRC failure')
            need(set(names)=={arc(p) for p in include},'S3 archive coverage differs')
            for p in include:need(hb(z.read(arc(p)))==hb(p.read_bytes()),'Archive member hash differs '+arc(p))
            for r in json.loads(z.read(arc(hashespath)))['Entries']:
                b=z.read(r['Member_Path']);need(hb(b)==r['SHA256'] and len(b)==r['Bytes'],'S3 payload manifest mismatch')
        for p,e in zip(payload,entries):need(hb(p.read_bytes())==e['SHA256'],'Payload changed after inventory')
        ext=self.save(self.out/'S3_External_Delivery_Receipt.json',{'Run_ID':self.id,'S3_Complete':ok,
            'Binding_Receipt':receiptpin,'Inventory':invpin,'Hash_List':hashpin,'Review_ZIP':archivepin,
            'Archive_Verification':'PASS','Member_Count':len(include),
            'Hash_Order':'Reports/receipt, inventory, external hash list, ZIP read-back, external receipt',
            'No_Training_Or_S4_Execution':True})
        from IPython.display import display,HTML
        from html import escape
        def show(title,rows,columns):
            html='<h3>'+escape(title)+'</h3><table style="border-collapse:collapse"><tr>'+''.join('<th style="padding:6px">'+escape(c)+'</th>' for c in columns)+'</tr>'
            html+=''.join('<tr>'+''.join('<td style="padding:6px;border:1px solid #ddd">'+escape(str(r.get(c,'')))+'</td>' for c in columns)+'</tr>' for r in rows)
            display(HTML(html+'</table>'))
        show('Mandatory observed S3 checks',report,['Check_ID','Status','Failure_Reason'])
        show('Bound inputs and cohorts',self.schema,['Role','N','Positive_N','Negative_N','Status'])
        show('Required unresolved identities',required_issues,['Role','Reason','Missing_Information_Needed'])
        show('Historical references and later dependencies',receipt['Historical_Optional_And_Later_Dependencies'],['Role','Classification','Reason'])
        print('S3 COMPLETE:',ok,'| Review ZIP read-back: PASS')
        print('Membership crosswalk:',len(self.membership_audit),'/128 base nonlinear units; LR scope bindings:',len(getattr(self,'lr_evidence',{})),'/64')
        print('S4 NOT RUN | Implementation freeze PENDING | Training NOT RUN')
        for name,p in [*files.items(),('Binding receipt',receiptpin),('Artifact inventory',invpin),('Hash list',hashpin),('Review ZIP',archivepin),('External receipt',ext)]:
            print('\n'+name+':\n'+p['Path']+'\nSHA256: '+p['SHA256'])
        print('\nStop after S3. Preserve this run and save the supplementary notebook with outputs.')
        self.delivery=ext
        return archivepin
