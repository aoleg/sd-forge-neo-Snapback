# Snapback for Forge Neo
# The algorithm: after an edit, the pixels the edit did not change are put back from the picture that was edited.
# It is Ideogram's diff_snapback, from the inference code of Ideogram 4.6 (https://github.com/ideogram-oss/ideogram4.6,
# src/ideogram4/snapback.py, Apache-2.0, see NOTICE), ported unchanged: the difference of the two pictures, blurred
# so that re-rendered texture averages out, marks what changed; around it the edit is blended in over a feather; and
# the edit's overall colour is matched to the original's in a ring around the change, so that the seam does not
# show.
# The tone-shift option (TONE_LIMIT, tone_offset) is Snapback's own addition, not Ideogram's.
#
# The steps are split so that scale.py can find the change at one size and composite at another. snapback() runs
# them all at one size and is the reference's arithmetic exactly.

import cv2
import numpy as np
from PIL import Image

# Ideogram's values
THRESHOLD = 15.0
BLUR = 8.0
FEATHER = 60.0
# the ring must have more pixels than this for the shade match to run
RING_MIN = 50
# Snapback's own addition: some edit models brighten or darken the whole picture slightly on an edit (measured on
# "keep everything" edits: Qwen-Image-Edit by 6-18 levels, mean over R, G and B; FIBO 2, Flux.2 Klein and P-H3-Image
# some pictures by up to 13). In "auto" a shift up to this size is taken for such drift and left out of the
# comparison; a larger one for an intended change of the whole picture's tone.
TONE_LIMIT = 20.0


def as_rgb(picture) -> np.ndarray:
    """A PIL image or an array as float32 RGB, 0 to 255."""
    if isinstance(picture, Image.Image):
        return np.asarray(picture.convert("RGB"), np.float32)
    return np.asarray(picture, np.float32)


def lab(rgb: np.ndarray) -> np.ndarray:
    """RGB (0 to 255, truncated to whole levels first, as the reference) to OpenCV's float Lab."""
    return cv2.cvtColor(rgb.astype(np.uint8).astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)


def tone_offset(out: np.ndarray, ref: np.ndarray, where: np.ndarray = None) -> np.ndarray:
    """The edit's overall shift from the original, per channel (R, G, B): the median of the difference over the
    picture (or over `where`), which a local edit covering less than half of it does not move."""
    difference = out - ref
    difference = difference[where] if where is not None else difference.reshape(-1, 3)
    if not len(difference):
        return np.zeros(3, np.float32)
    return np.median(difference, 0).astype(np.float32)


def change_core(out: np.ndarray, ref: np.ndarray, threshold: float, blur: float) -> np.ndarray:
    """1 where the blurred mean-RGB difference reaches the threshold, else 0 (uint8)."""
    difference = np.abs(out - ref).mean(-1)
    if blur > 0:
        difference = cv2.GaussianBlur(difference, (0, 0), blur)
    return (difference >= threshold).astype(np.uint8)


def feather_alpha(core: np.ndarray, feather: float) -> np.ndarray:
    """1 inside the changed area, down to 0 at `feather` pixels outside it (smoothstep), never inwards."""
    if feather <= 0:
        return core.astype(np.float32)
    distance = cv2.distanceTransform(1 - core, cv2.DIST_L2, 5)
    alpha = np.clip(1.0 - distance / feather, 0.0, 1.0)
    return alpha * alpha * (3.0 - 2.0 * alpha)


def shade_offsets(out: np.ndarray, ref: np.ndarray, core: np.ndarray, feather: float):
    """The Lab offsets that bring the edit's colour to the original's over the ring around the change (the core
    dilated by an ellipse of 2 * feather + 1, minus the core), or None when the ring is too small or nothing
    changed."""
    if not core.any():
        return None
    size = 2 * max(int(round(feather)), 1) + 1
    ring = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))).astype(bool)
    ring &= ~core.astype(bool)
    if ring.sum() <= RING_MIN:
        return None
    out_lab, ref_lab = lab(out), lab(ref)
    return np.array([float(ref_lab[..., c][ring].mean() - out_lab[..., c][ring].mean()) for c in range(3)],
                    np.float32)


def shaded(out: np.ndarray, offsets) -> np.ndarray:
    """The edit with the Lab offsets added, back in whole RGB levels (float32)."""
    if offsets is None:
        return out
    out_lab = lab(out)
    for c in range(3):
        out_lab[..., c] += float(offsets[c])
    rgb = cv2.cvtColor(out_lab, cv2.COLOR_LAB2RGB)
    return (rgb.clip(0.0, 1.0) * 255.0).round().astype(np.uint8).astype(np.float32)


def composite(ref: np.ndarray, out: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """ref * (1 - alpha) + out * alpha, truncated to uint8 as the reference."""
    a = alpha[..., None]
    return (ref * (1.0 - a) + out * a).clip(0, 255).astype(np.uint8)


def snapback(output, reference, threshold: float = THRESHOLD, feather: float = FEATHER, blur: float = BLUR,
             shade_match: bool = True) -> tuple[Image.Image, float]:
    """The edit `output` with the pixels it did not change restored from `reference` (same size), all at one size,
    and the share of the picture the edit changed (0 to 1)."""
    out, ref = as_rgb(output), as_rgb(reference)
    core = change_core(out, ref, threshold, blur)
    alpha = feather_alpha(core, feather)
    if shade_match:
        out = shaded(out, shade_offsets(out, ref, core, feather))
    return Image.fromarray(composite(ref, out, alpha)), float(core.mean())
