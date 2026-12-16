"""Source-linked S12 reporting, document content validation and optional rendering."""
from s12_evidence import *
import html
LIMITS=['The completed LR analysis remains prespecified primary. CatBoost and LightGBM are post-primary supplementary procedure sensitivities.','Synthetic or fictitious benchmark provenance and absence of independent real-organization validation limit generalization and deployment claims.','Family comparisons include native categorical preprocessing and potentially selected weighting; differences cannot be attributed solely to nonlinearity.','Conditional employee-bootstrap intervals hold saved procedures fixed and omit training, configuration-selection and dataset-provenance uncertainty. Fifteen overlapping source refits provide descriptive variation, not independent replications.','Raw nonlinear probabilities reuse the final calibrated-procedure base; LR raw probabilities use a separate saved raw estimator. Raw streams have no newly selected threshold.','G3 screens a change in calibration-related Brier benefit; it is neither a general calibration-failure test nor a significance/fairness standard.','Transductive percentiles use authorized complete-domain unlabeled compensation distributions. Any gain uses additional external distribution information and does not establish purely inductive transportability.','Zero group selection/TPR/FPR differences may arise when nobody is flagged. Overlapping or unavailable intervals do not establish fairness or equality.','HR race, Hispanic/Latino identity and citizenship remain counts only under the researcher decision of 12 November 2026. No new references, thresholds or social-group mergers are introduced.','These results do not establish causal feature effects, universal HR-model failure, deployment readiness or a guaranteed publication outcome. Detailed explanation stability belongs to Step 6 and was not started.']
LIMITS.append('The LG02_R1_F2 audit preserves 144 earlier marker references (72 native and72 preprocessing). Their original marker bytes are unavailable and not claimed hash-verified. Exact earlier/later successful journal events share the full checkpoint identity, unchanged compared scientific fields and recorded model/state hashes; current marker identities and payloads are verified. Only28 cases have additional quarantine records; none are invented for the other116. Historical rerun/recovery fitting events remain in actual workload counts and are not presented as new independent repeats. See S12_Checkpoint_History_Classification.csv and S12_Checkpoint_History_Policy.json.')

def document(title,sections,tables):
 from docx import Document
 from docx.shared import Inches,Pt,RGBColor
 from docx.oxml import OxmlElement
 from docx.oxml.ns import qn
 d=Document();sec=d.sections[0];sec.page_width=Inches(8.5);sec.page_height=Inches(11);sec.top_margin=sec.bottom_margin=Inches(.7);sec.left_margin=sec.right_margin=Inches(.8)
 for name in ['Normal','Title','Heading 1','Heading 2']:
  st=d.styles[name];st.font.name='Calibri';st.font.color.rgb=RGBColor(0,0,0)
 d.styles['Normal'].font.size=Pt(11);d.styles['Normal'].paragraph_format.space_after=Pt(6);d.styles['Title'].font.size=Pt(22);d.styles['Title'].font.underline=False;d.styles['Heading 1'].paragraph_format.space_before=Pt(12);d.styles['Heading 1'].paragraph_format.space_after=Pt(5)
 d.add_paragraph(title,'Title');d.add_paragraph(LABEL)
 for heading,paras in sections:
  d.add_heading(heading,level=1)
  for p in paras:d.add_paragraph(p)
  if heading in tables:
   headers,rr=tables[heading];t=d.add_table(rows=1,cols=len(headers));t.autofit=False
   for i,h in enumerate(headers):t.rows[0].cells[i].text=h
   for row in rr:
    for c,v in zip(t.add_row().cells,row):c.text=str(v)
   for k,row in enumerate(t.rows):
    for c in row.cells:
     tcPr=c._tc.get_or_add_tcPr();b=OxmlElement('w:tcBorders')
     for edge in ['top','left','bottom','right','insideH','insideV']:
      e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');b.append(e)
     tcPr.append(b)
     if k==0:
      sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EEF4');tcPr.append(sh)
     for p in c.paragraphs:
      p.paragraph_format.space_after=Pt(5)
      for r in p.runs:r.font.size=Pt(9);r.font.bold=k==0
    if k==0:trPr=row._tr.get_or_add_trPr();trPr.append(OxmlElement('w:tblHeader'))
 for border in list(d.element.xpath('.//w:pBdr'))+list(d.styles.element.xpath('.//w:pBdr')):border.getparent().remove(border)
 d.core_properties.created=d.core_properties.modified=datetime(2026,11,24);d.core_properties.title=title;d.core_properties.subject=LABEL;b=io.BytesIO();d.save(b);raw=zipfile.ZipFile(io.BytesIO(b.getvalue()));out=io.BytesIO()
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  for name in sorted(raw.namelist()):
   info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,raw.read(name))
 return out.getvalue()

