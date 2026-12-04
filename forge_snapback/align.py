# Snapback for Forge Neo
# The alignment guard. Some edit models do not draw the edit on the original's pixel grid: MiniMax-H3-Image zooms
# the whole picture by 0.5-0.8 % (more across than down), Qwen-Image-Edit is known to shift and zoom. Compositing
# such an edit over the original gives double edges, and the shift alone marks much of the picture as changed.
#
# So the two pictures are matched first: SIFT features on a grey copy at most 1024 pixels on its long edge, Lowe's
# ratio test, then an affine transform fitted robustly (outliers, such as the edited area itself, are dropped): USAC
# "accurate" (RANSAC with local optimisation), plain RANSAC where OpenCV lacks it. An affine rather than a
# similarity, because the zoom differs between x and y. On eight generated 1536 px pictures, shifted and zoomed by up
# to 5 px with 0 to 40 % repainted, the corners land within 0.32 px of the true motion (plain RANSAC: 1.39 px; ECC
# refinement made every fit worse; phase correlation and ECC on the whole picture are pulled off by the edit).
#
# Then: a displacement below what the estimate can resolve is left alone; a moderate one is undone by warping the
# edit back onto the original's grid (the untouched pixels stay exact copies of the original, a chain of edits keeps
# the original's frame, only the changed area is resampled); anything larger, rotated or sheared is not an edit of
# this picture's frame, and is left as generated.

import math
from dataclasses import dataclass

import cv2
import numpy as np

LONG_EDGE = 1024
FEATURES = 4000
# SIFT's contrast threshold: at OpenCV's 0.04 smooth generated pictures (skin, sky, studio backgrounds) give
# 1 to 30 keypoints and no estimate; 0.01 found every test picture and crop
CONTRAST = 0.01
RATIO = 0.8
REPROJECTION = 1.0          # inlier threshold, pixels of the grey copy
FIT = getattr(cv2, "USAC_ACCURATE", cv2.RANSAC)
MIN_MATCHES = 20
MIN_INLIERS = 40
MIN_INLIER_RATIO = 0.5

# the decision, in output pixels unless said otherwise
ALIGNED_PX = 0.5            # below this (or below a quarter pixel of the grey copy) nothing is done
ALIGNED_COPY_PX = 0.25
MAX_SHIFT_PX = 16.0         # warp back up to the larger of this and MAX_SHIFT_SHARE of the long edge
MAX_SHIFT_SHARE = 0.01
MAX_SCALE = 0.03            # per axis
MAX_SKEW = 0.005
MAX_ROTATION_DEG = 0.5

# alignment modes: of a preset or a model's answer, and the user's option
AUTO, NONE = "auto", "none"
MODES = {"auto": AUTO, "affine": AUTO, "none": NONE}


@dataclass
class Estimate:
    matrix: np.ndarray          # 2x3, original pixel -> edit pixel, at full size
    inliers: int
    matches: int
    copy_scale: float           # grey copy size / full size
    displacement: float         # largest move of the four corners, full-size pixels
    scale_x: float
    scale_y: float
    skew: float
    rotation: float             # degrees

    def describe(self) -> str:
        return (f"{self.displacement:.1f} px (scale {self.scale_x:.4f} x {self.scale_y:.4f}, "
                f"dx {self.matrix[0, 2]:.1f}, dy {self.matrix[1, 2]:.1f})")


@dataclass
class Decision:
    action: str                 # "aligned", "warp", "skip" or "unknown"
    estimate: Estimate = None
    reason: str = ""


def grey_copy(rgb: np.ndarray, long_edge: int = LONG_EDGE) -> tuple[np.ndarray, float]:
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    f = long_edge / max(grey.shape)
    if f >= 1.0:
        return grey, 1.0
    size = (max(1, int(round(grey.shape[1] * f))), max(1, int(round(grey.shape[0] * f))))
    return cv2.resize(grey, size, interpolation=cv2.INTER_AREA), size[0] / grey.shape[1]


def _detector():
    if hasattr(cv2, "SIFT_create"):
        return cv2.SIFT_create(FEATURES, contrastThreshold=CONTRAST), cv2.NORM_L2
    return cv2.ORB_create(FEATURES), cv2.NORM_HAMMING


def corner_displacement(matrix: np.ndarray, width: int, height: int) -> float:
    corners = np.array([[0, 0], [width - 1, 0], [0, height - 1], [width - 1, height - 1]], np.float64)
    moved = corners @ matrix[:, :2].T + matrix[:, 2]
    return float(np.linalg.norm(moved - corners, axis=1).max())


