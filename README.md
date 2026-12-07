# Hall NPC nodes (Eternal Bloom) — ComfyUI custom node pack

Six nodes, all under `Eternal Bloom/Hall NPC`: **Hall NPC Outfit Generator**, **Hall NPC Roster (JSON)**, **Hall String Set (10)**, **Hall String Set Picker**, **Hall Load Image By Path**, **Outfit Wildcard Template**. Built so one big subgraph can be run 100 times with an incrementing INT for an NPC100 list.


## Outfit Wildcard Template

Use **Outfit Wildcard Template (Eternal Bloom)** for outfits outside the Hall's bundled catalog. Its API class type is `OutfitWildcardTemplate`. Send the wildcard pools as a JSON string in `wildcards_json`, or wire a STRING output into that input. The node reads the pools from the prompt and needs no files or extra ComfyUI extensions.

Example ComfyUI API node:

```json
{
  "class_type": "OutfitWildcardTemplate",
  "inputs": {
    "seed": 42,
    "positive_template": "adult traveler in __outfit__",
    "negative_template": "modern logos, plastic fabric",
    "wildcards_json": "{\"outfit\":[\"linen tunic and pleated trousers\",\"__colour__ wool coat with a matching skirt\"],\"colour\":[\"olive\",\"navy\"]}"
  }
}
```

Each wildcard draws uniformly from its pool, and repeats of the same name reuse the selected value throughout both prompts. Pool entries may refer to other pools. Use whole outfit entries or nested entries when pieces should stay together. An empty string can be a choice. Missing pools and circular references raise an error. The same seed, templates and pools reproduce the same outfit. Output order is positive prompt, negative prompt and outfit JSON containing the resolved selections. The Hall NPC Outfit Generator retains its original data, constraints, and node ID.

## Hall NPC Outfit Generator

