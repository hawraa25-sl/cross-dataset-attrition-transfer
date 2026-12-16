"""Versioned Step5-only correction using original ratings joined on Row_ID.

No positional alignment, raw-ID invention, model fitting or Step4 data writes.
"""
from pathlib import Path
from datetime import datetime,timezone
from html import escape
import csv as csv_module,hashlib,io,json,os,platform,shutil,uuid
import pandas as pd

RULE='Map observed 3 and 4 to ordered normalized ranks 0 and 1; retain original values for audit.'
TARGET='Performance_Common';KEY='Row_ID'
def need(ok,message):
    if not ok:raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def csv_bytes(frame):return frame.to_csv(index=False,lineterminator='\n').encode('utf-8-sig')
def put(path,raw):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
def save(path,value):put(path,(json.dumps(value,indent=2,ensure_ascii=False,default=str,allow_nan=False)+'\n').encode('utf-8'))
def frame(path,t):put(path,csv_bytes(t))
def load_csv(path):
    raw=Path(path).read_bytes();header=next(csv_module.reader(io.StringIO(raw.decode('utf-8-sig'))))
    need(len(header)==len(set(header)),'Duplicate CSV column names: '+str(path))
    return pd.read_csv(io.BytesIO(raw),dtype=str,keep_default_na=False,encoding='utf-8-sig',skip_blank_lines=False).astype(object)
def clean_ids(t,label):
    need(KEY in t,label+' lacks recorded Row_ID; no positional fallback exists')
    s=t[KEY];need(s.notna().all() and s.ne('').all() and s.str.strip().eq(s).all(),'Blank/whitespace identifier in '+label)
    need(s.is_unique,'Duplicate Row_ID in '+label)
def norm(s):return ' '.join(str(s).split())

def mapping_authority(tables):
    scale=tables['SCALE'];dictionary=tables['DICTIONARY'];expanded=tables['EXPANDED_FEATURES'];inventory=tables['VARIABLE_INVENTORY']
    a=scale[scale.Construct.eq('Performance')&scale.Dataset.eq('IBM')]
    b=dictionary[dictionary['Harmonized feature name'].eq('Performance')]
    c=expanded[expanded['Harmonized feature name'].eq('Performance')]
    need(len(a)==len(b)==len(c)==1,'Ambiguous/missing Performance mapping rows')
    need(a['Source variable'].iloc[0]=='PerformanceRating' and b['IBM source variable'].iloc[0]=='PerformanceRating' and c['IBM source variable'].iloc[0]=='PerformanceRating','Mapping source variable differs')
    for value in [a.Transformation.iloc[0],b['IBM transformation'].iloc[0],c['IBM transformation'].iloc[0]]:
        need(norm(value)==RULE,'Authoritative records do not all specify 3→0, 4→1; stop without modifying a dataset')
    need(a['Observed minimum'].iloc[0]=='3' and a['Observed maximum'].iloc[0]=='4','Recorded source rating range differs')
    v=inventory[inventory.Dataset.eq('IBM')&inventory['Original variable'].eq('PerformanceRating')]
    need(len(v)==1 and v['Whether original or derived'].iloc[0]=='Original' and v['Source layer'].iloc[0]=='Raw immutable','Verified variable inventory does not identify original ratings')
    need(v.Minimum.iloc[0]=='3' and v.Maximum.iloc[0]=='4','Original-variable inventory range differs')
    need('Expanded' in b['Transfer eligibility'].iloc[0] and 'excluded from the primary Strict' in b['Transfer eligibility'].iloc[0],'Performance eligibility differs; do not broaden Strict scope')
    return {'Source_Variable':'PerformanceRating','Corrected_Column':TARGET,'Mapping':{'3':0,'4':1},'Exact_Recorded_Transformation':RULE,'Scope':'IBM Expanded construct-relaxed sensitivity only; Strict unchanged','Authority_Rows':[{'Record':'SCALE','Row':a.iloc[0].to_dict()},{'Record':'DICTIONARY','Row':b.iloc[0].to_dict()},{'Record':'EXPANDED_FEATURES','Row':c.iloc[0].to_dict()},{'Record':'VARIABLE_INVENTORY','Row':v.iloc[0].to_dict()}]}

