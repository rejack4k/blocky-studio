import os
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("STUDIO_WORK", ROOT / "work"))
ASSETS = ROOT / "assets"

def load() -> dict:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if cfg["mode"] not in ("test", "live"):
        raise SystemExit("config.yaml: mode must be 'test' or 'live'")
    if len(cfg["slots"]) != 2 or len(set(cfg["slots"])) != 2:
        raise SystemExit("config.yaml: slots needs two different times")
    return cfg
