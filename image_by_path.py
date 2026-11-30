"""Hall Load Image By Path: load an image from a filename STRING (e.g. a Hall String Set Picker
'selected' output). Core LoadImage takes a combo widget, which a STRING output can't feed in the UI.

Path resolution: an absolute path is used as-is (any readable image on the machine); anything
else is resolved by ComfyUI's own folder_paths.get_annotated_filepath, i.e. relative to input/
(ComfyUI's "[output]" / "[temp]" / "[input]" suffixes also work) and it refuses "../" escapes.
Core LoadImage.load_image in ComfyUI 0.46 rejects absolute paths, so decoding uses the same
Pillow steps as core LoadImage's still-image path: EXIF rotation, RGB float image, mask = 1 - alpha
(64x64 zeros when there is no alpha), multi-frame files stacked when frames share a size.
"""
import hashlib
import os

CATEGORY = "Eternal Bloom/Hall NPC"


def resolve_image_path(path):
    import folder_paths  # ComfyUI module, only importable inside ComfyUI
    p = str(path or "").strip().strip('"').strip("'")
    if not p:
        raise ValueError("Hall Load Image By Path: path is empty")
    if os.path.isabs(p):
        full = p
    else:
        full = folder_paths.get_annotated_filepath(p)  # relative -> input/ (or annotated dir)
    if not os.path.isfile(full):
        raise FileNotFoundError(f"Hall Load Image By Path: file not found: {p} (resolved to {full})")
    return full


def load_image_file(full):
    import numpy as np
    import torch
    from PIL import Image, ImageOps, ImageSequence
    try:
        import node_helpers
        pil = node_helpers.pillow
    except Exception:  # outside ComfyUI
        pil = lambda fn, arg: fn(arg)
    img = pil(Image.open, full)
    images, masks, size = [], [], None
    for frame in ImageSequence.Iterator(img):
        frame = pil(ImageOps.exif_transpose, frame)
        rgb = frame.convert("RGB")
        if size is None:
            size = rgb.size
        if rgb.size != size:
            continue
        images.append(torch.from_numpy(np.array(rgb).astype(np.float32) / 255.0)[None,])
        if "A" in frame.getbands():
            m = 1.0 - torch.from_numpy(np.array(frame.getchannel("A")).astype(np.float32) / 255.0)
        else:
            m = torch.zeros((64, 64), dtype=torch.float32)
        masks.append(m.unsqueeze(0))
    if not images:
        raise ValueError(f"Hall Load Image By Path: no frames decoded from {full}")
    return torch.cat(images, dim=0), torch.cat(masks, dim=0)


class HallLoadImageByPath:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"path": ("STRING", {"default": "", "multiline": False,
                                                 "tooltip": "Filename under ComfyUI input/, or an absolute path."})}}

    RETURN_TYPES = ("IMAGE", "MASK", "STRING")
    RETURN_NAMES = ("image", "mask", "resolved_path")
    FUNCTION = "load"
    CATEGORY = CATEGORY

    def load(self, path):
        full = resolve_image_path(path)
        image, mask = load_image_file(full)
        return (image, mask, full)

    @classmethod
    def IS_CHANGED(cls, path):
        try:
            full = resolve_image_path(path)
            h = hashlib.sha256()
            with open(full, "rb") as f:
                h.update(f.read())
            return h.hexdigest()
        except Exception:
            return str(path)


NODE_CLASS_MAPPINGS = {"HallNPCLoadImageByPath": HallLoadImageByPath}
NODE_DISPLAY_NAME_MAPPINGS = {"HallNPCLoadImageByPath": "Hall Load Image By Path"}
