"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S6 gate: identities plus synthetic compatibility only. Imports do not train.
"""
import os,sys,json,csv,io,gzip,zipfile,hashlib,traceback,importlib.util,platform,copy,math,uuid,time,warnings
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from collections import defaultdict,Counter
import supplementary_s6_execution_utilities_v1 as U
LABEL=U.LABEL
CHECKS=['S6_AUTHORITY','S6_ENVIRONMENT','S6_INPUTS','S6_MEMBERSHIPS','S6_CATALOGS_SEEDS','S6_FROZEN_COMPATIBILITY','S6_SEED_ROUTING','S6_THRESHOLD','S6_NESTED_ISOLATION','S6_CHECKPOINT_RECOVERY','S6_OUTPUT_SCHEMAS','S6_PRESERVATION']
MAP={'S3_AUTHORITY':'S6_AUTHORITY','S3_INPUTS':'S6_INPUTS','S3_FOLDS':'S6_MEMBERSHIPS','S3_IMPLEMENTATIONS':'S6_AUTHORITY','S3_ID_COLLISIONS':'S6_AUTHORITY','S4_PREPROCESSING':'S6_FROZEN_COMPATIBILITY','S4_COMPENSATION':'S6_FROZEN_COMPATIBILITY','S4_CB_MARGIN':'S6_FROZEN_COMPATIBILITY','S4_LG_MARGIN':'S6_FROZEN_COMPATIBILITY','S4_STOPPING':'S6_FROZEN_COMPATIBILITY','S4_LG_ITERATIONS':'S6_FROZEN_COMPATIBILITY','S4_RAW_STREAMS':'S6_FROZEN_COMPATIBILITY','S4_PERSISTENCE':'S6_CHECKPOINT_RECOVERY','S4_WEIGHTING':'S6_FROZEN_COMPATIBILITY','S5_CATALOGS':'S6_CATALOGS_SEEDS','S5_STOP_MEMBERSHIPS':'S6_MEMBERSHIPS','S5_CONSISTENCY':'S6_AUTHORITY','S5_FREEZE':'S6_AUTHORITY','S6_ENVIRONMENT':'S6_ENVIRONMENT','S6_PRETRAINING':'ALL_MANDATORY_S6_AND_DELIVERY'}
REQUIREMENTS={
 'S6_AUTHORITY':'Exact completed S5 external receipt, issued freeze, v3 plan, S2-S4 evidence and mandatory scope',
 'S6_ENVIRONMENT':'Actual fresh-worker imported package versions, Python, CPU/thread controls and code identities',
 'S6_INPUTS':'Bound corrected inputs, targets, IDs/classes, feature order/mappings; no employee fitting',
 'S6_MEMBERSHIPS':'128 units; exact inherited and frozen stop memberships, hashes, containment, support and heldout isolation',
 'S6_CATALOGS_SEEDS':'Four exact catalogs, accepted distributions, deterministic memory regeneration, complete fit identities and registered seeds',
 'S6_FROZEN_COMPATIBILITY':'Reuse unchanged S4 checks plus actual final S5 constructors on eight family/domain/config synthetic branches',
 'S6_SEED_ROUTING':'Actual native estimator seeds across candidate/final/calibration clones; correct sharing and rejection',
 'S6_THRESHOLD':'Frozen MCC cutoff logic versus independent small-fixture answers, invalids and deterministic ties',
 'S6_NESTED_ISOLATION':'Actual nested synthetic calibration/threshold paths, stopping containment and pre-evaluation external prediction lock',
 'S6_CHECKPOINT_RECOVERY':'Atomic commit/readback, no-fit matching resume, complete identity mismatch and corruption refusal',
 'S6_OUTPUT_SCHEMAS':'Frozen schema requirements, traceable streams/populations, types/keys and negative fixtures',
 'S6_PRESERVATION':'Consumed evidence unchanged and zero substantive fits; historical records preserved'}

def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rr):
    fields=list(dict.fromkeys(k for r in rr for k in r)) or ['Analysis_Label','Status','Reason']
    s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader()
    for r in rr:w.writerow({k:(json.dumps(v,sort_keys=True,allow_nan=False) if isinstance(v,(dict,list,tuple)) else v) for k,v in r.items()})
    return s.getvalue().encode('utf-8-sig')
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

class S6:
    def __init__(self,cfg,codepins):
        self.cfg=cfg;self.codepins=codepins;self.root=Path(cfg['Root']);self.id=cfg['Run_ID'];self.out=self.root/'09_verification'/self.id;self.payload=self.out/'payload';self.payload.mkdir(parents=True,exist_ok=True)
        self.baselines={};self.verified={};self.events=[];self.seed_audit=[];self.isolation=[];self.recovery=[];self.schemas=[];self.warning_rows=[];self.fixtures=[];self.synthetic_models=[];self.compat_summary=[];self.native_counts=Counter();self.stage_current=None;self.active_event_scope={}
        self.checks={k:{'Analysis_Label':LABEL,'Requirement':REQUIREMENTS[k],'Check_ID':k,'Mandatory':True,'Status':'NOT RUN','Observed_Result':'','Failure_Reason':'','Evidence_Path':'','Evidence_SHA256':'','Code_Configuration':{'Code':codepins,'Configuration':cfg['Configuration_Pin']},'Tolerance':'Frozen policy; unchanged'} for k in CHECKS}
        self.later=[];self.artifacts={};self.limitations=['No substantive runner has been executed or certified. Future runners must save/verify their own code/configuration and bind this release before any fitting.','Synthetic compatibility and structural checks do not establish external predictive performance.','Parent-level candidate selection is retained; source threshold optimization is not unbiased validation.','Original 74 unavailable intervals and counts-only supplementary HR reporting remain unchanged.']
        self.save('S6_Checks_Initialized_NOT_RUN.json',{'Checks':list(self.checks.values())})
    def save(self,name,o):
        p=self.payload/name;result=U.atomic(p,U.jb({'Analysis_Label':LABEL,**o}));self.artifacts[name]=result;return result
    def csv(self,name,rr):
        rr=[{'Analysis_Label':LABEL,**r} for r in rr];result=U.atomic(self.payload/name,cb(rr));self.artifacts[name]=result;return result
    def read(self,pin,role):
        path=str(pin['Path']);observed=U.pin(path);U.need(observed['SHA256']==pin['SHA256'],'Hash differs '+role+': '+path)
        self.baselines[path]=pin['SHA256'];self.verified[role]=observed;return Path(path).read_bytes()
    def obj(self,pin,role):return json.loads(self.read(pin,role))
    def check(self,cid,fn,deps=()):
        self.stage_current=cid;r=self.checks[cid];missing=[x for x in deps if self.checks[x]['Status']!='PASS'];start=time.monotonic()
        try:
            U.need(not missing,'Prerequisites not PASS: '+','.join(missing))
            with warnings.catch_warnings(record=True) as seen_warnings:
                warnings.simplefilter('always');observed=fn() or {}
            for w in seen_warnings:self.warning_rows.append({'Check_ID':cid,'Stage':'CHECK','Severity':w.category.__name__,'Message':str(w.message),'Disposition':'RETAINED_OBSERVED_WARNING'})
            status='PASS';reason=''
        except Exception as e:
            observed={'Traceback':traceback.format_exc()};status='BLOCKED' if missing else 'FAIL';reason=type(e).__name__+': '+str(e)
            self.warning_rows.append({'Check_ID':cid,'Stage':'CHECK','Severity':'ERROR','Message':reason,'Disposition':'BLOCK_RELEASE'})
        ev=self.save('checks/'+cid+'.json',{'Check_ID':cid,'Status':status,'Observed':observed,'Failure_Reason':reason,'Elapsed_Seconds':time.monotonic()-start,'Code':self.codepins,'Configuration':self.cfg['Configuration_Pin']})
        r.update(Status=status,Observed_Result=observed,Failure_Reason=reason,Evidence_Path=ev['Path'],Evidence_SHA256=ev['SHA256']);print(cid,status,reason,flush=True)
    def authority(self):
        receipt=self.obj(self.cfg['S5_Receipt'],'S5_AUTHORITATIVE_EXTERNAL_RECEIPT');self.receipt=receipt
        U.need(receipt['Run_ID']==self.cfg['S5_Run_ID'] and receipt['S5_Complete'] is True and receipt['S5_Delivery_Complete'] is True and not receipt['Blockers'],'S5 delivery not complete')
        deliverycheck=self.obj(receipt['Delivery_Verification'],'S5_DELIVERY_VERIFICATION');U.need(deliverycheck['Delivery_Verification_Passed'] is True and all(r['Status']=='PASS' for r in deliverycheck['Checks']),'S5 delivery check not passed')
        progress=rows(self.read(receipt['Progress_Register_Successor'],'S5_PROGRESS_SUCCESSOR'));U.need(len([r for r in progress if r['Phase']=='S5' and r['Status']=='COMPLETE_PREPARATION_AND_DELIVERY_VERIFIED'])==1,'S5 progress completion successor differs')
        for r in receipt['Preparation_Checks']:
            ev=self.obj(r['Evidence'],'S5_DELIVERY_PREPARATION_'+r['Check_ID']);U.need(ev['Status']=='PASS' and ev['Check_ID']==r['Check_ID'],'S5 external preparation binding differs')
        arc=receipt['Review_ZIP'];expected=arc.get('SHA256',arc.get('Expected_SHA256'));U.need(expected==self.cfg['S5_Archive_SHA256'],'S5 archive expected binding differs')
        b=self.read({'Path':arc['Path'],'SHA256':expected},'S5_REVIEW_ARCHIVE')
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            names=z.namelist();U.need(len(names)==len(set(names))==55 and z.testzip() is None,'S5 archive incomplete/duplicate/CRC')
            for n in names:U.need(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts and '\\' not in n,'Unsafe archive path')
            h=json.loads(z.read('out/S5_Payload_SHA256.json'));U.need(len(h['Members'])==54,'S5 payload count differs')
            for r in h['Members']:U.need(U.sha(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==r['Bytes'],'S5 archive payload mismatch')
            self.freeze=self.obj(receipt['Issued_Freeze'],'S5_FREEZE')
            U.need(self.freeze['S5_Preparation_Complete'] and self.freeze['Implementation_Freeze']=='ISSUED' and not self.freeze['Blockers'],'Freeze not issued')
            U.need(self.freeze['S5_Complete'] is False,'Historical payload completion scope differs')
            self.spec=self.obj(self.freeze['Execution_Specification'],'S5_SPEC');self.specpin=self.freeze['Execution_Specification']
            def verify_spec_pins(value,context):
                if isinstance(value,dict):
                    if 'Path' in value and 'SHA256' in value:self.read(value,context)
                    else:
                        for k,v in value.items():verify_spec_pins(v,context+'.'+k)
                elif isinstance(value,list):
                    for i,v in enumerate(value):verify_spec_pins(v,context+'.'+str(i))
            verify_spec_pins(self.spec,'FROZEN_SPEC_BINDING')
            self.sources=self.freeze['Consumed_Evidence']
            for num,(k,v) in enumerate(self.sources.items(),1):
                self.read(v,k)
                if num%25==0:print('Verified frozen evidence bindings:',num,flush=True)
            self.prep_checks={}
            verification=rows(z.read('out/Supplementary_Nonlinear_S5_Verification_Report_v1.csv'))
            for r in verification:
                U.need(r['Status']=='PASS','S5 check not PASS '+r['Check_ID']);m='out/checks/'+r['Check_ID']+'.json';ev=json.loads(z.read(m));U.need(ev['Status']=='PASS','Check content not PASS');self.prep_checks[r['Check_ID']]=ev
            U.need(len(self.prep_checks)==10,'Expected ten S5 checks')
        # Read-only dependency snapshots for review; no employee-level files are copied.
        snapshot_pins={**{'s5_'+n:p for n,p in self.spec['S5_Execution_Code'].items()},
                       's4_preprocessing.py':self.spec['Tested_S4_Implementation']['Modules']['supplementary_nonlinear_preprocessing_v1.py'],
                       'registered_source_rank.py':self.spec['Tested_S4_Implementation']['Rank_Dependency'],
                       'Frozen_S5_Execution_Specification.json':self.specpin,
                       'Frozen_S4_Policy.json':self.spec['Tested_S4_Implementation']['Policy'],
                       'Frozen_Verification_Plan.csv':self.spec['Register_Successors']['Supplementary_Nonlinear_Verification_Plan_v1.csv']}
        for name,p in snapshot_pins.items():
            raw=self.read(p,'REVIEW_DEPENDENCY_'+name);self.artifacts['dependencies/'+name]=U.atomic(self.payload/'dependencies'/name,raw)
        self.policy=self.obj(self.spec['Tested_S4_Implementation']['Policy'],'S4_POLICY')
        self.s4binding=self.spec['Tested_S4_Implementation']
        for n,p in self.spec['S5_Execution_Code'].items():self.read(p,'S5_CODE_'+n)
        for n,p in self.s4binding['Modules'].items():self.read(p,'S4_CODE_'+n)
        self.read(self.s4binding['Rank_Dependency'],'SOURCE_RANK')
        self.s4completion=self.obj(self.cfg['S4_Receipt'],'S4_COMPLETION');U.need(self.s4completion['S4_Complete'] is True,'S4 incomplete')
        for r in self.s4completion['Mandatory_Checks']:
            ev=self.obj({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},'S4_CHECK_'+r['Check_ID']);U.need(r['Status']=='PASS' and ev['Status']=='PASS','S4 check not PASS')
        U.need(len(self.s4completion['Mandatory_Checks'])==58,'S4 check count differs')
        self.vplan=rows(self.read(self.spec['Register_Successors']['Supplementary_Nonlinear_Verification_Plan_v1.csv'],'FROZEN_VERIFICATION_PLAN'))
        cross=[]
        for row in self.vplan:
            phase=int(row['Phase'][1:]);oldid=row['Check_ID']
            if phase<=6 and row['Required']=='MANDATORY':
                U.need(oldid in MAP,'Unmapped frozen pretraining requirement: '+oldid);cid=MAP[oldid]
                cross.append({'Frozen_Check_ID':oldid,'Frozen_Requirement':row['Requirement'],'Frozen_Expected_Evidence':row['Expected_Evidence'],'S6_Check_ID':cid,'Executable_Test':('S6.'+cid.removeprefix('S6_').lower()),'Completion_Rule':'Observed PASS; no stricter frozen rule waived','Status_At_Definition':'NOT RUN'})
            else:self.later.append({'Check_ID':oldid,'Phase':row['Phase'],'Requirement':row['Requirement'],'Status':'NOT RUN','Reason':'Later/conditional scientific execution outside S6'})
        for cid in CHECKS:cross.append({'Frozen_Check_ID':'S6_PRETRAINING','Frozen_Requirement':REQUIREMENTS[cid],'S6_Check_ID':cid,'Executable_Test':cid,'Required_Evidence':'Hash-linked observed check JSON plus underlying audit','Completion_Rule':'Actual PASS; all mandatory checks and archive readback required','Status_At_Definition':'NOT RUN'})
        if self.cfg.get('Predeclared_Requirement_Crosswalk'):
            declared=self.read(self.cfg['Predeclared_Requirement_Crosswalk'],'PREDECLARED_REQUIREMENT_CROSSWALK')
            U.need(rows(declared)==rows(cb([{'Analysis_Label':LABEL,**r} for r in cross])),'Predeclared frozen requirement crosswalk differs')
            self.artifacts['Supplementary_Nonlinear_S6_Requirement_Crosswalk_v1.csv']=self.cfg['Predeclared_Requirement_Crosswalk']
            self.read(self.cfg['Predeclared_Later_Checks'],'PREDECLARED_LATER_CHECKS')
            self.artifacts['S6_Later_Checks_NOT_RUN.csv']=self.cfg['Predeclared_Later_Checks']
        else:
            self.csv('Supplementary_Nonlinear_S6_Requirement_Crosswalk_v1.csv',cross);self.csv('S6_Later_Checks_NOT_RUN.csv',self.later)
        self.bindingrows=rows(self.read(self.sources['S3_REPORT_Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv'],'S3_BINDING_TABLE'))
        self.rolepins={}
        for r in self.bindingrows:
            if r['Logical_Role'] not in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','TARGET_REGISTER','FEATURE_REGISTER','REGISTERED_MEMBERSHIPS','REGISTERED_FIT_INDEX']:continue
            U.need(r['Observed_SHA256']==r['Recorded_Expected_SHA256'],'Observed-only role is not approval')
            p={'Path':r['Resolved_Current_Path'],'SHA256':r['Observed_SHA256']};old=self.rolepins.get(r['Logical_Role']);U.need(old is None or old==p,'Ambiguous bound role');self.rolepins[r['Logical_Role']]=p
        return {'S5_Complete_Current_Receipt':True,'Historical_Payload_Delivery_Pending_Preserved':True,'S4_Observed_Checks_Reused':58,'Required_Pretraining_Crosswalk_Rows':len(cross),'Later_Checks':'NOT RUN'}
    def environment(self):
        import importlib,threadpoolctl
        expected=self.obj(self.spec['S5_Environment'],'FROZEN_ENVIRONMENT');versions={};locations={}
        aliases={'scikit-learn':'sklearn'}
        for package,version in expected['Imported_Versions'].items():
            m=importlib.import_module(aliases.get(package,package));observed=getattr(m,'__version__',None);versions[package]=observed;locations[package]=m.__file__
            U.need(observed==version,'Actual imported version mismatch '+package+' expected='+version+' observed='+str(observed))
        U.need(sys.version.split()[0]==expected['Python'].split()[0],'Python version differs from frozen S5 environment; explicit reconciliation required')
        U.need(os.getpid()!=self.cfg['Launcher_PID'],'Tests must execute in fresh worker')
        self.pool_limit=threadpoolctl.threadpool_limits(1);pools=threadpoolctl.threadpool_info();U.need(all(x['num_threads']==1 for x in pools),'CPU threadpool limit not applied')
        for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:U.need(os.environ.get(k)=='1','Missing thread control '+k)
        for k,p in self.codepins.items():self.read(p,'S6_EXECUTED_'+k)
        self.env={'Python':sys.version,'Executable':sys.executable,'Platform':platform.platform(),'CPU':platform.processor(),'CPU_Count':os.cpu_count(),'PID':os.getpid(),'Launcher_PID':self.cfg['Launcher_PID'],'Imported_Versions':versions,'Imported_Locations':locations,'Threadpools':pools,'Thread_Environment':{k:os.environ[k] for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']},'Fresh_Process':True,'Installation_Performed_By_Worker':False}
        if self.cfg.get('Environment_Setup'):self.env['Restoration_History']=self.obj(self.cfg['Environment_Setup'],'ENVIRONMENT_SETUP_HISTORY')
        if self.cfg.get('Launch_Request'):
            request=self.obj(self.cfg['Launch_Request'],'ACTUAL_WORKER_REQUEST');self.save('S6_Actual_Worker_Execution.json',{'PID':os.getpid(),'Parent_PID':os.getppid(),'Request_Pin':self.cfg['Launch_Request'],'Request':request,'Code':self.codepins})
            U.need(os.getppid()==int(request['Configuration']['Launcher_PID']),'Actual worker parent process differs')
        self.envpin=self.save('Supplementary_Nonlinear_S6_Environment_Record_v1.json',self.env)
        self.R=load(self.spec['S5_Execution_Code']['supplementary_s5_rules_v1.py']['Path'],'s6_frozen_s5_rules')
        self.routing=load(self.spec['S5_Execution_Code']['supplementary_s5_seed_routing_v1.py']['Path'],'s6_frozen_seed_routing')
        pp=self.s4binding['Modules']['supplementary_nonlinear_preprocessing_v1.py'];rank=self.s4binding['Rank_Dependency']
        self.S4=self.routing.configure_tested_s4(pp['Path'],pp['SHA256'],rank['Path'],rank['SHA256'])
        S4=self.S4
        def sink(e):
            U.need(e.get('Synthetic') is True and all(i.startswith('SYN_') for i in e.get('Training_IDs',[])),'SUBSTANTIVE_FIT_FORBIDDEN_IN_S6')
            self.events.append(copy.deepcopy(e))
        S4.EVENT_SINK=sink
        original=S4.train_tree
        def guarded(family,params,Z,y,cat_indices,phase,seed,weighting,validation=None):
            U.need(all(str(i).startswith('SYN_') for i in Z.index),'S6 native fit requires synthetic IDs')
            if validation is not None:U.need(all(str(i).startswith('SYN_') for i in validation[0].index),'S6 validation must be synthetic')
            context=self.active_event_scope;key=S4.digest(sorted(S4.FIT_CONTEXT.get()['Allowed_Parents'][frozenset(Z.attrs.get('Permitted_Parent_IDs',Z.index))]))
            if context:
                U.need(context['Routes'].get(key)==int(seed),'Actual native estimator seed differs from registered route')
                self.seed_audit.append({'Fixture':context['Fixture'],'Family':family,'Stage':phase,'Parent_Set_SHA256_S4':key,'Expected_Seed':context['Routes'][key],'Observed_Seed':int(seed),'Status':'PASS'})
            self.native_counts[family+'_ATTEMPTS']+=1
            result=original(family,params,Z,y,cat_indices,phase,seed,weighting,validation)
            model=result[0];native=model.get_params().get('random_seed' if family=='CB' else 'random_state');U.need(int(native)==int(seed),'Seed did not reach native estimator')
            self.native_counts[family+'_COMPLETED']+=1
            return result
        S4.train_tree=guarded
        return self.env
    def inputs(self):
        self.targetrows=rows(self.read(self.rolepins['TARGET_REGISTER'],'TARGET_REGISTER'));self.labels={};self.frames={};summary=[]
        features=rows(self.read(self.rolepins['FEATURE_REGISTER'],'FEATURE_REGISTER'))
        canonical=[r['Canonical input'] for r in sorted(features,key=lambda r:int(r['Order']))]
        U.need(canonical==self.policy['EXPANDED']['Columns'] and canonical[:4]==self.policy['STRICT']['Columns'],'Canonical feature order conflicts with frozen policy')
        U.need(not set(canonical)&{'Row_ID','Attrition','Attrition_Primary','Attrition_A','Attrition_B','Compensation_Source_Rank'},'Forbidden predictor/helper in input feature list')
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            rr=rows(self.read(self.rolepins[role],role));ids=[r['Row_ID'] for r in rr];U.need(len(ids)==len(set(ids)) and all(i and i==i.strip() for i in ids),'Invalid/duplicate Row_ID '+role)
            conf=role.split('_',1)[1];U.need(set(self.policy[conf]['Columns'])<=set(rr[0]),'Feature coverage differs '+role);self.frames[role]={r['Row_ID']:r for r in rr}
            summary.append({'Role':role,'N':len(ids),'Configuration':conf,'Features':self.policy[conf]['Columns'],'Predictor_Exclusions':'Explicit approved column list only'})
        for co in ['IBM','HR_Primary']:
            t=next(r for r in self.targetrows if r['Cohort']==co);domain='IBM' if co=='IBM' else 'HR';f=self.frames[domain+'_EXPANDED'];lab={i:int(float(r[t['Target']])) for i,r in f.items() if r[t['Target']]!=''}
            U.need(set(lab.values())=={0,1} and len(lab)==int(t['Eligible_N']) and sum(lab.values())==int(t['Positive_N']),'Target/class identity differs '+co)
            U.need(self.R.digest(sorted(lab))==t['Eligible_ID_Set_SHA256'] and self.R.digest(sorted(lab.items()))==t['Target_ID_Label_SHA256'],'ID/label hash differs '+co)
            strict=self.frames[domain+'_STRICT'];U.need(set(strict)==set(f),'Strict/Expanded ID set differs')
            for i in lab:
                for col in self.policy['STRICT']['Columns']:
                    a,b=strict[i][col],f[i][col]
                    if col in self.policy['STRICT']['Numeric_Columns']:
                        U.need((a==b=='') or float(a)==float(b),'Eligible common ingredient differs '+domain+' '+col)
                    else:U.need(a==b,'Common categorical ingredient differs')
            for i in lab:
                for col in self.policy['EXPANDED']['Numeric_Columns']:
                    value=f[i][col]
                    if value=='':U.need(col!='Compensation_Raw_Monthly','Missing eligible compensation');continue
                    U.need(math.isfinite(float(value)),'Invalid eligible numeric '+col)
                    if col=='Compensation_Raw_Monthly':U.need(float(value)>0,'Invalid eligible monthly compensation')
                marital=f[i]['Marital_Status'];U.need(marital=='' or marital in dict(self.policy['Marital_Mappings'][domain]),'Unregistered source marital mapping')
            self.labels[co]=lab;summary.append({'Role':'TARGET_'+co,'N':len(lab),'Positive_N':sum(lab.values()),'Negative_N':len(lab)-sum(lab.values()),'Class_1':'Attrition positive'})
        self.csv('S6_Input_Identity_Summary.csv',summary)
        self.units=rows(self.read(self.spec['Register_Successors']['Supplementary_Nonlinear_Experiment_Register_v1.csv'],'EXPERIMENT_REGISTER'));self.units=[r for r in self.units if r['Activation_Rule']=='ALWAYS'];U.need(len(self.units)==128 and len({r['Unit_ID'] for r in self.units})==128,'Base unit coverage differs')
        # No source outcomes or employee IDs are copied into the compact review payload.
        return {'Inputs':summary,'Base_Units':128,'Source_Inputs_Fitted':False}
    def memberships(self):
        fitindex=rows(self.read(self.rolepins['REGISTERED_FIT_INDEX'],'FIT_INDEX_CSV'));U.need(all({'Fit_ID','Membership_Group','Cohort','Source_Train_Order_SHA256','Source_Held_Out_Order_SHA256'}<=set(r) for r in fitindex),'Fit-index CSV schema')
        U.need(len(fitindex)==len({r['Fit_ID'] for r in fitindex}),'Duplicate Fit_ID');fi={r['Fit_ID']:r for r in fitindex}
        raw=self.read(self.spec['Inherited_Memberships'],'INHERITED_MEMBERSHIPS');groups=defaultdict(list)
        for line in gzip.decompress(raw).splitlines():
            r=json.loads(line);groups[r['Membership_Group']].append(r)
        self.stops=[json.loads(line) for line in gzip.decompress(self.read(self.spec['New_Stopping_Memberships'],'FROZEN_STOPPING_MEMBERSHIPS')).splitlines()];self.stopby={r['Stopping_ID']:r for r in self.stops};U.need(len(self.stopby)==len(self.stops)==640,'Frozen stopping membership identity')
        self.routes=self.obj(self.spec['Per_Parent_Calibration_Seed_Routes'],'SEED_ROUTES')['Routes'];self.scopes={};self.layers={};unitsummary=[];used=set()
        for u in self.units:
            uid=u['Unit_ID'];s=int(u['Nested_Scope_s']);co='IBM' if u['Source_Domain']=='IBM' else 'HR_Primary';fit=u['LR_Primary_Parent_ID'] if s==100 else u['LR_Primary_Parent_ID']+'_r'+u['Repetition']+'_f'+u['Outer_Fold'];f=fi[fit]
            scope=self.R.validate_scope(groups[f['Membership_Group']],co,self.labels[co]);root,held,layers=scope
            U.need(self.R.digest(root)==f['Source_Train_Order_SHA256'] and self.R.digest(held)==f['Source_Held_Out_Order_SHA256'],'Fit index ordered hash mismatch')
            for r in groups[f['Membership_Group']]:
                layer=r['Layer'];expected=(51000+s if layer=='INNER' else 54000+s if layer=='THRESHOLD' else 57000+s if layer=='FINAL_CALIBRATION' else 56000+10*s+int(layer.rsplit('_',1)[1]));U.need(int(r['Seed'])==expected,'Inherited registered seed differs')
            self.scopes[uid]=scope;fl=self.R.fitted_layers(u,scope);self.layers[uid]=fl
            U.need(set(self.routes[uid])=={'FINAL','THRESHOLD'},'Missing calibration context routes')
            for context,rr in [('FINAL',self.routes[uid]['FINAL'])]+[(str(k),self.routes[uid]['THRESHOLD'][str(k)]) for k in range(4)]:
                stagefinal=31 if context=='FINAL' else 21;stagecal=30 if context=='FINAL' else 20;kval=9 if context=='FINAL' else int(context)
                expectedlayers=[x for x in fl if x['Stage'] in [stagefinal,stagecal] and x['k']==kval]
                U.need(len(rr)==4,'Incomplete four route parents')
                for x in expectedlayers:
                    key=self.R.s4digest(sorted(x['Train_IDs']));match=[r for r in rr if r['Parent_Set_SHA256_S4']==key];U.need(len(match)==1,'Missing/ambiguous actual parent route');route=match[0];stop=self.stopby[route['Stopping_ID']];used.add(stop['Stopping_ID'])
                    tr,va=stop['Pilot_Training_IDs'],stop['Stopping_Validation_IDs'];parent=x['Train_IDs'];forbid=set(x['Outer_Heldout_IDs'])|set(x['Calibration_Heldout_IDs'])|set(x['Threshold_Heldout_IDs'])
                    U.need(stop['Parent_Set_SHA256_S4']==key and stop['Parent_IDs']==parent,'Frozen stop parent/order differs');U.need(set(tr).isdisjoint(va) and set(tr)|set(va)==set(parent) and not (set(tr)|set(va))&forbid,'Stopping containment/isolation failed')
                    entropy=self.R.stop_entropy(u['Source_Domain'],u['Source_Target'],s,x['Stage'],x['i'],x['k'],x['j'])
                    # Validate saved identities without regenerating the frozen membership.
                    U.need(stop['Entropy']==entropy,'Frozen stop entropy differs')
                    for label in [0,1]:
                        n=sum(self.labels[co][i]==label for i in parent);U.need(sum(self.labels[co][i]==label for i in va)==max(2,math.ceil(.2*n)) and sum(self.labels[co][i]==label for i in tr)>=2,'Stopping support failed')
                    for field,ids in [('Parent_Order_SHA256_D0',parent),('Pilot_Training_Order_SHA256_D0',tr),('Stopping_Order_SHA256_D0',va)]:U.need(stop[field]==self.R.digest(ids),'Frozen stopping ordered hash differs '+field)
                    seed=self.R.model_seed(self.R.model_entropy(u['Family_Code'],u['Source_Domain'],u['Source_Target'],s,x['Stage'],x['i'],x['k'],x['j']),__import__('numpy'));U.need(int(route['Seed'])==seed,'Actual parent route seed differs')
            unitsummary.append({'Unit_ID':uid,'Inherited_Splits':23,'Postselection_Layers':20,'Threshold_Heldout_Overlap':0,'Status':'PASS'})
        for proc in {u['Procedure_ID'] for u in self.units}:
            pu=[u for u in self.units if u['Procedure_ID']==proc];co='IBM' if pu[0]['Source_Domain']=='IBM' else 'HR_Primary'
            for rep in [1,2,3]:
                hold=[i for u in pu if u['Fit_Scope']=='OUTER_SOURCE_REFIT' and int(u['Repetition'])==rep for i in self.scopes[u['Unit_ID']][1]]
                U.need(Counter(hold)==Counter(self.labels[co].keys()),'Outer employee coverage differs by repetition')
        U.need(len(used)==640,'Unused/missing frozen stop memberships');self.csv('S6_Membership_Coverage_Audit.csv',unitsummary)
        return {'Units':len(self.units),'Inherited_Outer_Units':120,'Full_Source_Units':8,'Stopping_Roles':2560,'Unique_Stopping_Plans':len(used),'Regenerated_Frozen_Memberships':0,'Threshold_Path_Overlap':0,'Fit_Index_Format':'CSV'}
    def catalogs_seeds(self):
        import numpy as np
        hyper=rows(self.read(self.spec['Register_Successors']['Supplementary_Nonlinear_Hyperparameter_Register_v1.csv'],'HYPERPARAMETER_REGISTER'));self.catalogs={};counts={}
        for key,p in self.spec['Catalogs'].items():
            rr=rows(self.read(p,'CATALOG_'+key));family,domain=key.split('_');self.R.validate_catalog(rr,hyper,family,domain);regen,_,meta=self.R.draw_catalog(hyper,family,domain,np)
            for r in rr:
                for k in ['Base_Candidate_Ordinal','Catalog_Seed','Draw_Attempt']:r[k]=int(r[k])
            U.need([{k:v for k,v in r.items() if k!='Analysis_Label'} for r in rr]==regen,'In-memory catalog regeneration differs '+key);U.need(meta['Fixed_Native_Parameters']==self.policy['Fixed_Parameters'][family],'Fixed catalog parameters differ')
            self.catalogs[key]=rr;counts[key]=len(rr)
        seeds=rows(self.read(self.spec['Planned_Seed_Assignments'],'SEED_MANIFEST'));U.need(len(seeds)==23552 and len({r['Planned_Fit_Identity_SHA256'] for r in seeds})==len(seeds),'Complete fit identity coverage differs')
        units={u['Unit_ID']:u for u in self.units};seen=set();byentropy=defaultdict(set);membership_hash_cache={}
        for r in seeds:
            uid=r['Unit_ID'];u=units[uid];entropy=self.R.model_entropy(r['Family'],r['Source_Domain'],r['Source_Target'],int(r['Scope_s']),int(r['Stage']),int(r['i']),int(r['k']),int(r['j']),int(r['Base_Candidate_Ordinal']))
            U.need(json.loads(r['Entropy'])==entropy and int(r['Model_Seed'])==self.R.model_seed(entropy,np),'Seed entropy/value differs');U.need(r['Execution_Status']=='NOT_RUN','Planned row incorrectly executed')
            for field in ['Procedure_ID','Direction','Source_Domain','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']:
                U.need(r[field]==u[field],'Manifest unit identity differs '+field)
            for field,expected in [('Catalog_SHA256',self.spec['Catalogs'][r['Family']+'_'+r['Source_Domain']]['SHA256']),('Core_Contract_SHA256',self.spec['Core_Method_Contract']['SHA256']),('Code_Identity_Set_SHA256',self.R.digest(self.spec['S5_Execution_Code'])),('Environment_SHA256',self.spec['S5_Environment']['SHA256']),('Input_SHA256',self.sources['S3_ROLE_'+r['Source_Domain']+'_'+r['Configuration']]['SHA256']),('Inherited_Memberships_SHA256',self.spec['Inherited_Memberships']['SHA256'])]:
                U.need(r[field]==expected,'Manifest scientific binding differs '+field)
            layerkey=(uid,int(r['Stage']),int(r['i']),int(r['k']),int(r['j']),r['Fit_Kind'])
            if layerkey not in membership_hash_cache:
                layer=next(a for a in self.layers[uid] if (a['Stage'],a['i'],a['k'],a['j'])==tuple(layerkey[1:5]))
                stop=None if layer['Stage']==10 else self.stopby[r['Stopping_ID']]
                tr=stop['Pilot_Training_IDs'] if r['Fit_Kind']=='STOPPING_PILOT_MODEL' else layer['Train_IDs']
                va=layer['Validation_IDs'] if layer['Stage']==10 else stop['Stopping_Validation_IDs'] if r['Fit_Kind']=='STOPPING_PILOT_MODEL' else []
                membership_hash_cache[layerkey]=(len(tr),self.R.digest(tr),self.R.digest(va),self.R.s4digest(sorted(layer['Train_IDs'])))
            n,trhash,vahash,parenthash=membership_hash_cache[layerkey]
            U.need((int(r['Training_N']),r['Training_Order_SHA256'],r['Validation_Order_SHA256'],r['Parent_Set_SHA256_S4'])==(n,trhash,vahash,parenthash),'Manifest fitting memberships differ')
            identity={k:v for k,v in r.items() if k not in ['Analysis_Label','Planned_Fit_Identity_SHA256','Intentional_Seed_Sharing_Group']}
            for key in ['Scope_s','Stage','i','k','j','Base_Candidate_Ordinal','Model_Seed','Training_N']:identity[key]=int(identity[key])
            U.need(self.R.digest(identity)==r['Planned_Fit_Identity_SHA256'],'Complete fitting identity digest differs')
            U.need(self.R.digest(entropy)==r['Intentional_Seed_Sharing_Group'],'Intentional seed-sharing identity differs')
            byentropy[tuple(entropy)].add(int(r['Model_Seed']));seen.add(uid)
        U.need(len(seen)==128 and all(len(v)==1 for v in byentropy.values()),'Seed sharing inconsistent')
        self.seedrows=seeds
        # Independent synthetic verification of stopping RNG; no real stop memberships are redrawn.
        ids=['SYN_RNG_'+str(i).zfill(3) for i in range(40)];labels={i:j%2 for j,i in enumerate(ids)};entropy=[20261116,1,1,100,31,9,9,9,40]
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(entropy)));chosen=set()
        for c in [0,1]:
            cl=sorted(i for i in ids if labels[i]==c);chosen.update(cl[int(j)] for j in rng.permutation(len(cl))[:max(2,math.ceil(.2*len(cl)))])
        a,b,_=self.R.stopping_split(ids,labels,entropy,np);U.need(b==[i for i in ids if i in chosen] and a==[i for i in ids if i not in chosen],'Stopping PCG64 convention differs')
        toy=[]
        for ordinal,depth,weight in [(1,4,'None'),(2,3,'None'),(3,2,'Balanced')]:
            toy.append({'Candidate_ID':'SYN_C'+str(ordinal),'Family':'CB','Weighting':weight,'Base_Candidate_Ordinal':ordinal,'Parameters_JSON':json.dumps({'depth':depth,'iterations':12,'learning_rate':.1,'l2_leaf_reg':3})})
        scores=[{'Candidate_ID':r['Candidate_ID'],'Inner_Fold':i,'AP':.7+(1e-13 if r['Weighting']=='Balanced' else 0),'Status':'VALID','Population':'SOURCE_INNER','Probability_Stream':'UNCALIBRATED'} for r in toy for i in range(4)]
        selection=U.select_source_candidate(toy,scores);U.need(selection['Candidate_ID']=='SYN_C2','Source AP tolerance/tie priorities differ')
        negative=[self.expect_rejection('EXTERNAL_SELECTION',lambda:U.select_source_candidate(toy,scores,'EXTERNAL')),self.expect_rejection('MISSING_INNER_FOLD',lambda:U.select_source_candidate(toy,scores[:-1]))]
        self.save('S6_Synthetic_Source_Selection_Audit.json',{'Selection':selection,'Negative_Tests':negative,'Actual_Employee_Scores_Calculated':False})
        return {'Catalog_Counts':counts,'In_Memory_Regeneration':'PASS; frozen files unchanged','Fit_Identity_Rows':len(seeds),'Unique_Entropy_Keys':len(byentropy),'Synthetic_Stop_RNG_Independent_Check':'PASS'}
    def expect_rejection(self,name,fn):
        try:fn()
        except (ValueError,KeyError,TypeError) as e:return {'Fixture':name,'Status':'PASS','Observed_Rejection':str(e)}
        raise ValueError('Negative fixture was not rejected: '+name)
    def fixture(self,domain,conf):
        import numpy as np,pandas as pd
        tag=domain+'_'+conf;n=144;ids=['SYN_'+tag+'_'+str(i).zfill(4) for i in range(n)]
        y=pd.Series([i%2 for i in range(n)],index=ids,dtype=int);mapping=self.policy['Marital_Mappings'][domain];raw=[p[0] for p in mapping]
        data={'Age':[22+(i*7)%39 for i in range(n)],'Sex_Gender':['M' if i%3 else 'F' for i in range(n)],'Marital_Status':[raw[i%len(raw)] for i in range(n)],'Compensation_Raw_Monthly':[900+100*(i%13)+80*(i%2) for i in range(n)],'Department_Common':['D'+str(i%3) for i in range(n)],'Job_Role_Position_Common':['J'+str(i%4) for i in range(n)],'Satisfaction_Common':[float(1+i%4) for i in range(n)],'Performance_Common':[float(1+i%3) for i in range(n)]}
        X=pd.DataFrame(data,index=ids)[self.policy[conf]['Columns']];X.loc[ids[3],'Age']=np.nan;X.loc[ids[4],'Sex_Gender']='';X.attrs['Data_Role']='SOURCE'
        ext=X.iloc[:24].copy();ext.index=['SYN_EXT_'+tag+'_'+str(i).zfill(4) for i in range(len(ext))];ext['Sex_Gender']='UNSEEN_SEX';ext['Compensation_Raw_Monthly']=[100 if i%2 else 90000 for i in range(len(ext))]
        if conf=='EXPANDED':ext['Department_Common']='UNSEEN_DEPARTMENT';ext['Job_Role_Position_Common']='UNSEEN_ROLE'
        ext.attrs['Data_Role']='EXTERNAL';self.fixtures.append({'Domain':domain,'Configuration':conf,'Training':X.to_json(orient='split'),'Labels':y.to_dict(),'External':ext.to_json(orient='split'),'Artificial_Only':True})
        return X,y,ext
    def cv_records(self,parent,y,n):
        # Explicit deterministic synthetic fixture memberships, not production folds.
        folds=[[] for _ in range(n)]
        for c in [0,1]:
            for j,i in enumerate([i for i in parent if int(y[i])==c]):folds[j%n].append(i)
        result=[]
        for k,va in enumerate(folds):
            va=[i for i in parent if i in set(va)];tr=[i for i in parent if i not in set(va)];result.append({'Fold_Zero_Based':k,'Parent_IDs':list(parent),'Train_IDs':tr,'Validation_IDs':va})
        return result
    def synthetic_calibrator(self,u,parent,y,k=9):
        import numpy as np
        family=u['Family_Code'];domain=u['Source_Domain'];conf=u['Configuration'];rr=self.cv_records(parent,y,3);stagecal=30 if k==9 else 20;stagefinal=31 if k==9 else 21;routes=[];stops=[]
        for record in [*rr,{'Fold_Zero_Based':9,'Train_IDs':parent}]:
            j=record['Fold_Zero_Based'];tr=record['Train_IDs'];stage=stagefinal if j==9 else stagecal;entropy=self.R.stop_entropy(domain,u['Source_Target'],100,stage,9,k,j);a,b,_=self.R.stopping_split(tr,y,entropy,np);sid='SYN_STOP_'+self.R.digest({'ids':tr,'entropy':entropy});key=self.R.s4digest(sorted(tr));seed=self.R.model_seed(self.R.model_entropy(family,domain,u['Source_Target'],100,stage,9,k,j),np)
            routes.append({'Parent_Set_SHA256_S4':key,'Seed':seed,'Stage':stage,'j':j,'Stopping_ID':sid});stops.append({'Stopping_ID':sid,'Parent_Set_SHA256_S4':key,'Pilot_Training_IDs':a,'Stopping_Validation_IDs':b})
        row=next(r for r in self.catalogs[family+'_'+domain] if r['Weighting']==('None' if conf=='STRICT' else 'Balanced'))
        est=self.routing.build_registered_calibrator(u,row,parent,rr,routes,stops,self.policy)
        native=json.loads(row['Parameters_JSON']);native.pop('class_weight',None);native.pop('auto_class_weights',None)
        U.need(dict(est.estimator.parameters)==native,'Constructor failed to carry actual scientific catalog parameters')
        # Compatibility-only cap reduction after proving exact catalog plumbing.
        # Original estimator and catalog are unchanged; S6 cannot execute real candidate caps.
        from sklearn.base import clone
        small=clone(est);small.estimator.set_params(parameters=tuple(self.policy['Synthetic_Parameters'][family].items()))
        self.compat_summary.append({'Family':family,'Domain':domain,'Configuration':conf,'Scientific_Parameter_Constructor':'EXACT','Executed_Parameters':'S4 tiny synthetic fixture parameters only','Candidate_ID_Not_Scored':row['Candidate_ID']})
        return small,rr,routes,stops
    def fit_cal(self,est,X,y,rr,routes,external,role,fixture,forbidden=()):
        allowed=[r['Train_IDs'] for r in rr]+[list(X.index)];route_map={r['Parent_Set_SHA256_S4']:int(r['Seed']) for r in routes};self.active_event_scope={'Fixture':fixture,'Routes':route_map};start=len(self.events)
        try:U.source_only_fit(est,X,y,allowed,list(forbidden)+list(external.index),self.S4,role,fixture)
        finally:self.active_event_scope={}
        ev=self.events[start:]
        for e in ev:
            ids=e['Training_IDs'];overlap=set(ids)&(set(forbidden)|set(external.index));stopover=set(e.get('Stopping_Validation_IDs',[]))&(set(forbidden)|set(external.index));U.need(not overlap and not stopover,'Actual threshold/external isolation failed')
            self.isolation.append({'Fixture':fixture,'Event_ID':e['Event_ID'],'Stage':e['Stage'],'Parent_Identity':e['Parent_Layer_Identity'],'Training_ID_Hash':e['Training_IDs_SHA256'],'Forbidden_Overlap':len(overlap),'Stopping_Forbidden_Overlap':len(stopover),'Synthetic':True,'Status':'PASS'})
        base=self.S4.raw_final_estimator(est);finalkey=self.R.s4digest(sorted(X.index));U.need(base.actual_model_seed_==route_map[finalkey],'Final clone route lost');U.need(list(est.classes_)==[0,1] and list(base.classes_)==[0,1],'Positive class orientation differs')
        return ev
    def frozen_compatibility(self):
        import numpy as np,pandas as pd
        from scipy.special import expit
        from sklearn.base import clone
        import cloudpickle
        self.branch_models={};atol=self.policy['ATOL'];rtol=self.policy['RTOL']
        for family in ['CB','LG']:
            for domain in ['IBM','HR']:
                for conf in ['STRICT','EXPANDED']:
                    tag=family+'_'+domain+'_'+conf;print('Synthetic final-constructor integration:',tag,flush=True)
                    X,y,ext=self.fixture(domain,conf);u=next(u for u in self.units if u['Family_Code']==family and u['Source_Domain']==domain and u['Configuration']==conf and u['Fit_Scope']=='FULL_SOURCE')
                    est,rr,routes,stops=self.synthetic_calibrator(u,list(X.index),y.to_dict());fresh=clone(est);U.need(not hasattr(fresh,'classes_'),'Clone has fitted state')
                    self.fit_cal(est,X,y,rr,routes,ext,'S6_FINAL_SYNTHETIC',tag)
                    before=sum(self.native_counts.values());base=self.S4.raw_final_estimator(est);raw=base.predict_proba(ext)[:,1];cal=est.predict_proba(ext)[:,1];margin=base.decision_function(ext)
                    U.need(sum(self.native_counts.values())==before,'Raw diagnostics caused duplicate fit');U.need(np.allclose(raw,expit(margin),atol=1e-12,rtol=1e-10),'Class-1 margin/probability mismatch')
                    U.need(np.isfinite(cal).all() and ((cal>=0)&(cal<=1)).all(),'Calibrated probability validity')
                    U.need(np.allclose(est.predict_proba(ext.iloc[::-1])[:,1],cal[::-1],atol=atol,rtol=rtol),'Shuffled external row alignment differs')
                    state=self.S4.digest(base.preprocess_.state());alter=ext.copy();alter['Compensation_Raw_Monthly']*=100.;alter['Age']=777.;base.predict_proba(alter);U.need(self.S4.digest(base.preprocess_.state())==state,'External prediction altered source state')
                    prep=base.preprocess_;Z=prep.transform(ext);U.need(list(Z.index)==list(ext.index) and tuple(Z.columns)==prep.output_columns_,'Feature/employee alignment')
                    U.need(tuple(prep.cat_indices_)==tuple(self.policy[conf]['Categorical_Indices']),'Categorical indices differ')
                    U.need(np.allclose(Z['Compensation_Source_Rank'],np.where(ext['Compensation_Raw_Monthly']<900,0.,1.)),'Compensation clipping differs')
                    U.need(prep.training_ids_hash_==self.S4.ids_hash(list(X.index)),'Final preprocessing not fitted on permitted source parent')
                    U.need(prep.medians_['Age']==float(np.nanmedian(X['Age'])),'Source-only imputation differs')
                    if family=='LG':U.need((Z['Sex_Gender']==-1).all(),'LG unseen mapping differs')
                    else:U.need((Z['Sex_Gender']=='UNSEEN_SEX').all(),'CB unknown strings were replaced')
                    # Negative integration tests on the final fitted transformer.
                    for case,mutate in [('TARGET_COLUMN',lambda q:q.assign(Attrition=0)),('TOKEN_COLLISION',lambda q:q.assign(Sex_Gender='__MISSING__')),('INVALID_PAY',lambda q:q.assign(Compensation_Raw_Monthly=np.nan))]:
                        self.expect_rejection(tag+'_'+case,lambda mutate=mutate:prep.transform(mutate(ext.copy())))
                    # Independent clone: fitting its preprocessing on a changed source must not alter the first.
                    other=clone(base.preprocess_);changed=X.copy();changed['Compensation_Raw_Monthly']*=2
                    with self.S4.fitting_scope([list(X.index)],list(ext.index),y.to_dict(),'S6_CLONE_PREPROCESS',tag,True):other.fit(changed)
                    U.need(other is not prep and self.S4.digest(prep.state())==state and other.rank_ is not prep.rank_,'Clone fitted state shared')
                    # All-missing and degenerate pay must stop before a predictive fit.
                    for col in self.policy[conf]['Columns']:
                        invalid=X.copy();invalid[col]=np.nan if col in self.policy[conf]['Numeric_Columns'] else ''
                        def failfit(invalid=invalid):
                            with self.S4.fitting_scope([list(X.index)],[],y.to_dict(),'S6_INVALID_PREPROCESS',tag,True):clone(prep).fit(invalid)
                        self.expect_rejection(tag+'_ALL_MISSING_'+col,failfit)
                    constant=X.copy();constant['Compensation_Raw_Monthly']=1000
                    def badpay():
                        with self.S4.fitting_scope([list(X.index)],[],y.to_dict(),'S6_DEGENERATE_PAY',tag,True):clone(prep).fit(constant)
                    self.expect_rejection(tag+'_DEGENERATE_PAY',badpay)
                    modelblob=cloudpickle.dumps(est);reloaded=cloudpickle.loads(modelblob);U.need(np.allclose(reloaded.predict_proba(ext),est.predict_proba(ext),atol=atol,rtol=rtol),'Save/reload probability agreement failed')
                    U.need(list(reloaded.classes_)==list(est.classes_) and list(base.feature_names_in_)==self.policy[conf]['Columns'],'Reload identity differs')
                    self.branch_models[tag]=(est,X,y,ext,u,modelblob)
        self.csv('S6_Frozen_Constructor_Compatibility_Audit.csv',self.compat_summary)
        return {'Branches':list(self.branch_models),'S4_Unchanged_Compatibility_Checks_Reused':58,'ATOL':atol,'RTOL':rtol,'Raw_Diagnostics_Extra_Fits':0,'Native_Fit_Counts':dict(self.native_counts),'Scientific_Catalogs_Scored':0}
    def seed_routing(self):
        import numpy as np
        from sklearn.base import clone
        for tag,(cal,X,y,ext,u,_) in self.branch_models.items():
            family=u['Family_Code'];domain=u['Source_Domain'];inner=self.cv_records(list(X.index),y.to_dict(),4)
            for i,r in enumerate(inner):
                A=X.loc[r['Train_IDs']].copy();V=X.loc[r['Validation_IDs']].copy();A.attrs['Data_Role']=V.attrs['Data_Role']='SOURCE';entropy=self.R.model_entropy(family,domain,u['Source_Target'],100,10,i,9,9,1);seed=self.R.model_seed(entropy,np);key=self.R.s4digest(sorted(A.index));template=clone(self.S4.raw_final_estimator(cal));template.set_params(seed_routes=((key,seed),),stopping_plan=(),fit_mode='CANDIDATE',weighting=None if i%2==0 else 'Balanced')
                self.active_event_scope={'Fixture':tag+'_INNER_'+str(i),'Routes':{key:seed}}
                try:U.source_only_fit(template,A,y.loc[A.index],[list(A.index)],list(ext.index),self.S4,'S6_CANDIDATE_SYNTHETIC',tag,eval_set=[(V,y.loc[V.index])])
                finally:self.active_event_scope={}
                U.need(template.actual_model_seed_==seed,'Candidate inner seed route lost');U.need(template.iteration_audit_['Saved_Tree_Count']>0,'Candidate native state absent')
            base=self.S4.raw_final_estimator(cal);empty=clone(base).set_params(seed_routes=());ambiguous=clone(base).set_params(seed_routes=base.seed_routes+base.seed_routes)
            before=dict(self.native_counts)
            self.expect_rejection(tag+'_MISSING_SEED_ROUTE',lambda:U.source_only_fit(empty,X,y,[list(X.index)],list(ext.index),self.S4,'S6_NEGATIVE',tag))
            self.expect_rejection(tag+'_AMBIGUOUS_SEED_ROUTE',lambda:U.source_only_fit(ambiguous,X,y,[list(X.index)],list(ext.index),self.S4,'S6_NEGATIVE',tag))
            U.need(dict(self.native_counts)==before,'Invalid routes reached native fitting')
            wrong=clone(base).set_params(seed_routes=tuple((key,seed+1) for key,seed in base.seed_routes));self.active_event_scope={'Fixture':tag+'_WRONG_SEED','Routes':dict(base.seed_routes)}
            try:self.expect_rejection(tag+'_INCORRECT_NATIVE_SEED',lambda:U.source_only_fit(wrong,X,y,[list(X.index)],list(ext.index),self.S4,'S6_NEGATIVE_WRONG_SEED',tag))
            finally:self.active_event_scope={}
            U.need(dict(self.native_counts)==before,'Incorrect registered seed reached native fitting')
        U.need(self.seed_audit,'Native seed audit missing')
        self.csv('Supplementary_Nonlinear_S6_Seed_Routing_Audit_v1.csv',self.seed_audit)
        return {'Native_Seed_Assertions':len(self.seed_audit),'Missing_And_Ambiguous_Routes':'REJECTED_BEFORE_FIT','Calibration_Clones':'Actual four distinct parent seeds tested per calibrated fit','Intentional_Sharing':'Pilot/refit same seed; complete fit/event identities remain distinct'}
    def threshold(self):
        import numpy as np
        from sklearn.metrics import matthews_corrcoef
        fixtures=[([0,0,1,1],[.1,.2,.8,.9],.8),([0,1],[.5,.5],float(np.nextafter(1.,np.inf))),([0,0],[0.,1.],float(np.nextafter(1.,np.inf))),([1,1],[0.,1.],float(np.nextafter(1.,np.inf))),([0,1,0,1],[.2,.8,.2,.8],.8),([1,0],[.9,.1],.9)]
        audit=[]
        for k,(y,p,expected) in enumerate(fixtures):
            result=U.mcc_threshold(y,p);cuts=sorted(set(p+[0.,1.,float(np.nextafter(1.,np.inf))]));scores=[float(matthews_corrcoef(y,[int(v>=t) for v in p])) for t in cuts];mx=max(scores);independent=max(t for t,v in zip(cuts,scores) if mx-v<=1e-12)
            U.need(result['Selected']['Threshold']==expected==independent,'Independent MCC expected cutoff differs');U.need([r['Threshold'] for r in result['Candidates']]==cuts,'Cutoff construction differs')
            U.need(np.allclose([r['MCC'] for r in result['Candidates']],scores,atol=1e-12,rtol=0),'Independent MCC candidate values differ')
            audit.append({'Fixture':k,'Labels':y,'Synthetic_Probabilities':p,'Expected_Threshold':expected,'Observed_Threshold':result['Selected']['Threshold'],'Candidates':result['Candidates'],'Status':'PASS'})
        for name,y,p in [('NAN',[0,1],[.2,float('nan')]),('BAD_LABEL',[0,2],[.2,.8]),('EMPTY',[],[]),('OUT_OF_RANGE',[0,1],[-.1,.8]),('MISALIGNED',[0,1],[.2])]:audit.append(self.expect_rejection(name,lambda y=y,p=p:U.mcc_threshold(y,p)))
        self.csv('S6_Synthetic_Threshold_Audit.csv',audit)
        return {'Independent_Fixtures':len(fixtures),'Invalid_Input_Fixtures':5,'Comparison':'>=','Tie_Tolerance':1e-12,'Tie_Break':'Higher cutoff','Actual_Employee_Thresholds_Selected':0}
    def nested_isolation(self):
        import numpy as np
        for family,domain in [('CB','IBM'),('CB','HR'),('LG','IBM'),('LG','HR')]:
            tag=family+'_'+domain+'_STRICT';_,X,y,ext,u,_=self.branch_models[tag];ts=self.cv_records(list(X.index),y.to_dict(),4);oof={}
            for k,t in enumerate(ts):
                A=X.loc[t['Train_IDs']].copy();A.attrs['Data_Role']='SOURCE';V=X.loc[t['Validation_IDs']].copy();V.attrs['Data_Role']='THRESHOLD_HELDOUT';est,rr,routes,stops=self.synthetic_calibrator(u,list(A.index),y.loc[A.index].to_dict(),k)
                self.fit_cal(est,A,y.loc[A.index],rr,routes,ext,'S6_THRESHOLD_SYNTHETIC',tag+'_THRESHOLD_'+str(k),list(V.index))
                probabilities=est.predict_proba(V)[:,1];oof.update(zip(V.index,probabilities.tolist()))
                U.need(set().union(*(set(s['Pilot_Training_IDs'])|set(s['Stopping_Validation_IDs']) for s in stops)).isdisjoint(V.index),'Threshold rows entered stopping plans')
            U.need(set(oof)==set(X.index),'Threshold OOF coverage differs');threshold=U.mcc_threshold(y.to_numpy(),[oof[i] for i in X.index])
            # Synthetic only: demonstrate locked external predictions precede outcome joins.
            fitted=self.branch_models[tag][0];raw=self.S4.raw_final_estimator(fitted).predict_proba(ext)[:,1];cal=fitted.predict_proba(ext)[:,1];predrows=[]
            for stream,values in [('RAW',raw),('CALIBRATED',cal)]:
                for i,p in zip(ext.index,values):predrows.append({**self.common(u),'Row_ID':i,'Population':'EXTERNAL','Probability_Stream':stream,'Probability':float(p),'Threshold':threshold['Selected']['Threshold'],'Predicted_Class':int(p>=threshold['Selected']['Threshold'])})
            pp=U.lock_predictions(self.payload/('synthetic_predictions/'+tag+'.json'),predrows,list(ext.index));self.artifacts['synthetic_predictions/'+tag+'.json']=pp
            e1=U.evaluate_locked_predictions(pp,{i:j%2 for j,i in enumerate(ext.index)});e2=U.evaluate_locked_predictions(pp,{i:1-j%2 for j,i in enumerate(ext.index)})
            U.need([{k:v for k,v in r.items() if k!='Outcome'} for r in e1]==[{k:v for k,v in r.items() if k!='Outcome'} for r in e2],'External labels changed saved predictions')
            bad=ext.copy();before=dict(self.native_counts)
            self.expect_rejection(tag+'_EXTERNAL_FIT',lambda:U.source_only_fit(fitted,bad,y.iloc[:len(ext)].set_axis(ext.index),[list(ext.index)],[],self.S4,'BAD',tag))
            U.need(before==dict(self.native_counts),'External fit boundary reached native estimator')
        U.need(self.isolation and all(r['Forbidden_Overlap']==r['Stopping_Forbidden_Overlap']==0 for r in self.isolation),'Isolation audit failed')
        self.csv('Supplementary_Nonlinear_S6_Fit_Isolation_Audit_v1.csv',self.isolation)
        return {'Nested_Threshold_Procedures':16,'Employee_Overlap_Assertions':len(self.isolation),'Forbidden_Overlap':0,'External_Outcomes':'Joined after prediction lock only; perturbation preserved predictions','Parent_Level_Candidate_Selection':'Accepted limitation retained; not claimed globally cross-fitted tuning'}
    def common(self,u):return {'Analysis_Label':LABEL,'Run_ID':self.id,'Unit_ID':'SYN_'+u['Unit_ID'],'Procedure_ID':u['Procedure_ID'],'Direction':u['Direction'],'Source_Target':u['Source_Target'],'External_Target':u['External_Target'],'Configuration':u['Configuration'],'Compensation':u['Compensation'],'Fit_Scope':'SYNTHETIC_COMPATIBILITY'}
    def checkpoint_recovery(self):
        import cloudpickle,numpy as np
        store=U.AtomicCheckpoint(self.payload/'synthetic_checkpoints');required=['model.pkl','predictions.json','states.json'];counts_before=dict(self.native_counts)
        for tag in ['CB_IBM_STRICT','LG_HR_STRICT']:
            est,X,y,ext,u,blob=self.branch_models[tag];identity={'Code':self.codepins,'Configuration':self.cfg['Configuration_Pin'],'Environment':self.envpin,'Frozen_Spec':self.specpin,'Inputs':self.R.digest(X.to_json()),'Memberships':self.R.digest(list(X.index)),'Catalog':self.spec['Catalogs'][u['Family_Code']+'_'+u['Source_Domain']],'Seed_Routes':est.estimator.seed_routes,'Selected_Settings':est.estimator.parameters,'States':self.S4.raw_final_estimator(est).preprocess_.state(),'Prediction_IDs':list(ext.index),'Streams':['RAW','CALIBRATED']}
            identity=json.loads(json.dumps(identity))
            statebindings={'Preprocessing_State_SHA256':self.S4.digest(identity['States']),'Model_State_SHA256':U.sha(blob),'Memberships_SHA256':self.R.digest(list(X.index)),'Prediction_Record_Identity':{'IDs':self.R.digest(list(ext.index)),'Raw':self.R.digest(self.S4.raw_final_estimator(est).predict_proba(ext).tolist()),'Calibrated':self.R.digest(est.predict_proba(ext).tolist()),'Synthetic':True}}
            materialized=self.routing.materialize_checkpoint_identity(copy.deepcopy(identity),self.specpin,{'Candidate_ID':'SYNTHETIC_FIXED_FIXTURE_NOT_SCIENTIFIC_SELECTION','Parameters':dict(est.estimator.parameters)},statebindings)
            identity['Frozen_Checkpoint_Materialization']=materialized
            self.recovery.append(self.expect_rejection(tag+'_MISSING_STATE_BINDING',lambda:self.routing.materialize_checkpoint_identity({},self.specpin,{'Candidate_ID':'SYNTHETIC'},{})))
            self.recovery.append(self.expect_rejection(tag+'_PENDING_CANDIDATE',lambda:self.routing.materialize_checkpoint_identity({},self.specpin,{'Candidate_ID':'PENDING_SOURCE_ONLY_SELECTION'},statebindings)))
            blobs={'model.pkl':blob,'predictions.json':U.jb(est.predict_proba(ext).tolist()),'states.json':U.jb(identity['States'])};commit=store.commit(tag,identity,blobs,required);resume=store.resume(tag,identity,required)
            restored=cloudpickle.loads((Path(resume['Path'])/'model.pkl').read_bytes());U.need(np.allclose(restored.predict_proba(ext),est.predict_proba(ext),atol=self.policy['ATOL'],rtol=self.policy['RTOL']),'Resumed model predictions differ')
            self.recovery.append({'Fixture':tag,'Test':'MATCHING_RESUME','Status':'PASS','Native_Fits_Before':sum(counts_before.values()),'Native_Fits_After':sum(self.native_counts.values()),'Commit':resume['Commit']})
            for field in identity:
                changed=copy.deepcopy(identity);changed[field]={'Deliberate_Mismatch':True};self.recovery.append(self.expect_rejection(tag+'_MISMATCH_'+field,lambda changed=changed:store.resume(tag,changed,required)))
            self.recovery.append(self.expect_rejection(tag+'_INCOMPLETE_COMMIT',lambda:store.commit(tag+'_incomplete',identity,{'model.pkl':blob},required)))
            incomplete=store.root/(tag+'_interrupted');incomplete.mkdir();U.atomic(incomplete/'model.pkl',blob);store.failed(tag+'_interrupted','Synthetic interruption before atomic commit')
            self.recovery.append(self.expect_rejection(tag+'_UNCOMMITTED',lambda:store.resume(tag+'_interrupted',identity,required)))
            # Corrupt only a dedicated synthetic copy, never the successful checkpoint.
            import shutil
            corrupt=store.root/(tag+'_corrupt');shutil.copytree(Path(resume['Path']),corrupt);(corrupt/'model.pkl').write_bytes(b'deliberately corrupted synthetic checkpoint')
            self.recovery.append(self.expect_rejection(tag+'_CORRUPTION',lambda:store.resume(tag+'_corrupt',identity,required)));store.resume(tag,identity,required)
        U.need(counts_before==dict(self.native_counts),'Resume/reload performed duplicate fit')
        self.csv('Supplementary_Nonlinear_S6_Checkpoint_Recovery_Audit_v1.csv',self.recovery)
        return {'Synthetic_Checkpoints':2,'Tests':len(self.recovery),'Additional_Fits_On_Resume':0,'Successful_Work_Preserved':True,'Recovery_Utility_Code':self.codepins['supplementary_s6_execution_utilities_v1.py']}
    def output_schemas(self):
        import numpy as np,zipfile,xml.etree.ElementTree as E
        plan=self.read(self.spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'FROZEN_PLAN_SCHEMA_AUTHORITY')
        with zipfile.ZipFile(io.BytesIO(plan)) as z:
            xml=E.fromstring(z.read('word/document.xml'));text=' '.join(x.text or '' for x in xml.iter() if x.tag.endswith('}t'))
        U.need(all(field in text for field in U.COMPARISON_FIELDS),'Frozen comparison schema contains an unaccounted field')
        u=self.units[0];common=self.common(u);h='1'*64
        values={'str':'SYN_VALUE','hash':h,'int':1,'bool':False,'float':.5,'optional_float':.5};examples={}
        for role,(extra,keys) in U.SCHEMAS.items():
            row={**common,**{k:values[t] for k,t in extra.items()}}
            if 'Undefined_Reason' in row:row['Undefined_Reason']=''
            if role=='calibration':row.update(Method='sigmoid',Ensemble=False,Margin_Class=1)
            if role=='comparison':row.update(Eligible_N=20,Positive_N=10,External_Prevalence=.5,Nonlinear_Value=.5,LR_Value=.5,Difference=0.)
            if role=='predictions':row.update(Population='SOURCE_HELDOUT',Probability_Stream='RAW',Probability=.5,Threshold=.5,Predicted_Class=1,Row_ID='SYN_SCHEMA_1')
            U.validate_rows(role,[row]);examples[role]=row;self.schemas.append({'Schema':role,'Fixture':'VALID','Status':'PASS','Required_Columns':list({**U.COMMON,**extra}),'Unique_Key':keys})
            missing=dict(row);missing.pop(next(iter(extra)));self.schemas.append(self.expect_rejection(role+'_MISSING_FIELD',lambda role=role,missing=missing:U.validate_rows(role,[missing])))
            self.schemas.append(self.expect_rejection(role+'_DUPLICATE_KEY',lambda role=role,row=row:U.validate_rows(role,[row,row])))
        row=examples['predictions'];self.schemas.append(self.expect_rejection('PREDICTOR_COLUMN',lambda:U.validate_rows('predictions',[{**row,'Age':30}])))
        self.schemas.append(self.expect_rejection('EXTERNAL_OUTCOME_BEFORE_LOCK',lambda:U.validate_rows('predictions',[{**row,'Outcome':1}])))
        self.schemas.append(self.expect_rejection('WRONG_COHORT',lambda:U.validate_rows('predictions',[row],['SYN_OTHER'])))
        self.schemas.append(self.expect_rejection('WRONG_DATATYPE',lambda:U.validate_rows('predictions',[{**row,'Probability':'0.5'}])))
        self.schemas.append(self.expect_rejection('UNDEFINED_WITHOUT_REASON',lambda:U.validate_rows('metrics',[{**examples['metrics'],'Value':None,'Undefined_Reason':''}])))
        U.validate_rows('metrics',[{**examples['metrics'],'Value':None,'Undefined_Reason':'Synthetic undefined statistic'}])
        self.save('S6_Output_Schema_Definitions_and_Fixtures.json',{'Schemas':U.SCHEMAS,'Common':U.COMMON,'Frozen_Comparison_Fields':U.COMPARISON_FIELDS,'Synthetic_Examples':examples,'Source':'Frozen v3 Appendix A; detailed storage columns materialize its requirements, not new scientific methods'})
        self.csv('Supplementary_Nonlinear_S6_Output_Schema_Audit_v1.csv',self.schemas)
        return {'Schemas':len(U.SCHEMAS),'Assertions':len(self.schemas),'Comparison_Appendix_A_Fields':len(U.COMPARISON_FIELDS),'Undefined_Values':'Reason required; not replaced with zero'}
    def preservation(self):
        for num,(p,expected) in enumerate(self.baselines.items(),1):
            U.need(U.pin(p)['SHA256']==expected,'Consumed evidence changed: '+p)
            if num%40==0:print('Verified unchanged consumed files:',num,flush=True)
        last={e['Event_ID']:e for e in self.events}
        U.need(all(e['Synthetic'] and all(i.startswith('SYN_') for i in e['Training_IDs']) and e['Forbidden_Overlap_N']==0 for e in last.values()),'Substantive fit or isolation violation')
        models=[e for e in last.values() if e.get('Model_Fit_Attempt')];cal=[e for e in last.values() if e.get('Calibrator_Fit_Attempt')];U.need(len(models)==sum(v for k,v in self.native_counts.items() if k.endswith('_ATTEMPTS')),'Fit count/event ledger mismatch')
        U.need(all(e['Model_Fit_Success'] and e['Native_Fit_Completed'] for e in models),'Synthetic predictive fit incomplete')
        for e in last.values():
            for r in e.get('Warnings',[]):self.warning_rows.append({'Check_ID':self.stage_current,'Stage':e['Stage'],'Severity':r['Category'],'Message':r['Message'],'Disposition':'RECORDED_NATIVE_WARNING','Event_ID':e['Event_ID']})
            for r in e.get('Native_Logs',[]):self.warning_rows.append({'Check_ID':self.stage_current,'Stage':e['Stage'],'Severity':r['Level'],'Message':r['Message'],'Disposition':'RETAINED_NATIVE_LOG','Event_ID':e['Event_ID']})
        self.fitcounts={'Native':dict(self.native_counts),'Synthetic_Calibrator_Attempts':len(cal),'Synthetic_Calibrators_Completed':sum(bool(e.get('Calibrator_Fit_Completed')) for e in cal),'Substantive_Fits':0,'Raw_Diagnostic_Extra_Fits':0,'Checkpoint_Resume_Extra_Fits':0}
        self.save('S6_Synthetic_Fit_Event_Evidence.json',{'Events':list(last.values()),'Fit_Counts':self.fitcounts});self.save('S6_Synthetic_Fixtures.json',{'Fixtures':self.fixtures,'Real_Employee_Rows':0});self.save('S6_Verified_Reference_Bindings.json',{'References':self.verified,'Real_Employee_Content_Included':False})
        return {'Unchanged_Consumed_Files':len(self.baselines),'Fit_Counts':self.fitcounts,'Catalogs_Changed':False,'Frozen_Memberships_Regenerated':False,'S7_Started':False}
    def finalize(self):
        # Finalize the test payload first. Packaging outcomes are external records.
        for name,values in [
          ('Supplementary_Nonlinear_S6_Seed_Routing_Audit_v1.csv',self.seed_audit),
          ('Supplementary_Nonlinear_S6_Fit_Isolation_Audit_v1.csv',self.isolation),
          ('Supplementary_Nonlinear_S6_Checkpoint_Recovery_Audit_v1.csv',self.recovery),
          ('Supplementary_Nonlinear_S6_Output_Schema_Audit_v1.csv',self.schemas)]:
            if name not in self.artifacts:self.csv(name,values or [{'Status':'NOT RUN','Reason':'Prerequisite failed; see mandatory checks'}])
        if 'Supplementary_Nonlinear_S6_Environment_Record_v1.json' not in self.artifacts:self.save('Supplementary_Nonlinear_S6_Environment_Record_v1.json',{'Status':'NOT RUN_OR_FAILED','Reason':self.checks['S6_ENVIRONMENT']['Failure_Reason']})
        if not self.warning_rows:self.warning_rows=[{'Stage':'ALL_EXECUTED_CHECKS','Severity':'NONE','Message':'No recorded warning/failure','Disposition':'OBSERVED'}]
        self.csv('Supplementary_Nonlinear_S6_Warnings_and_Failures_v1.csv',self.warning_rows)
        reportname='Supplementary_Nonlinear_S6_Verification_Report_v1.csv';self.csv(reportname,list(self.checks.values()))
        ready=all(r['Status']=='PASS' for r in self.checks.values());self.save('S6_Payload_Prepackaging_Status.json',{'Mandatory_Tests_Passed':ready,'S6_Complete':False,'Release':'PENDING_ARCHIVE_READBACK','Substantive_Training':'NOT RUN','S7':'NOT RUN','Limitations':self.limitations,'Post_Packaging_Records_Are_External':True})
        self.save('S6_Execution_Implementation_Binding_v1.json',{'S5_Frozen_Specification':getattr(self,'specpin',None),'S6_Tested_Utilities':self.codepins,'Frozen_S5_Implementation':getattr(self,'spec',{}).get('S5_Execution_Code',{}),'S4_Testing_Binding':getattr(self,'s4binding',{}),'Compatibility_Result':'PASS' if ready else 'NOT_RELEASED','Substantive_Runner':'NOT_CREATED_OR_CERTIFIED','Future_Runner_Requirement':'Pin own code/config/environment/input/catalog/membership/seed identities before fitting and use exact tested components; no automatic S7 launch','Limitations':self.limitations})
        inventory=[]
        for p in sorted(self.payload.rglob('*')):
            if p.is_file():
                U.need(not p.is_symlink(),'Symlink prohibited in payload');inventory.append({'Member_Path':p.relative_to(self.payload).as_posix(),**U.pin(p),'Classification':'CODE_CONFIG_REPORT_OR_SYNTHETIC_ONLY'})
        self.csv('Supplementary_Nonlinear_S6_Artifact_Inventory_v1.csv',inventory)
        hashrows=[{'Member_Path':p.relative_to(self.payload).as_posix(),'SHA256':U.pin(p)['SHA256'],'Bytes':p.stat().st_size} for p in sorted(self.payload.rglob('*')) if p.is_file()]
        self.save('S6_Payload_SHA256.json',{'Members':hashrows,'Scope':'Excludes this hash list, archives and all post-packaging records'})
        archivepin=None;packstatus='FAIL';packreason='';archive=self.out/'archives'/(self.id+'_Review.zip');archive.parent.mkdir(exist_ok=True)
        try:
            members={r['Member_Path']:r for r in hashrows};expected=set(members)|{'S6_Payload_SHA256.json'};tmp=archive.with_name(archive.name+'.tmp_'+uuid.uuid4().hex)
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for member in sorted(expected):z.write(self.payload/member,member)
            U.need(not archive.exists(),'Preserve existing archive');os.replace(tmp,archive)
            with zipfile.ZipFile(archive) as z:
                names=z.namelist();U.need(len(names)==len(set(names)) and set(names)==expected and z.testzip() is None,'Archive count/member/CRC mismatch')
                for n in names:U.need(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts and '\\' not in n and ':' not in n,'Unsafe archive member')
                for n,r in members.items():U.need(U.sha(z.read(n))==r['SHA256'] and len(z.read(n))==r['Bytes'],'Archive hash readback mismatch '+n)
                U.need(z.read('S6_Payload_SHA256.json')==(self.payload/'S6_Payload_SHA256.json').read_bytes(),'Hash list readback differs')
            archivepin=U.pin(archive);packstatus='PASS'
        except Exception as e:packreason=type(e).__name__+': '+str(e)
        external=self.out/'delivery';external.mkdir(exist_ok=False)
        packaging=U.atomic(external/'S6_PACKAGES.json',U.jb({'Analysis_Label':LABEL,'Check_ID':'S6_PACKAGES','Mandatory':True,'Status':packstatus,'Archive':archivepin,'Failure_Reason':packreason,'Payload_Members':len(hashrows)+1,'Payload_Files_Finalized_Before_Hashing':True}))
        complete=ready and packstatus=='PASS';reportrows=list(self.checks.values())+[{'Analysis_Label':LABEL,'Requirement':'Archive member/hash readback and external hash receipt','Check_ID':'S6_PACKAGES','Mandatory':True,'Status':packstatus,'Observed_Result':archivepin,'Failure_Reason':packreason,'Evidence_Path':packaging['Path'],'Evidence_SHA256':packaging['SHA256'],'Code_Configuration':self.codepins,'Tolerance':'Exact SHA256'}]
        finalreport=U.atomic(external/reportname,cb(reportrows))
        progresspin=None
        if hasattr(self,'receipt'):
            previous=self.receipt['Progress_Register_Successor'];pr=rows(self.read(previous,'S5_PROGRESS_SUCCESSOR'));updated=[]
            for r in pr:
                rr=dict(r)
                if rr['Phase']=='S6':rr['Status']='COMPLETE_PRETRAINING_GATE' if complete else 'BLOCKED_PRETRAINING_GATE';rr['Evidence']=json.dumps({'Verification':finalreport,'Packaging':packaging})
                updated.append(rr)
            U.need([r for r in updated if r['Phase']!='S6']==[r for r in pr if r['Phase']!='S6'],'Other phases modified')
            progresspin=U.atomic(external/'Supplementary_Nonlinear_Phase_Progress_Register_S6_Successor.csv',cb(updated))
        blockers=[{'Check_ID':r['Check_ID'],'Status':r['Status'],'Reason':r['Failure_Reason']} for r in reportrows if r['Status']!='PASS']
        receipt={'Analysis_Label':LABEL,'Run_ID':self.id,'Issued_UTC':datetime.now(timezone.utc).isoformat(),'S6_Complete':complete,'Pretraining_Release':'PASS' if complete else 'UNISSUED','Mandatory_Checks':reportrows,'Blockers':blockers,'Limitations':self.limitations,'Frozen_S5_Receipt':self.cfg['S5_Receipt'],'Environment':getattr(self,'env',{}),'Coverage':{k:self.checks[k]['Observed_Result'] for k in ['S6_INPUTS','S6_MEMBERSHIPS','S6_CATALOGS_SEEDS']},'Synthetic_Fit_Counts':getattr(self,'fitcounts',{'Native':dict(self.native_counts),'Substantive_Fits':0}),'Implementation_Binding':self.artifacts['S6_Execution_Implementation_Binding_v1.json'],'Final_Verification_Report':finalreport,'Archive':archivepin,'Packaging_Check':packaging,'Progress_Successor':progresspin,'Payload_Inventory':self.artifacts['Supplementary_Nonlinear_S6_Artifact_Inventory_v1.csv'],'Payload_Hash_List':self.artifacts['S6_Payload_SHA256.json'],'Substantive_Training':'NOT RUN','S7_Prototypes':'NOT RUN','S5_Payload_Modified':False,'Supervisor_Approval_Asserted':False,'Post_Packaging_Scope':'Final verification report, packaging check, progress successor and this external receipt are outside the immutable test payload and archive. Receipt hash is external to itself.'}
        receiptpin=U.atomic(external/'Supplementary_Nonlinear_S6_Pretraining_Release_Receipt_v1.json',U.jb(receipt));U.atomic(self.out/'S6_External_Delivery_Receipt.json',U.jb({'Analysis_Label':LABEL,'Run_ID':self.id,'S6_Complete':complete,'Pretraining_Release':receipt['Pretraining_Release'],'Release_Receipt':receiptpin,'Review_ZIP':archivepin,'Archive_Verification':packstatus,'Final_Report':finalreport,'Post_Packaging_Records':[packaging,finalreport,progresspin,receiptpin],'Substantive_Training':'NOT RUN','S7_Prototypes':'NOT RUN'}))
        print('S6_COMPLETE',complete,'PRETRAINING_RELEASE',receipt['Pretraining_Release'],flush=True);print('EXTERNAL_RECEIPT',str(self.out/'S6_External_Delivery_Receipt.json'),flush=True)
        return complete
    def run(self):
        self.check('S6_AUTHORITY',self.authority)
        self.check('S6_ENVIRONMENT',self.environment,['S6_AUTHORITY'])
        self.check('S6_INPUTS',self.inputs,['S6_ENVIRONMENT'])
        self.check('S6_MEMBERSHIPS',self.memberships,['S6_INPUTS'])
        self.check('S6_CATALOGS_SEEDS',self.catalogs_seeds,['S6_MEMBERSHIPS'])
        self.check('S6_FROZEN_COMPATIBILITY',self.frozen_compatibility,['S6_CATALOGS_SEEDS'])
        self.check('S6_SEED_ROUTING',self.seed_routing,['S6_FROZEN_COMPATIBILITY'])
        self.check('S6_THRESHOLD',self.threshold,['S6_ENVIRONMENT'])
        self.check('S6_NESTED_ISOLATION',self.nested_isolation,['S6_SEED_ROUTING','S6_THRESHOLD'])
        self.check('S6_CHECKPOINT_RECOVERY',self.checkpoint_recovery,['S6_NESTED_ISOLATION'])
        self.check('S6_OUTPUT_SCHEMAS',self.output_schemas,['S6_NESTED_ISOLATION'])
        self.check('S6_PRESERVATION',self.preservation,['S6_CHECKPOINT_RECOVERY','S6_OUTPUT_SCHEMAS'])
        return self.finalize()


