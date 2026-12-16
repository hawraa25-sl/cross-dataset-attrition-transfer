"""Versioned saved-evidence assessment. No training imports or historical code execution."""
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from collections import Counter
from html import escape
import argparse, ast, csv, hashlib, io, itertools, json, random, re, shutil, sys, uuid, zipfile
import pandas as pd
from recovery_library import Recovery, digest, read, put, jb, csvput, need

STAGES=['reconcile','candidates','environments','assess']
FAMILIES={'LR':'Standard L2 Logistic Regression','RF':'Random Forest','XGBoost':'XGBoost','LightGBM':'LightGBM','CatBoost':'CatBoost'}
class Missing(Exception): pass

def available(ok,message):
    if not ok:raise Missing(message)

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'))

def approved_space(domain,family):
    # Independent implementation of the reviewed frozen v3 spaces. Never evaluate modeling code.
    hr=domain=='HR'
    if family=='LR':return [dict(C=c,penalty='l2',solver='lbfgs',max_iter=5000,class_weight=None) for c in ([.001,.01,.1,1.] if hr else [.001,.01,.1,1.,10.])]
    if family=='RF':return [dict(n_estimators=500,max_depth=d,min_samples_leaf=l,max_features=f,bootstrap=True,criterion='gini',class_weight=None) for d,l,f in itertools.product([2,3,4] if hr else [3,5,8],[5,10,20],['sqrt',.5,1.])]
    if family=='XGBoost':return [dict(max_depth=d,min_child_weight=w,learning_rate=lr,n_estimators=n,reg_lambda=l,subsample=.8,colsample_bytree=.8,objective='binary:logistic',tree_method='hist',reg_alpha=0,gamma=0,scale_pos_weight=1) for d,w,lr,n,l in itertools.product([1,2,3] if hr else [2,3,4],[1,3,5] if hr else [1,5,10],[.03,.05,.1],[200,400,600],[3,10,30] if hr else [1,5,10])]
    if family=='LightGBM':return [dict(max_depth=d,num_leaves=leaves,min_child_samples=m,learning_rate=lr,n_estimators=n,reg_lambda=l,colsample_bytree=.8,objective='binary',boosting_type='gbdt',reg_alpha=0,subsample=1.,subsample_freq=0,class_weight=None) for (d,leaves),m,lr,n,l in itertools.product([(2,3),(3,5),(3,7)] if hr else [(3,7),(4,15),(5,15),(5,31)],[10,20,30] if hr else [10,20,40],[.03,.05,.1],[200,400,600],[3,10,30] if hr else [1,5,10])]
    if family=='CatBoost':return [dict(depth=d,learning_rate=lr,iterations=n,l2_leaf_reg=l,random_strength=1,loss_function='Logloss',grow_policy='SymmetricTree',task_type='CPU') for d,lr,n,l in itertools.product([2,3,4] if hr else [3,4,5],[.03,.05,.1],[200,400,600],[3,10,30])]
    raise ValueError('Unapproved model family '+family)

def approved_candidates(domain,family,seed,elastic=False):
    if elastic:
        return {f'EN_{i+1:02}':dict(C=c,l1_ratio=l,penalty='elasticnet',solver='saga',max_iter=5000,class_weight=None) for i,(c,l) in enumerate(itertools.product([.01,.1,1,10],[.25,.5,.75]))}
    space=approved_space(domain,family);budget={'LR':4 if domain=='HR' else 5,'RF':27,'XGBoost':50,'LightGBM':50,'CatBoost':40}[family]
    chosen=space if family in ['LR','RF'] else random.Random(seed).sample(space,budget)
    return {f'{domain}_{family}_S{seed}_C{i:03d}':x for i,x in enumerate(chosen,1)}

