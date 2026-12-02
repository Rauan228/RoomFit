"""Fetch the CC0 Poly Haven texture scans used by the sofas category (standard library only).

    python3 asset_factory/catalog_v2/sofas/fetch.py

Writes .local/catalog-v2/sofas/polyhaven/tex/<id>/<id>_<map>_1k.jpg (git-ignored). Scans already
downloaded by asset_factory/polyhaven_fetch.py (.local/polyhaven/tex) are symlinked, not copied.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "asset_factory"))
import polyhaven_fetch as PF  # noqa: E402

DEST = ROOT / ".local" / "catalog-v2" / "sofas" / "polyhaven"
SHARED = ROOT / ".local" / "polyhaven" / "tex"
TEXTURES = ["poly_wool_herringbone", "velour_velvet", "curly_teddy_natural", "rough_linen", "hessian_380", "knitted_fleece",
            "oak_veneer_01", "walnut_veneer", "white_oak_veneer", "ash_veneer", "fabric_leather_02", "cotton_jersey",
            "wool_boucle", "ribbed_corduroy", "caban", "brown_leather", "leather_white", "scuba_suede", "jersey_melange",
            "waffle_pique_cotton"]


def main():
    tex = DEST / "tex"
    tex.mkdir(parents=True, exist_ok=True)
    for tid in TEXTURES:
        d = tex / tid
        if (SHARED / tid / f"{tid}_diff_1k.jpg").exists() and not d.exists():
            d.symlink_to(SHARED / tid, target_is_directory=True)
        if d.is_symlink():
            print("shared", tid)
            continue
        files = json.loads(PF.get(PF.API + tid))
        for key, short in PF.MAPS.items():
            if key in files:
                f = files[key]["1k"]["jpg"]
                PF.fetch(f["url"], f.get("md5"), d / f"{tid}_{short}_1k.jpg")
        print("texture", tid, flush=True)


if __name__ == "__main__":
    main()
