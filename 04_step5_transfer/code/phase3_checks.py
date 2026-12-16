"""Read-only deterministic feature alignment. No estimators or compensation fitting."""
from phase3_core import *

NAMES=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common']
NUM={'Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common'}
PAY={'raw':'Compensation_Raw_Monthly','source_rank':'Compensation_Source_Rank','transductive':'Compensation_Within_Domain_Percentile'}
CHECKS=[('P3_AUTHORITY','Exact frozen v5 and Phase2 authority','IDENTITY_BINDING'),
('P3_REUSE','Unchanged active/original identities and saved Phase2 results','REUSED_PHASE2'),
('P3_MAPPING_SOURCES','Approved mapping tables and canonical feature register','NEW_CHECK'),
('P3_MAPPING_VALUES','Original-variable mappings including corrected IBM performance','NEW_CHECK'),
('P3_TYPES_ORDER','Typed canonical ingredient views and all registered X schema contracts','NEW_CHECK'),
('P3_STRICT_EXPANDED','Matched Strict/Expanded and source/external schema consistency','NEW_CHECK'),
('P3_X_EXCLUSIONS','Exclude identifiers, targets, protected-only fields and extra pay helpers','NEW_CHECK'),
('P3_UNKNOWN_POLICY','Registered unknown-category and missingness policy','REUSED_D0_PLUS_LOOKUP_GUARDS'),
('P3_PRESERVATION','Read back consumed identities without changing inputs','IDENTITY_READBACK'),
('P3_REPORT_READBACK','Complete evidence-linked Phase3 report','NEW_OUTPUT')]

