
import json, re, hashlib, warnings
warnings.filterwarnings('ignore', category=FutureWarning)
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.linear_model import LogisticRegression
from phaseb_utils import sha256_file

MYDRIVE = Path('/content/drive/MyDrive')
STATUS = ['PASS_INDEPENDENTLY_RECONSTRUCTED', 'PASS_AGREES_WITH_FROZEN_SOURCE', 'SUPPORTED_BY_EXISTING_VERIFICATION_ONLY',
          'ROUNDING_CONSISTENT', 'NOT_APPLICABLE', 'NOT_VERIFIABLE', 'MISSING_EVIDENCE', 'DISCREPANCY']
PROCS = pd.DataFrame([
    ('P01','LR','IBM -> HR','Strict'), ('P02','LR','IBM -> HR','Expanded'), ('P03','LR','HR -> IBM','Strict'), ('P04','LR','HR -> IBM','Expanded'),
    ('CB01','CatBoost','IBM -> HR','Strict'), ('CB02','CatBoost','IBM -> HR','Expanded'), ('CB03','CatBoost','HR -> IBM','Strict'), ('CB04','CatBoost','HR -> IBM','Expanded'),
    ('LG01','LightGBM','IBM -> HR','Strict'), ('LG02','LightGBM','IBM -> HR','Expanded'), ('LG03','LightGBM','HR -> IBM','Strict'), ('LG04','LightGBM','HR -> IBM','Expanded')],
    columns=['Procedure', 'Family', 'Direction', 'Configuration'])

def drive_listing(run):
    p = Path(run) / 'checkpoints' / 'drive_listing.parquet'
    if not p.exists(): raise SystemExit('STOP: run Cell 2 first (Drive listing cache missing).')
    return pd.read_parquet(p)

_MAN = {}
def freeze_manifest(authority_sha):
    """Return the Phase 1 freeze manifest selected by its recorded SHA-256 (cached)."""
    if 'm' in _MAN: return _MAN['m']
    for p in sorted((MYDRIVE / 'Step6_Project' / '14_final_freeze').glob('FINAL_FREEZE*/Final_Freeze_Manifest.csv')):
        if sha256_file(p) == authority_sha:
            m = pd.read_csv(p, dtype=str, keep_default_na=False)
            m['Path'] = m.Project + '/' + m.Relative_Path
            _MAN['m'] = m.set_index('Path'); _MAN['path'] = str(p); return _MAN['m']
    raise SystemExit('STOP: authoritative freeze manifest not found.')

def rel(p):
    s = str(p); return s.split('/MyDrive/', 1)[1] if '/MyDrive/' in s else s.lstrip('/')

def bind(path, expected=None, authority=''):
    """Hash a file and compare with an expected SHA-256 (or the freeze manifest)."""
    p = MYDRIVE / rel(path)
    if not p.exists(): return {'Path': rel(path), 'Observed_SHA256': '', 'Expected_SHA256': expected or '',
                               'Authority_Source': authority, 'Verification_Status': 'MISSING_EVIDENCE', 'Reason': 'file not found'}
    obs = sha256_file(p)
    if expected is None and 'm' in _MAN and rel(path) in _MAN['m'].index:
        expected = _MAN['m'].loc[rel(path), 'SHA256']; authority = authority or 'Phase 1 freeze manifest'
    if not expected:
        st, why = 'NOT_VERIFIABLE', 'no authoritative SHA-256 recorded'
    else:
        st, why = ('VERIFIED', '') if obs == expected else ('CONFLICT', 'SHA-256 differs from authority')
    return {'Path': rel(path), 'Observed_SHA256': obs, 'Expected_SHA256': expected or '', 'Bytes': p.stat().st_size,
            'Authority_Source': authority, 'Verification_Status': st, 'Reason': why}

