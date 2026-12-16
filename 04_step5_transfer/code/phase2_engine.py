"""Phase2 input verification only; no transformations, feature matrices or model imports."""
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
import csv,io,json,hashlib,math,re,traceback,uuid,zipfile

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def hb(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,default=str)+'\n').encode()
def digest(x):return hb(jb(x))
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(b):
    reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig')));heads=reader.fieldnames
    need(heads and len(heads)==len(set(heads)),'Missing/duplicate CSV headings')
    rows=list(reader);need(all(None not in r and all(v is not None for v in r.values()) for r in rows),'Malformed CSV row width')
    return heads,rows
def csvdata(rows,fields):
    s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
    return s.getvalue().encode('utf-8-sig')
def number(v):
    n=Decimal(v);need(n.is_finite(),'Nonfinite numerical value');return n

CHECKS=[
('P2_FROZEN_AUTHORITY','Bind the exact verified freeze, selected v5 and frozen input manifest','NEW_IDENTITY_BINDING'),
('P2_ACTIVE_IDENTITIES','Reuse D0 active-input verification after current-byte freshness binding','REUSED_D0'),
('P2_IDS_TARGETS','Reuse D0 unique Row_ID, target eligibility/count and shared-field checks','REUSED_D0'),
('P2_COMPENSATION_UNITS','Reuse D0 MonthlyIncome and Salary/12 consistency checks','REUSED_D0'),
('P2_CORRECTION_LINEAGE','Reuse accepted existing IBM correction registration and receipt','REUSED_REGISTERED_CORRECTION'),
('P2_SOURCE_SCHEMA','New raw-table allowed/prohibited-field and availability audit','NEW_MISSING_CHECK'),
('P2_PROTECTED_IDENTITIES','Bind the four protected files to frozen v5 and approved manifest pins','NEW_MISSING_CHECK'),
('P2_PROTECTED_COVERAGE','New unique protected-record coverage, target, age and sex joins','NEW_MISSING_CHECK'),
('P2_ORIGINAL_TRACE','New original-variable/source-cohort traceability without applying mappings','NEW_MISSING_CHECK'),
('P2_PRESERVATION','Confirm consumed original and frozen bytes unchanged','NEW_IDENTITY_READBACK'),
('P2_REPORT_READBACK','Verify complete evidence-linked input-verification report','NEW_OUTPUT')]
BASE_FIELDS=['Check_ID','Domain','Check','Expected','Observed','Status','Evidence_File','Comments',
    'Evidence_SHA256','Execution_Mode','Supporting_Evidence_JSON','Missing_Information_Needed','Observed_At_UTC']

