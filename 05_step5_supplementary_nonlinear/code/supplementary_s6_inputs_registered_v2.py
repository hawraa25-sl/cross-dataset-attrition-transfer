from supplementary_s6_gate_v1 import U, math, rows
from supplementary_s6_input_recovery_v1 import registered_numeric_equal

def inputs(self):
        self.targetrows=rows(self.read(self.rolepins['TARGET_REGISTER'],'TARGET_REGISTER'));self.labels={};self.frames={};summary=[]
        features=rows(self.read(self.rolepins['FEATURE_REGISTER'],'FEATURE_REGISTER'))
        canonical=[r['Canonical input'] for r in sorted(features,key=lambda r:int(r['Order']))]
        U.need(canonical==self.policy['EXPANDED']['Columns'] and canonical[:4]==self.policy['STRICT']['Columns'],'Canonical feature order conflicts with frozen policy')
        U.need(not set(canonical)&{'Row_ID','Attrition','Attrition_Primary','Attrition_A','Attrition_B','Compensation_Source_Rank'},'Forbidden predictor/helper in input feature list')
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            rr=rows(self.read(self.rolepins[role],role));ids=[r['Row_ID'] for r in rr];U.need(len(ids)==len(set(ids)) and all(i and i==i.strip() for i in ids),'Invalid/duplicate Row_ID '+role)
            conf=role.split('_',1)[1];U.need(set(self.policy[conf]['Columns'])<=set(rr[0]),'Feature coverage differs '+role);self.frames[role]={r['Row_ID']:r for r in rr}
            summary.append({'Role':role,'N':len(ids),'Configuration':conf,'Features':self.policy[conf]['Columns'],'Predictor_Exclusions':'Explicit approved column list only'})
        for co in ['IBM','HR_Primary']:
            t=next(r for r in self.targetrows if r['Cohort']==co);domain='IBM' if co=='IBM' else 'HR';f=self.frames[domain+'_EXPANDED'];lab={i:int(float(r[t['Target']])) for i,r in f.items() if r[t['Target']]!=''}
            U.need(set(lab.values())=={0,1} and len(lab)==int(t['Eligible_N']) and sum(lab.values())==int(t['Positive_N']),'Target/class identity differs '+co)
            U.need(self.R.digest(sorted(lab))==t['Eligible_ID_Set_SHA256'] and self.R.digest(sorted(lab.items()))==t['Target_ID_Label_SHA256'],'ID/label hash differs '+co)
            strict=self.frames[domain+'_STRICT'];U.need(set(strict)==set(f),'Strict/Expanded ID set differs')
            for i in lab:
                for col in self.policy['STRICT']['Columns']:
                    a,b=strict[i][col],f[i][col]
                    if col in self.policy['STRICT']['Numeric_Columns']:
                        U.need(registered_numeric_equal(self,a,b,domain,col),'Eligible common ingredient differs '+domain+' '+col)
                    else:U.need(a==b,'Common categorical ingredient differs')
            for i in lab:
                for col in self.policy['EXPANDED']['Numeric_Columns']:
                    value=f[i][col]
                    if value=='':U.need(col!='Compensation_Raw_Monthly','Missing eligible compensation');continue
                    U.need(math.isfinite(float(value)),'Invalid eligible numeric '+col)
                    if col=='Compensation_Raw_Monthly':U.need(float(value)>0,'Invalid eligible monthly compensation')
                marital=f[i]['Marital_Status'];U.need(marital=='' or marital in dict(self.policy['Marital_Mappings'][domain]),'Unregistered source marital mapping')
            self.labels[co]=lab;summary.append({'Role':'TARGET_'+co,'N':len(lab),'Positive_N':sum(lab.values()),'Negative_N':len(lab)-sum(lab.values()),'Class_1':'Attrition positive'})
        self.csv('S6_Input_Identity_Summary.csv',summary)
        self.units=rows(self.read(self.spec['Register_Successors']['Supplementary_Nonlinear_Experiment_Register_v1.csv'],'EXPERIMENT_REGISTER'));self.units=[r for r in self.units if r['Activation_Rule']=='ALWAYS'];U.need(len(self.units)==128 and len({r['Unit_ID'] for r in self.units})==128,'Base unit coverage differs')
        # No source outcomes or employee IDs are copied into the compact review payload.
        return {'Inputs':summary,'Base_Units':128,'Source_Inputs_Fitted':False}
