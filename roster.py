"""Hall NPC Roster (JSON): one node over the NPC100 dataset.

The file is `{project, set, version, count, npcs:[...]}` or a plain top-level list of
entries. Paths in json_path are resolved against this package directory first, then
ComfyUI's input/ folder, unless the path is absolute. The parsed file is cached and
reloaded when its mtime changes. No third-party imports.
"""
import json
import os

CATEGORY = "Eternal Bloom/Hall NPC"
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_JSON = "data/NPC100_v1.0.json"

# resolved absolute path -> (mtime_ns, entries)
_CACHE = {}


class RosterError(ValueError):
    """Raised when the roster file or the selection cannot be used."""


def resolve_json_path(json_path):
    """Package folder first, then ComfyUI input/, or an absolute path."""
    p = str(json_path or "").strip().strip('"').strip("'")
    if not p:
        raise RosterError("Hall NPC Roster: json_path is empty")
    if os.path.isabs(p):
        if not os.path.isfile(p):
            raise RosterError(f"Hall NPC Roster: file not found: {p}")
        return os.path.abspath(p)
    packaged = os.path.normpath(os.path.join(PACKAGE_DIR, p))
    if os.path.isfile(packaged):
        return packaged
    in_input = _input_dir_file(p)
    if in_input and os.path.isfile(in_input):
        return in_input
    where = in_input if in_input else "ComfyUI input/ (not available)"
    raise RosterError(
        f"Hall NPC Roster: file not found: {p} (looked in {packaged} and {where})")


def _input_dir_file(rel):
    try:
        import folder_paths
    except ImportError:
        return None
    base = os.path.abspath(folder_paths.get_input_directory())
    full = os.path.abspath(os.path.normpath(os.path.join(base, rel)))
    if os.path.commonpath([base, full]) != base:
        return None
    return full


def parse_roster(data):
    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict) and isinstance(data.get("npcs"), list):
        entries = data["npcs"]
    else:
        raise RosterError(
            "Hall NPC Roster: JSON has no npcs list "
            '(expected an object with a "npcs" array, or a top-level array of entries)')
    if not entries:
        raise RosterError(
            "Hall NPC Roster: JSON has no npcs list (the list is empty)")
    seen = set()
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise RosterError(f"Hall NPC Roster: npc entry {i} is not an object")
        npc_id = str(entry.get("id", "")).strip()
        if not npc_id:
            raise RosterError(f"Hall NPC Roster: npc entry {i} has no id")
        if npc_id in seen:
            raise RosterError(f"Hall NPC Roster: duplicate npc id {npc_id}")
        seen.add(npc_id)
    return entries


def load_entries(resolved):
    """Return the cached entry list, reloading when the file mtime changes."""
    st = os.stat(resolved)
    hit = _CACHE.get(resolved)
    if hit is not None and hit[0] == st.st_mtime_ns:
        return hit[1]
    with open(resolved, "r", encoding="utf-8") as f:
        text = f.read()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise RosterError(
            f"Hall NPC Roster: invalid JSON in {resolved}: {e.msg} (line {e.lineno})") from e
    entries = parse_roster(data)
    _CACHE[resolved] = (st.st_mtime_ns, entries)
    return entries


def parse_exclude_ids(exclude_ids):
    out = []
    for part in str(exclude_ids or "").split(","):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    return out


def cycle_subset(entries, filter_sex, exclude_ids):
    sex = str(filter_sex or "any").strip().lower()
    if sex not in ("any", "male", "female"):
        raise RosterError(
            f"Hall NPC Roster: filter_sex must be any, male or female (got {filter_sex!r})")
    excluded = set(parse_exclude_ids(exclude_ids))
    subset = []
    for entry in entries:
        if sex != "any" and str(entry.get("sex", "")).strip().lower() != sex:
            continue
        if str(entry.get("id", "")).strip() in excluded:
            continue
        subset.append(entry)
    return subset