class Phase3(Core):
    def anchor(self):
        need(self.fixture or ('google.colab' in __import__('sys').modules and Path('/content/drive/MyDrive').is_dir()),'Run in Google Colab with the existing Drive mounted')
        receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'))
        need(commit['Status']=='VERIFIED_RESEARCHER_FREEZE','Freeze not verified')
        need(commit['Receipt']['SHA256']==self.spec['Controls']['FREEZE_RECEIPT']['SHA256'],'Freeze receipt mismatch')
        need(receipt['Selected_Plan_SHA256']==self.spec['Controls']['FROZEN_PLAN']['SHA256'],'Wrong frozen v5')
        self.control('FROZEN_PLAN');_,manifest=parse(self.control('FROZEN_INPUT_MANIFEST'))
        self.input_pins={r['Input_Role']:r for r in manifest};need(len(manifest)==len(self.input_pins),'Duplicate input roles')
        for role,recordrole in [('FROZEN_INPUT_MANIFEST','GOV_REGISTER_2'),('FEATURE_REGISTER','GOV_REGISTER_3'),('EXPERIMENT_REGISTER','GOV_REGISTER_1')]:
            pin=self.spec['Controls'][role]
            need(any(a['Role']==recordrole and a['Frozen_Snapshot']['Exact_Path']==pin['Path'] and a['Frozen_Snapshot']['SHA256']==pin['SHA256'] for a in receipt['Frozen_Specification_Artifacts']),'Unbound frozen register '+role)
        self.summary=json.loads(self.control('PHASE2_SUMMARY'));_,r=parse(self.control('PHASE2_REPORT'))
        need(self.summary['Phase2_Status']=='COMPLETE_INPUT_VERIFICATION' and len(r)==11 and all(x['Status']=='PASS' for x in r),'Phase2 incomplete')
        need(self.summary['Report']['SHA256']==self.spec['Controls']['PHASE2_REPORT']['SHA256'],'Phase2 report binding conflict')
        self.progress_bytes=self.control('PHASE2_PROGRESS');self.consumed=json.loads(self.control('PHASE2_CONSUMED'))
        for role in ['P2_MAPPING_TRACE','P2_COHORT_CHECK','P2_CORRECTION_CHECK','P2_UNIT_CHECK']:
            b=self.control(role)
            if role!='P2_MAPPING_TRACE':need(json.loads(b)['Status']=='PASS','Prior check not PASS '+role)
        return {'Plan':self.sources['FROZEN_PLAN'],'Phase2':self.sources['PHASE2_SUMMARY'],'Phase2_procedures_rerun':False}

    def reuse(self):
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            pin=self.input_pins[role];need(self.consumed.get(pin['Path'])==pin['Recorded_SHA256'],'Phase2 source identity missing '+role)
            heads,rows=parse(self.bound(pin['Path'],pin['Recorded_SHA256'],role));self.data[role]={'heads':heads,'rows':rows}
        self.original={}
        for co,rel in self.spec['Original_Sources'].items():
            path=self.spec['Step3_Root']+'/'+rel;need(path in self.consumed,'Phase2 original identity unavailable '+co)
            _,rows=parse(self.bound(path,self.consumed[path],'ORIGINAL_'+co));self.original[co]={r['Row_ID']:r for r in rows}
        self.cohorts={}
        for co,target in [('IBM','Attrition'),('HR_Primary','Attrition_Primary'),('HR_A','Attrition_Sensitivity_A'),('HR_B','Attrition_Sensitivity_B')]:
            domain='IBM' if co=='IBM' else 'HR'
            self.cohorts[co]={cfg:[r for r in self.data[domain+'_'+cfg.upper()]['rows'] if r[target]!=''] for cfg in ['Strict','Expanded']}
        p=self.save('Phase2_Evidence_Reuse_Binding.json',{'Sources':self.sources,'Reused_Checks':['Eligibility, target labels and anonymous IDs','Monthly compensation units and original age/pay traceability','Protected coverage and accepted correction lineage'],
            'New_Checks':'Only deterministic feature alignment; no previous computational procedures rerun'})
        return {'Binding':self.ref(p),'Active_files_rebound':4,'Original_files_rebound':4,'Phase2_checks_rerun':False}

    def mappings(self):
        _,register=parse(self.control('FEATURE_REGISTER'));need([r['Canonical input'] for r in register]==NAMES,'Frozen canonical order differs')
        need([r['Order'] for r in register]==[str(i) for i in range(1,9)],'Canonical positions differ')
        for r in register:need(r['Type'].startswith('Numeric' if r['Canonical input'] in NUM else 'Categorical'),'Frozen type differs '+r['Canonical input'])
        self.maps={};records=[]
        for name,outcol in [('Department','Common category'),('Job_Role','Role family'),('Marital_Status','Mapping B')]:
            role=name+'_Mapping_Table_v1.csv';pin=self.input_pins[role];b=self.bound(pin['Path'],pin['Recorded_SHA256'],role)
            self.put('governing_mappings/'+role,b);_,rows=parse(b)
            mapping={}
            for r in rows:
                key=(r['Source dataset'],r['Source category']);need(key not in mapping,'Duplicate/ambiguous mapping '+str(key))
                need(r['Target used in mapping']=='No','Target-derived mapping is prohibited')
                if name=='Marital_Status':need(r['Primary mapping']=='Mapping B' and r['Primary common category']==r[outcol],'Primary marital mapping conflict')
                mapping[key]=r[outcol]
            self.maps[name]=mapping;records.append({'Mapping':role,'Rows':len(rows),'Path':pin['Path'],'Recorded_SHA256':pin['Recorded_SHA256'],'Observed_SHA256':hb(b)})
        for role in ['FEATURE_DICTIONARY','Scale_Harmonization_Table_v1.csv']:
            pin=self.input_pins[role];b=self.bound(pin['Path'],pin['Recorded_SHA256'],role);self.put('governing_mappings/'+Path(pin['Path']).name,b)
            if role=='FEATURE_DICTIONARY':_,dictionary=parse(b)
        definitions=[]
        for f in self.spec['Trace_Features']:
            matches=[r for r in dictionary if r['Harmonized feature name']==f['Construct']]
            need(len(matches)==1,'Missing/ambiguous feature dictionary construct '+f['Construct'])
            for domain in ['IBM','HR']:
                need(matches[0][domain+' source variable']==f[domain],'Original-variable dictionary conflict '+f['Construct']+' '+domain)
                definitions.append({'Canonical_Feature':f['Transfer'],'Position':NAMES.index(f['Transfer'])+1,'Domain':domain,'Original_Variable':f[domain],
                    'Type':'Numeric' if f['Transfer'] in NUM else 'Categorical','Strict':f['Transfer'] in NAMES[:4],'Expanded':True,
                    'Dictionary_Transformation':matches[0][domain+' transformation'],'Frozen_Rule':register[NAMES.index(f['Transfer'])]['Deterministic rule'],
                    'Dictionary_Path':self.input_pins['FEATURE_DICTIONARY']['Path'],'Dictionary_SHA256':self.input_pins['FEATURE_DICTIONARY']['Recorded_SHA256'],
                    'Trace_Limit':'Approved original-variable internal tables from Phase2; HR Sex already normalized Female/Male; active transfer encoding F/M; no pre-Step3 workbook reread'})
        self.table('Step5_Feature_Definitions_And_Original_Variables.csv',definitions,list(definitions[0]))
        p=self.save('Approved_Mapping_Identities.json',records)
        return {'Mappings':self.ref(p),'Canonical_features':NAMES,'IBM_performance':'Raw 3 -> 0; raw 4 -> 1; corrected active input only','Meaning_limit':'Normalized/aggregated constructs do not establish semantic equivalence'}

    def lookup(self,name,domain,value):
        if value=='':return None
        key=(domain,value);need(key in self.maps[name],'Unsupported original category: '+repr(key)+' in '+name+'; obtain an approved mapping decision, no Other_or_Unmapped fallback')
        return self.maps[name][key]

    def expected(self,co,r,col):
        ibm=co=='IBM';domain='IBM' if ibm else 'HR'
        if col=='Sex_Gender':
            v=r['Gender'] if ibm else r['Sex'].strip()
            if v=='':return None
            # Approved HR internal source has already normalized original Sex F/M
            # to Female/Male under the pinned dictionary. Transfer storage uses F/M.
            d={'Female':'F','Male':'M'}
            need(v in d,'Unsupported original sex/gender category');return d[v]
        if col=='Marital_Status':return self.lookup('Marital_Status',domain,r['MaritalStatus' if ibm else 'MaritalDesc'])
        if col=='Department_Common':return self.lookup('Department',domain,r['Department'] if ibm else r['Department'].strip())
        if col=='Job_Role_Position_Common':return self.lookup('Job_Role',domain,r['JobRole' if ibm else 'Position'])
        if col=='Satisfaction_Common':
            v=r['JobSatisfaction' if ibm else 'EmpSatisfaction']
            if v=='':return None
            n=number(v);need(n==int(n) and 1<=n<=(4 if ibm else 5),'Invalid satisfaction scale');return float((n-1)/(3 if ibm else 4))
        if col=='Performance_Common':
            v=r['PerformanceRating' if ibm else 'PerformanceScore']
            if v=='':return None
            d={'3':0.0,'4':1.0} if ibm else {'PIP':0.0,'Needs Improvement':1/3,'Fully Meets':2/3,'Exceeds':1.0}
            need(v in d,'Invalid original performance category '+v);return d[v]
        raise ValueError('No new mapping is required for '+col)

    def values(self):
        audit=[];issues=[];self.views={}
        for co,configs in self.cohorts.items():
            originals=self.original[co]
            for cfg,rows in configs.items():
                cols=NAMES[:4] if cfg=='Strict' else NAMES;view=[]
                counts={c:{'Mismatch_N':0,'Unsupported_N':0} for c in cols}
                for r in rows:
                    need(r['Row_ID'] in originals,'Original linkage missing '+co);orig=originals[r['Row_ID']];out={}
                    for c in cols:
                        try:
                            raw=r[c];actual=None if raw=='' else float(number(raw)) if c in NUM else raw
                            if c in ['Age','Compensation_Raw_Monthly']:out[c]=actual;continue # verified Phase2, not recalculated
                            expect=self.expected(co,orig,c)
                            if c=='Marital_Status':
                                sourcecol='MaritalStatus' if co=='IBM' else 'MaritalDesc'
                                ok=raw==orig[sourcecol] # registered raw ingredient; Mapping B is applied in read-only audit view
                                out[c]=self.lookup('Marital_Status','IBM' if co=='IBM' else 'HR',raw)
                                ok=ok and out[c]==expect
                            else:
                                ok=(actual is None and expect is None) or (actual is not None and expect is not None and (math.isclose(actual,expect,rel_tol=1e-12,abs_tol=1e-12) if c in NUM else actual==expect))
                                out[c]=actual # retain observed value; never repair a discrepancy
                            if not ok:counts[c]['Mismatch_N']+=1
                        except (ValueError,InvalidOperation,OverflowError) as e:
                            counts[c]['Unsupported_N']+=1;out[c]=None
                            issues.append({'Cohort':co,'Configuration':cfg,'Feature':c,'Reason':str(e)})
                    view.append(out)
                self.views[(co,cfg)]=view
                for c in cols:
                    n=counts[c];bad=n['Mismatch_N']+n['Unsupported_N'];audit.append({'Cohort':co,'Configuration':cfg,'Feature':c,'Rows':len(rows),**n,
                        'Status':'FAIL' if bad else 'PASS','Execution_Mode':'REUSED_PHASE2_TRACE' if c in ['Age','Compensation_Raw_Monthly'] else 'NEW_ORIGINAL_MAPPING_COMPARISON',
                        'Active_Source':json.dumps(self.sources[('IBM' if co=='IBM' else 'HR')+'_'+cfg.upper()]),'Original_Source':json.dumps(self.sources['ORIGINAL_'+co]),
                        'Rule':'Raw marital ingredient verified then Mapping B in memory' if c=='Marital_Status' else 'Frozen v5 and hash-bound mapping/scale records; numeric audit tolerance rtol=atol=1e-12'})
        p=self.table('Step5_Approved_Mapping_Comparison.csv',audit,list(audit[0]))
        if issues:self.save('Mapping_Failure_Reasons.json',issues)
        need(all(r['Status']=='PASS' for r in audit),'Mapping discrepancies found; see '+str(p)+'; provide source-specific approved resolution. Active values were not corrected.')
        return {'Audit':self.ref(p),'Comparisons':len(audit),'IBM_corrected_performance_verified':True,'Audit_views_only':True,'Employee_rows_saved':False,
            'Original_trace_scope':'Hash-bound approved Step3 original-variable internal tables from Phase2, not a reread of pre-Step3 raw workbooks. HR Sex is already Female/Male per dictionary F/M normalization, then represented as F/M in transfer inputs.'}

    def types_order(self):
        dtype=[];schemas=[]
        for (co,cfg),rows in self.views.items():
            cols=NAMES[:4] if cfg=='Strict' else NAMES
            need(rows and all(list(r)==cols for r in rows),'Canonical ingredient name/order differs '+co+cfg)
            for c in cols:
                vals=[r[c] for r in rows];present=[v for v in vals if v is not None]
                ok=bool(present) and all(isinstance(v,float) and math.isfinite(v) if c in NUM else isinstance(v,str) and v!='__MISSING__' for v in present)
                dtype.append({'Cohort':co,'Configuration':cfg,'Feature':c,'Position':cols.index(c)+1,'Type':'float64-compatible numeric' if c in NUM else 'string categorical','Missing_N':len(vals)-len(present),'All_Missing':not present,'Status':'PASS' if ok else 'FAIL','Policy':'No imputation performed; all-missing required predictor or literal token collision stops'})
        _,experiments=parse(self.control('EXPERIMENT_REGISTER'));self.contracts=[]
        for r in experiments:
            if r['Scope']=='REUSE_EVALUATION':continue
            cols=json.loads(r['Columns']);need(cols and len(cols)==len(set(cols)) and all(c in NAMES for c in cols),'Unknown/duplicate ingredient in '+r['Fit_ID'])
            need(cols==[c for c in NAMES if c in cols] and 'Compensation_Raw_Monthly' in cols,'Order/pay ingredient conflict '+r['Fit_ID'])
            need(r['Cohort'] in self.cohorts,'Unknown cohort '+r['Cohort'])
            configurations={'Strict':NAMES[:4],'Expanded':NAMES,'Strict blind':NAMES[2:4],
                'Expanded minus department+role':[c for c in NAMES if c not in NAMES[4:6]],
                'Expanded minus satisfaction+performance':NAMES[:6]}
            need(r['Feature_Configuration'] in configurations,'Unknown configuration')
            need(cols==configurations[r['Feature_Configuration']],'Strict/Expanded/blind/ablation contract conflict')
            rep=r['Representation'];need(rep in PAY,'Unknown compensation representation')
            model=[PAY[rep] if c=='Compensation_Raw_Monthly' else c for c in cols]
            schema={'Fit_ID':r['Fit_ID'],'Cohort':r['Cohort'],'Feature_Configuration':r['Feature_Configuration'],'Scope':r['Scope'],'Ingredient_Columns':json.dumps(cols),'Model_X_Columns':json.dumps(model),
                'Numeric_Order':json.dumps([c for c in model if c in NUM or c in PAY.values()]),'Categorical_Order':json.dumps([c for c in model if c not in NUM and c not in PAY.values()]),
                'Representation':rep,'Model_X_Materialized':False,'Compensation_Values_Deferred_To_Phase4':rep!='raw','Status':'PASS'}
            self.contracts.append(schema)
        need(len(self.contracts)==100,'Frozen fitting-role count differs from reviewed 100; no automatic scope change')
        dp=self.table('Step5_Feature_Dtype_Audit.csv',dtype,list(dtype[0]));sp=self.table('Step5_Canonical_Feature_Schema.csv',self.contracts,list(self.contracts[0]))
        need(all(r['Status']=='PASS' for r in dtype),'Type/missing/token violation; see '+str(dp))
        return {'Dtypes':self.ref(dp),'Schema_contracts':self.ref(sp),'Registered_fitting_roles':100,'Model_matrices_created':0,'Compensation_transformers_fitted':0}

    def consistency(self):
        audit=[]
        for co,configs in self.cohorts.items():
            a={r['Row_ID']:v for r,v in zip(configs['Strict'],self.views[(co,'Strict')])};b={r['Row_ID']:v for r,v in zip(configs['Expanded'],self.views[(co,'Expanded')])}
            def equal(x,y,c):
                if x is None or y is None:return x is y
                return math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-12) if c in NUM else x==y
            bad=sum(not all(equal(a[k][c],b[k][c],c) for c in NAMES[:4]) for k in a if k in b)
            serialization=sum(any(a[k][c]!=b[k][c] for c in NAMES[:4]) for k in a if k in b)
            audit.append({'Cohort':co,'Strict_Rows':len(a),'Expanded_Rows':len(b),'ID_Set_Equal':set(a)==set(b),'Shared_Feature_Mismatch_N':bad,'Exact_Numeric_Serialization_Difference_Rows':serialization,'Numeric_Audit_Tolerance':'rtol=atol=1e-12; observed values retained','Status':'PASS' if set(a)==set(b) and bad==0 else 'FAIL'})
        p=self.table('Step5_Strict_Expanded_Consistency.csv',audit,list(audit[0]));need(all(r['Status']=='PASS' for r in audit),'Strict/Expanded discrepancy '+str(p))
        pairs=[]
        for r in self.contracts:
            cols=json.loads(r['Ingredient_Columns']);cfg='Strict' if r['Feature_Configuration'].startswith('Strict') else 'Expanded'
            # Schema availability across each registered target-eligibility view;
            # these are checks, not new experiments or predictive fits.
            for external in (['HR_Primary','HR_A','HR_B'] if r['Cohort']=='IBM' else ['IBM']):
                need(set(cols)<=set(self.views[(external,cfg)][0]),'External view cannot provide selected columns')
                pairs.append({'Fit_ID':r['Fit_ID'],'Source':r['Cohort'],'External':external,'Ordered_Source_X':r['Model_X_Columns'],'Ordered_External_X':r['Model_X_Columns'],'Status':'PASS','Basis':'Same frozen ordered projection on verified typed ingredients; transformed values and fitted encoded columns deferred; schema availability check only, not an added experiment'})
        p2=self.table('Step5_Source_External_Schema_Alignment.csv',pairs,list(pairs[0]))
        return {'Strict_Expanded':self.ref(p),'Source_external_contracts':self.ref(p2),'Fitted_encoder_alignment':'NOT RUN; deferred to model prototype, not a Phase3 completion claim'}

    def exclusions(self):
        audit=[]
        for r in self.contracts:
            cols=json.loads(r['Model_X_Columns']);allowed=set(NAMES)-{'Compensation_Raw_Monthly'}|{PAY[r['Representation']]}
            extras=set(cols)-allowed;pays=set(cols)&set(PAY.values())
            ok=not extras and pays=={PAY[r['Representation']]}
            audit.append({'Fit_ID':r['Fit_ID'],'X_Columns':r['Model_X_Columns'],'Unexpected_Columns':json.dumps(sorted(extras)),'Pay_Representation_N':len(pays),'Status':'PASS' if ok else 'FAIL','Exclusion_Basis':'Exact allowlist excludes Row_ID, targets, fold/experiment IDs, protected-only attributes, MonthlyIncome, Salary and unused pay representations; aware Age/Sex_Gender allowed'})
        p=self.table('Step5_X_Exclusion_Audit.csv',audit,list(audit[0]));need(all(r['Status']=='PASS' for r in audit),'X exclusion failure '+str(p))
        return {'Audit':self.ref(p),'Contracts_checked':len(audit),'Raw_inputs_rewritten':False}

    def unknown(self):
        check=json.loads(self.control('D0_PREPROCESS_CHECK'));results=json.loads(self.control('D0_PREPROCESS_RESULTS'));self.control('D0_EXECUTED_CODE')
        need(check['Status']=='PASS' and all(r['Status']=='PASS' for r in results) and len(results)==4,'D0 preprocessing suite not passing')
        need(check['Observed']['Results']['SHA256']==self.spec['Controls']['D0_PREPROCESS_RESULTS']['SHA256'],'D0 fixture result hash conflict')
        tests={r['Test']:r for r in results};missing=tests['partial_missing_and_all_required_predictor_stop_rules']['Observed']
        need(missing['Token_Collision_Rejected'] and set(missing['All_Missing_Columns_Rejected'])==set(NAMES),'Missingness guard evidence incomplete')
        for name in self.maps:
            try:self.lookup(name,'IBM','__UNREGISTERED_SYNTHETIC_CATEGORY__')
            except ValueError:pass
            else:raise ValueError('Unsupported category was silently accepted')
        coverage=[]
        for c in ['Sex_Gender','Marital_Status','Department_Common','Job_Role_Position_Common']:
            a={r[c] for r in self.views[('IBM','Expanded')] if r[c] is not None};b={r[c] for r in self.views[('HR_Primary','Expanded')] if r[c] is not None}
            for source,external,ss,es in [('IBM','HR_Primary',a,b),('HR_Primary','IBM',b,a)]:
                coverage.append({'Feature':c,'Source':source,'External':external,'Source_Domain_Categories':json.dumps(sorted(ss)),'External_Only_Valid_Canonical_Categories':json.dumps(sorted(es-ss)),'Fitted_Vocabulary_Audit':False,'Interpretation':'Descriptive complete-cohort category coverage only; training-partition unknown counts are deferred; valid unseen canonical category uses registered all-zero OHE block'})
        p=self.table('Step5_Category_Coverage.csv',coverage,list(coverage[0]))
        policy={'Original_Unsupported_Category':'STOP unless exact source-category mapping explicitly authorizes fallback; Other_or_Unmapped diagnostic only',
            'Explicit_Other':'Allowed only for approved original categories that map explicitly to Other','Valid_Canonical_Unseen_In_Source':'OHE handle_unknown=ignore; all-zero block; count at each later fitted evaluation',
            'Encoder':'sparse_output=True, drop=None, categories=auto; fitted source-only in later execution',
            'Missing':'Partial categorical -> __MISSING__ at later fit; literal token collision stops; any all-missing required predictor stops',
            'D0_Synthetic_Compatibility':'REUSED, NOT RERUN','New_Pure_Lookup_Negative_Fixtures':3,'Encoder_Fits':0,'Evidence':self.sources}
        pp=self.save('Step5_Unknown_Category_Policy_Audit.json',policy)
        return {'Policy':self.ref(pp),'Coverage':self.ref(p),'Existing_synthetic_suite_reused':True,'New_lookup_guard_tests':3,'Unknown_counts_after_fitting':'NOT RUN'}

    def preservation(self):
        changes=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        p=self.save('Consumed_Source_Identities.json',self.sources);need(not changes,'Consumed original changed: '+str(changes))
        return {'Identity_evidence':self.ref(p),'Files_unchanged':len(self.originals),'Original_files_written':0,'Later_phase_execution':False,'Models_trained':0}

    def report_check(self):
        self.flush();_,rows=parse((self.out/'Step5_Feature_Alignment_Verification.csv').read_bytes())
        need(len(rows)==len(CHECKS),'Report incomplete')
        for r in rows:
            if r['Check_ID']=='P3_REPORT_READBACK':continue
            need(r['Status'] in ['PASS','FAIL','BLOCKED'] and Path(r['Evidence_File']).is_file(),'Missing observed check record')
            need(sha(r['Evidence_File'])==r['Evidence_SHA256'],'Report evidence hash mismatch')
        return {'Observed_check_rows_verified':len(rows)-1,'Results_not_prefilled':True}

    def finish(self):
        need(not self.complete,'Already finalized; start Cell1 for a new run')
        # Freshness is a release prerequisite, even if a source changes after Cell7.
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            self.rows['P3_PRESERVATION']['Status']='FAIL';self.rows['P3_PRESERVATION']['Observed']={'Failure_Reason':'Final freshness failure: '+str(changed)}
            p=self.save('checks/P3_FINAL_FRESHNESS_FAILURE.json',self.rows['P3_PRESERVATION']['Observed']);self.rows['P3_PRESERVATION']['Evidence']=self.ref(p)
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid,_,_ in CHECKS};ok=all(v=='PASS' for v in states.values())
        status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_FEATURE_ALIGNMENT' if ok else 'INCOMPLETE_BLOCKED')
        report=self.out/'Step5_Feature_Alignment_Verification.csv';summary={'Phase':3,'Phase3_Status':status,'Mandatory_Checks':states,'Report':self.ref(report),
            'Missing_Information':[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Check not run')} for cid,v in states.items() if v!='PASS'],
            'Models_Trained':0,'Phase4_Executed':False,'Model_X_Materialized':False,'Scope_Limit':'Canonical ingredient alignment and frozen model-X schema contracts verified; compensation fitting and fitted encoder checks remain later work'}
        sp=self.save('Phase3_Alignment_Summary.json',summary);progress=None
        if hasattr(self,'progress_bytes'):
            fields,old=parse(self.progress_bytes);new=json.loads(json.dumps(old));need(len(new)==13 and new[2]['Phase_Number']=='3','Unexpected progress structure')
            r=new[2];r.update(Status=status,Preparation_Status='Phase3 deterministic alignment verified' if ok else 'Phase3 incomplete; observed blockers recorded',
                Substantive_Model_Execution_Status='NOT_RUN',Work_Actually_Performed='Observed Phase3 check statuses: '+json.dumps(states)+'. See evidence report for work performed and blocked checks. No compensation/encoder/model fits.',
                Missing_Deliverables_Or_Review='' if ok else json.dumps(summary['Missing_Information']),Next_Action='Review Phase3 ZIP; Phase4 requires separate instruction.' if ok else 'Resolve specific reported discrepancy; do not alter frozen identities silently.',
                Review_Limits=summary['Scope_Limit'],As_Of_Date=datetime.now(timezone.utc).date().isoformat())
            prior=json.loads(r['Evidence_References_JSON']);prior.extend([{'Exact_Path':str(p),'SHA256':sha(p)} for p in [report,sp]]);r['Evidence_References_JSON']=json.dumps(prior)
            need(new[:2]==old[:2] and new[3:]==old[3:],'Another phase progress row changed')
            progress=self.table('Step5_Phase_Progress_Register_v4_Phase3.csv',new,fields)
        selected=[p for p in self.out.rglob('*') if p.is_file() and 'private_evidence' not in p.parts]
        manifest=self.save('Review_Member_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in selected],'Employee_Data_Excluded':True})
        package=self.out/(self.id+'_Review.zip')
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in selected+[manifest]:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'ZIP integrity failed')
            for r in json.loads(manifest.read_bytes())['Members']:need(hb(z.read(r['Relative_Path']))==r['SHA256'],'ZIP member hash conflict')
        self.save('Review_ZIP_SHA256.json',self.ref(package));self.complete=True
        print('\nPHASE 3:',status)
        for cid,title,mode in CHECKS:print(states[cid],cid,mode)
        print('Remaining discrepancies / missing information:',json.dumps(summary['Missing_Information'],indent=2))
        print('Report:',report,'\nAll alignment outputs:',self.out,'\nProgress successor:',progress,'\nReview ZIP:',package)
        print('Phase4 NOT EXECUTED. Models trained: 0. Original inputs and frozen specification preserved.')
        return package
