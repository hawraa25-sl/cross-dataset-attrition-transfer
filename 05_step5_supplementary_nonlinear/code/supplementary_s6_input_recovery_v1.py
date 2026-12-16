"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S6 input diagnostic and registered comparison recovery; original values are never replaced.
"""
from pathlib import Path
from decimal import Decimal,localcontext,InvalidOperation
from collections import Counter
import json,math,hashlib,ast,inspect,io,csv
import supplementary_s6_gate_v1 as B
U=B.U
LABEL=U.LABEL
POLICY_SHA='f877ed9aea3c8e82c5dde2715bc5a4d3a7cf3f1b933fad0038e30a52851fc081'

def dec(value):
    x=Decimal(value);U.need(x.is_finite(),'Nonfinite numerical ingredient');return x

def registered_numeric_equal(gate,a,b,domain,column):
    U.need(getattr(gate,'registered_comparison_verified',False),'Registered comparison policy has not been verified')
    U.need(column in ['Age','Compensation_Raw_Monthly'],'No registered tolerance for this predictor')
    if a=='' or b=='':return a==b
    x,y=float(dec(a)),float(dec(b));return math.isfinite(x) and math.isfinite(y) and math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-12)

def comparison_metrics(a,b,annual=None):
    with localcontext() as ctx:
        ctx.prec=70;x,y=dec(a),dec(b);absolute=abs(x-y);scale=max(abs(x),abs(y));relative=absolute/scale if scale else Decimal(0)
        result={'Strict_Compensation_Raw_Monthly':a,'Expanded_Compensation_Raw_Monthly':b,'Absolute_Difference_Decimal':str(absolute),'Relative_Difference_Max_Abs_Decimal':str(relative),'Absolute_Difference_Binary64':repr(abs(float(x)-float(y))),'Relative_Difference_Max_Abs_Binary64':repr(abs(float(x)-float(y))/max(abs(float(x)),abs(float(y))) if max(abs(float(x)),abs(float(y))) else 0.),'Exact_Decimal_Equal':x==y,'Exact_Binary64_Equal':float(x)==float(y),'Within_Registered_Pair_Policy':math.isclose(float(x),float(y),rel_tol=1e-12,abs_tol=1e-12),'Max_Binary64_ULP':repr(max(math.ulp(float(x)),math.ulp(float(y))))}
        if annual is not None:
            salary=dec(annual);expected=salary/Decimal(12);binary_expected=float(salary)/12.
            result.update(Original_Salary=annual,Monthly_From_Original_Salary_Decimal=str(expected),Strict_Minus_Original_Monthly_Decimal=str(x-expected),Expanded_Minus_Original_Monthly_Decimal=str(y-expected),Strict_Within_Recorded_Unit_Rule=abs(float(x)-binary_expected)<=1e-10+1e-12*abs(binary_expected),Expanded_Within_Recorded_Unit_Rule=abs(float(y)-binary_expected)<=1e-10+1e-12*abs(binary_expected))
        return result

def unique_binding(gate,role):
    rr=[r for r in gate.bindingrows if r['Logical_Role']==role];unique={(r['Resolved_Current_Path'],r['Recorded_Expected_SHA256'],r['Observed_SHA256']) for r in rr}
    U.need(len(unique)==1,'Missing/ambiguous exact lineage role '+role);path,expected,observed=next(iter(unique));U.need(expected==observed,'Lineage binding lacks matching recorded hash '+role)
    p={'Path':path,'SHA256':expected};gate.read(p,'REPAIR_'+role);return p,rr

def make_class():
    from supplementary_s6_inputs_registered_v2 import inputs as fixed_inputs
    class RecoveredS6(B.S6):
        def authority(self):
            result=super().authority();recovery=self.cfg['Input_Recovery'];predecessor=recovery['Predecessor']
            for name,p in predecessor['Code'].items():self.read(p,'PREDECESSOR_CODE_'+name)
            oldcheck=self.obj(predecessor['Failed_Input_Check'],'PREDECESSOR_INPUT_FAILURE');U.need(oldcheck['Check_ID']=='S6_INPUTS' and oldcheck['Status']=='FAIL','Exact predecessor input failure not established')
            oldreceipt=self.obj(predecessor['Delivery_Receipt'],'PREDECESSOR_DELIVERY');U.need(oldreceipt['Run_ID']==recovery['Predecessor_Run_ID'] and oldreceipt['S6_Complete'] is False,'Predecessor unexpectedly complete')
            self.read(predecessor['Archive'],'PREDECESSOR_ARCHIVE')
            self.save('S6_Input_Repair_Implementation_Binding.json',{'Predecessor':predecessor,'Predecessor_Run_ID':recovery['Predecessor_Run_ID'],'Old_Comparison':'Exact float equality','New_Comparison':'Only the already registered P3 Age/Compensation comparison; policy must verify before use','Registered_Policy_SHA256':POLICY_SHA,'Successor_Code':self.codepins,'Derived_Input_Method':recovery['Derived_Input_Method'],'Data_Values_Modified':False,'Frozen_S5_Modified':False,'Decision_Policy':'Any missing lineage, out-of-policy discrepancy or unsupported new comparison blocks S6_INPUTS'})
            result['Input_Recovery']='Versioned comparator diagnostic; no input normalization';return result
        def diagnose_hr(self):
            self.registered_comparison_verified=False;private=self.out/'private_diagnostics';private.mkdir(exist_ok=True);diagnostics=[];blockers=[];lineage=[];all_references={};summary={}
            try:
                # Resolve by the frozen roles, never by filename similarity or row position.
                pins={role:self.rolepins[role] for role in ['HR_STRICT','HR_EXPANDED']}
                for role in pins:
                    if self.cfg['Input_Recovery'].get('Expected_HR_Hashes'):U.need(pins[role]['SHA256']==self.cfg['Input_Recovery']['Expected_HR_Hashes'][role],'Incorrect frozen HR role selection '+role)
                tables={role:B.rows(self.read(p,role+'_DIAGNOSTIC')) for role,p in pins.items()};by={}
                for role,rr in tables.items():
                    ids=[r['Row_ID'] for r in rr];U.need(ids and len(ids)==len(set(ids)),'Duplicate/empty IDs in '+role);by[role]={r['Row_ID']:r for r in rr}
                a,b=by['HR_STRICT'],by['HR_EXPANDED'];all_references.update(pins)
                if set(a)!=set(b):
                    for i in sorted(set(a)^set(b)):
                        diagnostics.append({'Row_ID':i,'Cohort':'HR_Primary','Eligible':'UNRESOLVED_WITH_INCOMPLETE_ID_ALIGNMENT','Strict_Compensation_Raw_Monthly':a.get(i,{}).get('Compensation_Raw_Monthly','MISSING_EMPLOYEE'),'Expanded_Compensation_Raw_Monthly':b.get(i,{}).get('Compensation_Raw_Monthly','MISSING_EMPLOYEE'),'Lineage_Status':'ID_SET_CONFLICT'})
                    summary.update(Strict_Only_ID_Count=len(set(a)-set(b)),Expanded_Only_ID_Count=len(set(b)-set(a)))
                    raise ValueError('Strict/Expanded ID sets differ; see private diagnostic; positional comparison forbidden')
                tr=B.rows(self.read(self.rolepins['TARGET_REGISTER'],'DIAGNOSTIC_TARGET_REGISTER'));target=next(r for r in tr if r['Cohort']=='HR_Primary');eligible={i:int(dec(r[target['Target']])) for i,r in b.items() if r[target['Target']]!=''}
                U.need(len(eligible)==int(target['Eligible_N']) and sum(eligible.values())==int(target['Positive_N']),'HR eligibility/class identity differs')
                U.need(self.R.digest(sorted(eligible))==target['Eligible_ID_Set_SHA256'] and self.R.digest(sorted(eligible.items()))==target['Target_ID_Label_SHA256'],'HR eligible ID/label identities differ')
                primary_ids=list(eligible)
                # Collect every differing eligible pay row BEFORE optional lineage reads.
                # An unresolved policy/source must not erase the factual discrepancy table.
                positions={role:{r['Row_ID']:j for j,r in enumerate(rr)} for role,rr in tables.items()}
                for i in primary_ids:
                    left,right=a[i]['Compensation_Raw_Monthly'],b[i]['Compensation_Raw_Monthly']
                    if left!=right:
                        row={'Row_ID':i,'Cohort':'HR_Primary','Eligible':True,'Strict_Compensation_Raw_Monthly':left,'Expanded_Compensation_Raw_Monthly':right,'Strict_Row_Position_Zero_Based':positions['HR_STRICT'][i],'Expanded_Row_Position_Zero_Based':positions['HR_EXPANDED'][i],'Strict_Input_Path':pins['HR_STRICT']['Path'],'Strict_Input_SHA256':pins['HR_STRICT']['SHA256'],'Expanded_Input_Path':pins['HR_EXPANDED']['Path'],'Expanded_Input_SHA256':pins['HR_EXPANDED']['SHA256'],'Lineage_Status':'PENDING_EXACT_EVIDENCE'}
                        try:row.update(comparison_metrics(left,right))
                        except Exception as e:row['Numeric_Parse_Failure']=str(e)
                        diagnostics.append(row)
                summary.update(Eligible_N=len(eligible),Positive_N=sum(eligible.values()),Unique_Aligned_IDs=True,ID_Sets_Equal=True,Order_Equal=[r['Row_ID'] for r in tables['HR_STRICT']]==[r['Row_ID'] for r in tables['HR_EXPANDED']],Alignment_Used='Exact Row_ID join; never row position')
                for role in pins:
                    pin,rr=unique_binding(self,role);lineage.extend({'Logical_Role':role,'Recorded_Path':r['Historical_Recorded_Path'],'Resolved_Path':r['Resolved_Current_Path'],'Recorded_SHA256':r['Recorded_Expected_SHA256'],'Observed_SHA256':r['Observed_SHA256'],'Governing_Record':r['Governing_Record'],'Resolution_Rationale':r.get('Resolution_Rationale','')} for r in rr)
                    all_references[role]=pin
                # The old S3 repair explicitly bound this exact P3 policy.
                policypin,policybind=unique_binding(self,'REGISTERED_NUMERIC_ALIGNMENT_TOLERANCE');U.need(policypin['SHA256']==POLICY_SHA,'Unexpected comparison policy identity')
                policyrows=B.rows(self.read(policypin,'GOVERNING_NUMERIC_POLICY'));p3primary=next(r for r in policyrows if r['Cohort']=='HR_Primary')
                U.need(all(r['Status']=='PASS' and r['Shared_Feature_Mismatch_N']=='0' and r['Numeric_Audit_Tolerance']=='rtol=atol=1e-12; observed values retained' for r in policyrows),'Recorded numerical policy is not applicable/PASS')
                U.need(int(p3primary['Strict_Rows'])==int(p3primary['Expanded_Rows'])==len(eligible) and p3primary['ID_Set_Equal']=='True','Policy cohort applicability differs')
                p3pin,_=unique_binding(self,'P3_REPORT');U.need(Path(p3pin['Path']).parent==Path(policypin['Path']).parent,'Policy does not belong to the bound P3 run')
                p3report=B.rows(self.read(p3pin,'GOVERNING_P3_REPORT'));U.need(all(r['Status']=='PASS' for r in p3report),'Governing P3 report not PASS')
                # Verify the actual executed P3 comparator implementation, not just prose.
                p3codepin={'Path':str(Path(policypin['Path']).parent/'code'/'phase3_checks.py'),'SHA256':self.cfg['Input_Recovery']['P3_Comparison_Code_SHA256']};p3code=self.read(p3codepin,'GOVERNING_P3_COMPARATOR_CODE').decode('utf-8-sig');tree=ast.parse(p3code)
                calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='isclose' and {kw.arg:ast.literal_eval(kw.value) for kw in n.keywords}=={'rel_tol':1e-12,'abs_tol':1e-12}]
                U.need(calls,'Executed P3 comparator does not confirm math.isclose semantics')
                # Bind exact same input bytes in the P3/frozen input manifest.
                manifestpin,_=unique_binding(self,'INPUT_MANIFEST');manifest=B.rows(self.read(manifestpin,'GOVERNING_INPUT_MANIFEST'))
                for role,p in pins.items():
                    U.need(any(r.get('Input_Role')==role and r.get('Path')==p['Path'] and r.get('Recorded_SHA256')==r.get('Observed_SHA256')==p['SHA256'] for r in manifest),'Current HR file absent from frozen input manifest '+role)
                # Original-variable traceability is already recorded, not inferred from a helper name.
                tracepin=self.cfg['Input_Recovery']['Traceability_Record'];unitpin=self.cfg['Input_Recovery']['Unit_Check'];trace=B.rows(self.read(tracepin,'ORIGINAL_VARIABLE_TRACEABILITY'));unit=self.obj(unitpin,'ORIGINAL_COMPENSATION_UNIT_CHECK');U.need(unit['Status']=='PASS','Recorded compensation-unit check not PASS')
                prior=unit['Observed']['Prior_Evidence'];priorpin={'Path':prior['Path'],'SHA256':prior.get('SHA256',prior.get('Recorded_SHA256'))};priorcheck=self.obj(priorpin,'ORIGINAL_D0_COHORT_UNIT_EVIDENCE');U.need(priorcheck['Status']=='PASS','Original D0 unit/cohort evidence not PASS');all_references['Original_D0_Unit_Check']=priorpin
                record=next(r for r in trace if r['Cohort']=='HR_Primary' and r['Construct']=='Compensation' and r['Transfer_Input_Field']=='Compensation_Raw_Monthly')
                U.need(record['Original_Variable']=='Salary' and 'annual Salary by 12' in record['Recorded_Transformation_Text'],'Compensation lineage/formula differs')
                originalpin={'Path':record['Original_Source_Path'],'SHA256':record['Original_Source_SHA256']};original=B.rows(self.read(originalpin,'ORIGINAL_HR_PRIMARY_COMPENSATION_SOURCE'))
                U.need(original and 'Row_ID' in original[0] and 'Salary' in original[0],'Original HR source requires recorded Row_ID/Salary join; no positional fallback')
                oids=[r['Row_ID'] for r in original];U.need(len(oids)==len(set(oids)) and set(primary_ids)<=set(oids),'Original HR Row_ID lineage missing/ambiguous');orig={r['Row_ID']:r for r in original}
                d0pin=unit['Observed']['Executed_Code_Identity'];d0={'Path':d0pin['Path'],'SHA256':d0pin.get('SHA256',d0pin.get('Recorded_SHA256'))};code=self.read(d0,'RECORDED_MONTHLY_UNIT_CHECK_CODE').decode('utf-8-sig');U.need('np.allclose(pay,pd.to_numeric(x.Salary)/12,rtol=1e-12,atol=1e-10)' in code,'Original Salary/12 tolerance not verified')
                for name,p in [('Pair_Policy',policypin),('Policy_Execution_Code',p3codepin),('P3_Report',p3pin),('Input_Manifest',manifestpin),('Original_Traceability',tracepin),('Unit_Check',unitpin),('Original_HR_Source',originalpin),('Unit_Execution_Code',d0)]:all_references[name]=p
                mismatch_ids=[];outside=[];unitbad=[];helperbad=[];serialization_ids=[]
                for i in primary_ids:
                    x,y=a[i],b[i];salary=orig[i]['Salary'];metrics=comparison_metrics(x['Compensation_Raw_Monthly'],y['Compensation_Raw_Monthly'],salary)
                    if not metrics['Strict_Within_Recorded_Unit_Rule'] or not metrics['Expanded_Within_Recorded_Unit_Rule']:unitbad.append(i)
                    if any('Salary' in row and dec(row['Salary'])!=dec(salary) for row in [x,y]):helperbad.append(i)
                    numeric_difference=False
                    for col in self.policy['STRICT']['Columns']:
                        left,right=x[col],y[col]
                        if col in ['Age','Compensation_Raw_Monthly']:
                            if left=='' or right=='':equal=left==right;exact=equal
                            else:exact=float(dec(left))==float(dec(right));equal=math.isclose(float(dec(left)),float(dec(right)),rel_tol=1e-12,abs_tol=1e-12)
                            numeric_difference|=not exact
                        else:equal=left==right
                        if not equal:outside.append({'Row_ID':i,'Column':col})
                    if numeric_difference:serialization_ids.append(i)
                    if x['Compensation_Raw_Monthly']!=y['Compensation_Raw_Monthly']:
                        mismatch_ids.append(i)
                        next(row for row in diagnostics if row['Row_ID']==i).update({'Lineage_Status':'VERIFIED_BY_ROW_ID_AND_RECORDED_HASH','Row_ID':i,'Cohort':'HR_Primary','Eligible':True,'Strict_Row_Position_Zero_Based':next(j for j,r in enumerate(tables['HR_STRICT']) if r['Row_ID']==i),'Expanded_Row_Position_Zero_Based':next(j for j,r in enumerate(tables['HR_EXPANDED']) if r['Row_ID']==i),**metrics,'Original_Variable':'Salary','Original_Source_Path':originalpin['Path'],'Original_Source_SHA256':originalpin['SHA256'],'Traceability_Record_Path':tracepin['Path'],'Traceability_Record_SHA256':tracepin['SHA256'],'Recorded_Transformation':record['Recorded_Transformation_Text'],'Strict_Input_Path':pins['HR_STRICT']['Path'],'Strict_Input_SHA256':pins['HR_STRICT']['SHA256'],'Expanded_Input_Path':pins['HR_EXPANDED']['Path'],'Expanded_Input_SHA256':pins['HR_EXPANDED']['SHA256'],'Governing_Comparison_Record_Path':policypin['Path'],'Governing_Comparison_Record_SHA256':policypin['SHA256'],'Specific_Exporter_Or_Rounding_Operation':'NOT_ASSERTED; the prior audit records serialization-level differences; source lineage and registered comparison are verified independently'})
                if len(serialization_ids)!=int(p3primary['Exact_Numeric_Serialization_Difference_Rows']):blockers.append({'Classification':'DIFFERENT_NUMERIC_DISCREPANCY_PATTERN_FROM_RECORDED_P3','Required_Information':'Reconcile the new discrepancy pattern against the governing inputs before adopting its classification','Recorded_Count':int(p3primary['Exact_Numeric_Serialization_Difference_Rows']),'Observed_Count':len(serialization_ids)})
                if outside:blockers.append({'Classification':'GENUINELY_INCONSISTENT_COMMON_INPUTS','Required_Information':'Authoritative input-resolution decision identifying intended source values; no automatic file replacement','Count':len(outside)})
                if unitbad:blockers.append({'Classification':'COMPENSATION_UNIT_LINEAGE_CONFLICT','Required_Information':'Resolve original Salary/12 discrepancy against verified source lineage','Count':len(unitbad)})
                if helperbad:blockers.append({'Classification':'ORIGINAL_SALARY_HELPER_CONFLICT','Required_Information':'Resolve source-variable traceability/alignment','Count':len(helperbad)})
                summary.update(Compensation_Text_Difference_Employee_N=len(mismatch_ids),Exact_Numeric_Difference_Employee_N=len(serialization_ids),Previously_Recorded_P3_Serialization_Difference_Employee_N=int(p3primary['Exact_Numeric_Serialization_Difference_Rows']),Outside_Registered_Comparison_N=len(outside),Salary_Unit_Lineage_Conflict_N=len(unitbad),Original_Salary_Helper_Conflict_N=len(helperbad),References=all_references,Comparison_Semantics='math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-12): abs(x-y) <= max(1e-12,1e-12*max(abs(x),abs(y)))',Unit_Check_Semantics='Previously executed np.allclose(monthly,Salary/12,rtol=1e-12,atol=1e-10); distinct from pair-comparison policy',Policy_Is_New=False,Input_Values_Replaced=False)
                self.registered_comparison_verified=not blockers
                summary['Classification']='APPROVED_RECORDED_SERIALIZATION_PRECISION_DIFFERENCES_AND_S6_COMPARATOR_DEFECT' if not blockers else 'UNRESOLVED_REQUIRED_INPUT_CONFLICT'
                summary['Cause_Limit']='No claim is made about a particular rounding/export operation. The same immutable files, same prior numerical discrepancy count, original Salary/12 lineage and already registered audit policy establish whether the existing values are acceptable.'
            except Exception as e:
                blockers.append({'Classification':'INSUFFICIENT_OR_CONFLICTING_REQUIRED_EVIDENCE','Required_Information':str(e)});summary['Classification']='UNRESOLVED_REQUIRED_EVIDENCE';summary['Diagnostic_Failure']=str(e)
            finally:
                fields=list(dict.fromkeys(['Analysis_Label','Row_ID','Cohort','Strict_Compensation_Raw_Monthly','Expanded_Compensation_Raw_Monthly','Absolute_Difference_Decimal','Relative_Difference_Max_Abs_Decimal',*(k for r in diagnostics for k in r)]));s=io.StringIO(newline='');w=csv.DictWriter(s,fields);w.writeheader();w.writerows({'Analysis_Label':LABEL,**r} for r in diagnostics)
                privatepin=U.atomic(private/'S6_HR_Eligible_Compensation_Differences.csv',s.getvalue().encode('utf-8-sig'))
                linepin=self.csv('S6_HR_Recorded_Source_Lineage.csv',lineage or [{'Status':'NOT_RESOLVED'}]);summary.update(Full_Employee_Level_Diagnostic=privatepin,Recorded_Lineage=linepin,Blockers=blockers,New_Researcher_Decision_Required=bool(blockers),Values_Modified=False,Employee_Diagnostic_Excluded_From_Compact_ZIP=True)
                self.diagnostic_pin=self.save('S6_Input_Discrepancy_Diagnostic_Summary.json',summary)
            U.need(not blockers,'Input diagnostic unresolved: '+json.dumps(blockers));return summary
        def inputs(self):
            diagnostic=self.diagnose_hr();result=fixed_inputs(self);result['Comparison_Repair_Diagnostic']=self.diagnostic_pin;result['Classification']=diagnostic['Classification'];result['Input_Values_Modified']=False;return result
        def reuse_threshold(self):
            p=self.cfg['Input_Recovery']['Predecessor']['Threshold_Check'];ev=self.obj(p,'REUSED_THRESHOLD_CHECK');U.need(ev['Check_ID']=='S6_THRESHOLD' and ev['Status']=='PASS','No reusable successful threshold check')
            U.need(U.pin(self.cfg['Input_Recovery']['Predecessor']['Code']['supplementary_s6_execution_utilities_v1.py']['Path'])['SHA256']==self.codepins['supplementary_s6_execution_utilities_v1.py']['SHA256'],'Threshold utility implementation changed')
            return {'Mode':'REUSED_VERIFIED_UNCHANGED_SYNTHETIC_THRESHOLD_CHECK','Prior_Check':p,'Prior_Observed':ev['Observed'],'Fresh_Threshold_Calculations':0,'Method_Unchanged':'Inherited Base.S6.threshold; only the input comparator is overridden'}
        def run(self):
            self.check('S6_AUTHORITY',self.authority)
            self.check('S6_ENVIRONMENT',self.environment,['S6_AUTHORITY'])
            self.check('S6_INPUTS',self.inputs,['S6_ENVIRONMENT'])
            self.check('S6_MEMBERSHIPS',self.memberships,['S6_INPUTS'])
            self.check('S6_CATALOGS_SEEDS',self.catalogs_seeds,['S6_MEMBERSHIPS'])
            self.check('S6_FROZEN_COMPATIBILITY',self.frozen_compatibility,['S6_CATALOGS_SEEDS'])
            self.check('S6_SEED_ROUTING',self.seed_routing,['S6_FROZEN_COMPATIBILITY'])
            self.check('S6_THRESHOLD',self.reuse_threshold,['S6_ENVIRONMENT'])
            self.check('S6_NESTED_ISOLATION',self.nested_isolation,['S6_SEED_ROUTING','S6_THRESHOLD'])
            self.check('S6_CHECKPOINT_RECOVERY',self.checkpoint_recovery,['S6_NESTED_ISOLATION'])
            self.check('S6_OUTPUT_SCHEMAS',self.output_schemas,['S6_NESTED_ISOLATION'])
            self.check('S6_PRESERVATION',self.preservation,['S6_CHECKPOINT_RECOVERY','S6_OUTPUT_SCHEMAS'])
            return self.finalize()
    return RecoveredS6
