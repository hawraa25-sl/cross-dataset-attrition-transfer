"""Read-only matched-P01 receipt checks. Never loads or explains a Strict model."""
from batch_common import *
def compare_p01_background(reference,parents,held,background):
    q=selected_request(obj(reference['Request_Pin']));m=reference['Model'];need(q['Unit_ID']==m['Fitting_Unit_ID'] and q['Procedure_ID']=='P01' and q['Configuration']=='STRICT','Matched P01 request/scope differs')
    need(q['Component']['Model']['Path']==m['Model_Path'] and q['Component']['Model']['SHA256']==m['Model_Recorded_SHA256'],'Matched P01 saved model identity differs')
    p01parent,p01held=memberships(q);metadata=obj(q['Component']['Metadata']);metadata=metadata.get('Meta',metadata);need(metadata['Parent_IDs']==p01parent,'P01 recorded fitted membership differs')
    r=obj(reference['Receipt_Pin']);need(r['Status']=='VERIFIED' and r['Verified_Outputs'] is True and r['Unit']==m['Fitting_Unit_ID'] and r['Frozen_Receipt_SHA256']==RECEIPT_SHA,'P01 receipt is not the exact verified frozen unit')
    need(r['Model_Container']==q['Component']['Model'] and r['Prediction_Check']==r['Family_Method_Check']==r['State_Preservation']=='PASS','P01 model/check binding differs')
    root=Path(reference['Receipt_Pin']['Path']).parent
    for p in r['Outputs']:
        f=(root/p['File']).resolve();need(f.is_relative_to(root.resolve()),'Unsafe P01 output path');checked({'Path':str(f),'SHA256':p['SHA256']})
    need(sha(root/'Fitted_State_BEFORE.json')==r['State_BEFORE_SHA256']==r['State_AFTER_SHA256']==sha(root/'Fitted_State_AFTER.json'),'P01 fitted-state record mismatch')
    shared_receipt=obj(r['Shared_Receipt']);need(shared_receipt['Status']=='PASS','P01 shared membership receipt not PASS');members=obj(shared_receipt['Memberships']);checked(shared_receipt['Background_ID_File']);saved=members['Per_Unit']['P01']
    need(saved['Source_Training']==p01parent and saved['Source_Held_Out']==p01held and r['Background_ID_Order_SHA256']==digest(jb(members['Background'])),'P01 membership/background evidence differs')
    return comparison_record(m['Fitting_Unit_ID'],reference['Receipt_Pin'],p01parent,p01held,members['Background'],parents,held,background)

def comparison_record(p01unit,receiptpin,p01parent,p01held,p01bg,parents,held,background):
    """Pure comparison after reference identities have been verified above."""
    same_training=set(parents)==set(p01parent);same_held=set(held)==set(p01held);same=same_training and same_held;set_equal=set(background)==set(p01bg);order_equal=background==p01bg
    status='MATCH' if same and set_equal and order_equal else 'DIFFERENT_WITH_IDENTICAL_MEMBERSHIPS' if same else 'NOT_COMPARABLE_MEMBERSHIPS_DIFFER'
    return {'Status':status,'P01_Unit':p01unit,'P01_Receipt':receiptpin,'Training_Memberships_Identical':same_training,'Heldout_Memberships_Identical':same_held,'Background_ID_Sets_Equal':set_equal,'Background_ID_Order_Equal':order_equal,'P02_Background_ID_SHA256':digest(jb(background)),'P01_Background_ID_SHA256':digest(jb(p01bg)),'Only_In_P02_Background':sorted(set(background)-set(p01bg)),'Only_In_P01_Background':sorted(set(p01bg)-set(background)),'Interpretation':'Equality required when both memberships match; different memberships are reported as not comparable, never silently treated as equal','P01_Explanation_Recomputed':False,'Strict_Outputs_Modified':False}
