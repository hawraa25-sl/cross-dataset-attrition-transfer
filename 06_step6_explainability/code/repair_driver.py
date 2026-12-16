"""Readback11 prior full-source units, execute ONLY two TP units, merge coverage."""
import csv,io,json,hashlib,sys,types
from pathlib import Path

OLD_RUN='/content/drive/MyDrive/Step6_Project/10_explanations/S6_FINAL_FULL_SOURCE_20261204T210615283813Z_04ef25b5'
COVERAGE_REL='reports/COVERAGE_20261204T213521010722Z_3117bfd5/Full_Source_Coverage_13_Distinct_Units.csv'
COVERAGE_SHA='71de47a79c9b9e08e0bdb7e3fc265ee0aa2b87e761a12120fcf94affd74adc90'
TARGETS=['CB01_TP','LG01_TP']

def load_sources(sources):
    for name in ['batch_common','runtime_support','full_controller']:
        module=types.ModuleType(name);sys.modules[name]=module;exec(compile(sources[name+'.py'],'<'+name+' bound repair source>','exec'),module.__dict__)
    return sys.modules['batch_common'],sys.modules['full_controller']

def prior11(context):
    common=context['Old_Common'];controller=context['Old_Controller'];run=context['Old_Run'];mat=controller.matrix(run);rows=[]
    common.integrity(run)
    for row in context['Old_Coverage']:
        if row['Procedure'] in TARGETS:continue
        u=mat[row['Procedure']];old=controller.recover(run,u);common.need(old is not None,'Previously verified unit no longer verifies: '+row['Unit']);r,pin,category,cp=old
        common.need(pin['Path']==row['Receipt_Path'] and pin['SHA256']==row['Receipt_SHA256'],'Previously verified receipt identity changed: '+row['Unit'])
        rows.append({'Unit':r['Unit'],'Procedure':u['Proc'],'Status':'VERIFIED','Coverage_Category':'PREVIOUSLY_VERIFIED_FULL_SOURCE_READBACK','External_N':r['External_N'],'Background_N':r['Background_N'],'Max_Reconstruction_Error':r['Max_Reconstruction_Error'],'Receipt_Path':pin['Path'],'Receipt_SHA256':pin['SHA256'],'Output_Path':str(Path(pin['Path']).parent),'Reason':''})
    common.need(len(rows)==11 and len({r['Unit'] for r in rows})==11,'Expected11 prior verified full-source units');return rows