def read_exact(path, **kw):
    """Read a CSV keeping full float precision (round-trip), as the frozen checks required."""
    return pd.read_csv(MYDRIVE / rel(path), float_precision='round_trip', keep_default_na=False, na_values=[''], **kw)

def find_strings(obj, pred):
    out = []
    if isinstance(obj, dict):
        for v in obj.values(): out += find_strings(v, pred)
    elif isinstance(obj, list):
        for v in obj: out += find_strings(v, pred)
    elif isinstance(obj, str) and pred(obj): out.append(obj)
    return out

def find_path_sha_pairs(obj, name_regex):
    """Recursively find {'Path': ..., 'SHA256': ...}-like dicts whose path matches a regex."""
    out = []
    if isinstance(obj, dict):
        keys = {k.lower(): k for k in obj}
        pk = next((keys[k] for k in keys if k in ('path', 'file', 'evidence_path')), None)
        sk = next((keys[k] for k in keys if 'sha256' in k), None)
        if pk and isinstance(obj[pk], str) and re.search(name_regex, obj[pk]):
            out.append((obj[pk], obj[sk] if sk and isinstance(obj.get(sk), str) else ''))
        for v in obj.values(): out += find_path_sha_pairs(v, name_regex)
    elif isinstance(obj, list):
        for v in obj: out += find_path_sha_pairs(v, name_regex)
    return out

# ---------- metric definitions (registered: non-interpolated AP, '>=' threshold comparator) ----------
def calib_slope_intercept(y, p):
    p = np.clip(np.asarray(p, float), 1e-15, 1 - 1e-15); lp = np.log(p / (1 - p))
    if len(np.unique(y)) < 2: return np.nan, np.nan
    m = LogisticRegression(penalty=None, solver='lbfgs', max_iter=10000, tol=1e-12).fit(lp.reshape(-1, 1), y)
    return float(m.coef_[0][0]), float(m.intercept_[0])

def metrics(y, p, thr=None, pred=None):
    y = np.asarray(y, int); p = np.asarray(p, float)
    out = {'N': len(y), 'Positive_N': int(y.sum()), 'Prevalence': y.mean() if len(y) else np.nan}
    two = len(np.unique(y)) == 2
    out['AP'] = average_precision_score(y, p) if two else np.nan
    out['ROC_AUC'] = roc_auc_score(y, p) if two else np.nan
    out['Brier'] = float(np.mean((p - y) ** 2))
    out['Calibration_Slope'], out['Calibration_Intercept'] = calib_slope_intercept(y, p)
    if thr is not None:
        yhat = (p >= thr).astype(int)
        out['Saved_Class_Mismatches'] = int((yhat != np.asarray(pred, int)).sum()) if pred is not None else np.nan
        tp = int(((yhat == 1) & (y == 1)).sum()); fp = int(((yhat == 1) & (y == 0)).sum())
        tn = int(((yhat == 0) & (y == 0)).sum()); fn = int(((yhat == 0) & (y == 1)).sum())
        out.update(TP=tp, FP=fp, TN=tn, FN=fn, Predicted_Positive_Rate=(tp + fp) / len(y),
                   Recall=tp / (tp + fn) if tp + fn else np.nan, Precision=tp / (tp + fp) if tp + fp else np.nan,
                   Balanced_Accuracy=0.5 * ((tp / (tp + fn) if tp + fn else np.nan) + (tn / (tn + fp) if tn + fp else np.nan)))
        den = np.sqrt(float(tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        out['MCC'] = (tp * tn - fp * fn) / den if den > 0 else 0.0
    return out

def rounding_ok(reconstructed, reported_text):
    """Displayed-precision rule fixed in Cell 1: |x - reported| <= 0.5 * 10^-decimals."""
    t = str(reported_text).replace('−', '-').replace(',', '').strip().rstrip('%')
    dec = len(t.split('.')[1]) if '.' in t else 0
    return abs(float(reconstructed) - float(t)) <= 0.5 * 10 ** (-dec) + 1e-12
