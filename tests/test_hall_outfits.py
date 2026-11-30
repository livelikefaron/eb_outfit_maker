"""Tests for the Hall NPC outfit generator. Run: python3 tests/test_hall_outfits.py  (or pytest)."""
import itertools
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hall_outfits as H  # noqa: E402
from hall_outfits import OutfitError, SINGLE_SLOTS, ALL_SLOTS  # noqa: E402

G = H.HallOutfitGenerator()
N_BIG = int(os.environ.get("HALL_N_BIG", "20000"))
COUNTS = {}


def _count(name, n):
    COUNTS[name] = COUNTS.get(name, 0) + n


def _entries(chosen):
    for slot in ALL_SLOTS:
        v = chosen.get(slot)
        for e in (v if isinstance(v, list) else ([v] if v else [])):
            yield slot, e


def _raises(fn, *needles):
    try:
        fn()
    except OutfitError as e:
        msg = str(e)
        for n in needles:
            assert n in msg, f"expected '{n}' in error: {msg}"
        return msg
    raise AssertionError("expected OutfitError")


def check_outfit(res, palette=None):
    o = res["outfit"]
    sex = o["sex"]
    ch = o["slots"]
    ids = [e["id"] for _, e in _entries(ch)]
    # sex-separate pools, correct slot
    for slot, e in _entries(ch):
        it = G.items[e["id"]]
        assert G.item_sex[e["id"]] == sex, e
        assert it["slot"] == slot, e
        if not it.get("is_empty"):
            if it.get("allowed_colours"):
                assert e.get("colour") in it["allowed_colours"], e
                if palette:
                    assert e["colour"] in palette, (e, palette)
            if it.get("fabrics"):
                assert e.get("fabric") in it["fabrics"], e
            if it.get("allowed_garter_colours"):
                assert e.get("garter_colour") in it["allowed_garter_colours"], e
                if palette:
                    assert e["garter_colour"] in palette
            if palette:
                for c in it.get("requires_colours", []):
                    assert c in palette
    # incompatibilities
    for a, b in itertools.combinations(ids, 2):
        assert frozenset((a, b)) not in G.incompat, (a, b)
    # requirement rules
    for iid, req in H.REQUIRES.items():
        if iid in ids:
            for slot, allowed in req.items():
                assert ch[slot] and ch[slot]["id"] in allowed, (iid, ch[slot])
    # one-piece mutex
    op = ch["one_piece"]
    if op and not G.items[op["id"]].get("is_empty"):
        assert ch["top"] is None and ch["bottom"] is None
        assert o["silhouette"] == "one_piece"
    else:
        assert ch["top"] and ch["bottom"], ch
        assert o["silhouette"] == "separates"
    # footwear required
    assert ch["footwear"] and not G.items[ch["footwear"]["id"]].get("is_empty")
    # underwear set sanity
    uw = [e["id"] for e in ch["underwear_visibility"]]
    assert len(uw) >= 1
    assert sum("_bra" in u for u in uw) <= 1
    if "f_no_underwear" in uw or any(u.endswith("_none_visible") for u in uw):
        assert len(uw) == 1
    # reveal = max item reveal and in requested range
    assert o["reveal"] == max(G.items[i]["reveal"] for i in ids)
    lo, hi = o["reveal_range_requested"]
    assert lo <= o["reveal"] <= hi
    # banned / adults-only on the positive prompt
    pos = res["positive"]
    assert not H.BANNED_RE.search(pos), pos
    assert not H.MINOR_RE.search(pos), pos
    assert "{" not in pos and "}" not in pos
    assert pos.startswith("man, formal hall courtier" if sex == "male" else "woman, formal hall courtier")
    neg = res["negative"].lower()
    for t in ("jewellery", "waistcoat", "necktie", "long tie", "child", "underage"):
        assert t in neg
    # negative never names a chosen garment family in a way that fights it
    if "m_bow_tie" in ids:
        assert "bow tie" not in [t.strip() for t in neg.split(",")]
    if "f_shawl" in ids:
        assert "shawl" not in [t.strip() for t in neg.split(",")]
    # preset match field consistent
    assert o["preset_match"] == G.match_preset(ch, o["preset_match_mode"])
    json.dumps(o)
    return o


