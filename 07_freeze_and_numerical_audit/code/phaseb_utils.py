
import hashlib, json, csv, os
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

def sha256_file(p, chunk=8 * 1024 * 1024):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''): h.update(b)
    return h.hexdigest()

def sha256_bytes(b): return hashlib.sha256(b).hexdigest()

def read_csv_safe(p, **kw):
    """Read a CSV as text first; never coerces silently. Returns (df, error)."""
    try:
        return pd.read_csv(p, dtype=str, keep_default_na=False, **kw), None
    except Exception as e:
        return None, f'{type(e).__name__}: {e}'

def read_json_safe(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8')), None
    except Exception as e:
        return None, f'{type(e).__name__}: {e}'

def write_output(df_or_text, path, log_path):
    """Write an audit output (never overwrites) and log its SHA-256."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    if isinstance(df_or_text, pd.DataFrame):
        df_or_text.to_csv(path, index=False, quoting=csv.QUOTE_MINIMAL)
    else:
        path.write_text(df_or_text, encoding='utf-8')
    h = sha256_file(path)
    new = not Path(log_path).exists()
    with open(log_path, 'a', newline='') as f:
        w = csv.writer(f)
        if new: w.writerow(['Written_UTC', 'Path', 'Bytes', 'SHA256'])
        w.writerow([datetime.now(timezone.utc).isoformat(), str(path), path.stat().st_size, h])
    return h

def checkpoint_done(ckdir, name):  return (Path(ckdir) / f'{name}.done.json').exists()
def mark_done(ckdir, name, info):  (Path(ckdir) / f'{name}.done.json').write_text(json.dumps(info, indent=2, default=str))
