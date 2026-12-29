"""Audit pairing, masks, and diagnostics; summarize once per independent block."""
import csv
import json
import sys
from collections import defaultdict
from hashlib import sha256
from math import isclose, sqrt, atan2, sin, pi, inf
from pathlib import Path
from statistics import mean, stdev

root = Path(sys.argv[1])
plan = json.loads((root/'plan.json').read_text())
G, T, H, N, steps, dt = (plan[k] for k in ('generations','train','test','agents','steps','dt'))
expected = {('train',g,k) for g in range(G) for k in range(T)}
expected |= {(phase,g,k) for phase,g in [('holdout_initial',0),('holdout_final',G)] for k in range(H)}
codes = 'ABCD'
genekeys = 'm_range m_fov m_vmax m_amax s_separation s_alignment s_cohesion s_foraging s_avoidance s_exploration'.split()

def read(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))

def write(p, rows):
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def interaction(x):
    return x['D']-x['C']-x['B']+x['A']

require(plan['phase']=='EXP-02 confirmatory baseline' and plan['blocks']==list(range(60001,60031)), 'not frozen main plan')
require(plan['generations']==100 and plan['expected_episodes']==24720 and plan['obstacles']==[], 'main settings changed')
checkpoint=json.loads((root/'checkpoint_config.json').read_text())
require(checkpoint['execution_binary_sha256']==plan['execution_sha256'] and checkpoint['chunk']==5, 'checkpoint binary/settings changed')
require(len(list((root/'runs').iterdir()))==120, 'not all 120 cells')
def derive(block, role, index):
    mask=(1<<64)-1
    z=((block<<32)|(role<<24)|index)+0x9e3779b97f4a7c15
    z &= mask
    z=((z^(z>>30))*0xbf58476d1ce4e5b9)&mask
    z=((z^(z>>27))*0x94d049bb133111eb)&mask
    return z^(z>>31)