def rebuild(master,ratings,strict):
    """Pure, testable rebuilding logic. Inputs must first pass recorded-hash checks."""
    for name,t in [('IBM transfer master',master),('original IBM ratings',ratings),('IBM Strict transfer',strict)]:clean_ids(t,name)
    need(TARGET in master and 'PerformanceRating' in ratings,'Required performance columns absent')
    need(TARGET not in strict,'Strict unexpectedly contains Performance_Common; stop rather than change its scope')
    need(len(master)==1470 and len(ratings)==1470 and len(strict)==1470,'Expected all 1470 verified IBM employees')
    need(set(master[KEY])==set(ratings[KEY])==set(strict[KEY]),'Unmatched/extra transfer, rating or Strict employees')
    need(ratings.PerformanceRating.isin(['3','4']).all(),'Missing or unexpected original PerformanceRating; allowed original values are exactly 3 and 4')
    need(ratings.PerformanceRating.value_counts().to_dict()=={'3':1244,'4':226},'Original rating frequency differs from the recorded 1244/226 employees')
    source_columns=[KEY,'PerformanceRating','Age','MonthlyIncome','MaritalStatus','Attrition']
    need(set(source_columns)<=set(ratings),'Missing original identity/target cross-check columns')
    # The only alignment operation is an explicit identifier join, independent
    # of the order in which either original CSV happens to be stored.
    joined=master[[KEY]].merge(ratings[source_columns],on=KEY,how='left',sort=False,validate='one_to_one',indicator=True)
    need(len(joined)==len(master) and joined['_merge'].eq('both').all(),'Not every transfer employee has exactly one original rating')
    need(joined[KEY].tolist()==master[KEY].tolist(),'Identifier join changed the transfer row order')
    for original,transfer in [('Age','Age'),('MonthlyIncome','MonthlyIncome'),('MaritalStatus','Marital_Status'),('Attrition','Attrition')]:
        need(joined[original].tolist()==master[transfer].tolist(),'Row_ID-linked identity/target check failed: '+original)
    shared=[c for c in strict.columns if c!=KEY]
    need(set(shared)<=set(master),'Strict has unregistered columns absent from the master')
    aligned=strict.merge(master[[KEY]+shared],on=KEY,how='left',validate='one_to_one',suffixes=('_Strict','_Master'),indicator=True)
    need(aligned['_merge'].eq('both').all(),'Unmatched Strict/master IDs')
    for col in shared:need(aligned[col+'_Strict'].tolist()==aligned[col+'_Master'].tolist(),'Unchanged Strict/master common field differs: '+col)
    corrected=master.copy(deep=True)
    # Float-style strings retain the original 1.0 tokens for rating 4 employees.
    # No other cell is converted, rounded, normalized or reparsed for export.
    ratings_by_id=ratings.set_index(KEY).PerformanceRating
    corrected[TARGET]=corrected[KEY].map(ratings_by_id.map({'3':'0.0','4':'1.0'})).astype(object)
    need(corrected[TARGET].notna().all() and set(corrected[TARGET])=={'0.0','1.0'},'Incomplete or unexpected corrected values')
    untouched=[c for c in master.columns if c!=TARGET]
    need(corrected.columns.tolist()==master.columns.tolist() and corrected[untouched].equals(master[untouched]),'An ID, target, other predictor or column order changed')
    # Re-index on Row_ID for the independent row-wise postcondition, not position.
    left=corrected.set_index(KEY)[TARGET];right=ratings.set_index(KEY).PerformanceRating.map({'3':'0.0','4':'1.0'}).astype(object)
    need(left.equals(right.reindex(left.index).rename(TARGET)),'Every-row mapped rating check failed')
    old=pd.to_numeric(master[TARGET],errors='coerce');new=corrected[TARGET].map(float)
    need(old.notna().all() and old.isin([2/3,1.0]).all(),'Unexpected original Performance_Common values')
    numeric_changed=old.ne(new);lexical_changed=master[TARGET].ne(corrected[TARGET])
    need(int(numeric_changed.sum())==1244 and int(lexical_changed.sum())==1244,'Expected exactly the 1244 rating-3 rows to change')
    audit=pd.DataFrame({KEY:master[KEY],'Original_PerformanceRating':master[KEY].map(ratings_by_id),'Original_Performance_Common':master[TARGET],'Corrected_Performance_Common':corrected[TARGET],'Numeric_Value_Changed':numeric_changed,'Mapping_Verified':True})
    columns=pd.DataFrame([{'Column':c,'Allowed_To_Change':c==TARGET,'Exact_String_Cell_Differences':int(master[c].ne(corrected[c]).sum()),'Check':'PASS' if c==TARGET or master[c].equals(corrected[c]) else 'FAIL'} for c in master.columns])
    return corrected,audit,columns

