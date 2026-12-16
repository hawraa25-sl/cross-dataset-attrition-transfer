"""TP provenance reconciliation; no fitting or transformer/state mutation."""
import csv,io,json
from batch_common import *

class TPReferenceMismatch(ValueError):
    def __init__(self,message,report):super().__init__(message);self.report=report

def verify_tp_references(rank,q,p4):
    import numpy as np,pandas as pd
    report={'Status':'FAIL','Unit':q['Unit_ID'],'Check':'SAVED_TP_REFERENCE_PROVENANCE','Model':q['Component']['Model'],'Original_Fitting_Receipt':q['Fitting_Receipt'],'Registered_Implementation':q['P4']['Implementation'],'Domains':{},'Transformer_Modified':False,'Refitting':False,'Explanation_Batch_Ranking':False,'Verification_Uses_Complete_Registered_Unlabelled_References':True}
    def require(ok,message):
        if not ok:raise TPReferenceMismatch(message,report)
    def identity(pin):
        require(isinstance(pin,dict) and isinstance(pin.get('Path'),str) and isinstance(pin.get('SHA256'),str),'TP reference lacks exact Path/SHA256')
        require(len(pin['SHA256'])==64 and all(c in '0123456789abcdef' for c in pin['SHA256']),'Invalid TP reference hash')
        return {'Path':pin['Path'],'SHA256':pin['SHA256']}
    try:
        checked(q['Component']['Model']);checked(q['P4']['Implementation']);fit=obj(q['Fitting_Receipt']);historical=fit['Binding']['P4_References'];saved=rank.reference_pins;registered=q['P4']['Registered_References'];before=jb(rank.state())
        require(fit['Unit']['Unit_ID']==q['Unit_ID'] and fit['Unit']['Compensation']=='TRANSDUCTIVE_PERCENTILE','Wrong historical TP fitting unit')
        require(identity(fit['Model'])==identity(q['Component']['Model']),'Historical fitting record model identity differs')
        require(set(saved)==set(registered)==set(historical)=={'HR','IBM'},'TP reference domain coverage differs')
        maps=[];pairs_by_domain={}
        for domain in ['HR','IBM']:
            si,ri,hi=identity(saved[domain]),identity(registered[domain]),identity(historical[domain]);domain_report={'Saved_Reference':saved[domain],'Request_Reference':registered[domain],'Historical_Fitting_Reference':historical[domain],'Saved_Metadata_Keys':sorted(saved[domain]),'Request_Metadata_Keys':sorted(registered[domain]),'Status':'FAIL'};report['Domains'][domain]=domain_report
            require(si==ri==hi,'TP Path/SHA256 mismatch for '+domain+'; no unrecorded relocation or different file accepted')
            # Optional metadata is not discarded: common fields must agree, and
            # counts/pair hashes are independently checked against the live file.
            for key in set(saved[domain])&set(historical[domain]):require(saved[domain][key]==historical[domain][key],'Saved/historical reference metadata differs: '+domain+'/'+key)
            for key in set(registered[domain])&set(historical[domain]):require(registered[domain][key]==historical[domain][key],'Request/historical metadata differs: '+domain+'/'+key)
            raw=checked(ri);frame=pd.read_csv(io.BytesIO(raw),dtype=str,keep_default_na=False,usecols=['Row_ID','Compensation_Raw_Monthly']);require(frame.Row_ID.is_unique and frame.Row_ID.map(lambda v:bool(v) and v==v.strip()).all(),'Invalid reference IDs: '+domain)
            pairs=tuple((str(i),float(v)) for i,v in zip(frame.Row_ID,frame.Compensation_Raw_Monthly));values=np.asarray([v for _,v in pairs],float);require(np.isfinite(values).all() and (values>0).all(),'Invalid reference compensation: '+domain)
            require('N' in historical[domain] and 'Row_ID_Pay_Pairs_SHA256' in historical[domain],'Original fitting record lacks complete-domain count/pair-hash evidence: '+domain)
            pair_hash=p4.digest(sorted(pairs));require(len(pairs)==int(historical[domain]['N']) and pair_hash==historical[domain]['Row_ID_Pay_Pairs_SHA256'],'Live complete-domain count/row-pay hash differs: '+domain)
            for name,pin in [('Saved',saved[domain]),('Request',registered[domain])]:
                if 'N' in pin:require(int(pin['N'])==len(pairs),name+' reference count differs')
                if 'Row_ID_Pay_Pairs_SHA256' in pin:require(pin['Row_ID_Pay_Pairs_SHA256']==pair_hash,name+' row-pay hash differs')
                if 'Bytes' in pin:require(int(pin['Bytes'])==len(raw),name+' reference byte count differs')
            maps.append((domain,pairs));pairs_by_domain[domain]=pairs;domain_report.update(Status='PASS',Observed_N=len(pairs),Observed_Row_ID_Pay_Pairs_SHA256=pair_hash,Observed_File_SHA256=digest(raw),Observed_Bytes=len(raw),Exact_Path_And_Hash_Agree=True)
        # Independent verification only, using BOTH COMPLETE reference cohorts.
        # These expected values never replace the saved transform or its values.
        domains,membership,expected_pct,expected_values,expected_meta=p4.validated_references(tuple(maps),'REGISTERED_COMPLETE_DOMAIN')
        ids=sorted(expected_values);require(set(rank.membership)==set(rank.reference_values)==set(rank.percentiles)==set(ids),'Saved TP employee coverage differs')
        require(rank.membership==membership and rank.reference_meta==expected_meta,'Saved TP domain membership/reference metadata differs')
        observed_values=np.asarray([rank.reference_values[i] for i in ids],float);reference_values=np.asarray([expected_values[i] for i in ids],float);observed_pct=np.asarray([rank.percentiles[i] for i in ids],float);reference_pct=np.asarray([expected_pct[i] for i in ids],float)
        require(np.array_equal(observed_values,reference_values),'Saved compensation reference values differ')
        require(np.isfinite(observed_pct).all() and np.array_equal(observed_pct,reference_pct),'Saved complete-domain TP percentiles differ; no tolerance widened')
        # Exercise the SAVED transformer with original ID/pay pairs in a changed
        # order. This is validation, not fitting or explanation generation.
        for domain,pairs in pairs_by_domain.items():
            series=pd.Series([v for _,v in pairs],[i for i,_ in pairs],name='Compensation_Raw_Monthly').iloc[::-1];actual=rank.transform(series);expected=np.asarray([rank.percentiles[i] for i in series.index],float);require(np.array_equal(actual,expected),'Saved TP transform does not reproduce its own percentile lookup')
        require(jb(rank.state())==before,'TP verification changed saved transformer state');checked(q['Component']['Model'])
        report.update(Status='PASS',Direct_Metadata_Dictionaries_Equal=saved==registered,Substantive_Reference_Identities_Verified=True,Historical_Metadata_Preserved=True,Saved_Reference_Values_Exact=True,Saved_Percentiles_Exact=True,Maximum_Percentile_Difference=float(np.max(np.abs(observed_pct-reference_pct))) if len(ids) else 0.,Saved_Transformer_Reordering_Check='PASS',No_Transformation_Replacement=True,State_BEFORE_SHA256=digest(before),State_AFTER_SHA256=digest(jb(rank.state())),TP_Disclosure='Saved complete-domain unlabelled covariate percentiles; includes target-domain compensation; no attrition outcomes used.')
        return report
    except TPReferenceMismatch:raise
    except Exception as ex:raise TPReferenceMismatch(type(ex).__name__+': '+str(ex),report) from ex