def test_data_md5():
    assert H.file_md5(H.DATA_FILE) == H.DATA_MD5
    assert G.data_md5 == H.DATA_MD5
    _count("md5", 1)


def test_data_has_no_banned_items():
    for iid, it in G.items.items():
        assert not H.BANNED_RE.search(it["prompt"]), iid
        assert not H.BANNED_RE.search(iid.replace("_", " ")), iid
    _count("banned_data_items_checked", len(G.items))


def test_determinism():
    G2 = H.HallOutfitGenerator()
    n = 0
    for seed in list(range(300)) + [2**63 + 7, 0xFFFFFFFFFFFFFFFF]:
        for sex in ("male", "female", "random"):
            for kw in ({}, {"palette_lock": ["black", "ivory", "white", "burgundy"]},
                       {"reveal_min": 3} if sex == "female" else {"reveal_max": 1}):
                a = G.generate(seed, sex, **kw)
                b = G.generate(seed, sex, **kw)
                c = G2.generate(seed, sex, **kw)
                assert a == b == c
                n += 1
    _count("determinism_cases", n)


def test_variety():
    for sex in ("male", "female"):
        outs = {json.dumps(G.generate(s, sex)["outfit"]["slots"], sort_keys=True) for s in range(500)}
        assert len(outs) > 400, (sex, len(outs))
    sexes = {G.generate(s, "random")["outfit"]["sex"] for s in range(50)}
    assert sexes == {"male", "female"}
    _count("variety_sets", 2)


def test_big_run_invariants_and_exclude_presets():
    for sex in ("male", "female"):
        matches_exact = matches_items = 0
        for seed in range(N_BIG):
            r = G.generate(seed, sex)
            o = check_outfit(r)
            if G.match_preset(o["slots"], "exact"):
                matches_exact += 1
        assert matches_exact == 0
        _count(f"exclude_presets_exact_{sex}_seeds", N_BIG)
        for seed in range(N_BIG):
            r = G.generate(seed, sex, preset_match="items")
            o = check_outfit(r)
            if G.match_preset(o["slots"], "items") or G.match_preset(o["slots"], "exact"):
                matches_items += 1
        assert matches_items == 0
        _count(f"exclude_presets_items_{sex}_seeds", N_BIG)


def test_presets_reachable_when_exclude_off():
    # with exclude off, random rolls can hit presets (sanity that the check is live)
    for p in G.presets:
        locks = {}
        for slot in ALL_SLOTS:
            v = p["slots"].get(slot)
            if slot in SINGLE_SLOTS:
                if v:
                    locks[slot] = {"id": v["id"], "colour": v.get("colour")}
                    if v.get("garter_colour"):
                        locks["garter_colour"] = v["garter_colour"]
            else:
                locks[slot] = [{"id": e["id"], "colour": e.get("colour")} for e in v]
        for seed in range(20):
            r = G.generate(seed, p["sex"], exclude_presets=False, locks=locks)
            assert r["outfit"]["preset_match"] == p["id"], (p["id"], r["outfit"]["preset_match"])
        _raises(lambda: G.generate(0, p["sex"], exclude_presets=True, locks=locks), "preset")
        _count("presets_reproduced_and_blocked", 1)


def test_reveal_bounds():
    n = 0
    for sex in ("male", "female"):
        lo, hi = G.reveal_range(sex)
        for rmin in range(4):
            for rmax in range(rmin, 4):
                if rmax < lo or rmin > hi:
                    _raises(lambda: G.generate(1, sex, reveal_min=rmin, reveal_max=rmax), "reveal")
                    n += 1
                    continue
                for seed in range(300):
                    o = check_outfit(G.generate(seed, sex, reveal_min=rmin, reveal_max=rmax))
                    assert rmin <= o["reveal"] <= rmax
                    n += 1
    _raises(lambda: G.generate(0, "female", reveal_min=3, reveal_max=2), "greater")
    _count("reveal_cases", n)


def test_female_reveal_max_0_1_errors():
    for rmax in (0, 1):
        for rmin in range(0, rmax + 1):
            msg = _raises(lambda: G.generate(5, "female", reveal_min=rmin, reveal_max=rmax),
                          "female reveal_max", "invent")
    # random sex with reveal_max<=1 must resolve to male only
    for s in range(200):
        assert G.generate(s, "random", reveal_max=1)["outfit"]["sex"] == "male"
    # male cannot reach 2-3
    _raises(lambda: G.generate(0, "male", reveal_min=2), "reveal")
    _count("female_low_reveal_error_cases", 3)


