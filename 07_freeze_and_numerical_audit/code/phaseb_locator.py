
import re, numpy as np, pandas as pd
from phaseb_evidence import read_exact, rounding_ok, bind
PROC_COLS = ['Procedure_ID', 'Procedure', 'Parent_Procedure_ID', 'Reference_Procedure', 'Unit', 'Unit_ID', 'Fit_Unit_ID']
PROC_RX = re.compile(r'\b(P0[1-4]|CB0[1-4]|LG0[1-4]|C0[1-8])\b')

def num(s):
    try:
        v = float(str(s).replace('−', '-').replace(',', ''))
        return v if np.isfinite(v) else None
    except Exception: return None

def build_index(paths, topic, max_rows=60000):
    """Long index of every numeric cell in the given frozen CSVs: value, file, row, column, procedures."""
    import os
    from phaseb_evidence import MYDRIVE, rel
    recs = []
    for p in paths:
        try:
            if os.path.getsize(MYDRIVE / rel(p)) > 15_000_000: print('  skipped (>15 MB):', p.split('/')[-1]); continue
            df = read_exact(p, dtype=str, nrows=max_rows)
        except Exception as e: print('  unreadable', p, type(e).__name__); continue
        pc = [c for c in PROC_COLS if c in df.columns]
        procs = df[pc].astype(str).agg(' '.join, axis=1).map(lambda s: ' '.join(sorted(set(PROC_RX.findall(s))))) if pc else pd.Series([''] * len(df))
        for c in df.columns:
            vals = pd.to_numeric(df[c].astype(str).str.replace('−', '-', regex=False), errors='coerce')
            ok = vals.notna()
            for i in np.flatnonzero(ok.values):
                recs.append((float(vals.iloc[i]), p, int(i), c, procs.iloc[i], topic))
    return pd.DataFrame(recs, columns=['Value', 'File', 'Row', 'Column', 'Procs', 'Topic'])

def informative(rep):
    """Low-information values (small integers, 0, 0.5, 1) cannot be located meaningfully by value."""
    t = str(rep).replace('−', '-').replace(',', '').rstrip('%')
    v = num(t)
    if v is None: return False
    dec = len(t.split('.')[1]) if '.' in t else 0
    return dec >= 2 or (dec == 0 and abs(v) >= 20)

def locate(idx, rep, procs=''):
    t = str(rep).replace('−', '-').replace(',', '').strip()
    pct = t.endswith('%'); t = t.rstrip('%'); v = num(t)
    if v is None or idx.empty: return idx.iloc[0:0]
    dec = len(t.split('.')[1]) if '.' in t else 0; tol = 0.5 * 10 ** (-dec) + 1e-12
    hit = idx[(idx.Value - v).abs() <= tol]
    if pct or (v > 1 and dec >= 1): hit = pd.concat([hit, idx[((idx.Value * 100) - v).abs() <= tol]])
    want = set(PROC_RX.findall(procs or ''))
    if want and len(hit):
        hit = hit[hit.Procs.map(lambda s: bool(want & set(s.split())) if s else False)]
    return hit.drop_duplicates(['File', 'Row', 'Column'])

def judge(hit, rep):
    if not informative(rep): return 'NOT_VERIFIABLE', 'low-information value; not located by value alone'
    if hit.empty: return 'NOT_VERIFIABLE', 'value not located in the frozen files for this topic'
    cols = hit[['File', 'Column']].drop_duplicates()
    where = '; '.join(f'{f.split("/")[-1]}::{c}' for f, c in cols.head(3).values)
    return 'PASS_AGREES_WITH_FROZEN_SOURCE', f'value located at displayed precision in {len(hit)} frozen cell(s): {where}'