def initialize(root,freeze,sources,original_hashes):
    root=Path(root);oldrun=Path(OLD_RUN);original={}
    for name,expected in original_hashes.items():
        p=oldrun/'code'/name;raw=p.read_bytes();observed=hashlib.sha256(raw).hexdigest()
        if observed!=expected:raise ValueError('Original code identity mismatch: '+str(p)+' expected '+expected+' observed '+observed)
        original[name]=raw.decode('utf-8')
    common,oldcontroller=load_sources(original);common.integrity(oldrun);common.checked({'Path':str(oldrun/COVERAGE_REL),'SHA256':COVERAGE_SHA});oldrows=list(csv.DictReader((oldrun/COVERAGE_REL).open(encoding='utf-8-sig',newline='')))
    common.need(len(oldrows)==13 and {r['Procedure'] for r in oldrows if r['Status']=='FAILED'}==set(TARGETS) and sum(r['Status']=='VERIFIED' for r in oldrows)==11,'Original coverage differs from reported11 verified/two failed TP units')
    warnings=[];oldcontroller.event=lambda *args,**kwargs:warnings.append({'Args':[str(v) for v in args],'Kwargs':kwargs}) # NO writes to any original run, including invalid-checkpoint logs.
    context={'Old_Common':common,'Old_Controller':oldcontroller,'Old_Run':oldrun,'Old_Coverage':oldrows,'Original_Warnings':warnings};preserved=prior11(context)
    newcommon,controller=load_sources(sources);run=controller.start(root,freeze,[],sources);binding=controller.bind(run);newcommon.need(binding['Status']=='PASS','Repair input binding failed: '+str(binding.get('Issues')))
    oldmat=oldcontroller.matrix(oldrun);newmat=controller.matrix(run)
    for p in oldmat:newcommon.need(oldcommon_equal(common,oldmat[p]['Selected_Request'],newmat[p]['Selected_Request']) and oldmat[p]['Model']==newmat[p]['Model'],'Frozen/saved state registration changed: '+p)
    context.update(Common=newcommon,Controller=controller,Run=run,Preserved=preserved)
    newcommon.put(run/'reports/Repair_Scope.json',{'Status':'BOUND','Execute_Only':TARGETS,'Original_Run':str(oldrun),'Original_Coverage':{'Path':str(oldrun/COVERAGE_REL),'SHA256':COVERAGE_SHA},'Preserved_Verified_Full_Source':11,'Original_Nine_Base_Requirement':'PASS_BY_INDEPENDENT_READBACK','Original_Code_Hashes':original_hashes,'Explanation_Method_Changed':False,'Tolerances_Changed':False,'Frozen_Files_Changed':False,'Old_Run_Writes':False,'Scope':'TP reference identity reconciliation against hash-bound fitting evidence; no model or reference mutation'})
    newcommon.put(run/'reports/Preserved11_Readback.json',{'Status':'PASS','Units':preserved,'Original_Warnings':warnings})
    print('PRESERVED11 READBACK: PASS. Only CB01_TP and LG01_TP will execute.\nNEW TP REPAIR RUN:',run,flush=True);return context

def oldcommon_equal(common,a,b):return common.jb(a)==common.jb(b)

def execute(context):
    common=context['Common'];controller=context['Controller'];run=context['Run'];prior11(context);env=controller.setup_environment(run);guard=run/'reports/Fitting_Guard_SelfTest.json';ready=env['Status']=='PASS' and guard.is_file() and common.read(guard)['Status']=='PASS';common.need(ready,'Exact environment/fitting guard not PASS; no TP explanations executed')
    results={}
    for proc in TARGETS:
        results[proc]=controller.execute_one(run,proc)
        if results[proc]['Status']=='VERIFIED':
            path=Path(results[proc]['Receipt']['Path']).parent/'TP_Reference_Identity_Verification.json';report=common.read(path);common.need(report['Status']=='PASS' and report['Saved_Percentiles_Exact'] is True,'TP reference verification not PASS')
            print(proc,'REFERENCE PROVENANCE PASS; saved percentiles exact; original metadata preserved.',flush=True)
        else:print(proc,'FAILED; saved diagnostics:',results[proc].get('Diagnostic_Folder'),flush=True)
    common.put(run/'reports'/('TP_Execution_'+controller.stamp()+'.json'),{'Results':results,'Only_Two_TP_Units_Attempted':True,'Study_Model_Fits':0});return results

