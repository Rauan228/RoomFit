"""Download the CC0 Poly Haven sources of the decor category (reuses asset_factory/polyhaven_fetch.py).

    python3 asset_factory/catalog_v2/decor/fetch.py
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "asset_factory"))
import polyhaven_fetch as PF  # noqa: E402

MODELS = ["potted_plant_01", "potted_plant_02", "potted_plant_04", "planter_pot_clay", "ceramic_vase_02", "ceramic_vase_04",
          "brass_vase_03", "dry_branches_medium_01", "wicker_basket_02", "throw_pillows_01"]
TEXTURES = ["rough_linen", "poly_wool_herringbone", "curly_teddy_natural", "knitted_fleece", "hessian_380", "velour_velvet",
            "oak_veneer_01", "walnut_veneer", "white_oak_veneer", "marble_01", "fabric_leather_02", "concrete_floor_01",
            "plaster_grey_04", "cotton_jersey", "waffle_pique_cotton"]


def main():
    dest = ROOT / ".local" / "polyhaven"
    for mid in MODELS:
        files = json.loads(PF.get(PF.API + mid))
        g = files["gltf"]["1k"]["gltf"]
        d = dest / mid
        PF.fetch(g["url"], g.get("md5"), d / Path(g["url"]).name)
        for rel, inc in g.get("include", {}).items():
            PF.fetch(inc["url"], inc.get("md5"), d / rel)
        print("model", mid, flush=True)
    for tid in TEXTURES:
        files = json.loads(PF.get(PF.API + tid))
        for key, short in PF.MAPS.items():
            if key in files:
                f = files[key]["1k"]["jpg"]
                PF.fetch(f["url"], f.get("md5"), dest / "tex" / tid / f"{tid}_{short}_1k.jpg")
        print("texture", tid, flush=True)


if __name__ == "__main__":
    main()
