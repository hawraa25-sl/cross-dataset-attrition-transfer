"""D0 verification only. Employee data are never passed to a predictive estimator here."""
from pathlib import Path
from datetime import datetime, timezone
import base64, contextlib, csv, gzip, hashlib, importlib.metadata as md
import importlib.util, io, json, os, platform, re, shutil, subprocess, sys
import traceback, uuid, warnings, zipfile
import xml.etree.ElementTree as ET

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def jb(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,default=str)+'\n').encode()
def digest(x):return hashlib.sha256(jb(x)).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)

def doc_tables(path):
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    with zipfile.ZipFile(path) as z:r=ET.fromstring(z.read('word/document.xml'))
    txt=lambda e:''.join(t.text or '' for t in e.findall('.//w:t',ns))
    return [[ [txt(c) for c in row.findall('w:tc',ns)] for row in t.findall('w:tr',ns)] for t in r.findall('.//w:tbl',ns)]

CHECKS=[
('D0_PLAN','Exact v5 plan path, bytes, SHA256 and selected C5 decision'),
('D0_CODE','Executed D0 implementation and specification identities'),
('D0_ENVIRONMENT','Actual environment inventory, exact version pins, imports and configuration'),
('D0_INPUT_IDENTITIES','Current corrected inputs and governing specifications match recorded hashes'),
('D0_COHORTS','Eligible IDs, targets, counts, raw monthly values and shared feature alignment'),
('D0_OUTER','Original recorded manifests, receipt, source IDs/labels and 30 outer partitions'),
('D0_EXPERIMENT_MATRIX','30 base plus 60 nested roles, 8 conditional roles, 12 reuse cells and 2 repeats'),
('D0_MEMBERSHIP_GENERATION','All inner, threshold and calibration memberships materialized without model fits'),
('D0_MEMBERSHIP_VALIDATION','Independent membership replay, nesting, coverage, class support and hashes'),
('D0_TRAINING_DATA_GUARDS','Every planned training subset checked for invalid compensation and all-missing predictors'),
('D0_RANK_COMPATIBILITY','Verified implementation plus adapter ties, boundaries, IDs, cloning and isolation fixtures'),
('D0_PREPROCESS_COMPATIBILITY','Missingness stop rules, token collision, source imputation/scaling, OHE and feature order fixtures'),
('D0_CALIBRATION_COMPATIBILITY','Synthetic-only LR pipeline cloning, explicit nested calibration and threshold memberships'),
('D0_SELECTION_POLICY','AP/C and MCC/cutoff tie rules, convergence rejection and held-fixed C fixtures'),
('D0_REGISTERS','All seven required governance CSV successors and source/version crosswalk'),
('D0_SOURCE_PRESERVATION','All consumed original evidence bytes still match before completion'),
('D0_EVIDENCE_INTEGRITY','Every D0 result has existing matching evidence and complete report readback')]

LATER=[('PROTOTYPE_EXECUTION','IBM → HR Primary Strict LR prototype P01'),
('PROTOTYPE_TECHNICAL_VERIFICATION','Prototype fit containment, warning/search, prediction and recovery checks'),
('REMAINING_EXPERIMENTS','Only after prototype technical checks PASS'),
('C5_GATE_EVALUATION','Evaluate locked primary comparisons; conditional branch not activated by D0'),
('TECHNICAL_REPEATS','RPT_P01/RPT_P03 with selected tolerances'),
('FINAL_VERIFICATION','Predictions, metrics, fairness, bootstrap, reports and completion')]

REQUIRED_REGISTERS=['Step5_Experiment_Register_v1.csv','Step5_Input_Artifact_Manifest_v1.csv','Step5_Transfer_Feature_Register_v1.csv',
    'Step5_Compensation_Transformation_Register_v1.csv','Step5_Target_Register_v1.csv','Step5_Random_Seed_Register_v1.csv','Step5_Change_and_Deviation_Register_v1.csv']

