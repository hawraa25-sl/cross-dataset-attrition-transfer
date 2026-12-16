"""Source-training-only compensation rank. No model fitting or labels accepted."""
import hashlib, json
import numpy as np

POLICY = {
    'Clarified_By': 'Hawraa Slaiman', 'Clarification_Date': '2026-11-04',
    'Formula': '(average_rank - 1) / (n_source_training - 1)',
    'Ties': 'Average ranks at identical source-training values',
    'Unseen_Interior': 'Linear interpolation between adjacent unique source-training value/rank knots',
    'Below_Source_Minimum': 0.0, 'Above_Source_Maximum': 1.0,
    'Exact_Source_Value': 'Use its saved midrank knot; endpoints with ties need not equal 0 or 1',
    'Missing_Nonnumeric_Nonfinite': 'Stop; do not impute or use external distributions',
    'Degenerate_Source': 'Stop if fewer than two training observations or fewer than two distinct values',
    'Degenerate_Rule_Basis': 'Explicit fail-closed implementation guard; no degenerate result invented',
    'Fit_Scope': 'Only the explicitly supplied source-training partition; no target argument',
    'External_Reranking': False,
}

def numeric(values):
    try: a = np.asarray(list(values), dtype=float)
    except (TypeError, ValueError) as e: raise ValueError('Compensation must be numeric and complete') from e
    if a.ndim != 1 or not np.isfinite(a).all():
        raise ValueError('Missing/nonfinite compensation is prohibited')
    return a

class SourceTrainingRank:
    """Fit once on a caller-validated training partition; transform never refits."""
    def fit(self, compensation, row_ids):
        if hasattr(self, '_state'): raise ValueError('Already fitted; use a new instance for each source-training partition')
        a=numeric(compensation); raw_ids=list(row_ids)
        if any(x is None or str(x).strip() in ['', 'nan', '<NA>'] for x in raw_ids):raise ValueError('Missing source-training identifier')
        ids=[str(x) for x in raw_ids]
        if len(a)!=len(ids) or len(ids)!=len(set(ids)) or any(not x for x in ids):
            raise ValueError('One unique nonempty Row_ID is required per source-training observation')
        x,counts=np.unique(a, return_counts=True)
        if len(a)<2 or len(x)<2: raise ValueError('Degenerate source-training compensation; stop and report')
        ranks=np.cumsum(counts)-(counts-1)/2
        y=(ranks-1)/(len(a)-1)
        records=sorted(zip(ids,a.tolist()))
        self._state={'Policy':POLICY,'N_Source_Training':len(a),'Source_Training_Rows_SHA256':hashlib.sha256(json.dumps(records,separators=(',',':')).encode()).hexdigest(),'Value_Knots':x.tolist(),'Rank_Knots':y.tolist(),'Counts':counts.tolist()}
        return self
    def state(self):
        if not hasattr(self,'_state'): raise ValueError('Fit on the source-training partition first')
        return json.loads(json.dumps(self._state))
    def transform(self, compensation):
        s=self.state(); a=numeric(compensation)
        return np.interp(a,s['Value_Knots'],s['Rank_Knots'],left=0.,right=1.)

def fit_from_source_partition(source_table, training_row_ids):
    """Select explicitly registered source-training IDs before reading compensation.

    source_table may contain held-out rows/labels; neither enters fitting. The caller
    supplies training IDs from its permitted split manifest, never external IDs.
    """
    ids=list(training_row_ids)
    if not ids or len(ids)!=len(set(ids)):raise ValueError('Explicit unique source-training IDs required')
    t=source_table[['Row_ID','Compensation_Raw_Monthly']]
    if not t.Row_ID.is_unique:raise ValueError('Ambiguous source employee IDs')
    if not set(ids)<=set(t.Row_ID):raise ValueError('Training IDs are not all in the source cohort')
    selected=t.set_index('Row_ID').loc[ids]
    return SourceTrainingRank().fit(selected.Compensation_Raw_Monthly, selected.index)

def verify_isolation():
    a=SourceTrainingRank().fit([10,10,20,40],['a','b','c','d'])
    assert np.allclose(a.transform([10,20,40]),[1/6,2/3,1])
    assert np.allclose(a.transform([0,15,30,100]),[0,5/12,5/6,1])
    before=a.state(); external=[0,15,30,100]
    first=a.transform(external); a.transform([1e12,-1e12,15,15]); second=a.transform(external)
    assert np.array_equal(first,second) and a.state()==before
    # No API parameter accepts external labels; they cannot affect this fit.
    try: a.fit([1,2],['x','y'])
    except ValueError: pass
    else: raise AssertionError('Refit was not rejected')
    for bad in [[1,None],[1,float('nan')],[1,float('inf')],['x',1]]:
        try: SourceTrainingRank().fit(bad,['a','b'])
        except ValueError: pass
        else: raise AssertionError('Invalid compensation was accepted')
    for bad in [[1],[1,1]]:
        try: SourceTrainingRank().fit(bad,['a','b'][:len(bad)])
        except ValueError: pass
        else: raise AssertionError('Degenerate source was accepted')
    return {'Status':'PASS','Tests':'midranks, exact knots, interpolation, clipping, external-distribution isolation, immutable fitted state, invalid and degenerate input rejection','Predictive_Model_Fits':0}