union = set()
blocks, cells, occupancy, episode_rows = [], [], [], []
for b in plan['blocks']:
    matched = None
    outcomes, initial_genes = defaultdict(dict), {}
    base = None
    for m in codes:
        p = root/'runs'/f'{b}-{m}'
        md = json.loads((p/'metadata.json').read_text())
        check = {**{k:plan[k] for k in ('agents','resources','width','height','steps','dt','generations','beta_energy','beta_contact')},
                 'mode':m,'block':b,'model':'0.2.1','status':'complete','train_replicates':T,'holdout_replicates':H}
        require(all(md.get(k)==v for k,v in check.items()), f'{p} metadata mismatch')
        ed = read(p/'episodes.csv')
        worlds = {(r['phase'],int(r['generation']),int(r['replicate'])):int(r['world_seed']) for r in ed}
        require(len(worlds)==len(ed) and worlds.keys()==expected, f'{p} episode coverage')
        require(all(seed==derive(b,2,g*T+j) if phase=='train' else seed==derive(b,4,j)
                    for (phase,g,j),seed in worlds.items()), f'{p} namespace derivation')
        if matched is None:
            matched = worlds
            uniq = set(worlds.values())
            require(len(uniq)==G*T+H and not uniq & union, f'{p} seed reuse')
            require(all(worlds['holdout_initial',0,j]==worlds['holdout_final',G,j] for j in range(H)), f'{p} time pairing')
            union.update(uniq)
        require(worlds==matched, f'{p} cross-mode pairing')
        for r in ed:
            q, fraction = float(r['q']),float(r['resource_fraction'])
            left, depleted, active = float(r['min_remaining_energy']),int(r['depleted_agents']),int(r['active_agent_steps'])
            require(0<=q<=plan['resources']/(steps*dt) and 0<=fraction<=1 and isclose(q*steps*dt,fraction*plan['resources']), f'{p} Q')
            require(0<=float(r['near_pair_step_fraction'])<=1 and float(r['contact_events'])>=0 and
                    isclose(float(r['contact_rate']),float(r['contact_events'])/(N*steps*dt)), f'{p} contact metrics')
            require(0<=left<=100 and (left==0)==(depleted>0) and (N-depleted)*steps+depleted<=active<=N*steps, f'{p} energy and exposure')
            episode_rows.append(dict(block=b,mode=m,**r))
        pop = read(p/'genomes.csv')
        require(len(pop)==(G+1)*N and {(int(r['generation']),int(r['individual'])) for r in pop}==
                {(g,i) for g in range(G+1) for i in range(N)}, f'{p} population coverage')
        fixed = [i for i in range(10) if m not in ('CD' if i<4 else 'BD')]
        gens = {g:[] for g in range(G+1)}
        for r in pop:
            g, i = int(r['generation']),int(r['individual'])
            x = tuple(float(r[k]) for k in genekeys)
            require(all(0<=v<=1 for v in x), f'{p} gene outside bounds')
            if g==i==0:
                if base is None:
                    base=x
                require(x==base, f'{p} reference mismatch')
            require(all(x[k]==base[k] for k in fixed), f'{p} fixed gene drift')
            if g==0:
                initial_genes[m,i]=x
            gens[g].append(x)
        for g, pop in gens.items():
            for k,key in enumerate(genekeys):
                v = [x[k] for x in pop]
                occupancy.append(dict(block=b,mode=m,generation=g,gene=key,enabled=k not in fixed,mean=mean(v),
                    exact_zero=v.count(0),exact_one=v.count(1),
                    near_zero=sum(0<x<=0.05 for x in v),near_one=sum(0.95<=x<1 for x in v)))
        scores = read(p/'generations.csv')
        require(len(scores)==G*N and all(isclose(float(r['fitness']),float(r['q_term'])) and
                    float(r['energy_term'])==float(r['contact_term'])==0 for r in scores), f'{p} fitness')
        require({(int(r['generation']),int(r['individual'])) for r in scores}==
                {(g,i) for g in range(G) for i in range(N)}, f'{p} score coverage')
        held=read(p/'heldout_individuals.csv')
        require(len(held)==2*H*N and {(r['phase'],int(r['replicate']),int(r['individual'])) for r in held}==
          {(phase,j,i) for phase in ('holdout_initial','holdout_final') for j in range(H) for i in range(N)}, f'{p} holdout individual coverage')
        for r in ed:
            if r['phase']=='train': continue
            people=[v for v in held if (v['phase'],v['replicate'])==(r['phase'],r['replicate'])]
            require(isclose(sum(float(x['collected']) for x in people),float(r['q'])*steps*dt) and
                    isclose(sum(float(x['contacts']) for x in people),2*float(r['contact_events'])) and
                    isclose(mean(float(x['energy_spent']) for x in people),float(r['mean_energy_spent'])) and
                    sum(float(x['energy_spent'])==100 for x in people)==int(r['depleted_agents']),
                    f'{p} held-out individual accounting')
        for phase in ('holdout_initial','holdout_final'):
            sample = [r for r in ed if r['phase']==phase]
            outcomes[phase][m] = mean(float(r['q']) for r in sample)
            cells.append(dict(block=b,mode=m,phase=phase,q=outcomes[phase][m],
                resource_fraction=mean(float(r['resource_fraction']) for r in sample),
                mean_energy_spent=mean(float(r['mean_energy_spent']) for r in sample),
                min_remaining_energy=min(float(r['min_remaining_energy']) for r in sample),
                depleted_agents=sum(int(r['depleted_agents']) for r in sample),
                contact_events=mean(float(r['contact_events']) for r in sample),
                near_pair_step_fraction=mean(float(r['near_pair_step_fraction']) for r in sample)))
        if m=='A':
            ii=[{k:v for k,v in r.items() if k not in ('phase','generation')} for r in ed if r['phase']=='holdout_initial']
            ff=[{k:v for k,v in r.items() if k not in ('phase','generation')} for r in ed if r['phase']=='holdout_final']
            require(ii==ff, f'{p} static control changed')
    for i in range(N):
        require(initial_genes['B',i][4:]==initial_genes['D',i][4:] and initial_genes['C',i][:4]==initial_genes['D',i][:4],
                f'{b} initial enabled components not matched')
    q0, q1 = (outcomes[x] for x in ('holdout_initial','holdout_final'))
    d0, d1 = interaction(q0),interaction(q1)
    blocks.append(dict(block=b,**{f'initial_{m}':q0[m] for m in codes},
                       **{f'final_{m}':q1[m] for m in codes},d_initial=d0,d_final=d1,d_change=d1-d0))
