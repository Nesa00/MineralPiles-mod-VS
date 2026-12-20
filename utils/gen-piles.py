import copy
import json
import random
import re
import sys
from pathlib import Path

# --- Layout & Stacking Settings ---
POS_JITTER = 0.35                # Max X/Z nudge per chunk
FULL_360_ROT = True              # True = any Y angle (0-359), False = 90-degree steps +/- 20
FILL_FULL_BLOCK_HEIGHT = True    # True = fill up to 16 voxels (80 for 3-voxel minerals, 64 for 4-voxel Alum)
MIN_UP_SOLID_HEIGHT = 14.0       # Stretch full piles (>= 14 voxels) to exact 16 voxels and enable upward stacking

VS_ASSETS_DIR = Path(r"D:\Vintagestory\assets\survival")
OUT_SHAPES_DIR = Path("assets/mineralpiles/shapes/item")
OUT_PATCHES_DIR = Path("assets/mineralpiles/patches")

# Standalone crystal items (each uses its own item json, sharing quartz-pile.json)
STANDALONE_CRYSTALS = [
    ("clearquartz", "itemtypes/resource/quartz/clearquartz.json", "game:item/resource/ungraded/clearquartz"),
    ("rosequartz", "itemtypes/resource/quartz/rosequartz.json", "game:item/resource/ungraded/rosyquartz"),
    ("smokyquartz", "itemtypes/resource/quartz/smokyquartz.json", "game:item/resource/ungraded/smokyquartz"),
    ("amethyst", "itemtypes/resource/quartz/amethyst.json", "game:item/resource/ungraded/amethyst"),
]

# Ungraded ores inside game:itemtypes/resource/ore-ungraded.json
UNGRADED_ORES = [
    "quartz",
    "olivine",
    "cinnabar",
    "sylvite",
    "fluorite",
    "sulfur",
    "phosphorite",
    "corundum",
    "kernite",
    "graphite",
    "lapislazuli",
    "borax",
    "alum",
]


def get_seed() -> int:
    if len(sys.argv) > 1:
        try:
            return int(sys.argv[1])
        except ValueError:
            print(f"Invalid seed '{sys.argv[1]}'. Pass a whole number, e.g.: py generate_piles.py 829845863")
            sys.exit(1)
    return random.randint(1, 999_999_999)


def load_vs_json(path: Path):
    """Parse Vintage Story JSON files (supports comments, single quotes, unquoted keys, and trailing commas)."""
    raw = path.read_text(encoding="utf-8-sig")

    def _sq_to_dq(inner: str) -> str:
        converted = re.sub(
            r'\\(.)|"',
            lambda m: (
                "'" if m.group(1) == "'"
                else f"\\{m.group(1)}" if m.group(1) is not None
                else '\\"'
            ),
            inner,
        )
        return f'"{converted}"'

    token_re = re.compile(
        r'(?P<dstr>"(?:\\.|[^"\\])*")'
        r"|(?P<sstr>'(?:\\.|[^'\\])*')"
        r"|(?P<lcom>//[^\r\n]*)"
        r"|(?P<bcom>/\*[\s\S]*?\*/)"
        r"|(?P<ldot>(?<![A-Za-z0-9_.])[+-]?\.\d+(?:[eE][+-]?\d+)?)"
        r"|(?P<tdot>(?<![A-Za-z0-9_.])-?\d+\.(?=\s*[,}\]]))"
        r"|(?P<lplus>(?<![A-Za-z0-9_.])\+\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    )

    def _replace_token(m: re.Match) -> str:
        kind = m.lastgroup
        if kind == "dstr":
            return m.group(0)
        if kind == "sstr":
            return _sq_to_dq(m.group(0)[1:-1])
        if kind == "lcom":
            return ""
        if kind == "bcom":
            return re.sub(r"[^\r\n]", "", m.group(0))
        if kind == "ldot":
            val = m.group(0).lstrip("+")
            return f"-0.{val[2:]}" if val.startswith("-.") else f"0.{val[1:]}"
        if kind == "tdot":
            return f"{m.group(0)}0"
        if kind == "lplus":
            return m.group(0)[1:]
        return m.group(0)

    text = token_re.sub(_replace_token, raw)
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|([{,]\s*)([A-Za-z_$][A-Za-z0-9_$-]*)(\s*:)',
        lambda m: m.group(1) if m.group(1) is not None else f'{m.group(2)}"{m.group(3)}"{m.group(4)}',
        text,
    )
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|,\s*(?=[}\]])',
        lambda m: m.group(1) if m.group(1) is not None else "",
        text,
    )
    return json.loads(text, strict=False)


