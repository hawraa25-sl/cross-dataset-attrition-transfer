"""Frozen-v6 mathematical functions; no estimators or explanation calls."""
import numpy as np
from scipy.stats import rankdata

def importance(phi):return np.mean(np.abs(phi),axis=0)
def shares(i):
    a=np.asarray(i,float);total=a.sum(axis=-1,keepdims=True);return np.divide(a,total,out=np.full_like(a,np.nan),where=total>0)
def ranks(i):
    a=np.atleast_2d(i);r=rankdata(-a,axis=1,method='average');r[~np.isfinite(a).all(axis=1)|(a.sum(axis=1)<=0)]=np.nan;return r
def top_mask(i,names,k):
    a=np.atleast_2d(i);lex=np.array(sorted(range(len(names)),key=lambda j:names[j]));order=lex[np.argsort(-a[:,lex],axis=1,kind='stable')];mask=np.zeros(a.shape,bool);np.put_along_axis(mask,order[:,:k],True,axis=1);valid=np.isfinite(a).all(1)&(a.sum(1)>0);mask[~valid]=False;boundary=(np.take_along_axis(a,order,axis=1)[:,k-1]==np.take_along_axis(a,order,axis=1)[:,k]) if k<a.shape[1] else np.zeros(len(a),bool);return mask,valid,boundary
def pair_metrics(a,b,names,k):
    a=np.atleast_2d(np.asarray(a,float));b=np.atleast_2d(np.asarray(b,float));sa=shares(a);sb=shares(b);ra=ranks(a);rb=ranks(b);valid=np.isfinite(sa).all(1)&np.isfinite(sb).all(1);xa=ra-ra.mean(1,keepdims=True);xb=rb-rb.mean(1,keepdims=True);den=np.sqrt((xa*xa).sum(1)*(xb*xb).sum(1));rho=np.divide((xa*xb).sum(1),den,out=np.full(len(a),np.nan),where=valid&(den>0))
    up=np.triu_indices(len(names),1);da=np.sign(a[:,up[0]]-a[:,up[1]]);db=np.sign(b[:,up[0]]-b[:,up[1]]);prod=da*db;c=(prod>0).sum(1);d=(prod<0).sum(1);ta=((da==0)&(db!=0)).sum(1);tb=((da!=0)&(db==0)).sum(1);td=np.sqrt((c+d+ta)*(c+d+tb));tau=np.divide(c-d,td,out=np.full(len(a),np.nan),where=valid&(td>0))
    ma,va,tiea=top_mask(a,names,k);mb,vb,tieb=top_mask(b,names,k);inter=(ma&mb).sum(1);union=(ma|mb).sum(1);jac=np.divide(inter,union,out=np.full(len(a),np.nan),where=va&vb&(union>0));norm=np.sqrt((sa*sa).sum(1)*(sb*sb).sum(1));cos=np.divide((sa*sb).sum(1),norm,out=np.full(len(a),np.nan),where=valid&(norm>0))
    return {'SPEARMAN_RANK':np.clip(rho,-1,1),'KENDALL_TAUB':np.clip(tau,-1,1),'JACCARD':jac,'COSINE_IMPORTANCE':np.clip(cos,0,1)}, {'Source_Top':ma,'External_Top':mb,'Source_Boundary_Tie':tiea,'External_Boundary_Tie':tieb,'Valid_Vector':valid}
def weighted_importance(phi,counts):
    den=counts.sum(1);return np.divide(counts@np.abs(phi),den[:,None],out=np.full((len(counts),phi.shape[1]),np.nan),where=den[:,None]>0)
def weighted_spearman(x,y,counts,min_unique=20,min_distinct=2):
    mask=np.isfinite(x)&np.isfinite(y);x=np.asarray(x)[mask];y=np.asarray(y)[mask];w=np.asarray(counts[:,mask],float)
    if len(x)==0:return np.full(len(counts),np.nan)
    def wrank(v):
        order=np.argsort(v,kind='stable');a=v[order];starts=np.r_[0,np.flatnonzero(a[1:]!=a[:-1])+1];ends=np.r_[starts[1:]-1,len(v)-1];cs=np.cumsum(w[:,order],axis=1);before=np.column_stack([np.zeros(len(w)),cs[:,starts[1:]-1]]);after=cs[:,ends];mid=(before+after+1)/2;group=np.repeat(np.arange(len(starts)),np.diff(np.r_[starts,len(v)]));r=np.empty_like(w);r[:,order]=mid[:,group];distinct=((after-before)>0).sum(1);return r,distinct
    rx,nx=wrank(x);ry,ny=wrank(y);total=w.sum(1);mx=np.divide((w*rx).sum(1),total,out=np.zeros(len(w)),where=total>0);my=np.divide((w*ry).sum(1),total,out=np.zeros(len(w)),where=total>0);cx=rx-mx[:,None];cy=ry-my[:,None];den=np.sqrt((w*cx*cx).sum(1)*(w*cy*cy).sum(1));ok=((w>0).sum(1)>=min_unique)&(nx>=min_distinct)&(ny>=2)&(den>0);return np.divide((w*cx*cy).sum(1),den,out=np.full(len(w),np.nan),where=ok)
