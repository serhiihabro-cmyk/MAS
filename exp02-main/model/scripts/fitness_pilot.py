#!/usr/bin/env python3
"""Reproduce the exploratory, blocked fitness-weight pilot (standard library only)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
from statistics import mean
import subprocess

BLOCKS=(51001,51007,51013,51031)
WEIGHTS={'resource_only': (0.,0.), 'moderate': (.25,.10), 'strong': (.75,.30)}
FIELDS=('q','mean_energy_spent','contact_events','final_polarization','cumulative_isolation')

def rows(path):
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))

def write(path, data):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)

def jwrite(path, data):
    path.write_text(json.dumps(data,indent=2)+'\n', encoding='utf-8')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--exe',type=Path,required=True)
    cli.add_argument('--output',type=Path,required=True)
    cli.add_argument('--workers',type=int,default=4)
    args=cli.parse_args(); exe=args.exe.resolve(); out=args.output.resolve()
    out.mkdir(parents=True)
    budget={'generations':6,'train':2,'test':3}
    jwrite(out/'plan.json',dict(blocks=BLOCKS,weights=WEIGHTS,budget=budget,mode='D',
         rule='Prefer moderate, then strong, if Q ratio >= .95 and contacts <= .90 or energy <= .95 vs resource_only; otherwise do not freeze.',
         executable_sha256=sha(exe)))
    (out/'runs').mkdir()
    def run(job):
        label,b=job; e,c=WEIGHTS[label]
        d=out/'runs'/f'{label}_{b}'
        cmd=[str(exe),'--mode','D','--block',str(b),'--beta-e',str(e),'--beta-c',str(c),'--output',str(d)]
        for k,v in budget.items():cmd+=['--'+k,str(v)]
        subprocess.run(cmd,check=True)
        episodes=rows(d/'episodes.csv')
        groups={stage:[row for row in episodes if row['phase']==stage] for stage in ('train','holdout_initial','holdout_final')}
        train=tuple(int(row['world_seed']) for row in groups['train'])
        hold=tuple(int(row['world_seed']) for row in groups['holdout_final'])
        assert len(train)==budget['generations']*budget['train'] and len(hold)==budget['test']
        assert len(set(train+hold))==len(train+hold)
        assert hold==tuple(int(row['world_seed']) for row in groups['holdout_initial'])
        assert not set(train+hold)&{41001,41003,41007,41009,41011,41017,42001,42013,42017,42019,42023,42043}
        initial=[tuple(row.values())[2:] for row in rows(d/'genomes.csv') if row['generation']=='0']
        meta=json.loads((d/'metadata.json').read_text(encoding='utf-8'))
        assert meta['status']=='complete' and meta['block']==b and meta['beta_energy']==e and meta['beta_contact']==c
        generation=rows(d/'generations.csv')
        assert len(generation)==budget['generations']*meta['agents']
        for a in generation:
            assert abs(float(a['fitness'])-float(a['q_term'])+float(a['energy_term'])+float(a['contact_term']))<1e-12
        summary=dict(block=b,variant=label,beta_energy=e,beta_contact=c)
        for k in FIELDS:
            qi=mean(float(row[k]) for row in groups['holdout_initial'])
            qf=mean(float(row[k]) for row in groups['holdout_final'])
            summary.update({k+'_initial':qi,k+'_final':qf,k+'_change':qf-qi})
        for k in ('q_term','energy_term','contact_term'):
            summary[k+'_train_mean']=mean(float(row[k]) for row in generation)
        summary['resource_zero_train_fraction']=mean(float(row['collected'])==0 for row in generation)
        return summary,(train,hold,initial),{p.name:sha(p) for p in sorted(d.iterdir())}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        audit=list(pool.map(run,product(WEIGHTS,BLOCKS)))
    data=[r[0] for r in audit]
    by={(r['variant'],r['block']):r for r in data}
    dup={}
    for row,pair,files in audit:
        b=row['block']
        if b in dup: assert dup[b]==pair
        else: dup[b]=pair
    assert len({s for t,h,_ in dup.values() for s in t+h})==len(BLOCKS)*(budget['generations']*budget['train']+budget['test'])
    write(out/'blocks.csv',data)
    decisive=[]
    for variant in WEIGHTS:
        ds=[by[variant,b] for b in BLOCKS]
        summary={'variant':variant,'n_blocks':len(BLOCKS)}
        for k in FIELDS:
            for suffix in ('initial','final','change'):
                f=k+'_'+suffix
                summary[f+'_mean']=mean(row[f] for row in ds)
            f=k+'_final'
            old=mean(by['resource_only',b][f] for b in BLOCKS)
            summary[f+'_ratio_vs_resource_only']=summary[f+'_mean']/old if old else 1.
            paired=[by[variant,b][f]-by['resource_only',b][f] for b in BLOCKS]
            summary.update({f+'_paired_min': min(paired),f+'_paired_max': max(paired)})
        decisive.append(summary)
    acceptable=[x['variant'] for x in decisive[1:] if
         x['q_final_ratio_vs_resource_only']>=.95 and
         (x['contact_events_final_ratio_vs_resource_only']<=.90 or x['mean_energy_spent_final_ratio_vs_resource_only']<=.95)]
    write(out/'summary.csv',decisive)
    jwrite(out/'decision.json',dict(provisional=acceptable[0] if acceptable else None,
         acceptable=acceptable,episodes=len(audit)*(budget['generations']*budget['train']+2*budget['test']),
         individual_training_records=len(audit)*budget['generations']*100))
    jwrite(out/'manifest.json',dict(files={f"{r['variant']}_{r['block']}":files for r,_,files in audit}))
    print((out/'decision.json').read_text())

if __name__=='__main__':main()