def add_game_domain(asset_path: str) -> str:
    cleaned = asset_path.replace("\\", "/")
    return cleaned if ":" in cleaned else f"game:{cleaned}"


def build_shared_layout(seed: int, max_layers: int = 8):
    """Generate 4x4 per-layer placements from the given seed."""
    rng = random.Random(seed)
    coords = [2.3, 6.1, 9.9, 13.7]
    layout = []

    for layer in range(max_layers):
        slots = [(row, col) for row in range(4) for col in range(4)]
        rng.shuffle(slots)

        for row, col in slots:
            cx = round(max(2.1, min(13.9, coords[col] + rng.uniform(-POS_JITTER, POS_JITTER))), 2)
            cz = round(max(2.1, min(13.9, coords[row] + rng.uniform(-POS_JITTER, POS_JITTER))), 2)
            rot = rng.randint(0, 359) if FULL_360_ROT else rng.choice([0, 90, 180, 270]) + rng.randint(-20, 20)
            layout.append((layer, cx, cz, rot))

    return layout


def flatten_elements(elements, offset=(0.0, 0.0, 0.0)):
    """Flatten child cuboids to top-level elements and skip invisible zero-size helper parents."""
    flat = []
    for el in elements:
        ox, oy, oz = offset
        ef = el.get("from", [0.0, 0.0, 0.0])
        et = el.get("to", [0.0, 0.0, 0.0])

        abs_from = [ef[0] + ox, ef[1] + oy, ef[2] + oz]
        abs_to = [et[0] + ox, et[1] + oy, et[2] + oz]

        has_size = any(abs(abs_to[i] - abs_from[i]) > 1e-6 for i in range(3))
        faces = el.get("faces", {})
        has_visible_face = any(f.get("enabled", True) for f in faces.values())

        if has_size and has_visible_face:
            box = copy.deepcopy(el)
            box.pop("children", None)
            box.pop("renderPass", None)
            box["from"] = abs_from
            box["to"] = abs_to
            flat.append(box)

        if "children" in el:
            flat.extend(flatten_elements(el["children"], tuple(abs_from)))
    return flat


def match_by_type(by_type_dict: dict, code: str):
    """Resolve Vintage Story *ByType wildcards from top to bottom."""
    if not isinstance(by_type_dict, dict):
        return None
    for pattern, val in by_type_dict.items():
        if pattern == "*":
            return val
        if pattern.startswith("*-") and code.endswith(pattern[1:]):
            return val
        if pattern.endswith("-*") and code.startswith(pattern[:-1]):
            return val
        if pattern == code:
            return val
    return None


def resolve_ungraded_ore_assets(ore_data: dict, ore: str):
    code = f"ore-{ore}"
    shape_entry = match_by_type(ore_data.get("shapeByType", {}), code) or ore_data.get("shape", {})
    shape_base = shape_entry.get("base", f"item/ore/ungraded/{ore}").replace("{ore}", ore)
    shape_path = VS_ASSETS_DIR / "shapes" / f"{shape_base}.json"

    tex_overrides = {}
    textures_by_type = ore_data.get("texturesByType", {})
    matched_tex = match_by_type(textures_by_type, code)
    if isinstance(matched_tex, dict):
        for k, v in matched_tex.items():
            if isinstance(v, dict) and "base" in v:
                tex_overrides[k] = add_game_domain(v["base"].replace("{ore}", ore))

    return shape_path, tex_overrides