class Assessment(Recovery):
    def __init__(self,c,run):
        super().__init__(c,run);self.rows=[];self.stage_used={};self.captured={}
        self.run.mkdir(parents=True,exist_ok=True)
    def capture(self,path,expected,role):
        path=Path(path);available(path.is_file(),'Exact '+role+' missing: '+str(path))
        need(bool(re.fullmatch('[0-9a-fA-F]{64}',str(expected))),'Full recorded SHA256 required for '+role)
        observed=digest(path);need(observed==expected.lower(),'SHA256 mismatch for '+role+': '+str(path))
        self.used[str(path)]=observed
        dest=self.run/'Evidence'/observed/path.name;put(dest,path.read_bytes());self.captured[str(path)]={'SHA256':observed,'Assessment_Path':str(dest.relative_to(self.run)),'Role':role};return path
    def exact(self,logical,expected=None,role='recorded source'):
        rows=self.mapping[self.mapping.Original_Source_Path.eq(str(logical))&self.mapping.Packaged_Relative_Path.ne('')]
        if len(rows):
            pairs=set(zip(rows.Packaged_Relative_Path,rows.Source_SHA256));need(len(pairs)==1,'Conflicting packaged versions for '+str(logical));rel,h=pairs.pop()
            if expected:need(h==expected,'Recorded references disagree for '+str(logical))
            path=self.bound(rel);return self.capture(path,h,role)
        available(expected,'No recorded identity for exact source '+str(logical))
        return self.capture(logical,expected,role)
    def check(self,key,fn,scope='STEP4',critical='CRITICAL',method='INDEPENDENT_SAVED_EVIDENCE_CHECK'):
        before=set(self.used)
        try:detail=fn();status='PASS';action=''
        except Missing as ex:status='NOT_VERIFIED';detail=str(ex);action=str(ex)
        except (ValueError,AssertionError) as ex:status='FAIL';detail=type(ex).__name__+': '+str(ex);action='Inspect the recorded inconsistency; preserve originals and issue a new assessment after resolving it.'
        except Exception as ex:status='NOT_VERIFIED';detail=type(ex).__name__+': '+str(ex);action='Verification could not finish. Preserve console log and resolve the exact access/schema/dependency issue.'
        self.rows.append({'Check_ID':key,'Scope':scope,'Criticality':critical,'Status':status,'Details':str(detail),'Required_Action':action,'Evidence_Type':method,'Evidence_SHA256':canonical({p:self.used[p] for p in sorted(set(self.used)-before)})})
        print(key,status,str(detail)[:800],flush=True)
    def tagged(self,tag):
        t=self.mapping[self.mapping.Role.str.split(';').map(lambda x:tag in x)]
        available(len(t)>0,'Missing recorded authority tag '+tag);pairs=set(zip(t.Original_Source_Path,t.Source_SHA256));need(len(pairs)==1,'Conflicting authority '+tag);return self.exact(*pairs.pop(),role=tag)
    def recorded_output(self,label,name):return read(self.output(label,name))
    def reconcile(self):
        def previous():
            self.previous_evidence();prior=read(self.run/'Preserved_Prior_Verification_Checks.csv')
            need(prior.Check_ID.is_unique,'Duplicate original audit requirement')
            need(set(prior.Status)<={'PASS','FAIL','NOT_VERIFIED','NOT_APPLICABLE'},'Unrecognized original status')
            return str(len(prior))+' original check rows preserved; original statuses retained separately.'
        self.check('ORIGINAL_AUDIT_READBACK',previous)
        def baseline():
            p=self.capture(self.repair/'Corrected_Checks.csv',self.c['CORRECTED_CHECK_SHA256'],'baseline correction');t=read(p)
            need(len(t)==1 and t.Check_ID.iloc[0]=='BASELINE_RECONSTRUCTION' and t.Status.iloc[0]=='PASS','Baseline correction identity/status differs')
            return 'Reused hash-verified completed baseline reconstruction:90 split procedures. Does not relabel the original audit row in place.'
        self.check('BASELINE_RECONSTRUCTION',baseline,method='HASH_BOUND_COMPLETED_BASELINE_RECONSTRUCTION')
        def inputs():
            p=self.capture(self.repair/'Step3_Step4_Input_Hash_Linkage.csv',self.c['INPUT_LINKAGE_SHA256'],'approved input linkage');t=read(p)
            need(len(t)==12 and t.Status.eq('PASS').all(),'Expected12 approved input links')
            for col in ['Step4_Manifest_SHA256','Step4_Packaged_SHA256']:need(t.Step3_Recorded_SHA256.eq(t[col]).all(),'Approved input lineage mismatch')
            return '12 existing approval/hash-list-to-frozen-input links verified; newly observed hashes are not represented as earlier approval.'
        self.check('STEP3_APPROVED_INPUT_LINEAGE',inputs,method='RECORDED_APPROVAL_IDENTITIES_AND_COMPLETED_LINKAGE')
        self.check('RECOVERY_EXECUTION_READBACK',self.recovery)
        def reviewed():
            path=Path(__file__).parent/'Reviewed_Findings.json';e=json.loads(path.read_text());need(digest(path)==self.c['REVIEW_BUNDLE_SHA256'],'Embedded review bundle changed')
            for item in e['Packet_Identities']:self.exact(item['Original_Path'],item['Observed_SHA256'],'previous component-review packet input')
            for logical,entry in e['Evidence_Used'].items():self.exact(logical,entry['SHA256'],'previous numerical/scientific review input')
            csvput(self.run/'Preserved_Local_Review_Findings.csv',pd.DataFrame(e['Findings']))
            return 'Previously performed saved-artifact review inputs match actual packaged/Drive bytes; review is reused with its stated limits, not represented as a new visual review.'
        self.check('REVIEWED_INPUT_IDENTITIES',reviewed,method='REUSED_ATTRIBUTED_LOCAL_NUMERICAL_REVIEW')
        if self.rows[-1]['Status']=='PASS':
            bundle=json.loads((Path(__file__).parent/'Reviewed_Findings.json').read_text())
            for key in ['FAIRNESS_INTERVAL_AND_BLIND_FEATURE_AUDIT','REPORT_NUMERIC_AND_SCIENTIFIC_RECONCILIATION','HIERARCHY_RATIONALE_RECONCILIATION']:
                finding=next(r for r in bundle['Findings'] if r['Check_ID']==key)
                self.check(key,lambda f=finding:f['Details'],method='HASH_BOUND_PRIOR_COMPONENT_REVIEW_NOT_NEW_BOOTSTRAP_OR_VISUAL_REVIEW')
        else:
            for key in ['FAIRNESS_INTERVAL_AND_BLIND_FEATURE_AUDIT','REPORT_NUMERIC_AND_SCIENTIFIC_RECONCILIATION','HIERARCHY_RATIONALE_RECONCILIATION']:
                self.check(key,lambda:available(False,'Prior component review cannot be applied until REVIEWED_INPUT_IDENTITIES passes.'))
    def recovery(self):
        folder=Path(self.c['RECOVERY_DIR']);ep=self.capture(folder/'Recovery_Execution_Evidence.json',self.c['RECOVERY_EVIDENCE_SHA256'],'successful recovery evidence');e=json.loads(ep.read_text())
        need(e['Workflow_Status']=='COMPLETED_SAVED_RESULT_RECOVERY' and e['Model_Fits']==e['New_Predictions']==0,'Unexpected recovery scope')
        need(e['Source_SHA256']==self.c['RECOVERY_SOURCE_SHA256'],'Recovery source identity differs')
        self.capture(folder/'Step4_Final_Recovery_Executed_Source.py',e['Source_SHA256'],'executed recovery source')
        receipts=e['Executed_Stages'];need([r['Stage'] for r in receipts]==['identities','previous_evidence','primary_metrics','branch_and_report'],'Recovery stage coverage differs')
        for r in receipts:
            need(r['Status']=='PASS','Recovery stage failed')
            for rel,h in r['Output_SHA256'].items():
                p=(folder/rel).resolve();need(p.is_relative_to(folder.resolve()),'Recovery output path escape');self.capture(p,h,'recovery output')
        need(all(receipts[i]['Ended_UTC']<=receipts[i+1]['Started_UTC'] for i in range(3)),'Recovery stage order differs')
        n=Path(__file__).parent/'Reviewed_Executed_Recovery_Notebook.ipynb';need(digest(n)==self.c['RECOVERY_NOTEBOOK_SHA256'],'Reviewed exported recovery notebook differs');nb=json.loads(n.read_text());cells=[c for c in nb['cells'] if c['cell_type']=='code']
        need([c.get('execution_count') for c in cells]==list(range(1,9)),'Recovery notebook execution metadata differs');need(not any(o.get('output_type')=='error' for c in cells for o in c.get('outputs',[])),'Recovery notebook stored errors')
        return 'All8 recovery cells executed in order,0 stored errors;15 output bindings verified. Recovery does not satisfy fresh full-modeling execution by itself.'
    def seed_table(self):
        t=read(self.tagged('FROZEN_SEEDS'));need(t.seed_id.is_unique,'Duplicate registered seed_id');return t.set_index('seed_id')
    def seed_for(self,cohort,rep,fold,component,registered):
        seed_id=cohort+'_r'+str(rep)+('_outer' if component=='OUTER_SPLIT' else '_f'+str(fold)+'_'+component)
        available(seed_id in registered.index,'Missing exact registered seed '+seed_id)
        row=registered.loc[seed_id];need(row.stochastic_component==component,'Seed role mismatch '+seed_id);value=int(float(row.seed))
        s=5*(rep-1)+fold-1;expected=42+100*(rep-1) if component=='OUTER_SPLIT' else {'INNER_CV':1000,'CANDIDATE_SAMPLING':2000,'ESTIMATOR':3000,'THRESHOLD_FOLDS':4000,'FINAL_CALIBRATION':7000}[component]+s
        need(value==expected,'Seed differs from frozen formula '+seed_id);return value
    def verify_inner(self,label,inner,pred,expected_units,registered,elastic=False):
        key='Procedure_ID' if 'Procedure_ID' in inner else 'Experiment_ID';pkey='Procedure_ID' if key=='Procedure_ID' and 'Procedure_ID' in pred else 'Experiment_ID'
        groups=list(inner.groupby([key,'Split_ID'],sort=False));need(len(groups)==expected_units,'Inner unit count differs '+label)
        need(set((a,b) for (a,b),g in groups)==set(zip(pred[pkey],pred.Split_ID)),'Prediction/inner unit coverage differs '+label)
        records=[]
        for (exp,sid),g in groups:
            match=re.fullmatch(r'(.+)__(MAIN|STABILITY)_r(\d+)__OUTER_f(\d+)',sid);need(match,'Unrecognized frozen split '+sid);cohort,phase,r,f=match.groups();r=int(r);f=int(f);domain='IBM' if cohort=='IBM' else 'HR'
            family=next((x for x in FAMILIES if '_'+x+'_' in exp),None);need(family,'Unknown procedure family '+exp)
            seed=self.seed_for(cohort,r,f,'CANDIDATE_SAMPLING',registered);expected=approved_candidates(domain,family,seed,elastic)
            need(set(g.Candidate_ID)==set(expected),'Full candidate set differs '+label+'/'+exp+'/'+sid)
            for cid,t in g.groupby('Candidate_ID',sort=False):
                need(len(t)==4 and set(t.Inner_Fold)=={'1','2','3','4'} and t.Parameters_JSON.nunique()==1,'Candidate inner coverage differs')
                need(json.loads(t.Parameters_JSON.iloc[0])==expected[cid],'Registered parameter combination differs '+label+'/'+cid)
            saved=pred[(pred[pkey]==exp)&pred.Split_ID.eq(sid)]
            for col,component in [('Outer_Seed','OUTER_SPLIT'),('Candidate_Sampling_Seed','CANDIDATE_SAMPLING'),('Estimator_Seed','ESTIMATOR'),('Calibration_Seed','FINAL_CALIBRATION'),('Threshold_Fold_Seed','THRESHOLD_FOLDS')]:
                value=self.seed_for(cohort,r,f,component,registered)
                available(col in saved,'Saved prediction seed column absent '+label+'/'+col)
                need(saved[col].astype(float).eq(value).all(),'Executed seed mismatch '+label+'/'+col+'/'+sid)
            self.seed_for(cohort,r,f,'INNER_CV',registered)
            records.append({'Branch':label,'Procedure':exp,'Split':sid,'Candidate_Seed':seed,'Candidates':len(expected),'Status':'PASS'})
        return records
    def candidates(self):
        def check_all():
            search=self.tagged('FROZEN_SEARCH');need(digest(search)==self.c['FROZEN_SEARCH_SHA256'],'Reviewed frozen search register differs')
            registered=self.seed_table();records=[]
            jobs=[('P9','Step4_Primary_Inner_Candidate_Scores.csv','Step4_Primary_Experiment_Predictions.csv',300),('P11','Step4_Shortlist_Stability_Inner_Candidate_Scores.csv','Step4_Shortlist_Stability_Predictions.csv',30),('P12.1','Step4_Phase12_inner.csv','Step4_Phase12_predictions.csv',300)]
            jobs +=[(label,'Step4_Phase12_inner.csv','Step4_Phase12_predictions.csv',n) for label,n in [('P12.2',60),('P12.3',300),('P12.6',210),('P12.7',30)]]
            for label,inf,pnf,n in jobs:
                # Target sensitivity uses Phase12 aggregate naming; resolve only a declared exact output.
                root=self.root(label);names=set(root.get('Outputs',root.get('Output_Files',{})))
                if label=='P12.1':
                    inf='Step4_Phase12_Inner_Candidate_Scores.csv' if 'Step4_Phase12_Inner_Candidate_Scores.csv' in names else inf
                    pnf='Step4_Phase12_Predictions.csv' if 'Step4_Phase12_Predictions.csv' in names else pnf
                i=self.recorded_output(label,inf);p=self.recorded_output(label,pnf)
                rows=self.verify_inner(label,i,p,n,registered,label=='P12.2');records.extend(rows);print('CANDIDATES',label,len(rows),'units independently matched',flush=True)
            # Fairness blind inner scores are saved per completed evaluation, not in aggregate reports.
            e=self.root('P13');base=e['Run_Directory'];receipts=self.mapping[self.mapping.Original_Source_Path.str.startswith(base+'/Blind_Units/')&self.mapping.Original_Source_Path.str.endswith('/Complete.json')]
            paths=sorted(set(receipts.Original_Source_Path));available(len(paths)==30,'Expected30 exact hash-mapped fairness completion receipts; found'+str(len(paths)))
            for logical in paths:
                receipt=json.loads(self.exact(logical).read_text());entry=receipt['Outputs']['inner'];i=read(self.exact(entry['Path'],entry['SHA256'],'fairness inner scores'));entry=receipt['Outputs']['predictions'];p=read(self.exact(entry['Path'],entry['SHA256'],'fairness saved predictions'));records.extend(self.verify_inner('P13_BLIND',i,p,1,registered))
            need(len(records)==1260,'Expected1260 completed modeling units across primary/stability/target/remaining/blind scopes');csvput(self.run/'Candidate_Seed_Reconciliation.csv',pd.DataFrame(records))
            return '1260 unit candidate sets and frozen seed formulas matched; exhaustive LR/RF and random.Random(seed).sample tree searches independently reconstructed. No candidates fitted.'
        self.check('ALL_REGISTERED_PARAMETER_LISTS_AND_SEEDS',check_all)
    def environments(self):
        baseline=self.root('P9')['Software'];results=[]
        def branch(label):
            e=self.root(label);path=e['Run_Directory']+'/Branch_Identity_Before_Execution.json';p=self.exact(path,e['Identity_SHA256'],'pre-execution branch identity');identity=json.loads(p.read_text())
            need(identity['Branch_ID']==label[1:] and identity['Recorded_Before_Fitting'] is True and identity['Code_SHA256']==e['Source_SHA256'],'Branch source/identity mismatch '+label)
            self.exact(e['Run_Directory']+'/Step4_Phase12_Executed_Source.py',e['Source_SHA256'],'historical executed branch source')
            required=identity['Required_Software'];needed={'Python','numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl'}
            for exp in identity['Experiments']:
                extra={'XGBoost':'xgboost','LightGBM':'lightgbm','CatBoost':'catboost'}.get(exp['Family'])
                if extra:needed.add(extra)
            need(set(required)==needed,'Applicable software scope changed '+label)
            need(all(required[k]==baseline[k] for k in needed-{'Python'}),'Applicable package drift '+label)
            need(required['Python'] in [baseline['Python'],'3.13.18'],'Unsupported Python drift '+label)
            patches=[(path,h) for path,h in e['Source_Hashes'].items() if '/Runtime_Compatibility/PYTHON_PATCH_' in path]
            if required['Python']!=baseline['Python']:
                available(len(patches)==1,'One recorded Python patch compatibility receipt required '+label)
                policy=json.loads(self.exact(*patches[0],role='Python patch compatibility receipt').read_text())
                need(policy['Historical_Python']=='3.13.16' and policy['New_Run_Python']=='3.13.18' and policy['All_300_Saved_Reference_Units_Revalidated'] is True and policy['Shared_Readiness_Passed'] is True,'Python patch receipt applicability differs')
                need(all(policy['Actual_Runtime'][k]==required[k] for k in needed),'Branch environment differs from recorded actual readiness environment')
            for logical,h in identity['Input_Source_Hashes'].items():
                if any(x in PurePosixPath(logical).name.lower() for x in ['decision','amend','block','scope','reconciliation']):self.exact(logical,h,'branch scope/block/amendment record')
            results.append({'Branch':label,'Software':canonical(required),'Source_SHA256':identity['Code_SHA256'],'Status':'PASS'})
            return 'Pre-execution source identity, applicable package pins, actual patch readiness receipt and scope/block records verified for '+label
        for label in ['P12.2','P12.3','P12.6','P12.7']:self.check('ENVIRONMENT_'+label,lambda label=label:branch(label))
        def optimization():
            en=self.root('P12.2')['Optimization_Amendment'];registration=json.loads(self.exact(en['Registration']['Path'],en['Registration']['SHA256'],'Elastic-Net registration before amended fitting').read_text());self.exact(en['Additional_Executed_Source']['Path'],en['Additional_Executed_Source']['SHA256'],'executed selected-refit amendment source')
            need(registration['Recorded_Before_Amended_Fitting'] is True and registration['Decision']==en['Decision'] and registration['Original_Branch_Identity_SHA256']==self.root('P12.2')['Identity_SHA256'],'Elastic-Net amendment registration conflict')
            combined=hashlib.sha256((en['Original_Source_SHA256']+'\n'+en['Additional_Executed_Source']['SHA256']+'\n'+en['Registration']['SHA256']).encode()).hexdigest();need(combined==en['Full_Execution_Identity_SHA256'],'Combined original+amendment execution identity mismatch')
            for path,h in en['Preserved_Failure_File_Hashes'].items():self.exact(path,h,'preserved original convergence failure')
            need(en['Decision']['Decided_By']=='Hawraa Slaiman' and en['Decision']['Decision_Date']=='2026-10-29','Recorded optimization decision identity differs')
            return 'Exact source, registration, original failure files and combined execution identity verified; inner search5000 vs selected-refit20000 preserved.'
        self.check('ELASTIC_NET_OPTIMIZATION_AMENDMENT',optimization)
        def other(label):
            e=self.root(label);software=e.get('Software',e.get('Actual_Observed_Software'));available(software,'No recorded modeling software in '+label)
            needed={'Python','numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl'}
            if label in ['P11','P12.1']:needed.add('xgboost')
            if label=='P12.1':needed.update(['lightgbm','catboost'])
            need(all(software[k]==baseline[k] for k in needed-{'Python'}),'Applicable historical package drift '+label)
            if label!='P13':need(software['Python']==baseline['Python'],'Undocumented historical Python drift '+label)
            else:
                need(software['Python']=='3.13.18','P13 Python differs from confirmed patch')
                # The report does not hash-bind its Configuration.json. Observe it now, compare its
                # decision with the existing researcher-confirmed prepared config, and label this basis.
                p=Path(e['Run_Directory'])/'Configuration.json';available(p.is_file(),'Exact fairness configuration missing: '+str(p));config=json.loads(p.read_text())
                prepared=Path(__file__).parent/'Recorded_Phase13_Configuration.json';need(digest(prepared)==self.c['RECORDED_P13_CONFIG_SHA256'],'Existing prepared Phase13 configuration identity differs')
                decision=config['PYTHON_PATCH_DECISION'];need(decision==json.loads(prepared.read_text())['PYTHON_PATCH_DECISION'],'P13 specific confirmed patch decision differs')
                self.capture(p,digest(p),'NEW_OBSERVED_HASH_OF_EXISTING_P13_CONFIG_COMPARED_WITH_RECORDED_RESEARCHER_DECISION_NOT_NEW_APPROVAL')
                for cohort in ['IBM','HR_Primary']:
                    matches=self.mapping[self.mapping.Original_Source_Path.str.startswith(e['Run_Directory']+'/Blind_Units/'+('IBM_Extended_LR_PRIMARY' if cohort=='IBM' else 'HR_Primary_Core_LR_PRIMARY'))&self.mapping.Original_Source_Path.str.endswith('/Complete.json')]
                    logicals=sorted(set(matches.Original_Source_Path));available(len(logicals)==15,'Expected15 hash-mapped blind completion receipts for '+cohort)
                    identities=set()
                    for logical in logicals:
                        receipt=json.loads(self.exact(logical).read_text());identities.add(receipt['Blind_Identity_SHA256'])
                    need(len(identities)==1,'Conflicting blind environment identities '+cohort)
                    identity=json.loads(self.exact(e['Run_Directory']+'/Blind_Identities/'+cohort+'.json',identities.pop(),'blind pre-fit environment identity').read_text());need(identity['Environment']==software and identity['Executed_Source_SHA256']==e['Executed_Source']['SHA256'],'Blind identity/recorded environment differs '+cohort)
            results.append({'Branch':label,'Software':canonical({k:software[k] for k in needed}),'Status':'PASS'})
            return 'Exact applicable modeling packages and recorded Python scope verified '+label+'; unused family packages do not block.'
        for label in ['P11','P12.1','P13']:self.check('ENVIRONMENT_'+label,lambda label=label:other(label))
        csvput(self.run/'Branch_Environment_Amendment_Reconciliation.csv',pd.DataFrame(results))
        def combined():
            bad=[r for r in self.rows if r['Status']!='PASS']
            if any(r['Status']=='FAIL' for r in bad):raise ValueError('Component inconsistencies: '+', '.join(r['Check_ID']+': '+r['Details'] for r in bad))
            available(not bad,'Unresolved components: '+', '.join(r['Check_ID']+': '+r['Details'] for r in bad))
            return 'Applicable saved execution environments, specific Python patch receipts, researcher scope records and Elastic-Net optimization amendment identities reconciled. No supervisor approval inferred.'
        self.check('DEVIATIONS_AND_EXECUTION_ENVIRONMENTS',combined)
    def optional_resolution(self,key,required_bindings):
        spec=self.c['RESOLUTION_RECORDS'].get(key);available(spec,'No existing attributed resolution record configured for '+key+'. '+self.c['OPEN_ACTIONS'].get(key,''))
        record=json.loads(self.capture(spec['Path'],spec['SHA256'],'existing '+key+' review/acceptance record').read_text())
        need(record.get('Check_ID')==key and record.get('Status')=='PASS','Resolution targets another requirement or is not PASS')
        available(all(record.get(k) for k in ['Reviewer','Reviewed_At','Method','Findings','Limitations','Evidence']),'Resolution needs reviewer/date/method/findings/limitations/exact evidence bindings')
        bindings={x['Path']:x['SHA256'] for x in record['Evidence']};need(all(bindings.get(p)==h for p,h in required_bindings.items()),'Resolution does not bind current controlling evidence')
        for p,h in bindings.items():self.exact(p,h,'attributed resolution input')
        if key=='HISTORICAL_END_TO_END_REQUIREMENT':
            available(record.get('Resolution_Type') in ['REVIEWED_FULL_MODELING_EXECUTION','GOVERNANCE_ACCEPTED_REQUIREMENT_AMENDMENT'],'Resolution must explicitly distinguish full modeling execution from accepted governance amendment')
            available(record.get('Acceptance_Authority_And_Scope_Reviewed') is True and record.get('Acceptance_Record'),'An existing acceptance/authority review with exact acceptance record is required; recovery output or a newly invented approval is insufficient')
            acceptance_path=self.capture(record['Acceptance_Record']['Path'],record['Acceptance_Record']['SHA256'],'existing execution/requirement acceptance evidence');acceptance=json.loads(acceptance_path.read_text())
            available(acceptance.get('Governing_Plan_SHA256') in set(required_bindings.values()) and acceptance.get('Requirement_ID')=='FINAL_NOTEBOOK_RESTARTED_RUNTIME_EXECUTION','Acceptance evidence must identify this exact governing plan and final-notebook requirement')
            if record['Resolution_Type']=='GOVERNANCE_ACCEPTED_REQUIREMENT_AMENDMENT':
                available(acceptance.get('Decision')=='ACCEPTED_AMENDMENT' and acceptance.get('Accepted_Execution_Scope')=='SAVED_RESULT_RECOVERY_WITH_VERIFIED_HISTORICAL_TRAINING_EVIDENCE','Existing amendment must explicitly accept the recovery scope as a change to this requirement')
                available(all(acceptance.get(k) for k in ['Accepted_By','Accepted_At','Authority_Basis','Authority_Evidence','Scope_Limitations']),'Amendment acceptance must document actual acceptance attribution/date, governing authority evidence and scope limits')
                for entry in acceptance['Authority_Evidence']:self.exact(entry['Path'],entry['SHA256'],'governing acceptance authority evidence')
            else:
                available(acceptance.get('Full_Modeling_Execution') is True and acceptance.get('Restarted_Runtime') is True and acceptance.get('Stored_Errors')==0 and acceptance.get('Predictive_Model_Fits',0)>0,'Existing execution record must establish complete restarted-runtime modeling, not recovery-only execution')
                available(acceptance.get('Executed_Notebook') and acceptance.get('Planned_Output_Files'),'Full execution needs the exact executed notebook and all planned output identities')
                item=acceptance['Executed_Notebook'];notebook=json.loads(self.exact(item['Path'],item['SHA256'],'reviewed full-modeling executed notebook').read_text());cells=[x for x in notebook['cells'] if x['cell_type']=='code' and ''.join(x.get('source',[])).strip()]
                counts=[x.get('execution_count') for x in cells];available(cells and all(isinstance(x,int) for x in counts) and all(a<b for a,b in zip(counts,counts[1:])),'Full-modeling notebook ordered execution metadata is insufficient')
                need(not any(o.get('output_type')=='error' for x in cells for o in x.get('outputs',[])),'Full-modeling notebook has stored errors')
                for entry in acceptance['Planned_Output_Files']:self.exact(entry['Path'],entry['SHA256'],'reviewed full-modeling planned output')
        elif key=='FINAL_REPORT_VISUAL_REVIEW':
            available(record.get('Reviewed_All_Sections_And_Tables') is True and record.get('Review_Type')=='ACTUAL_RENDERED_VISUAL_REVIEW','An actual rendered review of all sections/tables is required; HTML parsing alone is insufficient')
        return 'Reused existing attributed substantive review, with current full-hash evidence bindings: '+record['Findings']+' Limits: '+record['Limitations']
    def assess(self):
        # Incorporate only completed, immutable stage results bound to this source/config.
        tables=[]
        for stage in STAGES[:-1]:
            receipt=json.loads((self.run/(stage+'_Receipt.json')).read_text());need(receipt['Source_SHA256']==self.c['ASSESSMENT_SOURCE_SHA256'] and receipt['Configuration_SHA256']==digest(self.run/'Configuration.json'),'Assessment stage identity conflict')
            for rel,h in receipt['Outputs'].items():need(digest(self.run/rel)==h,'Assessment-stage output changed: '+rel)
            tables.append(read(self.run/(stage+'_Checks.csv')))
        prior=read(self.run/'Preserved_Prior_Verification_Checks.csv');need(prior.Check_ID.is_unique,'Original checks not unique')
        plan=self.tagged('GOVERNING_FROZEN_PLAN');originalplan=next(x for x in self.cfg['AUTHORITIES'] if 'GOVERNING_FROZEN_PLAN' in x.get('Role',''));planbind={originalplan['Path']:digest(plan)}
        html=self.bound('06_Reports/Step4_Final_Internal_Modeling_Report.html')
        # The HTML was separately bound by the Phase15 inventory; expose its exact path for a visual reviewer.
        visualbind={str(html):digest(html)}
        self.check('FINAL_REPORT_VISUAL_REVIEW',lambda:self.optional_resolution('FINAL_REPORT_VISUAL_REVIEW',visualbind),method='EXISTING_ATTRIBUTED_VISUAL_REVIEW_REQUIRED')
        self.check('HISTORICAL_END_TO_END_REQUIREMENT',lambda:self.optional_resolution('HISTORICAL_END_TO_END_REQUIREMENT',planbind),method='EXISTING_SUBSTANTIVE_EXECUTION_OR_GOVERNANCE_ACCEPTANCE_REVIEW_REQUIRED')
        for key in ['STEP5_STRICT','STEP5_EXPANDED','STEP5_SOURCE_TRAINING_TRANSFORM']:
            self.check(key,lambda key=key:self.optional_resolution(key,planbind),scope='STEP5',method='EXISTING_TRANSFER_SCOPE_AND_UNIT_REVIEW_REQUIRED')
        updates=pd.concat(tables+[pd.DataFrame(self.rows)],ignore_index=True);need(updates.Check_ID.is_unique,'Duplicate supplement checks')
        integrated=prior.drop(columns=[x for x in ['Original_Check_Status'] if x in prior]).copy();integrated['Original_Status']=integrated.Status;integrated['Assessment_Action']='PRESERVED_ORIGINAL_AUDIT_RESULT';integrated['Assessment_Evidence_Type']='REUSED_ORIGINAL_AUDIT_CHECK'
        for u in updates.to_dict('records'):
            hit=integrated.Check_ID.eq(u['Check_ID'])
            if hit.any():
                # Never erase a demonstrated FAIL with missing evidence. A supported new PASS can resolve it transparently.
                old=integrated.loc[hit,'Status'].iloc[0]
                if old=='FAIL' and u['Status']=='NOT_VERIFIED':continue
                for col,value in u.items():integrated.loc[hit,col]=value
                integrated.loc[hit,'Assessment_Action']='VERSIONED_REASSESSMENT_OR_CORRECTION';integrated.loc[hit,'Assessment_Evidence_Type']=u['Evidence_Type']
            else:
                integrated=pd.concat([integrated,pd.DataFrame([dict(u,Original_Status='NOT_IN_ORIGINAL_AUDIT',Assessment_Action='ADDITIONAL_CHECK',Assessment_Evidence_Type=u['Evidence_Type'])])],ignore_index=True)
        integrated=integrated.fillna('');need(set(integrated.Status)<={'PASS','FAIL','NOT_VERIFIED','NOT_APPLICABLE'},'Unexpected integrated status')
        required=integrated.Criticality.eq('CRITICAL');core=integrated[required&integrated.Scope.eq('STEP4')];transfer=integrated[required&integrated.Scope.eq('STEP5')]
        ready4=bool(len(core)>0 and core.Status.eq('PASS').all());ready5=bool(ready4 and len(transfer)>0 and transfer.Status.eq('PASS').all())
        csvput(self.run/'Step4_Phase16_Integrated_Assessment.csv',integrated)
        pending=integrated[required&~integrated.Status.eq('PASS')];csvput(self.run/'Step4_Phase16_Required_Open_Items.csv',pending)
        result={'Step4_Technical_Status':'STEP4_TECHNICALLY_VERIFIED' if ready4 else 'STEP4_NOT_VERIFIED','Step5_Handoff_Status':'STEP5_HANDOFF_READY' if ready5 else 'STEP5_HANDOFF_NOT_READY','Ready_To_Finalize_New_Package':ready4 and ready5,'Required_Open_Checks':pending.Check_ID.tolist(),'Original_Package_Modified':False,'Original_Audit_Modified':False,'No_Training':True,'Assessment_Source_SHA256':self.c['ASSESSMENT_SOURCE_SHA256'],'Configuration_SHA256':digest(self.run/'Configuration.json'),'Report_Visual_Review_Target':str(html),'Report_Visual_Review_Target_SHA256':digest(html),'Governing_Plan':planbind,'Resolution_Record_Validation_Limit':'Record hashes/required structure and exact bindings checked. Substantive external authority/methodology acceptance is the responsibility of the attributed reviewer, not inferred from a boolean or from recovery success.'}
        put(self.run/'Assessment_Gate.json',jb(result))
        text='<!doctype html><html lang="en"><meta charset="utf-8"><title>Phase16 integrated assessment</title><style>body{font:16px/1.5 system-ui;margin:30px;color:#173044}table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ccd6dc;padding:8px;text-align:left}th{background:#eaf1f5}.scroll{overflow:auto}</style><h1>Step4 — Phase16 integrated assessment</h1><p>'+escape(result['Step4_Technical_Status']+' | '+result['Step5_Handoff_Status'])+'</p><p>Original statuses are preserved. Hash-bound previous audits/reviews are labeled as reused; candidate/seed and amendment checks are targeted new checks. No modeling or transfer experiment was launched. Recovery is not fresh full-modeling execution.</p><h2>Required open items</h2><div class="scroll">'+pending[['Check_ID','Scope','Status','Details','Required_Action']].to_html(index=False)+'</div><h2>All requirements</h2><div class="scroll">'+integrated[['Check_ID','Scope','Criticality','Original_Status','Status','Details','Assessment_Action']].to_html(index=False)+'</div></html>'
        put(self.run/'Step4_Phase16_Integrated_Assessment.html',text.encode());print(json.dumps(result,indent=2),flush=True)

