"""Documentation-only correction. No models, metric estimates or thresholds."""
import csv,io,json,html,re,copy,hashlib
from decimal import Decimal,InvalidOperation

def sha(b):return hashlib.sha256(b).hexdigest()
def jb(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
def readrows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def csvbytes(rows,fields=None):
 s=io.StringIO(newline='');fields=fields or list(dict.fromkeys(k for r in rows for k in r));w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows);return s.getvalue().encode('utf-8-sig')
def need(x,s):
 if not x:raise ValueError(s)
REPS={'source_rank':'source-fitted rank','raw':'raw monthly compensation','transductive':'transductive within-domain percentile'}
FIELDS=['Comparison_ID','Alternative_Evaluation_Role_ID','Alternative_Procedure_ID','Parent_Evaluation_Role_ID','Parent_Procedure_ID','Direction','HR_Target','Configuration','Alternative_Representation','Parent_Representation','Fit_Scope','Probability_Stream','Metric','Alternative_Value','Parent_Value','Difference','Register_Evidence_Path','Register_Evidence_SHA256','Results_Evidence_Path','Results_Evidence_SHA256','Comparison_Source_Row','Generator_Code_SHA256']

def verified_bindings(pair_bytes,result_bytes,register_bytes,pins):
 pair=readrows(pair_bytes);results=readrows(result_bytes);register=readrows(register_bytes);reg={r['Fit_ID']:r for r in register};need(len(reg)==len(register),'Duplicate registered Fit_ID')
 main={}
 for r in results:
  key=(r['Evaluation_Role_ID'],r['Stream']);need(key not in main,'Duplicate evaluation-role/stream in saved results: '+str(key));main[key]=r
 def role(identity,stream):
  need(identity and identity in reg,'Missing/unregistered evaluation identity: '+repr(identity));need((identity,stream) in main,'Missing exact saved result: '+identity+' '+stream);r=main[(identity,stream)];rr=reg[identity];pid=r['Procedure_ID'];need(pid and pid in reg,'Missing underlying procedure for '+identity);under=reg[pid]
  need(rr['Procedure_ID']==pid,'Register/result procedure mismatch '+identity)
  for key,regkey in [('Configuration','Feature_Configuration'),('Representation','Representation'),('Source_Cohort','Cohort')]:need(r[key]==under[regkey],'Underlying registered '+key+' differs: '+identity)
  need(r['Fit_Scope']=='FULL_SOURCE','Unexpected fitting scope '+identity);need(r['Representation'] in REPS,'Unknown representation '+identity)
  if rr['Scope']=='REUSE_EVALUATION':
   aliases={'HR A':'HR_A','HR B':'HR_B','HR_A':'HR_A','HR_B':'HR_B','HR A Strict':'HR_A','HR A Expanded':'HR_A','HR B Strict':'HR_B','HR B Expanded':'HR_B'};need(rr['External_Cohort'] in aliases and aliases[rr['External_Cohort']]==r['HR_Target'],'Registered reused-evaluation target differs '+identity);need(r['Direction']=='IBM -> HR' and r['Source_Cohort']=='IBM','Reused IBM evaluation direction differs '+identity)
  else:need(rr['Cohort']==r['HR_Target'] and r['Direction']=='HR -> IBM','Registered target/source direction differs '+identity)
  return r,under
 bindings=[]
 for lineno,r in enumerate(pair,2):
  if r['Stream']!='CALIBRATED_PRINCIPAL' or r['Metric'] not in ['AP','Brier']:continue
  aid,pid=r['Evaluation_Role_ID'],r['Parent_Evaluation_Role_ID'];a,ar=role(aid,r['Stream']);p,pr=role(pid,r['Stream'])
  need(a['Comparison_Parent_Evaluation_Role_ID']==pid,'Saved comparison parent differs '+aid)
  need(ar['Fixed_C_Parent']==p['Procedure_ID'],'Registered fixed-C parent differs '+aid)
  for key in ['Direction','HR_Target','Configuration']:need(a[key]==p[key]==r[key],'Unmatched '+key+' '+aid+' versus '+pid)
  need(a['Representation']==r['Representation'] and p['Representation']=='source_rank','Wrong compensation comparator '+aid)
  for column,source in [('Alternative',a),('Reference',p)]:
   try:need(Decimal(r[column])==Decimal(source[r['Metric']]),'Saved point mismatch '+aid+' '+r['Metric']+' '+column)
   except InvalidOperation:need(r[column]==source[r['Metric']],'Undefined-value mismatch '+aid)
  cid='P10|'+aid+'|'+pid+'|'+r['Stream']+'|'+r['Metric'];target={'HR_A':'HR Sensitivity A (HR_A)','HR_B':'HR Sensitivity B (HR_B)'}[r['HR_Target']];direction=r['Direction'].replace(' -> ',' -> ')
  old=f"P10 saved paired sensitivity:  versus registered matched comparator, {r['Metric']} difference={r['Difference']}. Exact direction, target/configuration and representation remain those in the linked saved register/table."
  new=f"P10 saved paired sensitivity: {aid} (procedure {a['Procedure_ID']}; {REPS[a['Representation']]}) versus {pid} (procedure {p['Procedure_ID']}; {REPS[p['Representation']]}) | {direction} | {target} | {r['Configuration']} | FULL_SOURCE | CALIBRATED_PRINCIPAL: {r['Metric']} difference={r['Difference']}."
  bindings.append({'Comparison_ID':cid,'Alternative_Evaluation_Role_ID':aid,'Alternative_Procedure_ID':a['Procedure_ID'],'Parent_Evaluation_Role_ID':pid,'Parent_Procedure_ID':p['Procedure_ID'],'Direction':r['Direction'],'HR_Target':r['HR_Target'],'Configuration':r['Configuration'],'Alternative_Representation':a['Representation'],'Parent_Representation':p['Representation'],'Fit_Scope':'FULL_SOURCE','Probability_Stream':r['Stream'],'Metric':r['Metric'],'Alternative_Value':r['Alternative'],'Parent_Value':r['Reference'],'Difference':r['Difference'],'Register_Evidence_Path':pins['Register']['Path'],'Register_Evidence_SHA256':pins['Register']['SHA256'],'Results_Evidence_Path':pins['Results']['Path'],'Results_Evidence_SHA256':pins['Results']['SHA256'],'Comparison_Source_Row':str(lineno),'Generator_Code_SHA256':pins['Generator']['SHA256'],'Old_Statement':old,'New_Statement':new})
 need(len(bindings)==32 and len({b['Comparison_ID'] for b in bindings})==32,'Expected exactly32 existing AP/Brier statements');need(len({(b['Alternative_Evaluation_Role_ID'],b['Parent_Evaluation_Role_ID']) for b in bindings})==16,'Expected16 existing compensation comparisons');return bindings