class Phase2:
    def __init__(self,project,spec,code,fixture=False):
        self.project=Path(project);self.spec=spec;self.fixture=fixture
        gov=self.project/'02_transfer_governance';need(gov.is_dir(),'Existing governance folder missing: '+str(gov))
        self.id='PHASE2_INPUT_VERIFICATION_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
        self.out=gov/self.id;self.out.mkdir(exist_ok=False);self.originals={};self.rows={};self.data={};self.sources={};self.complete=False
        need(hb(code)==spec['Engine_SHA256'],'Phase2 code identity changed')
        self.put('code/phase2_engine.py',code);self.save('code/Phase2_Specification.json',spec)
        self.save('Run_Started.json',{'Phase':2,'Run_ID':self.id,'Status':'NOT_COMPLETE','Phase3_Executed':False,'Model_Fits':0,
            'Existing_Checks_To_Reuse':['D0_INPUT_IDENTITIES','D0_COHORTS'],'Runtime':'LOCAL_FIXTURE' if fixture else 'ACTUAL_GOOGLE_COLAB'})
        self.flush()
    def put(self,rel,b):
        p=self.out/rel;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(b)
        return p
    def save(self,rel,x):return self.put(rel,jb(x))
    def table(self,rel,rows,fields):return self.put(rel,csvdata(rows,fields))
    def ref(self,p):return {'Path':str(p),'SHA256':sha(p)}
    def path(self,p):return Path(self.spec.get('Fixture_Path_Map',{}).get(p,p)) if self.fixture else Path(p)
    def bound(self,path,expected,role):
        p=self.path(path);need(p.is_file(),f'Missing required {role}: {p}; expected SHA256={expected}. Supply this exact registered file or a documented identity resolution; no filename/latest-version fallback.')
        b=p.read_bytes();observed=hb(b)
        need(observed==expected,f'Identity conflict {role}: {p}; recorded={expected}; observed={observed}. Preserve the files; do not substitute versions or replace the recorded hash.')
        self.originals[str(p)]=observed;self.sources[role]={'Path':str(p),'Recorded_Path':path,'Recorded_SHA256':expected,'Observed_SHA256':observed,'SHA256':observed}
        return b
    def control(self,role):
        r=self.spec['Controls'][role];b=self.bound(r['Path'],r['SHA256'],role)
        self.put('reused_evidence/'+role+'/'+Path(r['Path']).name,b)
        return b
    def input(self,role):
        r=self.input_pins[role];return self.bound(r['Path'],r['Recorded_SHA256'],role)
    def step(self,cid,fn,depends=()):
        need(cid in dict((x[0],x[1]) for x in CHECKS),'Unknown Phase2 check')
        need(cid not in self.rows,'Check already recorded. Start a fresh run from Cell1 to retry.')
        before={str(p) for p in self.out.rglob('*') if p.is_file()};blocked=[x for x in depends if self.rows.get(x,{}).get('Status')!='PASS']
        status='BLOCKED' if blocked else 'FAIL'
        try:
            need(not blocked,'Prerequisites not PASS: '+', '.join(blocked));observed=fn() or {};status='PASS'
        except Exception as e:observed={'Failure_Reason':str(e),'Traceback':traceback.format_exc()}
        supporting=[self.ref(p) for p in self.out.rglob('*') if p.is_file() and str(p) not in before]
        at=datetime.now(timezone.utc).isoformat()
        p=self.save('checks/'+cid+'.json',{'Check_ID':cid,'Status':status,'Observed':observed,'Supporting_Evidence':supporting,'Observed_At_UTC':at})
        self.rows[cid]={'Status':status,'Observed':observed,'Evidence':self.ref(p),'Supporting':supporting,'Observed_At_UTC':at}
        self.flush();print(cid,status,observed.get('Failure_Reason',''))
    def flush(self):
        rows=[]
        for cid,title,mode in CHECKS:
            r=self.rows.get(cid,{});reason=r.get('Observed',{}).get('Failure_Reason','')
            rows.append({'Check_ID':cid,'Domain':'PHASE2_INPUT_VERIFICATION','Check':title,'Expected':'Observed assertion passes, or valid unchanged-source evidence reused',
                'Observed':json.dumps(r.get('Observed',{'Reason':'Not yet run'}),ensure_ascii=False),'Status':r.get('Status','NOT_RUN'),
                'Evidence_File':r.get('Evidence',{}).get('Path',''),'Comments':reason,'Evidence_SHA256':r.get('Evidence',{}).get('SHA256',''),
                'Execution_Mode':mode,'Supporting_Evidence_JSON':json.dumps(r.get('Supporting',[]),ensure_ascii=False),'Missing_Information_Needed':reason if reason else '',
                'Observed_At_UTC':r.get('Observed_At_UTC','')})
        (self.out/'Step5_Transfer_Input_Verification.csv').write_bytes(csvdata(rows,BASE_FIELDS))

    def anchor(self):
        need(self.fixture or ('google.colab' in __import__('sys').modules and Path('/content/drive/MyDrive').is_dir()),'Use actual Colab with mounted Drive')
        receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'))
        need(receipt['Freeze_Status']=='FROZEN_BY_RESEARCHER_CONFIRMATION' and commit['Status']=='VERIFIED_RESEARCHER_FREEZE','Reviewed freeze is not committed')
        need(commit['Receipt']['SHA256']==self.spec['Controls']['FREEZE_RECEIPT']['SHA256'],'Receipt/commit identity mismatch')
        need(receipt['Selected_Plan_SHA256']=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7','Wrong selected plan')
        self.control('FROZEN_PLAN');fm=self.control('FROZEN_INPUT_MANIFEST');_,manifest=parse(fm)
        self.input_pins={r['Input_Role']:r for r in manifest}
        need(len(self.input_pins)==len(manifest),'Ambiguous frozen input role')
        for role in ['IBM_STRICT','IBM_EXPANDED','IBM_CORRECTED_MASTER','HR_STRICT','HR_EXPANDED','HANDOFF_CONFIG','CORRECTION_REGISTRATION','EXPANDED_RECEIPT','FEATURE_DICTIONARY','Step3_Source_Variable_Inventory_v2.csv']:
            need(role in self.input_pins,'Frozen manifest missing required role '+role)
        need(any(x['Role']=='GOV_REGISTER_2' and x['Frozen_Snapshot']['SHA256']==hb(fm) for x in receipt['Frozen_Specification_Artifacts']),'Frozen input manifest not bound by receipt')
        self.progress_bytes=self.control('FROZEN_PROGRESS');self.receipt=receipt
        self.d0_report=self.control('D0_REPORT');_,report=parse(self.d0_report)
        for cid in ['D0_INPUT_IDENTITIES','D0_COHORTS','D0_SOURCE_PRESERVATION']:
            rows=[r for r in report if r['Check_ID']==cid];need(len(rows)==1 and rows[0]['Status']=='PASS','Saved D0 check not PASS: '+cid)
        self.d0_inputs=json.loads(self.control('D0_INPUT_CHECK'));self.d0_cohort_check=json.loads(self.control('D0_COHORT_CHECK'))
        need(self.d0_inputs['Status']==self.d0_cohort_check['Status']=='PASS','D0 check records not passing')
        self.control('D0_EXECUTED_CODE') # provenance only; never import or run it
        _,self.d0_identities=parse(self.control('D0_IDENTITIES'));_,co=parse(self.control('D0_COHORT_SUMMARY'));self.cohort_stats={r['Cohort']:r for r in co}
        return {'Frozen_Manifest':self.sources['FROZEN_INPUT_MANIFEST'],'Selected_Plan_SHA256':receipt['Selected_Plan_SHA256'],
            'Prior_Checks_Reused_Not_Rerun':True,'Phase3_Or_Training_Executed':False}

    def identities(self):
        roles=['IBM_STRICT','IBM_EXPANDED','IBM_CORRECTED_MASTER','HR_STRICT','HR_EXPANDED'];summary=[]
        for role in roles:
            b=self.input(role);head,rows=parse(b);prior=[r for r in self.d0_identities if r['Role']==role]
            need(len(prior)==1 and prior[0]['Identity_Status']=='MATCH','D0 identity evidence absent/ambiguous '+role)
            need(prior[0]['Path']==self.input_pins[role]['Path'] and prior[0]['Observed_SHA256']==hb(b)==prior[0]['Recorded_SHA256'],'D0 reuse source path/hash no longer applicable '+role)
            self.data[role]={'heads':head,'rows':rows};summary.append({'Role':role,**self.sources[role],'Prior_Check':'D0_INPUT_IDENTITIES','Reuse_Status':'APPLICABLE_UNCHANGED_BYTES'})
        p=self.save('Active_Input_Reuse_Binding.json',summary)
        return {'Reuse_Binding':self.ref(p),'Source_File_Freshness_Rebound':5,'D0_Identity_Procedure_Rerun':False}
    def reuse_cohorts(self):
        definitions=[('IBM','IBM_EXPANDED','Attrition'),('HR_Primary','HR_EXPANDED','Attrition_Primary'),('HR_A','HR_EXPANDED','Attrition_Sensitivity_A'),('HR_B','HR_EXPANDED','Attrition_Sensitivity_B')]
        self.cohorts={}
        for co,role,target in definitions:
            rows=self.data[role]['rows'];eligible=[r for r in rows if r[target]!='']
            # Select existing registered eligibility for the NEW joins; do not rerun D0 count/uniqueness tests.
            self.cohorts[co]={'role':role,'target':target,'rows':eligible,'byid':{r['Row_ID']:r for r in eligible},'stats':self.cohort_stats[co]}
        return {'Execution_Mode':'REUSED_D0_COHORTS','Existing_Cohort_Summary':self.sources['D0_COHORT_SUMMARY'],
            'Observed_Existing_Counts':[{k:r[k] for k in ['Cohort','Target','N','Positive','ID_Set_SHA256','ID_Label_SHA256']} for r in self.cohort_stats.values()],
            'Explanation':'Unique Row_ID, eligible binary targets/counts and Strict/master shared-field assertions reused because all corresponding input bytes still match. New protected/original-source joins run separately.'}
    def reuse_units(self):
        return {'Execution_Mode':'REUSED_D0_COHORTS','Prior_Evidence':self.sources['D0_COHORT_CHECK'],'Executed_Code_Identity':self.sources['D0_EXECUTED_CODE'],
            'Existing_Assertions':'D0 Gate.cohorts checked finite monthly compensation; IBM MonthlyIncome equality and HR Salary/12 consistency across exact Strict/Expanded input bytes.',
            'Units_Recalculated':False,'Interpretation':'Monthly pay-period conversion only; no currency, purchasing-power or component equivalence claim.'}
    def correction(self):
        registration=json.loads(self.input('CORRECTION_REGISTRATION'));receipt=json.loads(self.input('EXPANDED_RECEIPT'))
        need(registration['Status']=='PASS' and registration['Action']=='CREATED_NEW_VERSIONED_CORRECTION','Correction registration not applicable')
        for key,role in [('Master','IBM_CORRECTED_MASTER'),('Expanded','IBM_EXPANDED')]:
            need(registration[key+'_Path']==self.input_pins[role]['Path'] and registration[key+'_SHA256']==self.input_pins[role]['Recorded_SHA256'],'Active correction path/hash differs '+key)
        need(receipt['Active_Correction']['Master_SHA256']==registration['Master_SHA256'] and receipt['Step4_Internal_Datasets_Modified'] is False,'Recorded correction scope conflicts')
        return {'Existing_Registration':self.sources['CORRECTION_REGISTRATION'],'Existing_Receipt':self.sources['EXPANDED_RECEIPT'],
            'Execution_Mode':'REUSED_ACCEPTED_CORRECTION','Correction_Rebuilt':False,'Performance_Recomputed':False,'Original_Step4_Files_Modified':False}

    def schema(self):
        audit=[];problems=[]
        deny=re.compile(r'^(employeename|name|empid|employeeid|employeenumber|employmentstatus|employeestatus|terminationreason|termreason|dateoftermination|termdate|dob|dateofbirth|outcometaxonomy|outcometype|reasonforleaving)$')
        for role in ['IBM_STRICT','IBM_EXPANDED','IBM_CORRECTED_MASTER','HR_STRICT','HR_EXPANDED']:
            head=self.data[role]['heads'];rows=self.data[role]['rows'];expected=self.spec['Allowed_Raw_Columns'][role]
            extra=sorted(set(head)-set(expected));missing=sorted(set(expected)-set(head))
            prohibited=[c for c in head if deny.fullmatch(re.sub('[^a-z0-9]','',c.lower()))]
            for c in head:
                blanks=sum(r[c]=='' for r in rows)
                audit.append({'Role':role,'Column':c,'Present':True,'Missing_N':blanks,'Allowed_Raw_Column':c in expected,'Prohibited_Field':c in prohibited,
                    'Role_In_Table':'ANONYMOUS_JOIN_KEY_NOT_PREDICTOR' if c=='Row_ID' else 'TARGET_NOT_PREDICTOR' if c.startswith('Attrition') else 'RAW_UNIT_HELPER_NOT_EXTRA_PREDICTOR' if c in ['Salary','MonthlyIncome'] else 'REGISTERED_INPUT_INGREDIENT',
                    'Phase3_Transformations_Performed':False})
                if c not in ['Row_ID','Attrition','Attrition_Primary','Attrition_Sensitivity_A','Attrition_Sensitivity_B'] and blanks==len(rows):problems.append(role+' entirely missing required field '+c)
            if extra or missing or prohibited:problems.append(role+': unexpected='+str(extra)+' missing='+str(missing)+' prohibited='+str(prohibited))
            # This is a raw-input privacy/schema audit; it does not construct source/external X.
            need(all(re.fullmatch(('IBM' if role.startswith('IBM') else 'HR')+r'_ROW_[A-F0-9]{12}',r['Row_ID']) for r in rows),'Anonymous Row_ID format unexpected '+role)
        p=self.table('Raw_Input_Field_Audit.csv',audit,list(audit[0]));need(not problems,'; '.join(problems))
        return {'Audit':self.ref(p),'Model_X_Created':False,'Ordinary_Missingness':'Counts recorded; frozen permitted source-only imputation policy is retained, not applied. Eligible missing target remains prohibited under reused D0 checks.',
            'No_Employee_Names_Original_IDs_Termination_Status_Or_Outcome_Taxonomy_Fields':True}

    def source_manifest(self):
        if hasattr(self,'step3_manifest'):return
        config=json.loads(self.input('HANDOFF_CONFIG'));p=config['STEP3_RECORDED_INPUTS']['INPUT_MANIFEST']
        root=self.spec['Step3_Root'];need(config['APPROVED_STEP3_PACKAGE_DIR']==root,'Recorded approved Step3 root differs')
        b=self.bound(root+'/'+p['Relative_Path'],p['SHA256'],'STEP3_APPROVED_INPUT_MANIFEST')
        _,rows=parse(b);self.step3_manifest={r['Relative_Path']:r for r in rows};need(len(rows)==len(self.step3_manifest),'Ambiguous approved Step3 manifest paths')
    def protected_identities(self):
        self.source_manifest();self.protected={};bindings=[]
        for co,rec in self.spec['Protected'].items():
            row=self.step3_manifest.get(rec['Relative_Path']);need(row and row['SHA256']==rec['SHA256'],'Protected plan/Step3 manifest identity conflict '+co)
            b=self.bound(self.spec['Step3_Root']+'/'+rec['Relative_Path'],rec['SHA256'],'PROTECTED_'+co);heads,rows=parse(b)
            self.protected[co]={'heads':heads,'rows':rows};bindings.append({'Cohort':co,**self.sources['PROTECTED_'+co],'Authority':'Frozen v5 AppendixA14 and pinned approved Step3 input manifest'})
        p=self.save('Protected_Identity_Bindings.json',bindings)
        return {'Bindings':self.ref(p),'Files_Observed':len(bindings),'Subgroup_Performance_Or_Fairness_Analysis':False}
    def protected_coverage(self):
        summaries=[];failures=[]
        for co,record in self.protected.items():
            rows=record['rows'];heads=record['heads'];active=self.cohorts[co]['byid'];target=self.cohorts[co]['target']
            permitted=['Row_ID','Age','Age_Group','Sex_Gender_Category','Attrition']+([] if co=='IBM' else ['RaceDesc','HispanicLatino','CitizenDesc'])
            need(set(heads)==set(permitted),'Unexpected/missing protected fields '+co)
            ids=[r['Row_ID'] for r in rows];duplicates=len(ids)-len(set(ids));missing=set(active)-set(ids);extra=set(ids)-set(active)
            label=age=sex=category=0
            for r in rows:
                if r['Row_ID'] not in active:continue
                a=active[r['Row_ID']]
                if number(r['Attrition'])!=number(a[target]):label+=1
                if number(r['Age'])!=number(a['Age']):age+=1
                if r['Sex_Gender_Category']!=a['Sex_Gender']:sex+=1
                if r['Sex_Gender_Category'] not in ['F','M'] or r['Age_Group'] not in ['18-29','30-39','40-49','50+']:category+=1
            observed={'Cohort':co,'Protected_N':len(ids),'Expected_Eligible_N_From_D0':self.cohort_stats[co]['N'],'Duplicate_Row_IDs':duplicates,'Missing_Coverage_N':len(missing),'Extra_N':len(extra),
                'Target_Mismatches':label,'Age_Mismatches':age,'Sex_Gender_Mismatches':sex,'Invalid_Protected_Codes':category,'Protected_ID_Set_SHA256':digest(sorted(ids)),
                'Expected_ID_Set_SHA256_From_D0':self.cohort_stats[co]['ID_Set_SHA256']}
            summaries.append(observed)
            if duplicates or missing or extra or label or age or sex or category or observed['Protected_ID_Set_SHA256']!=observed['Expected_ID_Set_SHA256_From_D0']:failures.append(co)
        p=self.table('Protected_Record_Coverage.csv',summaries,list(summaries[0]));need(not failures,'Protected-record coverage/alignment failed for '+', '.join(failures)+'; see '+str(p))
        return {'Coverage':self.ref(p),'Cohorts_Checked':4,'Employee_Level_Protected_Values_Exported':False,'Fairness_Rates_Or_Models_Computed':False}

    def original_trace(self):
        self.source_manifest();_,dictionary=parse(self.input('FEATURE_DICTIONARY'));_,inventory=parse(self.input('Step3_Source_Variable_Inventory_v2.csv'))
        features=self.spec['Trace_Features'];traces=[];cohort_audit=[]
        for co,cohort in self.cohorts.items():
            rel=self.spec['Original_Sources'][co];entry=self.step3_manifest.get(rel);need(entry,'Approved manifest missing original-variable source '+rel)
            raw=self.bound(self.spec['Step3_Root']+'/'+rel,entry['SHA256'],'ORIGINAL_VARIABLES_'+co);heads,rows=parse(raw)
            ids=[r['Row_ID'] for r in rows];need(len(ids)==len(set(ids)),'Duplicate IDs in original-variable source '+co)
            need(set(ids)==set(cohort['byid']),'Original source/eligible transfer IDs differ '+co)
            domain='IBM' if co=='IBM' else 'HR';numeric=['Age','MonthlyIncome'] if domain=='IBM' else ['Age_At_Reference','Salary']
            for r in rows:
                a=cohort['byid'][r['Row_ID']]
                need(number(r['Attrition'])==number(a[cohort['target']]),'Original target trace mismatch '+co)
                need(number(r[numeric[0]])==number(a['Age']),'Original age trace mismatch '+co)
                need(number(r[numeric[1]])==number(a[numeric[1]]),'Original monetary-variable trace mismatch '+co)
            for f in features:
                rawname=f[domain];need(rawname in heads,'Original variable missing '+co+' '+rawname)
                inv=[r for r in inventory if r['Dataset']==domain and r['Original variable']==rawname];need(len(inv)==1,'Missing/ambiguous source inventory variable '+domain+' '+rawname)
                docs=[r for r in dictionary if r['IBM source variable']==f['IBM'] and r['HR source variable']==f['HR']];need(len(docs)==1,'Missing/ambiguous frozen dictionary trace for '+f['Construct'])
                traces.append({'Cohort':co,'Construct':f['Construct'],'Transfer_Input_Field':f['Transfer'],'Original_Variable':rawname,'Original_Source_Path':self.sources['ORIGINAL_VARIABLES_'+co]['Path'],
                    'Original_Source_SHA256':entry['SHA256'],'Source_Inventory_Layer':inv[0]['Source layer'],'Original_Or_Derived':inv[0]['Whether original or derived'],
                    'Recorded_Transformation_Text':docs[0][domain+' transformation'],'Transformation_Applied_In_Phase2':False,
                    'Trace_Status':'ORIGINAL_FIELD_AND_APPROVED_DOCUMENTARY_LINEAGE_CONFIRMED','Limits':'Harmonized value/category/formula validation and source/external model-X alignment remain Phase3.'})
            cohort_audit.append({'Cohort':co,'Matched_N':len(ids),'Original_ID_Set_SHA256':digest(sorted(ids)),'Existing_D0_ID_Set_SHA256':self.cohort_stats[co]['ID_Set_SHA256'],
                'Targets_Age_And_Original_Monetary_Values_Match_By_Row_ID':True,'New_Mappings_Applied':False})
        p=self.table('Original_Variable_Traceability.csv',traces,list(traces[0]));q=self.table('Original_Source_Cohort_Linkage.csv',cohort_audit,list(cohort_audit[0]))
        return {'Variable_Traceability':self.ref(p),'Source_Cohort_Linkage':self.ref(q),'Trace_Rows':len(traces),'Raw_Personally_Identified_Datasets_Required':False,
            'Original_Source_Layer':'Approved Step3 original-variable internal tables; read-only traceability, not Step4 predictor changes','Phase3_Transformations_Or_Model_X_Creation':False}
    def preservation(self):
        for p,expected in self.originals.items():need(Path(p).is_file() and sha(p)==expected,'Consumed original changed: '+p)
        p=self.save('Consumed_Original_Identities.json',self.originals)
        return {'Unchanged_Original_Files':len(self.originals),'Evidence':self.ref(p),'Frozen_Specification_Modified':False,'Original_Folds_Or_Corrections_Rebuilt':False}
    def report_check(self):
        need(all(self.rows.get(cid,{}).get('Status')=='PASS' for cid,_,_ in CHECKS if cid!='P2_REPORT_READBACK'),'Some mandatory Phase2 checks not PASS')
        _,rows=parse((self.out/'Step5_Transfer_Input_Verification.csv').read_bytes())
        need(len(rows)==len(CHECKS) and len({r['Check_ID'] for r in rows})==len(CHECKS),'Missing/duplicate mandatory report row')
        for cid,r in self.rows.items():need(sha(r['Evidence']['Path'])==r['Evidence']['SHA256'],'Result evidence changed '+cid)
        return {'Mandatory_Phase2_Checks':len(CHECKS),'Existing_D0_Procedures_Rerun':0,'Phase3_Executed':False,'Model_Fits':0}

    def finish(self):
        if self.complete:return self.package
        self.flush();statuses={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid,_,_ in CHECKS};passed=all(v=='PASS' for v in statuses.values())
        status='COMPLETE_INPUT_VERIFICATION' if passed else 'INCOMPLETE_BLOCKED'
        if self.fixture:status='LOCAL_FIXTURE_ONLY_'+status
        summary={'Phase':2,'Phase2_Status':status,'Mandatory_Checks':statuses,'Evidence_Basis':'Reused valid unchanged-source D0 checks plus only missing Phase2 checks/outputs',
            'Report':self.ref(self.out/'Step5_Transfer_Input_Verification.csv'),'Phase3_Executed':False,'Models_Trained':0,'Corrections_Rebuilt':False,
            'Missing_Information':[{'Check_ID':cid,'Reason':r['Observed'].get('Failure_Reason','')} for cid,r in self.rows.items() if r['Status']!='PASS'],
            'Later_Phases':'Phase3–5 await individual review; Phases6–13 NOT STARTED. No next phase is executed automatically.'}
        summaryfile=self.save('Phase2_Review_Summary.json',summary)
        if hasattr(self,'progress_bytes'):
            fields,old=parse(self.progress_bytes);new=json.loads(json.dumps(old));row=new[1]
            row['Status']=status;row['Preparation_Status']='Observed Phase2 checks recorded; reuse and newly executed checks distinguished.'
            row['Work_Actually_Performed']='Reviewed the frozen input manifest; rebound exact current inputs to reused D0 checks; audited raw fields, protected coverage and original-variable traceability. No Phase3 transformation or model fit.'
            row['Missing_Deliverables_Or_Review']='None for mandatory Phase2 checks.' if passed else 'Resolve the failed/blocked/not-run checks in Step5_Transfer_Input_Verification.csv; do not assume completion.'
            row['Next_Action']='Individual Phase3 evidence review when requested; do not execute Phase3 or train automatically.' if passed else 'Resolve the exact missing information shown in Phase2 evidence; preserve all originals.'
            refs=json.loads(row['Evidence_References_JSON']);refs += [self.ref(summaryfile),self.ref(self.out/'Step5_Transfer_Input_Verification.csv')];row['Evidence_References_JSON']=json.dumps(refs,ensure_ascii=False)
            row['Substantive_Model_Execution_Status']='NOT_RUN';row['Review_Limits']='Observed Phase2-only input verification; D0 computational checks reused, no Phase3 processing or model fitting.'
            need(new[0]==old[0] and new[2:]==old[2:],'Other phases changed')
            progress=self.table('Step5_Phase_Progress_Register_v3_Phase2.csv',new,fields)
        else:progress=None
        selected=[p for p in self.out.rglob('*') if p.is_file() and 'private_evidence' not in p.relative_to(self.out).parts]
        manifest=self.save('Review_Member_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in selected],
            'Employee_Data_Excluded':True,'Progress_Successor':self.ref(progress) if progress else 'NOT_CREATED: frozen progress identity was not verified'})
        self.package=self.out/(self.id+'_Review.zip')
        with zipfile.ZipFile(self.package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in selected+[manifest]:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(self.package) as z:
            need(z.testzip() is None,'Review ZIP CRC failure')
            for r in json.loads(manifest.read_bytes())['Members']:need(hb(z.read(r['Relative_Path']))==r['SHA256'],'ZIP member mismatch')
        self.save('Review_ZIP_SHA256.json',self.ref(self.package));self.complete=True
        print('\nPHASE2:',status)
        for cid,title,mode in CHECKS:print(statuses[cid],cid,mode)
        print('Report:',self.out/'Step5_Transfer_Input_Verification.csv','\nProgress successor:',progress,'\nReview ZIP:',self.package)
        print('Frozen specification and originals preserved. Phase3 NOT EXECUTED. No models trained.')
        return self.package