def reports(o):
 s=o.state();o.require('S12_PERSISTENCE','S12_METRIC_RECONSTRUCTION','S12_UNCERTAINTY');headpin=o.roles['S9:S9_Full_Source_Headlines.csv'];hh=rows(read(headpin));comppin=o.roles['S9:Supplementary_Model_Family_Comparison.csv'];cc=rows(read(comppin));cp=s['S10']['Outputs']['Compensation_Results'];cr=rows(read(cp));unc=rows((o.out/'S12_Uncertainty_Status_Summary.csv').read_bytes());prov=[];claims=[]
 def number(p,rr,r,col,context,fmt='.4f'):
  raw=r[col];rendered='Unavailable' if raw=='' else format(float(raw),fmt);ix=next(i for i,x in enumerate(rr) if x is r);key={k:r[k] for k in ['Procedure_ID','Unit_ID','Direction','Configuration','Fit_Scope','Probability_Stream','Population','Metric','Kind','Estimand_ID'] if k in r};claim='C%04d'%(len(prov)+1);prov.append({'Claim_ID':claim,'Context':context,'Source_Path':p['Path'],'Source_SHA256':p['SHA256'],'CSV_Row_Zero_Based':ix,'Row_Key':key,'Row_Content_SHA256':hb(jb(r)),'Column':col,'Original_Value':raw,'Numeric_Format':fmt,'Rendered_Value':rendered});return rendered
 methodrows=[];matrix=rows(read(s['Matrix']));regpin=s['Spec']['Register_Successors']['Supplementary_Nonlinear_Experiment_Register_v1.csv'];register=rows(read(regpin))
 for family in ['CB','LG']:
  values={int(r['Candidate_Count']) for r in register if r['Procedure_ID'].startswith(family) and r['Phase'] in ['S7','S8']};need(len(values)==1,'Frozen candidate budget inconsistent');methodrows.append({'Metric':family+'_CANDIDATES','Value':next(iter(values)),'Source':regpin,'Derivation':'Unique registered base candidate budget, including paired weighting options'})
 values={'OUTER_UNITS':sum(r['Phase']=='S8' and r['Fit_Scope']=='OUTER_SOURCE_REFIT' for r in matrix),'BASE_FULL':sum(r['Phase']=='S8' and r['Fit_Scope']=='FULL_SOURCE' for r in matrix),'CONDITIONAL_FULL':sum(r['Phase']=='S10' and r['Status']=='COMPLETE_NEW' for r in matrix)}
 for key,value in values.items():methodrows.append({'Metric':key,'Value':value,'Source':s['Matrix'],'Derivation':'Count of verified logical units, not native estimator training calls'})
 for key,path in [('INNER_FOLDS',['Candidate_Selection','Inner_Folds']),('CALIBRATION_FOLDS',['Calibration','Folds']),('THRESHOLD_FOLDS',['Threshold','Folds']),('STOPPING_PATIENCE',['Stopping','Patience'])]:
  v=s['Spec']['Rules']
  for k in path:v=v[k]
  methodrows.append({'Metric':key,'Value':v,'Source':s['Base']['Spec'],'Derivation':'Frozen Rules.'+'.'.join(path)})
 methodpin=table(o.rep/'S12_Verified_Method_And_Scope_Summary.csv',methodrows);methodrows=rows(read(methodpin))
 def param(key):return number(methodpin,methodrows,next(r for r in methodrows if r['Metric']==key),'Value','Frozen method '+key,'.0f')
 methodtext=f"CatBoost used {param('CB_CANDIDATES')} registered candidates and LightGBM {param('LG_CANDIDATES')}, including the paired weighting options. The base schedule completed {param('OUTER_UNITS')} outer source-fit units and {param('BASE_FULL')} full-source units, with identical prototypes reused once. The activated extension added {param('CONDITIONAL_FULL')} full-source procedures. These logical procedure counts are distinct from native tree-estimator training-call counts."
 methodtext2=f"Candidate selection used mean uncalibrated source inner AP across {param('INNER_FOLDS')} valid folds and the registered deterministic tie rule. Raw-margin sigmoid calibration used {param('CALIBRATION_FOLDS')} source-only folds with ensemble=False. Source MCC threshold selection used {param('THRESHOLD_FOLDS')} held-out partitions and the unchanged inclusive cutoff rule. Source-only stopping pilots used patience {param('STOPPING_PATIENCE')}, followed by registered fixed-tree refits; actual versus requested LightGBM iteration differences retained their recorded dispositions."
 full=[];headline=[];comparisons=[];thresholds=[]
 for proc in ['P01','CB01','LG01','P02','CB02','LG02','P03','CB03','LG03','P04','CB04','LG04']:
  def row(metric,stream='CALIBRATED'):
   rr=[r for r in hh if r['Procedure_ID']==proc and r['Metric']==metric and r['Probability_Stream']==stream and r['Population']=='EXTERNAL' and r['Fit_Scope']=='FULL_SOURCE'];need(len(rr)==1,'Missing full-source headline '+proc+'/'+metric);return rr[0]
  a=row('AP');auc=row('ROC_AUC');skill=row('AP_skill');b=row('Brier');m=row('MCC');sel=row('Selection_Rate');ap=number(headpin,hh,a,'Estimate',proc+' external calibrated AP');br=number(headpin,hh,b,'Estimate',proc+' Brier');mc=number(headpin,hh,m,'Estimate',proc+' MCC');sr=number(headpin,hh,sel,'Estimate',proc+' selection rate');cut=number(headpin,hh,sel,'Transferred_Threshold',proc+' unchanged source threshold');n=number(headpin,hh,a,'Unique_Employee_N',proc+' eligible employees','.0f');pre=number(headpin,hh,a,'Prevalence',proc+' prevalence');full.append([proc,a['Direction'],a['Configuration'].title(),ap,br,mc]);statement=f"{proc}, {a['Direction']}, {a['Configuration']}, HR Primary and source rank, selected weighting {a['Selected_Weighting']}: calibrated external AP {ap}, ROC AUC {number(headpin,hh,auc,'Estimate',proc+' ROC AUC')}, eligible prevalence {pre}, AP skill {number(headpin,hh,skill,'Estimate',proc+' AP skill')}, Brier {br}, MCC {mc}, and selection rate {sr}, with unchanged source threshold {cut} across {n} eligible employees."
  if float(sel['Estimate'])==0:statement+=' This saved procedure flagged no eligible employee attrition-positive; zero subgroup rate gaps must be interpreted in that context.'
  headline.append(statement);raw=row('Brier','RAW');rawbr=number(headpin,hh,raw,'Estimate',proc+' raw Brier');ll=row('Log_Loss');rawll=row('Log_Loss','RAW');intercept=row('Calibration_Intercept');slope=row('Calibration_Slope');thresholds.append(f"{proc}: saved calibrated diagnostic intercept {number(headpin,hh,intercept,'Estimate',proc+' diagnostic intercept')}, slope {number(headpin,hh,slope,'Estimate',proc+' diagnostic slope')}; raw/calibrated Brier {rawbr}/{br}; raw/calibrated log loss {number(headpin,hh,rawll,'Estimate',proc+' raw log loss')}/{number(headpin,hh,ll,'Estimate',proc+' calibrated log loss')}. Probability quality and threshold behavior are separate from ranking.")
  if proc.startswith(('CB','LG')):
   rr=[r for r in cc if r['Procedure_ID']==proc and r['Fit_Scope']=='FULL_SOURCE' and r['Population']=='EXTERNAL' and r['Probability_Stream']=='CALIBRATED' and r['Metric']=='AP'];need(len(rr)==1,'Matched comparison ambiguity');r=rr[0];delta=number(comppin,cc,r,'Delta_Family_Metric',proc+' nonlinear-minus-LR AP');lo=number(comppin,cc,r,'Lower_95',proc+' paired AP lower');hi=number(comppin,cc,r,'Upper_95',proc+' paired AP upper');comparisons.append(f"{proc} versus {r['LR_Procedure_ID']}: paired AP difference {delta}; conditional 95% interval [{lo}, {hi}] ({r['Interval_Status']}). This comparison uses matched target, configuration, representation and employees.")
 compensation=[]
 for uid in sorted({r['Unit_ID'] for r in cr}):
  rr=[r for r in cr if r['Unit_ID']==uid and r['Probability_Stream']=='CALIBRATED' and r['Metric']=='AP'];need(len(rr)==1,'Conditional AP missing '+uid);r=rr[0];b=next(x for x in cr if x['Unit_ID']==uid and x['Probability_Stream']=='CALIBRATED' and x['Metric']=='Brier');compensation.append(f"{uid}, {r['Direction']}, {r['Configuration']}, {r['Compensation']}, selected weighting {r['Selected_Weighting']}: AP {number(cp,cr,r,'Value',uid+' AP')}; Brier {number(cp,cr,b,'Value',uid+' Brier')}. These full-source sensitivities use fixed parent settings and do not replace source-rank primary comparisons.")
 fairnumbers=[];fairpin=s['S11']['Outputs']['Supplementary_Nonlinear_S11_Confidence_Intervals.csv'];fr=rows(read(fairpin))
 for r in fr:
  if r['Kind']=='PAIRED_DISPARITY' and r['Attribute']=='Sex_Gender_Category' and r['Group']=='F' and r['Metric'] in ['TPR_Difference','FPR_Difference']:
   fairnumbers.append(f"{r['Procedure_ID']} minus {r['Matched_LR']}, {r['Direction']}, {r['Configuration']}, F versus M: signed {r['Metric']} change {number(fairpin,fr,r,'Point_Estimate',r['Estimand_ID']+' point')}; interval [{number(fairpin,fr,r,'Lower_95',r['Estimand_ID']+' lower')}, {number(fairpin,fr,r,'Upper_95',r['Estimand_ID']+' upper')}] ({r['Interval_Status']}). A negative signed change is not automatically a reduction in absolute disparity.")
 summary=[]
 for r in unc:
  pin_=pin(o.out/'S12_Uncertainty_Status_Summary.csv');summary.append(f"{r['Phase']} {r['Interval_Status']}: {number(pin_,unc,r,'N',r['Phase']+' interval status '+r['Interval_Status'],'.0f')}. {r['Interpretation']}.")
 fair=[]
 for r in s['Selection']:fair.append(f"{r['Family']} {r['Direction']} selected {r['Chosen_Configuration']} using all registered calibrated source-held-out AP scores; {r['Selected_Procedure']} was audited against {r['Matched_LR']}. External performance did not select the branch.")
 sections=[('Purpose and scope',['Numerical display rounds to four decimals; the exact saved values remain in the source tables and provenance. The evidence supports a direction- and configuration-dependent account of transfer, rather than a universal model-family success or failure claim. Ranking, probability quality, transferred decisions and fairness are interpreted separately. Primary LR conclusions remain visible.', 'The completed base matrix and activated full-source compensation extension are documented in the consolidated experiment matrix. Reused prototypes count once. No additional independent retraining repeats were required or executed by finalization.']),('Methods and provenance',[methodtext,methodtext2,'Source-only nested candidate selection, pilot stopping, calibration and MCC threshold rules follow the accepted frozen specification. Native categorical preprocessing and selected weighting are part of the compared procedures. Parent-level tuning and threshold-optimization estimates are not independent validation.','Every numerical result below is linked to a saved table row, column and exact SHA-256 in the accompanying manuscript provenance CSV. No model fitting or completed bootstrap calculation was repeated.']),('Full source external results',headline),('Matched LR ranking comparisons',comparisons),('Calibration and threshold transfer',thresholds),('Activated compensation sensitivities',compensation),('Targeted fairness',fair+fairnumbers+['Core sex/gender and supported age estimates remain exploratory. Group and reference support must both satisfy the registered tiers. Counts-only and strong-instability groups remain explicit in the linked support tables. HR supplementary attributes have counts only.']),('Uncertainty and unavailable results',summary+['The source-refit summaries, degradation, Strict–Expanded contrasts, calibration comparisons, confusion matrices and all interval/reason registers are authoritative referenced deliverables in the artifact crosswalk. They retain their original cohort, stream and fitting scope.']),('Limitations',LIMITS),('Recovery workload and artifact locations',['Observed per-unit starts, successes, failures and checkpoint reuses are reconciled to the bound journals in S12_Actual_Workload_And_Recovery_Summary.csv. These are observed current-unit execution counts, not planned estimates or a new independent-retraining schedule. Inherited predecessor training remains identified in its source provenance and is not counted as a duplicate procedure.','Input precision, domain-specific categorical routing and subsequent reporting/packaging successors retain their exact predecessor evidence. S12 changes no scientific inputs or methods. Results remain in the phase-specific evaluation/fairness folders; this final report resides in 10_reports/'+o.run+'. Exact paths/hashes are in the artifact crosswalk and dependency manifest.']),('Verification and delivery',['Scientific integrity checks, notebook coverage and archive delivery are separate gates. This payload report is finalized before packaging. The external final verification report and completion/delivery receipts record the final packaging outcome; an earlier report snapshot is not a packaging PASS.','The reproducibility index uses exact verified Drive-resident dependencies, including employee-level evidence and fitted checkpoints. The compact review ZIP excludes those bytes. Neither archive is claimed to be self-contained. Access permissions remain under the owner’s control. Primary Checked IEEE files are preserved; the frozen deliverable is a versioned standalone manuscript supplement. Step 6 was not started.'])]
 md='# Supplementary nonlinear transfer interpretation\n\n'+LABEL+'\n\n'+'\n\n'.join('## '+h+'\n\n'+'\n\n'.join(pp) for h,pp in sections)+'\n';mp=put(o.rep/'Supplementary_Nonlinear_Interpretation_Report.md',md.encode());page='<!doctype html><html lang="en"><meta charset="utf-8"><title>Supplementary nonlinear transfer interpretation</title><style>body{font:16px/1.6 system-ui;max-width:1100px;margin:36px auto;padding:0 24px;color:#142b3d}h1,h2{color:#183e58}p{margin:12px 0}</style><h1>Supplementary nonlinear transfer interpretation</h1><p>'+html.escape(LABEL)+'</p>'+''.join('<h2>'+html.escape(h)+'</h2>'+''.join('<p>'+html.escape(p)+'</p>' for p in pp) for h,pp in sections)+'</html>';hp=put(o.rep/'Supplementary_Nonlinear_Interpretation_Report.html',page.encode())
 supplement=put(o.rep/'Supplementary_Nonlinear_Manuscript_Supplement.docx',document('Supplementary nonlinear transfer analysis',sections,{}));completion=put(o.rep/'Supplementary_Nonlinear_Transfer_Completion_Report.docx',document('Supplementary nonlinear transfer completion report',[sections[0],('Completion evidence',['Base execution, conditional activation, targeted fairness and the final integrity gates are evidence-linked in the consolidated verification records. Completion is true only in the post-archive external receipt after notebook and delivery checks pass.']),*sections[2:]],{}));pv=table(o.rep/'Supplementary_Nonlinear_Manuscript_Provenance.csv',prov)
 # Validate all rendered values, exact source row identities and manuscript text. No unsupported numerical claims are introduced.
 import xml.etree.ElementTree as E
 for dp in [supplement,completion]:
  with zipfile.ZipFile(io.BytesIO(read(dp))) as z:t=' '.join(E.fromstring(z.read('word/document.xml')).itertext())
  for claim in prov:need(claim['Rendered_Value'] in t,'Numerical claim missing from generated document')
 cache={}
 for claim in prov:
  p={'Path':claim['Source_Path'],'SHA256':claim['Source_SHA256']};key=(p['Path'],p['SHA256']);cache.setdefault(key,None)
  if cache[key] is None:cache[key]=rows(read(p))
  r=cache[key][claim['CSV_Row_Zero_Based']];need(hb(jb(r))==claim['Row_Content_SHA256'] and r[claim['Column']]==claim['Original_Value'],'Provenance row identity differs')
 visual={'Status':'NOT_RENDERED_NO_OFFICE_RENDERER','Content_Validation':'PASS','Human_Page_Inspection':'NOT CLAIMED','Files':[]}
 soffice=shutil.which('libreoffice') or shutil.which('soffice')
 if soffice:
  out=o.rep/'rendered_review';out.mkdir(exist_ok=True)
  for p in [supplement,completion]:
   pdf=out/(Path(p['Path']).stem+'.pdf')
   if pdf.is_file():visual['Files'].append(pin(pdf));continue
   cmd=[soffice,'-env:UserInstallation=file:///tmp/s12_office_'+uuid.uuid4().hex,'--headless','--convert-to','pdf','--outdir',str(out),p['Path']];r=subprocess.run(cmd,capture_output=True,text=True,timeout=240);need(r.returncode==0,'Word rendering failed: '+r.stderr);pdf=out/(Path(p['Path']).stem+'.pdf');need(pdf.is_file(),'Missing rendered Word PDF');visual['Files'].append(pin(pdf))
  renderer=shutil.which('pdftoppm')
  if renderer:
   for pdfpin in list(visual['Files']):
    pdf=Path(pdfpin['Path']);prefix=out/pdf.stem
    r=subprocess.run([renderer,'-png','-scale-to','1400',str(pdf),str(prefix)],capture_output=True,text=True,timeout=240);need(r.returncode==0,'Page rendering failed: '+r.stderr)
    visual['Files'] += [pin(p) for p in sorted(out.glob(pdf.stem+'-*.png'))]
  visual['Status']='RENDERED_PAGES_AWAIT_OWNER_INSPECTION'
 save(o.out/'S12_Document_Validation.json',{'Analysis_Label':LABEL,**visual,'Word_Styles':'Letter portrait; black titles/headings; no original manuscript overwritten'});outputs={'Method_And_Scope_Summary':methodpin,'Completion_Report':completion,'Manuscript_Supplement':supplement,'Manuscript_Provenance':pv,'Markdown':mp,'HTML':hp};save(o.out/'S12_Report_Outputs.json',outputs);return {'Outputs':outputs,'Numerical_Claim_Count':len(prov),'Content_Validation':'PASS','Visual_Validation':visual,'Standalone_Supplement_Required_By_Frozen_Plan':True}