def preflight(config):
    package=Path(config['APPROVED_STEP3_PACKAGE_DIR']).resolve();specs=config['RECORDED_INPUTS'];paths={};hashes={}
    register_path=package/specs['HASH_REGISTER']['Relative_Path']
    need(register_path.is_file() and digest(register_path)==specs['HASH_REGISTER']['SHA256'],'Recorded Step3 hash-register identity missing/changed: '+str(register_path))
    register=load_csv(register_path)
    for key,spec in specs.items():
        p=(package/spec['Relative_Path']).resolve();need(p.is_relative_to(package),'Unsafe recorded Step3 path')
        need(p.is_file() and digest(p)==spec['SHA256'],'Missing/changed exact recorded source: '+str(p))
        if key!='HASH_REGISTER':
            r=register[register.Relative_Path.eq(spec['Relative_Path'])]
            need(len(r)==1 and r.SHA256.iloc[0]==spec['SHA256'],'Recorded hash register does not uniquely bind '+key)
        paths[key]=p;hashes[str(p)]=spec['SHA256']
    manifest=load_csv(paths['INPUT_MANIFEST'])
    for key,spec in specs.items():
        if key in ['HASH_REGISTER','INPUT_MANIFEST']:continue # neither manifest self-hash is inferred
        r=manifest[manifest.Relative_Path.eq(spec['Relative_Path'])]
        need(len(r)==1 and r.SHA256.iloc[0]==spec['SHA256'],'Original input-manifest lineage differs: '+key)
    tables={k:load_csv(p) for k,p in paths.items() if k not in ['HASH_REGISTER','INPUT_MANIFEST']}
    authority=mapping_authority(tables)
    corrected,audit,columns=rebuild(tables['IBM_MASTER'],tables['RATINGS'],tables['IBM_STRICT'])
    for key in ['RATINGS','IBM_MASTER','IBM_STRICT','HR_MASTER','HR_STRICT']:
        r=manifest[manifest.Relative_Path.eq(specs[key]['Relative_Path'])].iloc[0]
        need(int(r.Rows)==len(tables[key]) and int(r.Columns)==len(tables[key].columns),'Recorded input dimensions differ: '+key)
    for p,h in hashes.items():need(digest(p)==h,'Source changed during preflight: '+p)
    print('MAPPING_AUTHORITY PASS: PerformanceRating 3 -> 0; 4 -> 1 (three agreeing recorded mapping files).',flush=True)
    print('ORIGINAL_RATINGS PASS: 1470 verified employees; 1244 rating 3; 226 rating 4.',flush=True)
    print('ROW_ID_JOIN PASS: one-to-one; no unmatched IDs; identity fields and all targets agree.',flush=True)
    print('ONLY_PERFORMANCE_COMMON_CHANGED PASS: 1244 changed cells; every other cell unchanged.',flush=True)
    return paths,hashes,tables,authority,corrected,audit,columns

