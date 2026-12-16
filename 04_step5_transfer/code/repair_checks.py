"""Phase4 routing repair only. No predictive fitting, Phase5 or employee transform fit."""
from repair_core import *
import sys,importlib.util,importlib.metadata as md,platform,copy

ORIGINAL=['P4_AUTHORITY','P4_REUSE_D0','P4_REFERENCE_POPULATIONS','P4_PARTITION_ISOLATION','P4_INVALID_TRANSFORM','P4_RAW_BRANCH','P4_TRANSDUCTIVE_ROUTING','P4_AUDIT_CONTRACT','P4_PRESERVATION','P4_REPORT_READBACK']
CHECKS=[(cid,cid.replace('_',' '),'RERUN_AFFECTED_OR_BINDING' if cid in ['P4_AUTHORITY','P4_TRANSDUCTIVE_ROUTING','P4_PRESERVATION','P4_REPORT_READBACK'] else 'REUSED_UNAFFECTED_WITH_FRESHNESS') for cid in ORIGINAL]
CHECKS[6:6]=[(cid,title,'NEW_REPAIR_CHECK') for cid,title in [
('P4_REPAIR_IMPLEMENTATION','Versioned implementation and registered reference bindings'),
('P4_REPAIR_GUARDS','Invalid/ambiguous references, missing inputs and source fit containment'),
('P4_REPAIR_NONTRANSDUCTIVE','Source-rank/raw equivalence to the historical adapter'),
('P4_REPAIR_ROUNDTRIP','Cloning and serialized source-state preservation')]]