def direction_slots(phi,numeric,category,definition,counts=None):
    b=1 if counts is None else len(counts);w=np.ones((1,len(phi))) if counts is None else np.asarray(counts,float);slots=[];values=[];signs=[];point_rows=[]
    for j,c in enumerate(definition['Constructs']):
        if c in definition['Numeric_Constructs']:
            v=weighted_spearman(numeric[:,j],phi[:,j],w);sg=np.where(np.isfinite(v),np.where(v>=.1,1,np.where(v<=-.1,-1,0)),np.nan);key=(c,'','');slots.append(key);values.append(v);signs.append(sg)
            if counts is None:
                mask=np.isfinite(numeric[:,j]);n=int(mask.sum());status='DIRECTION_NOT_ESTIMABLE' if not np.isfinite(v[0]) else 'POSITIVE' if sg[0]>0 else 'NEGATIVE' if sg[0]<0 else 'NEAR_ZERO';point_rows.append({'Construct':c,'Category':'','Reference_Category':'','Direction_Value':v[0],'Direction_Sign':sg[0],'Direction_Status':status,'Eligible_Unique_Employees':n,'Distinct_Values':int(len(np.unique(numeric[mask,j]))),'Category_N':'','Reference_N':'','Reason':'Fewer than20 nonmissing employees, fewer than2 distinct values or constant attribution' if status=='DIRECTION_NOT_ESTIMABLE' else ''})
        else:
            ref=definition['References'][c];refmask=category[:,j]==ref;refn=w[:,refmask].sum(1);refunique=(w[:,refmask]>0).sum(1);refmean=np.divide(w[:,refmask]@phi[refmask,j],refn,out=np.full(b,np.nan),where=refn>0)
            for level in definition['Category_Universes'][c]:
                if level==ref:continue
                mask=category[:,j]==level;cn=w[:,mask].sum(1);cu=(w[:,mask]>0).sum(1);cm=np.divide(w[:,mask]@phi[mask,j],cn,out=np.full(b,np.nan),where=cn>0);v=cm-refmean;v[(cu<10)|(refunique<10)]=np.nan;sg=np.where(np.isfinite(v),np.where(v>1e-6,1,np.where(v< -1e-6,-1,0)),np.nan);slots.append((c,level,ref));values.append(v);signs.append(sg)
                if counts is None:
                    status='DIRECTION_NOT_ESTIMABLE' if not np.isfinite(v[0]) else 'POSITIVE' if sg[0]>0 else 'NEGATIVE' if sg[0]<0 else 'NEAR_ZERO';point_rows.append({'Construct':c,'Category':level,'Reference_Category':ref,'Direction_Value':v[0],'Direction_Sign':sg[0],'Direction_Status':status,'Eligible_Unique_Employees':int(cu[0]+refunique[0]),'Distinct_Values':'','Category_N':int(cu[0]),'Reference_N':int(refunique[0]),'Mean_Signed_Category':cm[0],'Mean_Signed_Reference':refmean[0],'Reason':'Category or same source-defined reference absent or fewer than10 unique employees' if status=='DIRECTION_NOT_ESTIMABLE' else ''})
    return slots,np.column_stack(values),np.column_stack(signs),point_rows
def paired_direction(source,external):
    finite=np.isfinite(source)&np.isfinite(external);eligible=finite&(source!=0)&(external!=0);agree=eligible&(source==external);reverse=eligible&(source*external<0);n=eligible.sum(1);d=np.divide(agree.sum(1),n,out=np.full(len(n),np.nan),where=n>0);rev=np.where(n>0,reverse.sum(1),np.nan);return {'DIRECTION_AGREEMENT':d,'SIGN_REVERSAL_COUNT':rev}, {'Eligible':eligible,'Reversed':reverse,'Eligible_Count':n,'Both_Near_Zero':(finite&(source==0)&(external==0)).sum(1),'One_Near_Zero':(finite&((source==0)^(external==0))).sum(1),'Unavailable':(~finite).sum(1)}
def cv_share(x):
    finite=np.isfinite(x);n=finite.sum(axis=1);mean=np.divide(np.nansum(x,axis=1),n,out=np.full_like(n,np.nan,dtype=float),where=n>0);ss=np.nansum((x-mean[:,None,:])**2,axis=1);sd=np.sqrt(np.divide(ss,n-1,out=np.full_like(mean,np.nan),where=n>=2));return np.divide(sd,mean,out=np.full_like(mean,np.nan),where=(n>=2)&(mean>1e-8)),n
