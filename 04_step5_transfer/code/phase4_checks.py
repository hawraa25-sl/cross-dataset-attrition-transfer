"""Compensation implementation verification only; never fits predictive estimators."""
from phase4_core import *
import sys,importlib.util,importlib.metadata as md,platform

CHECKS=[('P4_AUTHORITY','Exact frozen v5, compensation register and completed Phase3','IDENTITY_BINDING'),
('P4_REUSE_D0','Reuse rank, preprocessing and input-unit checks after identity binding','REUSED_D0_PHASE2'),
('P4_REFERENCE_POPULATIONS','Bind separate complete IBM/HR references before target eligibility','NEW_REFERENCE_BINDING'),
('P4_PARTITION_ISOLATION','Explicit source-partition helper excludes validation/external rows','NEW_SYNTHETIC_CHECK'),
('P4_INVALID_TRANSFORM','Invalid inputs rejected during transform in all representations','NEW_SYNTHETIC_CHECK'),
('P4_RAW_BRANCH','Raw-monthly pass-through with no extra pay conversion/distribution fit','NEW_SYNTHETIC_CHECK'),
('P4_TRANSDUCTIVE_ROUTING','Separate-domain source-to-external percentile routing','NEW_MISSING_INTEGRATION_CHECK'),
('P4_AUDIT_CONTRACT','Record implementation coverage and later per-fit audit requirements','NEW_OUTPUT'),
('P4_PRESERVATION','Recheck consumed original bytes','IDENTITY_READBACK'),
('P4_REPORT_READBACK','Evidence-linked report and observed results readback','NEW_OUTPUT')]