def test_single_slot_item_and_colour_locks():
    n = 0
    for sex in ("male", "female"):
        for slot in SINGLE_SLOTS:
            for it in G.d["pools"][sex][slot]:
                iid = it["id"]
                feasible = any(e["outfit"].get(slot) == iid for e in G.sets[sex])
                if not feasible:
                    # e.g. f_one_piece_none is only ever implicit; check it errors or is implicit
                    continue
                for seed in range(40):
                    try:
                        r = G.generate(seed, sex, locks={slot: {"id": iid}})
                    except OutfitError as e:
                        assert "preset" in str(e), e
                        continue
                    o = check_outfit(r)
                    assert o["slots"][slot]["id"] == iid
                    n += 1
                for col in it.get("allowed_colours", []):
                    for seed in range(8):
                        o = check_outfit(G.generate(seed, sex, locks={slot: {"id": iid, "colour": col}}))
                        assert o["slots"][slot]["colour"] == col
                        n += 1
            # colour-only lock
            cols = {c for it in G.d["pools"][sex][slot] for c in it.get("allowed_colours", [])}
            for col in cols:
                for seed in range(8):
                    o = check_outfit(G.generate(seed, sex, locks={slot: {"colour": col}}))
                    assert o["slots"][slot]["colour"] == col
                    n += 1
    for gc in ["deep_purple", "black", "burgundy", "navy", "ivory"]:
        for seed in range(10):
            o = check_outfit(G.generate(seed, "female", locks={"legwear": {"id": "f_thigh_highs_with_garter_straps"},
                                                               "garter_colour": gc}))
            assert o["slots"]["legwear"]["garter_colour"] == gc
            n += 1
    _raises(lambda: G.generate(0, "female", locks={"legwear": {"id": "f_opaque_tights", "colour": "sage"}}), "not allowed")
    _count("single_slot_lock_cases", n)


def test_multi_slot_locks():
    n = 0
    combos = [("female", "underwear_visibility", [{"id": "f_visible_smooth_bra", "colour": "black"},
                                                   {"id": "f_show_through_briefs", "colour": None}]),
              ("female", "underwear_visibility", [{"id": "f_no_underwear", "colour": None}]),
              ("female", "underwear_visibility", [{"id": "f_visible_lace_bra", "colour": "burgundy"}]),
              ("female", "accessories", [{"id": "f_shawl", "colour": "navy"}]),
              ("female", "accessories", []),
              ("male", "accessories", [{"id": "m_pocket_square", "colour": "lilac"}, {"id": "m_belt", "colour": None}]),
              ("male", "accessories", [])]
    for sex, slot, lk in combos:
        for seed in range(200):
            o = check_outfit(G.generate(seed, sex, locks={slot: lk}))
            got = sorted(e["id"] for e in o["slots"][slot])
            assert got == sorted(e["id"] for e in lk)
            for e in lk:
                if e["colour"]:
                    assert [x for x in o["slots"][slot] if x["id"] == e["id"]][0]["colour"] == e["colour"]
            n += 1
    # lock implies dependent slots
    for seed in range(100):
        o = G.generate(seed, "female", locks={"underwear_visibility": [{"id": "f_show_through_briefs"}]})["outfit"]
        assert o["slots"]["bottom"]["id"] == "f_sheer_slit_midi_skirt"
        o = G.generate(seed, "female", locks={"underwear_visibility": [{"id": "f_visible_lace_bra"}]})["outfit"]
        assert o["slots"]["top"]["id"] in ("f_sheer_open_blouse", "f_plunge_wrap_top")
        o = G.generate(seed, "male", locks={"accessories": [{"id": "m_pocket_square"}]})["outfit"]
        assert o["slots"]["outerwear"]["id"] in ("m_frock_coat", "m_suit_jacket")
        n += 3
    # parse helper
    assert H.parse_multi_lock("f_visible_smooth_bra:black, f_show_through_briefs", "underwear_visibility") == \
        [{"id": "f_visible_smooth_bra", "colour": "black"}, {"id": "f_show_through_briefs", "colour": None}]
    assert H.parse_multi_lock("none", "accessories") == []
    assert H.parse_multi_lock("", "accessories") is None
    _count("multi_slot_lock_cases", n)


