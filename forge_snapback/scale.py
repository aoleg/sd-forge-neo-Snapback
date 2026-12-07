# Snapback for Forge Neo
# Snapback at the size the model saw the picture. An edit model is often handed the picture to edit smaller than
# the result it draws (Forge's "Maximum Side Length for Reference Images", MiniMax-H3-Image's 1024-2048 short edge):
# detail finer than it saw is drawn anew, not copied, so it differs everywhere without being a change. The change is
# therefore found with both pictures brought down to that size ("seen size", with an area filter, as the model's
# own input was made), where the preset's pixel values apply; the blend is then scaled up and laid over the full
# picture. That is the same as widening the blur and the feather by output / seen, at a fraction of the cost.
#
# Pixels the blend does not reach are copied from the original unchanged, at any size.
#
# An overall tone shift of the edit (the whole picture a few levels brighter or darker) can be left out of the
# comparison (Params.tone): the untouched pixels then come back at the original's tone, and the shade match brings
# the changed area to it as well.

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from . import algorithm

# the largest analysis size, in pixels: past it both pictures are brought further down, and the preset's pixel
# values with them
CAP_PIXELS = 4 * 1024 * 1024
MIN_SIDE = 16

# the thin-change hint: a fine difference where little of the edit was taken, in elongated pieces
THIN_BLUR = 1.5
THIN_THRESHOLD = 40.0
THIN_ELONGATION = 8.0
THIN_LENGTH = 0.02      # of the long edge
THIN_AREA = 0.0005      # of the picture
THIN_ALPHA = 0.5        # where the blend took less than half of the edit

# the overall tone shift: left out of the comparison up to algorithm.TONE_LIMIT, always, or never
TONE_AUTO, TONE_ON, TONE_OFF = "Auto", "On", "Off"


@dataclass
class Params:
    threshold: float = algorithm.THRESHOLD
    blur: float = algorithm.BLUR
    feather: float = algorithm.FEATHER
    shade_match: bool = True
    tone: str = TONE_OFF


@dataclass
class Result:
    image: Image.Image
    changed: float            # share of the analysed picture marked changed, 0 to 1
    keep: np.ndarray          # bool, output size: the pixels copied from the original unchanged
    analysis_size: tuple      # (width, height) the change was found at
    factor: float             # what the preset's pixel values were multiplied by there
    thin: bool                # thin changes were put back
    tone: tuple = None        # the edit's overall shift (R, G, B) when measured, else None
    tone_removed: bool = False  # and whether it was left out of the comparison


def analysis_size(output_size, seen_size, cap: int = CAP_PIXELS) -> tuple[tuple[int, int], float]:
    """((width, height) to find the change at, factor for the preset's pixel values). The output's proportions,
    at the area of the seen size when that is smaller than the output, at most `cap` pixels; the factor is below 1
    only when the cap applied (the preset's values are pixels at the seen size)."""
    width, height = output_size
    area = float(width * height)
    seen_area = float(seen_size[0] * seen_size[1]) if seen_size else area
    base = min(area, seen_area)
    factor = 1.0
    if base > cap:
        factor = (cap / base) ** 0.5
        base = float(cap)
    if base >= area:
        return (width, height), factor
    s = (base / area) ** 0.5
    size = (max(MIN_SIDE, int(round(width * s))), max(MIN_SIDE, int(round(height * s))))
    return size, factor


def thin_changes(out: np.ndarray, ref: np.ndarray, alpha: np.ndarray) -> bool:
    """Whether the fine difference where the blend took less than half of the edit has elongated pieces: lines a
    few pixels wide that the coarse blur hid, put back from the original (or left as a faint trace)."""
    fine = cv2.GaussianBlur(np.abs(out - ref).mean(-1), (0, 0), THIN_BLUR) >= THIN_THRESHOLD
    fine &= alpha < THIN_ALPHA
    if not fine.any():
        return False
    count, _, stats, _ = cv2.connectedComponentsWithStats(fine.astype(np.uint8), connectivity=8)
    long_edge = max(fine.shape)
    total = 0
    for i in range(1, count):
        w, h, n = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA]
        length = float(max(w, h))
        width = n / length
        if length >= THIN_LENGTH * long_edge and length >= THIN_ELONGATION * width:
            total += n
    return total > THIN_AREA * fine.size


def restore(output: Image.Image, reference: Image.Image, seen_size=None, params: Params = None,
            cap: int = CAP_PIXELS, cover: np.ndarray = None) -> Result:
    """The edit `output` with the pixels it did not change restored from `reference` (same size), the change found
    at the seen size (section 4 of the plan). cover: bool at output size, the pixels the edit covers after it was
    warped back onto the original (align.warp_back); elsewhere the original is kept."""
    params = params or Params()
    if reference.size != output.size:
        raise ValueError(f"reference {reference.size} and output {output.size} differ in size")
    ref_u8 = np.asarray(reference.convert("RGB"))
    out, ref = algorithm.as_rgb(output), ref_u8.astype(np.float32)
    size, factor = analysis_size(output.size, seen_size, cap)
    blur, feather = params.blur * factor, params.feather * factor

    if size == output.size:
        out_a, ref_a = out, ref
    else:
        out_a = cv2.resize(out, size, interpolation=cv2.INTER_AREA)
        ref_a = cv2.resize(ref, size, interpolation=cv2.INTER_AREA)
    tone, removed, compared = None, False, out_a
    if params.tone in (TONE_AUTO, TONE_ON):
        where = None
        if cover is not None:
            where = cover if size == output.size else cv2.resize(cover.astype(np.uint8), size,
                                                                  interpolation=cv2.INTER_NEAREST).astype(bool)
        offset = algorithm.tone_offset(out_a, ref_a, where)
        tone = tuple(float(v) for v in offset)
        removed = bool(offset.any()) and (params.tone == TONE_ON
                                          or float(np.abs(offset).mean()) <= algorithm.TONE_LIMIT)
        if removed:
            compared = out_a - offset
    core = algorithm.change_core(compared, ref_a, params.threshold, blur)
    alpha_a = algorithm.feather_alpha(core, feather)
    offsets = algorithm.shade_offsets(out_a, ref_a, core, feather) if params.shade_match else None
    thin = thin_changes(compared, ref_a, alpha_a)

    if size == output.size:
        alpha = alpha_a
    else:
        alpha = np.clip(cv2.resize(alpha_a, output.size, interpolation=cv2.INTER_LINEAR), 0.0, 1.0)
    if cover is not None:
        alpha = np.where(cover, alpha, 0.0).astype(np.float32)
    keep = alpha <= 0
    result = ref_u8.copy()
    if not keep.all():
        ys, xs = np.nonzero(~keep)
        box = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
        # OpenCV's Lab conversion rounds the last pixels of a row its own way, so a box cut out of the rows gives a
        # level off here and there: at the output size the whole picture is shaded, as the reference does (at most
        # CAP_PIXELS); above it, whole rows
        if size == output.size:
            region = algorithm.shaded(out, offsets)[box]
        else:
            region = algorithm.shaded(out[box[0]], offsets)[:, box[1]]
        result[box] = algorithm.composite(ref[box], region, alpha[box])
    return Result(Image.fromarray(result), float(core.mean()), keep, size, factor, thin, tone, removed)
