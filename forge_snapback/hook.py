# Snapback for Forge Neo
# The Forge hook. postprocess_image runs for every finished picture before Forge's img2img colour correction and
# before Extras scripts enabled in the main UI (an upscaler then gets the restored picture). Colour correction, when
# it is on, changes every pixel afterwards; postprocess_image_after_composite then copies the untouched pixels from
# the original again, if nothing changed the picture's size in between.
#
# Before restoring, the alignment guard (align.py) checks, for presets and answers in "auto" mode, that the edit lies
# on the original's pixel grid; a moderate global displacement is undone by warping the edit back, a larger one leaves
# the picture as generated.

from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import align, models, presets, scale, settings

INFOTEXT = "Snapback"
ALIGN_INFOTEXT = "Snapback align"
PREFIX = "[Snapback]"
# say so when an edit changed more than this share of the picture
WHOLE_PICTURE = 0.5

_told: set = set()


@dataclass
class Restored:
    size: tuple
    keep: np.ndarray
    reference: Image.Image


def tell_once(key, message: str) -> None:
    if key in _told:
        return
    _told.add(key)
    print(f"{PREFIX} {message}")


def is_img2img(p) -> bool:
    try:
        from modules.processing import StableDiffusionProcessingImg2Img

        return isinstance(p, StableDiffusionProcessingImg2Img)
    except Exception:  # outside Forge Neo (CPU tests)
        return hasattr(p, "init_images")


def _forge():
    """(sd_model, dynamic_args, opts) of the running Forge Neo."""
    from backend.args import dynamic_args
    from modules import shared

    return shared.sd_model, dynamic_args, shared.opts


def postprocess_image(p, pp, forge=None) -> None:
    params_of = getattr(p, "extra_generation_params", None)
    if isinstance(params_of, dict):
        # one infotext per picture: nothing left over from the previous one of the batch
        params_of.pop(INFOTEXT, None)
        params_of.pop(ALIGN_INFOTEXT, None)
    if not settings.enabled() or not is_img2img(p):
        return
    if getattr(p, "image_mask", None) is not None:
        return  # inpainting pastes the original back by its own mask
    if getattr(p, "resize_mode", 0) == 3:
        return  # latent upscale: no picture of the output's frame
    done = p.__dict__.setdefault("snapback_done", set())
    if pp.index in done:
        return

    sd_model, dynamic_args, opts = forge if forge is not None else _forge()
    try:
        detection = models.detect(p, pp.image, sd_model, dynamic_args, opts)
    except models.Unusable as problem:
        name = type(sd_model).__name__
        tell_once(("unusable", name, str(problem)),
                  f"{name}: the model's snapback_info answer cannot be used ({problem}); the picture is left as "
                  "generated")
        return
    if detection is None or not settings.model_enabled(detection.preset):
        return

    preset = presets.get(detection.preset)
    params = settings.resolve(detection.preset, detection.params)
    edit, cover, aligned = pp.image, None, None
    mode = settings.alignment()
    if mode != settings.OFF and (detection.align or preset.align) == align.AUTO:
        reference_rgb = np.asarray(detection.reference.convert("RGB"))
        edit_rgb = np.asarray(pp.image.convert("RGB"))
        decision = align.decide(reference_rgb, edit_rgb, warp=mode == settings.WARP)
        if decision.action == "skip":
            done.add(pp.index)
            if isinstance(params_of, dict):
                params_of[INFOTEXT] = f"{detection.preset}, skipped, {decision.reason}"
            print(f"{PREFIX} {preset.label}: the edit does not line up with the original ({decision.reason}); the "
                  f"picture is left as generated ({settings.PAGE})")
            return
        if decision.action == "warp":
            moved, cover = align.warp_back(edit_rgb, reference_rgb, decision.estimate.matrix)
            edit = Image.fromarray(moved)
            aligned = f"warped back {decision.estimate.describe()}"
            print(f"{PREFIX} {preset.label}: the edit was {decision.estimate.describe()} off the original; warped back "
                  "onto it before restoring")
        elif decision.action == "unknown":
            aligned = f"unknown, {decision.reason}"
    result = scale.restore(edit, detection.reference, detection.seen_size, params, cover=cover)
    done.add(pp.index)
    pp.image = result.image
    p.__dict__.setdefault("snapback_restored", {})[pp.index] = Restored(result.image.size, result.keep,
                                                                        detection.reference)

    text = (f"{detection.preset}, threshold {params.threshold:g}, blur {params.blur:g}, feather {params.feather:g}, "
            f"changed {result.changed:.0%}")
    if result.analysis_size != result.image.size:
        text += f", judged at {result.analysis_size[0]}x{result.analysis_size[1]}"
    # in whole levels: judged at a smaller size, the median falls between them
    levels = [round(v) for v in result.tone] if result.tone is not None else []
    if any(levels):
        shift = "/".join(f"{v:+d}" for v in levels)
        text += f", tone shift {shift} {'removed' if result.tone_removed else 'kept'}"
    if isinstance(params_of, dict):
        params_of[INFOTEXT] = text
        if aligned:
            params_of[ALIGN_INFOTEXT] = aligned

    if result.changed > WHOLE_PICTURE:
        print(f"{PREFIX} {preset.label}: the edit changed {result.changed:.0%} of the picture, so little of the "
              f"original is put back; for a restyle of the whole picture turn Snapback off ({settings.PAGE})")
    if result.thin:
        print(f"{PREFIX} {preset.label}: thin changes (lines a few pixels wide) were put back from the original; "
              f"for such an edit turn Snapback off, or lower the blur ({settings.PAGE})")


def postprocess_image_after_composite(p, pp) -> None:
    restored = getattr(p, "snapback_restored", {}).pop(pp.index, None)
    if restored is None:
        return
    corrections = getattr(p, "color_corrections", None)
    index = int(getattr(p, "batch_index", 0) or 0)
    if corrections is None or index >= len(corrections):
        return  # nothing changed the pixels since
    if pp.image.size != restored.size:
        return  # something resized the picture: the original no longer lines up
    picture = np.array(pp.image.convert("RGB"))
    picture[restored.keep] = np.asarray(restored.reference)[restored.keep]
    pp.image = Image.fromarray(picture)
