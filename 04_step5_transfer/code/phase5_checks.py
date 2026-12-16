"""Phase5 verification only: existing memberships untouched, synthetic uncertainty."""
from phase5_core import *
import sys,gzip,base64,importlib.util,importlib.metadata as md,copy

CHECKS=[('P5_AUTHORITY','Frozen v5, completed Phases1–4 and released repair binding','IDENTITY_BINDING'),
('P5_OUTER_REUSE','Original outer identities/applicability and D0 partition validation','REUSED_D0_WITH_FRESHNESS'),
('P5_MEMBERSHIP_REUSE','Saved membership identity and D0 nesting/disjointness/coverage','REUSED_D0_WITH_FRESHNESS'),
('P5_SEED_CROSSWALK','Missing frozen-schedule/role/seed/membership crosswalk','NEW_MISSING_CHECK'),
('P5_UNCERTAINTY_EMPLOYEES','Versioned employee-resampling and paired-comparison fixtures','NEW_SYNTHETIC_CHECK'),
('P5_UNCERTAINTY_DEGRADATION','Exactly15 within-refit differences and independent domain draws','NEW_SYNTHETIC_CHECK'),
('P5_UNCERTAINTY_VALIDITY','2000 planned draws,1900 valid, no redraw and descriptive refit spread','NEW_SYNTHETIC_CHECK'),
('P5_LATER_AUDITS','Separate future fit/prediction/uncertainty checks','NEW_OUTPUT'),
('P5_PRESERVATION','Consumed original files and repair binding unchanged','IDENTITY_READBACK'),
('P5_REPORT_READBACK','Observed Phase5 report with evidence hashes','NEW_OUTPUT')]

