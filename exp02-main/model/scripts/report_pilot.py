"""Render the Ukrainian pilot report from the final verified CSVs."""
import csv
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
results = root / "results"
decision = json.loads((results/"decision.json").read_text())
screen, conf = decision["screening_runs"], decision["confirmation_runs"]
selected = decision["selection"]
method = (root/"pilot-method.md").read_text(encoding="utf-8")
def load(name):
    with (results/name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))
def dec(n, digits=1):
    return f"{n:.{digits}f}".replace(".", ",")
def percentage(row, field):
    return dec(100*float(row[field]))
def key(row):
    return [int(row["side"]), int(row["supply"])]
lines = [method, "## Фактичні результати", "",
         f"Завершено **{screen} епізоди відбору** й **{conf} епізодів підтвердження**."]
if selected is None:
    lines += ["Жодна комбінація не пройшла обидва критерії; базові параметри не рекомендовано фіксувати."]
else:
    s, r = selected
    eligible = ", ".join(f"{side}×{side} / {supply}" for side, supply in decision["eligible_screen"])
    lines += [f"На відборі пройшли: {eligible}.",
              f"Для підтвердження обрано **{s}×{s} / {r} ресурсів**.",
              ("На нових seed-ах обидва критерії виконано для всіх трьох множників." if decision["confirmed"] else
              "На нових seed-ах не всі критерії виконано. Цю конфігурацію не рекомендовано фіксувати без нового пілоту."),
              "", "Медіани для обраної конфігурації на нових seed-ах:", "",
              "| α | Ресурс зібрано, % | Ізоляція, % | Q, ресурсів/с |",
              "|---:|---:|---:|---:|"]
    for row in load("confirmation_summary.csv"):
        if key(row) != selected:
            continue
        lines += [f"| {dec(float(row['social_scale']))} | {percentage(row, 'resource_fraction_median')} | "
                  f"{percentage(row, 'cumulative_isolation_median')} | {dec(float(row['q_per_s_median']), 3)} |"]
    lines += ["", "Парні контрасти на підтвердженні (порівнюваний режим мінус α = 1):", "",
              "| α | Середня ΔQ, ресурсів/с | Мін.–макс. ΔQ за seed-ами |",
              "|---:|---:|---:|"]
    for row in load("paired_contrasts.csv"):
        if row["stage"] != "confirm" or key(row) != selected:
            continue
        vals = [dec(float(row[f"q_per_s_{label}_delta"]), 3) for label in ("mean","min","max")]
        lines += [f"| {dec(float(row['compared_scale']))} | {vals[0]} | {vals[1]} … {vals[2]} |"]
    lines += ["", "Наведений діапазон є розкидом парних різниць, а не довірчим інтервалом. "
              "Це результат вибраних локальних ваг і рівномірного середовища; не доказ того, що соціальні правила "
              "завжди корисні або шкідливі, і не оцінка ефекту еволюційної адаптації."]
    if decision["confirmed"]:
        lines += ["", f"**Рекомендація:** узяти {s}×{s}, {r} ресурсів і початковий множник α = 1 як відправну "
                  "конфігурацію для реалізації генетичного алгоритму; α < 1 лишити для контрольних втручань. "
                  "Перед EXP-02 окремо спланувати еволюційний пілот функції пристосованості, дисперсії "
                  "контрасту взаємодії та потрібної кількості незалежних блоків. Seed-и цієї серії не "
                  "використовувати в основному експерименті."]
lines += ["", "## Файли та відтворення", "",
          "- `results/plan.json` і `results/decision.json`: дизайн, критерії та рішення.",
          "- `results/*_runs.csv`: рядок на епізод; `*_summary.csv`: медіани й діапазони; "
          "`paired_contrasts.csv`: попарні різниці. `pilot_screening.png`: карта медіан для α = 1.",
          "- `results/inputs/` та `results/episodes/`: повні конфігурації, метадані, підсумки і часові ряди.",
          "- `evolutionary-mas-mvp/`: код і тести. Python 3 для запуску й аудиту, Matplotlib лише для рисунка.",
          "", "```sh",
          "cd evolutionary-mas-mvp",
          "cmake -S . -B build -DCMAKE_BUILD_TYPE=Release",
          "cmake --build build --config Release",
          "ctest --test-dir build -C Release --output-on-failure",
          "python scripts/run_pilot.py --exe build/mas_cli --base configs/baseline.json --output ../repeat --workers 4",
          "python scripts/audit_pilot.py ../repeat build/mas_cli",
          "python scripts/plot_pilot.py ../repeat",
          "```", "",
          "Команди з бінарним файлом наведено для Linux; у Windows вкажи `build/Release/mas_cli.exe` "
          "для Visual Studio або `build/mas_cli.exe` для MinGW/Ninja. У збірці з іншим компілятором "
          "чи стандартною бібліотекою не потрібно очікувати тотожних SHA-256.",
          "", "На Linux пройшов CTest 3/3. Часовий ряд базової конфігурації для seed 42 версії 0.1.1 "
          "збігся з версією 0.1.0 байт у байт. Аудит перевірив склад пар, повноту епізодів, SHA-256 "
          "і повтор одного епізоду підтвердження, якщо його було запущено.", ""]
(root/"README.md").write_text("\n".join(lines), encoding="utf-8")
