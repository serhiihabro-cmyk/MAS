import argparse,csv,concurrent.futures,math,subprocess,pathlib,json,hashlib,os
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument('--runs',type=Path,required=True)
ap.add_argument('--binary',type=Path,required=True)
ap.add_argument('--out',type=Path,required=True)
ap.add_argument('--jobs',type=int,default=8)
a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
fields=['block','mode','phase','generation','replicate','world_seed','q','final_polarization','final_clusters','cumulative_isolation','compactness','largest_cluster_share','mean_degree','zero_neighbor_fraction']
def read(p):
 with p.open(newline='') as f:return list(csv.DictReader(f))
def go(path):
 b,m=path.name.split('-');dest=a.out/(path.name+'.csv')
 if dest.exists():return
 old=[r for r in read(path/'episodes.csv') if r['phase'].startswith('holdout')]
 assert len(old)==6
 genes={0:[],100:[]}
 with (path/'genomes.csv').open(newline='') as f:
  for r in csv.DictReader(f):
   g=int(r['generation'])
   if g in genes:genes[g].append(list(r.values())[2:])
 assert all(len(v)==100 for v in genes.values())
 inp=''.join(r['generation']+' '+r['world_seed']+'\n'+'\n'.join(' '.join(x) for x in genes[int(r['generation'])])+'\n' for r in old)
 res=subprocess.run([str(a.binary.resolve())],input=inp,text=True,capture_output=True,check=True)
 lines=res.stdout.splitlines()
 assert len(lines)==6
 total=[]
 for o,line in zip(old,lines):
  g,seed,*v=line.split(',')
  assert g==o['generation'] and seed==o['world_seed']
  for new,k in zip(v[:4],fields[6:10]):
   assert math.isclose(float(new),float(o[k]),rel_tol=1e-12,abs_tol=1e-12),(path,k,new,o[k])
  total.append(dict(zip(fields,[b,m,o['phase'],g,o['replicate'],seed,*v])))
 temp=dest.with_suffix('.tmp')
 with temp.open('w',newline='') as f:
  w=csv.DictWriter(f,fields);w.writeheader();w.writerows(total)
 os.replace(temp,dest)
paths=sorted(a.runs.iterdir())
assert len(paths)==120
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
 for j,_ in enumerate(pool.map(go,paths),1):
  if j%10==0:print(j,'/ 120 cells',flush=True)
allrows=[r for p in paths for r in read(a.out/(p.name+'.csv'))];assert len(allrows)==720
with (a.out.parent/'heldout_replay.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fields);w.writeheader();w.writerows(allrows)
print('720 episodes matched 4 common metrics; no retraining')
