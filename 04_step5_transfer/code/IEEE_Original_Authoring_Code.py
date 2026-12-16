"""Reporting-only IEEE manuscript update. Reads saved aggregates; no estimators or metric calculations."""
from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
from collections import Counter
import json,hashlib,zipfile,io,csv,base64,uuid,re,xml.etree.ElementTree as E

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS={'w':W};Q=lambda s:'{'+W+'}'+s
def need(v,why):
 if not v:raise ValueError(why)
def hb(b):return hashlib.sha256(b).hexdigest()
def jb(o):return (json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rs):
 fields=list(dict.fromkeys(k for r in rs for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rs);return s.getvalue().encode('utf-8-sig')
def text(p):return ''.join(t.text or '' for t in p.findall('.//w:t',NS))
def prose(s):
 s=re.sub(r'\b(Step|Phase|Section|Sections)(?=\d)',r'\1 ',str(s));s=re.sub(r'\b(seed|exactly|least|With|than|and|The|the|of|age|conditional)(?=\d)',r'\1 ',s);return s.replace('November2026','November 2026').replace('MATCHED15','MATCHED 15')

class IEEEUpdate:
 def __init__(self,owner,config,code):
  self.o=owner;self.cfg=config;self.code=code;self.claims=[];self.supporting=[];self.edits=[];self.tables=[];self.originals={};self.frames={};self.pins={};self.outputs={}
  required=['P13_AUTHORITY','P13_ENVIRONMENT','P13_RPT_P01','P13_RPT_P03','P13_EXPERIMENT_COVERAGE','P13_METRIC_READBACK','P13_UNCERTAINTY_FAIRNESS','P13_LINEAGE_PRESERVATION','P13_REPORTS_REGISTERS']
  self.offline=config.get('Authoring_Mode')=='VERIFIED_ARCHIVE_DRAFT';self.pending_checks=[k for k in required if owner.checks.get(k,{}).get('Status')!='PASS'];need(self.offline or not self.pending_checks,'Required passed Phase13 evidence missing: '+str(self.pending_checks))
  self.checkpins={}
  for k in required:
   if k in self.pending_checks:continue
   pin=owner.checks[k]['Evidence'];record=json.loads(owner.read(pin,'MANUSCRIPT_PREREQUISITE'));need(record['Check_ID']==k and record['Status']=='PASS' and record['Observed']==owner.checks[k]['Observed'],'Prerequisite check-record conflict '+k);self.checkpins[k]=pin
  self.plan=owner.spec['Pins']['FROZEN_PLAN'];owner.read(self.plan,'MANUSCRIPT_FROZEN_V5');need(self.plan['SHA256']=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7','Not the selected frozen v5')
  self.base=base64.b64decode(config['Base_Base64']);need(hb(self.base)==config['Base_Manuscript']['SHA256'],'Base manuscript hash differs')
  self.tag='IEEE_STEP5_UPDATE_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6];self.root=owner.report/self.tag;self.root.mkdir(parents=True,exist_ok=False)
  self.base_pin=self.save('source/IEEE_Conference_Paper_Updated_20261105.docx',self.base);self.save('code/ieee_update.py',code)
  self.config_pin=self.save('code/IEEE_Update_Configuration.json',jb(config))
  self.archive=zipfile.ZipFile(io.BytesIO(self.base));self.xml=self.archive.read('word/document.xml')
  self.namespace_bindings={}
  for _,pair in E.iterparse(io.BytesIO(self.xml),events=['start-ns']):
   prefix,uri=pair;self.namespace_bindings[prefix]=uri
   if prefix and prefix!='xml' and not prefix.startswith('ns'):E.register_namespace(prefix,uri)
  self.document=E.fromstring(self.xml);self.body=self.document.find('w:body',NS);self.paragraphs=self.document.findall('.//w:p',NS);self.original_text=[text(p) for p in self.paragraphs]
  need(self.original_text[0]=='A Trustworthy Cross-Domain AI Framework for Employee Attrition Prediction' and self.original_text[226]=='15. Conclusion' and self.original_text[228]=='References','Unexpected source manuscript structure; no guessing by paragraph location')
  self.references=[text(p) for p in self.paragraphs[228:]];self.normal_pr=deepcopy(self.paragraphs[227].find('w:pPr',NS));self.heading_pr=deepcopy(self.paragraphs[226].find('w:pPr',NS));self.new=[]
 def save(self,name,b):
  pin=self.o.save(name,b,self.root);need(pin['SHA256']==hb(b) and hb(Path(pin['Path']).read_bytes())==hb(b),'Saved manuscript artifact failed byte/hash readback: '+name);self.outputs[pin['Path']]=pin['SHA256'];return pin
 def load(self,key,pin):
  blob=self.o.read(pin,'IEEE_SAVED_'+key.upper());need(hb(blob)==pin['SHA256'],'Saved source hash differs '+key);self.originals[pin['Path']]=pin['SHA256'];self.pins[key]=pin;self.frames[key]=rows(blob);return self.frames[key]
 def one(self,key,criteria):
  found=[r for r in self.frames[key] if all(r.get(k)==str(v) for k,v in criteria.items())];need(len(found)==1,'Missing/ambiguous saved row '+key+' '+str(criteria));return found[0]
 def value(self,key,criteria,column,fmt='.4f',location='',support=False,claim_text=None):
  row=self.one(key,criteria);value=row[column]
  if value in ['', 'N/A','None','nan']:
   return 'N/A'
  rendered=format(float(value),fmt)
  if rendered.startswith('-') and float(rendered)==0 and float(value)!=0:fmt='.2e';rendered=format(float(value),fmt)
  record={'Text':claim_text or rendered,'Source':self.pins[key],'Row_Key':{k:str(v) for k,v in criteria.items()},'Column':column,'Format':fmt,'Rendered_Value':rendered,'Exact_Saved_Value':value,'Document_Location':location}
  (self.supporting if support else self.claims).append(record);return rendered
 def p(self,s,heading=False):
  s=prose(s)
  p=E.Element(Q('p'));pr=deepcopy(self.heading_pr if heading else self.normal_pr)
  if pr is None:pr=E.Element(Q('pPr'))
  for tag in ['pageBreakBefore','sectPr']:
   for child in list(pr.findall('w:'+tag,NS)):pr.remove(child)
  spacing=pr.find('w:spacing',NS)
  if spacing is None:spacing=E.SubElement(pr,Q('spacing'))
  spacing.set(Q('after'),'100' if heading else '80')
  if heading and pr.find('w:keepNext',NS) is None:E.SubElement(pr,Q('keepNext'))
  p.append(pr);r=E.SubElement(p,Q('r'));rp=E.SubElement(r,Q('rPr'));E.SubElement(rp,Q('color'),{Q('val'):'000000'})
  if not heading:E.SubElement(rp,Q('sz'),{Q('val'):'21'})
  if heading:E.SubElement(rp,Q('b'))
  E.SubElement(r,Q('t'),{'{http://www.w3.org/XML/1998/namespace}space':'preserve'}).text=s;return p
 def add(self,s,heading=False):self.new.append(self.p(s,heading))
 def table(self,identifier,caption,headers,data,widths):
  self.add(caption);E.SubElement(self.new[-1].find('w:pPr',NS),Q('keepNext'));t=E.Element(Q('tbl'));pr=E.SubElement(t,Q('tblPr'));E.SubElement(pr,Q('tblW'),{Q('w'):str(sum(widths)),Q('type'):'dxa'});E.SubElement(pr,Q('tblLayout'),{Q('type'):'fixed'});E.SubElement(pr,Q('tblCaption'),{Q('val'):identifier});b=E.SubElement(pr,Q('tblBorders'))
  for edge in ['top','left','bottom','right','insideH','insideV']:E.SubElement(b,Q(edge),{Q('val'):'single',Q('sz'):'4',Q('color'):'D9D9D9'})
  margins=E.SubElement(pr,Q('tblCellMar'))
  for edge in ['top','bottom','left','right']:E.SubElement(margins,Q(edge),{Q('w'):'65',Q('type'):'dxa'})
  grid=E.SubElement(t,Q('tblGrid'))
  for width in widths:E.SubElement(grid,Q('gridCol'),{Q('w'):str(width)})
  for ri,row in enumerate([headers]+data):
   need(len(row)==len(widths),'Table dimensions differ '+identifier);tr=E.SubElement(t,Q('tr'));trpr=E.SubElement(tr,Q('trPr'));E.SubElement(trpr,Q('cantSplit'))
   if ri==0:E.SubElement(trpr,Q('tblHeader'))
   for ci,(v,width) in enumerate(zip(row,widths)):
    cell=E.SubElement(tr,Q('tc'));cp=E.SubElement(cell,Q('tcPr'));E.SubElement(cp,Q('tcW'),{Q('w'):str(width),Q('type'):'dxa'});E.SubElement(cp,Q('vAlign'),{Q('val'):'center'})
    if ri==0:E.SubElement(cp,Q('shd'),{Q('fill'):'E7E6E6'})
    p=self.p(str(v));r=p.find('w:r',NS);rp=r.find('w:rPr',NS);rp.find('w:sz',NS).set(Q('val'),'18')
    if ri==0:E.SubElement(rp,Q('b'))
    pp=p.find('w:pPr',NS)
    for old in list(pp.findall('w:keepNext',NS)):pp.remove(old)
    E.SubElement(pp,Q('jc'),{Q('val'):'center' if ci>0 else 'left'})
    if len(data)<=4 and ri<len(data):E.SubElement(pp,Q('keepNext'))
    cell.append(p)
  self.new.append(t);self.new.append(self.p(''));self.tables.append({'ID':identifier,'Rows':[[prose(str(v)) for v in row] for row in [headers]+data]})
 def edit(self,index,new):
  new=prose(new)
  p=self.paragraphs[index];need(not p.findall('.//w:drawing',NS) and not p.findall('.//w:fldChar',NS),'Complex paragraph cannot be rewritten safely: '+str(index));old=text(p)
  for child in list(p):
   if child.tag!=Q('pPr'):p.remove(child)
  run=E.SubElement(p,Q('r'));E.SubElement(run,Q('t'),{'{http://www.w3.org/XML/1998/namespace}space':'preserve'}).text=new
  self.edits.append({'Original_Paragraph_Index':index,'Before':old,'After':new})
 def role_label(self,role):
  record=self.o.byrole[role];proc=record['Procedure_ID'];under=self.o.byrole[proc];co=under['Cohort'];direction='IBM -> HR' if co=='IBM' else 'HR -> IBM';cfg=under['Feature_Configuration'];rep=under['Representation'];return proc,direction,cfg,rep
 def build(self):
  for key,pin in self.cfg['Sources'].items():self.load(key,pin)
  for key,name in [('categories','Phase12_Saved_Encoder_Unknown_Category_Audit.csv'),('ranges','Phase12_Compensation_Range_Saturation.csv')]:self.load(key,self.o.pub['interpretation/'+name])
  self.o.control('D0_MODEL_CONFIG');self.o.control('FEATURE_REGISTER');decision=json.loads(self.o.control('REPORTING_DECISION'));need(decision['Selected_Reporting']=='COUNTS_ONLY' and decision['Decision_Date']=='2026-11-12' and decision['Attributed_To']=='Hawraa Slaiman','Current reporting-scope decision differs')
  need({r['Overall_C5_Status'] for r in self.frames['activation']}=={'TRIGGERED'},'Activated extension evidence differs');unavailable=[r for r in self.frames['intervals_p11'] if r['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS'];need(len(unavailable)==74,'The74 unavailable interval flags differ')
  c={proc:{'Procedure_ID':proc,'Fit_Scope':'FULL_SOURCE','Evaluation_Scope':'EXTERNAL','Stream':'CALIBRATED_PRINCIPAL'} for proc in ['P01','P02','P03','P04']};key=lambda proc:'strict' if proc in ['P01','P03'] else 'expanded'
  self.add('15. Cross-Dataset Transfer Protocol',True)
  self.add('Step 5 evaluates bidirectional transfer between synthetic/fictitious IBM and HR benchmarks using shared Strict and Expanded logistic-regression procedures. These are distinct from the dataset-specific Core and Extended models in the internal study. Strict contains age, sex/gender, marital status and compensation; Expanded additionally contains department, role/position, satisfaction and performance. The corrected IBM performance mapping is reused without rebuilding or altering Step 4 inputs. Row IDs, targets and unused compensation helpers are excluded from X; protected records remain separate for auditing.')
  self.add('The principal compensation representation is source-fitted rank, (midrank - 1)/(n - 1), fitted inside each applicable source-training partition with stored knots, linear interpolation and unchanged boundary application. The raw-monthly sensitivity retains the registered monthly units. The separate transductive sensitivity uses (midrank - 0.5)/N with separate complete-domain references of 1,470 IBM and 311 HR unlabeled rows, including unlabeled validation covariates under the prespecified exception. It does not pool domains or refit imputation, scaling or encoding externally. Reference-population sizes are distinct from target-eligible evaluation counts, and normalization does not establish currency or purchasing-power equivalence.')
  self.add('Source-only exhaustive AP search uses the frozen IBM and HR C grids, L2 logistic regression, lbfgs, max_iter=5000 and class_weight=None. Training-only imputation, standardization and unknown-category handling remain registered. Sigmoid calibration uses the selected candidate and source-only memberships. Training-side calibrated OOF predictions determine the MCC threshold using the frozen tie rule; this threshold and source preprocessing are applied unchanged externally. Compensation sensitivities reuse the selected C of their matched source-rank parent. Threshold-optimization scores are not unbiased validation results.')
  self.add('The activated design contains four principal full-source procedures, 60 principal outer-source-refit scopes, the registered compensation/target, fairness and targeted robustness roles, and two independent technical repeats. Full-source headlines are separated from the descriptive variation across 15 overlapping source refits per principal procedure. Conditional employee bootstrap intervals use seed542, 2,000 planned draws and at least1,900 valid draws, without redrawing invalid samples. Paired comparisons share employee multiplicities. Transfer degradation averages exactly15 matched external-minus-source-heldout differences; overlapping refits are not independent samples.')
  self.add('16. External Benchmark Transfer Results',True)
  data=[]
  for proc in ['P01','P02','P03','P04']:
   k=key(proc);r=self.one(k,c[proc]);loc='Table VIII '+proc
   ci={'Procedure_ID':proc,'Fit_Scope':'FULL_SOURCE','Evaluation_Scope':'EXTERNAL','Stream':'CALIBRATED_PRINCIPAL','Metric':'AP','Kind':'MEAN'};cir=self.one('intervals_primary',ci);need(cir['Interval_Status']=='REPORTED','Headline AP interval unavailable; preserve and report its flag rather than assume an interval')
   ap=self.value(k,c[proc],'AP',location=loc);lower=self.value('intervals_primary',ci,'Lower_95',location=loc);upper=self.value('intervals_primary',ci,'Upper_95',location=loc)
   data.append([proc+' '+r['Direction'],r['Configuration'],self.value(k,c[proc],'N','.0f',loc)+' ('+self.value(k,c[proc],'Positive_N','.0f',loc)+')',self.value(k,c[proc],'Prevalence',location=loc),ap+' ['+lower+', '+upper+']',self.value(k,c[proc],'Brier',location=loc),self.value(k,c[proc],'MCC',location=loc),self.value(k,c[proc],'Selected_Source_Threshold','.12f',loc)])
  self.table('Step5_Table_VIII','TABLE VIII  FULL-SOURCE CALIBRATED EXTERNAL PERFORMANCE',['Procedure and direction','Features','N (events)','Prevalence','AP [conditional95% CI]','Brier','MCC','Source cutoff'],data,[1600,950,950,1050,2050,750,750,1450])
  self.add('AP is non-interpolated Average Precision; prevalence is its no-skill reference. Brier loss is smaller for better probability accuracy; MCC summarizes thresholded classification. Cutoffs are displayed rounded, but saved full-precision cutoffs determine classes. The AP intervals condition on saved fits and exclude source-retraining uncertainty. These external scores should not be subtracted from the earlier Step 4 internal model summaries; the matched Step 5 degradation estimand uses the same fitted procedure on its held-out source and external samples.')
  p01=self.one('strict',c['P01']);need(p01['Zero_Positive_Predictions'].lower()=='true' and float(p01['TP'])==float(p01['FP'])==0,'P01 all-negative description is unsupported')
  n=self.value('strict',c['P01'],'N','.0f','P01 all-negative explanation');self.add('At the source-selected P01 threshold, all '+n+' eligible HR Primary employees were classified negative. This is a threshold-transfer outcome, not a missing-prediction error. The zero-positive-prediction flag, frozen zero-division conventions and all explicitly undefined metrics/reasons remain in the saved reports. No external threshold lowering or external recalibration follows from these observations.')
  rawdata=[]
  for proc in ['P01','P02','P03','P04']:
   k=key(proc);raw={**c[proc],'Stream':'RAW_PROBABILITY_COMPARATOR'};rawdata.append([proc,self.value(k,raw,'AP'),self.value(k,c[proc],'AP'),self.value(k,raw,'Brier'),self.value(k,c[proc],'Brier')])
  self.table('Step5_Table_IX','TABLE IX  SAVED RAW AND CALIBRATED PROBABILITY RESULTS',['Procedure','Raw AP','Calibrated AP','Raw Brier','Calibrated Brier'],rawdata,[1600,1800,1800,1800,1800])
  degradation=[]
  for proc in ['P01','P02','P03','P04']:
   k='degradation_strict' if proc in ['P01','P03'] else 'degradation_expanded';base={'Procedure_ID':proc,'Stream':'CALIBRATED_PRINCIPAL','Kind':'DEGRADATION'};cells=[]
   for metric in ['AP','Brier']:
    criteria={**base,'Metric':metric};rr=self.one(k,criteria);need(rr['Fixed_Refits']=='15','Degradation is not the registered15-refit estimand');point=self.value(k,criteria,'Point_Estimate');interval=('['+self.value(k,criteria,'Lower_95')+', '+self.value(k,criteria,'Upper_95')+']') if rr['Interval_Status']=='REPORTED' else 'N/A ('+rr['Interval_Status']+')';cells.append(point+' '+interval)
   criteria={'Procedure_ID':proc,'Evaluation_Scope':'EXTERNAL','Stream':'CALIBRATED_PRINCIPAL','Metric':'AP'};summary=self.one('refit',criteria);need(summary['Required_Refits']=='15' and summary['Defined_Refits']=='15','External AP refit-summary coverage differs');spread=self.value('refit',criteria,'Mean')+' ('+self.value('refit',criteria,'SD')+')';degradation.append([proc,spread]+cells)
  self.table('Step5_Table_X','TABLE X  MATCHED15-REFIT EXTERNAL-MINUS-SOURCE DEGRADATION',['Procedure','15-refit external AP mean (SD)','AP difference [conditional95% CI]','Brier difference [conditional95% CI]'],degradation,[900,2100,3200,3200])
  self.add('These are means of within-refit differences, not differences between pooled source metrics and averaged external metrics. Metric direction matters: a negative AP difference and a positive Brier difference indicate worse external performance on their respective scales. Different prevalence, target definitions and cohort composition prevent interpreting AP changes as pure model deterioration.')
  self.add('17. Compensation Target and Targeted Robustness Analyses',True)
  comp=[]
  for pid in ['C'+str(i).zfill(2) for i in range(1,9)]:
   q={'Procedure_ID':pid,'Stream':'CALIBRATED_PRINCIPAL'};r=self.one('compensation',{**q,'Metric':'AP'});parent=r['Parent_Procedure_ID'];need(self.o.byrole[pid]['Fixed_C_Parent']==parent,'Compensation parent conflict');comp.append([pid+' vs '+parent,r['Direction']+' '+r['Configuration'],r['Representation'],self.value('compensation',{**q,'Metric':'AP'},'Difference'),self.value('compensation',{**q,'Metric':'Brier'},'Difference')])
  self.table('Step5_Table_XI','TABLE XI  MATCHED COMPENSATION SENSITIVITY POINT DIFFERENCES',['Alternative vs parent','Direction and features','Representation','AP difference','Brier difference'],comp,[1500,2400,1600,1500,1500])
  self.add('Differences are alternative minus matched source-rank parent using saved full-source fits; they do not select a new compensation method from external performance. The prespecified practical C5 screening rule was activated, so the predefined A/B compensation extension was completed. Its AP, Brier and supported sex/gender TPR-disparity thresholds are activation screens, not significance tests, equivalence margins or fairness pass/fail standards.')
  parents=[]
  for alt,parent,target_name in [('TALT01','T01','HR_A'),('TALT02','T02','HR_A'),('TALT03','T03','HR_B'),('TALT04','T04','HR_B'),('E05','E01','HR_A'),('E07','E02','HR_A'),('E09','E03','HR_B'),('E11','E04','HR_B')]:
   alt={'TALT01':'I01','TALT02':'I03','TALT03':'I05','TALT04':'I07'}.get(alt,alt);proc,direction,cfg,representation=self.role_label(parent);need(representation=='source_rank','A/B parent is not source-rank');q={'Evaluation_Role_ID':alt,'Parent_Evaluation_Role_ID':parent,'HR_Target':target_name,'Stream':'CALIBRATED_PRINCIPAL'};parents.append([parent+' ('+proc+')',direction+'; '+target_name,cfg,self.value('targets',{**q,'Metric':'AP'},'Reference'),self.value('targets',{**q,'Metric':'Brier'},'Reference')])
  self.table('Step5_Table_XII','TABLE XII  A/B SOURCE-RANK PARENT PERFORMANCE',['Evaluation role (procedure)','Direction and HR target','Features','AP','Brier'],parents,[2200,2600,1400,1400,1400])
  target=[];target_rows=[r for r in self.frames['targets'] if r['Stream']=='CALIBRATED_PRINCIPAL' and r['Metric']=='AP'];need(len(target_rows)==16,'Expected16 within-target A/B compensation contrasts')
  for r in target_rows:
   alt,parent=r['Evaluation_Role_ID'],r['Parent_Evaluation_Role_ID'];aproc,direction,cfg,rep=self.role_label(alt);pproc,pdir,pcfg,prep=self.role_label(parent);need(direction==pdir==r['Direction'] and cfg==pcfg==r['Configuration'] and rep==r['Representation'] and prep=='source_rank','Target comparison role/context conflict');q={'Evaluation_Role_ID':alt,'Parent_Evaluation_Role_ID':parent,'HR_Target':r['HR_Target'],'Stream':'CALIBRATED_PRINCIPAL'};target.append([alt+' ('+aproc+') vs '+parent+' ('+pproc+')',direction+'; '+r['HR_Target'],cfg+'; '+rep,self.value('targets',{**q,'Metric':'AP'},'Difference'),self.value('targets',{**q,'Metric':'Brier'},'Difference')])
  self.table('Step5_Table_XIII','TABLE XIII  A/B COMPENSATION CONTRASTS WITH EXPLICIT EVALUATION ROLES',['Alternative (procedure) vs parent (procedure)','Direction and HR target','Features and representation','AP difference','Brier difference'],target,[2700,1900,1700,1100,1100])
  self.add('E identifiers denote evaluation roles that reuse registered IBM procedures; their underlying procedure IDs are retained in parentheses. I/T roles identify HR-source procedures. Each contrast is within the same HR target, configuration and external employee cohort. No cross-target inferential pairing or unregistered analysis is introduced.')
  robust=[]
  for pid in ['F01','F02']+['A'+str(i).zfill(2) for i in range(1,5)]+['B'+str(i).zfill(2) for i in range(1,5)]+['Z'+str(i).zfill(2) for i in range(1,5)]:
   q={'Procedure_ID':pid,'Stream':'CALIBRATED_PRINCIPAL'};r=self.one('robustness',{**q,'Metric':'AP'});_,direction,cfg,_=self.role_label(pid);analysis={'F':'Strict blind','A':'Expanded block ablation','B':'Fixed C=1 reference','Z':'Alternative source seed'}[pid[0]];robust.append([pid+' vs '+r['Parent_Procedure_ID'],direction+'; '+cfg,analysis,self.value('robustness',{**q,'Metric':'AP'},'Difference'),self.value('robustness',{**q,'Metric':'Brier'},'Difference')])
  self.table('Step5_Table_XIV','TABLE XIV  REGISTERED ROBUSTNESS POINT DIFFERENCES',['Procedure vs parent','Direction and features','Registered analysis','AP difference','Brier difference'],robust,[1500,2100,2100,1400,1400])
  self.add('Only two Strict blind procedures jointly remove age and sex/gender. Expanded block ablations remove department/role together or satisfaction/performance together in each direction. Four fixed-C references and four full-source alternative-seed procedures retain their registered scope; no rerun of the60 nested scopes or result-driven family expansion was performed for this manuscript. These are descriptive point differences; the saved confidence-interval records retain their original validity flags.')
  fairness=[]
  for pid in ['P01','P02','P03','P04']:
   q={'Procedure_ID':pid,'Attribute':'Sex_Gender_Category','Group':'F','Reference_Group':'M'};r=self.one('fairness',q);fairness.append([pid,self.value('fairness',q,'Selection_Rate_Difference'),self.value('fairness',q,'TPR_Difference'),self.value('fairness',q,'FPR_Difference'),r['Selection_Rate_Ratio'] if r['Selection_Rate_Ratio']=='N/A' else self.value('fairness',q,'Selection_Rate_Ratio')])
  self.table('Step5_Table_XV','TABLE XV  SAVED FEMALE-MINUS-MALE EXPLORATORY AUDIT',['Procedure','Selection-rate difference','TPR difference','FPR difference','Selection-rate ratio'],fairness,[1400,2100,1900,1900,1600])
  self.add('M and age30-39 remain the registered reference groups. Sex/gender and supported age analyses are preserved; estimates are exploratory even when at least20 positive and20 negative employees are available. With10-19 in either class a strong instability warning applies; fewer than10 in either class permits counts only. Counts refer to unique external employees, not stacked refit predictions. A zero reference selection rate leaves a ratio undefined. Removing direct protected predictors does not eliminate proxies or establish fairness.')
  self.add('Under Hawraa Slaiman\'s current reporting-scope decision of12 November2026, HR race, Hispanic/Latino identity and citizenship are counts only because subgroup support is limited and references were not prespecified before result inspection. This is a dated researcher decision, not an original frozen-plan choice or supervisor approval. The74 unavailable Phase11 confidence intervals retain their exact flags and reasons; no interval was repaired or recalculated for this update. Their unavailability does not establish a null effect.')
  self.add('18. Domain Shift Reproducibility and Limitations',True)
  domain=[]
  for proc,feature in [('P02','Department_Common'),('P02','Job_Role_Position_Common'),('P04','Job_Role_Position_Common')]:
   q={'Fit_Unit_ID':proc,'Fit_Scope':'FULL_SOURCE','Representation':'source_rank','Component':'FINAL_CALIBRATED','Applied_Externally':'True','Feature':feature};r=self.one('categories',q);domain.append([proc,r['Direction'],feature,self.value('categories',q,'Unknown_N','.0f',support=True)+' / '+self.value('categories',q,'External_Eligible_N','.0f',support=True),'Unseen category'])
  for proc,column,label in [('P03','External_Below_Source_Min_N','Below source compensation minimum'),('P01','External_Above_Source_Max_N','Above source compensation maximum')]:
   q={'Fit_Unit_ID':proc,'Fit_Scope':'FULL_SOURCE','Representation':'source_rank','Component':'FINAL_CALIBRATED','Externally_Applied_State':'True'};r=self.one('ranges',q);domain.append([proc,r['Direction'],'Compensation',self.value('ranges',q,column,'.0f',support=True)+' / '+self.value('ranges',q,'External_Eligible_N','.0f',support=True),label])
  self.table('Step5_Table_XVI','TABLE XVI  VERIFIED CURRENT-DOMAIN COVERAGE AND RANGE COUNTS',['Procedure','Direction','Construct','Affected / eligible','Saved observation'],domain,[1000,1500,2300,1500,2600])
  self.add('The category and compensation-range asymmetries document differences between domains. They do not prove those differences caused weak transfer. The performance and satisfaction mappings remain imperfect, and the corrected IBM performance mapping does not remove all measurement uncertainty. The benchmarks are synthetic/fictitious datasets with differing target definitions and no demonstrated universal prediction-time availability; neither internal validation nor benchmark transfer establishes prospective organizational validity or causal predictor effects.')
  repeat_text=[]
  for repeat in ['RPT_P01','RPT_P03']:
   if self.offline and 'P13_'+repeat in self.pending_checks:continue
   result=self.o.checks['P13_'+repeat]['Observed'];need(result['Status']=='PASS','Repeat comparison not PASS');repeat_text.append(repeat+' PASS (recorded maximum absolute difference '+format(float(result['Maximum_Absolute_Difference']),'.3g')+')')
  self.add('Independent full-source Strict repeats rebuilt preprocessing, compensation ranks, candidate search, calibration, threshold OOF prediction and final prediction in separate Python processes: '+'; '.join(repeat_text)+'. They were performed after earlier results were inspected. Frozen comparison tolerances are atol=1e-10 and rtol=1e-8 for assigned numerical quantities, with exact required IDs, validity/order, selected C, threshold and classes. Technical reproducibility does not establish predictive utility. Final Step5 release remains controlled by the Phase13 verification receipt; this manuscript is a versioned draft. Step6 explainability and explanation-stability experiments remain future work.')
  # Update stale future-transfer statements while preserving the original internal results and bibliography.
  if self.offline:
   for paragraph in self.new:
    if paragraph.tag==Q('p') and text(paragraph).startswith('Independent full-source Strict repeats rebuilt'):
     for element in paragraph.findall('.//w:t',NS):element.text='Independent technical-repeat outcomes are not certified in this draft until the original Phase 13 records are linked. RPT_P01 and RPT_P03 require full source-only pipeline repeats, atol=1e-10 and rtol=1e-8, and exact required thresholds/classes. Metric reconstruction alone is not an independent repeat. The Phase 13 receipt controls final release; Step 6 explanation experiments remain future work.'
  abs_text=('This study evaluates a governed employee-attrition framework across the synthetic/fictitious IBM HR and HRDataset_v14 benchmarks. Construct-aware target harmonization and internal model development are followed by bidirectional source-only transfer using shared Strict and Expanded logistic-regression configurations. Source-fitted preprocessing, AP-based source tuning, sigmoid calibration and source-selected MCC thresholds are applied unchanged externally. Full-source Strict AP is '+self.value('strict',c['P01'],'AP')+' for IBM-to-HR (HR prevalence '+self.value('strict',c['P01'],'Prevalence')+') and '+self.value('strict',c['P03'],'AP')+' for HR-to-IBM (IBM prevalence '+self.value('strict',c['P03'],'Prevalence')+'). At its source-selected threshold, the IBM-to-HR Strict procedure classifies all '+n+' eligible HR Primary employees negative. Expanded, compensation, target-definition, fairness and targeted robustness analyses reveal sensitivity to the transfer setting; their registered comparisons remain separate from model selection. Conditional bootstrap intervals exclude source-retraining uncertainty, and overlapping source refits provide descriptive variation. Domain category and compensation-range differences do not establish causes of weak transfer. Two independent full-pipeline Strict repeats pass the frozen comparison rules after earlier result inspection. Supplementary HR race, Hispanic/Latino identity and citizenship reporting is counts only, and74 unavailable fairness intervals retain their original reasons. These retrospective benchmark results do not establish deployment readiness, causal effects or fairness certification. Explainability and cross-domain explanation stability remain future work.')
  if self.offline:abs_text=abs_text.replace('Two independent full-pipeline Strict repeats pass the frozen comparison rules after earlier result inspection.','Independent full-pipeline repeats and their result-inspection history require final evidence verification.')
  self.edit(1,'Label Harmonization Internal Validation Benchmark Transfer Robustness and Exploratory Fairness');self.edit(4,abs_text)
  self.edit(11,'The framework integrates target harmonization, within-domain validation, source-only benchmark transfer, fairness auditing and targeted robustness. This revision reports completed internal modeling and the verified saved Step5 transfer procedures separately. Explainable AI and cross-domain explanation stability remain future work; neither external performance nor explanations are inferred from internal validation.')
  stale_target=[i for i,t in enumerate(self.original_text) if 'Cross-dataset evaluation under alternate targets has not yet been completed.' in t]
  need(len(stale_target)==1,'Expected one original future target-sensitivity statement')
  self.edit(stale_target[0],self.original_text[stale_target[0]].replace('Cross-dataset evaluation under alternate targets has not yet been completed.','The separate Step 5 cross-dataset target-sensitivity results are reported in Section 17.'))
  self.edit(46,'Source-only transfer procedures executed; final release subject to Phase13 verification')
  self.edit(113,self.original_text[113].replace('transfer experiments remain unperformed.','the saved transfer experiments are reported separately in Sections15-18.'))
  self.edit(115,'The transfer assessment reuses verified historical shift evidence and adds saved-encoder category coverage, source-compensation range/saturation, measurement-comparability and target-definition audits. Current descriptive counts are reported in Section18. These observations do not establish that domain differences caused weak predictive transfer.')
  self.edit(116,self.original_text[116].replace('No Step 5 compensation-rank or transfer transformation was introduced.','Step4 internal models retained their natural within-domain compensation variables; the separate Step5 protocol is described in Section15.').replace('For future inductive transfer,','For principal Step5 inductive transfer,'))
  self.edit(223,'Input and preprocessing lineage preserved; transfer results in Sections15-18; final status in Phase13 receipt')
  self.edit(224,self.original_text[224].replace('this manuscript update did not independently access or rehash the live Drive package.','the earlier Step4 manuscript update relied on supplied package evidence; the current Step5 revision reads hash-verified saved Drive results.').replace('No prospective validity, deployment readiness or completed external transfer is inferred.','Step4 internal validation alone does not establish prospective validity or deployment readiness; the separate Step5 benchmark-transfer results are reported below.'))
  self.edit(225,self.original_text[225].replace('these results concern retrospective internal classification, not validated forecasting or organizational deployment.','Step4 results concern retrospective internal classification and Step5 evaluates benchmark transfer; neither establishes validated forecasting or organizational deployment.'))
  self.edit(226,'19. Conclusion')
  self.edit(227,'The study combines governed internal validation with source-only benchmark transfer, keeping Step4 internal results distinct from Step5 Strict and Expanded LR procedures. External AP and source-threshold classification patterns show that strong internal findings do not guarantee useful transfer. Compensation, target, blind, ablation, fixed-C and seed analyses retain their registered uncertainty limitations. Two independent Strict technical repeats support reproducibility of the implemented procedures after earlier result inspection, without establishing deployment readiness or fairness. Counts-only supplementary reporting and74 unavailable intervals remain explicit. The Phase13 receipt controls final completion; Step6 explanation experiments remain future work.')
  if self.offline:
   replacement=text(self.paragraphs[227]).replace('Two independent Strict technical repeats support reproducibility of the implemented procedures after earlier result inspection, without establishing deployment readiness or fairness.','Independent full-pipeline reproducibility and its result-inspection history remain subject to linkage of the original Phase 13 check evidence.');self.edit(227,replacement)
   replacement=text(self.paragraphs[224]).replace('the current Step5 revision reads hash-verified saved Drive results.','the current Step 5 draft uses hash-verified saved review-package results; current Drive identities are checked at upload.').replace('the current Step 5 revision reads hash-verified saved Drive results.','the current Step 5 draft uses hash-verified saved review-package results; current Drive identities are checked at upload.');self.edit(224,replacement)
  reference_pr=self.paragraphs[228].find('w:pPr',NS)
  if reference_pr is None:reference_pr=E.SubElement(self.paragraphs[228],Q('pPr'))
  if reference_pr.find('w:pageBreakBefore',NS) is None:E.SubElement(reference_pr,Q('pageBreakBefore'))
  if self.offline:
   merged={}
   for entry in self.edits:merged[entry['Original_Paragraph_Index']]={'Original_Paragraph_Index':entry['Original_Paragraph_Index'],'Before':self.original_text[entry['Original_Paragraph_Index']],'After':entry['After']}
   self.edits=list(merged.values())
  insertion=list(self.body).index(self.paragraphs[226])
  for element in self.new:self.body.insert(insertion,element);insertion+=1
  changed={r['Original_Paragraph_Index'] for r in self.edits}
  need(all(text(p)==old for i,(p,old) in enumerate(zip(self.paragraphs,self.original_text)) if i not in changed),'An untouched original paragraph changed')
  need([text(p) for p in self.paragraphs[228:]]==self.references,'Original bibliography changed')
  # Preserve namespace bindings, including prefixes named by mc:Ignorable.
  serialized=E.tostring(self.document,encoding='utf-8',xml_declaration=True)
  for prefix,uri in self.namespace_bindings.items():
   declaration=(('xmlns:'+prefix) if prefix else 'xmlns')+'='
   if declaration.encode() not in serialized:self.document.set(('xmlns:'+prefix) if prefix else 'xmlns',uri)
  serialized=E.tostring(self.document,encoding='utf-8',xml_declaration=True)
  core=E.fromstring(self.archive.read('docProps/core.xml'));cpns='http://schemas.openxmlformats.org/package/2006/metadata/core-properties';terms='http://purl.org/dc/terms/'
  modified=core.find('{'+terms+'}modified')
  if modified is None:modified=E.SubElement(core,'{'+terms+'}modified')
  modified.text=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ');modified.set('{http://www.w3.org/2001/XMLSchema-instance}type','dcterms:W3CDTF');last=core.find('{'+cpns+'}lastModifiedBy')
  if last is None:last=E.SubElement(core,'{'+cpns+'}lastModifiedBy')
  last.text='Automated Step5 manuscript update requested by Hawraa Slaiman';E.register_namespace('dcterms',terms);E.register_namespace('cp',cpns);E.register_namespace('xsi','http://www.w3.org/2001/XMLSchema-instance');corebytes=E.tostring(core,encoding='utf-8',xml_declaration=True)
  header_old=self.archive.read('word/header1.xml');header_label=b'STEP 4 INTERNAL VALIDATION AND EXPLORATORY FAIRNESS';need(header_old.count(header_label)==1,'Unexpected source header; stop before replacing its label');header_new=header_old.replace(header_label,b'EMPLOYEE ATTRITION INTERNAL VALIDATION AND BENCHMARK TRANSFER')
  output=io.BytesIO()
  with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
   for entry in self.archive.infolist():z.writestr(deepcopy(entry),serialized if entry.filename=='word/document.xml' else corebytes if entry.filename=='docProps/core.xml' else header_new if entry.filename=='word/header1.xml' else self.archive.read(entry.filename))
  doc=self.save('IEEE_Conference_Paper_Step5_Update_Draft_20261113.docx',output.getvalue())
  with zipfile.ZipFile(io.BytesIO(output.getvalue())) as z:
   need(z.testzip() is None,'Updated DOCX archive corrupt');parsed=E.fromstring(z.read('word/document.xml'));document_text='\n'.join(text(p) for p in parsed.findall('.//w:p',NS))
   for name in self.archive.namelist():
    if name not in ['word/document.xml','docProps/core.xml','word/header1.xml']:need(z.read(name)==self.archive.read(name),'Untouched DOCX package member changed '+name)
   for table in self.tables:
    found=[t for t in parsed.findall('.//w:tbl',NS) if t.find('w:tblPr/w:tblCaption',NS) is not None and t.find('w:tblPr/w:tblCaption',NS).get(Q('val'))==table['ID']];need(len(found)==1,'Missing manuscript table '+table['ID']);actual=[[ '\n'.join(text(p) for p in cell.findall('w:p',NS)) for cell in tr.findall('w:tc',NS)] for tr in found[0].findall('w:tr',NS)];need(actual==table['Rows'],'Manuscript table cell readback differs '+table['ID'])
  for claim in self.claims+self.supporting:
   row=next(r for r in self.frames[next(k for k,p in self.pins.items() if p==claim['Source'])] if all(r.get(k)==str(v) for k,v in claim['Row_Key'].items()));need(format(float(row[claim['Column']]),claim['Format'])==claim['Rendered_Value'] and claim['Text'] in document_text,'Manuscript numerical claim failed readback')
  banned=['external transfer experiments planned','transfer experiments remain unperformed','none run yet','bidirectional transfer experiments are the next stage','external transfer experiments and explainability remain future work']
  need(not any(s in document_text.lower() for s in banned),'Stale future-transfer statement remains')
  need(hb(self.base)==self.cfg['Base_Manuscript']['SHA256'],'Preserved base manuscript changed')
  sources=list({p['Path']:p for p in [r['Source'] for r in self.claims]}.values());support_sources=list({p['Path']:p for p in [r['Source'] for r in self.supporting]}.values())
  provenance={'Frozen_Plan':self.plan,'Contains_Step5_Results':True,'Result_Sources':sources,'Claims':self.claims,'Supporting_Evidence':support_sources,'Supporting_Claims':self.supporting,'Original_Manuscript':{**self.cfg['Base_Manuscript'],'Preserved_Copy':self.base_pin},'Updated_Manuscript':doc,'Numerical_Claims_Validated':len(self.claims)+len(self.supporting),'All_Untouched_Package_Members_Byte_Identical':True,'Modified_Package_Members':['word/document.xml','docProps/core.xml','word/header1.xml'],'Formatting_Adjustments':['Source styles and page geometry retained','Table captions kept with tables; short tables kept together','Bibliography starts on a separate page','Running header updated to include benchmark transfer'],'Original_Bibliography_Unchanged':True,'Prerequisite_Checks':self.checkpins,'Pending_Saved_P13_Check_Links':self.pending_checks,'Authoring_Mode':self.cfg.get('Authoring_Mode','LIVE_SAVED_P13_CONTEXT'),'Current_Drive_Verification':'NOT_RUN' if self.offline else 'Sources read live with hashes','Reporting_Decision':self.o.spec['Pins']['REPORTING_DECISION'],'Repeat_Timing':'Awaiting linkage of saved Phase13 check records' if self.offline else 'After earlier result inspection','Unavailable_Phase11_Intervals':74,'Unavailable_Interval_Source':self.pins['intervals_p11'],'Code':self.o.save('ieee_update.py',self.code,self.root/'code'),'Configuration':self.config_pin,'Authoring_Date':self.cfg['Authoring_Date'],'Generated_UTC':datetime.now(timezone.utc).isoformat(),'Status':'DRAFT_NUMERICAL_CLAIMS_VERIFIED; final release controlled by Phase13 receipt','Supervisor_Approval_Inferred':False,'Training_Executed':False,'Metrics_Thresholds_Predictions_Or_Intervals_Recalculated':False,'Visual_Review':'Inspect the generated DOCX before publication; automated cell/claim/OOXML readback is not a visual approval'}
  prov=self.save('IEEE_Step5_Manuscript_Provenance.json',jb(provenance));self.save('IEEE_Manuscript_Edit_Log.json',jb(self.edits));self.save('IEEE_Manuscript_Numerical_Claims.csv',cb([{**r,'Source_Path':r['Source']['Path'],'Source_SHA256':r['Source']['SHA256'],'Row_Key_JSON':json.dumps(r['Row_Key'],sort_keys=True)} for r in self.claims+self.supporting]))
  for path,expected in self.originals.items():self.o.read({'Path':path,'SHA256':expected},'IEEE_POST_WRITE_SOURCE_PRESERVATION')
  checks=[{'Check_ID':'IEEE_SOURCE_IDENTITIES','Status':'PASS','Observed':str(len(self.originals))+' saved aggregate identities reverified','Evidence_File':prov['Path'],'Evidence_SHA256':prov['SHA256']},{'Check_ID':'IEEE_NUMERICAL_CLAIMS','Status':'PASS','Observed':str(len(self.claims)+len(self.supporting))+' rendered numeric claims match saved rows','Evidence_File':doc['Path'],'Evidence_SHA256':doc['SHA256']},{'Check_ID':'IEEE_ORIGINAL_PRESERVATION','Status':'PASS','Observed':'Source copy, untouched package members, original bibliography and unedited paragraph texts preserved','Evidence_File':self.base_pin['Path'],'Evidence_SHA256':self.base_pin['SHA256']},{'Check_ID':'IEEE_VISUAL_EDITORIAL_REVIEW','Status':'NOT_RUN','Observed':'Inspect the generated document before submission; automatic content checks do not constitute visual approval','Evidence_File':doc['Path'],'Evidence_SHA256':doc['SHA256']}];verification=self.save('IEEE_Manuscript_Update_Verification.csv',cb(checks));result={'Manuscript':doc,'Provenance':prov,'Verification':verification,'Folder':str(self.root),'Training':False};self.save('IEEE_Manuscript_Update_Receipt.json',jb(result));return result