def correct(config,source_path):
    source_path=Path(source_path);need(digest(source_path)==config['CORRECTION_SOURCE_SHA256'],'Correction code identity differs')
    paths,hashes,tables,authority,corrected,audit,columns=preflight(config)
    root=Path(config['OUTPUT_ROOT']).resolve();package=Path(config['APPROVED_STEP3_PACKAGE_DIR']).resolve();step4=Path(config['STEP4_PROJECT_DIR']).resolve()
    need(not root.is_relative_to(package) and not root.is_relative_to(step4),'Output must be outside the approved Step3 package AND Step4 project')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');out=root/('IBM_PERFORMANCE_CORRECTION_'+stamp+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(source_path,out/'Executed_Correction_Source.py');save(out/'Correction_Configuration.json',config)
    ev=out/'Evidence';ev.mkdir()
    for key in ['HASH_REGISTER','INPUT_MANIFEST','SCALE','DICTIONARY','EXPANDED_FEATURES','VARIABLE_INVENTORY','STRICT_FEATURES','CONFIG_DEFINITIONS']:shutil.copyfile(paths[key],ev/paths[key].name)
    save(out/'Verified_Mapping_Authority.json',authority);save(out/'Original_Input_Identities.json',hashes)
    master_name='IBM_Transfer_Master_PerformanceCorrected_v1.csv';expanded_name='IBM_Expanded_Transfer_Source_PerformanceCorrected_v1.csv'
    payload=csv_bytes(corrected);put(out/master_name,payload);put(out/expanded_name,payload)
    frame(out/'IBM_Performance_Row_Audit.csv',audit);frame(out/'IBM_Column_Change_Verification.csv',columns)
    verification=[]
    for name in [master_name,expanded_name]:
        reread=load_csv(out/name);need(reread.equals(corrected),'Exported CSV round-trip differs: '+name)
        fields=[c for c in corrected.columns if c!=TARGET];need(reread[fields].equals(tables['IBM_MASTER'][fields]),'Non-performance export cells changed')
        byid=reread.set_index(KEY)[TARGET];expected=tables['RATINGS'].set_index(KEY).PerformanceRating.map({'3':'0.0','4':'1.0'}).astype(object).rename(TARGET)
        need(byid.equals(expected.reindex(byid.index)),'Round-trip row-wise mapping differs')
        verification.append({'Check_ID':'EVERY_ROW_MAPPING_AND_UNCHANGED_FIELDS','Artifact':name,'Rows_Verified':len(reread),'Status':'PASS','Details':'One-to-one Row_ID join; every rating maps exactly; all non-performance cell strings, targets, identifiers, column order and transfer row order preserved.'})
    need(digest(out/master_name)==digest(out/expanded_name),'Expanded derivative differs from corrected master')
    # An explicit effective transfer manifest supplements the old Step3 records.
    # The original package has one Expanded-capable master, not a separately named
    # IBM Expanded CSV. The new Expanded file is an explicit identical derivative.
    manifest_rows=[]
    for role,key,new_name in [('IBM_TRANSFER_MASTER','IBM_MASTER',master_name),('IBM_EXPANDED_TRANSFER','IBM_MASTER',expanded_name),('IBM_STRICT_TRANSFER','IBM_STRICT',None),('HR_TRANSFER_MASTER','HR_MASTER',None),('HR_EXPANDED_TRANSFER','HR_MASTER',None),('HR_STRICT_TRANSFER','HR_STRICT',None)]:
        p=out/new_name if new_name else paths[key];original=paths[key];t=corrected if new_name else tables[key]
        manifest_rows.append({'Role':role,'Effective_Path':str(p),'SHA256':digest(p),'Rows':len(t),'Columns':len(t.columns),'Original_Path':str(original),'Original_Recorded_SHA256':hashes[str(original)],'Change':'Performance_Common only, by original PerformanceRating joined on Row_ID' if new_name else 'UNCHANGED_REFERENCE','Version':'STEP5_PERFORMANCE_CORRECTION_v1','Scope_Note':'Full transfer-source schema retained for audit; feature selection/compensation ranking remain separately governed Step5 operations.'})
    frame(out/'Step5_Transfer_Input_Manifest_v1.csv',pd.DataFrame(manifest_rows))
    frame(out/'Step5_Performance_Correction_Lineage_v1.csv',pd.DataFrame([r for r in manifest_rows if r['Change']!='UNCHANGED_REFERENCE']))
    frame(out/'Step5_Change_and_Deviation_Supplement_v1.csv',pd.DataFrame([{'Event_UTC':datetime.now(timezone.utc).isoformat(),'Change_ID':'IBM_PERFORMANCE_MAPPING_IMPLEMENTATION_CORRECTION_v1','Column':TARGET,'Recorded_Rule':RULE,'Join_Key':KEY,'Rows_Verified':1470,'Cells_Changed':1244,'Step3_Originals_Preserved':True,'Step4_Internal_Datasets_Modified':False,'Models_Retrained':False,'Scope':'Correct existing frozen mapping for IBM Expanded sensitivity only; Strict/HR sources unchanged.','Approval_Claim':'No new supervisor/governance approval claimed; implementation correction requested by researcher.'}]))
    for p,h in hashes.items():need(digest(p)==h,'Original source changed during correction: '+p)
    need(columns.loc[columns.Column.ne(TARGET),'Exact_String_Cell_Differences'].eq(0).all(),'Other-column difference detected')
    verification.extend([{'Check_ID':key,'Artifact':'ALL','Rows_Verified':1470,'Status':'PASS','Details':detail} for key,detail in [('MAPPING_AUTHORITY','Three full-hash-bound mapping records agree; original variable inventory identifies raw original PerformanceRating.'),('NO_POSITIONAL_ALIGNMENT','Matched all 1470 original ratings by unique Row_ID; source ordering is irrelevant.'),('ONLY_TARGET_COLUMN_CHANGED','1244 numeric and lexical Performance_Common values changed; no other cell changed.'),('STRICT_AND_HR_UNCHANGED','Strict and HR source hashes were checked before and after; no copies were modified.'),('ORIGINAL_SOURCE_HASHES_UNCHANGED','All recorded source, manifest and mapping files still match their initial full SHA-256 values.'),('MASTER_EXPANDED_IDENTICAL','Expanded is an explicit byte-identical derivative of the corrected transfer master; no missing original Expanded CSV is invented.')]])
    frame(out/'Step5_Performance_Correction_Verification.csv',pd.DataFrame(verification))
    result={'Status':'COMPLETE_VERIFIED_PERFORMANCE_CORRECTION','Scope':'IBM transfer master/Expanded performance mapping only','Output_Folder':str(out),'Mapping':{'3':0,'4':1},'Original_Rating_File':str(paths['RATINGS']),'Original_Rating_File_SHA256':hashes[str(paths['RATINGS'])],'Row_ID_Join':'ONE_TO_ONE_ALL_1470_MATCHED','Verified_Rows':1470,'Changed_Cells':1244,'Changed_Column':TARGET,'All_Other_Predictors_Targets_IDs_And_Order_Unchanged':True,'Original_Input_SHA256':hashes,'Corrected_Master':str(out/master_name),'Corrected_Master_SHA256':digest(out/master_name),'Corrected_Expanded':str(out/expanded_name),'Corrected_Expanded_SHA256':digest(out/expanded_name),'Original_Expanded_Representation':'IBM_Transfer_Source.csv is the registered master used for Expanded; no separately registered IBM Expanded CSV existed. New Expanded is an explicit identical derivative.','Internal_Ratings_Source_Read_Only':True,'Step4_Internal_Datasets_Modified':False,'Any_Model_Fitting':False,'Compensation_Transformation_Performed':False,'Step5_Training_Approved':False,'Researcher_Decisions_Changed':False,'Runtime':{'Python':platform.python_version(),'pandas':pd.__version__},'Executed_Source_SHA256':digest(source_path),'Hash_Interpretation':'Original hashes are retained from recorded Step3 evidence. New derivative hashes identify corrected bytes, not historical approval.'}
    save(out/'Step5_Performance_Correction_Evidence.json',result)
    html='<!doctype html><html><meta charset="utf-8"><title>IBM performance mapping correction</title><style>body{font:16px/1.6 system-ui;max-width:1100px;margin:35px auto}table{border-collapse:collapse;display:block;overflow:auto;font-size:13px}td,th{border:1px solid #bbc;padding:9px}</style><h1>IBM Performance_Common correction</h1><p>Recorded mapping verified: original PerformanceRating 3 → 0, 4 → 1. All 1470 employees aligned using unique Row_ID. Exactly 1244 cells changed. Every other predictor, target, identifier and row/column order is unchanged. Strict, HR and Step4 internal files are preserved. No model fitting or compensation transformation occurred.</p><p>Corrected master and Expanded source are identical full-schema derivatives. Step5 still must select approved constructs and implement source-training-only compensation ranking; this correction alone does not approve transfer training.</p>'+pd.DataFrame(verification).to_html(index=False,escape=True)+'<h2>Column-by-column comparison</h2>'+columns.to_html(index=False,escape=True)
    put(out/'Correction_Report.html',html.encode('utf-8'))
    inventory=pd.DataFrame([{'File':p.relative_to(out).as_posix(),'SHA256':digest(p),'Bytes':p.stat().st_size,'Hash_Basis':'NEW_DERIVATIVE_OR_BYTE_IDENTICAL_EVIDENCE_COPY'} for p in sorted(out.rglob('*')) if p.is_file()])
    frame(out/'Step5_Correction_Artifact_Inventory.csv',inventory)
    frame(out/'Step5_Correction_Hashes.csv',pd.DataFrame([{'File':p.relative_to(out).as_posix(),'SHA256':digest(p)} for p in sorted(out.rglob('*')) if p.is_file()]))
    save(out/'Correction_Seal.json',{'Status':result['Status'],'Files':{p.relative_to(out).as_posix():digest(p) for p in sorted(out.rglob('*')) if p.is_file()},'Hash_Coverage':'All new files before this seal; hash list identity is included without circular self-hashing. Original manifest/hash lists remain unchanged.'})
    print('CORRECTION:',result['Status']);print('OUTPUT FOLDER:',out);print('CORRECTED MASTER:',out/master_name);print('CORRECTED EXPANDED:',out/expanded_name);print('No Step4 data was written; no models were retrained.')
    return out,result