write(root/'block_contrasts.csv',blocks)
write(root/'holdout_cell_means.csv',cells)
write(root/'gene_bounds.csv',occupancy)
write(root/'episodes_all.csv',episode_rows)
d=[r['d_final'] for r in blocks]
ep_by_mode={m:[r for r in episode_rows if r['mode']==m] for m in codes}
final_cells={m:[r for r in cells if r['phase']=='holdout_final' and r['mode']==m] for m in codes}
require(len(d)==30 and len(episode_rows)==24720 and len(union)==6090,'incomplete audited main design')
p=json.loads((root/'provenance.json').read_text())
require(p['binary_sha256']==plan['execution_sha256'] and p['checkpoint_chunks']==5,'runtime binary/settings mismatch')
mu=mean(d)
s=stdev(d)
se=s/sqrt(len(d))
df=len(d)-1
half=2.045229642132703*se
t=abs(mu)/se if se else (inf if mu else 0.)
def student_tail(t, df):
    # Transform the Student density with t = sqrt(df)*cot(theta).
    # Two-sided probability is integral sin(theta)**(df-1) over
    # [0,atan2(sqrt(df),abs(t))] divided by the same integral over [0,pi/2].
    def integral(b):
        n=4096
        h=b/n
        return h/3*(sin(b)**(df-1)+sum((4 if j%2 else 2)*sin(h*j)**(df-1) for j in range(1,n)))
    return integral(atan2(sqrt(df),t))/integral(pi/2)
prob=student_tail(t,df)
require(abs(student_tail(2.045229642132703,29)-.05)<1e-10, 't-tail self check')
final_episodes={m:[r for r in ep_by_mode[m] if r['phase']=='holdout_final'] for m in codes}
q={m:mean(r['q'] for r in final_cells[m]) for m in codes}
loo=[mean(d[:i]+d[i+1:]) for i in range(len(d))]
result = dict(blocks=len(d),episodes=len(episode_rows),unique_worlds=len(union),mean_d=mu,sd_d=s,
  ci95=[mu-half,mu+half],ci95_halfwidth=half,t=(mu/se if se else None),df=df,p_two_sided=prob,
  mean_initial_d=mean(r['d_initial'] for r in blocks),mean_change_d=mean(r['d_change'] for r in blocks),
  contrast_block_range=[min(d),max(d)],leave_one_block_out_range=[min(loo),max(loo)],
  average_morphology_main_effect=((q['C']-q['A'])+(q['D']-q['B']))/2,
  average_strategy_main_effect=((q['B']-q['A'])+(q['D']-q['C']))/2,
  final_q=q,
  remaining_min={m:min(float(r['min_remaining_energy']) for r in ep_by_mode[m]) for m in codes},
  depleted={m:sum(int(r['depleted_agents']) for r in ep_by_mode[m]) for m in codes},
  final_mean_energy_spent={m:mean(float(r['mean_energy_spent']) for r in final_episodes[m]) for m in codes},
  final_mean_contact_entries={m:mean(float(r['contact_events']) for r in final_episodes[m]) for m in codes},
  final_resource_headroom={m:{'mean_resource_fraction':mean(float(r['resource_fraction']) for r in final_episodes[m]),
     'max_resource_fraction':max(float(r['resource_fraction']) for r in final_episodes[m]),
     'episodes_ge_95_percent':sum(float(r['resource_fraction'])>=.95 for r in final_episodes[m]),'episode_count':len(final_episodes[m])} for m in codes},
  final_exact_bound_active=sum(r['exact_zero']+r['exact_one'] for r in occupancy if r['enabled'] and r['generation']==G),
  final_near_bound_active=sum(r['near_zero']+r['near_one'] for r in occupancy if r['enabled'] and r['generation']==G),
  final_active_gene_values=sum(N for r in occupancy if r['enabled'] and r['generation']==G))
(root/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
manifest={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file() and p.name not in ('manifest.json','runner.lock')}
(root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(result,indent=2))
