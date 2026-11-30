"""ComfyUI node wrapper for the Hall of Ascension NPC outfit generator."""
import json

try:
    from .hall_outfits import (get_generator, parse_palette, parse_multi_lock, SINGLE_SLOTS,
                               OutfitError)
except ImportError:  # running outside a package (tests)
    from hall_outfits import (get_generator, parse_palette, parse_multi_lock, SINGLE_SLOTS,
                              OutfitError)


def _slot_ids(slot):
    g = get_generator()
    ids = []
    for sex in ("male", "female"):
        ids += [it["id"] for it in g.d["pools"][sex][slot]]
    return ids


def _garter_colours():
    g = get_generator()
    cols = []
    for it in g.items.values():
        for c in it.get("allowed_garter_colours", []):
            if c not in cols:
                cols.append(c)
    return cols


class HallNPCOutfitGenerator:
    """Random outfit for a background NPC in the Hall of Ascension (adult cast)."""

    @classmethod
    def INPUT_TYPES(cls):
        g = get_generator()
        palette = ["any"] + g.palette
        optional = {
            "palette_lock": ("STRING", {"default": "", "multiline": False,
                                        "tooltip": "Comma-separated palette colour names. Empty = no lock."}),
            "preset_match": (["exact", "items"], {"default": "exact",
                             "tooltip": "exact: duplicate = same non-empty garment ids AND colours as a C1-C9 preset (NODE_BRIEF). "
                                        "items: duplicate = same garment ids, any colours (stricter)."}),
        }
        for slot in SINGLE_SLOTS:
            optional[f"lock_{slot}"] = (["any"] + _slot_ids(slot), {"default": "any"})
            optional[f"lock_{slot}_colour"] = (palette, {"default": "any"})
        optional["lock_garter_colour"] = (["any"] + _garter_colours(), {"default": "any"})
        optional["lock_underwear_visibility"] = ("STRING", {"default": "", "tooltip":
            "Exact set, e.g. 'f_visible_smooth_bra:black, f_show_through_briefs'. Empty/any = random."})
        optional["lock_accessories"] = ("STRING", {"default": "", "tooltip":
            "Exact set, e.g. 'm_belt:black' or 'none'. Empty/any = random."})
        # Socket only (forceInput): a widget would hide the wire the picker uses.
        optional["sex_override"] = ("STRING", {"forceInput": True, "tooltip":
            "If connected and non-blank, overrides sex. male, female, random "
            "(also m, f, man, woman, men, women). Blank uses the sex dropdown."})
        optional["body_type"] = ("STRING", {"default": "", "multiline": False, "tooltip":
            "Body to keep, e.g. slim. Empty leaves the positive prompt unchanged. "
            "Non-empty adds 'retain his/her [body_type] body type and proportions' "
            "right after the subject lead."})
        return {
            "required": {
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "sex": (["random", "male", "female"], {"default": "random"}),
                "reveal_min": ("INT", {"default": 0, "min": 0, "max": 3}),
                "reveal_max": ("INT", {"default": 3, "min": 0, "max": 3}),
                "exclude_presets": ("BOOLEAN", {"default": True}),
            },
            "optional": optional,
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("positive", "negative", "outfit_json")
    FUNCTION = "generate"
    CATEGORY = "Eternal Bloom/Hall NPC"
    DESCRIPTION = ("Random outfit for Hall of Ascension background NPCs, recombined only from the nine "
                   "courtier designs (C1-C9). Deterministic per seed.")

    def generate(self, seed, sex, reveal_min, reveal_max, exclude_presets, palette_lock="",
                 preset_match="exact", sex_override=None, body_type="", **kw):
        locks = {}
        for slot in SINGLE_SLOTS:
            iid = kw.get(f"lock_{slot}", "any")
            col = kw.get(f"lock_{slot}_colour", "any")
            iid = None if iid in (None, "", "any") else iid
            col = None if col in (None, "", "any") else col
            if iid or col:
                locks[slot] = {"id": iid, "colour": col}
        gc = kw.get("lock_garter_colour", "any")
        if gc not in (None, "", "any"):
            locks["garter_colour"] = gc
        for slot in ("underwear_visibility", "accessories"):
            v = parse_multi_lock(kw.get(f"lock_{slot}", ""), slot)
            if v is not None:
                if slot == "underwear_visibility" and v == []:
                    raise OutfitError("lock_underwear_visibility: use m_underwear_none_visible / "
                                      "f_underwear_none_visible instead of 'none'")
                locks[slot] = v
        sex = resolve_sex_override(sex, sex_override)
        res = get_generator().generate(seed=seed, sex=sex, reveal_min=reveal_min, reveal_max=reveal_max,
                                       palette_lock=parse_palette(palette_lock),
                                       exclude_presets=bool(exclude_presets), preset_match=preset_match,
                                       locks=locks, body_type=body_type or "")
        return (res["positive"], res["negative"], json.dumps(res["outfit"], indent=1))


# Canonical values plus short aliases. Applied only when the socket is connected and non-blank.
_SEX_OVERRIDE = {
    "male": "male", "m": "male", "man": "male", "men": "male",
    "female": "female", "f": "female", "woman": "female", "women": "female",
    "random": "random",
}
SEX_OVERRIDE_ACCEPTED = "male, female, random, m, f, man, woman, men, women"


def resolve_sex_override(sex, sex_override):
    """Dropdown sex, unless sex_override is connected and non-blank after strip/lowercase."""
    if sex_override is None:
        return sex
    shown = str(sex_override).strip()
    if not shown:
        return sex
    resolved = _SEX_OVERRIDE.get(shown.lower())
    if resolved is None:
        raise OutfitError(
            f"sex_override {shown!r} is not an accepted value "
            f"(accepted values: {SEX_OVERRIDE_ACCEPTED})")
    return resolved


NODE_CLASS_MAPPINGS = {"HallNPCOutfitGenerator": HallNPCOutfitGenerator}
NODE_DISPLAY_NAME_MAPPINGS = {"HallNPCOutfitGenerator": "Hall NPC Outfit Generator (Eternal Bloom)"}
