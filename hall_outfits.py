"""Hall of Ascension NPC outfit generator (core logic, no ComfyUI imports).

All garment types, colours, fabrics, weights, incompatibilities and presets come
from data/hall_npc_outfits_v0.1.json (Faron's nine courtier designs, C1-C9).
Nothing here invents a garment type.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import random
import re
from typing import Dict, List, Optional

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(PACKAGE_DIR, "data", "hall_npc_outfits_v0.1.json")
DATA_MD5 = "a411500200ce6bdfadb1879ca4ab731f"
ALGO_VERSION = "1"

SINGLE_SLOTS = ["outerwear", "top", "neckwear", "bottom", "one_piece", "legwear", "footwear"]
MULTI_SLOTS = ["underwear_visibility", "accessories"]
ALL_SLOTS = ["outerwear", "top", "neckwear", "bottom", "one_piece", "legwear",
             "underwear_visibility", "footwear", "accessories"]
SEXES = ["male", "female"]

# Underwear *states* (not garments). They are ignored when comparing an outfit to a
# preset, because they do not change what is visible on the figure.
UNDERWEAR_STATES = {"m_underwear_none_visible", "f_underwear_none_visible", "f_no_underwear"}
UNDERWEAR_PAIR_FACTOR = 0.5      # weight multiplier for a visible bra + show-through briefs pair
NO_UNDERWEAR_ON_WRAP_FACTOR = 3  # JSON: "Prefer this with f_strapless_wrap_minidress"

# Requirement rules from incompatibility_rules (text) encoded as data checks. The
# per-item incompatible_with lists already imply all of these; this table is a
# second, independent guard.
REQUIRES = {
    "m_pocket_square": {"outerwear": {"m_frock_coat", "m_suit_jacket"}},
    "m_belt": {"bottom": {"m_flat_front_trousers", "m_slim_flat_front_trousers"}},
    "m_bow_tie": {"top": {"m_closed_collar_shirt", "m_contrast_collar_striped_shirt"}},
    "f_show_through_briefs": {"bottom": {"f_sheer_slit_midi_skirt"}},
    "f_visible_smooth_bra": {"top": {"f_sheer_open_blouse", "f_plunge_wrap_top"}},
    "f_visible_lace_bra": {"top": {"f_sheer_open_blouse", "f_plunge_wrap_top"}},
}

BANNED_RE = re.compile(
    r"\b(jewell?ery|jewelry|jewel|necklace|earrings?|bracelets?|rings?|crown|waistcoats?|"
    r"vests?|neckties?|long tie|cravat|ascot)\b", re.I)
MINOR_RE = re.compile(r"\b(child|children|kid|loli|underage|teen|teenager|minor|young girl|young boy)\b", re.I)

# Negative tags for garment families that are absent from the chosen outfit.
# Only added when the whole family is absent, so they never fight a chosen item.
def _absent_family_negatives(sex: str, ids: set) -> List[str]:
    tags: List[str] = []
    if sex == "male":
        if "m_bow_tie" not in ids:
            tags.append("bow tie")
        if "m_pocket_square" not in ids:
            tags.append("pocket square")
        if "m_outerwear_none" in ids:
            tags += ["frock coat", "blazer", "suit jacket"]
        if "m_belt" not in ids:
            pass  # a belt is often hidden under a coat; no negative
    else:
        if "f_shawl" not in ids:
            tags.append("shawl")
        if "f_opaque_tights" in ids:
            tags += ["stockings", "garter straps"]
        if ids & {"f_thigh_highs_plain_band", "f_lace_top_thigh_highs"}:
            tags += ["garter straps", "garter belt", "tights"]
        if ids & {"f_thigh_highs_with_garter_straps", "f_lace_top_thigh_highs_with_garter_bands"}:
            tags += ["tights", "pantyhose"]
        if "f_legwear_bare" in ids:
            tags += ["stockings", "tights", "pantyhose"]
        if "f_underwear_none_visible" in ids:
            tags += ["visible bra", "visible panties"]
        if "f_no_underwear" in ids:
            tags += ["panties", "bra"]
        if not ids & {"f_visible_smooth_bra", "f_visible_lace_bra"} and "f_no_underwear" not in ids \
                and "f_underwear_none_visible" not in ids:
            tags.append("visible bra")
        if "f_show_through_briefs" not in ids and "f_no_underwear" not in ids \
                and "f_underwear_none_visible" not in ids:
            tags.append("visible panties")
        if ids & {"f_strapless_wrap_minidress", "f_halter_dress"}:
            tags.append("blouse")
        else:
            tags.append("dress")
    return tags


class OutfitError(ValueError):
    """Raised when the requested constraints cannot be met from the data."""


def body_retain_clause(sex: str, body_type: str) -> str:
    """Early positive-prompt clause so the body is not restyled to fit the outfit.
    Empty body_type returns '' (prompt unchanged). Pronoun follows the resolved sex."""
    bt = " ".join(str(body_type or "").split())
    if not bt:
        return ""
    pronoun = {"male": "his", "female": "her"}.get(sex, "their")
    return f"retain {pronoun} {bt} body type and proportions"


def file_md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _choose(rng: random.Random, options: List, weights: List[float]):
    total = sum(weights)
    r = rng.random() * total
    acc = 0.0
    for o, w in zip(options, weights):
        acc += w
        if r < acc:
            return o
    return options[-1]


class HallOutfitGenerator:
    def __init__(self, data_path: str = DATA_FILE):
        self.data_path = data_path
        self.data_md5 = file_md5(data_path)
        with open(data_path, "r", encoding="utf-8") as f:
            self.d = json.load(f)
        d = self.d
        self.palette = [c["name"] for c in d["colour_palette"]]
        self.fabric_prompt = {f["id"]: f["prompt"] for f in d["fabrics"]}
        self.items: Dict[str, dict] = {}
        self.item_sex: Dict[str, str] = {}
        for sex in SEXES:
            for slot in ALL_SLOTS:
                for it in d["pools"][sex][slot]:
                    if it["id"] in self.items:
                        raise OutfitError(f"duplicate item id {it['id']}")
                    self.items[it["id"]] = it
                    self.item_sex[it["id"]] = sex
        self.incompat = set()
        for iid, it in self.items.items():
            for other in it.get("incompatible_with", []):
                self.incompat.add(frozenset((iid, other)))
        self._validate_data()
        self.presets = d["presets"]
        self.preset_sig_exact = {p["id"]: self._preset_signature(p, True) for p in self.presets}
        self.preset_sig_items = {p["id"]: self._preset_signature(p, False) for p in self.presets}
        self.sets = {sex: self._enumerate(sex) for sex in SEXES}

    # ---------------- data validation ----------------
    def _validate_data(self):
        for iid, it in self.items.items():
            if BANNED_RE.search(it.get("prompt", "")) or BANNED_RE.search(iid.replace("_", " ")):
                raise OutfitError(f"banned garment term in item {iid}")
            for c in it.get("allowed_colours", []) + it.get("allowed_garter_colours", []):
                if c not in self.palette:
                    raise OutfitError(f"{iid}: colour {c} not in palette")
            for fb in it.get("fabrics", []):
                if fb not in self.fabric_prompt:
                    raise OutfitError(f"{iid}: fabric {fb} not in fabrics list")
            for other in it.get("incompatible_with", []):
                if other not in self.items:
                    raise OutfitError(f"{iid}: incompatible_with unknown id {other}")

    # ---------------- enumeration of all valid garment sets ----------------
    def _pool(self, sex, slot):
        return self.d["pools"][sex][slot]

    def _w(self, sex, slot, iid):
        return float(self.d["weighting"][sex].get(slot, {}).get(iid, self.items[iid].get("weight", 1)))

    def _compatible(self, ids: List[str]) -> bool:
        for a, b in itertools.combinations(ids, 2):
            if frozenset((a, b)) in self.incompat:
                return False
        return True

    def _requires_ok(self, outfit: dict) -> bool:
        ids = self._ids(outfit)
        for iid, req in REQUIRES.items():
            if iid in ids:
                for slot, allowed in req.items():
                    if outfit.get(slot) not in allowed:
                        return False
        return True

    @staticmethod
    def _ids(outfit: dict) -> set:
        s = set()
        for slot in SINGLE_SLOTS:
            if outfit.get(slot):
                s.add(outfit[slot])
        for slot in MULTI_SLOTS:
            s.update(outfit.get(slot, ()))
        return s

    def _underwear_sets(self, sex):
        pool = self._pool(sex, "underwear_visibility")
        sets = [(it["id"],) for it in pool]
        garments = [it["id"] for it in pool if not it.get("is_empty") and it["id"] not in UNDERWEAR_STATES]
        for a, b in itertools.combinations(garments, 2):
            if "_bra" in a and "_bra" in b:
                continue  # one bra at a time (both bras are a single visible layer)
            if frozenset((a, b)) not in self.incompat:
                sets.append((a, b))
        return sets

    def _accessory_sets(self, sex):
        ids = [it["id"] for it in self._pool(sex, "accessories")]
        out = []
        for mask in itertools.product([False, True], repeat=len(ids)):
            out.append(tuple(i for i, m in zip(ids, mask) if m))
        return out

    def _enumerate(self, sex):
        W = self.d["weighting"][sex]
        pools = {s: [it["id"] for it in self._pool(sex, s)] for s in ALL_SLOTS}
        nonempty = lambda s: [i for i in pools[s] if not self.items[i].get("is_empty")]
        empty = lambda s: [i for i in pools[s] if self.items[i].get("is_empty")]
        silhouettes = []
        tops, bottoms = pools["top"], pools["bottom"]
        sil_w = W.get("silhouette", {})
        op_none = empty("one_piece")[0]
        for t in tops:
            for b in bottoms:
                silhouettes.append(("separates", {"top": t, "bottom": b, "one_piece": op_none},
                                    float(sil_w.get("separates", 1)) * self._w(sex, "top", t) * self._w(sex, "bottom", b)))
        for op in nonempty("one_piece"):
            silhouettes.append(("one_piece", {"top": None, "bottom": None, "one_piece": op},
                                float(sil_w.get("one_piece", 1)) * self._w(sex, "one_piece", op)))
        uw_sets = self._underwear_sets(sex)
        acc_sets = self._accessory_sets(sex)
        inc = W.get("accessories_include_chance", {})
        result = []
        for (sil, core, w_core), o, n, lw, ft, uw, acc in itertools.product(
                silhouettes, pools["outerwear"], pools["neckwear"], pools["legwear"],
                pools["footwear"], uw_sets, acc_sets):
            outfit = dict(core)
            outfit.update({"outerwear": o, "neckwear": n, "legwear": lw, "footwear": ft,
                           "underwear_visibility": uw, "accessories": acc})
            ids = sorted(self._ids(outfit))
            if not self._compatible(ids) or not self._requires_ok(outfit):
                continue
            w = w_core * self._w(sex, "outerwear", o) * self._w(sex, "neckwear", n) \
                * self._w(sex, "legwear", lw) * self._w(sex, "footwear", ft)
            if len(uw) == 1:
                wu = self._w(sex, "underwear_visibility", uw[0])
                if uw[0] == "f_no_underwear" and core["one_piece"] == "f_strapless_wrap_minidress":
                    wu *= NO_UNDERWEAR_ON_WRAP_FACTOR
            else:
                wu = UNDERWEAR_PAIR_FACTOR
                for u in uw:
                    wu *= self._w(sex, "underwear_visibility", u)
            w *= wu
            for a in pools["accessories"]:
                p = float(inc.get(a, self.items[a].get("include_chance", 0.5)))
                w *= p if a in acc else (1 - p)
            if w <= 0:
                continue
            reveal = max(self.items[i]["reveal"] for i in ids)
            result.append({"silhouette": sil, "outfit": outfit, "weight": w, "reveal": reveal})
        return result

    # ---------------- presets ----------------
    def _preset_signature(self, p: dict, with_colours: bool):
        sig = set()
        for slot in ALL_SLOTS:
            v = p["slots"].get(slot)
            entries = v if isinstance(v, list) else ([v] if v else [])
            for e in entries:
                iid = e["id"]
                if self.items[iid].get("is_empty") or iid in UNDERWEAR_STATES:
                    continue
                if with_colours:
                    sig.add((iid, e.get("colour"), e.get("garter_colour")))
                else:
                    sig.add((iid,))
        return frozenset(sig)

    def outfit_signature(self, chosen: dict, with_colours: bool):
        sig = set()
        for slot in ALL_SLOTS:
            v = chosen.get(slot)
            entries = v if isinstance(v, list) else ([v] if v else [])
            for e in entries:
                iid = e["id"]
                if self.items[iid].get("is_empty") or iid in UNDERWEAR_STATES:
                    continue
                sig.add((iid, e.get("colour"), e.get("garter_colour")) if with_colours else (iid,))
        return frozenset(sig)

    def match_preset(self, chosen: dict, mode: str = "exact") -> Optional[str]:
        table = self.preset_sig_exact if mode == "exact" else self.preset_sig_items
        sig = self.outfit_signature(chosen, mode == "exact")
        for pid, psig in table.items():
            if sig == psig:
                return pid
        return None

    # ---------------- colours ----------------
    def colour_options(self, iid, palette_lock):
        it = self.items[iid]
        opts = list(it.get("allowed_colours", []))
        if palette_lock:
            opts = [c for c in opts if c in palette_lock]
        return opts

    def garter_options(self, iid, palette_lock):
        opts = list(self.items[iid].get("allowed_garter_colours", []))
        if palette_lock:
            opts = [c for c in opts if c in palette_lock]
        return opts

    def item_viable(self, iid, palette_lock) -> bool:
        it = self.items[iid]
        if it.get("allowed_colours") and not self.colour_options(iid, palette_lock):
            return False
        if palette_lock and any(c not in palette_lock for c in it.get("requires_colours", [])):
            return False
        if it.get("allowed_garter_colours") and not self.garter_options(iid, palette_lock):
            return False
        return True

    # ---------------- lock parsing / normalisation ----------------
    def normalise_locks(self, locks: Optional[dict]) -> dict:
        """locks: {slot: {"id": str|None, "colour": str|None}} for single slots,
        {slot: [{"id":..., "colour":...}, ...]} for multi slots (exact set, [] = none),
        plus optional "garter_colour": str."""
        out = {}
        if not locks:
            return out
        for slot, v in locks.items():
            if slot == "garter_colour":
                if v:
                    if v not in self.palette:
                        raise OutfitError(f"garter colour lock '{v}' is not a palette colour")
                    out[slot] = v
                continue
            if slot not in ALL_SLOTS:
                raise OutfitError(f"unknown slot '{slot}' in locks")
            if slot in SINGLE_SLOTS:
                if not v:
                    continue
                iid, col = v.get("id"), v.get("colour")
                if not iid and not col:
                    continue
                if iid:
                    if iid not in self.items or self.items[iid]["slot"] != slot:
                        raise OutfitError(f"lock: '{iid}' is not an item of slot '{slot}'")
                if col and col not in self.palette:
                    raise OutfitError(f"lock: colour '{col}' for slot '{slot}' is not a palette colour")
                if iid and col and col not in self.items[iid].get("allowed_colours", []):
                    raise OutfitError(f"lock: colour '{col}' is not allowed for '{iid}' "
                                      f"(allowed: {self.items[iid].get('allowed_colours') or 'none, item has no colour'})")
                out[slot] = {"id": iid, "colour": col}
            else:
                if v is None:
                    continue
                entries = []
                for e in v:
                    iid, col = e.get("id"), e.get("colour")
                    if iid not in self.items or self.items[iid]["slot"] != slot:
                        raise OutfitError(f"lock: '{iid}' is not an item of slot '{slot}'")
                    if col and col not in self.items[iid].get("allowed_colours", []):
                        raise OutfitError(f"lock: colour '{col}' is not allowed for '{iid}'")
                    entries.append({"id": iid, "colour": col})
                out[slot] = entries
        return out

    def lock_sexes(self, locks: dict) -> set:
        s = set()
        for slot, v in locks.items():
            if slot == "garter_colour":
                continue
            entries = v if isinstance(v, list) else [v]
            for e in entries:
                if e.get("id"):
                    s.add(self.item_sex[e["id"]])
        return s

    # ---------------- filtering of garment sets ----------------
    def _set_ok(self, entry, sex, locks, palette_lock, rmin, rmax, check_reveal=True,
                check_palette=True, check_locks=True):
        o = entry["outfit"]
        if check_reveal and not (rmin <= entry["reveal"] <= rmax):
            return False
        if check_palette:
            for iid in self._ids(o):
                if not self.item_viable(iid, palette_lock):
                    return False
        if check_locks:
            for slot, lk in locks.items():
                if slot == "garter_colour":
                    if o["legwear"] and self.items[o["legwear"]].get("allowed_garter_colours"):
                        if lk not in self.items[o["legwear"]]["allowed_garter_colours"]:
                            return False
                        if palette_lock and lk not in palette_lock:
                            return False
                    continue
                if slot in SINGLE_SLOTS:
                    cur = o.get(slot)
                    if lk["id"] and cur != lk["id"]:
                        return False
                    if lk["colour"]:
                        if not cur or lk["colour"] not in self.items[cur].get("allowed_colours", []):
                            return False
                        if palette_lock and lk["colour"] not in palette_lock:
                            return False
                else:
                    if tuple(sorted(o[slot])) != tuple(sorted(e["id"] for e in lk)):
                        return False
                    for e in lk:
                        if e["colour"] and palette_lock and e["colour"] not in palette_lock:
                            return False
        return True

    def reveal_range(self, sex):
        r = [e["reveal"] for e in self.sets[sex]]
        return min(r), max(r)

    def feasible_sets(self, sex, locks, palette_lock, rmin, rmax, preset_mode, exclude_presets):
        key = json.dumps([sex, locks, palette_lock, rmin, rmax, preset_mode, exclude_presets], sort_keys=True)
        cache = self.__dict__.setdefault("_fcache", {})
        if key in cache:
            return cache[key]
        if len(cache) > 256:
            cache.clear()
        sets = [e for e in self.sets[sex] if self._set_ok(e, sex, locks, palette_lock, rmin, rmax)]
        if exclude_presets and preset_mode == "items":
            bad = set(self.preset_sig_items.values())
            sets = [e for e in sets if frozenset((i,) for i in self._ids(e["outfit"])
                                                 if not self.items[i].get("is_empty") and i not in UNDERWEAR_STATES)
                    not in bad]
        cache[key] = (sets, [e["weight"] for e in sets])
        return cache[key]

    def _diagnose(self, sex, locks, palette_lock, rmin, rmax, preset_mode, exclude_presets):
        lo, hi = self.reveal_range(sex)
        if rmax < lo or rmin > hi:
            return (f"the {sex} pool can only produce reveal {lo}-{hi}; requested {rmin}-{rmax}. "
                    f"No garment type outside Faron's nine courtier designs will be invented.")
        no_rev = [e for e in self.sets[sex] if self._set_ok(e, sex, locks, palette_lock, rmin, rmax, check_reveal=False)]
        if not no_rev:
            no_pal = [e for e in self.sets[sex] if self._set_ok(e, sex, locks, None, rmin, rmax,
                                                                check_reveal=False, check_palette=False)]
            if not no_pal:
                return f"the slot locks conflict with each other or with the {sex} pool's incompatibility rules"
            return f"the palette lock {sorted(palette_lock)} leaves no valid {sex} outfit with these locks"
        revs = sorted({e["reveal"] for e in no_rev})
        if not any(rmin <= r <= rmax for r in revs):
            return (f"with these locks/palette the {sex} outfit reveal can only be {revs}; requested {rmin}-{rmax}")
        return (f"every remaining {sex} outfit duplicates a named courtier preset; "
                f"turn exclude_presets off or loosen the locks")

    # ---------------- main entry ----------------
    def generate(self, seed: int, sex: str = "random", reveal_min: int = 0, reveal_max: int = 3,
                 palette_lock=None, exclude_presets: bool = True, preset_match: str = "exact",
                 locks: Optional[dict] = None, max_attempts: int = 500, body_type: str = "") -> dict:
        seed = int(seed)
        reveal_min, reveal_max = int(reveal_min), int(reveal_max)
        if not (0 <= reveal_min <= 3 and 0 <= reveal_max <= 3):
            raise OutfitError("reveal_min and reveal_max must be 0-3")
        if reveal_min > reveal_max:
            raise OutfitError(f"reveal_min ({reveal_min}) is greater than reveal_max ({reveal_max})")
        if preset_match not in ("exact", "items"):
            raise OutfitError("preset_match must be 'exact' or 'items'")
        if palette_lock:
            bad = [c for c in palette_lock if c not in self.palette]
            if bad:
                raise OutfitError(f"palette lock has unknown colour(s) {bad}; palette is {self.palette}")
            palette_lock = list(dict.fromkeys(palette_lock))
        else:
            palette_lock = None
        locks = self.normalise_locks(locks)

        # sex resolution
        lsex = self.lock_sexes(locks)
        if len(lsex) > 1:
            raise OutfitError("slot locks mix male and female items; pools are sex-separate")
        if sex not in ("male", "female", "random"):
            raise OutfitError("sex must be male, female or random")
        if sex != "random" and lsex and sex not in lsex:
            raise OutfitError(f"sex is {sex} but the slot locks use {lsex.pop()} items")
        if sex == "female" and reveal_max < self.reveal_range("female")[0]:
            raise OutfitError(
                f"female reveal_max {reveal_max} is impossible: every female garment set from the nine "
                f"courtier designs is reveal {self.reveal_range('female')[0]}-3. The generator will not "
                f"invent a modest garment. Use reveal_max >= {self.reveal_range('female')[0]}.")
        if sex == "random":
            cands = [lsex.pop()] if lsex else list(SEXES)
            feasible = [s for s in cands if self.feasible_sets(s, locks, palette_lock, reveal_min,
                                                                reveal_max, preset_match, exclude_presets)[0]]
            if not feasible:
                msgs = "; ".join(f"{s}: {self._diagnose(s, locks, palette_lock, reveal_min, reveal_max, preset_match, exclude_presets)}" for s in cands)
                raise OutfitError(f"no sex can satisfy the request ({msgs})")
            srng = random.Random(f"hallnpc|v{ALGO_VERSION}|sex|{seed}")
            sex = feasible[0] if len(feasible) == 1 else feasible[srng.randrange(len(feasible))]

        sets, weights = self.feasible_sets(sex, locks, palette_lock, reveal_min, reveal_max, preset_match, exclude_presets)
        if not sets:
            raise OutfitError(f"cannot build a {sex} outfit: " +
                              self._diagnose(sex, locks, palette_lock, reveal_min, reveal_max, preset_match, exclude_presets))
        for attempt in range(max_attempts):
            rng = random.Random(f"hallnpc|v{ALGO_VERSION}|{seed}|{sex}|{attempt}")
            entry = _choose(rng, sets, weights)
            chosen = self._dress(rng, entry, locks, palette_lock)
            pid = self.match_preset(chosen, preset_match)
            if exclude_presets and pid:
                continue
            return self._render(seed, attempt, sex, entry, chosen, pid, palette_lock,
                                exclude_presets, preset_match, reveal_min, reveal_max, body_type)
        raise OutfitError(f"cannot build a {sex} outfit after {max_attempts} rerolls: "
                          f"every remaining {sex} outfit duplicates a named courtier preset; "
                          f"turn exclude_presets off or loosen the locks")

    def _pick_colour(self, rng, iid, palette_lock, locked):
        if locked:
            return locked
        opts = self.colour_options(iid, palette_lock)
        if not opts:
            return None
        cw = self.items[iid].get("colour_weights", {})
        return _choose(rng, opts, [float(cw.get(c, 1)) for c in opts])

    def _pick_fabric(self, rng, iid):
        fabs = self.items[iid].get("fabrics", [])
        if not fabs:
            return None
        fw = self.items[iid].get("fabric_weights", {})
        return _choose(rng, fabs, [float(fw.get(f, 1)) for f in fabs])

    def _dress_item(self, rng, iid, palette_lock, locked_colour=None, garter_lock=None):
        it = self.items[iid]
        e = {"id": iid}
        if it.get("is_empty"):
            return e
        col = self._pick_colour(rng, iid, palette_lock, locked_colour)
        fab = self._pick_fabric(rng, iid)
        if col:
            e["colour"] = col
        if fab:
            e["fabric"] = fab
        if it.get("allowed_garter_colours"):
            e["garter_colour"] = garter_lock or _choose(
                rng, self.garter_options(iid, palette_lock), [1.0] * len(self.garter_options(iid, palette_lock)))
        return e

    def _dress(self, rng, entry, locks, palette_lock):
        o = entry["outfit"]
        chosen = {}
        for slot in ALL_SLOTS:
            if slot in SINGLE_SLOTS:
                iid = o.get(slot)
                if iid is None:
                    chosen[slot] = None
                    continue
                lk = locks.get(slot) or {}
                chosen[slot] = self._dress_item(rng, iid, palette_lock, lk.get("colour"),
                                                locks.get("garter_colour") if slot == "legwear" else None)
            else:
                lk = {e["id"]: e.get("colour") for e in locks.get(slot, [])}
                chosen[slot] = [self._dress_item(rng, iid, palette_lock, lk.get(iid)) for iid in o[slot]]
        return chosen

    def _fragment(self, e):
        it = self.items[e["id"]]
        txt = it.get("prompt", "")
        if not txt:
            return ""
        col = e.get("colour")
        fab = e.get("fabric")
        if col:
            # A construction colour written into the template that equals the chosen colour
            # becomes "matching" (black stockings + "black lace thigh bands" ->
            # "matching lace thigh bands"), so the colour word is not doubled.
            cw = re.escape(col.replace("_", " "))
            txt = re.sub(r"(?<![\w{-])" + cw + r"(?![\w}-])", "matching", txt)
        txt = txt.replace("{colour}", col.replace("_", " ") if col else "")
        txt = txt.replace("{fabric}", self._fabric_words(it.get("prompt", ""), fab) if fab else "")
        if e.get("garter_colour"):
            txt = txt.replace("{garter_colour}", e["garter_colour"].replace("_", " "))
        extra = it.get("colour_prompt_extras", {}).get(col) if col else None
        if extra:
            txt = f"{txt}, {extra}"
        # "white collar and white cuffs" -> "white collar and cuffs"
        cols = "|".join(re.escape(c.replace("_", " ")) for c in self.palette)
        txt = re.sub(r"\b(" + cols + r") ([a-z]+) and \1 ([a-z]+)\b", r"\1 \2 and \3", txt)
        return re.sub(r"\s{2,}", " ", txt).strip()

    def _fabric_words(self, template: str, fab: str) -> str:
        """Fabric prompt minus qualifier words the item template already says, e.g. template
        'semi-sheer {colour} {fabric} ...' + fabric 'semi-sheer voile' -> 'voile';
        'sheer {colour} {fabric}' + 'sheer chiffon' -> 'chiffon'; '... with fine ... stripes' +
        'fine shirting' -> 'shirting'. The last word (the cloth itself) is always kept."""
        words = self.fabric_prompt[fab].split()
        tmpl = re.sub(r"\{[a-z_]+\}", " ", template.lower())
        have = set(re.findall(r"[a-z]+(?:-[a-z]+)*", tmpl))
        kept = [w for w in words[:-1] if w.lower() not in have] + words[-1:]
        return " ".join(kept)

    def _render(self, seed, attempt, sex, entry, chosen, pid, palette_lock, exclude_presets,
                preset_match, rmin, rmax, body_type=""):
        frags = ["man, formal hall courtier" if sex == "male" else "woman, formal hall courtier"]
        clause = body_retain_clause(sex, body_type)
        if clause:
            frags.append(clause)
        kept_body = " ".join(str(body_type or "").split())
        for slot in self.d["prompt_assembly"]["order"]:
            v = chosen.get(slot)
            entries = v if isinstance(v, list) else ([v] if v else [])
            for e in entries:
                f = self._fragment(e)
                if f:
                    e["prompt"] = f
                    frags.append(f)
        positive = ", ".join(frags)
        neg_tags = []
        for part in [self.d["negative_prompt_base"], self.d["negative_prompt_by_sex"][sex]]:
            neg_tags += [t.strip() for t in part.split(",") if t.strip()]
        neg_tags += _absent_family_negatives(sex, self._ids(entry["outfit"]))
        seen, negs = set(), []
        for t in neg_tags:
            if t.lower() not in seen:
                seen.add(t.lower())
                negs.append(t)
        negative = ", ".join(negs)
        outfit = {
            "generator": "hall_npc_outfits",
            "algo_version": ALGO_VERSION,
            "data_version": self.d["meta"]["version"],
            "data_md5": self.data_md5,
            "seed": seed,
            "attempt": attempt,
            "sex": sex,
            "body_type": kept_body,
            "reveal": entry["reveal"],
            "reveal_range_requested": [rmin, rmax],
            "silhouette": entry["silhouette"],
            "palette_lock": palette_lock,
            "exclude_presets": exclude_presets,
            "preset_match_mode": preset_match,
            "preset_match": pid,
            "slots": chosen,
        }
        return {"positive": positive, "negative": negative, "outfit": outfit}


# ---------------- helpers for string inputs (ComfyUI widgets) ----------------
def parse_palette(s: str) -> List[str]:
    if not s or not s.strip():
        return []
    return [c.strip().lower().replace(" ", "_").replace("-", "_") for c in re.split(r"[,;\n]", s) if c.strip()]


def parse_multi_lock(s: str, slot: str, sex_hint: Optional[str] = None):
    """'' / 'any' -> None (no lock); 'none' -> [] (empty set, accessories) ;
    'id[:colour], id[:colour]' -> exact set."""
    if s is None:
        return None
    s = s.strip()
    if not s or s.lower() == "any":
        return None
    if s.lower() == "none":
        return []
    out = []
    for part in re.split(r"[,;\n]", s):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            iid, col = [x.strip() for x in part.split(":", 1)]
        else:
            iid, col = part, None
        out.append({"id": iid, "colour": col or None})
    return out


_GEN = None


def get_generator() -> HallOutfitGenerator:
    global _GEN
    if _GEN is None:
        _GEN = HallOutfitGenerator()
    return _GEN
