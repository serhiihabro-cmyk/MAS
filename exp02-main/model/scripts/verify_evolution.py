"""Smoke the four public modes, audit masks and replay the same block."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile

exe=Path(sys.argv[1]).resolve()
def lines(p):
    with p.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for label,mode in [(c,c) for c in 'ABCD']+[('repeat','D')]:
        p=root/label
        subprocess.run([str(exe),'--mode',mode,'--block','61007','--agents','24','--steps','35',
                        '--generations','3','--train','2','--test','2','--output',str(p)],check=True)
    expected={0,1,2,3,4,5,6,7,8,9}
    used={'A':set(),'B':set(range(4,10)),'C':set(range(4)),'D':expected}
    ledger=lines(root/'A'/'episodes.csv')
    training={int(r['world_seed']) for r in ledger if r['phase']=='train'}
    held={int(r['world_seed']) for r in ledger if r['phase']!='train'}
    assert len(training)==6 and len(held)==2 and training.isdisjoint(held)
    keys=list(ledger[0])[:4]
    plan=[[r[k] for k in keys] for r in ledger]
    genes=lambda mode: [list(row.values())[2:] for row in lines(root/mode/'genomes.csv')]
    base=genes('A')[0]
    for mode in used:
        g=genes(mode)
        assert len(g)==24*4
        assert all(all(row[i]==base[i] for i in expected-used[mode]) for row in g)
        if mode!='A':
            assert any(g[i]!=g[0] for i in range(1,24))
            assert g[:24]!=g[-24:]
        assert [[r[k] for k in keys] for r in lines(root/mode/'episodes.csv')]==plan
    for f in (root/'D').iterdir():
        assert f.read_bytes()==(root/'repeat'/f.name).read_bytes(), f.name
print('Evolution CLI: all four masks, matched seeds, differential evolution and byte-identical replay verified.')
