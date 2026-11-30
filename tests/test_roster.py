"""Tests for Hall NPC Roster (JSON). Run: python3 tests/test_roster.py"""
import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import roster as R  # noqa: E402

COUNTS = {}
DATA = os.path.join(R.PACKAGE_DIR, "data", "NPC100_v1.0.json")
MD5 = "c0cb403f0acc6260446f5651f216dda7"


def _count(k, n=1):
    COUNTS[k] = COUNTS.get(k, 0) + n


def _err(fn, needle):
    try:
        fn()
    except R.RosterError as e:
        assert needle in str(e), str(e)
        return str(e)
    raise AssertionError(f"expected RosterError containing {needle!r}")


def _entries():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)["npcs"]


def test_bundled_file_count_and_md5():
    digest = hashlib.md5(open(DATA, "rb").read()).hexdigest()
    assert digest == MD5
    sidecar = open(DATA + ".md5", encoding="utf-8").read()
    assert sidecar == f"{MD5}  data/NPC100_v1.0.json\n"
    node = R.HallNPCRosterLoader()
    row = node.load("data/NPC100_v1.0.json", 0)
    names = R.HallNPCRosterLoader.RETURN_NAMES
    assert len(row) == len(names) == len(R.HallNPCRosterLoader.RETURN_TYPES) == 12
    d = dict(zip(names, row))
    assert d["count"] == 100 and d["id"] == "NPC001" and d["first_name"] == "Edric"
    assert d["sex"] == "male" and d["age"] == 43 and d["height_cm"] == 191
    assert d["index_used"] == 0
    assert d["front_image"].startswith("generic_npc_dolls/") and not os.path.isabs(d["front_image"])
    it = node.INPUT_TYPES()
    assert it["required"]["json_path"][1]["default"] == "data/NPC100_v1.0.json"
    assert it["optional"]["npc_id"][1]["forceInput"] is True
    assert it["optional"]["filter_sex"][0] == ["any", "male", "female"]
    assert R.NODE_DISPLAY_NAME_MAPPINGS["HallNPCRosterLoader"] == "Hall NPC Roster (JSON)"
    assert R.HallNPCRosterLoader.CATEGORY == "Eternal Bloom/Hall NPC"
    _count("bundled", 6)


def test_wrap():
    node = R.HallNPCRosterLoader()
    first = node.load("data/NPC100_v1.0.json", 0)
    assert node.load("data/NPC100_v1.0.json", 100)[0] == first[0] == "NPC001"
    assert node.load("data/NPC100_v1.0.json", 100)[11] == 0
    assert node.load("data/NPC100_v1.0.json", 200)[0] == "NPC001"
    last = node.load("data/NPC100_v1.0.json", -1)
    assert last[0] == "NPC100" and last[11] == 99 and last[10] == 100
    assert node.load("data/NPC100_v1.0.json", 99)[0] == "NPC100"
    _count("wrap", 4)


def test_npc_id_select():
    node = R.HallNPCRosterLoader()
    row = dict(zip(node.RETURN_NAMES, node.load("data/NPC100_v1.0.json", 0, npc_id="NPC048")))
    assert row["id"] == "NPC048" and row["first_name"] == "Jessamy" and row["sex"] == "female"
    assert row["body_type"] == "slim"
    assert row["index_used"] == 47 and row["count"] == 100
    rec = json.loads(row["record_json"])
    assert "Faron approved" in rec["override_note"]
    assert "68ee824f" in rec["override_note"]
    # blank and whitespace fall back to index; padding around the id still matches
    assert node.load("data/NPC100_v1.0.json", 3, npc_id="")[0] == "NPC004"
    assert node.load("data/NPC100_v1.0.json", 3, npc_id="   ")[0] == "NPC004"
    assert node.load("data/NPC100_v1.0.json", 0, npc_id=" NPC048 ")[0] == "NPC048"
    # id select is not cycling: an excluded id is still returned
    kept = node.load("data/NPC100_v1.0.json", 0, npc_id="NPC048", exclude_ids="NPC048")
    assert kept[0] == "NPC048" and kept[10] == 99
    _count("npc_id", 5)


def test_filter_and_exclude():
    node = R.HallNPCRosterLoader()
    entries = _entries()
    males = [e["id"] for e in entries if e["sex"] == "male"]
    females = [e["id"] for e in entries if e["sex"] == "female"]
    assert len(males) == len(females) == 50
    row = node.load("data/NPC100_v1.0.json", 0, filter_sex="male")
    assert row[0] == males[0] and row[2] == "male" and row[10] == 50 and row[11] == 0
    assert node.load("data/NPC100_v1.0.json", 50, filter_sex="male")[0] == males[0]
    assert node.load("data/NPC100_v1.0.json", -1, filter_sex="female")[0] == females[-1]
    skipped = node.load("data/NPC100_v1.0.json", 0, exclude_ids="NPC001, NPC002")
    assert skipped[0] == "NPC003" and skipped[10] == 98 and skipped[11] == 0
    both = node.load("data/NPC100_v1.0.json", 0, filter_sex="male", exclude_ids=" NPC001 , NPC002 ")
    assert both[0] == males[1] and both[2] == "male" and both[10] == 49
    # excluding a female does not change the male cycle
    same = node.load("data/NPC100_v1.0.json", 1, filter_sex="male", exclude_ids="NPC002")
    assert same[0] == males[1] and same[10] == 50
    _count("filter_exclude", 6)


