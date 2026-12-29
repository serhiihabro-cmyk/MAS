"""Checkpoint evolutionary state after small, deterministic generation slices."""
import argparse, concurrent.futures, csv, fcntl, hashlib, json, os, subprocess, tempfile, time
from pathlib import Path

def atomic(path, payload):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(payload)
        p=f.name
    os.replace(p,path)

def frozen(path,data):
    if path.exists():
        if path.read_bytes()!=data:
            raise RuntimeError(f'Changed frozen input: {path.name}')
    else:
        atomic(path,data)

def read_pop(previous,g,n):
    with previous.open(newline='') as f:
        rr=[r for r in csv.reader(f) if r and r[0]==str(g)]
    if len(rr)!=n or any(len(r)!=12 or int(r[1])!=i for i,r in enumerate(rr)):
        raise RuntimeError(f'Incomplete resume population at generation {g}')
    return ''.join(' '.join(row[2:])+'\n' for row in rr)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary',required=True,type=Path)
    ap.add_argument('--plan',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--jobs',type=int,default=8)
    ap.add_argument('--chunk',type=int,default=5)
    a=ap.parse_args()
    p=json.loads(a.plan.read_text())
    G,N=p['generations'],p['agents']
    assert G>0 and a.chunk>0 and a.jobs>0
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    lock=(out/'runner.lock').open('a')
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: raise SystemExit('Runner already active')
    runs=out/'runs'
    runs.mkdir(exist_ok=True)
    checkpoints=out.parent/(out.name+'-checkpoints')
    checkpoints.mkdir(exist_ok=True)
    staging=out.parent/(out.name+'-staging')
    staging.mkdir(exist_ok=True)
    binary=a.binary.resolve()
    digest=hashlib.sha256(binary.read_bytes()).hexdigest()
    frozen(out/'plan.json',a.plan.read_bytes())
    frozen(out/'checkpoint_config.json',(json.dumps({'execution_binary_sha256':digest,
      'original_binary_sha256':p['binary_sha256'],'chunk':a.chunk,'schema':'slices-v1'},indent=2)+'\n').encode())
    start=time.monotonic()
    def work(key):
        b,m=key
        name=f'{b}-{m}'
        target=runs/name
        if target.exists():
            return b,m,float((target/'elapsed_seconds.txt').read_text())
        done=checkpoints/name
        done.mkdir(exist_ok=True)
        points=list(range(0,G,a.chunk))+[G]
        elapsed=0.
        for g,h in zip(points,points[1:]):
            end=done/f'{h:04d}'
            if not end.exists():
                temp=Path(tempfile.mkdtemp(prefix=f'{name}-{h}-',dir=staging))
                workdir=temp/'part'
                cmd=[str(binary),'--block',str(b),'--mode',m,'--generations',str(G),'--agents',str(N),
                     '--steps',str(p['steps']),'--train',str(p['train']),'--test',str(p['test']),
                     '--beta-e',str(p['beta_energy']),'--beta-c',str(p['beta_contact']),
                     '--output',str(workdir),'--start',str(g),'--until',str(h)]
                if g:
                    pin=temp/'population.txt'
                    pin.write_text(read_pop(done/f'{g:04d}'/'genomes.csv',g,N))
                    cmd+=['--population-in',str(pin)]
                t=time.monotonic()
                subprocess.run(cmd,stdout=subprocess.DEVNULL,check=True)
                read_pop(workdir/'genomes.csv',h,N)
                (workdir/'elapsed_seconds.txt').write_text(str(time.monotonic()-t)+'\n')
                workdir.rename(end)
                if g: pin.unlink()
                temp.rmdir()
                print(f'{name} checkpoint {h}/{G}',flush=True)
            elapsed+=float((end/'elapsed_seconds.txt').read_text())
        merged=Path(tempfile.mkdtemp(prefix=f'{name}-merged-',dir=staging))
        for fname in ('episodes.csv','generations.csv','genomes.csv','heldout_individuals.csv'):
            with (merged/fname).open('wb') as ff:
                for i,h in enumerate(points[1:]):
                    with (done/f'{h:04d}'/fname).open('rb') as part:
                        head=next(part)
                        if i==0: ff.write(head)
                        for row in part:
                            if fname=='genomes.csv' and h<G and row.startswith(str(h).encode()+b','):
                                continue
                            ff.write(row)
        (merged/'metadata.json').write_bytes((done/f'{G:04d}'/'metadata.json').read_bytes())
        (merged/'elapsed_seconds.txt').write_text(str(elapsed)+'\n')
        merged.rename(target)
        print(f'Committed {name}',flush=True)
        return b,m,elapsed

    tasks=[(b,m) for b in p['blocks'] for m in p['modes']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        metrics=list(pool.map(work,tasks))
    with (out/'timing.csv').open('w',newline='') as f:
        ow=csv.writer(f); ow.writerow(('block','mode','process_elapsed_seconds')); ow.writerows(metrics)
    atomic(out/'provenance.json',(json.dumps(dict(binary_sha256=digest,
        original_binary_sha256=p['binary_sha256'],checkpoint_chunks=a.chunk,jobs=a.jobs,
        wall_seconds=time.monotonic()-start,timing_scope='last launch only, no estimate if resuming'),indent=2)+'\n').encode())

if __name__=='__main__': main()
