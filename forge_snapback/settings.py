# Snapback for Forge Neo
# The options, on a "Snapback" page of their own under Settings -> Extensions. No controls in the generation tab:
# pin "[Snapback] Enable" to Quicksettings to switch it per generation; API callers use override_settings.

from . import algorithm, presets, scale

ENABLED = "snapback_enabled"
MODELS = "snapback_models"
UNKNOWN = "snapback_unknown_models"
THRESHOLD = "snapback_threshold"
BLUR = "snapback_blur"
FEATHER = "snapback_feather"
ALIGNMENT = "snapback_alignment"
TONE = "snapback_tone"
# the alignment option's choices
WARP, SKIP, OFF = "Warp back", "Skip when misaligned", "Off"
# a page under Settings -> Extensions: a section with no category lands there
SECTION = ("snapback", "Snapback")
# where the user finds them, for console messages
PAGE = "Settings -> Extensions -> Snapback"
# the first line of that page: whose algorithm this is
CREDIT = "snapback_credit"
SOURCE = "https://github.com/ideogram-oss/ideogram4.6"

# the sliders: 0 means the model's preset
RANGES = {THRESHOLD: (0, 64, 1), BLUR: (0, 32, 0.5), FEATHER: (0, 200, 5)}


def _get(option: str, default):
    try:
        from modules.shared import opts

        return getattr(opts, option, default)
    except Exception:  # outside Forge Neo (CPU tests), or before the options exist
        return default


def enabled() -> bool:
    return bool(_get(ENABLED, True))


def model_enabled(preset_name: str) -> bool:
    """Whether Snapback runs for this preset: ticked in the model list, or, for a preset Snapback does not know,
    "also for other models" on."""
    if not presets.known(preset_name):
        return bool(_get(UNKNOWN, False))
    chosen = _get(MODELS, None)
    if chosen is None:
        chosen = presets.default_labels()
    return presets.get(preset_name).label in set(chosen or ())


def alignment() -> str:
    value = str(_get(ALIGNMENT, WARP))
    return value if value in (WARP, SKIP, OFF) else WARP


def tone() -> str:
    value = str(_get(TONE, scale.TONE_AUTO))
    return value if value in (scale.TONE_AUTO, scale.TONE_ON, scale.TONE_OFF) else scale.TONE_AUTO


def _override(option: str) -> float:
    low, high, _ = RANGES[option]
    try:
        value = float(_get(option, 0) or 0)
    except (TypeError, ValueError):
        return 0.0
    return min(max(value, low), high)


def resolve(preset_name: str, answer_params: dict = None) -> scale.Params:
    """The parameters for this picture: the user's non-zero sliders, then the model's answer's params, then the
    preset."""
    preset = presets.get(preset_name)
    values = {"threshold": preset.threshold, "blur": preset.blur, "feather": preset.feather}
    values.update(answer_params or {})
    for option, key in ((THRESHOLD, "threshold"), (BLUR, "blur"), (FEATHER, "feather")):
        user = _override(option)
        if user > 0:
            values[key] = user
    return scale.Params(values["threshold"], values["blur"], values["feather"], preset.shade_match, tone())


def register() -> None:
    import gradio as gr
    from modules import shared
    from modules.options import OptionHTML, OptionInfo

    from . import __version__

    def add(option, info):
        if option not in shared.opts.data_labels:
            shared.opts.add_option(option, info)

    # text only, never saved; OptionHTML takes no section, so it is set afterwards
    credit = OptionHTML(f"Snapback {__version__} is Ideogram's snapback, from the inference code of Ideogram 4.6 "
                        f"(<a href=\"{SOURCE}\" target=\"_blank\">ideogram-oss/ideogram4.6</a>, Apache-2.0), "
                        f"ported to the other edit models in Forge Neo. Not affiliated with or endorsed by Ideogram.")
    credit.section = SECTION
    add(CREDIT, credit)
    add(ENABLED, OptionInfo(True, "[Snapback] Enable", section=SECTION)
        .info("after an edit in img2img, put back the pixels the edit did not change from the picture that was "
              "edited ; turn off for a restyle of the whole picture")
        .info("pin to <b>Quicksettings</b> is recommended if changed often"))
    add(MODELS, OptionInfo(presets.default_labels(), "[Snapback] Models", gr.CheckboxGroup,
                           {"choices": presets.labels()}, section=SECTION)
        .info("the edit models it runs for ; models not yet calibrated are off by default"))
    add(UNKNOWN, OptionInfo(False, "[Snapback] Also for other models", section=SECTION)
        .info("models whose extension answers Snapback with a preset this version does not know, with Ideogram's "
              "values"))
    low, high, step = RANGES[THRESHOLD]
    add(THRESHOLD, OptionInfo(0, "[Snapback] Change threshold", gr.Slider,
                              {"minimum": low, "maximum": high, "step": step}, section=SECTION)
        .info("0 = the model's preset ; how different a pixel must be to count as changed, 0 to 255 ; lower keeps "
              "subtler changes of the edit, higher puts more of the original back"))
    low, high, step = RANGES[BLUR]
    add(BLUR, OptionInfo(0, "[Snapback] Blur", gr.Slider, {"minimum": low, "maximum": high, "step": step},
                         section=SECTION)
        .info("0 = the model's preset ; pixels at the size the model saw the picture ; higher ignores more "
              "redrawn texture and misses more thin changes"))
    low, high, step = RANGES[FEATHER]
    add(FEATHER, OptionInfo(0, "[Snapback] Feather", gr.Slider, {"minimum": low, "maximum": high, "step": step},
                            section=SECTION)
        .info("0 = the model's preset ; width of the blend around a changed area, in pixels at the size the model "
              "saw the picture"))
    add(ALIGNMENT, OptionInfo(WARP, "[Snapback] Alignment", gr.Radio, {"choices": [WARP, SKIP, OFF]}, section=SECTION)
        .info("for models that do not draw on the original's pixel grid (MiniMax-H3-Image zooms slightly): Warp back "
              "moves the edit onto the original before restoring ; Skip leaves such an edit as generated ; Off "
              "restores without checking"))
    add(TONE, OptionInfo(scale.TONE_AUTO, "[Snapback] Remove overall tone shift", gr.Radio,
                         {"choices": [scale.TONE_AUTO, scale.TONE_ON, scale.TONE_OFF]}, section=SECTION)
        .info(f"some models make the whole picture a few levels brighter or darker on an edit; left out of the "
              f"comparison, the shift is undone with the untouched pixels instead of marking them changed ; Auto "
              f"does so for shifts up to {algorithm.TONE_LIMIT:g} levels ; On for any size ; Off for an edit meant "
              f"to change the brightness, contrast or colour of the whole picture"))
