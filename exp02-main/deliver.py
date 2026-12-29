"""Build deliverables after audited completion of the frozen EXP-02 design."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

here=Path(__file__).resolve().parent
pub=here.parent
rdir=here/'results'
r=json.loads((rdir/'summary.json').read_text())
p=json.loads((rdir/'plan.json').read_text())
snapshot=json.loads((rdir/'manifest.json').read_text())
if not (r['blocks']==30 and r['episodes']==24720 and (here/'plan.json').read_bytes()==(rdir/'plan.json').read_bytes()):
    raise ValueError('Expected complete audited frozen plan')
for path,expected in snapshot.items():
    if sha256((rdir/path).read_bytes()).hexdigest()!=expected:
        raise ValueError(f'Checksum mismatch: {path}')
lo,hi=r['ci95']
def f(v,d=3):
    return f'{v:.{d}f}'.replace('.',',').replace('-','−')
def percentage(v): return f(100*v,1)+'%'
cells=r['final_q']
labels=dict(A='обидва фіксовані',B='лише стратегія',C='лише морфологія',D='обидва')
rows=[]
for m in 'ABCD':
    h=r['final_resource_headroom'][m]
    rows.append(f'| {m} | {labels[m]} | {f(cells[m])} | {percentage(h["mean_resource_fraction"])} | {percentage(h["max_resource_fraction"])} | {h["episodes_ge_95_percent"]}/{h["episode_count"]} |')
table='\n'.join(rows)
if r['p_two_sided']<.05:
    interp=('За цієї конфігурації спільний виграш був менший за суму окремих виграшів.' if r['mean_d']<0 else
            'За цієї конфігурації спільний виграш був більший за суму окремих виграшів.')
else:
    interp='Ці дані не дають достатніх підстав відхилити нульову гіпотезу; результат не доводить відсутності взаємодії.'
energy=('Виснаження не було, тому в цих епізодах енергетичний поріг не вплинув на дії або відбір; енергія є виміряним наслідком.'
        if not sum(r['depleted'].values()) else 'Виснаження спостерігалося; для інтерпретації зближень слід також враховувати фактичні активні агентокроки.')
e_rows='\n'.join(f'| {m} | {f(r["remaining_min"][m],2)} | {r["depleted"][m]} | {f(r["final_mean_energy_spent"][m],2)} | {f(r["final_mean_contact_entries"][m],1)} |' for m in 'ABCD')
pstr=(f(r['p_two_sided'],6) if r['p_two_sided']>=.000001 else f"{r['p_two_sided']:.3g}".replace('.',','))
md=f"""# Основний експеримент EXP‑02

**30 незалежних блоків A–D · 100 еволюційних переходів · 24 720 епізодів.**
Пілоти, сценарії з іншою кількістю ресурсів, перешкодами та перестановкою стратегій не входять у цю серію. Дизайн і аналіз зафіксовано до запуску в PROTOCOL.md та plan.json.

## Підтверджувальний результат

Для кожного блока усереднено продуктивність Q трьох кінцевих тестових світів у кожному режимі. Первинний показник d = Q_D − Q_C − Q_B + Q_A, в ресурсах за секунду. Зафіксований двобічний t-тест (α=0,05): **середній d = {f(r['mean_d'])} ресурсу/с**, 95% ДІ **[{f(lo)}; {f(hi)}]**, df={r['df']}, p={pstr}. {interp} Півширина інтервалу {f(r['ci95_halfwidth'])} при плановій цілі 0,05 ресурсу/с. Одиниця аналізу — блок. Інтервал і тест спираються на незалежність і приблизну нормальність блокових контрастів.

| Режим | Еволюція компонентів | Q (ресурсів/с) | Середня частка запасу | Максимум | Кінцеві тести ≥95% |
|---|---|---:|---:|---:|---:|
{table}

Контраст враховує переваги B і C, тому його знак не показує, чи D кращий за A. Адитивний прогноз для D дорівнює Q_B + Q_C − Q_A = {f(cells['B']+cells['C']-cells['A'])} ресурсу/с; спостережений Q_D = {f(cells['D'])}. Апріорна стеля для окремого епізоду — 500 / 200 = 2,5 ресурсу/с. Вичерпання запасу або наближення до стелі може впливати на видимі виграші; ці дані не відокремлюють такий ефект від взаємодії правил. Окремий запуск за більшого запасу потрібен для перевірки чутливості. Навіть тоді зміна запасу змінює не лише стелю, а й доступність ресурсів.

## Діагностика, не заміна тесту

- Початковий d = {f(r['mean_initial_d'])}; середня зміна d = {f(r['mean_change_d'])} ресурсу/с. Кінцевий контраст охоплює відмінності початкових популяцій і подальший відбір. Зміна контрасту наведена окремо.
- Середні основні ефекти за двома рівнями іншого чинника: морфологія {f(r['average_morphology_main_effect'])}, стратегія {f(r['average_strategy_main_effect'])} ресурсу/с.
- SD блокових контрастів: {f(r['sd_d'])}; середні при почерговому виключенні одного блока від {f(r['leave_one_block_out_range'][0])} до {f(r['leave_one_block_out_range'][1])}. Жоден блок не вилучено з основної оцінки.
- Межі генів: {r['final_exact_bound_active']} із {r['final_active_gene_values']} кінцевих дозволених значень рівно на 0/1, ще {r['final_near_bound_active']} на відстані до 0,05 від межі.