Random outfits for background NPCs in the Hall of Ascension (all-adult cast). Every garment type,
colour, fabric, weight, incompatibility and preset comes from `data/hall_npc_outfits_v0.1.json`
(Faron's nine courtier designs C1–C9, compiled by Plots). Nothing is invented. No jewellery,
waistcoats or long neckties exist in the pools, and they are always in the negative prompt.

- Node: **Hall NPC Outfit Generator (Eternal Bloom)**, category `Eternal Bloom/Hall NPC`, class `HallNPCOutfitGenerator`
- No extra pip dependencies (standard library only).
- Data md5: `a411500200ce6bdfadb1879ca4ab731f` (`data/hall_npc_outfits_v0.1.json.md5`, also reported in every outfit JSON).

## Install (RunPod pod, ComfyUI at /workspace/runpod-slim/ComfyUI)

```bash
cd /workspace/runpod-slim/ComfyUI/custom_nodes && git clone https://github.com/livelikefaron/eb_outfit_maker.git && cd eb_outfit_maker && md5sum -c data/hall_npc_outfits_v0.1.json.md5 && PY=$( [ -x ../../.venv/bin/python ] && echo ../../.venv/bin/python || echo python3 ) && $PY tests/run_all.py | tail -1
```

Then restart ComfyUI.

Update an existing checkout with:

```bash
git -C /workspace/runpod-slim/ComfyUI/custom_nodes/eb_outfit_maker pull
```

No pip install is needed. After the restart the nodes appear under `Eternal Bloom/Hall NPC`. The
pack can sit next to `comfy_strings` (Cast Presets): node ids and the set link type are different. The
custom-node folder name is whatever the clone directory is called (`eb_outfit_maker` above); node code,
the data checksum, and the frontend extension URL (`/extensions/<folder>/hall_string_sets.js`) follow
that directory and do not assume the name `comfy_hall_npc_outfits`.

### Inputs

| Input | Type | Default | Meaning |
|---|---|---|---|
| seed | INT | 0 | Deterministic. Same seed + inputs = same outfit. |
| sex | male / female / random | random | Random picks per seed among the sexes that can satisfy the other inputs. |
| sex_override | STRING socket | unconnected | Wire input (`forceInput`, no widget). If connected and non-blank after trim and lowercase, overrides `sex`. Accepted: `male`, `female`, `random`, and the aliases `m`, `f`, `man`, `woman`, `men`, `women`. Anything else raises an error listing those values. Blank or unconnected keeps the dropdown. The sex actually used is `outfit_json`'s `sex` (`random` resolves to `male` or `female` for that seed). Wire the roster's `sex` here. |
| body_type | STRING | "" | If non-empty, inserted immediately after the subject lead so the body is not restyled to the outfit: `retain his/her/their [body_type] body type and proportions` (`his` for male, `her` for female, `their` otherwise, using the resolved sex). Empty leaves the positive prompt unchanged. Wire the roster's `body_type` here. Stored on `outfit_json` as `body_type`. |
| reveal_min / reveal_max | INT 0–3 | 0 / 3 | Outfit reveal = max reveal of chosen items. Male pool spans 0–1, female 2–3. Female reveal_max 0–1 raises an error (no modest garment is invented). |
| exclude_presets | BOOLEAN | on | Never output a C1–C9 duplicate (see below). Off allows presets (e.g. reproduce a courtier with locks). |
| palette_lock | STRING | "" | Comma list of palette colours, e.g. `black, ivory, burgundy`. Every chosen colour (incl. garter colour) must be in it. Items with no remaining colour are skipped; contrast-collar shirt needs `white`. |
| preset_match | exact / items | exact | Duplicate definition used by exclude_presets. |
| lock_<slot> | combo | any | Pin outerwear/top/neckwear/bottom/one_piece/legwear/footwear to an item id. Must match the sex. |
| lock_<slot>_colour | combo | any | Pin that slot's colour (alone, or with an item id). |
| lock_garter_colour | combo | any | Garter strap colour for `f_thigh_highs_with_garter_straps`. |
| lock_underwear_visibility | STRING | "" | Exact set, `id[:colour]` comma list, e.g. `f_visible_smooth_bra:black, f_show_through_briefs`. |
| lock_accessories | STRING | "" | Exact set, e.g. `m_belt:black`, or `none` for no accessories. |

Locks still honour incompatibilities and the one-piece/separates mutex; impossible combinations raise a clear error.

Drive `sex_override` from a list: put `female`, `male`, `random` (or the aliases above) in a **Hall String Set (10)**, chain it to **Hall String Set Picker**, and wire the picker's `selected` output to `sex_override`. The picker's `index` (the incrementing Int, or `index` 0, 1, 2 for those three entries) chooses the string. A blank selected string leaves the `sex` dropdown in charge.

### Outputs

| Output | Type | Content |
|---|---|---|
| positive | STRING | `man/woman, formal hall courtier`, then (when `body_type` is set) `retain his/her [body_type] body type and proportions`, then item prompts in `prompt_assembly.order` with colour/fabric filled. |
| negative | STRING | `negative_prompt_base` + sex negatives + tags for absent garment families (e.g. `bow tie`, `shawl`, `garter straps`), deduped. |
| outfit_json | STRING | sex, body_type, reveal, silhouette, seed, attempt, data md5, per-slot item id/colour/fabric/garter_colour/prompt, preset_match. |

### Rules implemented

- Pools are sex-separate. Women: silhouette first (separates 3 : one-piece 2); a dress empties top and bottom.
- Valid garment sets are enumerated up front (120 male, 1488 female) from the JSON's `incompatible_with` lists (treated symmetrically) plus the requirement rules (pocket square needs frock coat/suit jacket; belt needs trousers; bow tie needs closed collar; show-through briefs need the sheer midi; visible bra needs an opening top). A set is drawn by the product of the JSON weights / include chances, then colours (`colour_weights`) and fabrics (`fabric_weights`) are drawn.
- Underwear: one state (`*_none_visible`, `f_no_underwear`) or 1–2 visible garments (max one bra; pair weight ×0.5). `f_no_underwear` weight ×3 on the strapless wrap minidress (JSON "prefer").
- **Duplicate (exact, default, per NODE_BRIEF):** the set of non-empty item ids with their colours (and garter colour) equals a preset's. Fabric is ignored. Underwear *states* (`f_no_underwear`, `*_none_visible`) are ignored, so charcoal wrap dress + black lace-top stockings + black stilettos is blocked whatever the underwear state (NODE_BRIEF C7 note). **items** mode: same non-empty item ids, any colours.
- Prompt cleanup (JSON untouched): fabric qualifiers already in the template are dropped
  ("semi-sheer ivory voile", "sheer navy chiffon", "lilac shirting shirt with fine ... stripes");
  a construction colour in the template equal to the chosen colour becomes "matching"
  ("sheer black lace-topped stockings, matching lace thigh bands"); "X collar and X cuffs" -> "X collar and cuffs".
- Rerolls are deterministic: attempt k uses RNG seeded from `(seed, sex, k)`.


## Hall String Set (10) / Hall String Set Picker

Bundled, renamed copies of the Cast Presets nodes (github.com/livelikefaron/comfy_strings @95be025,
MIT, see `LICENSE_cast_presets_MIT.txt`), with 10 strings per set and two optional sockets on the
picker. Same feel: chain sets through `previous`, the picker's `parent` dropdown fills itself from the
chained set names (`web/js/hall_string_sets.js`). Text lives in the widgets/workflow; no files.

**Hall String Set (10)** — id `HallNPCStringSet`

| Input | Type | Meaning |
|---|---|---|
| name | STRING | Set name shown in the picker dropdown. |
| string_1 … string_10 | STRING (multiline) | Entries; leave unused ones empty. |
| previous (optional) | HALL_STRING_SET_LIST | Earlier set in the chain. |

| Output | Type | |
|---|---|---|
| sets | HALL_STRING_SET_LIST | The chain so far plus this set. |

**Hall String Set Picker** — id `HallNPCStringSetPicker`

| Input | Type | Meaning |
|---|---|---|
| sets | HALL_STRING_SET_LIST | Last set of the chain. |
| parent | dropdown | Set to use (filled from the chain). |
| separator | STRING | Joiner for `joined` (default `, `). |
| set_name (optional socket) | STRING | If connected and non-empty, overrides `parent`. |
| index (optional socket) | INT | If connected, picks entry `index mod count`, counting only non-empty strings in slot order. Not connected = entry 0. Negative values wrap too. |

| Output | Type | Meaning |
|---|---|---|
| name | STRING | Chosen set's name. |
| string_1 … string_10 | STRING | Chosen set's slots, trimmed (as Cast Presets). |
| joined | STRING | Non-empty slots joined by `separator` (as Cast Presets). |
| selected | STRING | The entry picked by `index`. |
| index_used | INT | `index mod count`. |
| count | INT | Non-empty strings in the chosen set. |

Errors: unknown set name (lists the available names); chosen set has no non-empty strings.
If two sets share a name, the first in the chain wins.

## Hall Load Image By Path — id `HallNPCLoadImageByPath`

Core **Load Image** (ComfyUI 0.46) takes a file dropdown, not a STRING: the UI won't connect a STRING
to it, and an API graph that links a STRING into it fails validation. This node takes the filename as
a STRING instead.

| Input | Type | Meaning |
|---|---|---|
| path | STRING | Filename relative to ComfyUI `input/` (sub-folders OK, `../` refused), or an absolute path. |

| Output | Type | Meaning |
|---|---|---|
| image | IMAGE | Same decoding as core Load Image for still images (checked identical on PNG/RGBA). |
| mask | MASK | 1 − alpha; 64×64 zeros if the file has no alpha (as core). |
| resolved_path | STRING | Full path that was loaded. |

Note: an absolute path lets the graph read any image file the ComfyUI process can read.

## Driving 100 runs (NPC100)

1. Make up to 10 **Hall String Set (10)** nodes, chained (10 × 10 = 100 entries), e.g. one set per
   10 NPCs: `NPC 01-10`, `NPC 11-20`, … Strings can be prompt text or image filenames.
2. Add a core **Int** node (`utilities/primitive`, id `PrimitiveInt`). Its value widget has a
   *control after generate* setting (default `fixed`); set it to `increment` and the value to `0`.
3. Picking across all 100: make one more set, `Set names`, whose 10 strings are the 10 set names. Picker A
   reads `Set names` with `index` = `Int // 10` (core **Math Expression**, expression `a // 10`,
   input `a` = Int, use its INT output). Picker A `selected` → Picker B `set_name`; Int → Picker B
   `index` (wraps mod 10 when every set has 10 entries). Picker B `selected` is entry N.
   For a single list of ≤10, just wire Int → `index`.
4. Queue with batch count 100 (Run ×100). Each queued run takes the next Int value: 0..99.
5. Images by filename: Picker `selected` → **Hall Load Image By Path** `path` → IMAGE/MASK.
   Put the files in ComfyUI `input/` (or use absolute paths).

## NPC100 batch

`data/NPC100_v1.0.json` is the 100-person roster (NPC001–NPC100; md5 in `data/NPC100_v1.0.json.md5`). **Hall NPC Roster (JSON)** (`HallNPCRosterLoader`) reads it. `json_path` defaults to `data/NPC100_v1.0.json` and is resolved in this package folder first, then ComfyUI `input/`, or as an absolute path. The file is cached and reloaded when its modification time changes.

1. Core **Int** (`PrimitiveInt`). Set *control after generate* to `increment` and the value to `0`.
2. **Hall NPC Roster (JSON)**. Wire Int → `index` (wraps modulo the filtered count).
3. **Hall NPC Outfit Generator**. Wire roster `sex` → `sex_override`, and roster `body_type` → `body_type`. The positive prompt then starts `man/woman, formal hall courtier, retain his/her [body_type] body type and proportions`, so Qwen keeps that body instead of adapting it to the clothes. Leave `body_type` empty and the outfit prompt is unchanged.
4. One positive prompt for the image: core **Concatenate Text** (`StringConcatenate`, category `text`) joins roster `prompt_tags` (`string_a`) and the outfit `positive` (`string_b`) with delimiter `, `.
5. Images: copy `generic_npc_dolls/` into ComfyUI `input/`, then roster `front_image` or `back_image` → **Hall Load Image By Path** `path`. With `image_root` empty those paths stay relative to `input/`.

`npc_id` (wire input) selects one id, for example `NPC048`, instead of `index`. `filter_sex` and `exclude_ids` limit which entries `index` cycles through. Queue with batch count 100 so each run takes the next Int.

## Tests

`python3 tests/run_all.py` (outfit generator + string sets + roster). `HALL_N_BIG` changes the 20k-seed run.
