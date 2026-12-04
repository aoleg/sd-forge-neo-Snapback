# Snapback for Forge Neo
# Which generations are edits, and what to restore them from.
#
# 1. The loaded model's own answer (interface version 1): shared.sd_model.snapback_info(p, image), called with the
#    finished picture. None means "not an edit, leave it alone"; a dict carries "version", "reference" (the picture
#    that was edited, RGB, at exactly the size of the picture), "seen_size" (the size the model saw it at), "preset"
#    and optionally "params" (threshold / blur / feather over the preset) and "align" ("auto": Snapback estimates
#    and undoes a global misalignment, "affine" read the same; "none": the model draws on the original's grid). A
#    model that answers is never judged by rule 2. Snapback never imports a model extension. A new optional key
#    keeps version 1; a new required key or a changed meaning is version 2; Snapback reads every version up to
#    API_VERSION.
# 2. Forge Neo's built-in edit engines, which have no answer: the loader's flags (backend/loader.py) and their
#    "Enable Reference" options say whether the generation is an edit; the img2img picture as Forge prepared it is
#    the reference, and the size Forge's resize_reference (backend/misc/image_resize.py) hands the model is the seen
#    size.

import math
from dataclasses import dataclass, field

from PIL import Image

from . import API_VERSION, align

# the answer's params and their ranges
PARAM_RANGES = {"threshold": (1.0, 255.0), "blur": (0.0, 64.0), "feather": (0.0, 512.0)}


@dataclass
class Detection:
    preset: str
    reference: Image.Image
    seen_size: tuple
    params: dict = field(default_factory=dict)
    source: str = "answer"     # "answer" (the model's own) or "generic" (Snapback's rule for Forge's engines)
    align: str = None          # the answer's alignment mode; None: the preset's


class Unusable(Exception):
    """An answer Snapback cannot use; the picture is left as generated and the console says why."""


def read_answer(answer, image: Image.Image) -> Detection:
    """A Detection from a snapback_info answer (a dict), or Unusable."""
    if not isinstance(answer, dict):
        raise Unusable(f"the answer is a {type(answer).__name__}, not a dict")
    version = answer.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise Unusable(f"its version is {version!r}, not a whole number from 1")
    if version > API_VERSION:
        raise Unusable(f"it answers with interface version {version} and this Snapback reads up to {API_VERSION}; "
                       "update Snapback")
    preset = answer.get("preset")
    if not isinstance(preset, str) or not preset.strip():
        raise Unusable(f"its preset is {preset!r}, not a name")
    reference = answer.get("reference")
    if not isinstance(reference, Image.Image):
        raise Unusable(f"its reference is a {type(reference).__name__}, not a picture")
    if reference.size != image.size:
        raise Unusable(f"its reference is {reference.size[0]}x{reference.size[1]}, the picture "
                       f"{image.size[0]}x{image.size[1]}")
    if reference.mode != "RGB":
        reference = reference.convert("RGB")
    seen = answer.get("seen_size")
    try:
        seen = (int(seen[0]), int(seen[1]))
        if len(answer["seen_size"]) != 2 or min(seen) < 1:
            raise ValueError
    except (TypeError, ValueError, IndexError):
        raise Unusable(f"its seen_size is {answer.get('seen_size')!r}, not (width, height)") from None
    params = {}
    for key, value in (answer.get("params") or {}).items():
        if key not in PARAM_RANGES:
            continue  # a later optional key
        low, high = PARAM_RANGES[key]
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise Unusable(f"its params[{key!r}] is {value!r}, not a number") from None
        if not low <= value <= high:
            raise Unusable(f"its params[{key!r}] = {value:g} is outside {low:g} to {high:g}")
        params[key] = value
    mode = answer.get("align")
    if mode is not None:
        if not isinstance(mode, str) or mode.strip().lower() not in align.MODES:
            raise Unusable(f"its align is {mode!r}, not one of {', '.join(sorted(align.MODES))}")
        mode = align.MODES[mode.strip().lower()]
    return Detection(preset.strip(), reference, seen, params, "answer", mode)


def forge_seen_size(width: int, height: int, multiple: int, resolution: int, max_side: int) -> tuple[int, int]:
    """The (width, height) Forge's resize_reference gives a picture of width x height: scaled to the smaller of
    resolution / sqrt(area) and max_side / sqrt(area) among those above 0 (enlarging too), each side rounded to the
    multiple."""
    scale = min((value / math.sqrt(width * height) for value in (resolution, max_side) if value > 0), default=1.0)
    h, w = (max(multiple, round(side * scale / multiple) * multiple) for side in (height, width))
    return w, h


def _flag(obj, name) -> bool:
    return bool(getattr(obj, name, False))


# Forge Neo's built-in edit engines: preset, whether this generation is an edit, and the arguments of the
# resize_reference call that sizes the img2img picture for the model (multiple, resolution)
GENERIC = (
    ("kontext", lambda d, o, m: _flag(d, "kontext"), 16, 0),
    ("klein", lambda d, o, m: _flag(d, "klein") and _flag(o, "klein_do_reference"), 16, 0),
    ("anima", lambda d, o, m: _flag(d, "anima") and _flag(o, "anima_do_reference"), 16, 0),
    ("qwen_edit", lambda d, o, m: _flag(d, "edit"), 16, 1024),
    ("qwen21", lambda d, o, m: _flag(d, "qwen21") and _flag(o, "qwen21_do_reference"), 32, 1024),
    ("krea2", lambda d, o, m: _flag(d, "krea2") and _flag(o, "krea2_do_reference"), 16, 0),
    ("moss", lambda d, o, m: _flag(d, "moss") and _flag(m, "has_vision")
     and getattr(o, "moss_do_reference", "Disable") not in (None, "", "Disable"), 16, 0),
)


def generic_preset(dynamic_args, opts, sd_model):
    """(preset, multiple, resolution) of the built-in edit engine in edit mode, or None."""
    for preset, is_edit, multiple, resolution in GENERIC:
        try:
            if is_edit(dynamic_args, opts, sd_model):
                return preset, multiple, resolution
        except Exception:
            continue
    return None


def source_picture(p, size):
    """The img2img picture of the image being finished, as Forge handed it to the model: flattened and resized to
    `size` by the generation's resize mode. None when there is none of that size."""
    from modules import images
    from modules.shared import opts

    pictures = getattr(p, "init_images", None)
    if not pictures:
        return None
    index = int(getattr(p, "batch_index", 0) or 0)
    picture = pictures[index] if index < len(pictures) else pictures[0]
    if not isinstance(picture, Image.Image):
        return None
    picture = images.flatten(picture, opts.img2img_background_color)
    resize_mode = getattr(p, "resize_mode", 0)
    if picture.size != size and resize_mode in (0, 1, 2):
        picture = images.resize_image(resize_mode, picture, size[0], size[1])
    return picture if picture.size == size else None


def detect(p, image: Image.Image, sd_model, dynamic_args, opts):
    """A Detection for this picture, or None when it is not an edit Snapback restores. Raises Unusable for an answer
    it cannot use."""
    info = getattr(sd_model, "snapback_info", None)
    if callable(info):
        answer = info(p, image)
        return None if answer is None else read_answer(answer, image)
    found = generic_preset(dynamic_args, opts, sd_model)
    if found is None:
        return None
    preset, multiple, resolution = found
    reference = source_picture(p, image.size)
    if reference is None:
        return None
    max_side = int(getattr(opts, "reference_max_side", 1024) or 0)
    seen = forge_seen_size(image.size[0], image.size[1], multiple, resolution, max_side)
    return Detection(preset, reference, seen, {}, "generic")
