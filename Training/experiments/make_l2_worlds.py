"""Generate the registered L2 worlds (Training/l2_worlds.json) into the save folder of TML_TRAIN_SAVE_DIR, copy them to
worlds/l2 and add their sha256 checksums to the registration. Worlds that already exist are kept (resumable).

    TML_TRAIN_SAVE_DIR=...\tModLoader-Hooks python Training/experiments/make_l2_worlds.py
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

REG = ROOT / "Training" / "l2_worlds.json"
OUT = ROOT / "worlds" / "l2"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


reg = json.loads(REG.read_text())
games = GameManager()
OUT.mkdir(parents=True, exist_ok=True)
for world, seed in {**reg["dev"], **reg["test"]}.items():
    r = games.create_world(world, size=reg["size"], seed=str(seed))
    print(world, seed, r, flush=True)
    src = games.world_path(world)
    for ext in (".wld", ".twld"):
        shutil.copy2(src.with_suffix(ext), OUT / (world + ext))
    reg["checksums"][world] = {ext: sha(OUT / (world + ext)) for ext in (".wld", ".twld")}
    REG.write_text(json.dumps(reg, indent=2) + "\n")
print("done", len(reg["checksums"]), "worlds", flush=True)