class Phase5(Core):
    def anchor(self):
        need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Mounted Colab required')
        summary=json.loads(self.control('P4_SUMMARY'));report=parse(self.control('P4_REPORT'))[1];binding=json.loads(self.control('P4_BINDING'))
        need(summary['Phase4_Status']=='COMPLETE_IMPLEMENTATION_VERIFICATION' and len(report)==14 and all(r['Status']=='PASS' for r in report),'Phase4 not complete')
        need(binding['Status']=='RELEASED_PHASE4_REPAIR' and binding['Frozen_Plan_SHA256']==self.spec['Plan_SHA256'],'Phase4 binding not released for frozen v5')
        need(summary['Implementation_Binding']['SHA256']==self.spec['Controls']['P4_BINDING']['SHA256'],'Repair summary binding conflict')
        self.bound(binding['Implementation']['Path'],binding['Implementation']['SHA256'],'RELEASED_REPAIR_IMPLEMENTATION')
        self.binding=binding;self.progress_bytes=self.control('P4_PROGRESS')
        _,old=parse(self.progress_bytes);need(len(old)==13,'Progress must contain exact13 phases')
        need(all(old[i]['Status'].startswith('COMPLETE') for i in range(4)),'Prior Phase1–4 progress not complete')
        receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'));self.control('FROZEN_PLAN')
        need(commit['Status']=='VERIFIED_RESEARCHER_FREEZE' and receipt['Selected_Plan_SHA256']==self.spec['Plan_SHA256'],'Wrong freeze/v5')
        for role,rr in [('INPUT_MANIFEST','GOV_REGISTER_2'),('EXPERIMENT_REGISTER','GOV_REGISTER_1'),('SEED_REGISTER','GOV_REGISTER_6')]:
            pin=self.spec['Controls'][role];need(any(a['Role']==rr and a['Frozen_Snapshot']['Exact_Path']==pin['Path'] and a['Frozen_Snapshot']['SHA256']==pin['SHA256'] for a in receipt['Frozen_Specification_Artifacts']),'Register not frozen '+role)
        self.inputs={r['Input_Role']:r for r in parse(self.control('INPUT_MANIFEST'))[1]}
        self.roles=[r for r in parse(self.control('EXPERIMENT_REGISTER'))[1] if r['Scope']!='REUSE_EVALUATION'];self.seeds=parse(self.control('SEED_REGISTER'))[1]
        self.d0spec=json.loads(self.control('D0_SPEC'));self.d0consumed=json.loads(self.control('D0_CONSUMED'))
        self.control('D0_CODE');self.cohorts={r['Cohort']:r for r in parse(self.control('D0_COHORT_SUMMARY'))[1]}
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            pin=self.inputs[role];need(self.d0consumed.get(pin['Path'])==pin['Recorded_SHA256'],'D0 active input no longer applies '+role)
            self.bound(pin['Path'],pin['Recorded_SHA256'],'CURRENT_'+role)
        env=json.loads(self.control('P4_ENVIRONMENT'));pkgs={p:md.version(p) for p in env['Packages']}
        same=pkgs==env['Packages'] and sys.version.split()[0].split('.')[:2]==env['Python'].split()[0].split('.')[:2]
        self.save('Phase5_Actual_Environment.json',{'Python':sys.version,'Packages':pkgs,'Prior_Environment_Matches':same,'Local_Fixture_Exemption':self.fixture})
        need(self.fixture or same,'Runtime differs from reviewed evidence; affected compatibility evidence must be reviewed, no automatic installation')
        b=base64.b64decode(self.spec['Uncertainty_Base64']);need(hb(b)==self.spec['Uncertainty_SHA256'],'Uncertainty implementation hash differs')
        self.upath=self.put('implementation/conditional_uncertainty_v1.py',b);key='step5_conditional_uncertainty_'+hb(b)[:16]
        loader=importlib.util.spec_from_file_location(key,self.upath);self.u=importlib.util.module_from_spec(loader);sys.modules[key]=self.u;loader.loader.exec_module(self.u)
        return {'Frozen_Plan_SHA256':self.spec['Plan_SHA256'],'Released_P4_binding':self.sources['P4_BINDING'],'Previous_Phases':'Complete by exact prior records, no successful procedures rerun','Uncertainty_Implementation':self.ref(self.upath)}

    def outer(self):
        check=json.loads(self.control('D0_OUTER_CHECK'));need(check['Status']=='PASS','D0 outer validation not PASS')
        rows=parse(self.control('D0_OUTER_BINDINGS'))[1];self.outer_summary=parse(self.control('D0_OUTER_SUMMARY'))[1]
        for row in rows:self.bound(row['Path'],row['Recorded_SHA256'],'ORIGINAL_OUTER_'+row['Role'])
        pin=self.d0spec['Outer_Pins']['Step4_Fold_Input_Bindings.csv'];_,bindings=parse(self.bound(pin['Path'],pin['SHA256'],'ORIGINAL_CORE_BINDINGS'))
        for co in ['IBM','HR_Primary']:
            b=[r for r in bindings if r['Input_ID']==co+'_Core'];need(len(b)==1,'Ambiguous historical Core binding '+co)
            need(self.d0consumed.get(b[0]['Resolved_Path'])==b[0]['SHA256'],'D0 historical Core identity absent '+co)
            self.bound(b[0]['Resolved_Path'],b[0]['SHA256'],'ORIGINAL_CORE_'+co)
        need(len(self.outer_summary)==30 and check['Observed']['Partitions']==30,'Original outer partition count differs')
        return {'Prior_Check':self.sources['D0_OUTER_CHECK'],'Original_Partitions':30,'Source_Applicability':'D0 compared original Core and current eligible Row_ID/target equality; original and active bytes freshly rebound','Seeds':[42,142,242],
            'Nesting_Disjointness_Coverage_Class_Support':'REUSED_PASS from exact D0 outer evidence','Outer_Assignments_Regenerated':0}

    def membership_reuse(self):
        check=json.loads(self.control('D0_MEMBERSHIP_CHECK'));generation=json.loads(self.control('D0_GENERATION_CHECK'));need(check['Status']==generation['Status']=='PASS','D0 membership evidence not PASS')
        self.control('D0_MEMBERSHIP_VALIDATION');self.control('D0_SPLIT_SUMMARY')
        m=generation['Observed']['Memberships'];index=generation['Observed']['Fit_Role_Index']
        self.membership_pin=m;raw=self.bound(m['Path'],m['SHA256'],'SAVED_MEMBERSHIPS') # Never copied into review ZIP or regenerated.
        self.records=[json.loads(line) for line in gzip.decompress(raw).decode().splitlines()]
        self.index=parse(self.bound(index['Path'],index['SHA256'],'SAVED_FIT_INDEX'))[1]
        need(len(self.records)==828 and len(self.index)==100,'Saved membership record/index count differs')
        return {'Membership_File':self.sources['SAVED_MEMBERSHIPS'],'Fit_Index':self.sources['SAVED_FIT_INDEX'],'Splits':828,'Roles':100,
            'D0_Independent_Validation':self.sources['D0_MEMBERSHIP_VALIDATION'],'Reused_Checks':['Nesting','Disjointness','Duplicate/foreign ID rejection','Exactly once validation coverage','Source holdout exclusion','Both-class support','Deterministic seed replay'],
            'Validation_Procedure_Rerun':False,'Existing_Memberships_Regenerated':0,'Only_New_Action':'Read saved records for missing frozen-seed/role crosswalk'}

    def seed_crosswalk(self):
        byfit={r['Fit_ID']:r for r in self.index};need(len(byfit)==100 and len(self.roles)==100,'Fit role duplicates/count mismatch')
        seedrows={};groups={};audit=[]
        for r in self.seeds:
            key=(r['Fit_ID'],r['Component']);need(key not in seedrows,'Duplicate seed register component');seedrows[key]=r
        for role in self.roles:
            fit=role['Fit_ID'];idx=byfit[fit];s=int(role['s']);offset=int(role['Alternative_Offset']);co=role['Cohort'];group=idx['Membership_Group']
            need(idx['Cohort']==co and role['Membership_Group']==group,'Cohort/group role crosswalk differs '+fit)
            if role['Scope']=='NESTED':
                expected_s=5*(int(role['Repetition'])-1)+(int(role['Outer_Fold'])-1);need(s==expected_s and offset==0,'Nested scope seed index differs')
                out=[r for r in self.outer_summary if r['Cohort']==co and r['Repetition']==role['Repetition'] and r['Fold']==role['Outer_Fold']]
                need(len(out)==1 and idx['Source_Train_Order_SHA256']==out[0]['Train_SHA256'] and idx['Source_Held_Out_Order_SHA256']==out[0]['Test_SHA256'],'Original outer/current nested membership binding differs '+fit)
            else:need(s==100 and idx['Source_Train_Order_SHA256']==self.cohorts[co]['ID_Order_SHA256'] and idx['Source_Held_Out_Order_SHA256']==digest([]),'Full-source cohort applicability differs '+fit)
            need(offset==(10000 if fit.startswith('Z') else 0),'Unregistered alternate-seed offset '+fit)
            expected={'INNER':51000+s+offset,'LR_INITIALIZATION':53000+s+offset,'THRESHOLD':54000+s+offset,'FINAL_CALIBRATION':57000+s+offset,
                **{f'THRESHOLD_CALIBRATION_{k}':56000+10*s+k+offset for k in range(4)}}
            need(int(idx['LR_Initialization_Seed'])==expected['LR_INITIALIZATION'],'LR seed index differs')
            for component,seed in expected.items():
                row=seedrows.get((fit,component));need(row is not None and int(row['Seed'])==seed and row['Membership_Group']==group,'Frozen component seed differs '+fit+' '+component)
                need(row['Membership_File']==self.membership_pin['Path'] and row['Membership_File_SHA256']==self.membership_pin['SHA256'],'Seed register membership identity differs')
            value=(co,s,offset,idx['Source_Train_Order_SHA256'],idx['Source_Held_Out_Order_SHA256'])
            need(group not in groups or groups[group]==value,'Shared group has conflicting source scope/seeds');groups[group]=value
            parent=role.get('Fixed_C_Parent','')
            if parent:need(byfit[parent]['Membership_Group']==group,'Compensation changed matched parent membership '+fit)
            audit.append({'Fit_ID':fit,'Cohort':co,'Membership_Group':group,'Scope':role['Scope'],'s':s,'Offset':offset,'LR_Seed':expected['LR_INITIALIZATION'],'Frozen_Seeds_And_Parent_Identity':'PASS'})
        need(len(seedrows)==801 and int(seedrows[('SHARED_BOOTSTRAP','EXTERNAL_EMPLOYEE_BOOTSTRAP')]['Seed'])==542,'Bootstrap seed or seed-register count differs')
        for r in self.records:
            co,s,offset,trhash,heldhash=groups[r['Membership_Group']];layer=r['Layer']
            expected=51000+s+offset if layer=='INNER' else 54000+s+offset if layer=='THRESHOLD' else 57000+s+offset if layer=='FINAL_CALIBRATION' else 56000+10*s+int(layer.rsplit('_',1)[1])+offset if layer.startswith('THRESHOLD_CALIBRATION_') else None
            need(r['Cohort']==co and r['Seed']==expected,'Stored membership seed/cohort differs '+r['Split_ID'])
            need(digest(r['Source_Held_Out_IDs'])==heldhash,'Held-out source scope drift')
            if layer in ['INNER','THRESHOLD','FINAL_CALIBRATION']:need(r['Parent_Order_SHA256']==trhash,'Source-training parent scope drift')
        p=self.table('Step5_Seed_Membership_Crosswalk.csv',audit,list(audit[0]))
        return {'Crosswalk':self.ref(p),'Frozen_Seed_Rows':801,'Roles':100,'Existing_Splits_Checked_Against_Frozen_Schedule':828,'Membership_Regeneration':0,'Conditional_Analysis_Activated':False,'Bootstrap_Seed':542}

    def synthetic_panels(self):
        u=self.u;fits=tuple('R'+str(i) for i in range(15));frames={'IBM':tuple('SYN_IBM_'+str(i) for i in range(30)),'HR':tuple('SYN_HR_'+str(i) for i in range(24))}
        def panel(domain,evaluation,alternative=False):
            ids=frames[domain];rows={}
            for j,fit in enumerate(fits):
                chosen=ids if evaluation=='external' else tuple(i for k,i in enumerate(ids) if k%5==j%5)
                rows[fit]={i:(k%2,float(.1+.7*(k%2)+.01*(j%4)+(.03 if alternative else 0)),.5) for k,i in enumerate(ids) if i in chosen}
            return u.SavedPanel(domain,ids,fits,rows,evaluation,'SYN_TARGET')
        return frames,panel('HR','external'),panel('HR','external',True),panel('IBM','source_heldout')

    def employee_tests(self):
        import numpy as np
        frames,base,alt,source=self.synthetic_panels();u=self.u;plan=u.draw_plan(frames);plan2=u.draw_plan({'HR':tuple(reversed(frames['HR'])),'IBM':frames['IBM']})
        need(all(np.array_equal(plan['Indices'][d],plan2['Indices'][d]) for d in frames),'Canonical paired frames changed draws')
        brier=lambda y,p,c:float(np.mean((y-p)**2));draw={d:tuple(plan['Frames'][d][i] for i in plan['Indices'][d][3]) for d in frames}
        pair=u.paired_difference(alt,base,draw,brier);same=u.paired_difference(base,base,draw,brier);need(same['Value']==0,'Paired identical comparison not zero')
        expected=np.mean([brier(np.array([base.rows[f][i][0] for i in draw['HR']]),np.array([alt.rows[f][i][1] for i in draw['HR']]),None)-brier(np.array([base.rows[f][i][0] for i in draw['HR']]),np.array([base.rows[f][i][1] for i in draw['HR']]),None) for f in base.refits])
        need(np.isclose(pair['Value'],expected),'Paired employee multiplicity mismatch')
        need(any(len(set(row))<len(row) for row in plan['Indices']['HR'][:10]),'Ordinary replacement missing')
        # Per employee, retain all15 fit records with the same multiplicity; not15N independent observations.
        n=len(plan['Frames']['HR']);need(plan['Indices']['HR'].shape==(2000,n),'Resampling frame inflated by repeated fits')
        external_only=u.draw_plan({'HR':frames['HR']});need(np.array_equal(plan['Indices']['HR'],external_only['Indices']['HR']),'Adding source frame changed matched external draws')
        p=self.save('synthetic/Employee_And_Pairing_Tests.json',{'Seed':542,'RNG':plan['RNG'],'Original_N_HR':n,'Draw_Shape':list(plan['Indices']['HR'].shape),'Identical_Contrast':same,'Paired_Contrast':pair,'Frame_Canonicalization':'PASS','Ordinary_Not_Stratified':True,'No_Refit_Rows_Sampled_Independently':True})
        np.savez_compressed(self.out/'synthetic/Synthetic_Employee_Draw_Indices.npz',**plan['Indices'])
        return {'Evidence':self.ref(p),'Domain_Stream_Policy':plan['RNG'],'Paired_Labels_Targets_Refits':'Validated by SavedPanel/matched','Employee_Frame_N':n,'Predictive_Fits':0}

    def degradation_tests(self):
        import numpy as np
        from sklearn.metrics import average_precision_score
        frames,external,alt,source=self.synthetic_panels();u=self.u;plan=u.draw_plan(frames)
        need(not np.array_equal(plan['Indices']['IBM'][:,:24],plan['Indices']['HR']),'Domain draw streams not independent')
        brier=lambda y,p,c:float(np.mean((y-p)**2));estimate=u.degradation(external,source,plan['Frames'],brier)
        parts=[]
        for f in external.refits:
            er=list(external.rows[f].values());sr=list(source.rows[f].values())
            parts.append(float(np.mean([(v[0]-v[1])**2 for v in er])-np.mean([(v[0]-v[1])**2 for v in sr])))
        need(len(estimate['Components'])==15 and np.isclose(estimate['Value'],np.mean(parts)),'Degradation is not15 within-refit differences')
        # A nonlinear oracle distinguishes mean of15 metrics from averaged-probability/pooled metrics.
        ids=frames['HR'];rows=copy.deepcopy(external.rows)
        for j,f in enumerate(external.refits):
            for k,i in enumerate(ids):rows[f][i]=(k%2,float((.85 if k%2 else .15) if j<8 else (.15 if k%2 else .85)),.5)
        nonlinear=u.SavedPanel('HR',ids,external.refits,rows,'external','SYN_TARGET');ap=lambda y,p,c:float(average_precision_score(y,p))
        mean_ap=u.panel_mean(nonlinear,frames,ap)['Value'];avgp=np.mean([[rows[f][i][1] for i in ids] for f in nonlinear.refits],axis=0);wrong=float(average_precision_score([k%2 for k in range(len(ids))],avgp))
        need(not np.isclose(mean_ap,wrong),'Synthetic oracle failed to distinguish averaging probabilities')
        sparse=copy.deepcopy(source.rows);sparse[source.refits[7]]={next(iter(sparse[source.refits[7]])): (0,.2,.5)}
        badsource=u.SavedPanel('IBM',frames['IBM'],source.refits,sparse,'source_heldout','SYN_TARGET')
        both=lambda y,p,c:float(np.mean((y-p)**2)) if len(set(y))==2 else None
        invalid=u.degradation(external,badsource,frames,both);need(invalid['Value'] is None and len(invalid['Components'])==15,'Undefined component was silently omitted')
        result=u.bootstrap(plan,{'degradation':lambda draw:u.degradation(external,source,draw,brier),'paired':lambda draw:u.paired_difference(alt,external,draw,brier)})
        self.save('synthetic/Synthetic_Conditional_Bootstrap_Results.json',result)
        p=self.save('synthetic/Degradation_Oracle_Tests.json',{'Observed_Point':estimate,'Independent_15_Differences':parts,'Mean_Metric_AP':mean_ap,'Incorrect_Average_Probability_AP':wrong,'Any_Undefined_Invalidates_All15':invalid,'Two_Domain_Draw_Frames':plan['Frames']})
        return {'Evidence':self.ref(p),'Synthetic_Planned_Draws':2000,'Saved_All_Components_Validity_Reasons':True,'Real_Transfer_Results_Calculated':False}

    def validity_tests(self):
        import numpy as np
        u=self.u;good=u.interval([.1]*1900+[None]*100,.2);bad=u.interval([.1]*1899+[None]*101,.2)
        need(good['Interval_Status']=='REPORTED' and bad['Lower_95'] is None and bad['Point_Estimate']==.2,'Valid-count threshold or point retention differs')
        frame={'HR':tuple('SYN_SMALL_'+str(i) for i in range(4))};plan=u.draw_plan(frame);calls=[0]
        def callback(draw):
            calls[0]+=1;labels=[int(i.endswith('0')) for i in draw['HR']]
            return u.valid_estimate(float(np.mean(labels)) if len(set(labels))==2 else None,reason='Single-class metric fixture')
        result=u.bootstrap(plan,{'metric':callback});need(calls[0]==2001,'Invalid draws were redrawn or point not evaluated exactly once')
        need(result['Summaries']['metric']['Valid_Draws']<1900 and len(result['Draw_Records']['metric'])==2000,'Invalid planned draws not retained')
        spread=u.refit_variation(np.arange(15,dtype=float));need(spread['Is_Confidence_Interval'] is False and spread['Independent_Model_Standard_Error'] is None,'Overlapping refits treated as independent-model uncertainty')
        frames,base,alt,_=self.synthetic_panels();badpanel=copy.deepcopy(alt);badpanel.target_key='WRONG_TARGET'
        try:u.paired_difference(badpanel,base,frames,lambda y,p,c:0.)
        except ValueError:pass
        else:raise ValueError('Unmatched target accepted as paired')
        p=self.save('synthetic/Validity_And_Descriptive_Refit_Tests.json',{'Exactly1900':good,'Only1899':bad,'Invalid_Draw_Result':result,'Callback_Calls':calls[0],'Overlapping_Refit_Spread':spread,'Unmatched_Target_Rejected':True})
        return {'Evidence':self.ref(p),'Planned_Draws':2000,'Minimum_Valid':1900,'No_Redraw':True,'Metric_Specific_Undefined_Reasons':'Retained per estimand; no blanket zero','Conditional_Not_Retraining_Uncertainty':True}

    def later(self):
        rows=[{'Check_ID':key,'Status':'NOT_RUN','Requirement':text,'Counts_As_Phase5_Completion':False} for key,text in [
            ('ACTUAL_FIT_MEMBERSHIP','Each fitted pipeline/calibrator/threshold state uses exact registered source IDs and seed; external IDs excluded; record actual warnings/search and recovered checkpoint identities'),
            ('P4_RELEASED_IMPLEMENTATION_USE','Actual modeling uses the exact released repaired preprocessor and reference binding, with source-fitted state unchanged externally'),
            ('LOCKED_PREDICTION_ALIGNMENT','Verify employee/refit/branch/target alignment, source cutoffs, fit identities and protected joins before resampling'),
            ('REAL_BOOTSTRAP_MANIFESTS','Persist actual eligible-domain employee frames and shared2000 draw multiplicities, RNG metadata, paired identity and hashes; no real draws generated here'),
            ('REAL_ESTIMANDS_AND_FAIRNESS','Use frozen metric-specific undefined rules and support tiers, locked thresholds and paired employee draws; save all15 degradation components and validity reasons'),
            ('REAL_REPORTS','Real fixed-fit conditional CIs and separate overlapping-source-refit mean/SD/range; no pooled repeated employee sample or independence claim')]]
        p=self.table('Step5_Phase5_Later_Modeling_Checks.csv',rows,list(rows[0]));return {'Later_Checks':self.ref(p),'Real_Prediction_Metrics_Intervals':'NOT_RUN','Phase6_Executed':False}

    def preservation(self):
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h];p=self.save('Consumed_Source_Identities.json',self.sources)
        need(not changed,'Original identity changed '+str(changed));return {'Evidence':self.ref(p),'Consumed_Files_Unchanged':len(self.originals),'Memberships_Regenerated':0,'Predictive_Fits':0}

    def report_check(self):
        self.flush();rows=parse((self.out/'Step5_Phase5_Verification_Report.csv').read_bytes())[1];need(len(rows)==len(CHECKS),'Report incomplete')
        for row in rows:
            if row['Check_ID']=='P5_REPORT_READBACK':continue
            need(row['Status'] in ['PASS','FAIL','BLOCKED'] and Path(row['Evidence_File']).is_file(),'Missing observed result')
            need(sha(row['Evidence_File'])==row['Evidence_SHA256'],'Evidence hash differs')
        return {'All_Observed_Checks_Read_Back':True,'No_Prefilled_PASS':True}

    def finish(self):
        need(not self.complete,'Already finalized')
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            p=self.save('checks/Final_Freshness_Failure.json',{'Changed':changed});self.rows['P5_PRESERVATION']={'Status':'FAIL','Observed':{'Failure_Reason':str(changed)},'Evidence':self.ref(p)}
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid,_,_ in CHECKS};ok=all(v=='PASS' for v in states.values());status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_PRETRAINING_VERIFICATION' if ok else 'INCOMPLETE_BLOCKED')
        issues=[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Not run')} for cid,v in states.items() if v!='PASS']
        binding={'Status':'LOCAL_FIXTURE_ONLY_NOT_FOR_MODELING' if self.fixture else 'VERIFIED_PHASE5_IMPLEMENTATION' if ok else 'NOT_VERIFIED',
            'Uncertainty_Code':self.ref(self.upath) if hasattr(self,'upath') else None,'P4_Released_Binding':self.spec['Controls']['P4_BINDING'],'Memberships':getattr(self,'membership_pin',None),
            'Frozen_Seed':542,'Draws':2000,'Minimum_Valid':1900,'Use':'Locked saved predictions only; metric callbacks must implement frozen metric/support rules. No predictive fitting or metric-dependent selection.',
            'Technical_Choices':'Canonical sorted IDs, PCG64 and fixed IBM/HR child streams of SeedSequence542, linear percentile interpolation, descriptive SD ddof1; these operationalize unspecified software details without changing frozen design',
            'Phase6_Automatic_Release':False}
        bp=self.save('Step5_Phase5_Implementation_Binding.json',binding);report=self.out/'Step5_Phase5_Verification_Report.csv'
        summary={'Phase':5,'Phase5_Status':status,'Mandatory_Checks':states,'Remaining_Issues':issues,'Report':self.ref(report),'Implementation_Binding':self.ref(bp),'Membership_Regenerations':0,'Predictive_Fits':0,'Phase6_Executed':False,'Later_Modeling_Checks':'NOT_RUN, separate register'}
        sp=self.save('Phase5_Review_Summary.json',summary);progress=None
        if hasattr(self,'progress_bytes'):
            fields,old=parse(self.progress_bytes);new=copy.deepcopy(old);need(len(new)==13 and new[4]['Phase_Number']=='5','Unexpected phase register');row=new[4]
            row.update(Status=status,Preparation_Status='Phase5 verified from observed checks' if ok else 'Phase5 incomplete',Substantive_Model_Execution_Status='NOT_RUN',
                Work_Actually_Performed='Freshness-bound D0 outer/nesting/coverage validation reused; missing seed-role crosswalk and synthetic uncertainty tests observed: '+json.dumps(states),
                Missing_Deliverables_Or_Review=json.dumps(issues),Next_Action='Review Phase5 ZIP. Phase6 prototype requires separate authorized execution.' if ok else 'Resolve specific missing evidence/check failures; do not regenerate valid memberships.',
                Review_Limits='Synthetic uncertainty only; actual fit/prediction and real interval audits NOT_RUN',As_Of_Date=datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Beirut')).date().isoformat())
            refs=json.loads(row['Evidence_References_JSON']);refs.extend([{'Exact_Path':str(p),'SHA256':sha(p)} for p in [report,sp,bp]]);row['Evidence_References_JSON']=json.dumps(refs)
            need(new[:4]==old[:4] and new[5:]==old[5:],'Another phase changed');progress=self.table('Step5_Phase_Progress_Register_v7_Phase5.csv',new,fields)
        files=[p for p in self.out.rglob('*') if p.is_file() and 'private_evidence' not in p.relative_to(self.out).parts]
        manifest=self.save('Review_Member_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in files],'Employee_Data_And_Original_Membership_ID_Lists_Excluded':True})
        package=self.out/(self.id+'_Review.zip')
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in files+[manifest]:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'ZIP CRC failure')
            for r in json.loads(manifest.read_bytes())['Members']:need(hb(z.read(r['Relative_Path']))==r['SHA256'],'ZIP member conflict')
        self.save('Review_ZIP_SHA256.json',self.ref(package));self.complete=True
        print('\nPHASE5:',status)
        for cid,_,mode in CHECKS:print(states[cid],cid,mode)
        print('Remaining issues:',json.dumps(issues,indent=2));print('Report:',report,'\nProgress successor:',progress,'\nImplementation binding:',bp,'\nReview ZIP:',package,'\nAll evidence:',self.out)
        print('Later modeling checks NOT_RUN. Original folds/repair binding preserved. Memberships regenerated:0. Phase6 NOT EXECUTED. Predictive fits:0.')
        return package
