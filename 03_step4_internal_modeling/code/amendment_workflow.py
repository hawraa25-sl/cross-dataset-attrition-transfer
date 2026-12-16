"""Versioned amendment and Step5 preparation. Never imports modeling code or fits models."""
from pathlib import Path
from datetime import datetime, timezone
from html import escape
import hashlib, importlib.util, json, platform, re, shutil, uuid, zipfile
import numpy as np
import pandas as pd

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def load(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def read(p): return pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig').astype(object)
def put(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
def save(p,x): put(p,(json.dumps(x,indent=2,ensure_ascii=False,default=str,allow_nan=False)+'\n').encode('utf-8'))
def csv(p,t): put(p,t.to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))
def inside(root,rel):
    q=(Path(root)/rel).resolve();need(q.is_relative_to(Path(root).resolve()),'Unsafe relative path: '+str(rel));return q
def module(path,name):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

class Work:
    def __init__(self,c,out):
        self.c=c;self.out=Path(out);self.out.mkdir(parents=True,exist_ok=False);self.used={};self.checks=[];self.base=Path(c['PACKAGE_DIR'])
        need(c['ALLOW_MODEL_TRAINING'] is False,'Training must remain disabled')
        save(self.out/'Configuration.json',c)
        save(self.out/'Current_Verification_Environment.json',{'Python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'Purpose':'CURRENT_DOCUMENTATION_AND_VERIFICATION_NOT_HISTORICAL_TRAINING'})
        for name,h in c['DELIVERY_SOURCES'].items():
            p=Path(__file__).parent/name;self.bind(p,h);put(self.out/'Executed_Source'/name,p.read_bytes())
    def bind(self,p,h):
        p=Path(p);need(re.fullmatch('[0-9a-f]{64}',str(h)) is not None,'Full SHA256 required: '+str(p))
        if not p.is_file():raise FileNotFoundError('Missing exact evidence: '+str(p))
        # Never trust a cached digest after the file changes.
        key=str(p);stat=p.stat();cached=self.used.get(key)
        if not cached or cached['Bytes']!=stat.st_size or cached['Mtime_NS']!=stat.st_mtime_ns:
            need(sha(p)==h,'SHA256 mismatch: '+key)
            if len(self.used)%250==249:print('EVIDENCE IDENTITIES RECHECKED:',len(self.used)+1,flush=True)
        else:need(cached['SHA256']==h,'Conflicting recorded identities: '+key)
        self.used[key]={'SHA256':h,'Bytes':stat.st_size,'Mtime_NS':stat.st_mtime_ns};return p
    def sealed(self,root,name='Final_Seal.json'):
        root=Path(root);seal=load(root/name)
        for rel,h in seal['Files'].items():self.bind(inside(root,rel),h)
        return seal
    def check(self,key,fn,scope='STEP4',critical='CRITICAL'):
        try:detail=fn();status='PASS'
        except FileNotFoundError as e:status='NOT_VERIFIED';detail=str(e)
        except Exception as e:status='FAIL';detail=type(e).__name__+': '+str(e)
        self.checks.append(dict(Check_ID=key,Scope=scope,Criticality=critical,Status=status,Details=str(detail)))
        print(key,status,str(detail)[:400],flush=True)
        return status
    def approval(self):
        reply=self.c['SUPERVISOR_ACCEPTANCE'];need(reply['Actual_Date']=='2026-11-04' and reply['Reviewer']=='Dr. Ali El Moussaoui','Approval attribution differs')
        need(reply['Evidence_Form']=='USER_SUPPLIED_VERBATIM_TRANSCRIPTION','Do not imply independently authenticated email')
        put(self.out/'Approval/Dr_Ali_Acceptance_Verbatim_20261104.txt',reply['Exact_Reply'].encode('utf-8'))
        save(self.out/'Approval/Acceptance_Metadata.json',reply)
        return 'Conditional supervisor acceptance preserved verbatim as supplied by Hawraa Slaiman; actual date 2026-11-04. Clock time and invalid timezone text retained without inventing UTC.'
    def verify_step4(self):
        self.check('SUPERVISOR_ACCEPTANCE_RECORD',self.approval)
        def chain():
            c=self.c;r=Path(c['WORKFLOW_RUN']);prior=Path(c['PRIOR_ASSESSMENT']);bundle=Path(c['REPORT_BUNDLE'])
            self.bind(r/'reconstruction_workflow.py',c['WORKFLOW_SOURCE_SHA256'])
            conf=load(r/'Configuration.json');need(conf['SOURCE_SHA256']==c['WORKFLOW_SOURCE_SHA256'] and conf['ALLOW_PREDICTIVE_TRAINING'] is False and conf['ALLOW_MODEL_FITTING'] is False,'Workflow scope differs')
            self.sealed(prior);pe=load(prior/'Step4_Final_Verification_Run_Evidence.json')
            need(pe['Output_Reconstruction_Complete'] is True,'Incomplete output reconstruction')
            for k in ['Predictive_Model_Fits','Calibrator_Fits','New_Predictions','Fresh_Bootstrap_Resamples']:need(pe[k]==0,'Unexpected prior fitting scope: '+k)
            self.table=read(prior/'Step4_Verification_Report.csv');need(self.table.Check_ID.is_unique,'Duplicate current assessment IDs')
            self.coverage=read(prior/'Output_Coverage.csv');need(self.coverage.Status.eq('PASS').all(),'Unresolved planned-output coverage')
            self.bind(bundle/c['REPORT_NAME'],c['REPORT_SHA256']);bs=self.sealed(bundle,'Bundle_Seal.json');self.bind(bundle/'Bundle_Hashes.csv',bs['Bundle_Hashes_SHA256'])
            review=load(prior/'Codex_Report_Review_20261104.json');need(review['Report_SHA256']==c['REPORT_SHA256'] and review['Status']=='PASS' and review['Required_Coverage_Met'] is True,'Exact reviewed report identity/coverage differs')
            self.review=review
            integrated=Path(conf['INTEGRATED_DIR']);self.bind(integrated/'Configuration.json',conf['INTEGRATED_CONFIG_SHA256']);self.bind(integrated/'Step4_Phase16_Integrated_Assessment.csv',conf['INTEGRATED_TABLE_SHA256'])
            for stage in ['reconcile','candidates','environments','assess']:
                p=self.bind(integrated/(stage+'_Receipt.json'),conf['INTEGRATED_RECEIPT_HASHES'][stage]);receipt=load(p)
                need(receipt['Source_SHA256']==conf['INTEGRATED_SOURCE_SHA256'] and receipt['Configuration_SHA256']==conf['INTEGRATED_CONFIG_SHA256'] and receipt['No_Training'] is True,'Integrated receipt identity/scope differs')
                for rel,h in receipt['Outputs'].items():self.bind(inside(integrated,rel),h)
            catalog=read(integrated/'Candidate_Seed_Reconciliation.csv')
            need(len(catalog)==1260 and catalog.Status.eq('PASS').all(),'Candidate/seed reconciliation incomplete')
            previous=None
            for stage in ['identify','predictions','baselines','fairness','summaries','coverage']:
                receipt=load(r/(stage+'_Receipt.json'))
                need(receipt['Source_SHA256']==c['WORKFLOW_SOURCE_SHA256'] and receipt['Configuration_SHA256']==sha(r/'Configuration.json'),'Reconstruction receipt identity differs')
                need(receipt['Model_Fits']==receipt['New_Predictions']==0,'Reconstruction fitted or predicted')
                if previous:need(previous<=receipt['Started_UTC'],'Stage order conflict')
                previous=receipt['Ended_UTC']
                for rel,h in receipt['Outputs'].items():self.bind(inside(r,rel),h)
                for p,h in load(r/(stage+'_Sources.json')).items():self.bind(p,h)
                checks=read(r/(stage+'_Checks.csv'))
                # The coverage stage emits the coverage table, not Check_ID rows;
                # its Checks.csv is intentionally header-only. The saved final
                # assessment's Output_Coverage.csv is separately required all PASS.
                need((stage=='coverage' or len(checks)>0) and checks.Status.eq('PASS').all(),'Unresolved reconstruction stage '+stage)
            inspector=module(Path(__file__).parent/'notebook_execution_inspector.py','amendment_inspector')
            note=prior/'Step4_Internal_Modeling_Final.ipynb';_,inspection=inspector.inspect(note,c['FINAL_NOTEBOOK_CODE_HASHES'],r)
            save(self.out/'Notebook_Execution_Recheck.json',inspection)
            # Bind and copy frozen plan and the historical register; do not edit either.
            evidence_path=self.base/'08_Final_Verification/Step4_Phase15_Run_Evidence.json';self.bind(evidence_path,c['PHASE15_SHA256']);e=load(evidence_path)
            self.base_hashes=dict(e['Stable_Content_Hashes'])
            self.base_hashes.update({'08_Final_Verification/'+name:h for name,h in e['Final_Control_Hashes_Excluding_This_Evidence'].items()})
            self.base_hashes['08_Final_Verification/Step4_Phase15_Run_Evidence.json']=c['PHASE15_SHA256']
            mp=self.base/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv';self.bind(mp,self.base_hashes[mp.relative_to(self.base).as_posix()]);mapping=read(mp)
            target=c['FROZEN_PLAN_PATH'];q=mapping[mapping.Original_Source_Path.eq(target)];pairs=set(zip(q.Packaged_Relative_Path,q.Source_SHA256));need(len(pairs)==1,'Ambiguous frozen plan lineage');rel,h=pairs.pop();need(h==c['PLAN_SHA256'],'Plan lineage hash differs');p=self.bind(inside(self.base,rel),h);put(self.out/'Frozen_Originals'/p.name,p.read_bytes())
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(p) as z:text=' '.join(ET.fromstring(z.read('word/document.xml')).itertext())
            need(c['PLAN_EXACT_REQUIREMENT'] in text,'Exact frozen requirement absent')
            regs=mapping[mapping.Role.str.split(';').map(lambda x:'FROZEN_CHANGES' in x)]
            if not len(regs):regs=mapping[mapping.Original_Source_Path.str.endswith('/Step4_Change_and_Deviation_Register.csv')]
            # Preserve every distinct historical register identity; no latest-version guessing.
            registers=[]
            for rel,h in sorted(set(zip(regs.Packaged_Relative_Path,regs.Source_SHA256))):
                p=self.bind(inside(self.base,rel),h);put(self.out/'Frozen_Originals'/h/p.name,p.read_bytes());registers.append({'Path':str(p),'SHA256':h})
            need(registers,'Historical deviation register lineage absent');save(self.out/'Historical_Register_Lineage.json',registers)
            self.workflow_conf=conf
            return f'Exact ordered reconstruction receipts, consumed sources, integrated candidate/environment evidence, notebook outputs, frozen plan and registers rechecked; {len(self.used)} distinct file identities. No counters modified.'
        ok=self.check('AMENDMENT_EVIDENCE_CHAIN',chain)
        rows=[]
        if ok=='PASS':
            groups={
              'FROZEN_INPUTS':['APPROVED_INPUT_IDENTITIES','PRINCIPAL_FEATURES','STEP3_APPROVED_INPUT_LINEAGE'],
              'HASHES':['PACKAGE_INTEGRITY','SOURCE_PROVENANCE','AUTHORITIES_AND_LINEAGE'],
              'CONFIGURATIONS':['ALL_REGISTERED_PARAMETER_LISTS_AND_SEEDS','DEVIATIONS_AND_EXECUTION_ENVIRONMENTS'],
              'FOLD_MANIFESTS':['OUTER_PARTITIONS','NESTED_PARTITIONS','HISTORICAL_FIT_MEMBERSHIP_AUDIT'],
              'SAVED_PREDICTIONS':['PREDICTIONS_P9','STABILITY_SEPARATION','FAIRNESS_JOIN_COUNTS_METRICS'],
              'SELECTED_HYPERPARAMETERS':['PRIMARY_INNER_AP_AND_TIES','SENSITIVITY_SEARCH_AND_THRESHOLDS','ALL_REGISTERED_PARAMETER_LISTS_AND_SEEDS'],
              'RECONSTRUCTED_METRICS':['METRICS_P9','BASELINE_RECONSTRUCTION','SUMMARY_RECONSTRUCTION','THRESHOLD_RECONSTRUCTION','STABILITY_SUMMARY_RECONSTRUCTION','CONDITIONAL_INTERVAL_REUSE'],
            }
            for key,ids in groups.items():
                def condition(ids=ids):
                    for ident in ids:
                        q=self.table[self.table.Check_ID.eq(ident)];need(len(q)==1 and q.Status.iloc[0]=='PASS','Required substantive check missing/not PASS: '+ident)
                    return 'Existing independently calculated verification reused; exact receipts, outputs and consumed source identities rechecked. Required checks: '+', '.join(ids)
                status=self.check(key,condition)
                rows.append({'Condition':key,'Status':status,'Supporting_Check_IDs':';'.join(ids),'Method':'REUSE_INDEPENDENT_CHECKS_WITH_FRESH_FULL_HASH_AND_RECEIPT_RECHECK','Evidence_Chain_Check':'AMENDMENT_EVIDENCE_CHAIN'})
        else:
            for key in ['FROZEN_INPUTS','HASHES','CONFIGURATIONS','FOLD_MANIFESTS','SAVED_PREDICTIONS','SELECTED_HYPERPARAMETERS','RECONSTRUCTED_METRICS']:rows.append({'Condition':key,'Status':'NOT_VERIFIED','Reason':'Evidence-chain verification did not finish; inspect exact error above'})
        csv(self.out/'Supervisor_Seven_Conditions.csv',pd.DataFrame(rows));csv(self.out/'Amendment_Verification_Checks.csv',pd.DataFrame(self.checks))
        self.step4_pass=ok=='PASS' and all(x['Status']=='PASS' for x in self.checks)
        if self.step4_pass:
            required=self.table[self.table.Scope.eq('STEP4')&self.table.Criticality.eq('CRITICAL')]
            self.step4_pass=bool(len(required)>0 and required.Status.eq('PASS').all() and not self.table[self.table.Scope.eq('STEP4')].Status.eq('FAIL').any())
        save(self.out/'Step4_Execution_Amendment_Result.json',{'Execution_Requirement':'CLOSED_UNDER_ACCEPTED_AMENDMENT' if self.step4_pass else 'OPEN','Step4_Technical_Status':'VERIFIED' if self.step4_pass else 'NOT_VERIFIED','Acceptance_Conditional':True,'Seven_Conditions_All_Pass':bool(len(rows)==7 and all(r['Status']=='PASS' for r in rows)),'Models_Retrained':False,'Equivalent_To_Complete_Retraining':False,'Historical_Files_Modified':False})
        self.record_checkpoint('step4')
    def prepare_step5(self):
        rank=module(Path(__file__).parent/'compensation_rank.py','amendment_rank');self.rank=rank
        save(self.out/'Compensation_Implementation_Clarification.json',rank.POLICY)
        self.check('RANK_IMPLEMENTATION_ISOLATION',lambda:rank.verify_isolation(),'STEP5')
        try:
            root=Path(self.c['APPROVED_STEP3_PACKAGE_DIR']);spec=self.c['STEP3_RECORDED_INPUTS'];tables={}
            for role,entry in spec.items():tables[role]=read(self.bind(inside(root,entry['Relative_Path']),entry['SHA256']))
            hashlist=tables['HASH_REGISTER']
            for role,entry in spec.items():
                if role=='HASH_REGISTER':continue
                q=hashlist[hashlist.Relative_Path.eq(entry['Relative_Path'])];need(len(q)==1 and q.SHA256.iloc[0]==entry['SHA256'],'Recorded Step3 hash register conflict: '+role)
            for role,entry in spec.items():
                p=root/entry['Relative_Path'];put(self.out/'Step5_Input_Evidence/Original_Recorded'/entry['Relative_Path'],p.read_bytes())
            correction=module(Path(__file__).parent/'correct_ibm_performance.py','performance_readonly_checks')
            authority=correction.mapping_authority(tables);save(self.out/'IBM_Performance_Mapping_Evidence.json',authority)
            expected,_,_=correction.rebuild(tables['IBM_MASTER'],tables['RATINGS'],tables['IBM_STRICT'])
            # Registration intentionally does not generate corrected transfer data.
            correction_folder=self.c.get('VERIFIED_IBM_CORRECTION_FOLDER');corrected=None
            if correction_folder:
                folder=Path(correction_folder);cs=self.sealed(folder,'Correction_Seal.json')
                ce=load(folder/'Step5_Performance_Correction_Evidence.json')
                need(cs['Status']==ce['Status']=='COMPLETE_VERIFIED_PERFORMANCE_CORRECTION','Correction evidence not complete')
                need(ce['Step4_Internal_Datasets_Modified'] is False and ce['Any_Model_Fitting'] is False and ce['All_Other_Predictors_Targets_IDs_And_Order_Unchanged'] is True,'Correction scope conflicts')
                for role in ['RATINGS','IBM_MASTER','IBM_STRICT']:
                    source=root/spec[role]['Relative_Path'];need(ce['Original_Input_SHA256'].get(str(source))==spec[role]['SHA256'],'Correction refers to a different original input: '+role)
                for name in ['IBM_Transfer_Master_PerformanceCorrected_v1.csv','IBM_Expanded_Transfer_Source_PerformanceCorrected_v1.csv']:
                    path=self.bind(folder/name,self.c['CORRECTED_IBM_SHA256']);need(read(path).equals(expected),'Corrected IBM values differ from independently rebuilt Row_ID mapping')
                corrected=folder/'IBM_Expanded_Transfer_Source_PerformanceCorrected_v1.csv'
                for rel,h in cs['Files'].items():
                    p=self.bind(inside(folder,rel),h);put(self.out/'Step5_Input_Evidence/Verified_Correction'/rel,p.read_bytes())
                put(self.out/'Step5_Input_Evidence/Verified_Correction/Correction_Seal.json',(folder/'Correction_Seal.json').read_bytes())
            manifest=[]
            for domain,kind,role,target in [('IBM','Strict','IBM_STRICT','Attrition'),('HR','Strict','HR_STRICT','Attrition_Primary'),('IBM','Expanded','IBM_MASTER','Attrition'),('HR','Expanded','HR_MASTER','Attrition_Primary')]:
                original=root/spec[role]['Relative_Path'];t=tables[role];ids=t.Row_ID
                need(ids.ne('').all() and ids.is_unique,'Missing/duplicate transfer IDs')
                eligible=t[target].ne('');need(pd.to_numeric(t.loc[eligible,target],errors='raise').isin([0,1]).all(),'Unexpected transfer target')
                need(len(t)==(1470 if domain=='IBM' else 311),'Transfer cohort size differs')
                need(int(eligible.sum())==(1470 if domain=='IBM' else 279),'Primary target eligibility differs')
                need(t.Sex_Gender.isin(['F','M']).all(),'Unexpected sex/gender mapping token')
                need(np.isfinite(pd.to_numeric(t.Age,errors='raise')).all(),'Missing/nonfinite age')
                marital=tables['MARITAL_MAP'];marital=marital[marital['Source dataset'].eq(domain)]
                need(marital['Source category'].is_unique and marital['Primary mapping'].eq('Mapping B').all(),'Ambiguous/unexpected primary marital mapping')
                mapped=t.Marital_Status.map(marital.set_index('Source category')['Primary common category'])
                need(mapped.notna().all(),'Unmapped marital value; no inferred merge allowed')
                if kind=='Expanded':
                    for key,col,valcol in [('DEPARTMENT_MAP','Department_Common','Common category'),('JOB_ROLE_MAP','Job_Role_Position_Common','Role family')]:
                        allowed=set(tables[key].loc[tables[key]['Source dataset'].eq(domain),valcol]);need(set(t[col])<=allowed,'Unregistered common category in '+col)
                active=corrected if (domain,kind)==('IBM','Expanded') else original
                fullhash=sha(active) if active else ''
                feats=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly']+(['Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'] if kind=='Expanded' else [])
                need(set(feats+[target,'Row_ID']).issubset(t.columns),'Registered predictors absent')
                raw=pd.to_numeric(t.Compensation_Raw_Monthly,errors='raise');source=pd.to_numeric(t['MonthlyIncome' if domain=='IBM' else 'Salary'],errors='raise')
                need(np.isfinite(raw).all() and np.allclose(raw,source/(1 if domain=='IBM' else 12),rtol=1e-12,atol=1e-8),'Compensation monthly unit conversion differs')
                manifest.append(dict(Domain=domain,Configuration=kind,Active_File=str(active) if active else '',Active_SHA256=fullhash,Identity_Status='PASS' if active else 'NOT_VERIFIED',Reason='Verified recorded source identity' if active else 'IBM Performance_Common correction pending; superseded original is NOT active',Historical_Source=str(original),Historical_Source_SHA256=spec[role]['SHA256'],Predictor_Columns=json.dumps(feats),Target=target,Target_Eligibility='Nonmissing binary primary target only',Rows_Total=len(t),Rows_Eligible=int(eligible.sum()),Row_ID_Use='Alignment only; not predictor',Compensation_Units='Monthly nominal source currency; IBM MonthlyIncome; HR Salary/12; no PPP/currency equivalence claimed',Marital_Rule='Apply recorded primary Mapping B, not raw labels as a new common encoding',Compensation_Rule='Replace raw compensation with separately source-training-fitted rank within each permitted training partition',Mapping_Identities=json.dumps({k:v for k,v in spec.items() if k not in ['RATINGS','IBM_MASTER','HR_MASTER','IBM_STRICT','HR_STRICT','HASH_REGISTER','INPUT_MANIFEST']})))
            for row in manifest:
                if not row['Active_File']:row['Portable_Evidence_Path']=''
                elif row['Domain']=='IBM' and row['Configuration']=='Expanded':row['Portable_Evidence_Path']='Step5_Input_Evidence/Verified_Correction/'+Path(row['Active_File']).name
                else:row['Portable_Evidence_Path']='Step5_Input_Evidence/Original_Recorded/'+spec[('IBM' if row['Domain']=='IBM' else 'HR')+('_STRICT' if row['Configuration']=='Strict' else '_MASTER')]['Relative_Path']
            csv(self.out/'Step5_Active_Transfer_Input_Register.csv',pd.DataFrame(manifest))
            # Test actual employees under disjoint held-out partitions; these are verification
            # demonstrations, not a newly approved Step5 splitting/model-selection protocol.
            demos=[]
            for domain,role,target in [('IBM','IBM_STRICT','Attrition'),('HR','HR_STRICT','Attrition_Primary')]:
                t=tables[role];t=t[t[target].ne('')].sort_values('Row_ID').reset_index(drop=True)
                cut=int(len(t)*.8);train=t.iloc[:cut];held=t.iloc[cut:]
                fit=rank.fit_from_source_partition(t,train.Row_ID);before=fit.state();v=fit.transform(held.Compensation_Raw_Monthly)
                perturbed=t.copy();perturbed.loc[perturbed.index>=cut,'Compensation_Raw_Monthly']='999999999999'
                perturbed[target]='UNUSED_LABEL_CHANGED'
                need(rank.fit_from_source_partition(perturbed,train.Row_ID).state()==before,'Held-out values or labels changed the fitted source transform')
                other=tables['HR_STRICT' if domain=='IBM' else 'IBM_STRICT'];external=fit.transform(other.Compensation_Raw_Monthly)
                fit.transform([min(before['Value_Knots'])-1,max(before['Value_Knots'])+1,1e15]);need(fit.state()==before,'External transformation changed source fit')
                need(np.isfinite(v).all() and np.isfinite(external).all(),'Invalid transformed compensation')
                save(self.out/'Compensation_Demonstration'/('Source_'+domain+'_Fitted_State.json'),before)
                csv(self.out/'Compensation_Demonstration'/('Source_'+domain+'_Partition.csv'),pd.DataFrame({'Row_ID':t.Row_ID,'Role':['SOURCE_TRAINING_DEMONSTRATION']*cut+['HELD_OUT_DEMONSTRATION']*(len(t)-cut)}))
                csv(self.out/'Compensation_Demonstration'/('Source_'+domain+'_Held_Out_Transformed.csv'),pd.DataFrame({'Row_ID':held.Row_ID,'Compensation_Raw_Monthly':held.Compensation_Raw_Monthly,'Source_Fitted_Rank':v}))
                csv(self.out/'Compensation_Demonstration'/('Source_'+domain+'_External_Transformed.csv'),pd.DataFrame({'Row_ID':other.Row_ID,'Compensation_Raw_Monthly':other.Compensation_Raw_Monthly,'Source_Fitted_Rank':external}))
                demos.append(dict(Source=domain,Source_Training=len(train),Held_Out=len(held),External=len(other),State_Unchanged=True,Labels_Used=False,Status='PASS',Scope='DETERMINISTIC_ID_SORTED_80_20_ISOLATION_DEMONSTRATION_ONLY_NOT_STEP5_MODELING_PROTOCOL'))
            csv(self.out/'Compensation_Source_Isolation_Demonstrations.csv',pd.DataFrame(demos))
            self.step5_records_ready=True
            self.checks.append(dict(Check_ID='STEP5_STRICT',Scope='STEP5',Criticality='CRITICAL',Status='PASS',Details='Exact IBM/HR Strict bytes, primary target eligibility, monthly compensation identities, predictor selections and mapping-spec hashes registered. This is input preparation, not permission for model training.'))
            self.checks.append(dict(Check_ID='STEP5_EXPANDED',Scope='STEP5',Criticality='CRITICAL',Status='PASS' if corrected else 'NOT_VERIFIED',Details='Corrected active IBM Expanded independently Row_ID-verified; exact active versions registered.' if corrected else 'Pending IBM Performance_Common corrected master/Expanded files and verified full-hash correction evidence. Internal Step4 predictors/results unchanged.'))
            self.checks.append(dict(Check_ID='STEP5_SOURCE_TRAINING_TRANSFORM',Scope='STEP5',Criticality='CRITICAL',Status='PASS',Details='Approved source-only policy plus researcher-confirmed normalization implemented; ties, interpolation, clipping and missing/degenerate rejection tested on synthetic cases and disjoint actual-employee demonstrations in both directions. No actual Step5 training pipeline executed; it must call fit on its own permitted training partitions and transform unchanged externally.'))
        except Exception as e:
            self.step5_records_ready=False
            for key in ['STEP5_STRICT','STEP5_EXPANDED','STEP5_SOURCE_TRAINING_TRANSFORM']:
                self.checks.append(dict(Check_ID=key,Scope='STEP5',Criticality='CRITICAL',Status='NOT_VERIFIED',Details='Preparation did not finish: '+type(e).__name__+': '+str(e)))
            print('STEP5 PREPARATION GAP:',repr(e),flush=True)
        self.record_checkpoint('step5')
    def record_checkpoint(self,stage):
        csv(self.out/(stage+'_Checks.csv'),pd.DataFrame(self.checks));save(self.out/(stage+'_Consumed_Identities.json'),self.used)
        print('Completed',stage,'verification/documents only:',self.out,flush=True)
    def document(self):
        result=load(self.out/'Step4_Execution_Amendment_Result.json');closed=result['Execution_Requirement']=='CLOSED_UNDER_ACCEPTED_AMENDMENT'
        step5=[r for r in self.checks if r['Scope']=='STEP5' and r['Criticality']=='CRITICAL'];ready=bool(len(step5)>=4 and all(r['Status']=='PASS' for r in step5))
        amendment={'Amendment_ID':'STEP4_EXECUTION_ALTERNATIVE_20261104','Actual_Acceptance_Date':'2026-11-04','Decision_Maker':'Dr. Ali El Moussaoui','Evidence_Form':'User-supplied verbatim acceptance transcription; not independently authenticated correspondence','Original_Plan_Section':'Appendix B — Output storage and reproducibility; Named reproducibility artifacts','Frozen_Plan_SHA256':self.c['PLAN_SHA256'],'Original_Requirement':self.c['PLAN_EXACT_REQUIREMENT'],'Accepted_Alternative':'Completed original modeling evidence plus independently verified restarted-runtime validation/reconstruction, conditional on the seven specified conditions passing without inconsistency. Not equivalent to complete retraining.','Justification':'Preserves completed runs and avoids unnecessary repeated predictive fitting while demonstrating exact input/configuration/fold/prediction/selection identities and numerical output reconstruction.','Execution_Requirement_Status':result['Execution_Requirement'],'Models_Retrained':False,'Equivalent_To_Complete_Retraining':False,'Limitations':'Saved-evidence verification does not establish bitwise reproducibility of a newly fitted model, rerun stochastic optimization, estimate new training variability, guarantee deployment performance, or verify unseen Step5 implementation. Conditional intervals retain their original conditional interpretation.','Step5_Mapping_Discrepancy':'Transfer-only IBM Performance_Common: documented 3→0,4→1 versus historical saved 2/3,1. Pending until exact corrected active files and evidence are verified. No change to Step4 internal PerformanceRating or HR performance predictors.'}
        save(self.out/'Step4_Governance_Amendment_20261104.json',amendment)
        csv(self.out/'Step4_Change_and_Deviation_Register_20261104_Supplement.csv',pd.DataFrame([dict(Record_ID=amendment['Amendment_ID'],Date='2026-11-04',Scope='STEP4_EXECUTION',Decision='Conditionally accepted supervisor amendment',Status=result['Execution_Requirement'],Original_Plan_SHA256=self.c['PLAN_SHA256'],Originals_Preserved=True,Justification=amendment['Justification']),dict(Record_ID='COMPENSATION_NORMALIZATION_CLARIFICATION_20261104',Date='2026-11-04',Scope='STEP5_PREPARATION',Decision='Hawraa Slaiman confirms (midrank−1)/(n−1), source-training only',Status='IMPLEMENTED_AND_TESTED_NO_TRANSFER_TRAINING',Originals_Preserved=True,Justification='Specify unique numerical convention where earlier rank specification was not explicit')]))
        issues=pd.DataFrame(self.checks)
        if hasattr(self,'table'):
            historical=self.table[self.table.Check_ID.eq('HISTORICAL_STEP3_DOCUMENTATION')]
            if len(historical):issues=pd.concat([issues,historical.reindex(columns=issues.columns,fill_value='')],ignore_index=True)
        csv(self.out/'Step4_Current_Issue_Register.csv',issues)
        csv(self.out/'Step5_Handoff_20261104.csv',issues[issues.Scope.eq('STEP5')])
        if not closed:
            save(self.out/'Final_Amendment_Assessment.json',{'Step4_Technical_Status':'NOT_VERIFIED','Execution_Requirement':'OPEN','Step5_Readiness':'NOT_APPROVED','Predictive_Model_Fits':0,'Reason':'Required Step4 evidence checks did not all pass; inspect Amendment_Verification_Checks.csv and Supervisor_Seven_Conditions.csv. No final package is authorized by this assessment.'})
            save(self.out/'Consumed_Identities.json',self.used);self.seal_directory()
            print('Step4 execution requirement remains OPEN. Exact unresolved checks are preserved in:',self.out);return
        prior=read(Path(self.c['PRIOR_ASSESSMENT'])/'Step4_Verification_Report.csv') if closed else pd.DataFrame()
        if len(prior):
            prior['Previous_Status']=prior.Status
            mask=prior.Check_ID.eq('HISTORICAL_END_TO_END_REQUIREMENT');need(mask.sum()==1,'Execution check identity missing')
            prior.loc[mask,'Details']='Closed under the dated conditional supervisor-accepted execution amendment after all seven conditions passed. No models retrained; not equivalent to complete retraining.'
            # Step5 statuses change only where the new substantive check actually passes.
            for r in self.checks:
                q=prior.Check_ID.eq(r['Check_ID'])
                if q.any() and r['Scope']=='STEP5':prior.loc[q,'Status']=r['Status'];prior.loc[q,'Details']=r['Details']
            csv(self.out/'Step4_Verification_Report_Amended.csv',prior)
        report_src=Path(self.c['REPORT_BUNDLE'])/self.c['REPORT_NAME'];self.bind(report_src,self.c['REPORT_SHA256'])
        text=report_src.read_text(encoding='utf-8');add='<section id="execution-amendment"><h2>4 November 2026 — execution amendment and separate Step5 handoff</h2><p>Step4 technical status: <strong>'+('VERIFIED' if closed else 'NOT VERIFIED')+'</strong>. Execution requirement: '+escape(result['Execution_Requirement'])+'. Dr. Ali El Moussaoui conditionally accepted the documented alternative on 4 November 2026. His verbatim reply is preserved as supplied by Hawraa Slaiman. Models were not retrained; this verification is not equivalent to complete retraining.</p><p>All findings remain retrospective internal validation, not deployment-ready prediction. The IBM Performance_Common discrepancy concerns harmonized Expanded transfer inputs, not original internal Step4 predictors. Step5 status: '+('INPUT/PREPROCESSING CHECKS PASS; TRANSFER TRAINING NOT STARTED' if ready else 'NOT VERIFIED — SEE HANDOFF')+'.</p>'+pd.DataFrame(self.checks).to_html(index=False,escape=True)+'<h3>Verification limitations</h3><p>'+escape(amendment['Limitations'])+'</p><p>Frozen plan, original historical registers and completed-run evidence are preserved. The historical Step3 documentation caveat remains nonblocking; it is not relabeled as resolved by this amendment.</p></section>'
        new=re.sub(r'</body>',lambda m:add+m.group(),text,count=1,flags=re.I) if re.search('</body>',text,re.I) else text+add
        need(new.count(add)==1,'Report appendix not inserted exactly once')
        # Every original scientific table must remain byte-identical and in the same order.
        oldtables=re.findall(r'<table\b.*?</table>',text,re.S|re.I);newtables=re.findall(r'<table\b.*?</table>',new,re.S|re.I)
        need(newtables[:len(oldtables)]==oldtables,'An original report table changed')
        put(self.out/'Step4_Final_Internal_Modeling_Report_Amended_20261104.html',new.encode('utf-8'))
        save(self.out/'Report_Update_Lineage.json',{'Original_Report':str(report_src),'Original_SHA256':self.c['REPORT_SHA256'],'New_SHA256':sha(self.out/'Step4_Final_Internal_Modeling_Report_Amended_20261104.html'),'Original_Tables_Preserved':len(oldtables),'Prior_Visual_Review_Reused_For_Unchanged_Body':True,'New_Appendix_Visual_Review_Claimed':False,'Original_Report_And_Evidence_Preserved':True})
        # Keep original relative evidence links usable without copying 15,000 files.
        bundle=Path(self.c['REPORT_BUNDLE'])
        for p in sorted((bundle/'evidence').rglob('*')):
            if p.is_file():put(self.out/'evidence'/p.relative_to(bundle/'evidence'),p.read_bytes())
        # Carry the actual verification results, receipts and executed notebook into
        # the portable version, rather than leaving only external Drive links.
        prior=Path(self.c['PRIOR_ASSESSMENT']);ps=load(prior/'Final_Seal.json')
        for rel,h in ps['Files'].items():
            p=self.bind(inside(prior,rel),h);put(self.out/'Verification_Evidence/Reviewed_Assessment'/rel,p.read_bytes())
        put(self.out/'Verification_Evidence/Reviewed_Assessment/Final_Seal.json',(prior/'Final_Seal.json').read_bytes())
        if hasattr(self,'workflow_conf'):
            r=Path(self.c['WORKFLOW_RUN']);last=load(r/'coverage_Receipt.json')
            # All copied scientific reconstruction details are receipt-bound. Stage
            # logs/session are separately bound by the saved-notebook inspection.
            inspect_record=load(self.out/'Notebook_Execution_Recheck.json')
            hashes=dict(last['Outputs'])
            for rec in inspect_record['Ordered_Stage_Receipts']+inspect_record['Notebook_Output_To_Console_Log_Matches']:
                hashes[Path(rec['Path']).relative_to(r).as_posix()]=rec['SHA256']
            hashes['Session_Start.json']=inspect_record['Session_Record_SHA256']
            for rel,h in hashes.items():
                if len(Path(rel).parts)==1 or rel.startswith('Details/'):
                    p=self.bind(inside(r,rel),h);put(self.out/'Verification_Evidence/Restarted_Workflow'/rel,p.read_bytes())
            integrated=Path(self.workflow_conf['INTEGRATED_DIR'])
            for name in ['Configuration.json','Candidate_Seed_Reconciliation.csv','Branch_Environment_Amendment_Reconciliation.csv','Step4_Phase16_Integrated_Assessment.csv']+[s+ext for s in ['reconcile','candidates','environments','assess'] for ext in ['_Receipt.json','_Checks.csv']]:
                p=integrated/name
                if p.is_file():
                    need(str(p) in self.used,'Unbound integrated supporting file: '+name)
                    self.bind(p,self.used[str(p)]['SHA256']);put(self.out/'Verification_Evidence/Integrated_Assessment'/name,p.read_bytes())
        for name in ['Bundle_Seal.json','Bundle_Hashes.csv','Report_Revision_Record.json']:
            p=bundle/name
            if p.is_file():put(self.out/'Verification_Evidence/Original_Report_Bundle'/name,p.read_bytes())
        save(self.out/'Final_Amendment_Assessment.json',{'Step4_Technical_Status':'VERIFIED' if closed else 'NOT_VERIFIED','Execution_Requirement':result['Execution_Requirement'],'Step5_Readiness':'INPUT_AND_PREPROCESSING_CHECKS_PASS' if ready else 'NOT_VERIFIED','Transfer_Model_Training_Started':False,'Predictive_Model_Fits':0,'Calibrator_Fits':0,'New_Predictions':0,'Historical_Files_Modified':False,'Review_Limitations':'Original report visual review reused for unchanged content; new documentation appendix has structural/content checks, no new human visual approval claimed.'})
        save(self.out/'Consumed_Identities.json',self.used)
        self.seal_directory()
        print('STEP4:',result['Step4_Technical_Status']);print('EXECUTION:',result['Execution_Requirement']);print('STEP5:','READY INPUT/PREPROCESSING CHECKS' if ready else 'NOT_VERIFIED');print('NEW DOCUMENTATION:',self.out)
    def seal_directory(self):
        files=[p for p in sorted(self.out.rglob('*')) if p.is_file() and '__pycache__' not in p.parts]
        csv(self.out/'Step4_Final_Artifact_Inventory.csv',pd.DataFrame([dict(File=p.relative_to(self.out).as_posix(),Bytes=p.stat().st_size,SHA256=sha(p),Scope='VERSIONED_AMENDMENT_SUPPLEMENT') for p in files]))
        files.append(self.out/'Step4_Final_Artifact_Inventory.csv')
        csv(self.out/'Step4_Final_Hashes.csv',pd.DataFrame([dict(File=p.relative_to(self.out).as_posix(),SHA256=sha(p)) for p in files]))
        files.append(self.out/'Step4_Final_Hashes.csv')
        save(self.out/'Final_Seal.json',{'Files':{p.relative_to(self.out).as_posix():sha(p) for p in files},'Coverage':'Every immutable supplement artifact, inventory and hash list. External seal avoids self-reference. Base package is preserved; portable packaging creates a separate complete archive.'})

def portable_package(c,supplement):
    """Stream one complete new archive; preserve original package. No 15k Drive file writes."""
    supplement=Path(supplement);result=load(supplement/'Final_Amendment_Assessment.json')
    need(result['Step4_Technical_Status']=='VERIFIED','Do not finalize a package while Step4 required checks remain unresolved')
    seal=load(supplement/'Final_Seal.json')
    for rel,h in seal['Files'].items():need(sha(inside(supplement,rel))==h,'Supplement changed before packaging: '+rel)
    base=Path(c['PACKAGE_DIR']);ep=base/'08_Final_Verification/Step4_Phase15_Run_Evidence.json';need(sha(ep)==c['PHASE15_SHA256'],'Base evidence differs');e=load(ep)
    entries={str(rel):h for rel,h in e['Stable_Content_Hashes'].items()}
    entries.update({'08_Final_Verification/'+n:h for n,h in e['Final_Control_Hashes_Excluding_This_Evidence'].items()});entries['08_Final_Verification/Step4_Phase15_Run_Evidence.json']=c['PHASE15_SHA256']
    destination=Path(c['OUTPUT_ROOT'])/(supplement.name+'_FULL_SUBMISSION.zip');partial=destination.with_suffix('.zip.partial');need(not destination.exists() and not partial.exists(),'Archive already exists; preserve it and choose a new version')
    inventory=[]
    def write(z,src,arc,expected):
        h=hashlib.sha256();n=0
        with Path(src).open('rb') as f,z.open(arc,'w',force_zip64=True) as w:
            for b in iter(lambda:f.read(1024*1024),b''):h.update(b);n+=len(b);w.write(b)
        need(h.hexdigest()==expected,'Changed while packaging: '+str(src));inventory.append(dict(Archive_Path=arc,Bytes=n,SHA256=expected))
    with zipfile.ZipFile(partial,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
        for i,(rel,h) in enumerate(sorted(entries.items()),1):
            write(z,inside(base,rel),'Preserved_Phase15_Package/'+rel,h)
            if i%500==0:print('PACKAGED',i,'/',len(entries),'preserved artifacts',flush=True)
        for rel,h in seal['Files'].items():write(z,inside(supplement,rel),'Current_Amendment_and_Handoff/'+rel,h)
        write(z,supplement/'Final_Seal.json','Current_Amendment_and_Handoff/Final_Seal.json',sha(supplement/'Final_Seal.json'))
        readme=b'Open Current_Amendment_and_Handoff/Step4_Final_Internal_Modeling_Report_Amended_20261104.html. The older Phase15 package remains byte-preserved under Preserved_Phase15_Package. Current amendment/verification and Step5 handoff supersede historical completion wording, not model results. Step5 is separate; inspect its remaining gates. No retraining performed.\n'
        z.writestr('CURRENT_README.txt',readme);inventory.append(dict(Archive_Path='CURRENT_README.txt',Bytes=len(readme),SHA256=hashlib.sha256(readme).hexdigest()))
        raw=pd.DataFrame(inventory).to_csv(index=False,lineterminator='\n').encode('utf-8-sig');z.writestr('Step4_Final_Artifact_Inventory.csv',raw)
        controls={'Step4_Final_Artifact_Inventory.csv':hashlib.sha256(raw).hexdigest()}
        hashes=pd.DataFrame([dict(File=row['Archive_Path'],SHA256=row['SHA256']) for row in inventory]+[dict(File=k,SHA256=h) for k,h in controls.items()]).to_csv(index=False,lineterminator='\n').encode('utf-8-sig')
        z.writestr('Step4_Final_Hashes.csv',hashes);controls['Step4_Final_Hashes.csv']=hashlib.sha256(hashes).hexdigest()
        z.writestr('Archive_Inventory_Seal.json',json.dumps({'Final_Control_SHA256':controls,'Entries':len(inventory),'Coverage':'All preserved base and current supplement payloads plus README. Final inventory and hash list are bound here without circular self-hashes. This seal and the complete archive are bound by the final external whole-ZIP hash.'}))
    # CRC and full decompressed SHA checks before publishing the final filename.
    with zipfile.ZipFile(partial) as z:
        need(z.testzip() is None,'Archive CRC failure')
        for name,h in controls.items():need(hashlib.sha256(z.read(name)).hexdigest()==h,'Archive control hash mismatch: '+name)
        for row in inventory:
            h=hashlib.sha256()
            with z.open(row['Archive_Path']) as f:
                for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
            need(h.hexdigest()==row['SHA256'],'Archive entry hash mismatch: '+row['Archive_Path'])
    partial.rename(destination)
    save(destination.with_suffix('.zip.seal.json'),{'Archive':str(destination),'SHA256':sha(destination),'Payload_Artifacts':len(inventory),'Step4':result['Step4_Technical_Status'],'Step5':result['Step5_Readiness'],'Preserved_Base_Evidence_SHA256':c['PHASE15_SHA256'],'Supplement_Seal_SHA256':sha(supplement/'Final_Seal.json'),'Temporary_Work_Excluded_As_In_Original_Phase15_Hash_Coverage':True,'No_Training':True})
    print('COMPLETE VERSIONED SUBMISSION:',destination);return destination
