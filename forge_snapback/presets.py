# Snapback for Forge Neo
# Per-model presets: the change threshold (0 to 255, mean over R, G and B), the blur and the feather (pixels at the
# size the model saw the picture), and whether the edit's colour is matched to the original's around the change.
#
# "ideogram4" is Ideogram's own, which its pipeline runs by default and which the Ideogram 4 extension measured.
# Every other preset starts from the same values until it is calibrated on the GPU (phase 0 of the plan); until then
# it is off by default (Settings -> Extensions -> Snapback -> Models).
#
# align: "auto" when Snapback estimates and undoes a global misalignment of the edit (align.py), "none" when
# the model draws on the original's pixel grid (no estimate; untouched pixels stay bit-exact). MiniMax-H3-Image was
# measured zoomed by 0.5-0.8 %; Ideogram 4 hands its picture over at the output size, pixel for pixel.
#
# Preset names: the ones model extensions answer with (snapback_info), and the ones Snapback's own rule gives
# Forge Neo's built-in edit engines (models.py).

from dataclasses import dataclass

from . import algorithm


@dataclass(frozen=True)
class Preset:
    name: str
    label: str
    threshold: float = algorithm.THRESHOLD
    blur: float = algorithm.BLUR
    feather: float = algorithm.FEATHER
    shade_match: bool = True
    align: str = "auto"
    calibrated: bool = False     # on by default when True


PRESETS = {p.name: p for p in (
    Preset("ideogram4", "Ideogram 4", align="none", calibrated=True),
    Preset("fibo2", "FIBO 2"),
    Preset("h3image", "MiniMax-H3-Image"),
    Preset("ph3", "P-H3-Image"),
    Preset("kontext", "Flux Kontext"),
    Preset("klein", "Flux.2 Klein"),
    Preset("anima", "Anima"),
    Preset("qwen_edit", "Qwen-Image-Edit"),
    Preset("qwen21", "Qwen-Image 2.1"),
    Preset("krea2", "Krea 2"),
    Preset("moss", "MOSS-Image"),
)}


def get(name: str) -> Preset:
    """The preset of that name; one with Ideogram's values, uncalibrated, for a name Snapback does not know."""
    preset = PRESETS.get(name)
    return preset if preset is not None else Preset(name, name)


def known(name: str) -> bool:
    return name in PRESETS


def labels() -> list[str]:
    return [p.label for p in PRESETS.values()]


def default_labels() -> list[str]:
    return [p.label for p in PRESETS.values() if p.calibrated]


def by_label(label: str):
    return next((p for p in PRESETS.values() if p.label == label), None)
