"""Tests for Hall String Set / Picker (no ComfyUI needed). Run: python3 tests/test_string_sets.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import string_sets as S  # noqa: E402

COUNTS = {}


def _count(k, n=1):
    COUNTS[k] = COUNTS.get(k, 0) + n


def _set(name, strings, previous=None):
    kw = {f"string_{i + 1}": s for i, s in enumerate(strings)}
    return S.HallStringSet().build(name, previous=previous, **kw)[0]


def _err(fn, needle):
    try:
        fn()
    except ValueError as e:
        assert needle in str(e), str(e)
        return str(e)
    raise AssertionError("expected ValueError")


def test_ten_slots():
    it = S.HallStringSet.INPUT_TYPES()
    assert [k for k in it["required"] if k.startswith("string_")] == [f"string_{i}" for i in range(1, 11)]
    assert it["optional"]["previous"] == (S.SET_TYPE,)
    sets = _set("A", [f"a{i}" for i in range(10)])
    assert sets == [{"name": "A", "strings": [f"a{i}" for i in range(10)]}]
    out = S.HallStringSetPicker().pick(sets, "A", ", ")
    names = S.HallStringSetPicker.RETURN_NAMES
    assert len(out) == len(names) == len(S.HallStringSetPicker.RETURN_TYPES) == 15
    d = dict(zip(names, out))
    assert d["name"] == "A" and d["string_10"] == "a9" and d["joined"] == ", ".join(f"a{i}" for i in range(10))
    assert (d["selected"], d["index_used"], d["count"]) == ("a0", 0, 10)
    _count("ten_slot_checks", 4)


def test_picker_inputs():
    it = S.HallStringSetPicker.INPUT_TYPES()
    assert set(it["required"]) == {"sets", "parent", "separator"}
    assert it["optional"]["set_name"][0] == "STRING" and it["optional"]["set_name"][1]["forceInput"]
    assert it["optional"]["index"][0] == "INT" and it["optional"]["index"][1]["forceInput"]
    assert S.HallStringSetPicker.VALIDATE_INPUTS("anything") is True
    assert S.HallStringSetPicker.VALIDATE_INPUTS("") != True
    _count("picker_input_checks", 5)


def test_wraparound_and_determinism():
    a = _set("A", ["a0", "", "a1", "  ", "a2", "", "", "", "", "a3"])  # 4 non-empty, gaps skipped
    p = S.HallStringSetPicker()
    seen = []
    for i in range(100):
        d = dict(zip(p.RETURN_NAMES, p.pick(a, "A", ", ", index=i)))
        assert d["count"] == 4 and d["index_used"] == i % 4
        assert d["selected"] == f"a{i % 4}"
        assert p.pick(a, "A", ", ", index=i) == p.pick(a, "A", ", ", index=i)
        seen.append(d["selected"])
    assert seen.count("a0") == 25
    full = _set("F", [f"f{i}" for i in range(10)])
    sel = [dict(zip(p.RETURN_NAMES, p.pick(full, "F", ", ", index=i)))["selected"] for i in range(100)]
    assert sel == [f"f{i % 10}" for i in range(100)]
    assert dict(zip(p.RETURN_NAMES, p.pick(full, "F", ", ", index=-1)))["selected"] == "f9"
    _count("wraparound_cases", 201)


def test_set_name_override():
    chain = _set("B", ["b0", "b1", "b2"], previous=_set("A", ["a0", "a1"]))
    p = S.HallStringSetPicker()
    d = dict(zip(p.RETURN_NAMES, p.pick(chain, "A", ", ", set_name="B", index=4)))
    assert d["name"] == "B" and d["selected"] == "b1" and d["count"] == 3
    d = dict(zip(p.RETURN_NAMES, p.pick(chain, "A", ", ", set_name=" B ", index=0)))
    assert d["name"] == "B"
    d = dict(zip(p.RETURN_NAMES, p.pick(chain, "A", ", ", set_name="", index=1)))
    assert d["name"] == "A" and d["selected"] == "a1"  # empty set_name -> dropdown
    d = dict(zip(p.RETURN_NAMES, p.pick(chain, "B", ", ")))
    assert d["name"] == "B"
    dup = _set("A", ["second"], previous=chain)
    assert dict(zip(p.RETURN_NAMES, p.pick(dup, "A", ", ")))["selected"] == "a0"  # first wins
    _count("override_cases", 5)


def test_errors():
    chain = _set("B", ["b0"], previous=_set("Empty", ["", "  ", ""]))
    p = S.HallStringSetPicker()
    msg = _err(lambda: p.pick(chain, "B", ", ", set_name="Nope"), "not in the connected sets")
    assert "'Empty'" in msg and "'B'" in msg
    _err(lambda: p.pick(chain, "Nope", ", "), "not in the connected sets")
    _err(lambda: p.pick(chain, "Empty", ", "), "no non-empty strings")
    _err(lambda: p.pick(chain, "B", ", ", set_name="Empty", index=3), "no non-empty strings")
    _err(lambda: p.pick([], "B", ", "), "available: none")
    _count("error_cases", 5)


def test_joined_matches_cast_presets():
    s = _set("A", ["red hair,", " blue eyes ", "", "tall;"])
    d = dict(zip(S.HallStringSetPicker.RETURN_NAMES, S.HallStringSetPicker().pick(s, "A", " | ")))
    assert d["joined"] == "red hair | blue eyes | tall"
    assert d["string_1"] == "red hair," and d["string_2"] == "blue eyes"
    _count("joined_cases", 2)


def test_no_collision_with_comfy_strings():
    assert not set(S.NODE_CLASS_MAPPINGS) & {"CastPresetsStringSet", "CastPresetsStringSetPicker"}
    assert S.SET_TYPE != "STRING_SET_LIST"
    _count("collision_checks", 2)


ALL = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]

if __name__ == "__main__":
    import json
    failed = 0
    for fn in ALL:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {fn.__name__}: {e}")
    print(json.dumps(COUNTS))
    print(f"{len(ALL) - failed}/{len(ALL)} test functions passed")
    sys.exit(1 if failed else 0)
