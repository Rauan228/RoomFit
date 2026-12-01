"""Download the CC0 Poly Haven sources used by the landing pack v2 (standard library only).

    python3 asset_factory/polyhaven_fetch.py [--dest .local/polyhaven]

Models: glTF 1k (gltf + bin + jpg textures) -> <dest>/<id>/...
Textures: 1k jpg diffuse / nor_gl / rough (+ arm for metals) -> <dest>/tex/<id>/<id>_<map>_1k.jpg
Files are md5-checked and skipped when already present. Everything on polyhaven.com is CC0.
"""
import hashlib, json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "RoomFit-asset-factory/2 (landing pack; CC0 Poly Haven sources)"}

MODELS = ["potted_plant_02", "potted_plant_04", "modern_arm_chair_01", "dining_chair_02", "modern_wooden_cabinet",
          "wooden_display_shelves_01", "modern_ceiling_lamp_01", "measuring_tape_01", "ceramic_vase_01", "ceramic_vase_03",
          "side_table_01", "hanging_picture_frame_01"]
TEXTURES = ["poly_wool_herringbone", "velour_velvet", "curly_teddy_natural", "rough_linen", "hessian_380", "cotton_jersey",
            "knitted_fleece", "oak_veneer_01", "natural_walnut_veneer", "white_oak_veneer", "fabric_leather_02", "marble_01",
            "waffle_pique_cotton", "walnut_veneer"]
MAPS = {"Diffuse": "diff", "nor_gl": "nor_gl", "Rough": "rough"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch(url, md5, dst):
    if dst.exists() and (not md5 or hashlib.md5(dst.read_bytes()).hexdigest() == md5):
        return
    data = get(url)
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise SystemExit(f"md5 mismatch: {url}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    print("  got", dst.relative_to(ROOT) if dst.is_relative_to(ROOT) else dst, len(data), flush=True)


def main():
    args = sys.argv[1:]
    dest = Path(args[args.index("--dest") + 1]) if "--dest" in args else ROOT / ".local" / "polyhaven"
    for mid in MODELS:
        files = json.loads(get(API + mid))
        g = files["gltf"]["1k"]["gltf"]
        d = dest / mid
        fetch(g["url"], g.get("md5"), d / Path(g["url"]).name)
        for rel, inc in g.get("include", {}).items():
            fetch(inc["url"], inc.get("md5"), d / rel)
        print("model", mid, flush=True)
    for tid in TEXTURES:
        files = json.loads(get(API + tid))
        for key, short in MAPS.items():
            if key not in files:
                continue
            f = files[key]["1k"]["jpg"]
            fetch(f["url"], f.get("md5"), dest / "tex" / tid / f"{tid}_{short}_1k.jpg")
        print("texture", tid, flush=True)


if __name__ == "__main__":
    main()
