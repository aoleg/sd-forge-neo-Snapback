# Snapback for Forge Neo
# Per-model presets: the change threshold (0 to 255, mean over R, G and B), the blur and the feather (pixels at the
# size the model saw the picture), and whether the edit's colour is matched to the original's around the change.
#
# "ideogram4" is Ideogram's own, which Ideogram 4.6's pipeline runs after every edit by default and which the
# Ideogram 4 extension measured with Ideogram 4.6 dev.
# The thresholds of "klein", "fibo2", "qwen_edit", "h3image" and "ph3" come from GPU measurements (7 source
# pictures, 4-5 edits each, the edit aligned first): the lowest threshold at blur 8 at which the median edit marks
# less than 0.1 % of its untouched area as changed (Ideogram 4.6 dev and Klein given the picture at full size reach
# that at 15; Klein at Forge's 1 MP reference size and FIBO 2 at 20). Qwen-Image-Edit, which also brightens the whole
# picture by 8-10 levels, and MiniMax-H3-Image and P-H3-Image, which redraw much of it, reach it only at 30, where
# Qwen-Image-Edit's edits lose about half their marked area; at 25 the median edit marks 0.4-0.9 %. Measured
# without the tone-shift removal (algorithm.TONE_LIMIT); with it, at these thresholds, Qwen-Image-Edit marks 0.4 %
# instead of 0.9 % and FIBO 2's worse pictures a third less, the others about the same. A calibrated preset is on
# by default. MiniMax-H3-Image and P-H3-Image stay off: at 16 MP from a 1.5 MP picture MiniMax-H3-Image redrew about
# half of the untouched area, and P-H3-Image's usual 8 MP was not measured. The presets not measured (no model or
# edit LoRA at hand) keep Ideogram's values and stay off (Settings -> Extensions -> Snapback -> Models).
#
# align: "auto" when Snapback estimates and undoes a global misalignment of the edit (align.py), "none" when
# the model draws on the original's pixel grid (no estimate; untouched pixels stay bit-exact). Measured: Ideogram 4.6
# dev on the grid (30 of 32 edits within half a pixel); Flux.2 Klein moved by 2-10 px and up to 1 % zoom at Forge's
# 1 MP reference size, mostly on the grid with the picture at full size; FIBO 2 and the H3 models moved in a
# third to half of their edits; MiniMax-H3-Image moved a 1280x1728 picture by about 26 px at 16 MP.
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
    Preset("fibo2", "FIBO 2", threshold=20.0, calibrated=True),
    Preset("h3image", "MiniMax-H3-Image", threshold=25.0),
    Preset("ph3", "P-H3-Image", threshold=25.0),
    Preset("kontext", "Flux Kontext"),
    Preset("klein", "Flux.2 Klein", threshold=20.0, calibrated=True),
    Preset("anima", "Anima"),
    Preset("qwen_edit", "Qwen-Image-Edit", threshold=25.0, calibrated=True),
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