def build_pile_shape(
    src_path: Path,
    out_shape_name: str,
    prefix: str,
    layout: list,
    forced_texture_key: str | None = None,
    texture_overrides: dict | None = None,
):
    src = load_vs_json(src_path)
    flat_boxes = flatten_elements(src.get("elements", []))
    cuboids_per_piece = len(flat_boxes)

    min_x = min(min(b["from"][0], b["to"][0]) for b in flat_boxes)
    max_x = max(max(b["from"][0], b["to"][0]) for b in flat_boxes)
    min_y = min(min(b["from"][1], b["to"][1]) for b in flat_boxes)
    max_y = max(max(b["from"][1], b["to"][1]) for b in flat_boxes)
    min_z = min(min(b["from"][2], b["to"][2]) for b in flat_boxes)
    max_z = max(max(b["from"][2], b["to"][2]) for b in flat_boxes)

    center_x = (min_x + max_x) / 2.0
    center_z = (min_z + max_z) / 2.0
    base_y = min_y
    layer_height = round(max_y - min_y, 2)

    raw_layers = max(1, int((16.0 + 1e-6) // layer_height)) if layer_height > 0 else 4
    layers = raw_layers if FILL_FULL_BLOCK_HEIGHT else min(4, raw_layers)
    capacity = layers * 16

    raw_total_height = layers * layer_height
    y_scale = (16.0 / raw_total_height) if raw_total_height >= MIN_UP_SOLID_HEIGHT else 1.0
    effective_layer_height = layer_height * y_scale

    raw_textures = src.get("textures", {})
    if forced_texture_key:
        first_tex = next(iter(raw_textures.values()), "item/resource/ungraded/quartz")
        textures = {forced_texture_key: add_game_domain(first_tex)}
        key_map = {f"#{k}": f"#{forced_texture_key}" for k in raw_textures}
    else:
        textures = {}
        for k, v in raw_textures.items():
            if texture_overrides and k in texture_overrides:
                textures[k] = texture_overrides[k]
            else:
                textures[k] = add_game_domain(v)
        key_map = {f"#{k}": f"#{k}" for k in raw_textures}

    elements = []
    for piece_idx, (layer, cx, cz, rot) in enumerate(layout[:capacity], start=1):
        y = round(layer * effective_layer_height, 3)
        dx = cx - center_x
        dz = cz - center_z

        for i, box in enumerate(flat_boxes):
            clone = copy.deepcopy(box)
            clone["name"] = f"{prefix}{piece_idx}_{box.get('name', i)}"
            clone["from"] = [
                round(box["from"][0] + dx, 2),
                round((box["from"][1] - base_y) * y_scale + y, 3),
                round(box["from"][2] + dz, 2),
            ]
            clone["to"] = [
                round(box["to"][0] + dx, 2),
                round((box["to"][1] - base_y) * y_scale + y, 3),
                round(box["to"][2] + dz, 2),
            ]
            clone["rotationOrigin"] = [cx, y, cz]
            clone["rotationY"] = rot

            for face in clone.get("faces", {}).values():
                if face.get("enabled", True) and face.get("texture") in key_map:
                    face["texture"] = key_map[face["texture"]]

            elements.append(clone)

    OUT_SHAPES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_SHAPES_DIR / f"{out_shape_name}.json"
    out_path.write_text(
        json.dumps(
            {
                "editor": {"allAngles": False, "singleTexture": False},
                "textureWidth": src.get("textureWidth", 16),
                "textureHeight": src.get("textureHeight", 16),
                "textures": textures,
                "elements": elements,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    total_height = round(layers * effective_layer_height, 2)
    print(
        f"Shape -> {out_path.as_posix()} "
        f"(ratio={float(cuboids_per_piece)}, layerHeight={round(effective_layer_height, 3)}, "
        f"layers={layers}, capacity={capacity}, totalHeight={total_height})"
    )
    return cuboids_per_piece, effective_layer_height, layers, capacity


def make_ground_storable_props(
    model_name: str,
    cuboids_per_piece: int,
    effective_layer_height: float,
    layers: int,
    stacking_capacity: int,
    stacking_textures: dict | None = None,
):
    total_height = round(layers * effective_layer_height, 2)
    step_y2 = min(1.0, round(effective_layer_height / 16.0, 4))

    props = {
        "layout": "Stacking",
        "ctrlKey": False,
        "stackingModel": f"mineralpiles:item/{model_name}",
    }
    if stacking_textures:
        props["stackingTextures"] = stacking_textures

    props.update({
        "upSolid": total_height >= MIN_UP_SOLID_HEIGHT,
        "modelItemsToStackSizeRatio": float(cuboids_per_piece),
        "stackingCapacity": stacking_capacity,
        "transferQuantity": 1,
        "bulkTransferQuantity": 16,
        "collisionBox": {
            "x1": 0,
            "y1": 0,
            "z1": 0,
            "x2": 1,
            "y2": step_y2,
            "z2": 1,
        },
        "cbScaleYByLayer": 0.0625,
    })
    return props


def merge_ground_storable_behaviors(existing_behaviors: list | None, new_props: dict) -> list:
    result = []
    replaced = False
    for b in existing_behaviors or []:
        if isinstance(b, dict) and b.get("name") == "GroundStorable":
            result.append({"name": "GroundStorable", "properties": new_props})
            replaced = True
        else:
            result.append(copy.deepcopy(b))
    if not replaced:
        result.append({"name": "GroundStorable", "properties": new_props})
    return result


def main():
    seed = get_seed()
    print(f"Using seed: {seed}\n")

    layout = build_shared_layout(seed, max_layers=8)
    OUT_PATCHES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Build shared quartz-pile.json shape
    quartz_src = VS_ASSETS_DIR / "shapes/item/ore/ungraded/quartz.json"
    q_cuboids, q_height, q_layers, q_cap = build_pile_shape(
        quartz_src, "quartz-pile", "q", layout, forced_texture_key="quartz"
    )

    # 2. Standalone crystal patches (sharing quartz-pile.json)
    for item_name, rel_item_path, tex_path in STANDALONE_CRYSTALS:
        item_data = load_vs_json(VS_ASSETS_DIR / rel_item_path)
        behaviors = item_data.get("behaviors", [])
        gs_idx = next(
            (i for i, b in enumerate(behaviors) if isinstance(b, dict) and b.get("name") == "GroundStorable"),
            None,
        )

        props = make_ground_storable_props(
            "quartz-pile",
            q_cuboids,
            q_height,
            q_layers,
            q_cap,
            stacking_textures={"quartz": tex_path},
        )

        if gs_idx is not None:
            patch = [{
                "file": f"game:{rel_item_path}",
                "op": "replace",
                "path": f"/behaviors/{gs_idx}/properties",
                "value": props,
            }]
        else:
            patch = [{
                "file": f"game:{rel_item_path}",
                "op": "add",
                "path": "/behaviors/-",
                "value": {"name": "GroundStorable", "properties": props},
            }]

        patch_path = OUT_PATCHES_DIR / f"{item_name}-pile.json"
        patch_path.write_text(json.dumps(patch, indent=2) + "\n", encoding="utf-8")

    # 3. Ungraded ores patch (game:itemtypes/resource/ore-ungraded.json)
    old_single_quartz = OUT_PATCHES_DIR / "quartz-pile.json"
    if old_single_quartz.exists():
        old_single_quartz.unlink()

    ore_ungraded_file = "itemtypes/resource/ore-ungraded.json"
    ore_ungraded_data = load_vs_json(VS_ASSETS_DIR / ore_ungraded_file)
    existing_keys = set(ore_ungraded_data.get("behaviorsByType", {}).keys())

    ore_patches = [{
        "file": f"game:{ore_ungraded_file}",
        "op": "move",
        "fromPath": "/behaviorsByType/*",
        "path": "/temp_mineralpiles_wildcard",
    }]

    for ore in UNGRADED_ORES:
        existing_behaviors = match_by_type(ore_ungraded_data.get("behaviorsByType", {}), f"ore-{ore}")
        key = f"*-{ore}"

        if ore == "quartz":
            props = make_ground_storable_props(
                "quartz-pile",
                q_cuboids,
                q_height,
                q_layers,
                q_cap,
                stacking_textures={"quartz": "game:item/resource/ungraded/quartz"},
            )
        else:
            src_shape, tex_overrides = resolve_ungraded_ore_assets(ore_ungraded_data, ore)
            cuboids, height, layers, cap = build_pile_shape(
                src_shape,
                f"{ore}-pile",
                ore,
                layout,
                texture_overrides=tex_overrides,
            )
            props = make_ground_storable_props(f"{ore}-pile", cuboids, height, layers, cap)

        ore_patches.append({
            "file": f"game:{ore_ungraded_file}",
            "op": "replace" if key in existing_keys else "add",
            "path": f"/behaviorsByType/{key}",
            "value": merge_ground_storable_behaviors(existing_behaviors, props),
        })

    ore_patches.append({
        "file": f"game:{ore_ungraded_file}",
        "op": "move",
        "fromPath": "/temp_mineralpiles_wildcard",
        "path": "/behaviorsByType/*",
    })

    ore_patch_path = OUT_PATCHES_DIR / "ore-ungraded-piles.json"
    ore_patch_path.write_text(json.dumps(ore_patches, indent=2) + "\n", encoding="utf-8")

    print(f"\nDone! Re-run anytime with: py {Path(sys.argv[0]).name} {seed}")


if __name__ == "__main__":
    main()