def finalize(context):
    common=context['Common'];controller=context['Controller'];run=context['Run'];rows=prior11(context);mat=controller.matrix(run)
    for proc in TARGETS:
        u=mat[proc];row={'Unit':u['UID'],'Procedure':proc,'Status':'FAILED','Coverage_Category':'FAILED','External_N':'','Background_N':'','Max_Reconstruction_Error':'','Receipt_Path':'','Receipt_SHA256':'','Output_Path':'','Reason':''}
        try:
            recovered=controller.recover(run,u);common.need(recovered is not None,'No fully verified repair checkpoint');r,pin,category,cp=recovered;folder=Path(pin['Path']).parent;proof=common.read(folder/'TP_Reference_Identity_Verification.json');common.need(proof['Status']=='PASS' and proof['Saved_Percentiles_Exact'] is True and proof['Substantive_Reference_Identities_Verified'] is True,'TP provenance not verified')
            row.update(Status='VERIFIED',Coverage_Category=category,External_N=r['External_N'],Background_N=r['Background_N'],Max_Reconstruction_Error=r['Max_Reconstruction_Error'],Receipt_Path=pin['Path'],Receipt_SHA256=pin['SHA256'],Output_Path=str(folder))
        except Exception as ex:row['Reason']=str(ex)
        rows.append(row)
    common.need(len(rows)==len({r['Unit'] for r in rows})==13,'Duplicate/missing full-source unit');outer_rows=[];outer={'Status':'NOT VERIFIED','Distinct_Verified':0};outerpin=None
    try:outer_rows,outer,outerpin=controller.verify_prior_outer(run)
    except Exception as ex:outer={'Status':'FAIL','Distinct_Verified':0,'Reason':str(ex)}
    full=sum(r['Status']=='VERIFIED' for r in rows);complete=full==13 and outer['Status']=='PASS' and outer['Distinct_Verified']==135;report=run/'reports'/('TP_REPAIR_COVERAGE_'+controller.stamp());report.mkdir();csvpath=report/'Full_Source_13_Combined_Coverage.csv';controller.table(csvpath,rows)
    overall=[{'Unit':r['Unit'],'Procedure':r['Procedure'],'Scope':'FULL_SOURCE','Status':r['Status'],'Receipt_Path':r['Receipt_Path'],'Receipt_SHA256':r['Receipt_SHA256']} for r in rows]+[{k:r[k] for k in ['Unit','Procedure','Scope','Status','Receipt_Path','Receipt_SHA256']} for r in outer_rows];common.need(len(overall)==len({r['Unit'] for r in overall}),'Duplicate unit in combined scope');overallpath=report/'Overall_Explanation_Coverage.csv';controller.table(overallpath,overall)
    counts={k:sum(r['Coverage_Category']==k for r in rows) for k in sorted({r['Coverage_Category'] for r in rows})};receipt=report/('TP_Repair_Completion_Receipt.json' if complete else 'TP_Repair_Incomplete_Receipt.json');result={'Status':'EXPLANATION_GENERATION_COMPLETE_148_OF_148' if complete else 'EXPLANATION_GENERATION_INCOMPLETE','Explanation_Generation_Complete':complete,'Step6_Overall':'OPEN','Run_ID':run.name,'Run_Folder':str(run),'Coverage_Report_Folder':str(report),'Receipt_Path':str(receipt),'Full_Source_Verified':full,'Outer_Verified':outer['Distinct_Verified'],'Overall_Verified':full+outer['Distinct_Verified'],'Expected_Overall':148,'Coverage_Categories':counts,'Full_Source_Coverage':common.file_pin(csvpath),'Coverage_CSV_SHA256':common.sha(csvpath),'Overall_Coverage':common.file_pin(overallpath),'Original_Coverage':{'Path':str(context['Old_Run']/COVERAGE_REL),'SHA256':COVERAGE_SHA},'Outer_Readback':outer,'Outer_Readback_Receipt':outerpin,'Full_Source11_Recomputed':False,'Outer135_Recomputed':False,'Executed_Procedures_Only':TARGETS,'Frozen_Files_Changed':False,'Study_Model_Fits':0,'TP_Disclosure':'Exact saved complete-domain unlabelled compensation percentiles; includes target covariates; no employee outcomes used. Expected percentiles were independently checked against COMPLETE registered references, never fitted from explanation batches or substituted into the saved model.','Stability_Metrics':'NOT RUN','Figures':'NOT RUN','Reliability_Tiers':'NOT ASSIGNED','Local_Cases':'NOT RUN','Domain_Classifier':'NOT RUN'}
    common.put(receipt,result);print('FULL-SOURCE:',full,'/13; OUTER:',outer['Distinct_Verified'],'/135; GENERATION COMPLETE:',complete,'; STEP6 OVERALL: OPEN\nRUN:',run,'\nCOVERAGE REPORT:',report,'\nRECEIPT:',receipt,'\nCOVERAGE CSV SHA256:',common.sha(csvpath),flush=True);return rows,result