def select_entry(entries, index, npc_id, filter_sex, exclude_ids):
    """Index cycles the filtered subset. A non-blank npc_id selects that id from the
    whole file instead, including an id that was left out of the cycle."""
    subset = cycle_subset(entries, filter_sex, exclude_ids)
    wanted = None if npc_id is None else str(npc_id).strip()
    if wanted:
        match = next((e for e in entries if str(e.get("id", "")).strip() == wanted), None)
        if match is None:
            ids = ", ".join(str(e.get("id", "")).strip() for e in entries) or "none"
            raise RosterError(f"Hall NPC Roster: unknown npc_id {wanted!r} (available: {ids})")
        for i, entry in enumerate(subset):
            if entry is match:
                return match, len(subset), i
        full_i = next(i for i, entry in enumerate(entries) if entry is match)
        return match, len(subset), full_i
    if not subset:
        raise RosterError(
            "Hall NPC Roster: empty subset "
            f"(filter_sex={filter_sex!r}, exclude_ids={exclude_ids!r}); no NPCs left to cycle")
    index_used = int(index) % len(subset)
    return subset[index_used], len(subset), index_used


def _require_int(entry, field):
    npc_id = str(entry.get("id", "")).strip()
    if field not in entry or entry[field] is None:
        raise RosterError(f"Hall NPC Roster: {npc_id} is missing {field}")
    try:
        return int(entry[field])
    except (TypeError, ValueError):
        raise RosterError(f"Hall NPC Roster: {npc_id} {field} is not an integer")


def join_image(image_root, rel):
    rel = "" if rel is None else str(rel)
    root = str(image_root or "").strip()
    if not root:
        return rel
    return os.path.join(root, rel)


def entry_outputs(entry, image_root, count, index_used):
    rec = dict(entry)
    front = join_image(image_root, rec.get("front_image", ""))
    back = join_image(image_root, rec.get("back_image", ""))
    rec["front_image"] = front
    rec["back_image"] = back
    body = rec.get("body_type")
    body = "" if body is None else str(body).strip()
    return (
        str(rec.get("id", "")).strip(),
        str(rec.get("first_name") or ""),
        str(rec.get("sex") or "").strip().lower(),
        body,
        _require_int(rec, "age"),
        _require_int(rec, "height_cm"),
        str(rec.get("prompt_tags") or ""),
        front,
        back,
        json.dumps(rec, ensure_ascii=False),
        int(count),
        int(index_used),
    )


class HallNPCRosterLoader:
    """Read one NPC100 JSON file and emit one roster entry per run."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "json_path": ("STRING", {"default": DEFAULT_JSON, "multiline": False,
                    "tooltip": "Roster JSON. A relative path is tried in this package folder first, then ComfyUI input/."}),
                "index": ("INT", {"default": 0, "min": -2147483648, "max": 2147483647,
                                  "tooltip": "Wraps modulo the filtered count. Negative values wrap too."}),
            },
            "optional": {
                "npc_id": ("STRING", {"forceInput": True,
                    "tooltip": "If connected and non-blank, select this id (e.g. NPC048) instead of index."}),
                "image_root": ("STRING", {"default": "", "multiline": False,
                    "tooltip": "Prefix joined onto front_image and back_image. Empty leaves the dataset's relative paths."}),
                "filter_sex": (["any", "male", "female"], {"default": "any",
                    "tooltip": "When not any, index cycles only this sex."}),
                "exclude_ids": ("STRING", {"default": "", "multiline": False,
                    "tooltip": "Comma-separated ids skipped while cycling by index."}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "INT", "INT",
                    "STRING", "STRING", "STRING", "STRING", "INT", "INT")
    RETURN_NAMES = ("id", "first_name", "sex", "body_type", "age", "height_cm",
                    "prompt_tags", "front_image", "back_image", "record_json",
                    "count", "index_used")
    FUNCTION = "load"
    CATEGORY = CATEGORY
    DESCRIPTION = "One entry from the NPC100 roster JSON. sex and body_type wire straight into the outfit generator."

    @classmethod
    def IS_CHANGED(cls, json_path, index, npc_id=None, image_root="", filter_sex="any", exclude_ids=""):
        try:
            full = resolve_json_path(json_path)
            return os.stat(full).st_mtime_ns
        except Exception:
            return str(json_path)

    def load(self, json_path, index, npc_id=None, image_root="", filter_sex="any", exclude_ids=""):
        resolved = resolve_json_path(json_path)
        entries = load_entries(resolved)
        entry, count, index_used = select_entry(entries, index, npc_id, filter_sex, exclude_ids)
        return entry_outputs(entry, image_root, count, index_used)


NODE_CLASS_MAPPINGS = {"HallNPCRosterLoader": HallNPCRosterLoader}
NODE_DISPLAY_NAME_MAPPINGS = {"HallNPCRosterLoader": "Hall NPC Roster (JSON)"}