def test_conflicting_locks_error():
    cases = [
        ("male", {"top": {"id": "m_open_collar_pinstripe_shirt"}, "neckwear": {"id": "m_bow_tie"}}),
        ("male", {"outerwear": {"id": "m_blazer"}, "accessories": [{"id": "m_pocket_square"}]}),
        ("male", {"outerwear": {"id": "m_outerwear_none"}, "accessories": [{"id": "m_pocket_square"}]}),
        ("female", {"one_piece": {"id": "f_halter_dress"}, "underwear_visibility": [{"id": "f_visible_lace_bra"}]}),
        ("female", {"one_piece": {"id": "f_strapless_wrap_minidress"}, "underwear_visibility": [{"id": "f_show_through_briefs"}]}),
        ("female", {"top": {"id": "f_sleeveless_pinstripe_blouse"}, "underwear_visibility": [{"id": "f_visible_smooth_bra"}]}),
        ("female", {"bottom": {"id": "f_pencil_miniskirt"}, "underwear_visibility": [{"id": "f_show_through_briefs"}]}),
        ("female", {"underwear_visibility": [{"id": "f_no_underwear"}, {"id": "f_visible_lace_bra"}]}),
        ("female", {"top": {"id": "f_plunge_wrap_top"}, "one_piece": {"id": "f_halter_dress"}}),
        ("female", {"top": {"id": "f_plunge_wrap_top"}, "bottom": {"id": "f_pencil_miniskirt"}, "one_piece": {"id": "f_halter_dress"}}),
    ]
    for sex, lk in cases:
        _raises(lambda: G.generate(0, sex, locks=lk))
    _raises(lambda: G.generate(0, "random", locks={"top": {"id": "m_closed_collar_shirt"}, "bottom": {"id": "f_pencil_miniskirt"}}), "mix")
    _raises(lambda: G.generate(0, "male", locks={"bottom": {"id": "f_pencil_miniskirt"}}), "sex is male")
    _raises(lambda: G.generate(0, "female", locks={"top": {"id": "m_frock_coat"}}), "not an item of slot")
    for s in range(50):
        assert G.generate(s, "random", locks={"bottom": {"id": "f_pencil_miniskirt"}})["outfit"]["sex"] == "female"
    _count("conflict_error_cases", len(cases) + 3)


def test_palette_lock():
    rng = random.Random(1)
    n = 0
    for trial in range(400):
        k = rng.randint(2, 8)
        pal = rng.sample(G.palette, k)
        for sex in ("male", "female"):
            try:
                r = G.generate(trial, sex, palette_lock=pal)
            except OutfitError as e:
                assert "palette" in str(e), e
                continue
            o = check_outfit(r, palette=pal)
            if "white" not in pal:
                assert all(e["id"] != "m_contrast_collar_striped_shirt" for _, e in _entries(o["slots"]))
            n += 1
    for seed in range(500):
        check_outfit(G.generate(seed, "female", palette_lock=["sage", "ivory", "white", "black"]),
                     palette=["sage", "ivory", "white", "black"])
        n += 1
    _raises(lambda: G.generate(0, "male", palette_lock=["sage"]), "palette")
    _raises(lambda: G.generate(0, "male", palette_lock=["mauve"]), "unknown colour")
    _count("palette_lock_cases", n)


