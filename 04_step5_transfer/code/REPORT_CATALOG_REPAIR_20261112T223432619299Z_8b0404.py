def reports_phase8_partitions(self):
 # Preserve saved aggregates; logical names map to exact approved versions.
 requested={'Step5_Primary_Transfer_Results.csv':'P8','Step5_Expanded_Transfer_Results.csv':'P8','Phase8_15_Refit_Descriptive_Summary.csv':'P8','Phase8_Source_Only_Baseline_Results.csv':'P8','Step5_Phase11_Robustness_Results.csv':'P11','Phase11_Matched_Robustness_Comparisons.csv':'P11','Step5_Strict_Expanded_Comparison.csv':'P8','Step5_Compensation_Sensitivity_Results.csv':'P9','Step5_HR_Target_Sensitivity_Results.csv':'P10','Step5_External_Calibration_Results.csv':'P8','Step5_External_Confusion_Matrices.csv':'P8','Step5_Transfer_Fairness_Results.csv':'P11','Step5_Confidence_Intervals.csv':'P11'}
 crosswalk=[];self.report_tables={}
 for logical,phase in requested.items():
  pin=self.spec['Pins']['P8_INTERVALS'] if logical=='Step5_Confidence_Intervals.csv' and phase=='P8' else self.find_catalog(phase,logical);blob=self.read(pin,'FINAL_REPORT_AGGREGATE');new=self.save('saved_results/'+phase+'_'+logical,blob,self.report);crosswalk.append({'Logical_Artifact':logical,'Actual_Path':new['Path'],'SHA256':new['SHA256'],'Mode':'REUSED_BYTE_IDENTICAL','Original_Path':pin['Path'],'Original_SHA256':pin['SHA256']});self.report_tables[logical]=rows(blob)
 # Keep each phase's conditional intervals byte-identical; do not invent a pooled CI table.
 for phase in ['P8','P9','P10']:
  pin=self.spec['Pins']['P8_INTERVALS'] if phase=='P8' else P13_P10_INTERVAL_BINDINGS['Combined'] if phase=='P10' else self.find_catalog(phase,'Step5_Confidence_Intervals.csv');new=self.save('saved_results/'+phase+'_Step5_Confidence_Intervals.csv',self.read(pin),self.report);crosswalk.append({'Logical_Artifact':'Step5_Confidence_Intervals.csv','Actual_Path':new['Path'],'SHA256':new['SHA256'],'Original_Path':pin['Path'],'Original_SHA256':pin['SHA256'],'Mode':'PHASE_SPECIFIC_INTERVAL_PARTITION_REUSED_BYTE_IDENTICAL','Phase':phase})
 for logical,key in [('Step5_Transfer_Analysis_Plan_v1.docx','FROZEN_PLAN'),('Step5_Input_Artifact_Manifest_v1.csv','INPUT_MANIFEST'),('Step5_Transfer_Feature_Register_v1.csv','FEATURE_REGISTER'),('Step5_Compensation_Transformation_Register_v1.csv','COMPENSATION_REGISTER'),('Step5_Target_Register_v1.csv','TARGET_REGISTER'),('Step5_Random_Seed_Register_v1.csv','SEED_REGISTER')]:
  pin=self.spec['Pins'][key];self.read(pin);crosswalk.append({'Logical_Artifact':logical,'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Mode':'VERIFIED_CURRENT_GOVERNING_VERSION'})
 for r in self.receipts:
  for logical,key in [('Step5_External_Predictions.csv','External_Evaluation'),('Step5_Source_Fitted_Compensation_Audit.csv','Audit')]:
   if r.get(key):pin=r[key];crosswalk.append({'Logical_Artifact':logical,'Actual_Path':str(self.physical(pin['Path'])),'SHA256':pin['SHA256'],'Mode':'REGISTERED_PER_SCOPE_ARTIFACT','Fit_ID':r.get('_Evaluation_Role',r['Scope']['Fit_Unit_ID'])})
 self.read(self.spec['Pins']['P2_REPORT']);crosswalk.append({'Logical_Artifact':'Step5_Transfer_Input_Verification.csv','Actual_Path':self.spec['Pins']['P2_REPORT']['Path'],'SHA256':self.spec['Pins']['P2_REPORT']['SHA256'],'Mode':'PHASE2_VERIFIED_INPUT_CHECK_CROSSWALK'})
 # Use the corrected published CSV, never the superseded report.
 pin=self.pub['interpretation/Step5_Domain_Shift_Transfer_Interpretation.csv'];crosswalk.append({'Logical_Artifact':'Step5_Domain_Shift_Transfer_Interpretation.csv','Actual_Path':pin['Path'],'SHA256':pin['SHA256'],'Mode':'PUBLISHED_V4_REPORTING_SUCCESSOR'});self.save('saved_results/Step5_Domain_Shift_Transfer_Interpretation.csv',self.read(pin),self.report)
 # Both required configurations are retained as separate, byte-identical saved tables.
 for configuration, pin in P13_DEGRADATION_BINDINGS.items():
  logical='Step5_Transfer_Degradation_Results.csv'
  blob=self.read(pin,'P8_'+configuration.upper()+'_DEGRADATION_REPORT')
  new=self.save('saved_results/P8_'+configuration+'_'+logical,blob,self.report)
  crosswalk.append({'Logical_Artifact':logical,'Configuration':configuration,'Actual_Path':new['Path'],'SHA256':new['SHA256'],'Mode':'REUSED_BYTE_IDENTICAL_CONFIGURATION_PARTITION','Original_Path':pin['Path'],'Original_SHA256':pin['SHA256']})
  self.report_tables[configuration+'_'+logical]=rows(blob)
 self.crosswalk=crosswalk
 self.write_governance(False)
 self.write_narrative(False)
 return {'Required_Aggregate_Roles':len(requested)+1,'Degradation_Partitions':2,'Artifact_Crosswalk':self.save('Final_Artifact_Logical_Role_Crosswalk.csv',cb(self.crosswalk)),'Completion_Report':ref(self.report/'Step5_Transfer_Completion_Report.docx'),'Completion_Claim':'Pending all final gates, manuscript, notebook and packaging'}