def load_stage_bindings(run,c):
    sources={};captured={};receipts=[]
    for stage in STAGES:
        p=run/(stage+'_Receipt.json');available(p.is_file(),'Assessment stage not completed: '+stage);r=json.loads(p.read_text());need(r['Source_SHA256']==c['ASSESSMENT_SOURCE_SHA256'] and r['Configuration_SHA256']==digest(run/'Configuration.json'),'Stage source/config identity changed')
        need(r['Stage']==stage,'Assessment stage label conflict');receipts.append(r)
        for rel,h in r['Outputs'].items():need(digest(run/rel)==h,'Assessment output changed '+rel)
        for p,h in json.loads((run/(stage+'_Sources.json')).read_text()).items():need(p not in sources or sources[p]==h,'Conflicting source identities');sources[p]=h
        captured.update(json.loads((run/(stage+'_Captured.json')).read_text()))
    need(all(receipts[i]['Ended_UTC']<=receipts[i+1]['Started_UTC'] for i in range(len(receipts)-1)),'Assessment stages were not executed in order')
    return sources,captured

def finalize_new(c,run):
    run=Path(run);load_stage_bindings(run,c);gate=json.loads((run/'Assessment_Gate.json').read_text());table=read(run/'Step4_Phase16_Integrated_Assessment.csv')
    required=table[table.Criticality.eq('CRITICAL')&table.Scope.isin(['STEP4','STEP5'])]
    need(type(gate.get('Ready_To_Finalize_New_Package')) is bool,'Finalization gate must contain a JSON boolean, never a string')
    if gate['Ready_To_Finalize_New_Package'] is not True or not len(required) or not required.Status.eq('PASS').all():
        print('FINALIZATION BLOCKED — no package created or modified. Required open checks:',', '.join(gate['Required_Open_Checks']),flush=True);return
    resolution=c['RESOLUTION_RECORDS'].get('HISTORICAL_END_TO_END_REQUIREMENT');need(resolution,'Final execution resolution is absent')
    record=json.loads(Path(resolution['Path']).read_text());need(digest(resolution['Path'])==resolution['SHA256'],'Final execution review changed since assessment')
    if record['Resolution_Type']=='REVIEWED_FULL_MODELING_EXECUTION':
        acceptance=json.loads(Path(record['Acceptance_Record']['Path']).read_text());need(digest(record['Acceptance_Record']['Path'])==record['Acceptance_Record']['SHA256'],'Execution acceptance changed')
        item=acceptance['Executed_Notebook'];nbpath=Path(item['Path']);need(digest(nbpath)==item['SHA256'],'Accepted executed notebook changed');nbbytes=nbpath.read_bytes();execution_scope='REVIEWED_FULL_MODELING_EXECUTION'
    else:
        nbpath=run/'Reviewed_Executed_Recovery_Notebook.ipynb';need(digest(nbpath)==c['RECOVERY_NOTEBOOK_SHA256'],'Accepted recovery notebook changed');nbbytes=nbpath.read_bytes();execution_scope='GOVERNANCE_ACCEPTED_SAVED_RESULT_RECOVERY_NOT_FRESH_TRAINING'
    # Check original package against all recorded Phase15 file identities before making a new version.
    original=Path(c['PACKAGE_DIR']).resolve();e=json.loads((original/'08_Final_Verification/Step4_Phase15_Run_Evidence.json').read_text());need(digest(original/'08_Final_Verification/Step4_Phase15_Run_Evidence.json')==c['PHASE15_EVIDENCE_SHA256'],'Phase15 evidence changed')
    expected=dict(e['Stable_Content_Hashes']);expected.update({'08_Final_Verification/'+name:h for name,h in e['Final_Control_Hashes_Excluding_This_Evidence'].items()});expected['08_Final_Verification/Step4_Phase15_Run_Evidence.json']=c['PHASE15_EVIDENCE_SHA256']
    target=original.parent/('PACKAGE_PHASE16_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);need(target.parent==original.parent and target!=original,'Unsafe package target')
    need(not target.resolve().is_relative_to(run.resolve()) and not original.is_relative_to(run.resolve()),'The package/version target must be outside the assessment workspace; recursive evidence copying is not allowed')
    # Fully hash before copying; preserve an unexpected original rather than overwrite or delete it.
    actual={p.relative_to(original).as_posix() for p in original.rglob('*') if p.is_file()};need(actual==set(expected),'Original package has added/missing files; create an explicitly reviewed lineage instead of ignoring them')
    for i,(rel,h) in enumerate(expected.items(),1):
        p=(original/rel).resolve();need(p.is_relative_to(original) and digest(p)==h,'Original package changed: '+rel)
        if i%500==0:print('ORIGINAL PACKAGE RECHECK',i,'/',len(expected),flush=True)
    target.mkdir(exist_ok=False)
    for i,(rel,h) in enumerate(expected.items(),1):
        src=(original/rel).resolve();dest=target/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest);need(digest(dest)==h,'Versioned copy mismatch '+rel)
        if i%500==0:print('VERSIONED COPY',i,'/',len(expected),flush=True)
    supplement=target/'08_Final_Verification'/'Integrated_Phase16_Assessment';supplement.mkdir()
    # Only immutable completed stage evidence is copied. The open finalizer log stays outside the package.
    for p in run.rglob('*'):
        if p.is_file() and p.name not in ['finalize_Console.log','download_Console.log'] and not p.name.startswith('Package_Finalization_'):
            dest=supplement/p.relative_to(run);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    controls=target/'08_Final_Verification';history=controls/'Phase15_Historical_Controls';history.mkdir(exist_ok=True)
    for name in ['Step4_Final_Artifact_Inventory.csv']:
        p=controls/name
        if p.exists():shutil.copyfile(p,history/name)
    evidence=dict(gate,Original_Package=str(original),New_Package=str(target),Original_Phase15_Evidence_SHA256=c['PHASE15_EVIDENCE_SHA256'],Finalized_At=datetime.now(timezone.utc).isoformat(),Original_Files_Unchanged=True)
    put(controls/'Step4_Final_Verification_Run_Evidence.json',jb(evidence))
    # Include the exact accepted execution artifact under the required name, with its scope explicit.
    put(target/'07_Code_and_Execution_Evidence/Step4_Internal_Modeling_Final.ipynb',nbbytes)
    put(target/'README_PHASE16_FINAL.txt',('Current controls:08_Final_Verification/Step4_Final_Verification_Run_Evidence.json and Step4_Verification_Report.csv.\nOriginal Phase15 README and scientific reports are preserved as historical evidence. Read the Integrated_Phase16_Assessment supplement for current check resolutions.\nAccepted final-notebook execution scope: '+execution_scope+'\nNo training was launched by this assessment/finalization. Technical/transfer readiness is not supervisor approval or deployment approval.\nOriginal package: '+str(original)+'\n').encode())
    # Preserve original content and attach the integrated review; do not silently rewrite historical reports.
    shutil.copyfile(run/'Step4_Phase16_Integrated_Assessment.csv',controls/'Step4_Verification_Report.csv')
    files=[]
    for p in sorted(target.rglob('*')):
        if p.is_file() and p!=controls/'Step4_Final_Hashes.csv' and p!=controls/'Step4_Final_Artifact_Inventory.csv':files.append({'Package_Relative_Path':p.relative_to(target).as_posix(),'Bytes':p.stat().st_size,'SHA256':digest(p)})
    inventory=controls/'Step4_Final_Artifact_Inventory.csv';csvput(inventory,pd.DataFrame(files+[{'Package_Relative_Path':inventory.relative_to(target).as_posix(),'Bytes':'SELF_EXCLUDED','SHA256':'SELF_EXCLUDED'}]));files.append({'Package_Relative_Path':inventory.relative_to(target).as_posix(),'Bytes':inventory.stat().st_size,'SHA256':digest(inventory)})
    hashes=controls/'Step4_Final_Hashes.csv';csvput(hashes,pd.DataFrame(files))
    for row in files:need(digest(target/row['Package_Relative_Path'])==row['SHA256'],'New package final readback mismatch')
    need(set(r['Package_Relative_Path'] for r in files)=={p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file() and p!=hashes},'Final hash coverage mismatch')
    put(run/('Package_Finalization_'+uuid.uuid4().hex+'.json'),jb({'New_Package':str(target),'Original_Package_Unchanged':True,'Final_Hash_List_SHA256':digest(hashes),'Status':'FINAL_HASH_READBACK_PASS','Hash_List_Self_Exclusion':str(hashes)}));print('FINALIZED NEW PACKAGE:',target,flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--run',required=True);parser.add_argument('--stage',required=True);x=parser.parse_args();c=json.loads(Path(x.config).read_text());run=Path(x.run)
    need(digest(__file__)==c['ASSESSMENT_SOURCE_SHA256'],'Assessment source changed');need(digest(Path(__file__).parent/'recovery_library.py')==c['RECOVERY_SOURCE_SHA256'],'No-fitting recovery dependency changed')
    if x.stage=='finalize':finalize_new(c,run);return
    need(x.stage in STAGES,'Unknown stage');start=datetime.now(timezone.utc).isoformat();job=Assessment(c,run);getattr(job,x.stage)()
    csvput(run/(x.stage+'_Checks.csv'),pd.DataFrame(job.rows));put(run/(x.stage+'_Sources.json'),jb(job.used));put(run/(x.stage+'_Captured.json'),jb(job.captured))
    # Bind all files emitted by this stage, including source/evidence copies, before later assessment/finalization.
    names=[p.relative_to(run).as_posix() for p in run.rglob('*') if p.is_file() and p.name not in [x.stage+'_Console.log',x.stage+'_Receipt.json'] and not p.name.endswith('_Console.log')]
    output={name:digest(run/name) for name in names};put(run/(x.stage+'_Receipt.json'),jb({'Stage':x.stage,'Started_UTC':start,'Ended_UTC':datetime.now(timezone.utc).isoformat(),'Source_SHA256':c['ASSESSMENT_SOURCE_SHA256'],'Configuration_SHA256':digest(Path(x.config)),'Outputs':output,'Checks_Executed':len(job.rows),'No_Training':True}));print('Completed stage:',x.stage,flush=True)
if __name__=='__main__':main()
