"""Seeded outfit prompts from caller-supplied wildcard pools."""
import json
import random
import re


_TOKEN = re.compile(r"__([A-Za-z0-9][A-Za-z0-9_/-]*?)__")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_/-]*")


class OutfitWildcardTemplate:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "positive_template": ("STRING", {"default": "", "multiline": True}),
                "wildcards_json": ("STRING", {"default": "{}", "multiline": True}),
            },
            "optional": {
                "negative_template": ("STRING", {"default": "", "multiline": True}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("positive", "negative", "outfit_json")
    FUNCTION = "generate"
    CATEGORY = "Eternal Bloom/Hall NPC"

    def generate(self, seed, positive_template, wildcards_json, negative_template=""):
        try:
            pools = json.loads(wildcards_json)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid wildcard JSON: {error.msg} on line {error.lineno}") from error
        if not isinstance(pools, dict):
            raise ValueError("Wildcard JSON must be an object mapping names to lists of strings")
        for name, options in pools.items():
            if not _NAME.fullmatch(name) or "__" in name:
                raise ValueError(f"Invalid wildcard name: {name!r}")
            if not isinstance(options, list) or not options or not all(isinstance(s, str) for s in options):
                raise ValueError(f"Wildcard {name!r} needs a non-empty list of strings")

        rng = random.Random(seed)
        selected = {}

        def expand(template, stack=()):
            def replace(match):
                name = match[1]
                if name in selected:
                    return selected[name]
                if name in stack:
                    raise ValueError("Circular wildcard: " + " -> ".join((*stack, name)))
                if name not in pools:
                    raise ValueError(f"No pool supplied for wildcard {name!r}")
                if len(stack) >= 32:
                    raise ValueError("Wildcards are nested more than 32 levels deep")
                value = expand(rng.choice(pools[name]), (*stack, name))
                selected[name] = value
                return value

            return _TOKEN.sub(replace, template)

        positive = expand(positive_template)
        negative = expand(negative_template)
        outfit = {"seed": seed, "wildcards": selected, "positive": positive, "negative": negative}
        return positive, negative, json.dumps(outfit, ensure_ascii=False)


NODE_CLASS_MAPPINGS = {"OutfitWildcardTemplate": OutfitWildcardTemplate}
NODE_DISPLAY_NAME_MAPPINGS = {"OutfitWildcardTemplate": "Outfit Wildcard Template (Eternal Bloom)"}
