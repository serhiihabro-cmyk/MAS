"""Integration checks of the public executable (Python standard library only)."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

exe, cfg = map(lambda x: Path(x).resolve(), sys.argv[1:])

def run(dest, *extra, config=cfg, success=True):
    completed = subprocess.run(
        [str(exe), "--config", str(config), "--output", str(dest), *extra],
        capture_output=True, text=True, check=False,
    )
    if (completed.returncode == 0) != success:
        raise RuntimeError(completed.stdout + completed.stderr)

def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    common = ("--agents", "24", "--resources", "40", "--steps", "43", "--trajectory")
    run(d / "a", *common)
    run(d / "b", *common, config=d / "a/config.json")
    for name in ("config.json", "timeseries.csv", "summary.json", "metadata.json", "trajectories.csv", "world.csv"):
        assert (d / "a" / name).read_bytes() == (d / "b" / name).read_bytes(), name
    run(d / "ablation", *common, "--social-off")
    assert (d / "a/world.csv").read_bytes() == (d / "ablation/world.csv").read_bytes()
    original = rows(d / "a/trajectories.csv")
    ablated = rows(d / "ablation/trajectories.csv")
    assert original[:24] == ablated[:24]
    assert original[-24:] != ablated[-24:]
    run(d / "different", *common, "--seed", "123")
    assert (d / "a/world.csv").read_bytes() != (d / "different/world.csv").read_bytes()
    run(d / "a", *common, success=False)
    bad_cfg = d / "bad.json"
    bad_cfg.write_text('{"dt": 0}', encoding="utf-8")
    run(d / "bad", config=bad_cfg, success=False)
    bad_cfg.write_text('{"dt": 0.1, "bad_key": 5}', encoding="utf-8")
    run(d / "bad", config=bad_cfg, success=False)
    result = rows(d / "a/timeseries.csv")
    assert [int(r["step"]) for r in result] == [0, 10, 20, 30, 40, 43]
    assert all(0 <= float(r["polarization"]) <= 1 + 1e-12 for r in result)
    assert all(0 <= float(r["resource_fraction"]) <= 1 for r in result)
    manifest = json.loads((d / "a/metadata.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "complete" and manifest["seed"] == 42
print("CLI integration: byte-identical replay, pairing, seed variation, files, validation passed")

