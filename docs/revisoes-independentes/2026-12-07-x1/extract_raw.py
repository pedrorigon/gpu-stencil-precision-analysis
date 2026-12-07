"""Read-only extraction of per-trial metrics from the X1 raw execution (both sessions)."""
import csv, glob, json, os, sys
RAW = sys.argv[1]
OUT = sys.argv[2]
rows = []
for rows_csv in sorted(glob.glob(os.path.join(RAW, 'sessions/*/attempt-*/artifacts/trials/*/rows.csv'))):
    tdir = os.path.dirname(rows_csv)
    session = rows_csv.split('/sessions/')[1].split('/')[0]
    design = list(csv.DictReader(open(rows_csv)))
    assert len(design) == 1, rows_csv
    d = design[0]
    runs = list(csv.DictReader(open(os.path.join(tdir, 'stencil/runs.csv'))))
    assert len(runs) == 1, tdir
    r = runs[0]
    rec = {'session': session, 'trial_id': d['trial_id'], 'run_order': int(d['run_order']), 'replicate': d['replicate'],
           'seed': d['seed'], 'application': d['application'], 'strategy_id': d['strategy_id'], 'workload_id': d['workload_id'],
           'rounding_seed': r.get('rounding_seed'), 'stochastic': r.get('stochastic'), 'status': r.get('status')}
    for k in ('acc_relative_l2_error', 'acc_max_abs_error', 'acc_max_abs_error_rel_running_plane_max_interior',
              'acc_relative_l2_error_interior', 'acc_q_relative_l2_error_interior',
              'acc_q_max_abs_error_rel_running_plane_max_interior', 'acc_rmse', 'acc_criterion_pass',
              'acc_nonfinite_candidate', 'acc_nonfinite_reference', 'acc_mean_signed_error'):
        rec[k] = r.get(k)
    fdir = os.path.join(tdir, 'stencil/runs/fields')
    for side in ('candidate', 'reference'):
        for name in ('final_state.bin.sha256', 'final_state_q.bin.sha256'):
            p = os.path.join(fdir, side, name)
            rec[f'{side}_{name}'] = open(p).read().split()[0] if os.path.exists(p) else None
    res = json.load(open(os.path.join(fdir, 'candidate/result.json')))
    nd = res.get('numerical_diagnostics') or {}
    for field, counts in nd.items():
        if isinstance(counts, dict):
            for k, v in counts.items():
                rec[f'diag_{field}_{k}'] = v
    out = res.get('output') or {}
    rec['saturated_count'] = out.get('saturated_count')
    cfg = res.get('config') or {}
    rec['steps'] = cfg.get('steps') or cfg.get('nt')
    rec['logical'] = json.dumps(cfg.get('logical_formats'))
    rec['codec'] = json.dumps(cfg.get('storage_codec'))
    rows.append(rec)
keys = sorted({k for r in rows for k in r})
with open(OUT, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=keys)
    w.writeheader()
    w.writerows(rows)
print(len(rows), 'trials')
