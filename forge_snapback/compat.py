# Snapback for Forge Neo
# What Snapback needs of Forge Neo, checked once at startup. A missing piece leaves Forge Neo unchanged, says so in
# one console line, and takes the package out of sys.modules so that a model extension's own snapback runs.

PREFIX = "[Snapback]"


def check() -> list[str]:
    """What is missing, as short descriptions; empty when Snapback can run."""
    problems = []
    try:
        import cv2

        for name in ("GaussianBlur", "distanceTransform", "dilate", "cvtColor", "resize",
                     "connectedComponentsWithStats", "estimateAffine2D", "warpAffine", "erode", "BFMatcher"):
            if not hasattr(cv2, name):
                problems.append(f"OpenCV without cv2.{name}")
        if not hasattr(cv2, "SIFT_create") and not hasattr(cv2, "ORB_create"):
            problems.append("OpenCV without a feature detector (cv2.SIFT_create or cv2.ORB_create)")
    except ImportError:
        problems.append("OpenCV (cv2) is not installed")
    try:
        from modules import scripts

        for name in ("postprocess_image", "postprocess_image_after_composite"):
            if not hasattr(scripts.Script, name):
                problems.append(f"modules.scripts.Script has no {name}")
        if not hasattr(scripts, "PostprocessImageArgs"):
            problems.append("modules.scripts has no PostprocessImageArgs")
    except ImportError:
        problems.append("modules.scripts")
    try:
        from modules import images

        for name in ("flatten", "resize_image"):
            if not hasattr(images, name):
                problems.append(f"modules.images has no {name}")
    except ImportError:
        problems.append("modules.images")
    try:
        from modules.processing import StableDiffusionProcessingImg2Img  # noqa: F401
    except ImportError:
        problems.append("modules.processing.StableDiffusionProcessingImg2Img")
    try:
        from backend.args import dynamic_args  # noqa: F401
    except ImportError:
        problems.append("backend.args.dynamic_args (Forge Neo's backend)")
    return problems


def report(problems: list[str]) -> None:
    print(f"{PREFIX} not enabled, Forge Neo is unchanged; missing: " + "; ".join(problems))