def test_errors():
    node = R.HallNPCRosterLoader()
    _err(lambda: node.load("data/no_such_roster.json", 0), "file not found")
    _err(lambda: node.load("", 0), "json_path is empty")
    _err(lambda: node.load("data/NPC100_v1.0.json", 0, npc_id="NPC999"), "unknown npc_id")
    msg = _err(lambda: node.load("data/NPC100_v1.0.json", 0, npc_id="NOPE"), "unknown npc_id 'NOPE'")
    assert "NPC001" in msg and "NPC100" in msg
    all_ids = ",".join(e["id"] for e in _entries())
    _err(lambda: node.load("data/NPC100_v1.0.json", 0, exclude_ids=all_ids), "empty subset")
    _err(lambda: node.load("data/NPC100_v1.0.json", 0, filter_sex="female",
                           exclude_ids=",".join(e["id"] for e in _entries() if e["sex"] == "female")),
         "empty subset")
    with tempfile.TemporaryDirectory() as tmp:
        bad = os.path.join(tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{")
        _err(lambda: node.load(bad, 0), "invalid JSON")
        no_list = os.path.join(tmp, "nolist.json")
        with open(no_list, "w", encoding="utf-8") as f:
            json.dump({"count": 1}, f)
        _err(lambda: node.load(no_list, 0), "no npcs list")
        empty = os.path.join(tmp, "empty.json")
        with open(empty, "w", encoding="utf-8") as f:
            json.dump({"npcs": []}, f)
        _err(lambda: node.load(empty, 0), "no npcs list")
        not_obj = os.path.join(tmp, "scalar.json")
        with open(not_obj, "w", encoding="utf-8") as f:
            json.dump(1, f)
        _err(lambda: node.load(not_obj, 0), "no npcs list")
    _count("errors", 9)


def test_npc048_override_and_body_type():
    node = R.HallNPCRosterLoader()
    row = dict(zip(node.RETURN_NAMES, node.load(DATA, 4, npc_id="NPC048")))
    assert row["body_type"] == "slim"
    assert row["sex"] == "female"
    text = row["record_json"]
    assert "override_note" in text
    assert "2026-11-30 Faron approved: current doll look" in text
    # absolute path to the bundled file resolves as-is
    again = node.load(os.path.abspath(DATA), 0, npc_id="NPC048")
    assert again[0] == "NPC048" and again[3] == "slim"
    _count("npc048", 3)


def test_relative_path_and_image_root():
    node = R.HallNPCRosterLoader()
    resolved = R.resolve_json_path("data/NPC100_v1.0.json")
    assert resolved == os.path.abspath(DATA)
    assert R.resolve_json_path(os.path.abspath(DATA)) == os.path.abspath(DATA)
    bare = node.load("data/NPC100_v1.0.json", 0)
    assert bare[7] == "generic_npc_dolls/Edric_NPC001/NPC001_Edric_front_nude.png"
    assert bare[8] == "generic_npc_dolls/Edric_NPC001/NPC001_Edric_back_nude.png"
    rooted = node.load("data/NPC100_v1.0.json", 0, image_root="/dolls")
    assert rooted[7] == "/dolls/generic_npc_dolls/Edric_NPC001/NPC001_Edric_front_nude.png"
    assert rooted[8].endswith("NPC001_Edric_back_nude.png")
    rec = json.loads(rooted[9])
    assert rec["front_image"] == rooted[7] and rec["back_image"] == rooted[8]
    # package path wins over a same relative path sitting in ComfyUI input/
    with tempfile.TemporaryDirectory() as tmp:
        nested = os.path.join(tmp, "data")
        os.makedirs(nested)
        json.dump([{"id": "FAKE", "sex": "male", "age": 1, "height_cm": 1}], open(
            os.path.join(nested, "NPC100_v1.0.json"), "w"))
        only = os.path.join(tmp, "only_in_input.json")
        json.dump([{"id": "INP", "first_name": "In", "sex": "female", "age": 40,
                    "height_cm": 170, "body_type": None, "prompt_tags": "tag",
                    "front_image": "a.png", "back_image": "b.png"}], open(only, "w"))
        import types
        fake = types.ModuleType("folder_paths")
        fake.get_input_directory = lambda: tmp
        sys.modules["folder_paths"] = fake
        try:
            assert R.resolve_json_path("data/NPC100_v1.0.json") == os.path.abspath(DATA)
            assert node.load("data/NPC100_v1.0.json", 0)[0] == "NPC001"
            found = R.resolve_json_path("only_in_input.json")
            assert found == os.path.abspath(only)
            row = dict(zip(node.RETURN_NAMES, node.load("only_in_input.json", 0)))
            assert row["id"] == "INP" and row["body_type"] == "" and row["sex"] == "female"
        finally:
            sys.modules.pop("folder_paths", None)
    _count("paths", 6)


def test_plain_list_and_mtime_cache():
    node = R.HallNPCRosterLoader()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "list.json")

        def write(obj, stamp):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(obj, f)
            os.utime(path, (stamp, stamp))

        one = {"id": "A", "first_name": "Ada", "sex": "female", "age": 30, "height_cm": 160,
               "body_type": "slim build", "prompt_tags": "tags", "front_image": "f.png",
               "back_image": "b.png"}
        write([one], 1_700_000_000)
        assert node.load(path, 0)[0] == "A"
        assert node.load(path, 5)[0] == "A" and node.load(path, 5)[11] == 0
        cached = R.load_entries(path)
        assert R.load_entries(path) is cached
        changed_before = node.IS_CHANGED(path, 0)
        two = dict(one, id="B", first_name="Bea", sex="male", body_type="lean build")
        write([one, two], 1_700_000_100)
        assert R.load_entries(path) is not cached
        assert node.load(path, 1)[0] == "B"
        assert node.load(path, -1)[0] == "B"
        assert node.IS_CHANGED(path, 0) != changed_before
        assert node.IS_CHANGED(path, 0) == os.stat(path).st_mtime_ns
    _count("cache", 4)


ALL = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]

if __name__ == "__main__":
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
