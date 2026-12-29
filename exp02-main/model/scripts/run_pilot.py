#!/usr/bin/env python3
"""Pre-evolution EXP-01 pilot, using Python standard library and the C++ CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
from statistics import mean, median
import subprocess

SCREEN = (41001, 41003, 41007, 41009, 41011, 41017)
CONFIRM = (42001, 42013, 42017, 42019, 42023, 42043)
SIDES = (160, 200, 240)
RESOURCES = (300, 500, 700)
SCALES = (0.0, 0.5, 1.0)
ANCHOR = (200, 500)
KEYS = ('resource_fraction', 'cumulative_isolation', 'q_per_s',
        'final_polarization', 'final_components')
CRITERIA = {'collect_min': .40, 'collect_max': .85, 'isolation_min': .10,
            'isolation_max': .40, 'selection_rule': 'closest to 200×200 and 500 resources, no ranking by Q or ablation direction'}

def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')

def write_csv(path, data):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def aggregate(rows, scales=SCALES):
    result = []
    for side, supply in sorted({(r['side'], r['supply']) for r in rows}):
        for scale in scales:
            subset = [r for r in rows if (r['side'], r['supply'], r['social_scale']) == (side, supply, scale)]
            row = dict(stage=subset[0]['stage'], side=side, supply=supply, social_scale=scale, n_seeds=len(subset))
            for k in KEYS:
                values = [r[k] for r in subset]
                row.update({k+'_median': median(values), k+'_min': min(values), k+'_max': max(values)})
            result.append(row)
    return result

def contrasts(rows):
    result = []
    for stage, side, supply in sorted({(r['stage'], r['side'], r['supply']) for r in rows}):
        subset = [r for r in rows if (r['stage'], r['side'], r['supply']) == (stage, side, supply)]
        data = {(r['seed'], r['social_scale']): r for r in subset}
        seeds = sorted({r['seed'] for r in subset})
        for scale in (0., .5):
            result.append(dict(stage=stage, side=side, supply=supply, compared_scale=scale,
                n_pairs=len(seeds), **{
                    field+'_'+stat: fn([data[s, scale][field]-data[s, 1.][field] for s in seeds])
                    for field in KEYS for stat, fn in (('mean_delta', mean), ('min_delta', min), ('max_delta', max))
                }))
    return result

def eligibility(aggregated, geometry):
    rows = [x for x in aggregated if (x['side'], x['supply']) == geometry]
    return all(CRITERIA['collect_min'] <= x['resource_fraction_median'] <= CRITERIA['collect_max']
               and CRITERIA['isolation_min'] <= x['cumulative_isolation_median'] <= CRITERIA['isolation_max']
               for x in rows)

def ranking(geometry):
    side, supply = geometry
    return (abs(side-200)/40 + abs(supply-500)/200, abs(side-200), abs(supply-500), side, supply)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe', type=Path, required=True)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--workers', type=int, default=4)
    args=p.parse_args()
    exe, base, output = args.exe.resolve(), args.base.resolve(), args.output.resolve()
    baseline=json.loads(base.read_text(encoding='utf-8'))
    assert args.workers > 0
    output.mkdir(parents=True)
    plan = dict(baseline=baseline, screening_seeds=SCREEN, confirmation_seeds=CONFIRM, sides=SIDES,
                supplies=RESOURCES, social_scales=SCALES, acceptance=CRITERIA,
                fixed_denominator=True, exe_sha256=digest(exe), base_sha256=digest(base))
    write_json(output/'plan.json', plan)

    def task(job):
        stage, side, supply, scale, seed = job
        name=f'{stage}_{side}_{supply}_{int(scale*100)}_{seed}'
        directory=output/'episodes'/name
        config_path=(output/'inputs'/name).with_suffix('.json')
        config = dict(baseline, width=side, height=side, resources=supply, social_scale=scale,
                      seed=seed, social_off=False, clustered=False, obstacle_demo=False)
        write_json(config_path,config)
        subprocess.run([str(exe),'--config',str(config_path),'--output',str(directory)],
                       check=True,capture_output=True,text=True)
        summary=directory/'summary.json'
        row=json.loads(summary.read_text(encoding='utf-8'))
        assert row['supplied'] == supply and row['steps'] == config['steps']
        return dict(stage=stage,side=side,supply=supply,social_scale=scale,seed=seed,**row,
                    config_sha256=digest(directory/'config.json'),summary_sha256=digest(summary),
                    timeseries_sha256=digest(directory/'timeseries.csv'))

    (output/'inputs').mkdir()
    (output/'episodes').mkdir()
    geometries=list(product(SIDES, RESOURCES))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        screening=list(pool.map(task, (('screen',s,r,x,n) for (s,r),x,n in product(geometries,SCALES,SCREEN))))
        write_csv(output/'screening_runs.csv',screening)
        agg=aggregate(screening)
        write_csv(output/'screening_summary.csv',agg)
        eligible=[g for g in geometries if eligibility(agg,g)]
        decision=dict(eligible_screen=eligible, selection=None, confirmed=None, criteria=CRITERIA)
        if eligible:
            selection=min(eligible,key=ranking)
            shortlisted=[selection] + ([ANCHOR] if selection != ANCHOR else [])
            confirmation=list(pool.map(task,(('confirm',s,r,x,n) for (s,r),x,n in product(shortlisted,SCALES,CONFIRM))))
            write_csv(output/'confirmation_runs.csv',confirmation)
            conf=aggregate(confirmation)
            write_csv(output/'confirmation_summary.csv',conf)
            decision.update(selection=selection,confirmed=eligibility(conf,selection))
        else:
            confirmation=[]
        write_csv(output/'paired_contrasts.csv',contrasts(screening+confirmation))
        decision.update(screening_runs=len(screening),confirmation_runs=len(confirmation))
        write_json(output/'decision.json',decision)
        print(json.dumps(decision,ensure_ascii=False))

if __name__=='__main__':
    main()