def validate_identities(rows,bindings):
 selected=[r for r in rows if r['Statement'].startswith('P10 saved paired sensitivity:')];need(len(selected)==len(bindings)==32,'Missing or extra Phase10 statements');expected={b['Comparison_ID']:b for b in bindings};seen=[]
 for r in selected:
  for field in FIELDS:need(str(r.get(field,'')).strip() not in ['','N/A','None','registered matched comparator'],'Missing comparison identity/context field: '+field)
  need(r['Comparison_ID'] in expected,'Unregistered comparison key '+r['Comparison_ID']);b=expected[r['Comparison_ID']]
  for field in FIELDS:need(str(r[field])==str(b[field]),'Comparison identity/context differs: '+r['Comparison_ID']+' '+field)
  need(r['Statement']==b['New_Statement'],'Rendered comparison text differs from verified identities '+r['Comparison_ID']);need('registered matched comparator' not in r['Statement'] and ':  versus' not in r['Statement'],'Generic or blank comparison label');seen.append(r['Comparison_ID'])
 need(len(set(seen))==32,'Duplicate corrected comparisons');return {'Phase10_Statements':32,'Unique_Comparison_Pairs':16,'Missing_Identities':0,'Metadata_And_Values_Matched_To_Verified_Sources':True}

def correct_reports(csv_blob,md_blob,html_blob,pair_blob,result_blob,register_blob,pins):
 bindings=verified_bindings(pair_blob,result_blob,register_blob,pins);original=readrows(csv_blob);fields=list(original[0]);corrected=copy.deepcopy(original);positions=[i for i,r in enumerate(original) if r['Statement'].startswith('P10 saved paired sensitivity:')];need(len(positions)==32,'Original P10 statement count differs')
 before_rejected=False
 try:validate_identities(original,bindings)
 except ValueError:before_rejected=True
 need(before_rejected,'Expected original missing-identity validation failure did not reproduce')
 for i,b in zip(positions,bindings):
  need(original[i]['Statement']==b['Old_Statement'],'Original statement/source iteration association differs at CSV row'+str(i+2)+'; do not guess by value')
  corrected[i]['Statement']=b['New_Statement']
  for field in FIELDS:corrected[i][field]=str(b[field])
  need(b['Difference'] in b['Old_Statement'] and b['Difference'] in b['New_Statement'],'Difference text changed')
 def replace_ordered(text,pattern,escaped):
  index=0
  def change(match):
   nonlocal index
   need(index<len(bindings),'Unexpected extra comparison in rendered report');b=bindings[index];old=html.escape(b['Old_Statement']) if escaped else b['Old_Statement'];new=html.escape(b['New_Statement']) if escaped else b['New_Statement'];need(match.group(2)==old,'Rendered source statement order differs at Phase10 item'+str(index+1));index+=1;return match.group(1)+new+match.group(3)
  result=re.sub(pattern,change,text,flags=re.S);need(index==32,'Not all32 rendered statements corrected');return result
 md=replace_ordered(md_blob.decode('utf-8'),r'(\*\*OBSERVED\*\* )(P10 saved paired sensitivity:.*?)(\nEvidence:)',False)
 doc=replace_ordered(html_blob.decode('utf-8'),r'(<p>)(P10 saved paired sensitivity:.*?)( <small>)',True)
 pairs=[]
 for b in bindings:
  key=(b['Alternative_Evaluation_Role_ID'],b['Parent_Evaluation_Role_ID'])
  if key not in [(p['Alternative_Evaluation_Role_ID'],p['Parent_Evaluation_Role_ID']) for p in pairs]:pairs.append(b)
 note='Phase10 comparison labels use saved Evaluation_Role_ID/Parent_Evaluation_Role_ID, joined to the saved results and reviewed experiment register. E identifiers are evaluation roles for reused IBM procedures; the underlying procedure IDs are shown separately. All original metric differences are retained verbatim. No models, completed results, thresholds or intervals were recalculated.'
 md+='\n\n## Phase10 comparison-identity correction\n\n'+note+'\n\n'+''.join(k+': `'+pins[k]['Path']+'`; SHA256 `'+pins[k]['SHA256']+'`.\n\n' for k in ['Comparisons','Results','Register'])
 md+='| Alternative role / procedure | Parent role / procedure | Direction | HR target | Configuration | Alternative / parent representation |\n|---|---|---|---|---|---|\n'+''.join('| '+b['Alternative_Evaluation_Role_ID']+' / '+b['Alternative_Procedure_ID']+' | '+b['Parent_Evaluation_Role_ID']+' / '+b['Parent_Procedure_ID']+' | '+b['Direction']+' | '+b['HR_Target']+' | '+b['Configuration']+' | '+b['Alternative_Representation']+' / '+b['Parent_Representation']+' |\n' for b in pairs)
 section='<section id="phase10-identity-correction" style="overflow-wrap:anywhere"><h2>Phase10 comparison-identity correction</h2><p>'+html.escape(note)+'</p>'+''.join('<p><strong>'+k+':</strong> '+html.escape(pins[k]['Path'])+'<br>SHA256 '+pins[k]['SHA256']+'</p>' for k in ['Comparisons','Results','Register'])+'<table><thead><tr><th>Alternative role / procedure</th><th>Parent role / procedure</th><th>Direction</th><th>HR target</th><th>Configuration</th><th>Representations</th></tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(v)+'</td>' for v in [b['Alternative_Evaluation_Role_ID']+' / '+b['Alternative_Procedure_ID'],b['Parent_Evaluation_Role_ID']+' / '+b['Parent_Procedure_ID'],b['Direction'],b['HR_Target'],b['Configuration'],b['Alternative_Representation']+' / '+b['Parent_Representation']])+'</tr>' for b in pairs)+'</tbody></table></section>'
 need(doc.count('</body>')==1,'Expected one HTML body');doc=doc.replace('</body>',section+'</body>')
 observed=validate_identities(corrected,bindings)
 for i,(old,new) in enumerate(zip(original,corrected)):
  for field in fields:
   if field=='Statement' and i in positions:continue
   need(old[field]==new[field],'An original field changed outside the label correction: row'+str(i+2)+' '+field)
 for b in bindings:need(md.count(b['New_Statement'])==1 and html.unescape(doc).count(b['New_Statement'])==1,'Missing/duplicate corrected text in rendered output: '+b['Comparison_ID'])
 need('P10 saved paired sensitivity:  versus' not in md+doc and 'registered matched comparator' not in md+doc,'Blank/generic comparator remains')
 outputs={'Step5_Domain_Shift_Transfer_Interpretation.csv':csvbytes(corrected,fields+FIELDS),'Phase12_Interpretation_Report.md':md.encode('utf-8'),'Step5_Phase12_Domain_Shift_Interpretation_Report.html':doc.encode('utf-8'),'Phase12_Phase10_Comparison_Identity_Audit.csv':csvbytes([{k:v for k,v in b.items() if k not in ['Old_Statement','New_Statement']} for b in bindings])}
 proof={'Original_Rows':len(original),'Corrected_Phase10_Rows':32,'Unchanged_Other_Rows':len(original)-32,'All_Original_Fields_Other_Than_32_Statements_Unchanged':True,'Original_Difference_Texts_Preserved':32,'No_Source_Metric_Table_Recalculation':True,'Original_Missing_Identity_Check':'FAIL_REPRODUCED','Corrected_Identity_Check':observed,'Markdown_And_HTML_Labels_Validated':32,'Association_Basis':'Exact source CSV iteration order, exact original statement matching and recorded generator code; no selection by filenames or guessed numeric match'}
 return outputs,proof,bindings
