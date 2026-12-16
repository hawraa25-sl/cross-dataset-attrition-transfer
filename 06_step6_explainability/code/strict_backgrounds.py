"""Read-only matched P03/CB03 evidence verification; no Strict inference/explanations."""
from batch_common import *
def comparison_record(proc,uid,pin,oldtrain,oldheld,oldbg,train,held,bg):
    same_t=set(oldtrain)==set(train);same_h=set(oldheld)==set(held);same=same_t and same_h;equal_set=set(oldbg)==set(bg);equal_order=oldbg==bg
    return {'Status':'MATCH' if same and equal_set and equal_order else 'DIFFERENT_WITH_IDENTICAL_MEMBERSHIPS' if same else 'NOT_COMPARABLE_MEMBERSHIPS_DIFFER','Strict_Procedure':proc,'Strict_Unit':uid,'Strict_Receipt':pin,'Training_Memberships_Identical':same_t,'Heldout_Memberships_Identical':same_h,'Background_Sets_Equal':equal_set,'Background_Order_Equal':equal_order,'Expanded_Background_SHA256':digest(jb(bg)),'Strict_Background_SHA256':digest(jb(oldbg)),'Only_In_Expanded':sorted(set(bg)-set(oldbg)),'Only_In_Strict':sorted(set(oldbg)-set(bg)),'Strict_Explanation_Recomputed':False}
def compare_strict_backgrounds(references,parents,held,bg):
    need(set(references)=={'P03','CB03'},'Both matched Strict references required');out={}
    for proc,ref in references.items():
        m=ref['Model'];q=selected_request(obj(ref['Request_Pin']));need(q['Unit_ID']==m['Fitting_Unit_ID'] and q['Procedure_ID']==proc and q['Configuration']=='STRICT','Wrong Strict reference')
        train,hold=memberships(q);meta=obj(q['Component']['Metadata']);meta=meta.get('Meta',meta);need((meta['Parent_IDs'] if q['Kind']=='LR' else meta['Source_IDs'])==train,'Strict fitted membership differs')
        r=obj(ref['Receipt_Pin']);need(r['Unit']==m['Fitting_Unit_ID'] and r['Status']=='VERIFIED' and r['Frozen_Receipt_SHA256']==RECEIPT_SHA and r['Model_Container']==q['Component']['Model'],'Strict receipt/model/freeze mismatch');need(r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS','Strict checks not PASS')
        folder=Path(ref['Receipt_Pin']['Path']).parent
        for f in r['Outputs']:
            p=(folder/f['File']).resolve();need(p.is_relative_to(folder.resolve()),'Unsafe Strict output path');checked({'Path':str(p),'SHA256':f['SHA256']})
        need(sha(folder/'Fitted_State_BEFORE.json')==r['State_BEFORE_SHA256']==r['State_AFTER_SHA256']==sha(folder/'Fitted_State_AFTER.json'),'Strict fitted-state evidence differs')
        shared_receipt=obj(r['Shared_Receipt']);need(shared_receipt['Status']=='PASS','Strict shared receipt not PASS');members=obj(shared_receipt['Memberships']);checked(shared_receipt['Background_ID_File']);own=members['Per_Unit'][proc];need(own['Source_Training']==train and own['Source_Held_Out']==hold and r['Background_ID_Order_SHA256']==digest(jb(members['Background'])),'Strict membership/background identity mismatch')
        out[proc]=comparison_record(proc,m['Fitting_Unit_ID'],ref['Receipt_Pin'],train,hold,members['Background'],parents,held,bg)
    return out