class Gate:
    def __init__(self,project,spec,plan_bytes,phase15_bytes,engine_bytes,fixture_mode=False):
        self.project=Path(project);self.spec=spec;self.fixture_mode=fixture_mode
        self.run=self.project/'14_step5_verification'/('D0_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8])
        self.run.mkdir(parents=True,exist_ok=False)
        self.protected={};self.state={};self.results={};self.evidence=[];self.step_records=[]
        self.plan_bytes=plan_bytes;self.phase15_bytes=phase15_bytes;self.engine_bytes=engine_bytes
        self.plan=self.run/'governing'/Path(spec['Plan_Origin'].replace('\\','/')).name
        self.put(self.plan,plan_bytes);self.put(self.run/'governing/Recorded_Phase15_Configuration.json',phase15_bytes)
        self.put(self.run/'code/step5_d0_engine.py',engine_bytes)
        self.save('code/D0_Specification.json',spec)
        self.save('D0_Mandatory_Check_Register.json',{'Checks':[{'Check_ID':i,'Check':s,'Mandatory_Pretraining':True} for i,s in CHECKS], 'Later_Checks':LATER})
        self.table('D0_Mandatory_Checks.csv',[{'Check_ID':i,'Check':s,'Mandatory_Pretraining':'YES'} for i,s in CHECKS])
        coverage=[]
        for name in REQUIRED_REGISTERS:
            p=self.project/'02_transfer_governance'/name
            coverage.append({'Required_Register':name,'Exact_Existing_Location_Checked':str(p),'Observed_SHA256':sha(p) if p.is_file() else '',
                'Existing_Status':'PRESENT_PRESERVE_AND_VERSION' if p.is_file() else 'MISSING_SUCCESSOR_REQUIRED','Successor_Status':'NOT_CREATED_YET'})
            if p.is_file():self.protected[str(p)]=sha(p)
        self.table('Required_Register_Preflight.csv',coverage)
        self.save('D0_Run_Started.json',{'Run_ID':self.run.name,'Started_UTC':self.now(),'Plan_Exact_Origin':spec['Plan_Origin'],
            'Plan_SHA256':sha(self.plan),'Plan_Materialized_Path':str(self.plan),'Runtime_Origin':'LOCAL_SYNTHETIC_TEST' if fixture_mode else 'ACTUAL_GOOGLE_COLAB',
            'Substantive_Model_Fitting_Allowed':False,'Prototype_Review_Status':'NOT_REVIEWED','Experiment_Release':'BLOCKED_UNTIL_PROTOTYPE_TECHNICAL_PASS'})
        self.flush()

    def now(self):return datetime.now(timezone.utc).isoformat()
    def put(self,path,data):
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(data)
        return p
    def save(self,rel,obj):return self.put(self.run/rel,jb(obj))
    def table(self,rel,rows,fields=None):
        rows=list(rows);fields=fields or list(dict.fromkeys(k for row in rows for k in row))
        b=io.StringIO();w=csv.DictWriter(b,fieldnames=fields);w.writeheader();w.writerows(rows)
        return self.put(self.run/rel,b.getvalue().encode('utf-8-sig'))
    def ref(self,path):return {'Path':str(path),'SHA256':sha(path)}
    def protect(self,path,expected=None):
        p=Path(path);require(p.is_file(),'Missing required file: '+str(p))
        h=sha(p);require(not expected or h==expected,f'Recorded-hash conflict: {p}; expected={expected}; observed={h}')
        self.protected[str(p)]=h
        return p
    def readcsv(self,path):
        import pandas as pd
        with Path(path).open(encoding='utf-8-sig',newline='') as f:heads=next(csv.reader(f))
        require(len(heads)==len(set(heads)),'Duplicate CSV headings: '+str(path))
        return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    def check(self,check_id,fn,depends=()):
        require(not hasattr(self,'_finished'),'Run already finalized; start a new D0 run for further checks')
        require(check_id in dict(CHECKS),'Unregistered D0 check '+check_id)
        require(check_id not in self.results,'Check already executed; start a fresh D0 run to retry')
        blocked=[d for d in depends if self.results.get(d,{}).get('Status')!='PASS']
        before_files={str(p) for p in self.run.rglob('*') if p.is_file()}
        status='BLOCKED' if blocked else 'FAIL';payload={}
        try:
            require(not blocked,'Prerequisite checks not PASS: '+', '.join(blocked))
            payload=fn() or {};status='PASS'
        except Exception as exc:
            payload={'Failure_Reason':str(exc),'Exception':type(exc).__name__,'Traceback':traceback.format_exc()}
        payload['Supporting_Evidence']=[self.ref(p) for p in self.run.rglob('*') if p.is_file() and str(p) not in before_files]
        p=self.save('checks/'+check_id+'.json',{'Check_ID':check_id,'Status':status,'Observed_UTC':self.now(),'Observed':payload})
        self.results[check_id]={'Status':status,'Observed':payload,'Evidence_File':str(p),'Evidence_SHA256':sha(p)}
        self.flush();print(check_id,status, payload.get('Failure_Reason',''))
        return status
    def flush(self):
        rows=[]
        for cid,title in CHECKS:
            r=self.results.get(cid,{})
            rows.append(dict(Check_ID=cid,Domain='D0_PRETRAINING',Check=title,Expected='Observed evidence passes every required assertion',
                Observed=json.dumps(r.get('Observed',{'Reason':'Not executed'}),ensure_ascii=False,default=str),Status=r.get('Status','NOT_RUN'),
                Evidence_File=r.get('Evidence_File',''),Comments=r.get('Observed',{}).get('Failure_Reason',''),
                Evidence_SHA256=r.get('Evidence_SHA256',''),Mandatory_Pretraining='YES',Checked_At_UTC=self.now()))
        for cid,title in LATER:
            rows.append(dict(Check_ID=cid,Domain='LATER_MODELING_OR_FINAL',Check=title,Expected='Executed and independently verified at its later authorized stage',
                Observed='No substantive fitting or later result verification performed by D0',Status='NOT_RUN',Evidence_File='',Comments='Outside D0; never counted as D0 PASS',
                Evidence_SHA256='',Mandatory_Pretraining='NO',Checked_At_UTC=''))
        p=self.run/'Step5_Verification_Report.csv';b=io.StringIO()
        fields=['Check_ID','Domain','Check','Expected','Observed','Status','Evidence_File','Comments','Evidence_SHA256','Mandatory_Pretraining','Checked_At_UTC']
        w=csv.DictWriter(b,fieldnames=fields);w.writeheader();w.writerows(rows)
        p.write_bytes(b.getvalue().encode('utf-8-sig'))

    def plan_check(self):
        require(sha(self.plan)==self.spec['Plan_SHA256'],'Exact v5 bytes do not match; no older-plan fallback')
        require(self.plan.name=='Step5_Transfer_Analysis_Plan_v5_C5_Accepted_20261108.docx','Wrong plan name')
        ts=doc_tables(self.plan)
        require(ts==self.spec['Tables'],'Parsed plan tables differ from the exact selected specification')
        self.state['tables']=ts
        require(self.fixture_mode or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Actual Colab with mounted Drive required for production D0')
        return {'Exact_Plan_Origin':self.spec['Plan_Origin'],'Actual_Run_Copy':str(self.plan),'SHA256':sha(self.plan),'Tables':len(ts),
            'C5_Thresholds':{'Absolute_AP':0.02,'Absolute_Brier':0.01,'Supported_Absolute_Sex_Gender_TPR_Disparity':0.05},
            'C5_Interpretation':'Practical screening only; not significance/equivalence/fairness pass-fail','Older_Plan_Fallback':False}
    def code_check(self):
        require(sha(self.run/'code/step5_d0_engine.py')==self.spec['Engine_SHA256'],'Engine bytes differ from delivered version')
        require(hashlib.sha256(self.phase15_bytes).hexdigest()==self.spec['Phase15_SHA256'],'Recorded Phase15 snapshot changed')
        if not self.fixture_mode:
            recorded={Path(x['Path']).name:{'Path':x['Path'],'SHA256':x['SHA256']} for x in json.loads(self.phase15_bytes)['AUTHORITIES'] if '/05_fold_manifests/' in x['Path']}
            require(recorded==self.spec['Outer_Pins'],'Outer recorded pins differ from the verified Phase15 authority snapshot')
        return {'Executed_Code':self.ref(self.run/'code/step5_d0_engine.py'),'Specification':self.ref(self.run/'code/D0_Specification.json'),
            'Recorded_Phase15':self.ref(self.run/'governing/Recorded_Phase15_Configuration.json'),'Origin':self.spec['Phase15_Provenance']}
    def environment(self):
        import numpy as np,pandas as pd,scipy,sklearn,joblib,threadpoolctl
        from sklearn import get_config
        packages={p:md.version(p) for p in ['numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl']}
        all_packages=sorted([{'Name':d.metadata['Name'],'Version':d.version} for d in md.distributions() if d.metadata['Name']],key=lambda x:x['Name'].lower())
        require(all(re.fullmatch(r'[A-Za-z0-9_.+!-]+',v) for v in packages.values()),'Non-version package pin')
        lock=self.put(self.run/'environment/requirements_core.lock.txt',(''.join(f'{k}=={v}\n' for k,v in packages.items())).encode())
        inv=self.save('environment/Installed_Distributions.json',all_packages)
        proc=subprocess.run([sys.executable,'-m','pip','freeze','--all'],capture_output=True,text=True,timeout=90)
        require(proc.returncode==0,'pip freeze failed: '+proc.stderr[-1500:])
        freeze=self.put(self.run/'environment/pip_freeze_all.txt',proc.stdout.encode())
        settings={'Python':sys.version,'Executable':sys.executable,'Platform':platform.platform(),'Machine':platform.machine(),'CPU_Count':os.cpu_count(),
            'Threadpools':threadpoolctl.threadpool_info(),'Thread_Environment':{k:os.environ.get(k) for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','PYTHONHASHSEED']},
            'Sklearn_Config':get_config(),'Selected_n_jobs':1,'Compatibility_Test_Thread_Limit':1,'Production_Stage_Thread_Policy':'n_jobs=1 and threadpool_limits(1)',
            'Pinned_Packages':packages,'Historical_Step4_Environment_Not_Overwritten':True}
        env=self.save('environment/Actual_Environment.json',settings)
        require(all(md.version(k)==v for k,v in packages.items()),'Environment changed while recording')
        self.state['package_versions']=packages
        return {'Environment':self.ref(env),'Core_Lock':self.ref(lock),'Full_Freeze':self.ref(freeze),'Distribution_Inventory':self.ref(inv),
            'Meaning':'Actual current Step5 environment pinned, not a claim of historical Step4 environment identity'}
    def inputs(self):
        rows=[];failed=[]
        for role,pin in self.spec['Pins'].items():
            p=Path(pin['Path']);row={'Role':role,'Path':str(p),'Recorded_SHA256':pin['SHA256'],'Recorded_Origin':pin['Origin']}
            try:
                self.protect(p,pin['SHA256']);row.update(Observed_SHA256=sha(p),Identity_Status='MATCH')
            except Exception as exc:row.update(Observed_SHA256=sha(p) if p.is_file() else '',Identity_Status='FAIL',Failure_Reason=str(exc));failed.append(str(exc))
            rows.append(row)
        report=self.table('Input_Identity_Bindings.csv',rows)
        require(not failed,'Required input identity failures: '+'; '.join(failed))
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            self.state[role]=self.readcsv(self.spec['Pins'][role]['Path'])
        p=self.protect(self.spec['Pins']['RANK_CODE']['Path'],self.spec['Pins']['RANK_CODE']['SHA256'])
        # Execute only the hash-verified pure transformer, with bytecode writes disabled.
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:
            module_name='step5_verified_compensation_rank_'+sha(p)[:16]
            saved=self.put(self.run/'code'/(module_name+'.py'),p.read_bytes())
            s=importlib.util.spec_from_file_location(module_name,saved)
            m=importlib.util.module_from_spec(s);sys.modules[module_name]=m;s.loader.exec_module(m)
        finally:sys.dont_write_bytecode=old
        self.state['rank_module']=m
        return {'Identity_Report':self.ref(report),'Matched_Files':len(rows),'Predictive_Fits':0}

    def cohorts(self):
        import numpy as np,pandas as pd
        cohorts={};stats=[]
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            x=self.state[role];require('Row_ID' in x and x.Row_ID.ne('').all() and x.Row_ID.is_unique,role+' blank/duplicate Row_ID')
            require(len(x)==(1470 if role.startswith('IBM') else 311),role+' complete-domain row count differs')
            require('Compensation_Raw_Monthly' in x,role+' compensation missing')
            pay=pd.to_numeric(x.Compensation_Raw_Monthly,errors='raise').to_numpy(float)
            require(np.isfinite(pay).all(),role+' invalid compensation')
            if role.startswith('HR'):
                require(np.allclose(pay,pd.to_numeric(x.Salary)/12,rtol=1e-12,atol=1e-10),role+' Salary/12 mismatch')
            elif 'MonthlyIncome' in x:require(np.array_equal(pay,pd.to_numeric(x.MonthlyIncome)),role+' raw pay mismatch')
        for domain in ['IBM','HR']:
            a=self.state[domain+'_STRICT'];b=self.state[domain+'_EXPANDED'].set_index('Row_ID').loc[a.Row_ID]
            for c in ['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly']:
                if c in ['Age','Compensation_Raw_Monthly']:require(np.allclose(pd.to_numeric(a[c],errors='raise'),pd.to_numeric(b[c],errors='raise'),equal_nan=True),domain+' shared numeric mismatch '+c)
                else:require(a[c].tolist()==b[c].tolist(),domain+' shared category mismatch '+c)
        definitions=[('IBM','IBM_EXPANDED','Attrition',1470,237),('HR_Primary','HR_EXPANDED','Attrition_Primary',279,72),
            ('HR_A','HR_EXPANDED','Attrition_Sensitivity_A',295,88),('HR_B','HR_EXPANDED','Attrition_Sensitivity_B',311,104)]
        for name,role,target,n,pos in definitions:
            x=self.state[role];require(target in x,name+' target column missing')
            observed=x[target].ne('');y=pd.to_numeric(x.loc[observed,target],errors='raise')
            require(set(y.unique())=={0,1},name+' nonbinary eligible labels')
            require(len(y)==n and int(y.sum())==pos,name+f' target count mismatch observed n={len(y)}, positives={y.sum()}')
            ids=x.loc[observed,'Row_ID'].tolist();cohorts[name]={'ids':ids,'y':dict(zip(ids,y.astype(int).tolist())),'target':target,'role':role}
            # Strict target alignment is checked independently, by ID, not assumed.
            st=self.state['IBM_STRICT' if name=='IBM' else 'HR_STRICT'].set_index('Row_ID')
            sy=pd.to_numeric(st.loc[ids,target],errors='raise')
            require(sy.astype(int).tolist()==y.astype(int).tolist(),name+' Strict/Expanded label mismatch')
            stats.append({'Cohort':name,'Target':target,'N':n,'Positive':pos,'ID_Order_SHA256':digest(ids),'ID_Set_SHA256':digest(sorted(ids)),
                'ID_Label_SHA256':digest(sorted(cohorts[name]['y'].items()))})
        require(not set(cohorts['IBM']['ids']) & set(cohorts['HR_B']['ids']),'Cross-domain Row_ID collision')
        self.state['cohorts']=cohorts
        refs=[]
        for dom,co in [('IBM','IBM'),('HR','HR_B')]:
            x=self.state[cohorts[co]['role']].set_index('Row_ID');ids=cohorts[co]['ids']
            pay=pd.to_numeric(x.loc[ids,'Compensation_Raw_Monthly']).to_numpy(float)
            refs.append({'Domain':dom,'N':len(ids),'Row_IDs':ids,'Row_ID_Set_SHA256':digest(sorted(ids)),
                'Compensation_Values_SHA256':digest(pay.tolist()),'Formula':'(midrank-0.5)/N','Labels_In_Reference':False})
        private=self.save('memberships/Transductive_Reference_IDs.json',refs)
        summary=self.table('Cohort_Validation_Summary.csv',stats)
        return {'Cohorts':stats,'Summary':self.ref(summary),'Transductive_References':self.ref(private),'Predictive_Fits':0}

    def outer(self):
        import numpy as np
        rows=[]
        for role,pin in self.spec['Outer_Pins'].items():
            p=self.protect(pin['Path'],pin['SHA256']);rows.append({'Role':role,**self.ref(p),'Recorded_SHA256':pin['SHA256'],'Origin':self.spec['Phase15_Provenance']})
        paths={k:Path(v['Path']) for k,v in self.spec['Outer_Pins'].items()}
        receipt=json.loads(paths['Step4_Phase5_Fold_Freeze_Receipt.json'].read_text(encoding='utf-8-sig'))
        require(receipt['Status']=='FROZEN_VALIDATED_FOLDS','Original fold receipt not frozen/validated')
        for name,entry in receipt['Outputs'].items():
            require(name in paths,'Unpinned original fold output '+name)
            require(Path(entry['path'])==paths[name] and entry['sha256']==sha(paths[name]),'Receipt output path/hash conflict '+name)
        bindings=self.readcsv(paths['Step4_Fold_Input_Bindings.csv'])
        manifest=self.readcsv(paths['Step4_Outer_Fold_Manifest.csv'])
        for c in ['Cohort_Group','Row_ID','Repetition','Outer_Fold','Assignment_Role','Input_Hash','Outer_Seed','assignment_hash','Split_ID']:
            require(c in manifest,'Outer manifest lacks '+c)
        outer={};summary=[]
        for cohort in ['IBM','HR_Primary']:
            b=bindings[bindings.Input_ID.eq(cohort+'_Core')];require(len(b)==1,'Ambiguous original Core binding '+cohort)
            p=self.protect(b.iloc[0].Resolved_Path,b.iloc[0].SHA256)
            require(receipt['Source_Hashes'].get(str(p))==sha(p),'Core path/hash absent from frozen receipt '+str(p))
            core=self.readcsv(p);co=self.state['cohorts'][cohort]
            require(core.Row_ID.is_unique and set(core.Row_ID)==set(co['ids']),cohort+' Step4/Step5 eligible IDs differ')
            require({i:int(v) for i,v in zip(core.Row_ID,core.Attrition)}==co['y'],cohort+' original and current labels differ')
            part=manifest[manifest.Cohort_Group.eq(cohort)]
            require(set(part.Repetition)=={'1','2','3'} and set(part.Outer_Fold)=={'1','2','3','4','5'},'Outer repetition/fold schedule mismatch')
            for rep in [1,2,3]:
                validation=[]
                for fold in [1,2,3,4,5]:
                    q=part[part.Repetition.eq(str(rep)) & part.Outer_Fold.eq(str(fold))]
                    require(len(q)==len(core) and q.Row_ID.is_unique and set(q.Row_ID)==set(core.Row_ID),'Outer IDs incomplete '+cohort)
                    require(set(q.Assignment_Role)=={'TRAIN','TEST'},'Unexpected outer roles')
                    require(set(q.Input_Hash)=={sha(p)},'Outer historical input binding differs')
                    require(set(q.Outer_Seed)=={str(42+100*(rep-1))},'Original outer seed mismatch')
                    ah=digest(sorted(zip(q.Row_ID,q.Assignment_Role)))
                    require(set(q.assignment_hash)=={ah},'Original assignment hash mismatch')
                    train=set(q.loc[q.Assignment_Role.eq('TRAIN'),'Row_ID']);test=set(q.loc[q.Assignment_Role.eq('TEST'),'Row_ID'])
                    require(not train&test and train|test==set(co['ids']),'Outer overlap/coverage failure')
                    require(set(co['y'][i] for i in train)=={0,1} and set(co['y'][i] for i in test)=={0,1},'Outer class missing')
                    # Reuse original Core ordering; never regenerate outer assignments.
                    tr=[i for i in core.Row_ID if i in train];te=[i for i in core.Row_ID if i in test]
                    outer[(cohort,rep,fold)]={'train':tr,'test':te,'Split_ID':q.Split_ID.iloc[0],'manifest':str(paths['Step4_Outer_Fold_Manifest.csv'])}
                    validation+=te
                    summary.append({'Cohort':cohort,'Repetition':rep,'Fold':fold,'Train_N':len(tr),'Test_N':len(te),'Train_SHA256':digest(tr),'Test_SHA256':digest(te),'Original_Assignment_SHA256':ah})
                require(len(validation)==len(set(validation))==len(co['ids']),'Outer TEST coverage not exactly once')
        self.state['outer']=outer
        p=self.table('Outer_Manifest_Binding.csv',rows);s=self.table('Outer_Partition_Validation.csv',summary)
        return {'Pinned_Manifests_And_Receipt':self.ref(p),'Partition_Validation':self.ref(s),'Partitions':len(outer),'Regenerated_Outer_Folds':0}

    def matrix(self):
        ts=self.state['tables'];main=next(t for t in ts if t[0][0]=='ID' and len(t[0])==5)
        conditional=next(t for t in ts if t[0][0]=='Conditional fit ID')
        result=[]
        for values,is_cond in [(r,False) for r in main[1:]]+[(r,True) for r in conditional[1:]]:
            fid,direction,feat,proc,rel=values
            domain=direction.split(' → ')[0];co={'IBM':'IBM','HR Primary':'HR_Primary','HR A':'HR_A','HR B':'HR_B'}[domain]
            kind='transductive' if 'Transductive' in proc else 'raw' if 'Raw monthly' in proc else 'source_rank'
            columns=[r[1] for r in next(t for t in ts if t[0][0]=='Order')[1:]]
            if feat.startswith('Strict'):columns=columns[:4]
            if 'blind' in feat:columns=[c for c in columns if c not in ['Age','Sex_Gender']]
            if 'minus department+role' in feat:columns=[c for c in columns if c not in ['Department_Common','Job_Role_Position_Common']]
            if 'minus satisfaction+performance' in feat:columns=[c for c in columns if c not in ['Satisfaction_Common','Performance_Common']]
            if fid.startswith('C'):parent=['P01','P01','P02','P02','P03','P03','P04','P04'][int(fid[1:])-1]
            elif is_cond:parent=re.match(r'T\d+',rel).group()
            else:parent=''
            result.append({'Fit_ID':fid,'Procedure_ID':fid,'Cohort':co,'Feature_Configuration':feat,'Columns':columns,'Representation':kind,
                'Fixed_C_Parent':parent,'C_Rule':'REUSE_SELECTED_PARENT' if parent else 'FIXED_C_1' if fid.startswith('B') else 'SOURCE_ONLY_SEARCH',
                'Scope':'CONDITIONAL' if is_cond else 'FULL_SOURCE','Status':'CONDITIONAL_NOT_ACTIVATED' if is_cond else 'NOT_RUN','s':100,'Alternative_Offset':10000 if fid.startswith('Z') else 0})
        require(len(result)==38 and sum(r['Scope']=='FULL_SOURCE' for r in result)==30,'Plan full-source matrix count changed')
        for parent in ['P01','P02','P03','P04']:
            r=next(x for x in result if x['Fit_ID']==parent)
            for rep in [1,2,3]:
                for fold in [1,2,3,4,5]:result.append({**r,'Fit_ID':f'{parent}_r{rep}_f{fold}','Scope':'NESTED','Repetition':rep,'Outer_Fold':fold,'s':5*(rep-1)+(fold-1)})
        for fid,parent in [('RPT_P01','P01'),('RPT_P03','P03')]:
            r=next(x for x in result if x['Fit_ID']==parent);result.append({**r,'Fit_ID':fid,'Scope':'TECHNICAL_REPEAT','Status':'NOT_RUN'})
        require(len(result)==100 and len({r['Fit_ID'] for r in result})==100,'Expected 100 fitting roles including conditional and repeats')
        reuses=[]
        for t in ts:
            if t[0][0] in ['Evaluation ID','Reuse evaluation ID']:
                for r in t[1:]:reuses.append({'Evaluation_ID':r[0],'Parent_Fit_ID':r[1],'External_Cohort':r[2],
                    'Status':'CONDITIONAL_NOT_ACTIVATED' if int(r[0][1:])>=5 else 'NOT_RUN','New_Predictive_Fit':False})
        require(len(reuses)==12,'Expected twelve base/conditional reuse cells')
        self.state['roles']=result;self.state['reuses']=reuses
        p=self.save('Experiment_Matrix.json',{'Fitting_Roles':result,'Reuse_Cells':reuses,'Base_Full_Source':30,'Nested':60,'Conditional_Fits':8,'Technical_Repeats':2,
            'Base_External_Cells':34,'Triggered_External_Cells':50,'Bootstrap_Seed':542,'Bootstrap_Draws':2000,'Minimum_Valid_Draws':1900})
        return {'Matrix':self.ref(p),'Full_Source_Base':30,'Nested':60,'Conditional_Not_Activated':8,'Technical_Repeats_Not_Run':2,'Reuse_Cells':12}

    def memberships(self):
        import numpy as np
        from sklearn.model_selection import StratifiedKFold
        groups={};roles=self.state['roles'];all_records=[];scope_rows=[]
        for role in roles:
            co=self.state['cohorts'][role['Cohort']]
            outer=self.state['outer'].get((role['Cohort'],role.get('Repetition'),role.get('Outer_Fold')))
            ids=outer['train'] if outer else co['ids'];held=outer['test'] if outer else []
            key=(role['Cohort'],digest(ids),role['s'],role['Alternative_Offset'])
            if key not in groups:
                group='MG_'+digest(list(key))[:20];groups[key]=group;offset=role['Alternative_Offset'];s=role['s']
                parent_label=group+'__SOURCE';records=[]
                def split(layer,parent,ids,n,seed):
                    y=np.array([co['y'][i] for i in ids]);require(min(np.bincount(y,minlength=2))>=n,group+' '+layer+' insufficient class support')
                    pairs=list(StratifiedKFold(n_splits=n,shuffle=True,random_state=seed).split(np.zeros(len(ids)),y))
                    for j,(tr,va) in enumerate(pairs):
                        train=[ids[k] for k in tr];valid=[ids[k] for k in va];rid=group+'__'+layer+f'_k{j}'
                        records.append({'Membership_Group':group,'Split_ID':rid,'Layer':layer,'Parent_Split_ID':parent,'Cohort':role['Cohort'],
                            'Seed':seed,'Fold_Zero_Based':j,'N_Splits':n,'Parent_IDs':ids,'Train_IDs':train,'Validation_IDs':valid,
                            'Parent_Order_SHA256':digest(ids),'Train_Order_SHA256':digest(train),'Validation_Order_SHA256':digest(valid),
                            'Source_Held_Out_IDs':held,'Train_N':len(train),'Validation_N':len(valid)})
                    return pairs
                split('INNER',parent_label,ids,4,51000+s+offset)
                th=split('THRESHOLD',parent_label,ids,4,54000+s+offset)
                for k,(tr,va) in enumerate(th):split('THRESHOLD_CALIBRATION_'+str(k),group+'__THRESHOLD_k'+str(k),[ids[i] for i in tr],3,56000+10*s+k+offset)
                split('FINAL_CALIBRATION',parent_label,ids,3,57000+s+offset)
                require(len(records)==23,'Expected exactly 23 splits per membership group')
                all_records+=records
            group=groups[key];role['Membership_Group']=group
            scope_rows.append({'Fit_ID':role['Fit_ID'],'Procedure_ID':role['Procedure_ID'],'Membership_Group':group,'Cohort':role['Cohort'],'Scope':role['Scope'],
                'Source_Train_Order_SHA256':digest(ids),'Source_Held_Out_Order_SHA256':digest(held),'N_Train':len(ids),'N_Held_Out':len(held),
                'LR_Initialization_Seed':53000+role['s']+role['Alternative_Offset'],'Status':role['Status'],'Original_Outer_Split_ID':outer['Split_ID'] if outer else ''})
        # One compressed file avoids thousands of slow Drive operations. Full IDs stay outside review ZIP.
        raw=b''.join(json.dumps(r,sort_keys=True,separators=(',',':')).encode()+b'\n' for r in all_records)
        p=self.put(self.run/'memberships/Step5_All_Fit_Memberships.jsonl.gz',gzip.compress(raw,mtime=0))
        scope=self.table('memberships/Step5_Fit_Membership_Index.csv',scope_rows)
        summary=self.table('Membership_Split_Summary.csv',[{k:v for k,v in r.items() if k not in ['Parent_IDs','Train_IDs','Validation_IDs','Source_Held_Out_IDs']} for r in all_records])
        self.state.update(membership_records=all_records,membership_scope=scope_rows)
        return {'Memberships':self.ref(p),'Fit_Role_Index':self.ref(scope),'Summary':self.ref(summary),'Unique_Groups':len(groups),
            'Logical_Fit_Roles':len(scope_rows),'Splits':len(all_records),'Prepared_Conditional_Memberships_Activate_Analysis':False}

    def validate_memberships(self):
        import numpy as np
        from sklearn.model_selection import StratifiedKFold
        p=self.run/'memberships/Step5_All_Fit_Memberships.jsonl.gz'
        with gzip.open(p,'rt') as f:records=[json.loads(line) for line in f]
        require(records==self.state['membership_records'],'Saved membership readback differs')
        grouped={};split_lookup={r['Split_ID']:r for r in records};summaries=[]
        require(len(split_lookup)==len(records),'Duplicate Split_ID')
        for r in records:
            tr,va,pa=map(set,[r['Train_IDs'],r['Validation_IDs'],r['Parent_IDs']]);held=set(r['Source_Held_Out_IDs'])
            require(len(tr)==len(r['Train_IDs']) and len(va)==len(r['Validation_IDs']) and not tr&va and tr|va==pa,'Membership overlap/duplicates/coverage '+r['Split_ID'])
            require(not (tr|va)&held,'Original source holdout leaked into a new source-training membership')
            co=self.state['cohorts'][r['Cohort']];require(pa<=set(co['ids']),'Foreign/external employee in source membership')
            require(set(co['y'][i] for i in tr)=={0,1} and set(co['y'][i] for i in va)=={0,1},'Class absent '+r['Split_ID'])
            for field,ids in [('Parent_Order_SHA256',r['Parent_IDs']),('Train_Order_SHA256',r['Train_IDs']),('Validation_Order_SHA256',r['Validation_IDs'])]:require(r[field]==digest(ids),'Membership hash mismatch')
            if r['Layer'].startswith('THRESHOLD_CALIBRATION_'):
                parent=split_lookup[r['Parent_Split_ID']]
                require(r['Parent_IDs']==parent['Train_IDs'],'Nested calibration parent is not threshold TRAIN')
                require(not (tr|va)&set(parent['Validation_IDs']),'Threshold validation leaked into calibration')
            grouped.setdefault((r['Membership_Group'],r['Layer']),[]).append(r)
        for (group,layer),rows in grouped.items():
            parent=rows[0]['Parent_IDs'];co=self.state['cohorts'][rows[0]['Cohort']];y=[co['y'][i] for i in parent]
            n=rows[0]['N_Splits'];seed=rows[0]['Seed'];require(len(rows)==n,'Missing required split')
            seen=[]
            expected=list(StratifiedKFold(n_splits=n,shuffle=True,random_state=seed).split(np.zeros(len(parent)),y))
            for r,(tr,va) in zip(sorted(rows,key=lambda x:x['Fold_Zero_Based']),expected):
                require(r['Train_IDs']==[parent[i] for i in tr] and r['Validation_IDs']==[parent[i] for i in va],'Independent deterministic split replay differs')
                seen+=r['Validation_IDs']
            require(len(seen)==len(set(seen))==len(parent),'Validation coverage not once')
            summaries.append({'Group':group,'Layer':layer,'Splits':n,'Seed':seed,'Validated_N':len(parent),'Status':'PASS'})
        index=self.state['membership_scope'];require(len(index)==100 and len({r['Fit_ID'] for r in index})==100,'Membership role coverage failure')
        byfit={r['Fit_ID']:r for r in index}
        for role in self.state['roles']:
            if role['Fixed_C_Parent']:require(byfit[role['Fit_ID']]['Membership_Group']==byfit[role['Fixed_C_Parent']]['Membership_Group'],'Compensation changed parent memberships')
        for a,b in [('P01','P02'),('P03','P04'),('RPT_P01','P01'),('RPT_P03','P03')]:require(byfit[a]['Membership_Group']==byfit[b]['Membership_Group'],'Matched procedure/repeat membership changed')
        s=self.table('Membership_Independent_Validation.csv',summaries)
        return {'Validation':self.ref(s),'Validated_Splits':len(records),'Groups_And_Layers':len(summaries),'Predictive_Fits':0}

    def matrix_x(self,cohort,columns):
        import pandas as pd
        co=self.state['cohorts'][cohort];x=self.state[co['role']].set_index('Row_ID').loc[co['ids'],list(columns)].copy()
        if 'Marital_Status' in x:
            mapping=self.readcsv(self.spec['Pins']['Marital_Status_Mapping_Table_v1.csv']['Path'])
            domain='IBM' if cohort=='IBM' else 'HR';m=mapping[mapping['Source dataset'].eq(domain)]
            lookup=dict(zip(m['Source category'],m['Mapping B']))
            unknown=set(x.Marital_Status)-set(lookup)-{''};require(not unknown,'Unmapped marital categories '+str(unknown))
            x['Marital_Status']=x.Marital_Status.map(lambda v:lookup.get(v,''))
        return x
    def data_guards(self):
        import numpy as np,pandas as pd
        failures=[];summary=[];cache={}
        for role in self.state['roles']:
            key=(role['Cohort'],tuple(role['Columns']))
            if key not in cache:cache[key]=self.matrix_x(*key)
            x=cache[key];group=role['Membership_Group'];recs=[r for r in self.state['membership_records'] if r['Membership_Group']==group]
            # Calibration ensemble=False also fits a base estimator on each whole parent.
            subsets={digest(r['Train_IDs']):r['Train_IDs'] for r in recs}
            subsets.update({digest(r['Parent_IDs']):r['Parent_IDs'] for r in recs})
            for identity,ids in subsets.items():
                for col in role['Columns']:
                    vals=x.loc[ids,col];missing=vals.isna()|vals.eq('')
                    if missing.all():failures.append({'Fit_ID':role['Fit_ID'],'Membership_Group':group,'Train_ID_Order_SHA256':identity,'Predictor':col,'Failure':'Required predictor entirely missing before imputation'})
                    numeric=col in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']
                    if numeric:
                        try:
                            v=pd.to_numeric(vals.where(~missing,np.nan),errors='raise').to_numpy(float)
                            require(not np.isinf(v).any(),'Nonfinite numeric value')
                            if col=='Compensation_Raw_Monthly':require(np.isfinite(v).all() and len(v)>=2 and len(np.unique(v))>=2,'Invalid/degenerate compensation')
                        except Exception as exc:failures.append({'Fit_ID':role['Fit_ID'],'Train_ID_Order_SHA256':identity,'Predictor':col,'Failure':str(exc)})
                    elif vals.eq('__MISSING__').any():failures.append({'Fit_ID':role['Fit_ID'],'Train_ID_Order_SHA256':identity,'Predictor':col,'Failure':'Literal __MISSING__ token collision'})
            summary.append({'Fit_ID':role['Fit_ID'],'Membership_Group':group,'Unique_Training_Subsets':len(subsets),'Required_Columns':';'.join(role['Columns']),'Failure_Count':sum(r['Fit_ID']==role['Fit_ID'] for r in failures)})
            if len(summary)%10==0:print('Checked training guards:',len(summary),'of',len(self.state['roles']),flush=True)
        p=self.table('Actual_Training_Subset_Guards.csv',summary);f=self.table('Training_Data_Guard_Failures.csv',failures,fields=['Fit_ID','Membership_Group','Train_ID_Order_SHA256','Predictor','Failure'])
        require(not failures,'Required predictor/compensation failures: see '+str(f))
        self.state['matrix_cache']=cache
        return {'Training_Guards':self.ref(p),'Failures':self.ref(f),'Fit_Roles_Checked':len(summary),'Predictive_Fits':0,'No_Active_Input_Changed':True}

    def fixture_suite(self,kind):
        import numpy as np,pandas as pd
        from sklearn.base import clone
        from sklearn.exceptions import ConvergenceWarning
        from threadpoolctl import threadpool_limits
        global RANK_CLASS,FIT_TRACE
        RANK_CLASS=self.state['rank_module'].SourceTrainingRank;FIT_TRACE=[]
        tests=[]
        def case(name,fn):
            try:obs=fn();tests.append({'Test':name,'Status':'PASS','Observed':obs})
            except Exception as exc:tests.append({'Test':name,'Status':'FAIL','Failure_Reason':str(exc),'Traceback':traceback.format_exc()})
        def rejects(fn):
            try:fn()
            except (ValueError,TypeError):return True
            raise AssertionError('Invalid fixture was accepted')
        def equal(a,b):np.testing.assert_allclose(a,b,atol=1e-12,rtol=1e-12)
        x,y=synthetic_fixture();self.put(self.run/f'fixtures/{kind}_Synthetic_X.csv',x.to_csv(index=True,index_label='Synthetic_Row_ID').encode())
        self.save(f'fixtures/{kind}_Synthetic_y.json',y.tolist())
        if kind=='rank':
            case('verified_source_selftest',lambda:self.state['rank_module'].verify_isolation())
            def ties():
                a=RANK_CLASS().fit([10,10,20,40,40],['a','b','c','d','e'])
                expected=[0,.125,.3125,.5,.6875,.875,1]
                equal(a.transform([0,10,15,20,30,40,50]),expected)
                return {'Inputs':[0,10,15,20,30,40,50],'Observed':a.transform([0,10,15,20,30,40,50]).tolist(),'Tied_Endpoint_Ranks':[.125,.875]}
            case('ties_both_endpoints_interpolation_clipping',ties)
            def identities():
                for ids in [['a','a'],['a',''],['a',None],['a','nan'],['a']]:rejects(lambda:RANK_CLASS().fit([1,2],ids))
                return 'Duplicate, blank, missing and wrong-length training IDs rejected'
            case('training_identifier_rejection',identities)
            def adapter():
                a=PreparedFeatures(tuple(x.columns),'source_rank');b=clone(a);a.fit(x,y);before=a.rank_.state()
                require(not hasattr(b,'rank_'),'clone copied a fitted rank state')
                external=x.iloc[:5].copy();external.index=['SYN_EXT_'+str(i) for i in range(5)];external['Compensation_Raw_Monthly']=[1,1e12,900,800,750]
                a.transform(external);require(before==a.rank_.state(),'External covariates modified fitted source rank')
                poisoned=x.assign(Attrition=1);rejects(lambda:a.transform(poisoned))
                a2=clone(b).fit(x,1-y);require(a2.rank_.state()==before,'Labels changed fitted rank')
                return {'Fitted_Training_IDs_SHA256':digest(list(x.index)),'Rank_State_SHA256':digest(before),'Clone_Unfitted':True,'External_Labels_Excluded':True}
            case('adapter_clone_and_target_distribution_isolation',adapter)
            def transductive():
                refs=(('SYN_IBM_1',10.),('SYN_IBM_2',10.),('SYN_IBM_3',30.))
                vals=transductive_lookup(refs);equal([vals[i] for i,v in refs],[1/3,1/3,5/6])
                hr=(('SYN_HR_1',100.),('SYN_HR_2',200.));v=transductive_lookup(hr);equal(list(v.values()),[.25,.75])
                require(not set(vals)&set(v),'Separate domain references collided')
                require(vals['SYN_IBM_3']==5/6,'Transductive midpoint convention wrong')
                return {'IBM_Reference_N':3,'HR_Reference_N':2,'Separate_Reference_Values':[list(vals.values()),list(v.values())],'Formula':'(midrank-0.5)/N','Uses_Unlabeled_Validation_Covariates':True}
            case('transductive_exact_convention_separate_domain_populations',transductive)
        if kind=='preprocess':
            def missing():
                v=x.copy();v.loc[v.index[0],'Age']=np.nan;v.loc[v.index[1],'Sex_Gender']=''
                a=PreparedFeatures(tuple(v.columns)).fit(v,y);out=a.transform(v)
                require(np.isfinite(out.data if hasattr(out,'data') and not isinstance(out,np.ndarray) else out).all(),'Missingness resulted in nonfinite matrix')
                require('__MISSING__' in a.ct_.named_transformers_['categorical'].categories_[0],'Ordinary missing category token absent')
                for col in v.columns:
                    all_missing=v.copy();all_missing[col]=np.nan
                    rejects(lambda:PreparedFeatures(tuple(v.columns)).fit(all_missing,y))
                collision=v.copy();collision.loc[collision.index[0],'Sex_Gender']='__MISSING__'
                rejects(lambda:PreparedFeatures(tuple(v.columns)).fit(collision,y))
                return {'Partial_Missing_Accepted':True,'All_Missing_Columns_Rejected':list(v.columns),'Token_Collision_Rejected':True,'Transformed_Shape':out.shape}
            case('partial_missing_and_all_required_predictor_stop_rules',missing)
            def numerical():
                for bad in [np.nan,np.inf,-np.inf,'bad','']:
                    v=x.copy();v['Compensation_Raw_Monthly']=v.Compensation_Raw_Monthly.astype(object);v.loc[v.index[0],'Compensation_Raw_Monthly']=bad
                    rejects(lambda:PreparedFeatures(tuple(v.columns)).fit(v,y))
                v=x.copy();v['Compensation_Raw_Monthly']=1;rejects(lambda:PreparedFeatures(tuple(v.columns)).fit(v,y))
                v=x.copy();v.loc[v.index[0],'Age']=np.inf;rejects(lambda:PreparedFeatures(tuple(v.columns)).fit(v,y))
                return 'Invalid compensation is never imputed; other nonmissing nonfinite numeric values stop'
            case('invalid_numerical_and_degenerate_compensation_stop',numerical)
            def states():
                v=x.copy();v['Age']=35.;a=PreparedFeatures(tuple(v.columns)).fit(v,y)
                sc=a.ct_.named_transformers_['numeric'].named_steps['scale'];require(sc.scale_[0]==1,'Constant numeric column was dropped or wrong scale')
                state=a.state();ext=v.iloc[:4].copy();ext['Age']=1e6;ext['Sex_Gender']='UNSEEN_VALID_CATEGORY';a.transform(ext)
                require(a.state()==state,'External transform changed medians/scale/vocabulary')
                require('UNSEEN_VALID_CATEGORY' not in str(a.ct_.named_transformers_['categorical'].categories_),'External vocabulary leaked')
                require(a.ct_.named_transformers_['categorical'].handle_unknown=='ignore','Unknown categories do not ignore')
                require(a.ct_.named_transformers_['categorical'].sparse_output is True,'OHE sparse output setting wrong')
                block=a.ct_.named_transformers_['categorical'].transform(a.clean(ext,False)[a.cat_]);require((block[:,:2].toarray()==0).all(),'Unknown category not all-zero sex/gender block')
                wrong=v[list(reversed(v.columns))];rejects(lambda:a.transform(wrong))
                return {'Numeric_Order':a.num_,'Categorical_Order':a.cat_,'Training_State':state,'Constant_Scale':float(sc.scale_[0]),'Unknown_Categories':4}
            case('source_only_medians_scaler_vocabulary_order_and_unknown_encoding',states)
            def branches():
                for features in [list(x.columns)[:4],list(x.columns),['Marital_Status','Compensation_Raw_Monthly']]:
                    for rep in ['source_rank','raw','transductive']:
                        v=x[features];refs=tuple(zip(v.index,v.Compensation_Raw_Monthly)) if rep=='transductive' else ()
                        a=clone(PreparedFeatures(tuple(features),rep,refs)).fit(v,y);out=a.transform(v)
                        require(out.shape[0]==len(v) and out.shape[1]>0,'Branch transform failed')
                return 'Strict, Expanded and Strict blind × all three compensation representations clone and transform'
            case('representation_and_feature_branch_compatibility',branches)
        if kind=='calibration':
            def nested():
                from sklearn.calibration import CalibratedClassifierCV
                from sklearn.model_selection import StratifiedKFold
                from sklearn.metrics import matthews_corrcoef
                FIT_TRACE.clear();cv4=list(StratifiedKFold(4,shuffle=True,random_state=54100).split(x,y));oof=np.full(len(x),np.nan);expected=[];counts=np.zeros(len(x),int)
                for k,(tr,va) in enumerate(cv4):
                    xt=x.iloc[tr];yt=y[tr];cv3=list(StratifiedKFold(3,shuffle=True,random_state=57000+k).split(xt,yt))
                    expected += [tuple(xt.index[a]) for a,b in cv3]+[tuple(xt.index)]
                    model=CalibratedClassifierCV(estimator=make_lr_pipeline(tuple(x.columns),1,53100),method='sigmoid',cv=cv3,ensemble=False,n_jobs=1)
                    fit_synthetic_only(model,xt,yt);oof[va]=model.predict_proba(x.iloc[va])[:,1];counts[va]+=1
                require(np.isfinite(oof).all() and (counts==1).all(),'Threshold OOF invalid/incomplete')
                threshold=choose_threshold(y,oof)
                cv3=list(StratifiedKFold(3,shuffle=True,random_state=57100).split(x,y))
                expected += [tuple(x.index[a]) for a,b in cv3]+[tuple(x.index)]
                final=CalibratedClassifierCV(estimator=make_lr_pipeline(tuple(x.columns),1,53100),method='sigmoid',cv=cv3,ensemble=False,n_jobs=1)
                fit_synthetic_only(final,x,y)
                require([tuple(v['Train_IDs']) for v in FIT_TRACE]==expected,'Actual estimator-fit memberships do not match nested calibration schedule')
                probs=final.predict_proba(x);require(probs.shape==(len(x),2) and np.isfinite(probs).all() and (probs>=0).all() and (probs<=1).all(),'Invalid calibrated probabilities')
                require(np.allclose(probs.sum(axis=1),1),'Probability rows do not sum to one')
                state=final.calibrated_classifiers_[0].estimator.named_steps['preprocess'].state()
                ext=x.iloc[:7].copy();ext.index=['SYN_EXTERNAL_'+str(i) for i in range(7)];ext['Age']=99;ext['Compensation_Raw_Monthly']=1e9
                final.predict_proba(ext);require(state==final.calibrated_classifiers_[0].estimator.named_steps['preprocess'].state(),'External scoring mutated final state')
                raw=final.calibrated_classifiers_[0].estimator.predict_proba(x)[:,1]
                require(np.isfinite(raw).all(),'Raw diagnostic stream missing')
                import joblib
                b=io.BytesIO();joblib.dump(final,b);b.seek(0);restored=joblib.load(b);equal(restored.predict_proba(x),probs)
                trace=self.save('fixtures/Actual_Synthetic_Calibration_Fit_Trace.json',FIT_TRACE)
                return {'Base_Estimator_Fit_Count':len(FIT_TRACE),'Expected_Base_Fits':20,'Trace':self.ref(trace),'Threshold':threshold,
                    'OOF_MCC':float(matthews_corrcoef(y,oof>=threshold)),'Calibration':'sigmoid ensemble=False explicit 3-fold indices','Raw_Stream_Available':True,'Serialization_Readback':True}
            case('full_threshold_and_final_calibration_pipeline_fit_containment',nested)
        if kind=='selection':
            def ties():
                require(choose_c([(.1,[.5]*4,True),(1,[.5+5e-13]*4,True)])==.1,'C tie does not prefer smaller C')
                require(choose_c([(.1,[.5]*4,False),(1,[.4]*4,True)])==1,'Convergence warning candidate not rejected')
                rejects(lambda:choose_c([(1,[.4]*3,True)]));rejects(lambda:choose_c([(1,[.4]*4,False)]))
                t=choose_threshold(np.array([0,1,0,1]),np.ones(4)*.5)
                require(t==np.nextafter(1.,np.inf),'Threshold tie must choose highest all-negative sentinel')
                return {'Smaller_C_Within_1e12':True,'Incomplete_Or_No_Eligible_Search_Stops':True,'MCC_Tied_Cutoff':t}
            case('source_AP_C_and_MCC_cutoff_rules',ties)
            def convergence():
                from sklearn.linear_model import LogisticRegression
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always');m=LogisticRegression(C=1e12,max_iter=1,solver='lbfgs')
                    fit_synthetic_only(m,np.asarray(x[['Age','Compensation_Raw_Monthly']]),y,synthetic_array=True)
                eligible=not any(issubclass(w.category,ConvergenceWarning) for w in caught)
                require(not eligible,'Synthetic convergence-warning fixture did not produce a warning; do not claim rejection tested')
                return {'Eligible':eligible,'Warnings':[str(w.message) for w in caught],'Fixture_Only_Max_Iter':1,'Production_Max_Iter_Unchanged':5000}
            case('actual_convergence_warning_capture_and_candidate_ineligibility',convergence)
            def fixed():
                require(self.spec['IBM_C_Grid']==[.001,.01,.1,1,10] and self.spec['HR_C_Grid']==[.001,.01,.1,1],'Grid altered')
                for c in [.001,.01,.1,1,10]:
                    for rep in ['source_rank','raw','transductive']:
                        m=make_lr_pipeline(tuple(x.columns),c,53100,rep,tuple(zip(x.index,x.Compensation_Raw_Monthly)))
                        lr=m.named_steps['lr'];require(lr.C==c and lr.max_iter==5000 and lr.solver=='lbfgs' and lr.class_weight is None and lr.penalty=='l2' and lr.tol==1e-4 and lr.fit_intercept is True,'Production LR settings differ')
                return {'Fixed_C_Reused_Without_New_Search':True,'IBM_Grid':self.spec['IBM_C_Grid'],'HR_Grid':self.spec['HR_C_Grid'],'Fit_Count':0}
            case('exact_production_settings_and_compensation_C_reuse',fixed)
        with threadpool_limits(limits=1):
            # Tests above execute as case() is called. Thread control is also set by the caller.
            pass
        p=self.save('fixtures/'+kind+'_Compatibility_Results.json',tests)
        failed=[r['Test'] for r in tests if r['Status']!='PASS'];require(tests and not failed,'Fixture failures: '+', '.join(failed)+'; evidence '+str(p))
        return {'Suite':kind,'Tests_Executed':len(tests),'Results':self.ref(p),'Data_Origin':'SYNTHETIC_ONLY','Substantive_Model_Fits':0}

    def registers(self):
        ts=self.state['tables'];planhash=sha(self.plan);history=[];crosswalk=[];outputs={}
        def emit(logical,rows):
            old=self.project/'02_transfer_governance'/logical
            current=self.run/'registers'/logical.replace('_v1.csv','_v5_D0.csv')
            previous=''
            if old.is_file():
                self.protect(old);previous=sha(old);prior=self.put(self.run/'registers/preserved_existing'/logical,old.read_bytes())
                prior_rows=self.readcsv(old);history.append({'Logical_Register':logical,'Existing_Status':'PRESERVED_EXISTING','Path':str(old),'SHA256':previous,'Rows':len(prior_rows),'Copy':str(prior)})
            else:history.append({'Logical_Register':logical,'Existing_Status':'MISSING_CREATED_SUCCESSOR','Path':str(old),'SHA256':'','Rows':0,'Copy':''})
            rows=[{**r,'Selected_Plan_SHA256':planhash,'Selected_Plan_Path':str(self.plan),'Prior_Register_Path':str(old) if previous else '',
                'Prior_Register_SHA256':previous,'D0_Run_ID':self.run.name} for r in rows]
            p=self.table(str(current.relative_to(self.run)),rows);outputs[logical]=self.ref(p)
            crosswalk.append({'Logical_Required_Register':logical,'Exact_Active_Successor_Path':str(p),'Observed_SHA256':sha(p),'Previous_Register_SHA256':previous,
                'Authority':'Exact v5 selected plan and explicit D0 request; previous records preserved, not overwritten','Execution_State':'PRETRAINING_ONLY'})
        experiments=[]
        for r in self.state['roles']:
            experiments.append({k:json.dumps(v) if isinstance(v,list) else v for k,v in r.items()})
        experiments += [{'Fit_ID':r['Evaluation_ID'],'Procedure_ID':r['Parent_Fit_ID'],'Scope':'REUSE_EVALUATION','Status':r['Status'],'New_Predictive_Fit':False,'External_Cohort':r['External_Cohort']} for r in self.state['reuses']]
        emit('Step5_Experiment_Register_v1.csv',experiments)
        pins=[{'Input_Role':k,'Path':v['Path'],'Recorded_SHA256':v['SHA256'],'Observed_SHA256':sha(v['Path']),'Identity_Status':'MATCH','Origin':v['Origin']} for k,v in self.spec['Pins'].items()]
        pins += [{'Input_Role':k,'Path':v['Path'],'Recorded_SHA256':v['SHA256'],'Observed_SHA256':sha(v['Path']),'Identity_Status':'MATCH','Origin':self.spec['Phase15_Provenance']} for k,v in self.spec['Outer_Pins'].items()]
        emit('Step5_Input_Artifact_Manifest_v1.csv',pins)
        ft=next(t for t in ts if t[0][0]=='Order');emit('Step5_Transfer_Feature_Register_v1.csv',[dict(zip(ft[0],r)) for r in ft[1:]])
        comp=next(t for t in ts if t[0][0]=='Representation' and t[0][1]=='Exact definition')
        emit('Step5_Compensation_Transformation_Register_v1.csv',[{**dict(zip(comp[0],r)),'Compensation_C_Rule':'Reuse selected source-rank parent C, folds and seeds','Implementation_Code_SHA256':self.spec['Pins']['RANK_CODE']['SHA256']} for r in comp[1:]])
        emit('Step5_Target_Register_v1.csv',[{'Cohort':k,'Target':v['target'],'Source_Role':v['role'],'Eligible_N':len(v['ids']),'Positive_N':sum(v['y'].values()),
            'Eligible_ID_Set_SHA256':digest(sorted(v['ids'])),'Target_ID_Label_SHA256':digest(sorted(v['y'].items())),'Missing_Label_Rule':'Ineligible; never imputed'} for k,v in self.state['cohorts'].items()])
        seeds=[]
        for role in self.state['roles']:
            s=role['s'];off=role['Alternative_Offset']
            for component,seed in [('INNER',51000+s+off),('LR_INITIALIZATION',53000+s+off),('THRESHOLD',54000+s+off),('FINAL_CALIBRATION',57000+s+off)]+[(f'THRESHOLD_CALIBRATION_{k}',56000+10*s+k+off) for k in range(4)]:
                seeds.append({'Fit_ID':role['Fit_ID'],'Membership_Group':role['Membership_Group'],'Component':component,'Seed':seed,'s':s,'Alternative_Offset':off,'Membership_File':str(self.run/'memberships/Step5_All_Fit_Memberships.jsonl.gz'),
                    'Membership_File_SHA256':sha(self.run/'memberships/Step5_All_Fit_Memberships.jsonl.gz'),'Status':'MEMBERSHIP_VALIDATED_FITTING_NOT_RUN'})
        seeds.append({'Fit_ID':'SHARED_BOOTSTRAP','Component':'EXTERNAL_EMPLOYEE_BOOTSTRAP','Seed':542,'Status':'SELECTED_DRAWS_NOT_RUN'})
        emit('Step5_Random_Seed_Register_v1.csv',seeds)
        emit('Step5_Change_and_Deviation_Register_v1.csv',[{'Change_ID':self.run.name,'Date_UTC':self.now(),'Change':'D0 run-specific environment, manifests, membership and synthetic compatibility evidence',
            'Methods_Changed':False,'Original_Folds_Changed':False,'Substantive_Model_Fits':0,'Plan_Frozen':False,'C5_Activated':False,'Register_Policy':'Run-specific successors; original registers retained'}])
        p=self.table('Required_Register_Coverage.csv',history);c=self.table('Register_Version_Crosswalk.csv',crosswalk)
        require(len(outputs)==7,'Seven required CSV register roles not present')
        for item in outputs.values():require(sha(item['Path'])==item['SHA256'],'Register saved bytes differ')
        self.state['registers']=outputs
        config=self.save('Step5_Model_Configuration.json',{'Plan':self.ref(self.plan),'LR':{'penalty':'l2','solver':'lbfgs','max_iter':5000,'class_weight':None,'tol':1e-4,'fit_intercept':True},
            'C_Grids':{'IBM':self.spec['IBM_C_Grid'],'HR':self.spec['HR_C_Grid']},'Calibration':{'method':'sigmoid','ensemble':False,'folds':3},'Threshold':{'folds':4,'criterion':'MCC','comparison':'>=','ties':'higher cutoff'},
            'C5':{'AP':.02,'Brier':.01,'Supported_Sex_Gender_TPR_Disparity':.05,'Status':'NOT_EVALUATED'},'Membership_Index':self.ref(self.run/'memberships/Step5_Fit_Membership_Index.csv'),
            'Register_Crosswalk':self.ref(c),'Environment':self.ref(self.run/'environment/Actual_Environment.json'),'n_jobs':1,'threadpool_limit':1,'Substantive_Fits_Authorized':False})
        return {'Required_Registers':outputs,'Missing_And_Preserved_Register_Coverage':self.ref(p),'Version_Crosswalk':self.ref(c),'Configuration':self.ref(config)}

    def preservation(self):
        changes=[]
        for p,h in self.protected.items():
            if not Path(p).is_file() or sha(p)!=h:changes.append({'Path':p,'Expected':h,'Observed':sha(p) if Path(p).is_file() else 'MISSING'})
        require(not changes,'Original evidence changed during D0: '+json.dumps(changes))
        require(all(md.version(k)==v for k,v in self.state['package_versions'].items()),'Runtime packages changed after pinning')
        p=self.save('Consumed_Original_Identities.json',self.protected)
        return {'Unchanged_Original_Files':len(self.protected),'Identity_Record':self.ref(p),'Original_Folds_Recreated':False,'Corrected_Inputs_Rewritten':False,'Package_Versions_Unchanged':True}

    def integrity(self):
        require(all(self.results.get(cid,{}).get('Status')=='PASS' for cid,_ in CHECKS if cid!='D0_EVIDENCE_INTEGRITY'),'One or more required checks not PASS; integrity gate cannot release D0')
        checked=[]
        def walk(x):
            if isinstance(x,dict):
                if set(['Path','SHA256'])<=set(x):
                    require(Path(x['Path']).is_file() and sha(x['Path'])==x['SHA256'],'Supporting evidence missing/changed: '+x['Path']);checked.append(x)
                for v in x.values():walk(v)
            elif isinstance(x,list):
                for v in x:walk(v)
        for cid,r in self.results.items():
            require(sha(r['Evidence_File'])==r['Evidence_SHA256'],'Check result changed '+cid);walk(r['Observed'])
        report=self.readcsv(self.run/'Step5_Verification_Report.csv')
        require(len(report)==len(CHECKS)+len(LATER) and report.Check_ID.is_unique,'Verification report incomplete/duplicated')
        require(report[report.Domain.eq('LATER_MODELING_OR_FINAL')].Status.eq('NOT_RUN').all(),'Later checks marked executed')
        return {'Evidence_References_Read_Back':len(checked),'Mandatory_Check_IDs':[i for i,_ in CHECKS],'Later_Checks_Separate_And_Not_Run':True}

    def finish(self):
        if hasattr(self,'_finished'):
            summary,zpath=self._finished
            print('D0:',summary['D0_Status'],'Report:',self.run/'Step5_Verification_Report.csv','Review ZIP:',zpath)
            return summary,zpath
        self.flush()
        # Final status uses the fixed mandatory register, never a filtered subset of successful checks.
        statuses={cid:self.results.get(cid,{}).get('Status','NOT_RUN') for cid,_ in CHECKS}
        passed=all(v=='PASS' for v in statuses.values()) and len(statuses)==len(CHECKS)
        if self.fixture_mode:passed=False # local tests can never issue an actual Colab release
        summary={'D0_Status':'PASS' if passed else 'BLOCKED','Run_Folder':str(self.run),'Plan_Exact_Origin':self.spec['Plan_Origin'],'Plan_SHA256':sha(self.plan),
            'Mandatory_Checks':statuses,'Remaining_Blockers':[{k:v} for k,v in statuses.items() if v!='PASS'],
            'Later_Modeling_And_Final_Checks':{k:'NOT_RUN' for k,v in LATER},'Substantive_Model_Fits':0,'Formal_Freeze':False,
            'D0_Report_Review':'REQUIRED_NOT_RECORDED','Next_After_Reviewed_D0_PASS':'IBM → HR Primary Strict LR prototype P01 only',
            'Remaining_Experiments':'BLOCKED until prototype technical checks pass','Report':self.ref(self.run/'Step5_Verification_Report.csv'),
            'Runtime_Origin':'LOCAL_SYNTHETIC_TEST' if self.fixture_mode else 'ACTUAL_GOOGLE_COLAB'}
        self.save('D0_Release_Summary.json',summary)
        # Memberships contain anonymous employee IDs and remain on Drive, outside the compact review ZIP.
        selected=[]
        for p in self.run.rglob('*'):
            if p.is_file() and 'memberships' not in p.relative_to(self.run).parts and 'preserved_existing' not in p.relative_to(self.run).parts:selected.append(p)
        manifest=[{'Relative_Path':str(p.relative_to(self.run)).replace('\\','/'),'SHA256':sha(p),'Bytes':p.stat().st_size} for p in selected]
        self.save('Review_Manifest.json',{'Members':manifest,'Excluded':'Employee inputs and private membership Row_ID files; exact paths/hashes in reports','Circular_Hashes':False})
        selected.append(self.run/'Review_Manifest.json')
        zpath=self.run/(self.run.name+'_Review.zip')
        with zipfile.ZipFile(zpath,'x',zipfile.ZIP_DEFLATED) as z:
            for p in selected:z.write(p,str(p.relative_to(self.run)))
        with zipfile.ZipFile(zpath) as z:
            require(z.testzip() is None,'Review ZIP failed CRC')
            for r in manifest:require(hashlib.sha256(z.read(r['Relative_Path'])).hexdigest()==r['SHA256'],'Review ZIP member hash differs')
        self.save('Review_ZIP_SHA256.json',{'Path':str(zpath),'SHA256':sha(zpath),'Member_Manifest':self.ref(self.run/'Review_Manifest.json'),
            'Observed_ZIP_CRC':'PASS','Observed_Member_Hash_Reverification':'PASS','Member_Count':len(selected),'Verified_At_UTC':self.now()})
        print('\nMANDATORY PRETRAINING CHECKS')
        for cid,title in CHECKS:print(statuses[cid].ljust(9),cid,'—',title)
        print('\nD0:',summary['D0_Status'],'(LOCAL TEST ONLY)' if self.fixture_mode else '')
        print('LATER CHECKS: ALL NOT_RUN. No substantive model fitting launched.')
        print('Review the D0 report. Only after reviewed D0 PASS: execute P01 IBM → HR Primary Strict LR prototype.')
        print('Remaining experiments stay blocked until prototype technical checks PASS.')
        print('RUN:',self.run,'\nREPORT:',self.run/'Step5_Verification_Report.csv','\nREVIEW ZIP:',zpath,'\nZIP SHA256:',sha(zpath))
        self._finished=(summary,zpath)
        return summary,zpath

# Production-compatible preprocessing. Actual fitting below is called only on SYN_ fixtures in D0.
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.base import BaseEstimator,TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler,OneHotEncoder
from sklearn.linear_model import LogisticRegression
RANK_CLASS=None
FIT_TRACE=[]
NUMERIC_ORDER=['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']
CAT_ORDER=['Sex_Gender','Marital_Status','Department_Common','Job_Role_Position_Common']

def transductive_lookup(reference):
    ids=[i for i,v in reference];v=np.array([v for i,v in reference],float)
    require(len(ids)==len(set(ids)) and len(v)>1 and np.isfinite(v).all(),'Invalid transductive reference')
    ranks=pd.Series(v).rank(method='average').to_numpy()
    return dict(zip(ids,((ranks-.5)/len(v)).tolist()))

class PreparedFeatures(TransformerMixin,BaseEstimator):
    def __init__(self,columns,representation='source_rank',reference=()):
        self.columns=columns;self.representation=representation;self.reference=reference
    def clean(self,X,training):
        require(isinstance(X,pd.DataFrame),'A DataFrame indexed by verified Row_ID is required')
        require(list(X.columns)==list(self.columns),'Feature schema/order mismatch or target/identifier column in X')
        require(X.index.is_unique and not X.index.isna().any() and all(str(v).strip() for v in X.index),'Invalid or duplicate training identifiers')
        out=X.copy()
        for c in self.columns:
            missing=out[c].isna()|out[c].eq('')
            if training:require(not missing.all(),'Required predictor entirely missing; STOP predictor='+c+' fit IDs SHA256='+digest(list(X.index)))
            if c in NUMERIC_ORDER:
                out[c]=pd.to_numeric(out[c].where(~missing,np.nan),errors='raise')
                require(not np.isinf(out[c].to_numpy(float)).any(),'Nonfinite numeric predictor '+c)
                if c=='Compensation_Raw_Monthly':require(np.isfinite(out[c].to_numpy(float)).all(),'Invalid compensation; no imputation allowed')
            else:
                require(not out[c].eq('__MISSING__').any(),'Literal __MISSING__ collision '+c)
                out[c]=out[c].where(~missing,'__MISSING__').astype(str)
        return out
    def represent(self,x):
        out=x.copy()
        if self.representation=='source_rank':out['Compensation_Raw_Monthly']=self.rank_.transform(x.Compensation_Raw_Monthly)
        elif self.representation=='transductive':
            require(set(x.index)<=set(self.reference_map_),'Row_ID absent from complete unlabeled domain reference')
            expected=dict(self.reference)
            require(all(float(x.loc[i,'Compensation_Raw_Monthly'])==float(expected[i]) for i in x.index),'Reference compensation mismatch')
            out['Compensation_Raw_Monthly']=[self.reference_map_[i] for i in x.index]
        else:require(self.representation=='raw','Unknown compensation representation')
        name={'source_rank':'Compensation_Source_Rank','transductive':'Compensation_Within_Domain_Percentile','raw':'Compensation_Raw_Monthly'}[self.representation]
        return out.rename(columns={'Compensation_Raw_Monthly':name})
    def fit(self,X,y=None):
        x=self.clean(X,True)
        if self.representation=='source_rank':
            require(RANK_CLASS is not None,'Hash-verified rank implementation not bound')
            self.rank_=RANK_CLASS().fit(x.Compensation_Raw_Monthly,list(x.index))
        elif self.representation=='transductive':self.reference_map_=transductive_lookup(self.reference)
        x=self.represent(x)
        comp_name={'source_rank':'Compensation_Source_Rank','transductive':'Compensation_Within_Domain_Percentile','raw':'Compensation_Raw_Monthly'}[self.representation]
        self.model_columns_=[comp_name if c=='Compensation_Raw_Monthly' else c for c in self.columns]
        self.num_=[comp_name if c=='Compensation_Raw_Monthly' else c for c in NUMERIC_ORDER if c in self.columns]
        self.cat_=[c for c in CAT_ORDER if c in self.columns]
        self.ct_=ColumnTransformer([('numeric',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler(with_mean=True,with_std=True))]),self.num_),
            ('categorical',OneHotEncoder(handle_unknown='ignore',sparse_output=True,drop=None,categories='auto'),self.cat_)],remainder='drop',sparse_threshold=1.)
        self.ct_.fit(x);self.train_ids_=list(X.index)
        FIT_TRACE.append({'Train_IDs':list(X.index),'Train_Order_SHA256':digest(list(X.index)),'Representation':self.representation,'State_SHA256':digest(self.state())})
        return self
    def transform(self,X):return self.ct_.transform(self.represent(self.clean(X,False)))
    def state(self):
        numeric=self.ct_.named_transformers_['numeric'];cat=self.ct_.named_transformers_['categorical']
        return {'Canonical_Input_Columns':list(self.columns),'Model_Columns':self.model_columns_,'Numeric_Order':self.num_,'Categorical_Order':self.cat_,
            'Medians':numeric.named_steps['impute'].statistics_.tolist() if self.num_ else [],'Mean':numeric.named_steps['scale'].mean_.tolist() if self.num_ else [],
            'Scale':numeric.named_steps['scale'].scale_.tolist() if self.num_ else [],'Categories':[v.tolist() for v in cat.categories_] if self.cat_ else [],
            'Rank':self.rank_.state() if self.representation=='source_rank' else None,'Representation':self.representation}