class Phase4(Core):
    def load_module(self,name,b):
        p=self.put('verified_code/'+name+'.py',b);loader=importlib.util.spec_from_file_location(name+'_'+self.id,p)
        module=importlib.util.module_from_spec(loader);sys.modules[loader.name]=module
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:loader.loader.exec_module(module)
        finally:sys.dont_write_bytecode=old
        return module

    def anchor(self):
        need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Actual mounted Colab required')
        receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'));self.control('FROZEN_PLAN')
        need(commit['Status']=='VERIFIED_RESEARCHER_FREEZE' and commit['Receipt']['SHA256']==self.spec['Controls']['FREEZE_RECEIPT']['SHA256'],'Freeze not verified')
        need(receipt['Selected_Plan_SHA256']==self.spec['Controls']['FROZEN_PLAN']['SHA256'],'Wrong v5 plan')
        for role,rr in [('FROZEN_INPUT_MANIFEST','GOV_REGISTER_2'),('COMPENSATION_REGISTER','GOV_REGISTER_4')]:
            pin=self.spec['Controls'][role];need(any(a['Role']==rr and a['Frozen_Snapshot']['Exact_Path']==pin['Path'] and a['Frozen_Snapshot']['SHA256']==pin['SHA256'] for a in receipt['Frozen_Specification_Artifacts']),'Register not frozen '+role)
        _,manifest=parse(self.control('FROZEN_INPUT_MANIFEST'));self.input_pins={r['Input_Role']:r for r in manifest}
        need(len(self.input_pins)==len(manifest),'Duplicate input roles')
        self.comp_bytes=self.control('COMPENSATION_REGISTER');_,register=parse(self.comp_bytes)
        need([r['Representation'] for r in register]==['Inductive source rank','Transductive percentile','Raw monthly'],'Compensation representations differ')
        need(all(r['Implementation_Code_SHA256']==self.input_pins['RANK_CODE']['Recorded_SHA256'] for r in register),'Registered rank identity conflict')
        summary=json.loads(self.control('PHASE3_SUMMARY'));_,report=parse(self.control('PHASE3_REPORT'))
        need(summary['Phase3_Status']=='COMPLETE_FEATURE_ALIGNMENT' and len(report)==10 and all(r['Status']=='PASS' for r in report),'Phase3 not complete')
        need(summary['Report']['SHA256']==self.spec['Controls']['PHASE3_REPORT']['SHA256'],'Phase3 summary/report mismatch')
        self.progress_bytes=self.control('PHASE3_PROGRESS');self.p3sources=json.loads(self.control('PHASE3_SOURCES'))
        self.control('PHASE3_SCHEMA');self.control('PHASE3_CONSISTENCY')
        return {'Plan':self.sources['FROZEN_PLAN'],'Compensation_register':self.sources['COMPENSATION_REGISTER'],'Phase3':self.sources['PHASE3_SUMMARY'],'Methods_changed':False}

    def reuse(self):
        report=parse(self.control('D0_REPORT'))[1]
        for cid in ['D0_RANK_COMPATIBILITY','D0_PREPROCESS_COMPATIBILITY','D0_TRAINING_DATA_GUARDS']:
            need(len([r for r in report if r['Check_ID']==cid and r['Status']=='PASS'])==1,'Prior D0 check unavailable '+cid)
        rank=json.loads(self.control('D0_RANK_CHECK'));rankresults=json.loads(self.control('D0_RANK_RESULTS'))
        pre=json.loads(self.control('D0_PREPROCESS_CHECK'));pres=json.loads(self.control('D0_PREPROCESS_RESULTS'))
        for check,results,role,n in [(rank,rankresults,'D0_RANK_RESULTS',5),(pre,pres,'D0_PREPROCESS_RESULTS',4)]:
            need(check['Status']=='PASS' and len(results)==n and all(r['Status']=='PASS' for r in results),'Prior compatibility suite incomplete')
            need(check['Observed']['Results']['SHA256']==self.spec['Controls'][role]['SHA256'],'Prior check/result binding differs')
        self.control('D0_TRAINING_GUARDS');self.control('D0_SUBSET_GUARDS')
        unit=json.loads(self.control('P2_UNIT_CHECK'));need(unit['Status']=='PASS','Phase2 units not PASS')
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            pin=self.input_pins[role];need(role in self.p3sources and self.p3sources[role]['Recorded_Path']==pin['Path'] and self.p3sources[role]['Observed_SHA256']==pin['Recorded_SHA256'],'Phase3 input identity differs '+role)
            head,rows=parse(self.input(role));self.data[role]={'heads':head,'rows':rows}
        rankbytes=self.input('RANK_CODE');clarification=self.input('COMPENSATION_CLARIFICATION');self.put('registered_rules/Compensation_Clarification.json',clarification)
        d0bytes=self.control('D0_CODE');self.rank=self.load_module('registered_compensation_rank',rankbytes);self.adapter=self.load_module('reviewed_d0_adapter',d0bytes)
        self.adapter.RANK_CLASS=self.rank.SourceTrainingRank
        # Module import defines functions/classes only; Gate, fixture suites, LR and
        # calibration fitting are never called. New fits below are synthetic transformers.
        environment={'Python':sys.version,'Platform':platform.platform(),'Packages':{p:md.version(p) for p in ['numpy','pandas','scipy','scikit-learn','joblib','threadpoolctl']}}
        prior_environment=json.loads(self.control('D0_ENVIRONMENT'))
        environment['D0_Pinned_Packages']=prior_environment['Pinned_Packages']
        environment['Core_Package_Versions_Match_D0']=environment['Packages']==prior_environment['Pinned_Packages']
        environment['Python_Major_Minor_Matches_D0']=sys.version.split()[0].split('.')[:2]==prior_environment['Python'].split()[0].split('.')[:2]
        environment['Local_Fixture_Only_Environment_Exemption']=self.fixture
        self.save('Phase4_Actual_Environment.json',environment)
        need(self.fixture or (environment['Core_Package_Versions_Match_D0'] and environment['Python_Major_Minor_Matches_D0']),
            'Runtime versions differ from the pinned D0 environment; saved compatibility tests cannot establish compatibility here. See Phase4_Actual_Environment.json. Restore the reviewed environment or run and review the affected synthetic suites in the changed environment; no packages were changed automatically.')
        coverage=[]
        for r in rankresults+pres:coverage.append({'Existing_Test':r['Test'],'Prior_Status':r['Status'],'Phase4_Action':'REUSED_NOT_RERUN','Supporting_Result':json.dumps(self.sources['D0_RANK_RESULTS'] if r in rankresults else self.sources['D0_PREPROCESS_RESULTS'])})
        self.table('Step5_Compensation_Existing_Test_Reuse.csv',coverage,list(coverage[0]))
        return {'Reused_rank_tests':5,'Reused_preprocessing_tests':4,'Existing_training_subset_guards':'REUSED, not rerun','Units':'Reused Phase2 IBM unchanged / HR Salary divided by12','Active_files_rebound':4,'D0_predictive_fit_routines_called':False,'Current_environment':environment}

    def populations(self):
        records=[];self.refmeta={}
        for domain,n in [('IBM',1470),('HR',311)]:
            rows=self.data[domain+'_EXPANDED']['rows'];ids=[r['Row_ID'] for r in rows]
            need(len(rows)==n and len(set(ids))==n and all(i.startswith(domain+'_ROW_') for i in ids),'Complete-domain reference invalid '+domain)
            values=[float(number(r['Compensation_Raw_Monthly'])) for r in rows]
            need(all(math.isfinite(v) for v in values),'Invalid reference compensation '+domain)
            p=self.save('private_evidence/'+domain+'_Fixed_Reference_Row_IDs.json',ids)
            record={'Domain':domain,'N':n,'Input_Path':self.sources[domain+'_EXPANDED']['Path'],'Input_SHA256':self.sources[domain+'_EXPANDED']['Observed_SHA256'],
                'Ordered_Row_ID_SHA256':digest(ids),'Sorted_Row_ID_SHA256':digest(sorted(ids)),'Row_ID_Pay_Pairs_SHA256':digest(sorted(zip(ids,values))),
                'Reference_ID_Evidence_Path':str(p),'Reference_ID_Evidence_SHA256':sha(p),'Labels_Consumed':False,'Before_Target_Eligibility':True,
                'Covariate_Access':'Complete unlabeled domain includes validation covariates; separate-domain transductive exception only','Percentile_Values_Materialized':False}
            records.append(record);self.refmeta[domain]=record
        need(not set([r['Row_ID'] for r in self.data['IBM_EXPANDED']['rows']])&set([r['Row_ID'] for r in self.data['HR_EXPANDED']['rows']]),'Domain IDs overlap')
        p=self.table('Step5_Compensation_Reference_Populations.csv',records,list(records[0]))
        return {'Populations':self.ref(p),'IBM_N':1470,'HR_N':311,'Reference_percentiles_computed':False,'Private_ID_lists':'Saved with hashes, excluded from review ZIP; original employee inputs not copied','Source_rank_scope':'Only explicit source-training partition; complete references must never enter this principal branch'}

    def rejected(self,fn):
        try:fn()
        except (ValueError,TypeError,OverflowError):return True
        raise ValueError('Invalid synthetic fixture was accepted')

    def partition(self):
        import pandas as pd,numpy as np
        t=pd.DataFrame({'Row_ID':['SYN_SOURCE_A','SYN_SOURCE_B','SYN_VALIDATION','SYN_EXTERNAL'],'Compensation_Raw_Monthly':[10.,30.,100.,1e9],'Attrition':[0,1,1,0]})
        allowed=['SYN_SOURCE_A','SYN_SOURCE_B'];fit=self.rank.fit_from_source_partition(t,allowed);before=fit.state()
        mutated=t.copy();mutated.loc[2:,'Compensation_Raw_Monthly']=[-1e15,1e15];mutated['Attrition']=1-mutated.Attrition
        second=self.rank.fit_from_source_partition(mutated.sample(frac=1,random_state=41),allowed)
        need(second.state()==before,'Validation/external replacement or row shuffle changed source state')
        need(before['N_Source_Training']==2 and before['Value_Knots']==[10.,30.],'Source partition membership not respected')
        scores=fit.transform([0,20,1e12]);fit.transform([1e12,20,0]);need(before==fit.state() and np.array_equal(scores,fit.transform([0,20,1e12])),'External transform changed source state')
        self.rejected(lambda:self.rank.fit_from_source_partition(t,['SYN_UNKNOWN']))
        self.rejected(lambda:self.rank.fit_from_source_partition(t,['SYN_SOURCE_A','SYN_SOURCE_A']))
        # The helper cannot decide domain authority itself; checked memberships and
        # caller source-table binding remain mandatory at every later fitted layer.
        p=self.save('synthetic/Source_Partition_Isolation.json',{'Training_IDs':allowed,'Observed_State':before,'Heldout_Replacement_And_Shuffle':'PASS','Unknown_And_Duplicate_Training_IDs':'REJECTED','External_State_Change':False,'Caller_Obligation':'Each later caller must bind training IDs to the registered source split and exclude external IDs; arbitrary caller-supplied IDs are not an authority record'})
        return {'Evidence':self.ref(p),'Data_origin':'SYNTHETIC_ONLY','Predictive_model_fits':0}

    def frame(self,ids,pay):
        import pandas as pd
        return pd.DataFrame({'Age':[30.+i for i in range(len(ids))],'Sex_Gender':['F' if i%2 else 'M' for i in range(len(ids))],
            'Marital_Status':['Partnered']*len(ids),'Compensation_Raw_Monthly':pay},index=ids)

    def invalid_transform(self):
        import numpy as np
        x=self.frame(['SYN_SOURCE_A','SYN_SOURCE_B','SYN_SOURCE_C'],[10.,20.,40.]);obs=[]
        for rep in ['source_rank','raw','transductive']:
            refs=tuple(zip(x.index,x.Compensation_Raw_Monthly));a=self.adapter.PreparedFeatures(tuple(x.columns),rep,refs).fit(x)
            for tag,value in [('missing',None),('blank',''),('nonnumeric','bad'),('nan',float('nan')),('positive_inf',float('inf')),('negative_inf',float('-inf'))]:
                b=x.astype(object).copy();b.loc[b.index[0],'Compensation_Raw_Monthly']=value
                self.rejected(lambda:a.transform(b));obs.append({'Representation':rep,'Invalid_Input':tag,'Observed':'REJECTED','Data_Origin':'SYNTHETIC_ONLY'})
        # All-tied transductive references mathematically give .5; source-rank
        # degeneracy rejection is already observed in D0 and is not transplanted.
        tied=self.adapter.transductive_lookup((('SYN_T1',10.),('SYN_T2',10.)))
        need(all(v==.5 for v in tied.values()),'Transductive tied average-rank convention differs')
        invalid_refs=[(),(('SYN_ONE',10.),),(('SYN_DUP',10.),('SYN_DUP',20.))]
        invalid_refs += [(('SYN_T1',bad),('SYN_T2',20.)) for bad in [None,'','bad',float('nan'),float('inf'),float('-inf')]]
        for ref in invalid_refs:self.rejected(lambda:self.adapter.transductive_lookup(ref))
        p=self.table('synthetic/Invalid_Transform_Results.csv',obs,list(obs[0]))
        return {'Evidence':self.ref(p),'Transform_tests':18,'New_invalid_reference_tests':len(invalid_refs),'Source_degenerate_fit_rejection':'REUSED_D0','All_tied_transductive_formula':tied,'Later_source_fit_data_guards':'Preserved; no new degenerate source-fit policy introduced'}

    def raw(self):
        import numpy as np
        x=self.frame(['SYN_SOURCE_A','SYN_SOURCE_B','SYN_SOURCE_C'],[10.,20.,40.]);a=self.adapter.PreparedFeatures(tuple(x.columns),'raw').fit(x)
        before=a.state();external=self.frame(['SYN_EXTERNAL_A','SYN_EXTERNAL_B'],[-100.,1e9]);represented=a.represent(a.clean(external,False))
        need(list(represented)==list(x) and np.array_equal(represented.Compensation_Raw_Monthly,external.Compensation_Raw_Monthly),'Raw branch changes pay values or appends helpers')
        a.transform(external);need(a.state()==before and before['Rank'] is None,'External raw values changed source scaling or fitted a distribution')
        need(before['Mean'][1]==float(x.Compensation_Raw_Monthly.mean()),'Raw scaling not fitted on source')
        p=self.save('synthetic/Raw_Monthly_Pass_Through.json',{'Representation_State':before,'External_Represented_Pay':represented.Compensation_Raw_Monthly.tolist(),
            'External_Transform_State_Change':False,'Double_Pay_Period_Conversion':False,'Actual_monthly_units':'Reused pinned Phase2 unit evidence; adapter consumes already-monthly input, no new Salary conversion function invented'})
        return {'Evidence':self.ref(p),'Predictive_fits':0,'Data_origin':'SYNTHETIC_ONLY'}

    def transductive_routing(self):
        import numpy as np
        source=self.frame(['SYN_IBM_A','SYN_IBM_B','SYN_IBM_VALIDATION'],[10.,10.,30.]);external=self.frame(['SYN_HR_A','SYN_HR_B','SYN_HR_UNELIGIBLE'],[100.,200.,300.])
        ibm=tuple(zip(source.index,source.Compensation_Raw_Monthly));hr=tuple(zip(external.index,external.Compensation_Raw_Monthly));obs=[]
        expected_i=self.adapter.transductive_lookup(ibm);expected_h=self.adapter.transductive_lookup(hr)
        # Newly missing integration test: a fitted source preprocessor must route
        # complete-domain external pay through that external domain's own ranks,
        # while retaining the source-fitted scaler/encoder. No route is invented.
        source_only=self.adapter.PreparedFeatures(tuple(source.columns),'transductive',ibm).fit(source.iloc[:2]);before=source_only.state()
        try:
            got=source_only.represent(source_only.clean(external,False));external_ok=np.allclose(got.Compensation_Within_Domain_Percentile,list(expected_h.values()),atol=1e-12,rtol=1e-12)
            detail='Returned external-domain values'
        except Exception as exc:external_ok=False;detail=str(exc)
        obs.append({'Test':'Separate_source_reference_then_external_route','Status':'PASS' if external_ok else 'FAIL','Expected':json.dumps(expected_h),'Observed':detail,'Issue_Class':'IMPLEMENTATION_INTEGRATION_GAP' if not external_ok else ''})
        # A tempting pooled reference is tested solely to show whether it could
        # satisfy v5. It is never accepted as a correction or applied to employees.
        pooled=self.adapter.PreparedFeatures(tuple(source.columns),'transductive',ibm+hr).fit(source.iloc[:2]);v=pooled.represent(pooled.clean(external,False)).Compensation_Within_Domain_Percentile.tolist()
        pooling_valid=np.allclose(v,list(expected_h.values()),rtol=1e-12,atol=1e-12)
        obs.append({'Test':'Pooled_reference_is_not_v5_substitute','Status':'PASS' if not pooling_valid else 'FAIL','Expected':'Separate-domain ranks; IBM and HR must not be pooled','Observed':json.dumps(v),'Issue_Class':'PROHIBITED_WORKAROUND_DEMONSTRATED'})
        need(source_only.state()==before,'External routing changed source preprocessing state')
        p=self.table('synthetic/Transductive_Routing_Results.csv',obs,list(obs[0]))
        self.save('Transductive_Integration_Findings.json',{'Evidence':self.ref(p),'Separate_Domain_Reference_Formula':'D0 verified; not rerun as a standalone suite',
            'Validation_Covariates':'Included in complete source reference despite fit using only first two synthetic source rows',
            'External_Domain_Covariates':'Permitted only for that domain transductive percentile reference; external labels never supplied',
            'Implementation_Reviewed':self.sources['D0_CODE'],'New_Predictive_Fits':0,'Automatic_Implementation_Replacement':False,
            'Resolution_Needed':None if external_ok else 'Add and review an explicit domain-aware compensation-routing integration that uses separate frozen reference maps but one source-fitted preprocessing state. Preserve v5 formulas, source-only scaling and all historical code. Do not pool domain ranks or refit preprocessing on external rows.'})
        need(external_ok,'Registered D0 PreparedFeatures cannot route the separately referenced external domain: '+detail+'. See '+str(p)+'. This is an implementation integration gap, not a changed scientific decision. No repair or pooled reference was applied.')
        return {'Evidence':self.ref(p),'External_domain_route':'PASS','Source_state_unchanged':True}

    def audit_contract(self):
        later=[]
        for cid,description in [('FIT_MEMBERSHIP','Actual fitting-layer source IDs and manifest path/hash; rank and preprocessing training-ID equality; clone isolation'),
            ('RANK_STATE','Training n, unique values, counts, source extrema, knots/ranks and saved state/hash'),
            ('RANGE_SATURATION','Per source/external prediction set: below-min, exact-min, above-max, exact-max and exact knots; score 0/1 counts separately from out-of-range clipping; rates and denominator'),
            ('TRANSDUCTIVE_ROUTE','Separate IBM1470/HR311 reference-ID/pay hashes, explicit row-domain route, label exclusion, eligibility restriction only after reference definition; scaler/encoder source-only'),
            ('RAW_SCALE','Monthly input identity and source-fitted median/mean/scale state; external state immutability'),
            ('PIPELINE_RECOVERY','Exact compensation representation at the one registered X position; checkpoint/reload state equality and prototype execution containment')]:
            later.append({'Check_ID':cid,'Scope':'LATER_MODELING_PER_FIT','Status':'NOT_RUN','Requirement':description,'Evidence_Path':'','Evidence_SHA256':'','Counts_As_Phase4_PASS':False})
        p=self.table('Step5_Compensation_Per_Fit_Audit_Register.csv',later,list(later[0]))
        return {'Later_audits':self.ref(p),'Employee_rank_states_fitted':0,'Employee_range_or_saturation_results':'NOT RUN','Phase5_executed':False,'Completed_scope':'Only observed reused/new implementation and fixed-reference identity checks; each new check status is independent; no planned result is promoted to PASS'}

    def preservation(self):
        changes=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h];p=self.save('Consumed_Source_Identities.json',self.sources)
        need(not changes,'Consumed source changed: '+str(changes));return {'Evidence':self.ref(p),'Unchanged_files':len(self.originals),'Source_writes':0,'Phase5_executed':False,'Predictive_fits':0}

    def report_check(self):
        self.flush();_,rows=parse((self.out/'Step5_Compensation_Verification.csv').read_bytes())
        need(len(rows)==len(CHECKS),'Report row count wrong')
        for r in rows:
            if r['Check_ID']=='P4_REPORT_READBACK':continue
            need(r['Status'] in ['PASS','FAIL','BLOCKED'] and Path(r['Evidence_File']).is_file(),'Missing observed evidence')
            need(sha(r['Evidence_File'])==r['Evidence_SHA256'],'Evidence hash differs')
        return {'Observed_rows_readback':len(rows)-1,'Failed_results_retained':True,'No_prefilled_PASS':True}

    def finish(self):
        need(not self.complete,'Already finished; begin a fresh run to retry')
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            p=self.save('checks/Final_Freshness_Failure.json',{'Failure_Reason':str(changed)});self.rows['P4_PRESERVATION']={'Status':'FAIL','Observed':{'Failure_Reason':'Final freshness failure '+str(changed)},'Evidence':self.ref(p),'Supporting':[]}
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid,_,_ in CHECKS};ok=all(v=='PASS' for v in states.values())
        status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_IMPLEMENTATION_VERIFICATION' if ok else 'INCOMPLETE_IMPLEMENTATION_BLOCKED')
        report=self.out/'Step5_Compensation_Verification.csv';summary={'Phase':4,'Phase4_Status':status,'Mandatory_Checks':states,'Report':self.ref(report),
            'Remaining_Issues':[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Not run')} for cid,v in states.items() if v!='PASS'],
            'Employee_Compensation_States_Fitted':0,'Predictive_Models_Trained':0,'Phase5_Executed':False,'Per_Fit_State_Range_Saturation_Audits':'NOT_RUN; later modeling, excluded from Phase4 pass decision',
            'Scientific_Decisions':'Frozen v5 unchanged, including complete-domain transductive covariate exception','Originals_Preserved':not changed}
        sp=self.save('Phase4_Compensation_Review_Summary.json',summary);progress=None
        if hasattr(self,'progress_bytes'):
            fields,old=parse(self.progress_bytes);new=json.loads(json.dumps(old));need(len(new)==13 and new[3]['Phase_Number']=='4','Unexpected progress structure');r=new[3]
            r.update(Status=status,Preparation_Status='Implementation verification complete' if ok else 'Implementation verification incomplete; observed defects recorded',Substantive_Model_Execution_Status='NOT_RUN',
                Work_Actually_Performed='Observed Phase4 results: '+json.dumps(states)+'. Reused tests not rerun. No employee transform fitting or predictive fitting.',
                Missing_Deliverables_Or_Review=json.dumps(summary['Remaining_Issues']),Next_Action='Review Phase4 ZIP. Phase5 requires separate instruction.' if ok else 'Resolve and review reported integration defect without changing frozen methods; Phase5 not executed.',
                Review_Limits=summary['Per_Fit_State_Range_Saturation_Audits'],As_Of_Date=datetime.now(timezone.utc).date().isoformat())
            refs=json.loads(r['Evidence_References_JSON']);refs.extend([{'Exact_Path':str(p),'SHA256':sha(p)} for p in [report,sp]]);r['Evidence_References_JSON']=json.dumps(refs)
            need(new[:3]==old[:3] and new[4:]==old[4:],'Another phase row changed');progress=self.table('Step5_Phase_Progress_Register_v5_Phase4.csv',new,fields)
        selected=[p for p in self.out.rglob('*') if p.is_file() and 'private_evidence' not in p.relative_to(self.out).parts]
        manifest=self.save('Review_Member_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in selected],'Employee_Data_Excluded':True,'Private_Reference_ID_Lists_Excluded':True})
        package=self.out/(self.id+'_Review.zip')
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in selected+[manifest]:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'ZIP integrity failure')
            for r in json.loads(manifest.read_bytes())['Members']:need(hb(z.read(r['Relative_Path']))==r['SHA256'],'ZIP hash mismatch')
        self.save('Review_ZIP_SHA256.json',self.ref(package));self.complete=True
        print('\nPHASE4:',status)
        for cid,title,mode in CHECKS:print(states[cid],cid,mode)
        print('Remaining implementation issues:',json.dumps(summary['Remaining_Issues'],indent=2))
        print('Scientific methods: frozen v5 unchanged. Per-fit state, range and saturation audits: NOT RUN.')
        print('Report:',report,'\nOutput folder:',self.out,'\nProgress successor:',progress,'\nReview ZIP:',package)
        print('Phase5 NOT EXECUTED. Predictive models trained: 0. No employee compensation states fitted.')
        return package
