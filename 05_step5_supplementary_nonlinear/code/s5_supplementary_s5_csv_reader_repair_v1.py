"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S5 narrow CSV membership-index reader repair and verified catalog reuse.
Original core/rules and all historical records are preserved byte-for-byte.
"""
from pathlib import Path
import json,hashlib
def make_repaired_class(base):
    class S5CSVReaderRepair(base.S5):
        def methods(self):
            observed=super().methods()
            self.catalog_draw_attempts=0
            def forbidden_redraw(*args,**kwargs):
                self.catalog_draw_attempts+=1
                raise ValueError('Verified predecessor catalogs must be reused; catalog redrawing is forbidden in this repair')
            self.R.draw_catalog=forbidden_redraw
            observed['Catalog_Reuse_Only_Guard']=True
            return observed
        def role(self,name,parse=None):
            if name=='REGISTERED_FIT_INDEX':
                raw,pin=super().role(name,None)
                expected=self.cfg['CSV_Index_Expected_Pin']
                base.need(pin['Path']==expected['Path'] and pin['SHA256']==expected['SHA256'],'Registered CSV index binding differs from reviewed failure')
                base.need(Path(pin['Path']).suffix.lower()=='.csv','Reviewed membership index must be the registered CSV')
                parsed=base.rows(raw)
                required={'Fit_ID','Membership_Group','Cohort','Source_Train_Order_SHA256','Source_Held_Out_Order_SHA256'}
                base.need(parsed and required<=set(parsed[0]),'Registered CSV membership index schema incomplete')
                base.need(len({r['Fit_ID'] for r in parsed})==len(parsed),'Duplicate Fit_ID in registered CSV index')
                self.save(self.dirs['out']/'S5_CSV_Index_Reader_Repair_Evidence.json',{
                    'Source':pin,'Observed_Format':'CSV','Prior_Defect':'JSON parser called on the registered CSV',
                    'Rows':len(parsed),'Required_Columns':sorted(required),'Hash_Verified_Before_Parse':True,
                    'Original_Index_Rewritten':False,'Inherited_Folds_Regenerated':False,'Scientific_Methods_Changed':False})
                return parsed,pin
            return super().role(name,parse)
        def catalogs_stage(self):
            prior=json.loads(self.read(self.cfg['Reuse_Catalog_Check'],'PREDECESSOR_CATALOG_CHECK'))
            base.need(prior['Check_ID']=='S5_CATALOGS' and prior['Status']=='PASS','Predecessor catalogs were not verified')
            base.need(prior['Code_Identities']['supplementary_s5_rules_v1.py']['SHA256']==self.code['supplementary_s5_rules_v1.py']['SHA256'],
                      'Catalog-generating rule code differs; no automatic reuse')
            hyper=next(v['Pin'] for k,v in self.registers.items() if 'Hyperparameter' in k)
            base.need(hyper['SHA256']==self.cfg['Reuse_Catalog_Hyperparameter_SHA256'],'Accepted catalog specification changed')
            base.need(self.plan_pin['SHA256']==self.cfg['Reuse_Catalog_Plan_SHA256'],'Catalog governing plan differs')
            observed=prior['Observed']
            base.need(observed['Deterministic_Regeneration']=='PASS','Prior deterministic regeneration not verified')
            base.need(set(observed['Catalogs'])=={'CB_IBM','CB_HR','LG_IBM','LG_HR'},'Required catalog roles incomplete')
            self.catalog_metadata=observed['Draw_Policy'];self.catalog_pins={};self.catalogs={}
            for family in ['CB','LG']:
                for source in ['IBM','HR']:
                    key=family+'_'+source;pin=observed['Catalogs'][key]
                    blob=self.read(pin,'REUSED_CATALOG_'+key);rr=base.rows(blob)
                    for row in rr:
                        for field in ['Base_Candidate_Ordinal','Catalog_Seed','Draw_Attempt']:row[field]=int(row[field])
                    budget=32 if family=='CB' else 40
                    base.need(len(rr)==budget and len({r['Candidate_ID'] for r in rr})==budget,'Catalog count/identity differs '+key)
                    base.need([r['Base_Candidate_Ordinal'] for r in rr]==[i for i in range(1,budget//2+1) for _ in range(2)],'Base ordinal/pair ordering differs')
                    base.need([r['Weighting'] for r in rr]==['None','Balanced']*(budget//2),'Weight pairs differ')
                    base.need(len({r['Base_Parameter_SHA256'] for r in rr})==budget//2,'Underlying base combinations differ')
                    for row in rr:
                        base.need(hashlib.sha256(row['Sampled_Parameters_JSON'].encode()).hexdigest()==row['Base_Parameter_SHA256'],'Base parameter hash differs')
                        suffix='N' if row['Weighting']=='None' else 'W'
                        base.need(row['Candidate_ID']==f"{key}_B{row['Base_Candidate_Ordinal']:03d}_{suffix}",'Candidate identifier differs')
                        base.need(row['Selected']=='NOT_RUN' and row['Execution_Status']=='NOT_RUN','Do not reuse a scientifically executed catalog as an unexecuted catalog')
                    self.R.validate_catalog(rr,self.hyper,family,source)
                    base.need(self.catalog_metadata[key]['Fixed_Native_Parameters']==self.policy['Fixed_Parameters'][family],'Fixed native controls changed')
                    self.catalogs[(family,source)]=rr
                    out=self.put(self.dirs['gov']/'catalogs'/Path(pin['Path']).name,blob)
                    base.need(out['SHA256']==pin['SHA256'],'Copied catalog hash changed')
                    self.catalog_pins[key]=out
                    print('REUSED VERIFIED CATALOG:',key,len(rr),'no random draws or scoring repeated',flush=True)
            audit_blob=self.read(self.cfg['Reuse_Catalog_Audit'],'PREDECESSOR_CATALOG_GENERATION_AUDIT')
            self.catalog_audit=base.rows(audit_blob)
            self.catalog_audit_pin=self.put(self.dirs['out']/'Supplementary_Nonlinear_S5_Candidate_Generation_Audit_v1.csv',audit_blob)
            self.save(self.dirs['out']/'S5_Catalog_Reuse_Evidence.json',{
                'Original_Verified_Check':self.cfg['Reuse_Catalog_Check'],'Original_Audit':self.cfg['Reuse_Catalog_Audit'],
                'Copied_Catalogs':self.catalog_pins,'Scientific_Catalog_Rule_Code_Unchanged':True,
                'Accepted_Hyperparameter_Register_SHA256':hyper['SHA256'],'New_Random_Draws':0,'Candidate_Scores_Calculated':0})
            return {'Catalogs':self.catalog_pins,'Counts':{k:32 if k.startswith('CB') else 40 for k in self.catalog_pins},
                'Draw_Policy':self.catalog_metadata,'Deterministic_Regeneration':'REUSED_PRIOR_VERIFIED_PASS',
                'Prior_Deterministic_Check':self.cfg['Reuse_Catalog_Check'],'New_Random_Draws':0,'Candidate_Scores':'NOT_RUN'}
    return S5CSVReaderRepair
