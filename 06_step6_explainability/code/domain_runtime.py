"""Step 6 Phase 8 - domain-origin diagnostic (frozen v6 section 6.7).
Predicts dataset origin (IBM=0, HR=1), never attrition. No attrition model is
loaded, refitted or changed. Stops on any mismatch instead of guessing."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import csv, json, hashlib, io, re, sys, uuid, zipfile, platform, warnings, math
import numpy as np
import pandas as pd

# ---------------------------------------------------------------- frozen v6 spec
# Values copied from the frozen plan section 6.7; check_plan_text() re-reads the
# frozen plan inside the sealed package and stops if any phrase is absent.
SPEC = {
    'Target': 'DATASET_ORIGIN', 'IBM_Label': 0, 'HR_Label': 1,
    'IBM_N': 1470, 'HR_N': 279, 'HR_Cohort': 'HR_PRIMARY',
    'Penalty': 'l2', 'C': 1.0, 'Solver': 'lbfgs', 'Max_Iter': 5000,
    'Class_Weight': 'balanced', 'Hyperparameter_Search': False,
    'N_Splits': 5, 'Shuffle': True, 'CV_Seed': 61206,
    'Perm_Repeats': 20, 'Perm_Seed': 61207, 'Threshold': 0.5,
    'Numeric': 'median imputation + standard scaling (fit on training fold)',
    'Categorical': 'explicit missing token + one-hot, handle_unknown=ignore (fit on training fold)',
    'Compensation': 'raw monthly (IBM MonthlyIncome monthly; HR Salary annual/12); no learned ranks',
}
PLAN_PHRASES = ['IBM=0 and HR=1', '279 HR Primary employees versus 1,470 IBM', 'L2 penalty, C=1, lbfgs',
                'max_iter=5,000', 'class_weight=balanced', 'five stratified folds, shuffle=True, seed 61206',
                '20 permutations, seed 61207', 'balanced accuracy at fixed probability 0.5',
                'Strict with/without Compensation and Expanded with/without Compensation']
STRICT = ['Age', 'Sex_Gender', 'Marital_Status', 'Compensation']
EXPANDED = STRICT + ['Department', 'Job_Role', 'Satisfaction', 'Performance']
CONFIGS = {
    'STRICT_WITH_COMP': STRICT,
    'STRICT_NO_COMP': [c for c in STRICT if c != 'Compensation'],
    'EXPANDED_WITH_COMP': EXPANDED,
    'EXPANDED_NO_COMP': [c for c in EXPANDED if c != 'Compensation'],
}
NUMERIC = {'Age', 'Compensation', 'Satisfaction', 'Performance'}
CATEGORICAL = {'Sex_Gender', 'Marital_Status', 'Department', 'Job_Role'}
LABELS = {'Age': 'Age', 'Sex_Gender': 'Sex/Gender', 'Marital_Status': 'Marital status', 'Compensation': 'Compensation',
          'Department': 'Department', 'Job_Role': 'Job role', 'Satisfaction': 'Satisfaction', 'Performance': 'Performance'}
CONFIG_LABELS = {'STRICT_WITH_COMP': 'Strict, with compensation', 'STRICT_NO_COMP': 'Strict, no compensation',
                 'EXPANDED_WITH_COMP': 'Expanded, with compensation', 'EXPANDED_NO_COMP': 'Expanded, no compensation'}
# Column aliases: harmonized names first. A construct must resolve to exactly one column.
ALIASES = {
    'ID': ['Row_ID', 'RowID', 'Employee_ID', 'EmployeeNumber', 'EmpID'],
    'Age': ['Age', 'AGE', 'age'],
    'Sex_Gender': ['Sex_Gender', 'SexGender', 'Gender', 'Sex'],
    'Marital_Status': ['Marital_Status', 'MaritalStatus', 'MaritalDesc', 'Marital'],
    'Compensation': ['Compensation_Raw_Monthly', 'Raw_Monthly_Compensation', 'Monthly_Compensation', 'MonthlyIncome', 'Salary'],
    'Department': ['Department'],
    'Job_Role': ['Job_Role', 'JobRole', 'Position'],
    'Satisfaction': ['Satisfaction', 'Harmonized_Satisfaction', 'JobSatisfaction', 'EmpSatisfaction'],
    'Performance': ['Performance', 'Harmonized_Performance', 'Performance_Corrected', 'PerformanceRating', 'PerformanceScore'],
}
FORBIDDEN = re.compile(r'attrition|termd|terminat|outcome|target|label|fold|domain|dataset|source_file|provenance|trace|name', re.I)

def require(ok, msg):
    if not ok:
        raise RuntimeError('STOP: ' + msg)

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

def pin(p):
    return {'Path': str(p), 'SHA256': sha(p), 'Bytes': Path(p).stat().st_size}

def checked(p, expected):
    require(Path(p).is_file(), 'missing file ' + str(p))
    got = sha(p)
    require(got == expected, 'SHA256 differs for %s: %s' % (p, got))
    return Path(p)

def put(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=2, default=str), encoding='utf-8')

def table(p, rows):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(p, index=False, encoding='utf-8')

# ---------------------------------------------------------------- run folder
def start(cfg, project='/content/drive/MyDrive/Step6_Project', code=None):
    root = Path(project)
    require(root.is_dir(), 'project root not found: ' + str(root))
    out = root / '10_reports' / ('S6_DOMAIN_ORIGIN_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '_' + uuid.uuid4().hex[:8])
    for d in ['reports', 'results', 'figures', 'private', 'code']:
        (out / d).mkdir(parents=True)
    if code is not None:
        (out / 'code/domain_runtime.py').write_text(code, encoding='utf-8')
    import sklearn, matplotlib
    env = {'Python': sys.version, 'Platform': platform.platform(), 'numpy': np.__version__, 'pandas': pd.__version__,
           'scikit_learn': sklearn.__version__, 'matplotlib': matplotlib.__version__}
    put(out / 'Configuration.json', {'Project_Root': str(root), 'Settings': cfg, 'Spec': SPEC, 'Configurations': CONFIGS,
                                      'Environment': env, 'Scope': 'DOMAIN_ORIGIN_DIAGNOSTIC_ONLY_NO_ATTRITION_MODEL_CHANGE'})
    print('NEW DOMAIN-ORIGIN RUN:', out)
    return {'Root': root, 'Out': out, 'Config': cfg, 'Pins': [], 'Env': env, 'Status': 'STARTED'}

# ---------------------------------------------------------------- frozen package
def docx_text(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as d:
        xml = d.read('word/document.xml').decode('utf-8')
    xml = re.sub(r'</w:p>', '\n', xml)
    t = re.sub(r'<[^>]+>', '', xml)
    for a, b in [('&amp;', '&'), ('&lt;', '<'), ('&gt;', '>'), (' ', ' '), (' ', ' '), (' ', ' ')]:
        t = t.replace(a, b)
    return re.sub(r'[ \t]+', ' ', t)

def bind(c):
    root, cfg = c['Root'], c['Config']
    fbase = root / '09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041'
    fp = checked(fbase / 'frozen_package/Step6_Freeze_Receipt.json', cfg['Freeze_SHA256'])
    fr = json.loads(fp.read_text(encoding='utf-8'))
    sp = fbase / 'Step6_v6_FROZEN_PACKAGE.zip.seal.json'
    seal = json.loads(sp.read_text(encoding='utf-8'))
    zp = checked(fbase / 'Step6_v6_FROZEN_PACKAGE.zip', seal['ZIP_SHA256'])
    require(fr['Status'] == 'FROZEN' and seal['Freeze_Receipt_SHA256'] == cfg['Freeze_SHA256'], 'frozen v6 receipt/seal differs')
    with zipfile.ZipFile(zp) as z:
        require(z.testzip() is None, 'frozen package corrupted')
        raw = z.read('Step6_Frozen_Package_Inventory.json')
        require(hashlib.sha256(raw).hexdigest() == seal['Inventory_SHA256'], 'frozen inventory mismatch')
        for r in json.loads(raw)['Files']:
            require(hashlib.sha256(z.read(r['File'])).hexdigest() == r['SHA256'], 'frozen file mismatch: ' + r['File'])
        refs = fr['Frozen_Official_Files']
        require(len(refs) == 7, 'frozen plan and six registers not 7')
        for r in refs:
            require(hashlib.sha256(z.read(r['File'])).hexdigest() == r['SHA256'], 'official file mismatch: ' + r['File'])
        plans = [r['File'] for r in refs if r['File'].lower().endswith('.docx')]
        require(len(plans) == 1, 'frozen plan docx not unique: ' + str(plans))
        text = docx_text(z.read(plans[0]))
    norm = text.replace('\\_', '_')
    missing = [p for p in PLAN_PHRASES if p not in norm]
    sec = norm.find('Domain-origin classifier')
    excerpt = norm[sec:sec + 4000] if sec >= 0 else ''
    (c['Out'] / 'reports/Frozen_Plan_Section_6_7_Text.txt').write_text(excerpt, encoding='utf-8')
    require(sec >= 0, 'frozen plan has no Domain-origin classifier section')
    require(not missing, 'frozen plan text does not contain the registered settings: ' + str(missing))
    c['Pins'] += [pin(fp), pin(sp), pin(zp)]
    c['Frozen_Plan_Member'] = plans[0]
    put(c['Out'] / 'reports/Frozen_Binding.json', {'Status': 'PASS', 'Freeze_Receipt': pin(fp), 'Seal': pin(sp), 'Package': pin(zp),
                                                   'Plan_Member': plans[0], 'Spec_Phrases_Verified': PLAN_PHRASES})
    print('FROZEN v6 BINDING: PASS | plan member:', plans[0])
    print('SPEC verified against frozen text:', {k: SPEC[k] for k in ['C', 'Solver', 'Max_Iter', 'Class_Weight', 'N_Splits', 'CV_Seed', 'Perm_Repeats', 'Perm_Seed']})
    return c

# ---------------------------------------------------------------- data
def read_table(p):
    p = Path(p)
    s = p.suffix.lower()
    if s == '.csv':
        return pd.read_csv(p, encoding='utf-8-sig', low_memory=False)
    if s == '.parquet':
        return pd.read_parquet(p)
    if s in ('.xlsx', '.xls'):
        return pd.read_excel(p)
    if s in ('.pkl', '.pickle'):
        obj = pd.read_pickle(p)
        require(isinstance(obj, pd.DataFrame), 'pickle is not a DataFrame: ' + str(p))
        return obj
    raise RuntimeError('STOP: unsupported data file type ' + str(p))

def resolve(df, construct):
    hits = [a for a in ALIASES[construct] if a in df.columns]
    return hits

def column_map(df, domain, override):
    m, problems = {}, []
    for k in ['ID'] + EXPANDED:
        if override and override.get(k):
            require(override[k] in df.columns, '%s override column %s not in %s data' % (k, override[k], domain))
            m[k] = override[k]
            continue
        hits = resolve(df, k)
        harmonized = [h for h in hits if h in ALIASES[k][:3]]
        pick = harmonized if harmonized else hits
        if len(pick) == 1:
            m[k] = pick[0]
        else:
            problems.append('%s: %s' % (k, ('candidates ' + str(pick)) if pick else 'no matching column'))
    require(not problems, '%s column mapping not unique - set COLUMN_OVERRIDE[%r] in Cell 4. Problems: %s. Columns available: %s'
            % (domain, domain, problems, list(df.columns)))
    for k, v in m.items():
        if k != 'ID':
            require(not FORBIDDEN.search(v), 'mapped column looks like a forbidden field: ' + v)
    return m

def discover(root, extra_roots=(), skip=('10_reports',)):
    """List tabular files with the exact IBM / HR row counts and usable columns."""
    found = []
    roots = [Path(root)] + [Path(r) for r in extra_roots]
    for r in roots:
        for p in r.rglob('*'):
            if p.suffix.lower() not in ('.csv', '.parquet', '.xlsx', '.pkl') or any(s in p.parts for s in skip):
                continue
            if p.stat().st_size > 50_000_000:
                continue
            try:
                df = read_table(p)
            except Exception:
                continue
            if len(df) not in (1470, 279, 311):
                continue
            hits = sum(bool(resolve(df, k)) for k in EXPANDED)
            if hits >= 6:
                found.append({'Path': str(p), 'Rows': len(df), 'Constructs_Found': hits, 'Columns': list(df.columns)[:40]})
    return found

def load_domain(path, domain, override, expected_n, primary_ids=None):
    df = read_table(path)
    m = column_map(df, domain, override)
    require(df[m['ID']].notna().all() and df[m['ID']].is_unique, domain + ' IDs missing or duplicated')
    if primary_ids is not None:
        ids = set(primary_ids)
        missing = ids - set(df[m['ID']].astype(str))
        require(not missing, 'HR Primary IDs absent from HR data: %d' % len(missing))
        df = df[df[m['ID']].astype(str).isin(ids)].copy()
    require(len(df) == expected_n, '%s rows %d differ from frozen cohort %d' % (domain, len(df), expected_n))
    x = pd.DataFrame({'Row_ID': df[m['ID']].astype(str).values})
    for k in EXPANDED:
        x[k] = df[m[k]].values
    comp_col = m['Compensation']
    unit = (override or {}).get('Compensation_Unit') or ('ANNUAL' if comp_col == 'Salary' else 'MONTHLY')
    require(unit in ('ANNUAL', 'MONTHLY'), 'Compensation_Unit must be ANNUAL or MONTHLY')
    x['Compensation'] = pd.to_numeric(x['Compensation'], errors='raise') / (12.0 if unit == 'ANNUAL' else 1.0)
    require(x['Compensation'].max() > 1.0, domain + ' compensation is within [0,1]: looks like a rank/percentile, not raw monthly pay')
    for k in ['Age', 'Satisfaction', 'Performance']:
        conv = pd.to_numeric(x[k], errors='coerce')
        bad = x[k].notna() & conv.isna()
        require(not bad.any(), '%s %s is not numeric (e.g. %r). Use the harmonized numeric column via COLUMN_OVERRIDE.'
                % (domain, k, x.loc[bad, k].iloc[0] if bad.any() else None))
        x[k] = conv
    for k in CATEGORICAL:
        x[k] = x[k].astype('object').where(x[k].notna(), None)
        x[k] = x[k].map(lambda v: None if v is None else str(v).strip())
    x['Domain'] = SPEC['IBM_Label'] if domain == 'IBM' else SPEC['HR_Label']
    info = {'Domain': domain, 'Path': str(path), 'SHA256': sha(path), 'Rows': len(x), 'Column_Map': m,
            'Compensation_Source_Column': comp_col, 'Compensation_Source_Unit': unit,
            'Compensation_Monthly_Median': float(np.nanmedian(x['Compensation'])),
            'Missing_By_Construct': {k: int(x[k].isna().sum()) for k in EXPANDED}}
    return x, info

# ---------------------------------------------------------------- model
def make_model(constructs):
    from sklearn.pipeline import Pipeline
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler, OneHotEncoder
    from sklearn.linear_model import LogisticRegression
    num = [k for k in constructs if k in NUMERIC]
    cat = [k for k in constructs if k in CATEGORICAL]
    parts = []
    if num:
        parts.append(('num', Pipeline([('imp', SimpleImputer(strategy='median')), ('sc', StandardScaler())]), num))
    if cat:
        parts.append(('cat', Pipeline([('imp', SimpleImputer(strategy='constant', fill_value='__MISSING__')),
                                       ('oh', OneHotEncoder(handle_unknown='ignore'))]), cat))
    clf = LogisticRegression(C=SPEC['C'], solver=SPEC['Solver'], max_iter=SPEC['Max_Iter'], class_weight=SPEC['Class_Weight'])
    pen = getattr(clf, 'penalty', 'l2')
    require(pen in ('l2', 'deprecated', None) or str(pen) == 'l2', 'classifier penalty is not L2: ' + str(pen))
    return Pipeline([('pre', ColumnTransformer(parts, remainder='drop')), ('lr', clf)])

def metrics(y, p, thr=0.5):
    from sklearn.metrics import roc_auc_score, balanced_accuracy_score
    yhat = (p >= thr).astype(int)
    sens_hr = float(((yhat == 1) & (y == 1)).sum() / max((y == 1).sum(), 1))
    sens_ibm = float(((yhat == 0) & (y == 0)).sum() / max((y == 0).sum(), 1))
    return {'ROC_AUC': float(roc_auc_score(y, p)), 'Balanced_Accuracy': float(balanced_accuracy_score(y, yhat)),
            'Sensitivity_HR': sens_hr, 'Sensitivity_IBM': sens_ibm}

def run(data, cfg_names=None, log=print):
    """data: DataFrame with Row_ID, Domain and the 8 construct columns."""
    from sklearn.model_selection import StratifiedKFold
    from sklearn.exceptions import ConvergenceWarning
    cfg_names = cfg_names or list(CONFIGS)
    data = data.sort_values(['Domain', 'Row_ID'], kind='mergesort').reset_index(drop=True)
    y = data['Domain'].to_numpy()
    skf = StratifiedKFold(n_splits=SPEC['N_Splits'], shuffle=SPEC['Shuffle'], random_state=SPEC['CV_Seed'])
    folds = np.full(len(data), -1)
    splits = list(skf.split(np.zeros(len(y)), y))
    for f, (_, te) in enumerate(splits):
        folds[te] = f + 1
    require((folds > 0).all(), 'an employee has no held-out fold')
    fold_sig = hashlib.sha256('|'.join(f'{i}:{f}' for i, f in zip(data['Row_ID'], folds)).encode()).hexdigest()
    perf, fold_rows, imp_rows, draw_rows, oof_rows, conv = [], [], [], [], [], Counter()
    for ci, name in enumerate(cfg_names):
        cons = CONFIGS[name]
        X = data[cons]
        oof = np.full(len(y), np.nan)
        perm_oof = {k: np.full((SPEC['Perm_Repeats'], len(y)), np.nan) for k in cons}
        fold_perm = []
        for f, (tr, te) in enumerate(splits, start=1):
            model = make_model(cons)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter('always', ConvergenceWarning)
                model.fit(X.iloc[tr], y[tr])
                conv[name] += sum(issubclass(x.category, ConvergenceWarning) for x in w)
            n_iter = int(np.max(model.named_steps['lr'].n_iter_))
            p = model.predict_proba(X.iloc[te])[:, 1]
            oof[te] = p
            ytr = y[tr]
            m = metrics(y[te], p, SPEC['Threshold'])
            fold_rows.append({'Configuration': name, 'Fold': f, 'Train_IBM': int((ytr == 0).sum()), 'Train_HR': int((ytr == 1).sum()),
                              'Test_IBM': int((y[te] == 0).sum()), 'Test_HR': int((y[te] == 1).sum()),
                              'LBFGS_Iterations': n_iter, 'Encoded_Columns': int(len(model.named_steps['pre'].get_feature_names_out())), **m})
            for ki, k in enumerate(cons):
                rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([SPEC['Perm_Seed'], ci, f, ki])))
                for r in range(SPEC['Perm_Repeats']):
                    Xp = X.iloc[te].copy()
                    Xp[k] = Xp[k].to_numpy()[rng.permutation(len(te))]   # the construct's columns move together
                    pp = model.predict_proba(Xp)[:, 1]
                    perm_oof[k][r, te] = pp
                    mp = metrics(y[te], pp, SPEC['Threshold'])
                    fold_perm.append({'Construct': k, 'Fold': f, 'Repeat': r + 1,
                                      'AUC_Drop': m['ROC_AUC'] - mp['ROC_AUC'], 'BA_Drop': m['Balanced_Accuracy'] - mp['Balanced_Accuracy']})
        require(not np.isnan(oof).any(), name + ': missing out-of-fold prediction')
        pm = metrics(y, oof, SPEC['Threshold'])
        fa = [r['ROC_AUC'] for r in fold_rows if r['Configuration'] == name]
        perf.append({'Configuration': name, 'Label': CONFIG_LABELS[name], 'Constructs': '|'.join(cons),
                     'N_IBM': int((y == 0).sum()), 'N_HR': int((y == 1).sum()),
                     'Majority_Domain_Reference_Accuracy': float(max((y == 0).mean(), (y == 1).mean())),
                     'Pooled_OOF_ROC_AUC': pm['ROC_AUC'], 'Pooled_OOF_Balanced_Accuracy': pm['Balanced_Accuracy'],
                     'Sensitivity_HR': pm['Sensitivity_HR'], 'Sensitivity_IBM': pm['Sensitivity_IBM'],
                     'Fold_AUC_Min': min(fa), 'Fold_AUC_Max': max(fa), 'Convergence_Warnings': conv[name]})
        fp = pd.DataFrame(fold_perm)
        for k in cons:
            pooled_auc, pooled_ba = [], []
            for r in range(SPEC['Perm_Repeats']):
                require(not np.isnan(perm_oof[k][r]).any(), 'incomplete permuted OOF ' + name + '/' + k)
                mp = metrics(y, perm_oof[k][r], SPEC['Threshold'])
                pooled_auc.append(pm['ROC_AUC'] - mp['ROC_AUC'])
                pooled_ba.append(pm['Balanced_Accuracy'] - mp['Balanced_Accuracy'])
                draw_rows.append({'Configuration': name, 'Construct': k, 'Repeat': r + 1,
                                  'Pooled_AUC_Drop': pooled_auc[-1], 'Pooled_BA_Drop': pooled_ba[-1]})
            sub = fp[fp['Construct'] == k]
            imp_rows.append({'Configuration': name, 'Construct': k, 'Construct_Label': LABELS[k],
                             'Pooled_AUC_Drop_Mean': float(np.mean(pooled_auc)), 'Pooled_AUC_Drop_SD': float(np.std(pooled_auc, ddof=1)),
                             'Pooled_AUC_Drop_Min': float(np.min(pooled_auc)), 'Pooled_AUC_Drop_Max': float(np.max(pooled_auc)),
                             'Pooled_BA_Drop_Mean': float(np.mean(pooled_ba)), 'Pooled_BA_Drop_SD': float(np.std(pooled_ba, ddof=1)),
                             'Fold_Mean_AUC_Drop': float(sub.groupby('Fold')['AUC_Drop'].mean().mean()),
                             'Fold_Mean_BA_Drop': float(sub.groupby('Fold')['BA_Drop'].mean().mean()),
                             'Permutations_Per_Fold': SPEC['Perm_Repeats']})
        for i in range(len(y)):
            oof_rows.append({'Configuration': name, 'Row_ID': data['Row_ID'].iat[i], 'Domain': int(y[i]), 'Fold': int(folds[i]), 'P_HR': float(oof[i])})
        log('%-20s pooled AUC %.3f | balanced accuracy %.3f | fold AUC %.3f-%.3f'
            % (name, pm['ROC_AUC'], pm['Balanced_Accuracy'], min(fa), max(fa)))
    return {'Performance': perf, 'Folds': fold_rows, 'Importance': imp_rows, 'Draws': draw_rows, 'OOF': oof_rows,
            'Fold_Assignment_SHA256': fold_sig, 'Fold_Sizes': dict(Counter(folds.tolist())),
            'Fold_Domain_Counts': {int(f): {'IBM': int(((folds == f) & (y == 0)).sum()), 'HR': int(((folds == f) & (y == 1)).sum())} for f in range(1, 6)}}

# ---------------------------------------------------------------- figure
COLORS = {'STRICT_WITH_COMP': '#257de0', 'STRICT_NO_COMP': '#f47230', 'EXPANDED_WITH_COMP': '#00b894', 'EXPANDED_NO_COMP': '#f2a600'}
MARKERS = {'STRICT_WITH_COMP': 'o', 'STRICT_NO_COMP': 's', 'EXPANDED_WITH_COMP': 'D', 'EXPANDED_NO_COMP': '^'}

def figure(res, out_stem):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 8, 'axes.edgecolor': '#666666', 'axes.labelcolor': '#191919',
                         'xtick.color': '#666666', 'ytick.color': '#666666', 'svg.fonttype': 'none', 'pdf.fonttype': 42})
    perf = pd.DataFrame(res['Performance']).set_index('Configuration')
    folds = pd.DataFrame(res['Folds'])
    imp = pd.DataFrame(res['Importance'])
    order = list(CONFIGS)
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.16, 3.1), gridspec_kw={'width_ratios': [1, 1.25]})
    for i, c in enumerate(order):
        fa = folds[folds['Configuration'] == c]['ROC_AUC']
        a.hlines(i, fa.min(), fa.max(), color=COLORS[c], lw=2, alpha=0.45)
        a.scatter(fa, [i] * len(fa), s=9, color='#666666', zorder=3, linewidths=0)
        v = perf.loc[c, 'Pooled_OOF_ROC_AUC']
        a.scatter([v], [i], s=46, marker=MARKERS[c], color=COLORS[c], edgecolors='white', linewidths=0.8, zorder=4)
        a.text(max(v, fa.max()) + 0.015, i, '%.2f' % v, va='center', ha='left', fontsize=7, color='#191919')
    a.axvline(0.5, color='#666666', lw=0.8, ls='--')
    a.set_yticks(range(len(order)))
    a.set_yticklabels([CONFIG_LABELS[c] for c in order])
    a.set_xlim(0.4, 1.08)
    a.set_ylim(len(order) - 0.5, -0.5)
    a.set_xlabel('Out-of-fold ROC-AUC (HR=1)')
    a.set_title('a  Dataset-origin separability', loc='left', fontsize=8.5, fontweight='bold')
    cons = EXPANDED
    for c in order:
        sub = imp[imp['Configuration'] == c].set_index('Construct')
        ys = [cons.index(k) + {'STRICT_WITH_COMP': -0.27, 'STRICT_NO_COMP': -0.09, 'EXPANDED_WITH_COMP': 0.09, 'EXPANDED_NO_COMP': 0.27}[c]
              for k in sub.index]
        b.errorbar(sub['Pooled_AUC_Drop_Mean'], ys, xerr=[sub['Pooled_AUC_Drop_Mean'] - sub['Pooled_AUC_Drop_Min'],
                   sub['Pooled_AUC_Drop_Max'] - sub['Pooled_AUC_Drop_Mean']], fmt=MARKERS[c], ms=4.5, color=COLORS[c],
                   ecolor=COLORS[c], elinewidth=1, capsize=0, label=CONFIG_LABELS[c], markeredgecolor='white', markeredgewidth=0.6)
    b.axvline(0, color='#666666', lw=0.8)
    b.set_yticks(range(len(cons)))
    b.set_yticklabels([LABELS[k] for k in cons])
    b.invert_yaxis()
    b.set_xlabel('Drop in out-of-fold ROC-AUC when construct is permuted')
    b.set_title('b  Held-out construct permutation importance', loc='left', fontsize=8.5, fontweight='bold')
    b.legend(fontsize=6.5, frameon=False, loc='lower right')
    for ax in (a, b):
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='x', color='#e6e6e6', lw=0.6)
        ax.set_axisbelow(True)
    fig.tight_layout()
    paths = []
    for ext, kw in [('svg', {}), ('pdf', {}), ('png', {'dpi': 300})]:
        p = Path(str(out_stem) + '.' + ext)
        fig.savefig(p, bbox_inches='tight', **kw)
        paths.append(p)
    plt.close(fig)
    return paths

CAPTION = ('Dataset-origin diagnostic (IBM, n=1,470, versus HR Primary, n=279). (a) Pooled out-of-fold ROC-AUC of a fixed '
           'L2 logistic classifier (C=1, balanced class weights, five stratified folds, seed 61206) predicting dataset origin '
           'for four prespecified feature specifications; grey dots and the line show the five fold AUCs; dashed line marks 0.5. '
           '(b) Mean decrease in pooled out-of-fold ROC-AUC when all encoded columns of one construct are jointly permuted '
           'within each held-out fold (20 permutations, seed 61207); bars span the minimum and maximum over permutations. '
           'Higher values indicate that the construct contributes more to distinguishing the datasets under this diagnostic. '
           'The classifier predicts dataset origin, not attrition; separability does not by itself explain transfer performance.')

def finish(c, res, data_info):
    out = c['Out']
    table(out / 'results/Domain_Diagnostic_Performance.csv', res['Performance'])
    table(out / 'results/Domain_Diagnostic_Fold_Metrics.csv', res['Folds'])
    table(out / 'results/Domain_Construct_Permutation_Importance.csv', res['Importance'])
    table(out / 'results/Domain_Permutation_Draws.csv', res['Draws'])
    table(out / 'private/Domain_OOF_Predictions_RESTRICTED.csv', res['OOF'])
    stem = out / 'figures/Fig_Domain_Origin_Diagnostic'
    figs = figure(res, stem)
    (out / 'figures/Fig_Domain_Origin_Diagnostic_Caption.txt').write_text(CAPTION, encoding='utf-8')
    put(out / 'reports/Data_Binding.json', data_info)
    put(out / 'reports/Fold_Assignment.json', {'SHA256': res['Fold_Assignment_SHA256'], 'Sizes': res['Fold_Sizes'],
                                               'Domain_Counts': res['Fold_Domain_Counts'], 'Reused_Across_Configurations': True})
    notes = {
        'Implementation_Conventions_Not_Stated_In_Plan': [
            'Rows sorted by (Domain, Row_ID) before StratifiedKFold so fold assignment is reproducible from IDs.',
            'Permutation RNG: NumPy PCG64 SeedSequence([61207, configuration_index, fold, construct_index]).',
            'Importance summarized two ways: pooled out-of-fold AUC/BA drop per permutation (primary display) and mean of fold-level drops.',
            'Raw columns of a construct are permuted together; one-hot columns therefore move together as the plan requires.'],
        'Not_Run': ['Optional employee-resampling interval (plan: optional).', 'All-311 HR extension (plan: unactivated).'],
        'Interpretation_Limits': ['High AUC shows distinguishability under this classifier and representation only.',
                                  'Low AUC would not establish equal distributions.',
                                  'With/without compensation contrasts describe incremental diagnostic contribution, not causation.']}
    put(out / 'reports/Implementation_Notes.json', notes)
    inv = []
    for p in sorted(out.rglob('*')):
        if p.is_file() and p.name not in ('Output_Inventory.csv', 'Step6_Domain_Origin_Receipt.json'):
            inv.append({'Relative_Path': str(p.relative_to(out)), 'SHA256': sha(p), 'Bytes': p.stat().st_size})
    table(out / 'reports/Output_Inventory.csv', inv)
    receipt = {'Status': 'COMPLETE', 'Phase': 'STEP6_PHASE8_DOMAIN_ORIGIN_DIAGNOSTIC', 'Completed_UTC': datetime.now(timezone.utc).isoformat(),
               'Frozen_Plan_Member': c.get('Frozen_Plan_Member'), 'Spec': SPEC, 'Configurations': CONFIGS,
               'Input_Pins': c['Pins'], 'Environment': c['Env'],
               'Headline': {r['Configuration']: {'AUC': round(r['Pooled_OOF_ROC_AUC'], 4), 'BA': round(r['Pooled_OOF_Balanced_Accuracy'], 4)}
                            for r in res['Performance']},
               'Output_Inventory': pin(out / 'reports/Output_Inventory.csv'),
               'Attrition_Models_Changed': False, 'Attrition_Labels_Used': False}
    put(out / 'reports/Step6_Domain_Origin_Receipt.json', receipt)
    print('FIGURES:', *[str(p) for p in figs], sep='\n  ')
    print('RECEIPT:', out / 'reports/Step6_Domain_Origin_Receipt.json', sha(out / 'reports/Step6_Domain_Origin_Receipt.json'))
    return receipt