def test_sex_override():
    import nodes
    node = nodes.HallNPCOutfitGenerator()
    it = nodes.HallNPCOutfitGenerator.INPUT_TYPES()
    spec = it["optional"]["sex_override"]
    assert spec[0] == "STRING" and spec[1].get("forceInput") is True
    assert it["required"]["sex"][0] == ["random", "male", "female"]
    assert it["required"]["sex"][1]["default"] == "random"
    aliases = {
        "male": ["male", "m", "man", "men", "MALE", " Man "],
        "female": ["female", "f", "woman", "women", "Female", " WOMEN "],
        "random": ["random", " Random "],
    }
    n = 0
    for seed in (0, 1, 7, 42):
        for sex, forms in aliases.items():
            dropdown = node.generate(seed, sex, 0, 3, True)
            parsed = json.loads(dropdown[2])
            assert parsed["sex"] in ("male", "female")
            if sex != "random":
                assert parsed["sex"] == sex
            for form in forms:
                got = node.generate(seed, "female" if sex != "female" else "male", 0, 3, True,
                                    sex_override=form)
                assert got == dropdown, (seed, sex, form)
                assert json.loads(got[2])["sex"] == parsed["sex"]
                n += 1
            # Same seed and same resolved sex as the dropdown, including when the socket repeats it.
            assert node.generate(seed, sex, 0, 3, True, sex_override=sex) == dropdown
            n += 1
        # Unconnected and blank keep the dropdown, whichever sex it is.
        for sex in ("male", "female", "random"):
            dropdown = node.generate(seed, sex, 0, 3, True)
            for blank in (None, "", "   ", "\n\t"):
                assert node.generate(seed, sex, 0, 3, True, sex_override=blank) == dropdown
                n += 1
    for bad in ("child", "boy", "other", "malee", "none", "0"):
        try:
            node.generate(0, "male", 0, 3, True, sex_override=bad)
            raise AssertionError(f"expected error for {bad!r}")
        except OutfitError as e:
            msg = str(e)
            assert bad in msg, msg
            assert "accepted values: male, female, random, m, f, man, woman, men, women" in msg, msg
            n += 1
    _count("sex_override_cases", n)


def test_body_type_prompt():
    """Empty body_type leaves the positive prompt as it was; a value is inserted after the lead."""
    base = G.generate(5, "female")
    blank = G.generate(5, "female", body_type="")
    spaces = G.generate(5, "female", body_type="   ")
    assert base["positive"] == blank["positive"] == spaces["positive"]
    assert "retain " not in base["positive"]
    assert base["negative"] == blank["negative"] == spaces["negative"]
    assert base["outfit"]["slots"] == blank["outfit"]["slots"]
    assert base["outfit"]["body_type"] == blank["outfit"]["body_type"] == ""
    female = G.generate(5, "female", body_type="slim")
    assert female["positive"] == base["positive"].replace(
        "woman, formal hall courtier",
        "woman, formal hall courtier, retain her slim body type and proportions", 1)
    assert female["negative"] == base["negative"]
    assert female["outfit"]["slots"] == base["outfit"]["slots"]
    assert female["outfit"]["body_type"] == "slim" and female["outfit"]["sex"] == "female"
    assert not _repeats(female)
    male_base = G.generate(5, "male")
    male = G.generate(5, "male", body_type="broad shoulders, thick heavy torso")
    assert male["positive"] == male_base["positive"].replace(
        "man, formal hall courtier",
        "man, formal hall courtier, retain his broad shoulders, thick heavy torso body type and proportions", 1)
    assert male["outfit"]["body_type"] == "broad shoulders, thick heavy torso"
    assert male["outfit"]["slots"] == male_base["outfit"]["slots"]
    assert not _repeats(male)
    resolved = G.generate(0, "random", body_type="slim")
    pronoun = "his" if resolved["outfit"]["sex"] == "male" else "her"
    assert resolved["positive"].startswith(
        ("man" if resolved["outfit"]["sex"] == "male" else "woman")
        + f", formal hall courtier, retain {pronoun} slim body type and proportions")
    assert "retain their" not in resolved["positive"]
    assert H.body_retain_clause("other", "slim") == "retain their slim body type and proportions"
    assert H.body_retain_clause("female", "  ") == ""
    import nodes
    node = nodes.HallNPCOutfitGenerator()
    spec = node.INPUT_TYPES()["optional"]["body_type"]
    assert spec[0] == "STRING" and spec[1]["default"] == ""
    wired = node.generate(2, "male", 0, 3, True, sex_override="female", body_type="slim")
    assert "retain her slim body type and proportions" in wired[0]
    assert json.loads(wired[2])["sex"] == "female"
    assert json.loads(wired[2])["body_type"] == "slim"
    assert node.generate(2, "male", 0, 3, True)[0] == node.generate(2, "male", 0, 3, True, body_type="")[0]
    _count("body_type_cases", 8)