class Repair(Core):
    def module(self,name,b):
        p=self.put('implementation/'+name+'.py',b);key=name+'_'+hb(b)[:16]
        loader=importlib.util.spec_from_file_location(key,p);m=importlib.util.module_from_spec(loader);sys.modules[key]=m
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:loader.loader.exec_module(m)
        finally:sys.dont_write_bytecode=old
        return m,p

    def anchor(self):
        need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Mounted actual Colab required')
        self.prior_summary=json.loads(self.control('PRIOR_SUMMARY'));self.prior_report=parse(self.control('PRIOR_REPORT'))[1]
        need(len(self.prior_report)==10 and self.prior_summary['Mandatory_Checks']['P4_TRANSDUCTIVE_ROUTING']=='FAIL','Wrong prior failed run')
        need(self.prior_summary['Report']['SHA256']==self.spec['Controls']['PRIOR_REPORT']['SHA256'],'Prior report binding differs')
        need(all(r['Status']==('FAIL' if r['Check_ID']=='P4_TRANSDUCTIVE_ROUTING' else 'PASS') for r in self.prior_report),'Unexpected prior failures; do not automatically reuse')
        self.progress_bytes=self.control('PRIOR_PROGRESS');self.prior_sources=json.loads(self.control('PRIOR_SOURCES'))
        for role,pin in self.prior_sources.items():
            self.bound(pin['Recorded_Path'],pin['Observed_SHA256'],'PRIOR_SOURCE_'+role)
        receipt=json.loads(self.bound(self.spec['Freeze_Receipt']['Path'],self.spec['Freeze_Receipt']['SHA256'],'FREEZE_RECEIPT_CURRENT'))
        need(receipt['Selected_Plan_SHA256']==self.spec['Plan_SHA256'],'Wrong frozen v5')
        self.env=json.loads(self.control('PRIOR_ENVIRONMENT'));packages={p:md.version(p) for p in self.env['Packages']}
        same=packages==self.env['Packages'] and sys.version.split()[0].split('.')[:2]==self.env['Python'].split()[0].split('.')[:2]
        self.save('Repair_Actual_Environment.json',{'Python':sys.version,'Platform':platform.platform(),'Packages':packages,'Prior_Environment_Applicable':same,'Local_Fixture_Exemption':self.fixture})
        need(self.fixture or same,'Environment differs from reviewed Phase4; unaffected compatibility tests cannot be reused without review. No automatic package changes.')
        self.original_check_bytes={}
        for cid in ORIGINAL:
            b=self.control('PRIOR_CHECK_'+cid);r=json.loads(b)
            need(r['Check_ID']==cid and r['Status']==('FAIL' if cid=='P4_TRANSDUCTIVE_ROUTING' else 'PASS'),'Wrong original check evidence '+cid)
            self.original_check_bytes[cid]=b
        return {'Failed_run':self.sources['PRIOR_SUMMARY'],'Prior_files_rebound':len(self.prior_sources),'Frozen_v5_SHA256':self.spec['Plan_SHA256'],'Historical_records_modified':False}

    def reuse(self,cid):
        old=json.loads(self.original_check_bytes[cid]);ref=self.spec['Controls']['PRIOR_CHECK_'+cid]
        return {'Execution_Mode':'REUSED_UNAFFECTED_CHECK_NOT_RERUN','Prior_Check_Path':ref['Path'],'Prior_Check_SHA256':ref['SHA256'],
            'Prior_Observed':old['Observed'],'Freshness':'All underlying consumed source paths/hashes and environment rebound in P4_AUTHORITY',
            'Repair_Scope':'Transductive routing and affected guards separately rerun; this prior PASS alone is not evidence of repaired integration'}

    def implement(self):
        code=__import__('base64').b64decode(self.spec['Implementation_Base64']);need(hb(code)==self.spec['Implementation_SHA256'],'Repair implementation hash differs')
        self.impl,self.impl_path=self.module('step5_compensation_domain_aware_v1',code)
        rankpin=self.prior_sources['RANK_CODE'];rankbytes=self.bound(rankpin['Recorded_Path'],rankpin['Observed_SHA256'],'REGISTERED_SOURCE_RANK')
        rankpath=self.put('implementation/registered_source_rank.py',rankbytes)
        self.impl.configure_verified_source_rank(rankpath,rankpin['Observed_SHA256'])
        d0pin=self.prior_sources['D0_CODE'];d0b=self.bound(d0pin['Recorded_Path'],d0pin['Observed_SHA256'],'HISTORICAL_D0_CODE')
        self.historical,_=self.module('historical_d0_for_equivalence_only',d0b);self.historical.RANK_CLASS=self.impl.RANK_CLASS
        self.control('PRIOR_REFERENCE_REPORT');self.control('PRIOR_LATER_AUDITS')
        self.references={}
        for domain,n in [('IBM',1470),('HR',311)]:
            pin=self.prior_sources[domain+'_EXPANDED'];_,rows=parse(self.bound(pin['Recorded_Path'],pin['Observed_SHA256'],'REFERENCE_'+domain))
            ids=[r['Row_ID'] for r in rows];pay=[float(number(r['Compensation_Raw_Monthly'])) for r in rows]
            need(len(ids)==n and len(set(ids))==n and all(i.startswith(domain+'_ROW_') for i in ids),'Registered reference identity invalid '+domain)
            prior=self.spec['Reference_Records'][domain]
            need(digest(ids)==prior['Ordered_Row_ID_SHA256'] and digest(sorted(zip(ids,pay)))==prior['Row_ID_Pay_Pairs_SHA256'],'Prior reference population identity differs '+domain)
            # New implementation uses compact canonical JSON for its own hashes;
            # old pretty-JSON reference hashes are verified above, never relabelled.
            self.references[domain]={'Path':pin['Recorded_Path'],'SHA256':pin['Observed_SHA256'],'N':n,
                'Ordered_Row_ID_SHA256':self.impl.digest(ids),'Row_ID_Pay_Pairs_SHA256':self.impl.digest(sorted(zip(ids,pay))),
                'Hash_Serialization':'JSON sort_keys=True,separators=comma/colon,allow_nan=False','Prior_Reference_ID_SHA256':prior['Ordered_Row_ID_SHA256']}
        need(self.references['IBM']['N']==1470 and self.references['HR']['N']==311,'Complete references required')
        loader_references=copy.deepcopy(self.references)
        if self.fixture:
            for pin in loader_references.values():pin['Path']=str(self.path(pin['Path']))
        loaded=self.impl.read_registered_reference_pairs(loader_references)
        need([len(pairs) for domain,pairs in loaded]==[1470,311],'Registered-reference loader count mismatch')
        p=self.save('Registered_Reference_Bindings.json',self.references)
        self.save('Implementation_Change_Record.json',{'Type':'Implementation correction only','Frozen_Methods_Changed':False,'Original_D0':d0pin,
            'New_Implementation':self.ref(self.impl_path),'Change':'Independent domain percentile maps plus verified row membership; one source-fitted preprocessing state reused externally',
            'Serialization_Tolerance':'rtol=atol=1e-12 for observed-vs-pinned compensation, matching Phase3 numeric serialization policy; ranks always use pinned reference values',
            'No_pooling':True,'No_external_labels':True,'No_external_preprocessing_fit':True,'Per_fit_employee_audits':'NOT_RUN'})
        return {'Implementation':self.ref(self.impl_path),'Registered_references':self.ref(p),'Employee_reference_percentiles_fitted':False,'History_preserved':True}

    def fixtures(self):
        import pandas as pd,numpy as np
        def f(domain,pay):
            n=len(pay);return pd.DataFrame({'Age':[30.,None,48.,59.][:n],'Sex_Gender':['F','M','F','M'][:n],
                'Marital_Status':['Partnered','Not currently partnered','Partnered','VALID_UNSEEN_EXTERNAL'][:n],
                'Compensation_Raw_Monthly':pay,'Department_Common':['A','A','HELDOUT_DEPT','EXTERNAL_DEPT'][:n],
                'Job_Role_Position_Common':['R','R','HELDOUT_ROLE','EXTERNAL_ROLE'][:n],'Satisfaction_Common':[0.,1.,.5,.75][:n],
                'Performance_Common':[0.,1.,1.,0.][:n]},index=['SYN_'+domain+'_'+str(i) for i in range(n)])
        a=f('IBM',[10.,10.,20.,40.]);b=f('HR',[100.,200.,200.,500.])
        refs=(('IBM',tuple(zip(a.index,a.Compensation_Raw_Monthly))),('HR',tuple(zip(b.index,b.Compensation_Raw_Monthly))))
        return a,b,refs

    def new(self,x,domain,refs):return self.impl.DomainAwarePreparedFeatures(tuple(x.columns),'transductive',domain,refs,'SYNTHETIC_ONLY')
    def dense(self,x):return x.toarray() if hasattr(x,'toarray') else x
    def rejects(self,fn):
        try:fn()
        except (ValueError,TypeError,OverflowError):return True
        raise ValueError('Invalid fixture accepted')

    def routing(self):
        import numpy as np
        a,b,refs=self.fixtures();obs=[]
        expected={'IBM':[.25,.25,.625,.875],'HR':[.125,.5,.5,.875]}
        for domain,source,external,externaldomain in [('IBM',a,b,'HR'),('HR',b,a,'IBM')]:
            train=source.iloc[:3];model=self.new(source,domain,refs).fit(train);state=copy.deepcopy(model.state())
            # Oracle constants are hand-calculated separately in each four-row domain.
            for label,x,expect in [('source_heldout',source.iloc[3:],expected[domain][3:]),('external',external,expected[externaldomain])]:
                represented=model.represent(model.clean(x,False));got=represented.Compensation_Within_Domain_Percentile.to_numpy()
                np.testing.assert_allclose(got,expect,rtol=1e-12,atol=1e-12)
                transformed=self.dense(model.transform(x))
                # Independently apply saved SOURCE medians/scaler to external representation.
                numeric=represented[model.num_].to_numpy(float);med=np.array(state['Medians']);numeric=np.where(np.isnan(numeric),med,numeric)
                np.testing.assert_allclose(transformed[:,:len(model.num_)],(numeric-np.array(state['Mean']))/np.array(state['Scale']),rtol=1e-12,atol=1e-12)
                need(model.state()==state,'Heldout/external transform mutated source state')
                obs.append({'Direction':domain+' -> '+externaldomain,'Set':label,'Expected_Percentiles':json.dumps(expect),'Observed_Percentiles':json.dumps(got.tolist()),'Source_State_Unchanged':True,'Status':'PASS'})
            shuffle=external.sample(frac=1,random_state=87);original=self.dense(model.transform(external));shuffled=self.dense(model.transform(shuffle))
            np.testing.assert_allclose(shuffled,original[[external.index.get_loc(i) for i in shuffle.index]],rtol=1e-12,atol=1e-12)
            need(model.train_ids_==list(train.index) and not set(model.train_ids_)&set(external.index),'External fit membership leaked')
            need('EXTERNAL_DEPT' not in model.state()['Categories'][2],'External-only category entered source vocabulary')
            held=source.iloc[3:];model.transform(held);need(model.state()==state,'Repeated inference mutated source state')
            # Changing only OTHER-domain reference distribution cannot change source percentiles or learned state.
            changed=tuple((d,tuple((i,v*7+13) for i,v in pairs) if d==externaldomain else pairs) for d,pairs in refs)
            other=self.new(source,domain,changed).fit(train)
            need(other.preprocessing_state()==model.preprocessing_state(),'Other domain affected source imputer/scaler/encoder')
        p=self.table('synthetic/Bidirectional_Routing_Results.csv',obs,list(obs[0]));self.save('synthetic/Routing_Synthetic_References.json',refs)
        return {'Evidence':self.ref(p),'Directions':2,'Heldout_source_rows':True,'Shuffled_external_rows':True,'Ties':'Independent expected constants checked','One_source_preprocessing_state':True,'Predictive_fits':0}

    def guards(self):
        import numpy as np,pandas as pd
        a,b,refs=self.fixtures();tests=[]
        def reject(name,fn):self.rejects(fn);tests.append({'Test':name,'Observed':'REJECTED','Status':'PASS'})
        bads=[('missing_domain',refs[:1]),('duplicate_domain',(refs[0],refs[0])),('pooled_unknown_domain',(('POOLED',refs[0][1]+refs[1][1]),refs[1])),
            ('duplicate_within_domain',(('IBM',refs[0][1]+(refs[0][1][0],)),refs[1])),
            ('ambiguous_across_domains',(refs[0],('HR',refs[1][1]+(refs[0][1][0],)))),
            ('blank_identifier',(('IBM',(('',1.),('SYN_X',2.))),refs[1])),
            ('labels_in_reference',(('IBM',(('SYN_A',1.,0),('SYN_B',2.,1))),refs[1])),
            ('singleton_domain',(('IBM',(refs[0][1][0],)),refs[1]))]
        for name,r in bads:reject(name,lambda r=r:self.new(a,'IBM',r).fit(a.iloc[:3]))
        for name,value in [('none',None),('blank',''),('bad','nonnumeric'),('nan',float('nan')),('inf',float('inf'))]:
            bad=(('IBM',((a.index[0],value),)+refs[0][1][1:]),refs[1]);reject('invalid_reference_'+name,lambda bad=bad:self.new(a,'IBM',bad).fit(a.iloc[:3]))
        reject('synthetic_cannot_masquerade_as_registered_complete',lambda:self.impl.DomainAwarePreparedFeatures(tuple(a.columns),'transductive','IBM',refs).fit(a.iloc[:3]))
        reject('external_rows_in_source_fit',lambda:self.new(a,'IBM',refs).fit(b.iloc[:3]))
        reject('missing_source_domain',lambda:self.new(a,None,refs).fit(a.iloc[:3]))
        for domain,source,external in [('IBM',a,b),('HR',b,a)]:
            fitted=self.new(source,domain,refs).fit(source.iloc[:3]);before=copy.deepcopy(fitted.state())
            unknown=external.copy();unknown.index=['SYN_UNKNOWN_'+str(i) for i in range(len(unknown))]
            reject(domain+'_unknown_employee',lambda:fitted.transform(unknown))
            mismatch=external.copy();mismatch['Compensation_Raw_Monthly']=mismatch.Compensation_Raw_Monthly+1
            reject(domain+'_reference_pay_mismatch',lambda:fitted.transform(mismatch))
            for label,value in [('missing',None),('nan',float('nan')),('inf',float('inf')),('bad','nonnumeric')]:
                invalid=external.astype(object).copy();invalid.iloc[0,3]=value
                reject(domain+'_invalid_transform_'+label,lambda invalid=invalid:fitted.transform(invalid))
            reject(domain+'_refit_existing_preprocessor',lambda:fitted.fit(external))
            reject(domain+'_target_in_X',lambda:fitted.transform(external.assign(Attrition=1)))
            equivalent=external.copy();equivalent.iloc[0,3]=np.nextafter(float(equivalent.iloc[0,3]),np.inf)
            np.testing.assert_allclose(self.dense(fitted.transform(equivalent)),self.dense(fitted.transform(external)),rtol=1e-12,atol=1e-12)
            need(fitted.state()==before,'Rejected or equivalent input mutated source state')
        p=self.table('synthetic/Repair_Guard_Results.csv',tests,list(tests[0]));return {'Evidence':self.ref(p),'Rejected_cases':len(tests),'Equivalent_serialization':'Accepted within existing Phase3 tolerance; no reference ranks altered'}

    def nontransductive(self):
        import numpy as np
        a,b,_=self.fixtures();observations=[]
        for rep in ['source_rank','raw']:
            for domain,source,external in [('IBM',a,b),('HR',b,a)]:
                x=source.iloc[:3];old=self.historical.PreparedFeatures(tuple(x.columns),rep).fit(x)
                new=self.impl.DomainAwarePreparedFeatures(tuple(x.columns),rep,domain).fit(x)
                for frame in [x,source.iloc[3:],external]:np.testing.assert_allclose(self.dense(old.transform(frame)),self.dense(new.transform(frame)),rtol=1e-12,atol=1e-12)
                newstate=new.state();oldstate=old.state()
                for key in oldstate:need(oldstate[key]==newstate[key],'Unaffected state differs '+key)
                observations.append({'Representation':rep,'Source':domain,'Training_Heldout_External_Output_And_State':'MATCH_HISTORICAL_D0','Status':'PASS'})
        p=self.table('synthetic/Nontransductive_Equivalence.csv',observations,list(observations[0]));return {'Evidence':self.ref(p),'Formula_or_scaling_changes':False}

    def roundtrip(self):
        from sklearn.base import clone
        import joblib,numpy as np
        a,b,refs=self.fixtures();results=[]
        for domain,source,external in [('IBM',a,b),('HR',b,a)]:
            fitted=self.new(source,domain,refs).fit(source.iloc[:3]);cloned=clone(fitted)
            need(not hasattr(cloned,'ct_') and not hasattr(cloned,'_domain_percentiles_'),'Clone copied fitted state')
            before=fitted.state();p=self.out/'synthetic'/('Synthetic_Preprocessor_'+domain+'.joblib');p.parent.mkdir(exist_ok=True)
            joblib.dump(fitted,p);reloaded=joblib.load(p)
            np.testing.assert_allclose(self.dense(fitted.transform(external)),self.dense(reloaded.transform(external)),rtol=1e-12,atol=1e-12)
            need(reloaded.state()==before,'Serialization changed state')
            refit=cloned.fit(source.iloc[:3]);need(refit.state()==before,'Cloned source refit state differs')
            results.append({'Direction':domain,'Clone_Unfitted':True,'Synthetic_Checkpoint':self.ref(p),'Output_And_State_Equal':True})
        p=self.save('synthetic/Clone_Reload_Results.json',results);return {'Evidence':self.ref(p),'Predictive_models_serialized':0,'Data_origin':'SYNTHETIC_ONLY'}

    def preserve(self):
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        p=self.save('Consumed_Source_Identities.json',self.sources);need(not changed,'Original changed '+str(changed))
        return {'Sources':self.ref(p),'Originals_unchanged':len(self.originals),'Employee_transform_states_fitted':0,'Phase5_executed':False}

    def report_readback(self):
        self.flush();_,report=parse((self.out/'Step5_Compensation_Verification.csv').read_bytes());need(len(report)==len(CHECKS),'Incomplete repair report')
        for row in report:
            if row['Check_ID']=='P4_REPORT_READBACK':continue
            need(row['Status'] in ['PASS','FAIL','BLOCKED'] and Path(row['Evidence_File']).is_file(),'Missing observed result '+row['Check_ID'])
            need(sha(row['Evidence_File'])==row['Evidence_SHA256'],'Evidence hash conflict')
        return {'Mandatory_check_count':len(CHECKS),'Observed_evidence_readback':True,'No_planned_checks_marked_PASS':True}

    def finish(self):
        need(not self.complete,'Already finalized')
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            p=self.save('checks/Final_Freshness_Failure.json',{'Changed':changed});self.rows['P4_PRESERVATION']={'Status':'FAIL','Observed':{'Failure_Reason':'Changed originals '+str(changed)},'Evidence':self.ref(p)}
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid,_,_ in CHECKS};ok=all(s=='PASS' for s in states.values())
        status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_IMPLEMENTATION_VERIFICATION' if ok else 'INCOMPLETE_IMPLEMENTATION_BLOCKED')
        binding={'Status':'LOCAL_FIXTURE_ONLY_NOT_FOR_MODELING' if self.fixture else 'RELEASED_PHASE4_REPAIR' if ok else 'NOT_RELEASED',
            'Implementation':self.ref(self.impl_path) if hasattr(self,'impl_path') else None,'Implementation_Class':'DomainAwarePreparedFeatures',
            'Import_Module_Key':self.impl.__name__ if hasattr(self,'impl') else None,
            'Historical_D0':self.spec['Historical_D0'],'Source_Rank_Code':self.spec['Rank_Code'],'Registered_References':getattr(self,'references',{}),
            'Frozen_Plan_SHA256':self.spec['Plan_SHA256'],'Complete_Domain_Transductive_Exception':'Separate IBM1470/HR311 before eligibility; label-free; includes validation covariates',
            'Later_Modeling_Must_Use':'This released version and reference_maps_from_binding; fit source-training only; use the same fitted object to transform source-heldout and external rows. Do not use historical D0 PreparedFeatures for transductive modeling.',
            'Reference_Map_Mode':'REGISTERED_COMPLETE_DOMAIN','Training_Release':'No model or Phase5 release; only Phase4 implementation binding','No_Predictive_Fits':True}
        bp=self.save('Step5_Compensation_Implementation_Binding_v1_Repair.json',binding)
        register=[{'Implementation_Version':'DomainAware_v1_Repair','Class':'DomainAwarePreparedFeatures','Path':binding['Implementation']['Path'] if binding['Implementation'] else '',
            'SHA256':binding['Implementation']['SHA256'] if binding['Implementation'] else '', 'Binding_Path':str(bp),'Binding_SHA256':sha(bp),'Status':binding['Status'],
            'Historical_D0_SHA256':self.spec['Historical_D0']['SHA256'],'Frozen_Plan_SHA256':self.spec['Plan_SHA256'],'Scientific_Method_Changes':False}]
        self.table('Step5_Compensation_Implementation_Register_v1_Repair.csv',register,list(register[0]))
        report=self.out/'Step5_Compensation_Verification.csv';issues=[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Not run')} for cid,s in states.items() if s!='PASS']
        summary={'Phase':4,'Phase4_Status':status,'Mandatory_Checks':states,'Remaining_Issues':issues,'Report':self.ref(report),'Implementation_Binding':self.ref(bp),
            'Prior_Failed_Report':self.spec['Controls']['PRIOR_REPORT'],'Original_Failed_Run_And_D0_Preserved':not changed,'Scientific_Methods_Changed':False,
            'Employee_Transform_States_Fitted':0,'Predictive_Models_Trained':0,'Phase5_Executed':False,'Per_Fit_State_Range_Saturation_Audits':'NOT_RUN; retain prior requirements for later modeling'}
        sp=self.save('Phase4_Repair_Review_Summary.json',summary);progress=None
        if hasattr(self,'progress_bytes'):
            fields,old=parse(self.progress_bytes);new=copy.deepcopy(old);need(len(new)==13 and new[3]['Phase_Number']=='4','Wrong progress structure');row=new[3]
            row.update(Status=status,Preparation_Status='Phase4 implementation repair verified' if ok else 'Phase4 implementation repair incomplete',Substantive_Model_Execution_Status='NOT_RUN',
                Work_Actually_Performed='Versioned domain-aware routing repair; unaffected prior checks reused after freshness binding; affected synthetic bidirectional routing, guards, equivalence and clone/reload checks observed: '+json.dumps(states),
                Missing_Deliverables_Or_Review=json.dumps(issues),Next_Action='Review repair ZIP and released implementation binding. No Phase5 automatically authorized.' if ok else 'Resolve reported repair failure; retain original evidence.',
                Review_Limits=summary['Per_Fit_State_Range_Saturation_Audits'],As_Of_Date=datetime.now(timezone.utc).date().isoformat())
            refs=json.loads(row['Evidence_References_JSON']);refs.extend([{'Exact_Path':str(p),'SHA256':sha(p)} for p in [report,sp,bp]]);row['Evidence_References_JSON']=json.dumps(refs)
            need(new[:3]==old[:3] and new[4:]==old[4:],'Another phase changed');progress=self.table('Step5_Phase_Progress_Register_v6_Phase4_Repair.csv',new,fields)
        files=[p for p in self.out.rglob('*') if p.is_file() and 'private_evidence' not in p.relative_to(self.out).parts]
        manifest=self.save('Review_Member_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in files],'Employee_Data_Excluded':True})
        package=self.out/(self.id+'_Review.zip')
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in files+[manifest]:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'ZIP integrity failure')
            for r in json.loads(manifest.read_bytes())['Members']:need(hb(z.read(r['Relative_Path']))==r['SHA256'],'ZIP hash mismatch')
        self.save('Review_ZIP_SHA256.json',self.ref(package));self.complete=True
        print('\nPHASE4:',status)
        for cid,_,mode in CHECKS:print(states[cid],cid,mode)
        print('Remaining issues:',json.dumps(issues,indent=2));print('Implementation binding:',bp,'SHA256:',sha(bp))
        print('Report:',report,'\nProgress successor:',progress,'\nReview ZIP:',package,'\nAll repair evidence:',self.out)
        print('Later modeling must use the released DomainAwarePreparedFeatures binding. Per-fit audits NOT RUN. Phase5 NOT EXECUTED. Predictive fits: 0.')
        return package
