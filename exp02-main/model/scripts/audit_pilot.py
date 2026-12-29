"""Check completeness, pair structure, outcome bounds and registered file hashes."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

folder = Path(sys.argv[1]).resolve()
exe = Path(sys.argv[2]).resolve() if len(sys.argv) >= 3 else None

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

plan = read(folder / "plan.json")
decision = read(folder / "decision.json")
assert set(plan["screening_seeds"]).isdisjoint(plan["confirmation_seeds"])
if exe:
    assert sha(exe) == plan["exe_sha256"]

checked = 0
for label, table, count in (("screen", "screening_runs.csv", decision["screening_runs"]),
                             ("confirm", "confirmation_runs.csv", decision["confirmation_runs"])):
    if count == 0:
        assert not (folder / table).exists()
        continue
    with (folder / table).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == count
    pairs = {}
    for row in rows:
        side, supply, scale, seed = (int(row["side"]), int(row["supply"]),
                                      float(row["social_scale"]), int(row["seed"]))
        key = (side, supply, seed)
        assert seed in plan["screening_seeds" if label == "screen" else "confirmation_seeds"]
        scales = pairs.setdefault(key, set())
        assert scale not in scales
        scales.add(scale)
        run = folder / "episodes" / f"{label}_{side}_{supply}_{int(100*scale)}_{seed}"
        summary, config, meta = map(read, (run/"summary.json", run/"config.json", run/"metadata.json"))
        for file, col in (("timeseries.csv", "timeseries"), ("config.json", "config"), ("summary.json", "summary")):
            assert sha(run / file) == row[col+"_sha256"], run
        assert config["social_scale"] == scale and config["resources"] == supply
        assert config["seed"] == seed and config["width"] == config["height"] == side
        assert meta["seed"] == seed and meta["status"] == "complete"
        assert 0 <= summary["collected"] <= supply
        assert 0 <= summary["resource_fraction"] <= 1
        assert 0 <= summary["cumulative_isolation"] <= 1
        assert abs(summary["resource_fraction"] - summary["collected"]/supply) < 1e-12
        assert abs(summary["q_per_s"] - summary["collected"]/summary["duration_s"]) < 1e-12
        with (run/"timeseries.csv").open(newline="", encoding="utf-8") as f:
            measurements = list(csv.DictReader(f))
        assert [int(x["step"]) for x in measurements] == list(range(0, 2001, 10))
        assert all(int(a["collected"]) <= int(b["collected"]) for a,b in zip(measurements, measurements[1:]))
        assert int(measurements[-1]["collected"]) == summary["collected"]
        checked += 1
    assert all(scales == set(plan["social_scales"]) for scales in pairs.values())
    if label == "confirm" and exe:
        s, r = decision["selection"]
        seed = plan["confirmation_seeds"][0]
        run = folder/"episodes"/f"confirm_{s}_{r}_100_{seed}"
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "replay"
            subprocess.run([str(exe), "--config", str(run/"config.json"), "--output", str(output)], check=True)
            for name in ("config.json", "timeseries.csv", "summary.json", "metadata.json"):
                assert (run/name).read_bytes() == (output/name).read_bytes(), name
print(f"Integrity and pairing checked for {checked} episodes.")