def test_node_wrapper():
    import nodes
    node = nodes.HallNPCOutfitGenerator()
    it = nodes.HallNPCOutfitGenerator.INPUT_TYPES()
    assert set(it["required"]) == {"seed", "sex", "reveal_min", "reveal_max", "exclude_presets"}
    pos, neg, js = node.generate(42, "female", 2, 3, True, palette_lock="black, ivory, white, burgundy",
                                 lock_footwear="f_ballet_flats_bow", lock_accessories="none",
                                 lock_underwear_visibility="")
    o = json.loads(js)
    assert o["slots"]["footwear"]["id"] == "f_ballet_flats_bow" and o["slots"]["accessories"] == []
    assert node.generate(42, "female", 2, 3, True) == node.generate(42, "female", 2, 3, True)
    try:
        node.generate(1, "female", 0, 1, True)
        raise AssertionError("expected error")
    except OutfitError:
        pass
    _count("node_wrapper_cases", 3)


# Repeated words a reader would see as doubling. Allowed exception (two separate construction
# details named in the JSON template, not a doubled qualifier): the C2 contrast shirt's
# "fine white vertical stripes, white collar and cuffs".
REPEAT_ALLOW = {("m_contrast_collar_striped_shirt", "white")}
REPEAT_STOP = {"and", "the", "a", "at", "to", "with", "in", "of", "on", "by", "below", "above"}
_TOK = __import__("re").compile(r"[a-z]+(?:-[a-z]+)*")


def _repeats(res):
    bad = []
    toks = _TOK.findall(res["positive"].lower())
    for a, b in zip(toks, toks[1:]):
        if a == b:
            bad.append(("adjacent", a))
    for _, e in _entries(res["outfit"]["slots"]):
        t = _TOK.findall(e.get("prompt", "").lower())
        for i, w in enumerate(t):
            for j in range(i + 1, min(i + 5, len(t))):
                if w == t[j] and w not in REPEAT_STOP and (e["id"], w) not in REPEAT_ALLOW:
                    bad.append((e["id"], w))
                if "sheer" in w.split("-") and "sheer" in t[j].split("-"):
                    bad.append((e["id"], "sheer"))
    return bad


def test_no_repeated_words():
    n = 0
    for sex in ("male", "female"):
        for seed in range(N_BIG):
            r = G.generate(seed, sex)
            assert not _repeats(r), (sex, seed, _repeats(r), r["positive"])
            n += 1
    # every item x colour x fabric combination, rendered directly
    for iid, it in G.items.items():
        for col in it.get("allowed_colours") or [None]:
            for fab in it.get("fabrics") or [None]:
                e = {"id": iid}
                if col:
                    e["colour"] = col
                if fab:
                    e["fabric"] = fab
                if it.get("allowed_garter_colours"):
                    e["garter_colour"] = col if col in it["allowed_garter_colours"] else it["allowed_garter_colours"][0]
                e["prompt"] = G._fragment(e)
                fake = {"positive": e["prompt"], "outfit": {"slots": {"x": e}}}
                assert not _repeats(fake), (iid, col, fab, e["prompt"])
                n += 1
    p = G.generate(0, "female", locks={"top": {"id": "f_sheer_open_blouse", "colour": "ivory"},
                                       "bottom": {"id": "f_sheer_slit_midi_skirt", "colour": "navy"}})["positive"]
    assert "semi-sheer ivory voile collared blouse" in p and "sheer navy chiffon midi skirt" in p, p
    p = G.generate(0, "female", locks={"legwear": {"id": "f_lace_top_thigh_highs_with_garter_bands", "colour": "black"}})["positive"]
    assert "sheer black lace-topped thigh-high stockings, matching lace thigh bands" in p, p
    p = G.generate(0, "female", locks={"top": {"id": "f_plunge_wrap_top"}})["positive"]
    assert "with a collar and a wrap front" in p, p
    p = G.generate(0, "male", locks={"top": {"id": "m_contrast_collar_striped_shirt"}})["positive"]
    assert "white collar and cuffs" in p, p
    _count("repeat_word_checks", n)


ALL = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]

if __name__ == "__main__":
    import time
    failed = 0
    for fn in ALL:
        t = time.time()
        try:
            fn()
            print(f"PASS {fn.__name__} ({time.time() - t:.1f}s)")
        except Exception as e:  # noqa
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {fn.__name__}: {e}")
    print(json.dumps(COUNTS, indent=1))
    print(f"{len(ALL) - failed}/{len(ALL)} test functions passed")
    sys.exit(1 if failed else 0)