def make_lr_pipeline(columns,C,seed,representation='source_rank',reference=()):
    return Pipeline([('preprocess',PreparedFeatures(columns,representation,reference)),('lr',LogisticRegression(C=C,penalty='l2',solver='lbfgs',max_iter=5000,
        class_weight=None,tol=1e-4,fit_intercept=True,random_state=seed))])
def fit_synthetic_only(model,X,y,synthetic_array=False):
    require((synthetic_array and len(X)==80) or (isinstance(X,pd.DataFrame) and all(str(i).startswith('SYN_') for i in X.index)),'D0 prohibits predictive fitting on employee data')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always');model.fit(X,y)
    # Preserve warnings while allowing the caller's convergence fixture to observe them.
    for w in caught:warnings.warn(str(w.message),w.category)
    return model
def synthetic_fixture():
    rng=np.random.default_rng(314159);n=80
    x=pd.DataFrame({'Age':rng.integers(20,60,n).astype(float),'Sex_Gender':np.where(np.arange(n)%2,'F','M'),
        'Marital_Status':np.where(np.arange(n)%3,'Not currently partnered','Partnered'),'Compensation_Raw_Monthly':rng.integers(10,80,n).astype(float)*100,
        'Department_Common':np.where(np.arange(n)%2,'Technical/R&D','Production/operations'),'Job_Role_Position_Common':np.where(np.arange(n)%3,'IT or data','Production or operations'),
        'Satisfaction_Common':rng.choice([0.,1/3,2/3,1.],n),'Performance_Common':rng.choice([0.,1.],n)},index=['SYN_EMP_'+str(i) for i in range(n)])
    return x,np.tile([0,1],n//2)
def choose_c(rows):
    require(rows and all(len(v)==4 for c,v,eligible in rows),'Incomplete intended four-fold search')
    eligible=[(float(c),float(np.mean(v))) for c,v,ok in rows if ok and np.isfinite(v).all()]
    require(eligible,'No eligible converged C candidate; stop for dated optimization amendment')
    best=max(v for c,v in eligible);return min(c for c,v in eligible if abs(v-best)<=1e-12)
def choose_threshold(y,p):
    from sklearn.metrics import matthews_corrcoef
    require(np.isfinite(p).all() and set(np.unique(y))=={0,1},'Invalid source OOF scores')
    candidates=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)])
    scores=[float(matthews_corrcoef(y,p>=t)) for t in candidates];best=max(scores)
    return float(max(t for t,m in zip(candidates,scores) if abs(m-best)<=1e-12))
