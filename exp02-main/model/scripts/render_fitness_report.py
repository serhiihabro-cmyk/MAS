"""Render the pilot result supplement for the report."""
import csv
import json
from pathlib import Path
import sys

path=Path(sys.argv[1])
with (path/'summary.csv').open(encoding='utf-8',newline='') as f:
    summary=list(csv.DictReader(f))
with (path/'blocks.csv').open(encoding='utf-8',newline='') as f:
    blocks=list(csv.DictReader(f))
decision=json.loads((path/'decision.json').read_text(encoding='utf-8'))
name={'resource_only':'Тільки ресурс','moderate':'Помірні штрафи','strong':'Посилені штрафи'}
def n(x,k=2):return f'{float(x):.{k}f}'.replace('.',',')
print('## Результати пілоту\n')
print(f"Завершено **{decision['episodes']} епізодів**: 144 навчальних і 72 для оцінювання початкової та фінальної популяцій. Одиниця зіставлення — блок, їх чотири. У таблиці наведено фінальні середні за блоками.\n")
print('| Варіант | Q, ресурсів/с | Енерговитрати на агента | Події зближення за епізод | ΔQ проти контролю, діапазон пар |')
print('|---|---:|---:|---:|---:|')
for r in summary:
    a=[n(r['q_final_mean'],3),n(r['mean_energy_spent_final_mean']),
       n(r['contact_events_final_mean'],1),n(r['q_final_paired_min'],3)+' … '+n(r['q_final_paired_max'],3)]
    print('| '+' | '.join([name[r['variant']],*a])+' |')
print()
if decision['provisional']:
    r=next(x for x in summary if x['variant']==decision['provisional'])
    q,e,c=(100*float(r[k+'_final_ratio_vs_resource_only']) for k in ('q','mean_energy_spent','contact_events'))
    print(f"**Попередній вибір: {name[r['variant']].lower()}.** Порівняно з відбором лише за ресурсами, "
          f"продуктивність становила {n(q,1)}%, енерговитрати {n(e,1)}%, зближення {n(c,1)}%. "
          "Це кандидат для наступного пілоту, а не остаточно зафіксована пристосованість.")
else:
    print('**Ваги не фіксуємо:** жоден варіант штрафів не пройшов обидві частини правила. '
          'Наступний пілот має охопити окремо енергетичний штраф і штраф за зближення, оскільки тут вони змінювалися разом.')
print()
print('Контраст наведено як мінімум і максимум за чотирма парними блоками, не як довірчий інтервал. '
      'Не можна розділити внесок двох штрафів: у цій серії їх збільшували одночасно. '
      'Показник контактів залежить від активності та розміщення популяції; менше зближень не обов’язково означає кращу кооперацію. '
      'Ці дані не перевіряють гіпотезу M×S. Наступний крок: окремий факторний пілот для оцінювання '
      'розкиду блокового контрасту (D−C)−(B−A) і планування незалежних блоків основної серії.')