def _copy_to_full(m: np.ndarray, f: float) -> np.ndarray:
    # copy pixel centres are (x + 0.5) * f - 0.5
    matrix = np.array(m, np.float64)
    matrix[:, 2] = matrix[:, 2] / f + (matrix[:, :2] - np.eye(2)) @ np.array([0.5 - 0.5 / f, 0.5 - 0.5 / f])
    return matrix


def estimate(reference: np.ndarray, edit: np.ndarray):
    """The affine that takes the original's pixels to the edit's, or None when the pictures do not give enough
    reliable matches (a flat picture, or one changed everywhere). Both RGB uint8 arrays of the same size."""
    a, f = grey_copy(reference)
    b, _ = grey_copy(edit)
    detector, norm = _detector()
    ka, da = detector.detectAndCompute(a, None)
    kb, db = detector.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < MIN_MATCHES or len(kb) < MIN_MATCHES:
        return None
    pairs = cv2.BFMatcher(norm).knnMatch(da, db, k=2)
    good = [m for m, n in (p for p in pairs if len(p) == 2) if m.distance < RATIO * n.distance]
    if len(good) < MIN_MATCHES:
        return None
    pa = np.float32([ka[m.queryIdx].pt for m in good])
    pb = np.float32([kb[m.trainIdx].pt for m in good])
    m, inliers = cv2.estimateAffine2D(pa, pb, method=FIT, ransacReprojThreshold=REPROJECTION,
                                      maxIters=4000, confidence=0.999, refineIters=10)
    if m is None:
        return None
    count = int(inliers.sum())
    if count < MIN_INLIERS or count < MIN_INLIER_RATIO * len(good):
        return None
    matrix = _copy_to_full(m, f)
    (a11, a12), (a21, a22) = matrix[:, :2]
    scale_x, scale_y = math.hypot(a11, a21), math.hypot(a12, a22)
    skew = (a11 * a12 + a21 * a22) / (scale_x * scale_y)
    height, width = reference.shape[:2]
    return Estimate(matrix, count, len(good), f, corner_displacement(matrix, width, height), scale_x, scale_y, skew,
                    math.degrees(math.atan2(a21, a11)))


def decide(reference: np.ndarray, edit: np.ndarray, warp: bool = True) -> Decision:
    """What to do with an edit: "aligned" (nothing), "warp" (undo a moderate displacement), "skip" (leave the edit
    as generated) or "unknown" (no reliable estimate: composite as is). warp=False turns "warp" into "skip"."""
    est = estimate(reference, edit)
    if est is None:
        return Decision("unknown", None, "not enough matching detail")
    height, width = reference.shape[:2]
    if est.displacement < max(ALIGNED_PX, ALIGNED_COPY_PX / est.copy_scale):
        return Decision("aligned", est)
    if abs(est.rotation) > MAX_ROTATION_DEG or abs(est.skew) > MAX_SKEW:
        return Decision("skip", est, f"rotated {est.rotation:.2f} deg, skewed {est.skew:.4f}")
    if max(abs(est.scale_x - 1), abs(est.scale_y - 1)) > MAX_SCALE:
        return Decision("skip", est, f"zoomed by {est.describe()}")
    limit = max(MAX_SHIFT_PX, MAX_SHIFT_SHARE * max(width, height))
    if est.displacement > limit:
        return Decision("skip", est, f"moved by {est.describe()}, more than {limit:.0f} px")
    if not warp:
        return Decision("skip", est, f"misaligned by {est.describe()}")
    return Decision("warp", est)


def warp_back(edit: np.ndarray, reference: np.ndarray, matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(the edit on the original's pixel grid, the pixels it covers). Where the moved edit does not reach (a band at
    the border when the edit was zoomed in), the original's pixels are put in, and those pixels are not covered."""
    height, width = reference.shape[:2]
    flags = cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP
    moved = cv2.warpAffine(edit, matrix, (width, height), flags=flags, borderMode=cv2.BORDER_REPLICATE)
    inside = cv2.warpAffine(np.ones((edit.shape[0], edit.shape[1]), np.uint8), matrix, (width, height),
                            flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT,
                            borderValue=0)
    # Lanczos reaches 3 pixels: keep away from the edge of what the edit covers
    cover = cv2.erode(inside, np.ones((7, 7), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=1).astype(bool)
    moved[~cover] = reference[~cover]
    return moved, cover
