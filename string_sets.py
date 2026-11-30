"""Hall String Set + Hall String Set Picker.

Bundled, renamed versions of Faron's Cast Presets nodes (github.com/livelikefaron/comfy_strings
@95be025, MIT): String Set now holds 10 strings, and the Picker gains optional set_name / index
sockets so a graph can cycle through every entry with an incrementing INT (e.g. 0..99).
Distinct node ids and a distinct link type, so they cannot collide with comfy_strings.
No files are read or written; the text lives in the node widgets / workflow JSON.
"""

SLOTS = 10
SET_TYPE = "HALL_STRING_SET_LIST"
PLACEHOLDER = "(connect a Hall String Set)"
CATEGORY = "Eternal Bloom/Hall NPC"


class HallStringSet:
    """A set name plus up to 10 strings. Chain several via 'previous' to build a list."""

    @classmethod
    def INPUT_TYPES(cls):
        req = {"name": ("STRING", {"default": "Example Set", "multiline": False})}
        for i in range(1, SLOTS + 1):
            req[f"string_{i}"] = ("STRING", {"default": "", "multiline": True})
        return {"required": req, "optional": {"previous": (SET_TYPE,)}}

    RETURN_TYPES = (SET_TYPE,)
    RETURN_NAMES = ("sets",)
    FUNCTION = "build"
    CATEGORY = CATEGORY

    def build(self, name, previous=None, **strings):
        items = list(previous) if previous else []
        items.append({
            "name": str(name).strip(),
            "strings": [str(strings.get(f"string_{i}", "") or "") for i in range(1, SLOTS + 1)],
        })
        return (items,)


def _clean(s):
    return s.strip().rstrip(",;").strip()


def find_set(sets, wanted):
    target = str(wanted).strip()
    match = next((s for s in (sets or []) if s["name"] == target), None)
    if match is None:
        names = ", ".join(repr(s["name"]) for s in (sets or [])) or "none"
        raise ValueError(f"Hall String Set Picker: set '{target}' is not in the connected sets "
                         f"(available: {names})")
    return match


def select_entry(match, index=None):
    """Non-empty entries of the set, in slot order; index wraps modulo their count.
    Returns (selected, index_used, count). index None -> entry 0."""
    entries = [s.strip() for s in match["strings"] if s.strip()]
    if not entries:
        raise ValueError(f"Hall String Set Picker: set '{match['name']}' has no non-empty strings")
    n = len(entries)
    i = 0 if index is None else int(index) % n
    return entries[i], i, n


class HallStringSetPicker:
    """Pick one Hall String Set (dropdown, or the set_name socket) and one entry (index socket)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "sets": (SET_TYPE,),
                # Options are filled in by the frontend from the connected Hall String Set nodes.
                "parent": ([PLACEHOLDER],),
                "separator": ("STRING", {"default": ", ", "multiline": False}),
            },
            "optional": {
                "set_name": ("STRING", {"forceInput": True,
                                        "tooltip": "If connected, overrides the parent dropdown."}),
                "index": ("INT", {"forceInput": True,
                                  "tooltip": "If connected, picks that entry (wraps modulo the "
                                             "number of non-empty strings). Not connected = entry 0."}),
            },
        }

    RETURN_TYPES = ("STRING",) * (SLOTS + 2) + ("STRING", "INT", "INT")
    RETURN_NAMES = (("name",) + tuple(f"string_{i}" for i in range(1, SLOTS + 1)) + ("joined",)
                    + ("selected", "index_used", "count"))
    FUNCTION = "pick"
    CATEGORY = CATEGORY

    @classmethod
    def VALIDATE_INPUTS(cls, parent):
        # The dropdown list is dynamic (built from the graph), so skip ComfyUI's fixed-list check.
        # The real check happens in pick(), against the sets actually connected.
        if not isinstance(parent, str) or not parent.strip():
            return "No parent selected"
        return True

    def pick(self, sets, parent, separator, set_name=None, index=None):
        wanted = set_name if (set_name is not None and str(set_name).strip()) else parent
        match = find_set(sets, wanted)
        strings = [s.strip() for s in match["strings"]]
        joined = separator.join(c for c in (_clean(s) for s in strings) if c)
        selected, used, count = select_entry(match, index)
        return (match["name"], *strings, joined, selected, used, count)


NODE_CLASS_MAPPINGS = {
    "HallNPCStringSet": HallStringSet,
    "HallNPCStringSetPicker": HallStringSetPicker,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "HallNPCStringSet": "Hall String Set (10)",
    "HallNPCStringSetPicker": "Hall String Set Picker",
}
