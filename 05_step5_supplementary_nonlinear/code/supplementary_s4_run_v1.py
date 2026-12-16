"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S4 administration: verified evidence, explicit setup, synthetic checks, versioned outputs.
No scientific-library imports or fits occur at module import.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from collections import Counter
import json,csv,io,hashlib,ast,uuid,os,sys,platform,importlib.util,importlib.metadata as md
import subprocess,zipfile,traceback,copy,warnings,time

LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def hb(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def csv_rows(b):
    r=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),'Invalid CSV headers')
    out=list(r);need(all(None not in row and all(v is not None for v in row.values()) for row in out),'Malformed CSV width')
    return out
def csv_bytes(rows,fields=()):
    keys=list(dict.fromkeys(['Analysis_Label',*fields,*(k for r in rows for k in r)]))
    s=io.StringIO(newline='');w=csv.DictWriter(s,keys,lineterminator='\n');w.writeheader()
    w.writerows({'Analysis_Label':LABEL,**r} for r in rows);return ('\ufeff'+s.getvalue()).encode()
def filehash(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def version(name):
    try:return md.version(name)
    except md.PackageNotFoundError:return 'NOT_INSTALLED'

class S4Run:
    def __init__(self,cfg,sources):
        self.cfg=cfg;self.root=Path(cfg['Supplementary_Root']);self.id=cfg['S4_Run_ID']
        need(self.id and '/' not in self.id and '\\' not in self.id,'Explicit simple S4 run ID required')
        for folder in ['03_preprocessing','09_verification']:
            need((self.root/folder).is_dir(),'Missing existing S1 folder '+str(self.root/folder))
        self.impl=self.root/'03_preprocessing'/self.id;self.out=self.root/'09_verification'/self.id
        self.impl.mkdir(exist_ok=True);self.out.mkdir(exist_ok=True)
        self.paths={};self.code_ids={};self.bound={};self.reports={};self.authority_ok=False;self.environment_ok=False;self.suite=None
        self.checks=[];self.global_checks=[];self.actual_events=[];self.completed=False
        for name,code in sources.items():
            path=self.impl/'code'/name
            pin=self.put(path,code.encode('utf-8'));self.paths[name]=path;self.code_ids[name]=pin['SHA256']
        self.save(self.impl/'S4_Configuration.json',{'Configuration':cfg,'Executable_Module_Identities':self.code_ids})
        complete=self.out/'S4_External_Delivery_Receipt.json'
        if complete.is_file():
            data=json.loads(complete.read_bytes())
            need(data['Code_Identities']==self.code_ids,'Completed run uses different code; choose a new versioned S4_Run_ID')
            need(filehash(data['Review_ZIP']['Path'])==data['Review_ZIP']['SHA256'],'Completed S4 review ZIP changed')
            self.completed=True;self.completed_receipt=data
        if not self.completed:self.snapshot_environment('BEFORE_SETUP')
        print('Exact S4 run:',self.id,'\nImplementation:',self.impl,'\nVerification:',self.out,flush=True)
        print('Keep this same S4_Run_ID after a runtime restart. A code correction requires a new successor run ID.')
    def put(self,path,blob):
        p=Path(path)
        need(any(p.resolve().is_relative_to(r.resolve()) for r in [self.impl,self.out]),'Write outside this S4 run prohibited')
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():need(p.read_bytes()==blob,'Immutable output differs: '+str(p)+'. Preserve this run and select a new S4_Run_ID.')
        else:
            temp=p.parent/('.tmp_'+uuid.uuid4().hex)
            with temp.open('xb') as f:f.write(blob);f.flush();os.fsync(f.fileno())
            need(not p.exists(),'Concurrent write detected');os.replace(temp,p)
        need(p.read_bytes()==blob,'Read-back mismatch '+str(p))
        return {'Path':str(p),'SHA256':hb(blob),'Bytes':len(blob)}
    def save(self,path,obj):return self.put(path,jb({'Analysis_Label':LABEL,**obj}))
    def unique_save(self,folder,stem,obj):
        return self.save(Path(folder)/(stem+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),obj)
    def read(self,pin,role):
        p=Path(pin['Path']);need(p.is_file(),'Missing exact '+role+': '+str(p)+'; expected SHA256='+pin['SHA256'])
        actual=filehash(p);need(actual==pin['SHA256'],'Identity conflict '+role+': expected='+pin['SHA256']+' observed='+actual)
        self.bound[role]={'Path':str(p),'SHA256':actual,'Authority':pin.get('Authority','Recorded governing reference')}
        return p.read_bytes()
    def one_global(self,cid,fn):
        if self.completed:
            print(cid,'REUSED_PREVIOUSLY_FINALIZED_RUN; no check or fit repeated',flush=True)
            return 'PASS' if self.completed_receipt['S4_Complete'] else 'FAIL'
        try:observed=fn();status='PASS';reason=''
        except Exception as exc:observed={'Failure_Reason':str(exc),'Traceback':traceback.format_exc()};status='FAIL';reason=str(exc)
        pin=self.unique_save(self.out/'administration_checks',cid,{'Check_ID':cid,'Status':status,'Observed':observed,
                 'Code_Identities':self.code_ids,'Failure_Reason':reason})
        self.global_checks.append({'Check_ID':cid,'Family':'ALL','Configuration':'ALL','Status':status,
            'Requirement':cid,'Observed_Result':json.dumps(observed),'Evidence_Path':pin['Path'],'Evidence_SHA256':pin['SHA256'],
            'Failure_Reason':reason,'Warning_Count':0})
        print(cid,status,reason,flush=True);return status
    def source_role(self,role,parse=None,copy_governance=False):
        rows=[r for r in self.bindings if r['Logical_Role']==role and r['Status']=='PASS']
        unique={(r['Resolved_Current_Path'],r['Observed_SHA256'],r['Recorded_Expected_SHA256']) for r in rows}
        need(len(unique)==1,'Missing/ambiguous exact S3 logical role '+role)
        path,observed,expected=next(iter(unique));need(observed==expected,'S3 observed-only role cannot supply authority '+role)
        pin={'Path':path,'SHA256':expected,'Authority':self.bound['S3_BINDING_REPORT']}
        data=self.read(pin,role)
        if copy_governance:self.put(self.out/'governance'/Path(path).name,data)
        if parse=='csv':return csv_rows(data)
        if parse=='json':return json.loads(data)
        return data
    def authority(self):
        receipt=json.loads(self.read(self.cfg['S3_Binding_Receipt'],'S3_BINDING_RECEIPT'))
        ext=json.loads(self.read(self.cfg['S3_External_Receipt'],'S3_EXTERNAL_RECEIPT'))
        need(receipt['S3_Complete'] and ext['S3_Complete'] and ext['Archive_Verification']=='PASS','Completed S3 receipt missing')
        need(ext['Binding_Receipt']['SHA256']==self.cfg['S3_Binding_Receipt']['SHA256'],'S3 external/binding receipt identity conflict')
        need(ext['Review_ZIP']['SHA256']==self.cfg['S3_Review_Expected_SHA256'],'S3 review ZIP expected identity conflict')
        self.read(ext['Review_ZIP'],'S3_REVIEW_ZIP')
        need(all(r['Status']=='PASS' for r in receipt['Mandatory_Checks']),'S3 required check not PASS')
        need(not receipt['Unresolved_Required_Identities'] and receipt['Membership_Base_Unit_Coverage']==128 and receipt['LR_Principal_Scopes_Bound']==64,'S3 coverage/identity incomplete')
        for name,pin in receipt['Reports'].items():
            rows=csv_rows(self.read(pin,'S3_REPORT_'+name))
            self.reports[name]=rows
            if name=='Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv':
                self.bindings=rows;self.bound['S3_BINDING_REPORT']=dict(pin)
        need(hasattr(self,'bindings'),'S3 evidence-binding report missing')
        s2=self.source_role('S2_FINALIZATION','json',True)
        need(s2['Scientific_Choices']=='FINALIZED' and s2['Final_Implementation_Pretraining_Freeze']=='PENDING','S2 scientific/freeze status conflict')
        self.s2=s2
        self.plan=self.read(s2['Governing_Plan'],'S2_REVIEWED_V3')
        need(Path(s2['Governing_Plan']['Path']).name=='Supplementary_Nonlinear_Transfer_Analysis_Plan_v3_Decisions_Recorded_Draft_20261116.docx','An older governing plan is not permitted')
        decisions=json.loads(self.read(s2['Decisions'],'S2_SCIENTIFIC_DECISIONS'))
        need([d['ID'] for d in decisions['Decisions']]==[f'D{i:02d}' for i in range(1,14)],'D01-D13 identities differ')
        registers={}
        for name,pin in s2['Registers'].items():
            registers[name]=csv_rows(self.read(pin,'S2_REGISTER_'+name))
        self.hyper=next(v for k,v in registers.items() if 'Hyperparameter' in k)
        self.seed_rules=next(v for k,v in registers.items() if 'Seed_Register' in k)
        self.experiment=next(v for k,v in registers.items() if 'Experiment_Register' in k)
        self.feature=self.source_role('FEATURE_REGISTER','csv',True)
        self.marital=self.source_role('MAPPING_Marital_Status_Mapping_Table_v1.csv','csv',True)
        self.primary_environment=self.source_role('PRIMARY_EXECUTION_ENVIRONMENT','json',True)
        self.p4=self.source_role('P4_BINDING','json',True)
        need(self.p4['Status']=='RELEASED_PHASE4_REPAIR','Wrong compensation implementation release')
        released=self.source_role('RELEASED_COMPENSATION_IMPLEMENTATION')
        rank=self.source_role('REGISTERED_SOURCE_RANK_CODE')
        need(hb(rank)==self.p4['Source_Rank_Code']['SHA256'],'Released rank dependency conflicts')
        ast.parse(rank.decode('utf-8-sig'));ast.parse(released.decode('utf-8-sig'))
        self.rank_pin=self.put(self.impl/'dependencies'/'registered_source_rank.py',rank)
        self.put(self.impl/'dependencies'/'released_phase4_reference.py',released)
        # Identity only. Actual inherited employee memberships are never parsed,
        # generated, used for fitting or copied to the synthetic package in S4.
        membership_rows=[r for r in self.bindings if r['Logical_Role']=='REGISTERED_MEMBERSHIPS' and r['Status']=='PASS']
        need(membership_rows,'Inherited membership binding missing')
        for r in membership_rows:
            path=r['Resolved_Current_Path'];expected=r['Recorded_Expected_SHA256']
            need(filehash(path)==expected==r['Observed_SHA256'],'Inherited membership identity changed')
            self.bound['INHERITED_MEMBERSHIPS_IDENTITY_ONLY']={'Path':path,'SHA256':expected,'Content_Parsed':False}
        self.policy=self.make_policy()
        self.policy['Code_Identities']=self.code_ids
        self.policy_pin=self.save(self.impl/'S4_Implementation_Policy.json',self.policy)
        self.source_pin=self.save(self.out/'S4_Verified_Source_Bindings.json',{'Sources':self.bound,
            'Scope':'Governance/code hashes only; actual employee datasets are not loaded or fitted',
            'S3_Receipt':self.cfg['S3_Binding_Receipt']})
        self.authority_ok=True
        return {'S2_Governing_Plan':self.bound['S2_REVIEWED_V3'],'S3_Complete_Verified':True,'Policy':self.policy_pin,
                'Registered_Actual_Memberships_Regenerated':False,'Employee_Data_Frames_Loaded':False}
    def make_policy(self):
        features=sorted(self.feature,key=lambda r:int(r['Order']))
        cols=[r['Canonical input'] for r in features]
        nums=[r['Canonical input'] for r in features if r['Type'].lower().startswith('numeric')]
        need(len(cols)==8 and cols[3]=='Compensation_Raw_Monthly','Canonical feature register differs')
        cat=lambda cc:[i for i,c in enumerate(cc) if c not in nums]
        need(cat(cols[:4])==[1,2] and cat(cols)==[1,2,4,5],'Registered categorical positions conflict')
        versions={};fixed={};translations=[]
        def value(text):
            try:return ast.literal_eval(text)
            except (ValueError,SyntaxError):return text
        for family in ['CB','LG']:
            family_versions={r['Values_Or_Rule'] for r in self.hyper if r['Family']==family and r['Parameter']=='requested_version'}
            need(len(family_versions)==1,'Ambiguous accepted family version '+family)
            versions['catboost' if family=='CB' else 'lightgbm']=next(iter(family_versions))
            bydomain={}
            for domain in ['IBM','HR']:
                rr=[r for r in self.hyper if r['Family']==family and r['Source_Domain']==domain and r['Stage']=='SEARCH' and r['Rule_Type']=='FIXED']
                bydomain[domain]={r['Parameter']:value(r['Values_Or_Rule']) for r in rr}
                if family=='CB':
                    raw=bydomain[domain]['nan_mode']
                    need(raw in ['Forbidden','Forbidden after source median imputation'],'Unrecognized registered nan_mode')
                    bydomain[domain]['nan_mode']='Forbidden'
                    translations.append({'Family':family,'Source_Domain':domain,'Parameter':'nan_mode','Registered_Value':raw,
                        'Native_API_Value':'Forbidden','Rationale':'Source median imputation followed by rejection of any remaining numeric NaN'})
            need(bydomain['IBM']==bydomain['HR'],'Different domain fixed controls require explicit domain-aware implementation')
            fixed[family]=bydomain['IBM']
        historical=self.primary_environment.get('Packages',self.primary_environment.get('Pinned_Packages',{}))
        need('scikit-learn' in historical,'Historical sklearn reference version missing')
        versions['scikit-learn']=historical['scikit-learn']
        need(versions=={'catboost':'1.2.8','lightgbm':'4.6.0','scikit-learn':'1.6.1'},'This exact API implementation requires the accepted family versions and preferred sklearn1.6.1; do not substitute versions')
        mappings={d:tuple((r['Source category'],r['Mapping B']) for r in self.marital if r['Source dataset']==d and r['Source category'])
                  for d in ['IBM','HR']}
        need(all(mappings.values()),'Missing registered domain-specific marital mapping B')
        translations.append({'Family':'CB','Parameter':'sample_weight for native model fitting','Native_API_Value':'Explicit all-one base object weights',
            'Rationale':'CatBoost1.2.8 requires a supplied weight vector to accept Logloss:use_weights=false. Unit weights retain the None weighting branch; optional native Balanced class weights remain separate. Calibrator gets no weights.',
            'Scientific_Stopping_Metric_Changed':False})
        tolerances=[r for r in self.hyper if r['Parameter']=='persistence_probability_tolerance']
        need(tolerances and all(r['Values_Or_Rule']=='atol=1e-10;rtol=1e-8' for r in tolerances),'Registered numerical tolerance differs; no fallback')
        return {'Analysis_Label':LABEL,
            'STRICT':{'Columns':cols[:4],'Numeric_Columns':[c for c in cols[:4] if c in nums],'Categorical_Indices':[1,2]},
            'EXPANDED':{'Columns':cols,'Numeric_Columns':nums,'Categorical_Indices':[1,2,4,5]},
            'Marital_Mappings':mappings,'Fixture_Source_Domain':'IBM','Fixed_Parameters':fixed,'Version_Targets':versions,
            'Synthetic_Parameters':{
                'CB':{'iterations':12,'depth':3,'learning_rate':.1,'l2_leaf_reg':3,'random_strength':0,'bagging_temperature':0,'border_count':32},
                'LG':{'n_estimators':12,'max_depth':3,'num_leaves':5,'learning_rate':.1,'min_child_samples':10,'subsample':1.,
                      'colsample_bytree':1.,'reg_alpha':0.,'reg_lambda':1.,'min_data_per_group':5,'cat_smooth':1}},
            'Synthetic_Seed':73119,'Synthetic_Settings_Authority':'Tiny artificial compatibility fixtures permitted by v3; not scientific candidates or accepted catalog expansion',
            'API_Translations':translations,'Historical_Environment_Reference':historical,
            'Runtime_Target_Interpretation':'CB/LG exact accepted versions; sklearn1.6.1 implements preferred historical interface. Core stack is observed and compared, not declared to match history.',
            'Comparison_Interpretation':'Model-family procedures with appropriate preprocessing; weighting differences are reported and not attributed solely to nonlinearity',
            'No_Scientific_Candidate_Catalogs':True,'No_Actual_Stopping_Memberships':True,'Substantive_Training_Released':False,
            'Fit_Scope_Contract':'Explicit permitted parent IDs, forbidden IDs and source-label identity; S4 contexts enforce synthetic ID prefixes only',
            'Marital_Input_Contract':'Raw canonical ingredient strings are mapped once via the verified deterministic Mapping B; no learned/global category merge',
            'ATOL':1e-10,'RTOL':1e-8}
    def snapshot_environment(self,label):
        names=['catboost','lightgbm','scikit-learn','numpy','pandas','scipy','joblib','threadpoolctl','cloudpickle']
        obj={'Label':label,'UTC':datetime.now(timezone.utc).isoformat(),'Asia_Beirut':datetime.now(ZoneInfo('Asia/Beirut')).isoformat(),
             'Python':sys.version,'Executable':sys.executable,'Platform':platform.platform(),'Machine':platform.machine(),
             'Packages':{n:version(n) for n in names},'PID':os.getpid(),
             'Thread_Environment':{n:os.environ.get(n) for n in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']},
             'Historical_Primary_Environment_Unchanged':True}
        self.unique_save(self.out/'environment',label,obj)
        return obj
    def setup(self,install=False):
        if self.completed:print('Finalized S4 run reused; no setup repeated.');return
        need(self.authority_ok,'Run and pass S4 authority first')
        desired=self.policy['Version_Targets'];before=self.snapshot_environment('EXPLICIT_SETUP_BEFORE')
        missing={k:v for k,v in desired.items() if version(k)!=v}
        if not missing and not install:
            print('Accepted model versions and preferred sklearn interface already installed; no pip command run.')
            return {'Setup':'NO_CHANGE','Restart_Required':False}
        if not install:
            print('Packages requiring explicit setup:',missing)
            print('Set INSTALL_ACCEPTED_PACKAGES=True in this setup cell and run it. Then restart the runtime manually and rerun the S4 cells in order with the SAME S4_Run_ID.')
            return {'Setup':'NOT_RUN','Missing_Or_Different':missing,'Restart_Required_After_Install':True}
        setup=self.out/'environment'/('SETUP_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        setup.mkdir()
        req=[name+'=='+v for name,v in desired.items()]
        planned=setup/'pip_dry_run_report.json'
        cmd=[sys.executable,'-m','pip','install','--disable-pip-version-check','--only-binary=:all:','--dry-run','--report',str(planned),*req]
        print('Resolving exact package targets; no changes yet...',flush=True)
        dry=subprocess.run(cmd,text=True,capture_output=True)
        self.save(setup/'Dry_Run_Execution.json',{'Command':cmd,'Return_Code':dry.returncode,'Stdout':dry.stdout,'Stderr':dry.stderr})
        need(dry.returncode==0,'Accepted environment resolution failed; see exact pip dry-run evidence '+str(setup))
        plan=json.loads(planned.read_bytes())
        if not plan.get('install'):
            print('Exact targets and dependencies already satisfied; no installation or restart needed.')
            return {'Setup':'NO_CHANGE_DEPENDENCIES_RESOLVED','Restart_Required':False}
        for item in plan.get('install',[]):
            name=item['metadata']['name'];present=version(name)
            need(name.lower().replace('_','-') in desired or present=='NOT_INSTALLED',
                 'Setup would change an already installed dependency '+name+' '+present+
                 '. No unrelated upgrade is allowed automatically; inspect '+str(planned)+' and document a reviewed remedy.')
        report=setup/'pip_install_report.json'
        command=[sys.executable,'-m','pip','install','--disable-pip-version-check','--only-binary=:all:','--report',str(report),*req]
        print('Installing explicit targets; this may take several minutes. Full pip output will be saved in '+str(setup),flush=True)
        result=subprocess.run(command,text=True,capture_output=True)
        pin=self.save(setup/'Install_Execution.json',{'Command':command,'Return_Code':result.returncode,'Stdout':result.stdout,
            'Stderr':result.stderr,'Before':before,'Targets':desired,'Historical_Files_Modified':False})
        after=self.snapshot_environment('AFTER_INSTALL_BEFORE_RESTART')
        need(result.returncode==0,'Accepted package installation failed; preserve '+pin['Path']+'; compatibility remains unsuccessful')
        self.save(setup/'Restart_Required.json',{'Instruction':'Restart runtime manually; retain exact S4_Run_ID and rerun definitions/authority before tests',
                  'PID_Before_Restart':os.getpid(),'Before':before,'After':after,'Install_Record':pin,'Training_Released':False})
        print('INSTALLATION FINISHED. STOP HERE AND RESTART THE RUNTIME manually.')
        print('Keep exact S4_Run_ID:',self.id)
        print('Then rerun S4 cells from S4-1 in order. Setup will detect matching versions and make no changes.')
        return {'Setup':'INSTALLED','Restart_Required':True}

    def environment(self):
        need(self.authority_ok,'S4 authority not verified')
        for path in (self.out/'environment').glob('SETUP_*/Restart_Required.json'):
            record=json.loads(path.read_bytes())
            proof=_s4_restart_proof(record)
            self.unique_save(self.out/'environment','Verified_Interpreter_Restart',proof)
        targets=self.policy['Version_Targets']
        need(all(version(name)==expected for name,expected in targets.items()),'ACCEPTED_ENVIRONMENT_NOT_READY: '+str({n:{'Expected':v,'Observed':version(n)} for n,v in targets.items() if version(n)!=v})+'. Use the explicit setup cell; no substitution.')
        import numpy,pandas,scipy,sklearn,catboost,lightgbm,joblib,threadpoolctl
        actual_modules={'catboost':catboost.__version__,'lightgbm':lightgbm.__version__,'scikit-learn':sklearn.__version__}
        need(actual_modules==targets,'Loaded modules differ from installed versions: restart the runtime.')
        observed=self.snapshot_environment('OBSERVED_AFTER_SETUP_AND_RESTART')
        wrapper_files={'catboost_core':Path(catboost.__file__).parent/'core.py',
                       'lightgbm_sklearn':Path(lightgbm.__file__).parent/'sklearn.py',
                       'sklearn_calibration':Path(sklearn.__file__).parent/'calibration.py'}
        records={}
        for name in ['catboost','lightgbm','scikit-learn']:
            dist=md.distribution(name);record=dist.read_text('RECORD')
            records[name]={'Installed_Version':version(name),'Distribution_RECORD_SHA256':hb(record.encode()) if record else None,
                           'Wheel_Archive_SHA256':'Only available in pip install reports when setup actually downloaded/installed the wheel; no prior seal invented'}
        self.environment_signature={'Python':sys.version,'Platform':platform.platform(),'Packages':observed['Packages']}
        self.environment_record={**observed,'Actual_Loaded_Model_Interfaces':actual_modules,'Accepted_S4_Targets':targets,
            'Historical_Primary_Reference':self.primary_environment,
            'Differences_From_Historical_Packages':{n:{'Historical':v,'S4_Observed':observed['Packages'].get(n,'NOT_RECORDED')} for n,v in self.policy['Historical_Environment_Reference'].items() if observed['Packages'].get(n)!=v},
            'Distribution_Records':records,
            'Executed_Dependency_Source_Files':{name:{'Path':str(p),'Observed_SHA256':filehash(p)} for name,p in wrapper_files.items()},
            'Threadpools_Observed':threadpoolctl.threadpool_info(),
            'Training_Fit_Thread_Policy':'threadpool_limits(1), CatBoost thread_count=1, LightGBM n_jobs=1',
            'This_Is_A_Training_Release':False}
        self.environment_pin=self.unique_save(self.out/'environment','Verified_S4_Environment',self.environment_record)
        self.environment_ok=True
        return {'Environment':self.environment_pin,'Versions':actual_modules,'Actual_Core_Packages':observed['Packages'],
                'Historical_Differences_Are_Recorded_Not_Silently_Substituted':True}
    def load_module(self,name,key):
        path=self.paths[name];need(filehash(path)==self.code_ids[name],'Executable module changed: '+str(path))
        if key in sys.modules:return sys.modules[key]
        spec=importlib.util.spec_from_file_location(key,path);module=importlib.util.module_from_spec(spec);sys.modules[key]=module
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:spec.loader.exec_module(module)
        finally:sys.dont_write_bytecode=old
        return module
    def prepare_suite(self):
        need(self.authority_ok and self.environment_ok,'Authority/environment prerequisites must pass before importing or fitting procedures')
        if self.suite is not None:return
        self.m=self.load_module('supplementary_nonlinear_preprocessing_v1.py','supp_s4_impl_'+self.code_ids['supplementary_nonlinear_preprocessing_v1.py'][:16])
        self.t=self.load_module('supplementary_s4_synthetic_checks_v1.py','supp_s4_checks_'+self.code_ids['supplementary_s4_synthetic_checks_v1.py'][:16])
        self.m.configure_rank(self.rank_pin['Path'],self.rank_pin['SHA256'])
        self.suite=self.t.CompatibilitySuite(self.m,self.policy,self.out,self.put,self.save)
        need(self.suite.required==self.required_tests(),'Required S4 test matrix differs from saved configuration')
        pointer=self.out/'S4_Recovery_Current.json'
        candidates=[]
        for f,c,n in self.required_tests():
            history=self.out/'recovery_history'/('S4_'+f+'_'+c+'_'+n+'.json')
            if history.is_file():
                record=json.loads(history.read_bytes())
                need(record['Code_Identities']==self.code_ids,'Immutable recovery history code conflict')
                need(isinstance(record.get('Check_Count'),int),'Recovery history lacks explicit check count')
                candidates.append(record)
        if candidates:
            highest=max(r['Check_Count'] for r in candidates)
            top=[r for r in candidates if r['Check_Count']==highest]
            need(len(top)==1,'Ambiguous same-sequence recovery checkpoints')
            recovery=top[0]
            if pointer.exists():
                old=json.loads(pointer.read_bytes())
                need(old['Check_Count']<=highest,'Recovery pointer lacks immutable history')
            print('Using exact highest completed check sequence in this run:',highest,flush=True)
        elif pointer.exists():
            raise ValueError('Recovery pointer exists without immutable history; preserve this run for review')
        if candidates:
            need(recovery['Code_Identities']==self.code_ids and recovery['Environment_Signature']==self.environment_signature,
                 'RECOVERY_CODE_OR_ENVIRONMENT_CONFLICT. Preserve this run; restore exact versions/code or use an explicit versioned successor.')
            ck=recovery['Checkpoint'];need(Path(ck['Path']).resolve().is_relative_to((self.impl/'synthetic_checkpoints').resolve()) and recovery.get('Synthetic_Only') is True,'Recovery must use this runâ€™s synthetic checkpoint folder')
            need(filehash(ck['Path'])==ck['SHA256'],'Recovery checkpoint identity changed')
            import joblib
            state=joblib.load(ck['Path'])  # Only this run's trusted, hash-bound SYNTHETIC checkpoint.
            need(state['Code_Identities']==self.code_ids,'Recovered code identity conflict')
            self.suite.fixtures=state['Fixtures'];self.suite.models=state['Models'];self.suite.checks=state['Checks']
            self.m.EVENTS=state['Events']
            for row in self.suite.checks:
                need(filehash(row['Evidence_Path'])==row['Evidence_SHA256'],'Saved check evidence changed')
            print('Recovered synthetic check state:',len(self.suite.checks),'completed/attempted checks; no fit repeated.',flush=True)
        else:self.m.EVENTS=[]
    def required_tests(self):
        common=['PREPROCESSING','NEGATIVE_GUARDS','RANK_POLICY','CATEGORY_POLICY','CLONE_FIT','RAW_MARGIN','WEIGHTING',
                'CANDIDATE_STOPPING','CALIBRATION','NESTED_ISOLATION','PERSISTENCE','HR_DOMAIN_INTERFACE','EXTERNAL_ISOLATION']
        return [(f,c,n) for f in ['CB','LG'] for c in ['STRICT','EXPANDED'] for n in common]+[
            ('LG','STRICT','NATIVE_EARLY_TERMINATION'),('CB','STRICT','PATIENCE_EARLY_STOPPING')]
    def checkpoint(self):
        import joblib
        state={'Code_Identities':self.code_ids,'Fixtures':self.suite.fixtures,'Models':self.suite.models,
               'Checks':self.suite.checks,'Events':self.m.EVENTS}
        buffer=io.BytesIO();joblib.dump(state,buffer,compress=3)
        last=self.suite.checks[-1]['Check_ID'];path=self.impl/'synthetic_checkpoints'/(last+'.joblib')
        ck=self.put(path,buffer.getvalue())
        record={'Analysis_Label':LABEL,'Code_Identities':self.code_ids,'Environment_Signature':self.environment_signature,
                'Last_Check_ID':last,'Check_Count':len(self.suite.checks),'Checkpoint':ck,'Synthetic_Only':True}
        self.save(self.out/'recovery_history'/(last+'.json'),record)
        # Explicit mutable active-recovery pointer in this S4 run only. Every
        # immutable historical checkpoint and pointer version remains preserved.
        dest=self.out/'S4_Recovery_Current.json';temp=dest.parent/('.pointer_'+uuid.uuid4().hex+'.tmp')
        temp.write_bytes(jb(record))
        for attempt in range(8):
            try:os.replace(temp,dest);break
            except PermissionError:
                if attempt==7:raise
                time.sleep(0.05*(attempt+1))  # Retry pointer update only; never repeat a fit.

    def blocked_test(self,f,c,name,reason):
        cid='S4_'+f+'_'+c+'_'+name
        ev=self.save(self.out/'checks'/(cid+'.json'),{'Check_ID':cid,'Status':'BLOCKED','Family':f,'Configuration':c,
            'Fixture_Seed':73119,'Failure_Reason':reason,'Expected_Behavior':'Mandatory observed synthetic compatibility test',
            'Code_Identities':self.code_ids,'Native_Fits_Attempted_By_This_Blocked_Check':0})
        self.suite.checks.append({'Analysis_Label':LABEL,'Check_ID':cid,'Family':f,'Configuration':c,'Requirement':name,
            'Status':'BLOCKED','Observed_Result':'Not executed','Failure_Reason':reason,
            'Evidence_Path':ev['Path'],'Evidence_SHA256':ev['SHA256'],'Fixture_Seed':73119,'Warning_Count':0})
        print(cid,'BLOCKED',reason,flush=True)
    def run_group(self,family,configuration):
        if self.completed:print('Completed S4 run reused; synthetic models not refitted.');return
        try:self.prepare_suite()
        except Exception as exc:
            self.one_global('S4_SUITE_INITIALIZATION_'+family+'_'+configuration,lambda:need(False,str(exc)))
            return
        journal=self.out/'fit_journals'/('J_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+family+'_'+configuration+'.jsonl')
        journal.parent.mkdir(exist_ok=True)
        handle=journal.open('xb')
        def sink(record):
            row={'Analysis_Label':LABEL,'Code_Identities':self.code_ids,'Check_ID':getattr(self,'current_test_id',''),
                 'UTC':datetime.now(timezone.utc).isoformat(),'Event':record}
            handle.write(json.dumps(row,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()+b'\n')
            handle.flush();os.fsync(handle.fileno())
        self.m.EVENT_SINK=sink
        try:
            self._run_group_checks(family,configuration)
        finally:
            self.m.EVENT_SINK=None;handle.close()
    def _run_group_checks(self,family,configuration):
        for f,c,name in self.suite.required:
            if f!=family or c!=configuration:continue
            cid='S4_'+f+'_'+c+'_'+name
            previous=next((r for r in self.suite.checks if r['Check_ID']==cid),None)
            if previous:
                need(filehash(previous['Evidence_Path'])==previous['Evidence_SHA256'],'Changed completed synthetic check '+cid)
                print(cid,previous['Status'],'REUSED_VERIFIED_CHECKPOINT; no fitting repeated',flush=True);continue
            blockers=[r['Check_ID'] for r in self.suite.checks if r['Family']==f and r['Configuration']==c and r['Status']!='PASS']
            if blockers:self.blocked_test(f,c,name,'Earlier mandatory test unsuccessful: '+','.join(blockers))
            else:
                self.current_test_id=cid
                print('Executing synthetic check:',cid,flush=True)
                self.suite.one(f,c,name)
            self.checkpoint()
    def fit_journal_events(self):
        merged={}
        for path in sorted((self.out/'fit_journals').glob('*.jsonl')):
            lines=path.read_bytes().splitlines()
            for i,line in enumerate(lines):
                try:record=json.loads(line)
                except (ValueError,UnicodeDecodeError):
                    need(i==len(lines)-1,'Corrupt nonterminal fit-journal record '+str(path))
                    continue
                need(record['Code_Identities']==self.code_ids,'Fit-journal execution-code conflict')
                event=record['Event']
                need(event['Synthetic'] and all(str(x).startswith('SYN_') for x in event['Training_IDs']),'Non-synthetic employee in S4 audit')
                need(event['Forbidden_Overlap_N']==0,'Fit-journal forbidden overlap')
                merged[event['Event_ID']]=event
        if self.suite:
            for event in self.m.EVENTS:merged[event['Event_ID']]=event
        return list(merged.values())
    def current_rows(self):
        rows=list(self.global_checks)
        known={r['Check_ID']:r for r in self.suite.checks} if self.suite else {}
        for f,c,n in self.required_tests():
            cid='S4_'+f+'_'+c+'_'+n
            rows.append(known.get(cid,{'Check_ID':cid,'Family':f,'Configuration':c,'Requirement':n,
                'Status':'NOT_RUN','Observed_Result':'No executed evidence in current state','Failure_Reason':'Prerequisite unresolved or test cell not run',
                'Evidence_Path':'','Evidence_SHA256':'','Warning_Count':0}))
        return rows
    def preservation(self):
        changes=[]
        for name,pin in self.bound.items():
            if not Path(pin['Path']).is_file() or filehash(pin['Path'])!=pin['SHA256']:changes.append(name)
        for name,path in self.paths.items():
            if filehash(path)!=self.code_ids[name]:changes.append('EXECUTABLE_'+name)
        need(not changes,'Governing/code identity changed during S4: '+str(changes))
        return {'Bound_Files_Unchanged':len(self.bound),'Code_Identities':self.code_ids,
                'Actual_Employee_Data_Fits':0,'Inherited_Fold_Regenerations':0,'Substantive_Models_Fitted':0,
                'Historical_74_Intervals':'Unmodified','Supplementary_HR_Reporting':'Counts-only original decision preserved'}
    def finish(self):
        if self.completed:
            print('Previously completed exact S4 run; review ZIP reverified; no synthetic fit repeated.')
            self.display_receipt(self.completed_receipt);return self.completed_receipt['Review_ZIP']
        self.one_global('S4_PRESERVATION_AND_CODE_IDENTITIES',self.preservation)
        self.one_global('S4_FIT_JOURNAL_INTEGRITY',lambda:{'Synthetic_Events':len(self.fit_journal_events()),'No_Prohibited_Overlap':True})
        rows=self.current_rows()
        globals_needed=['S4_AUTHORITY','S4_ENVIRONMENT','S4_PRESERVATION_AND_CODE_IDENTITIES','S4_FIT_JOURNAL_INTEGRITY']
        passed_globals=all(any(r['Check_ID']==cid and r['Status']=='PASS' for r in rows) for cid in globals_needed)
        ok=passed_globals and len(rows)>=len(self.required_tests())+len(globals_needed) and all(r['Status']=='PASS' for r in rows)
        for r in rows:
            if r['Status']=='PASS':
                need(r.get('Evidence_Path') and filehash(r['Evidence_Path'])==r['Evidence_SHA256'],'PASS without intact executed evidence: '+r['Check_ID'])
        events=self.fit_journal_events()
        audit=[]
        warning_rows=[]
        for e in events:
            audit.append({'Event_ID':e['Event_ID'],'Family':e.get('Family',''),'Configuration':e.get('Configuration',''),
                'Source_Domain':e.get('Source_Domain',''),'Fitting_Role':e['Fitting_Role'],
                'Parent_Layer_Identity':e['Parent_Layer_Identity'],'Stage':e['Stage'],'Synthetic':e['Synthetic'],
                'Training_N':len(e['Training_IDs']),'Training_IDs_SHA256':e['Training_IDs_SHA256'],
                'Parent_IDs_SHA256':e['Parent_IDs_SHA256'],'Forbidden_Overlap_N':e['Forbidden_Overlap_N'],
                'Native_Model_Fit_Attempt':e.get('Model_Fit_Attempt',False),'Native_Model_Fit_Completed':e.get('Native_Fit_Completed',False),
                'Model_Fit_And_Count_Audit_Success':e.get('Model_Fit_Success',False),
                'Native_Completion_Unrecorded':bool(e.get('Model_Fit_Attempt') and not e.get('Model_Fit_Success') and not e.get('Failure_Reason')),
                'Calibrator_Fit_Attempt':e.get('Calibrator_Fit_Attempt',False),'Calibrator_Fit_Completed':e.get('Calibrator_Fit_Completed',False),
                'Iteration_Audit':json.dumps(e.get('Iteration_Audit',{})),'Failure_Reason':e.get('Failure_Reason','')})
            for w in e.get('Warnings',[]):
                warning_rows.append({'Check_ID':'FIT_EVENT','Event_ID':e['Event_ID'],'Family':e.get('Family',''),
                    'Category':w['Category'],'Message':w['Message'],'Status':'OBSERVED_WARNING'})
            for w in e.get('Native_Logs',[]):
                if w['Level']=='WARNING' or any(t in w['Message'].lower() for t in ['no further splits','stopped training','warning']):
                    warning_rows.append({'Check_ID':'NATIVE_MODEL_LOG','Event_ID':e['Event_ID'],'Family':e.get('Family',''),
                        'Category':w['Level'],'Message':w['Message'],'Status':'OBSERVED_NATIVE_DIAGNOSTIC'})
        for r in rows:
            if r['Status']!='PASS':warning_rows.append({'Check_ID':r['Check_ID'],'Category':r['Status'],'Message':r.get('Failure_Reason',''),'Status':r['Status']})
            if r.get('Evidence_Path') and Path(r['Evidence_Path']).is_file():
                ev=json.loads(Path(r['Evidence_Path']).read_bytes())
                for w in ev.get('Warnings',[]):warning_rows.append({'Check_ID':r['Check_ID'],'Category':w['Category'],'Message':w['Message'],'Status':'OBSERVED_WARNING'})
        fit_counts={}
        for e in events:
            key=(e.get('Family','OTHER'),e['Stage'])
            if key not in fit_counts:fit_counts[key]={'Family':key[0],'Fitting_Role':key[1],'Native_Attempts':0,'Native_Completed':0,'Native_Completion_Unrecorded':0,'Calibrator_Attempts':0,'Calibrator_Completed':0}
            item=fit_counts[key];item['Native_Attempts']+=bool(e.get('Model_Fit_Attempt'))
            item['Native_Completed']+=bool(e.get('Native_Fit_Completed'))
            item['Native_Completion_Unrecorded']+=bool(e.get('Model_Fit_Attempt') and not e.get('Model_Fit_Success') and not e.get('Failure_Reason'))
            item['Calibrator_Attempts']+=bool(e.get('Calibrator_Fit_Attempt'))
            item['Calibrator_Completed']+=bool(e.get('Calibrator_Fit_Completed'))
        files={}
        files['Fit_Event_Evidence']=self.save(self.out/'Synthetic_Fit_Event_Evidence.json',{'Scope':'Artificial IDs/outcomes only','Events':events})
        files['Compatibility_Report']=self.put(self.out/'Supplementary_Nonlinear_S4_Compatibility_Report_v1.csv',
            csv_bytes(rows,['Check_ID','Family','Configuration','Requirement','Status','Evidence_Path','Evidence_SHA256','Failure_Reason']))
        files['Fit_Isolation_Audit']=self.put(self.out/'Supplementary_Nonlinear_S4_Fit_Isolation_Audit_v1.csv',
            csv_bytes(audit,['Event_ID','Family','Configuration','Fitting_Role','Parent_Layer_Identity','Stage','Training_N','Training_IDs_SHA256','Parent_IDs_SHA256','Forbidden_Overlap_N']))
        files['Warnings_And_Failures']=self.put(self.out/'Supplementary_Nonlinear_S4_Warnings_and_Failures_v1.csv',
            csv_bytes(warning_rows,['Check_ID','Event_ID','Family','Category','Message','Status']))
        files['Actual_Fit_Counts']=self.put(self.out/'S4_Synthetic_Fit_Counts.csv',csv_bytes(list(fit_counts.values()),['Family','Fitting_Role','Native_Attempts','Native_Completed','Native_Completion_Unrecorded','Calibrator_Attempts','Calibrator_Completed']))
        env=self.environment_record if hasattr(self,'environment_record') else {'Actual_Environment':self.snapshot_environment('FINAL_BLOCKED'),
              'Compatibility_Environment_Verified':False,'Reason':'Required environment cell did not pass'}
        files['Environment_Record']=self.save(self.out/'Supplementary_Nonlinear_S4_Environment_Record_v1.json',env)
        state={'Run_ID':self.id,'S4_Complete':ok,'Issued_UTC':datetime.now(timezone.utc).isoformat(),
               'Compatibility_Scope':'SYNTHETIC_PREPROCESSING_AND_INTERFACE_TESTS_ONLY',
               'Mandatory_Checks':rows,'Actual_Versions':env.get('Packages',env.get('Actual_Environment',{}).get('Packages',{})),
               'Synthetic_Fit_Counts':list(fit_counts.values()),'Failures':[r for r in rows if r['Status']!='PASS'],
               'Implementation_Freeze':'PENDING','Substantive_Training':'NOT_RUN','Pretraining_Release':False,
               'S5_Started':False,'Actual_Nonlinear_Stopping_Memberships_Generated':False,'Candidate_Catalogs_Generated':False,
               'S3_Binding_Receipt':self.cfg['S3_Binding_Receipt'],'Code_Identities':self.code_ids,'Reports':files,
               'Remaining_Dependencies':['S5 exact candidate catalogs and real stopping memberships; review observed environment differences, implementation-ready consistency and separate freeze','S6 observed pretraining gate before any substantive prototype'],
               'Historical_Step5_Records_Modified':False,'Original_74_Unavailable_Intervals':'Preserved without recalculation',
               'Synthetic_Settings_Are_Not_Scientific_Candidates':True}
        files['Implementation_Binding']=self.save(self.impl/'Supplementary_Nonlinear_S4_Implementation_Binding_v1.json',{
            'Status':'SYNTHETIC_COMPATIBILITY_VERIFIED_PENDING_FREEZE' if ok else 'UNRELEASED_COMPATIBILITY_UNSUCCESSFUL',
            'Run_ID':self.id,'Modules':{name:{'Path':str(p),'SHA256':self.code_ids[name]} for name,p in self.paths.items()},
            'Policy':getattr(self,'policy_pin',None),'Rank_Dependency':getattr(self,'rank_pin',None),
            'Entry_Classes':['SourcePrepared','NonlinearProcedure','AuditedSigmoidCV'],
            'API':'Explicit registered fitting contexts and caller-supplied stopping memberships; raw_final_estimator accesses saved final base without duplicate fitting',
            'Source_Evidence':getattr(self,'source_pin',None),'Reports':dict(files),'Training_Release':False,'Implementation_Freeze':'PENDING'})
        # Versioned progress successor; do not invent an S1 completion receipt.
        progress=[{'Phase':'S1','Status':'WORKSPACE_PRESENT','Evidence':'Existing required folders; original S1 completion not re-adjudicated'},
                  {'Phase':'S2','Status':'COMPLETE_SCIENTIFIC_CHOICES' if self.authority_ok else 'NOT_VERIFIED_BY_THIS_RUN','Evidence':json.dumps(self.bound.get('S2_FINALIZATION',self.bound.get('S2_REVIEWED_V3',{})))},
                  {'Phase':'S3','Status':'COMPLETE_VERIFIED' if self.authority_ok else 'NOT_VERIFIED_BY_THIS_RUN','Evidence':json.dumps(self.cfg['S3_Binding_Receipt'])},
                  {'Phase':'S4','Status':'COMPLETE_SYNTHETIC_COMPATIBILITY' if ok else 'INCOMPLETE','Evidence':json.dumps(files['Compatibility_Report'])}]
        progress.extend({'Phase':'S'+str(i),'Status':'NOT_STARTED','Evidence':'No automatic execution'} for i in range(5,13))
        files['Progress_Successor']=self.put(self.out/'Supplementary_Nonlinear_Phase_Progress_Register_v1_S4.csv',
                                            csv_bytes(progress,['Phase','Status','Evidence']))
        state['Reports']=dict(files)
        files['Completion_Receipt']=self.save(self.out/'Supplementary_Nonlinear_S4_Completion_Receipt_v1.json',state)
        # Finalize every report before payload inventory. This scan is confined
        # to this exact new S4 run; no historical Drive folder search occurs.
        allfiles=[p for root in [self.impl,self.out] for p in root.rglob('*') if p.is_file()
                  and '__pycache__' not in p.parts and p.suffix not in ['.tmp','.zip']]
        need(not any(p.name in ['S4_Payload_SHA256.json','Supplementary_Nonlinear_S4_Artifact_Inventory_v1.csv','S4_External_Delivery_Receipt.json'] for p in allfiles),'Finalization already attempted; preserve it and use a successor rather than overwriting')
        member=lambda p: ('implementation/' if p.is_relative_to(self.impl) else 'verification/')+p.relative_to(self.impl if p.is_relative_to(self.impl) else self.out).as_posix()
        # Intermediate synthetic recovery checkpoints remain on Drive and in
        # the complete inventory; compact review includes standalone reload
        # models and sufficient fixture/code evidence, not every checkpoint.
        entries=[{'Member_Path':member(p),'Exact_Path':str(p),'SHA256':filehash(p),'Bytes':p.stat().st_size,
                  'Review_Inclusion':'REFERENCE_ONLY_SYNTHETIC_RECOVERY_CHECKPOINT' if 'synthetic_checkpoints' in p.parts else 'INCLUDED',
                  'Actual_Employee_Data':False} for p in allfiles]
        invpath=self.out/'Supplementary_Nonlinear_S4_Artifact_Inventory_v1.csv'
        inv=self.put(invpath,csv_bytes(entries,['Member_Path','Exact_Path','SHA256','Bytes','Review_Inclusion','Actual_Employee_Data']))
        payload=[p for p in allfiles if 'synthetic_checkpoints' not in p.parts]+[invpath]
        hashespath=self.out/'S4_Payload_SHA256.json'
        hashes=self.save(hashespath,{'Scope':'Explicit compact payload and inventory; excludes this list, ZIP and external delivery receipt',
            'Entries':[{'Member_Path':member(p),'SHA256':filehash(p),'Bytes':p.stat().st_size} for p in payload]})
        include=payload+[hashespath];buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
            for p in include:z.writestr(member(p),p.read_bytes())
        archive=self.put(self.out/'archives'/(self.id+'_Review.zip'),buffer.getvalue())
        with zipfile.ZipFile(archive['Path']) as z:
            names=z.namelist();need(z.testzip() is None and len(names)==len(set(names))==len(include),'S4 ZIP CRC/member failure')
            need(all(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts for n in names),'Unsafe archive paths')
            need(set(names)=={member(p) for p in include},'S4 archive role/member coverage mismatch')
            for p in include:need(hb(z.read(member(p)))==filehash(p),'S4 archive SHA256 mismatch '+member(p))
            for r in json.loads(z.read(member(hashespath)))['Entries']:
                b=z.read(r['Member_Path']);need(hb(b)==r['SHA256'] and len(b)==r['Bytes'],'S4 payload list mismatch')
        for p,r in zip(allfiles,entries):need(filehash(p)==r['SHA256'],'Payload changed after inventory '+str(p))
        delivery={'Run_ID':self.id,'S4_Complete':ok,'Code_Identities':self.code_ids,
                  'Completion_Receipt':files['Completion_Receipt'],'Implementation_Binding':files['Implementation_Binding'],
                  'Reports':files,'Inventory':inv,'Payload_Hash_List':hashes,'Review_ZIP':archive,
                  'Archive_Verification':'PASS','Archive_Hash_External_To_Payload':True,
                  'Implementation_Freeze':'PENDING','Substantive_Training':'NOT_RUN'}
        self.save(self.out/'S4_External_Delivery_Receipt.json',delivery)
        self.completed=True;self.completed_receipt=delivery
        self.display_receipt(delivery)
        return archive
    def display_receipt(self,delivery):
        from IPython.display import display,HTML
        from html import escape
        state=json.loads(Path(delivery['Completion_Receipt']['Path']).read_bytes())
        def show(title,rows,columns):
            head='<h3>'+escape(title)+'</h3><table style="border-collapse:collapse"><tr>'+''.join('<th style="padding:5px">'+escape(c)+'</th>' for c in columns)+'</tr>'
            body=''.join('<tr>'+''.join('<td style="padding:5px;border:1px solid #ddd">'+escape(str(r.get(c,'')))+'</td>' for c in columns)+'</tr>' for r in rows)
            display(HTML(head+body+'</table>'))
        show('Mandatory observed S4 checks',state['Mandatory_Checks'],['Check_ID','Status','Family','Configuration','Failure_Reason'])
        show('Actual S4 package versions',[{'Package':n,'Version':v} for n,v in state['Actual_Versions'].items()],['Package','Version'])
        show('Synthetic fits only â€” actual instrumented counts',state['Synthetic_Fit_Counts'],['Family','Fitting_Role','Native_Attempts','Native_Completed','Native_Completion_Unrecorded','Calibrator_Attempts','Calibrator_Completed'])
        show('Failures / blocked work',state['Failures'],['Check_ID','Status','Failure_Reason'])
        print('S4 COMPLETE:',state['S4_Complete'])
        print('Implementation freeze: PENDING | Substantive training: NOT RUN | S5/S6: NOT STARTED')
        reload_rows=[]
        for check in state['Mandatory_Checks']:
            if check['Check_ID'].endswith('_PERSISTENCE') and check.get('Evidence_Path'):
                need(filehash(check['Evidence_Path'])==check['Evidence_SHA256'],'Reload evidence changed')
                evidence=json.loads(Path(check['Evidence_Path']).read_bytes())
                observed=evidence.get('Observed',{})
                for stream,item in observed.get('Save_Reload',{}).items():
                    reload_rows.append({'Family':check['Family'],'Configuration':check['Configuration'],'Stream':stream,
                        'Maximum_Margin_Difference':item['Maximum_Margin_Difference'],
                        'Maximum_Probability_Difference':item['Maximum_Probability_Difference'],
                        'Tolerance':observed.get('Tolerance',evidence.get('Tolerance',{})),
                        'Prediction_Iteration_Count':item['Prediction_Iteration_Count']})
        show('Observed synthetic save/reload comparisons',reload_rows,
             ['Family','Configuration','Stream','Maximum_Margin_Difference','Maximum_Probability_Difference','Tolerance','Prediction_Iteration_Count'])
        warning_pin=delivery['Reports']['Warnings_And_Failures']
        need(filehash(warning_pin['Path'])==warning_pin['SHA256'],'Warning register changed')
        observed_warnings=csv_rows(Path(warning_pin['Path']).read_bytes())
        print('Observed warning/failure records:',len(observed_warnings),'; complete register:',warning_pin['Path'])
        show('Warning/failure preview (first 10; complete register linked below)',observed_warnings[:10],
             ['Check_ID','Family','Category','Message'])
        binding=json.loads(Path(delivery['Implementation_Binding']['Path']).read_bytes())
        for module,pin in binding['Modules'].items():print('Implementation module:',module,'\n'+pin['Path'],'\nSHA256:',pin['SHA256'])

        print('Remaining dependencies:',state['Remaining_Dependencies'])
        for name,pin in [('Implementation binding',delivery['Implementation_Binding']),*delivery['Reports'].items(),
                         ('Artifact inventory',delivery['Inventory']),('Payload hash list',delivery['Payload_Hash_List']),('Review ZIP',delivery['Review_ZIP'])]:
            print('\n'+name+':\n'+pin['Path']+'\nSHA256: '+pin['SHA256'])
        receipt=self.out/'S4_External_Delivery_Receipt.json'
        print('\nExternal receipt:\n'+str(receipt)+'\nSHA256: '+filehash(receipt))
        print('Stop after S4. Save the supplementary notebook with outputs. No prototype or later phase is launched.')

# Restart guard v2: PID equality alone is not interpreter identity.
def _s4_process_identity():
    if sys.platform.startswith('linux'):
        fields=Path('/proc/self/stat').read_text().rsplit(') ',1)[1].split()
        hz=int(os.sysconf('SC_CLK_TCK'))
        boot=[line for line in Path('/proc/stat').read_text().splitlines() if line.startswith('btime ')]
        need(len(boot)==1 and hz>0,'Cannot establish Linux interpreter birth time')
        start=int(boot[0].split()[1])+int(fields[19])/hz
        evidence='Linux /proc/self/stat field 22 + /proc/stat btime'
    elif sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GetCurrentProcess.restype=wintypes.HANDLE
        kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
        kernel.GetProcessTimes.restype=wintypes.BOOL
        values=[wintypes.FILETIME() for _ in range(4)]
        need(kernel.GetProcessTimes(kernel.GetCurrentProcess(),*[ctypes.byref(v) for v in values]),
             'Cannot establish Windows interpreter birth time')
        start=((values[0].dwHighDateTime<<32)+values[0].dwLowDateTime)/1e7-11644473600
        evidence='Windows GetProcessTimes creation FILETIME (local authoring validation)'
    else:raise ValueError('Unsupported process-identity platform; no PID-only fallback')
    return {'PID':os.getpid(),'Start_Epoch_Seconds':start,
            'Start_UTC':datetime.fromtimestamp(start,timezone.utc).isoformat(),
            'Evidence':evidence,'Conservative_Clock_Margin_Seconds':1.0}

def _s4_restart_proof(record):
    pin=record['Install_Record']
    need(Path(pin['Path']).is_file() and filehash(pin['Path'])==pin['SHA256'],
         'Original package-installation evidence missing or hash differs')
    install=json.loads(Path(pin['Path']).read_bytes())
    need(install['Return_Code']==0,'Recorded package installation was not successful')
    after=datetime.fromisoformat(record['After']['UTC'])
    before=datetime.fromisoformat(record['Before']['UTC'])
    need(after.tzinfo is not None and before.tzinfo is not None and before<=after,
         'Invalid original installation timestamps')
    current=_s4_process_identity()
    need(current['Start_Epoch_Seconds']>after.timestamp()+1.0,
         'FRESH_INTERPRETER_NOT_PROVEN: current process start '+current['Start_UTC']+
         ' must be after installation '+after.isoformat()+
         '. Restart the Colab session, rerun S4-1 through S4-7, then this repair. Do not reinstall or change hashes.')
    return {'Restart_Verified_By_Process_Start':True,
            'PID_Reuse_Observed':record['PID_Before_Restart']==current['PID'],
            'Original_PID':record['PID_Before_Restart'],'Current_Interpreter':current,
            'Installation_Completed_UTC':after.isoformat(),'Verified_Install_Record':pin,
            'Package_Version_And_Import_Checks':'Still mandatory in S4.environment; not bypassed'}