| Режим | Мін. залишок енергії (усі фази) | Виснажень (усі фази) | Середні енерговитрати агента (фінал) | Середні входи пар у зближення (фінал) |
|---|---:|---:|---:|---:|
{e_rows}

{energy} Контакти, частку близьких паро-кроків та активні агентокроки див. в episodes_all.csv; це різні величини.

## Відтворюваність

Ядро C++20 v0.2.1; контрольні точки фіксують генотипи кожні п'ять переходів. Використовується та сама збірка, що в повному пілоті; її хеш наведено в plan.json. Для побітового відтворення потрібна відповідна збірка. За незалежної перебудови спочатку зафіксуйте власний план і хеш; компілятор та бібліотека C++ можуть змінювати реалізацію випадкових розподілів.

- PROTOCOL.md, plan.json: протокол і незмінні параметри.
- results/block_contrasts.csv і results/holdout_cell_means.csv: таблиці по блоках.
- results/gene_bounds.csv і results/episodes_all.csv: покрокова діагностика й усі епізоди.
- results/manifest.json: хеші агрегатів і сирих файлів із окремих ZIP.
- model/, resume.py, audit.py: код, запуск, аудит. Аудит перевіряє покриття всіх комірок, блокування генів, відповідність seed, відсутність перетину незалежних блоків, парування і внутрішню узгодженість метрик.
"""
(here/'REPORT.md').write_text(md,encoding='utf-8')
with (rdir/'block_contrasts.csv').open() as fcsv:
    v=[float(x['d_final']) for x in csv.DictReader(fcsv)]
xmin=min(0,lo,*v)-.012; xmax=max(0,hi,*v)+.012
pos=lambda x: 86+552*(x-xmin)/(xmax-xmin)
pts=''.join(f'<circle cx="{pos(x):.2f}" cy="{111+(i%5-2)*9}" r="3.5" fill="#285b87" opacity=".7"/>' for i,x in enumerate(v))
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="700" height="240" viewBox="0 0 700 240" font-family="DejaVu Sans,sans-serif">
<rect width="700" height="240" fill="#fff"/>
<text x="32" y="36" font-size="21" font-weight="bold" fill="#17283b">EXP‑02: контраст взаємодії</text>
<text x="32" y="62" font-size="13" fill="#425163">30 незалежних блоків; кожна точка — один блок A–D</text>
<line x1="{pos(0)}" x2="{pos(0)}" y1="79" y2="177" stroke="#7a889c" stroke-dasharray="4,3"/>
<line x1="{pos(xmin)}" x2="{pos(xmax)}" y1="141" y2="141" stroke="#e4e9ef"/>
{pts}<line x1="{pos(lo)}" x2="{pos(hi)}" y1="161" y2="161" stroke="#156e56" stroke-width="3"/>
<circle cx="{pos(r['mean_d'])}" cy="161" r="6" fill="#156e56"/>
<text x="32" y="196" font-size="13" fill="#17283b">Середнє {f(r['mean_d'])}; 95% ДІ [{f(lo)}; {f(hi)}] ресурсу/с</text>
<text x="32" y="218" font-size="13" fill="#425163">Вертикальна лінія = нульовий контраст</text>
</svg>'''
(here/'contrast.svg').write_text(svg,encoding='utf-8')
prefix='evolutionary-mas-exp02-main'
files=[]
model=pub/'exp02-sizing'/'checkpoint-model'
if not model.is_dir(): model=here/'model'
summary=pub/f'{prefix}.zip'
with ZipFile(summary,'w',ZIP_DEFLATED,compresslevel=6) as z:
    for file in ('REPORT.md','contrast.svg','PROTOCOL.md','plan.json','frozen.sha256','resume.py','audit.py','deliver.py','checkpoint-verification.txt'):
        z.write(here/file,file)
    for file in rdir.iterdir():
        if file.is_file() and file.name!='runner.lock': z.write(file,'results/'+file.name)
    for file in model.rglob('*'):
        rel=file.relative_to(model)
        if file.is_file() and not {'build','__pycache__'} & set(rel.parts):
            z.write(file,'model/'+str(rel))
files.append(summary)
for i in range(0,len(p['blocks']),6):
    file=pub/f'{prefix}-raw-{i//6+1}.zip'
    with ZipFile(file,'w',ZIP_DEFLATED,compresslevel=6) as z:
        for b in p['blocks'][i:i+6]:
            for m in 'ABCD':
                for q in (rdir/'runs'/f'{b}-{m}').iterdir():
                    z.write(q,str(q.relative_to(here)))
    files.append(file)
for file in files:
    with ZipFile(file) as z:
        if z.testzip() is not None: raise RuntimeError(f'Corrupt archive: {file}')
    print(file,file.stat().st_size)
