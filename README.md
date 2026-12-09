# Snapback for Forge Neo

[![Forge Neo](https://img.shields.io/badge/Forge-Neo-blue)](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)
![Version](https://img.shields.io/badge/Version-0.1.0-brightgreen)
![Status](https://img.shields.io/badge/Status-tested_on_6_edit_models-brightgreen)
[![License](https://img.shields.io/badge/License-AGPL--3.0-green)](LICENSE)
[![Algorithm: Ideogram (Apache-2.0)](https://img.shields.io/badge/Algorithm-Ideogram_%28Apache--2.0%29-orange)](https://github.com/ideogram-oss/ideogram4.6)

> **Snapback is Ideogram's idea and Ideogram's code.** Ideogram built it for Ideogram 4.6, where it runs after every edit by default, and released it under Apache-2.0 with the model's inference code ([ideogram-oss/ideogram4.6](https://github.com/ideogram-oss/ideogram4.6), `src/ideogram4/snapback.py`). This extension ports that algorithm unchanged and brings it to Forge Neo, for Ideogram 4.6 dev and for the other edit models there. The per-model thresholds, the alignment step, finding the change at the size the model saw the picture at and the tone-shift option are additions made here, not Ideogram's. This project is not affiliated with or endorsed by Ideogram.

An extension for [Stable Diffusion WebUI Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo) that puts back what an edit did not change. An edit model draws the whole picture anew for every edit, so even the parts you asked it to keep come back slightly different: softer, re-drawn, shifted by a few pixels, a few levels brighter. After each img2img edit, Snapback finds the area the edit really changed, keeps the edit there, and copies every other pixel from the picture you edited, unchanged.

The algorithm that does this is Ideogram's, as Ideogram 4.6's own pipeline runs it. What this extension adds around it: settings measured for each model, an alignment check for models that do not draw on the original's pixel grid, the size the model actually saw the picture at taken into account, and an option to leave a model's overall tone shift out of the comparison.

![Three edits, each shown as the original, the edit as generated, the edit's difference from the original, the picture after Snapback and its difference from the original. Flux.2 Klein made the mug red and changed the whole table a little; FIBO 2 added a cat and re-drew the bookshelf and the rug; Ideogram 4.6 dev changed a year on a poster and re-drew the sailing boat. After Snapback, only the mug, the cat and the year differ from the original.](images/overview.jpg)

## Contents

- [What's New](#whats-new)
- [Why](#why)
- [Installation](#installation)
- [Models](#models)
- [Settings](#settings)
- [How it works](#how-it-works)
- [Limits](#limits)
- [Infotext and console](#infotext-and-console)
- [For extension authors](#for-extension-authors)
- [Credits](#credits)
- [License](#license)

## What's New

**0.1.0**: the initial release, for Ideogram 4.6 dev. Measured settings for Ideogram 4.6 dev, FIBO 2, Flux.2 Klein and Qwen-Image-Edit, on by default; MiniMax-H3-Image and P-H3-Image off by default. Released together with [forge-neo-ideogram](https://github.com/aoleg/forge-neo-ideogram) 0.2.0, which runs Ideogram 4.6 dev in Forge Neo, and [webui-prompt-expansion](https://github.com/aoleg/webui-prompt-expansion) 1.0.0, which brings Ideogram 4.6's magic-prompt LoRA.

## Why

Tell an edit model to change one thing and keep everything else, and it still returns a new picture. On about 30 edits per model (add an object, remove one, change a colour, change a few letters, or "keep the picture exactly as it is"), this is how far the area the edit was told to keep came back from the original (lined up first where the model had moved it):

| Model | Untouched area, PSNR | Share more than 8 levels off |
| --- | --- | --- |
| Ideogram 4.6 dev | 34.9 dB | 4 % |
| Flux.2 Klein 9B, picture handed over at 1 MP (Forge's default) | 29.7 dB | 30 % |
| FIBO 2 Edit Turbo | 28.2 dB | 25 % |
| MiniMax-H3-Image, 4 MP | 25.0 dB | 28 % |
| Qwen-Image-Edit 2511 | 23.5 dB | 71 % |

One edit like this is hard to see. A chain of edits is not: each one starts from the last one's re-drawn picture, so texture softens, lettering wanders and colours drift a little further every time. With Snapback, the pixels an edit did not touch are bit-for-bit the original's, so a chain of edits only ever re-generates the areas the edits changed.

![100 % crops of areas Flux.2 Klein was told to keep, while it added a balloon, a cat or made a mug red. The edit re-drew the poster's grainy lettering smooth and shifted it, re-arranged the books on the shelf and moved the croissant's flakes. After Snapback, each crop is the original's.](images/detail.jpg)

## Installation

1. In Forge Neo, open **Extensions → Install from URL**.
2. Paste `https://github.com/aoleg/sd-forge-neo-Snapback`, click **Install** and restart the WebUI.
3. That is all: nothing is installed into Forge's Python environment (Snapback uses the OpenCV, NumPy and Pillow that Forge Neo already has), and it runs by itself after every img2img edit of a model it knows.

It needs an up-to-date Forge Neo (the `neo` branch). If something it relies on is missing, it stays off, says what in one console line at startup (`[Snapback] not enabled, Forge Neo is unchanged; missing: ...`), and a model extension with a snapback of its own ([forge-neo-ideogram](https://github.com/aoleg/forge-neo-ideogram)) uses that instead.

**Recommended:** pin **[Snapback] Enable** to **Quicksettings** (Settings → User Interface → Quicksettings List, add `snapback_enabled`), so that you can turn it off for a restyle with one click.

## Models

Snapback knows that a generation is an edit in two ways. A model extension can tell it, through a small interface ([For extension authors](#for-extension-authors)); the Ideogram, FIBO 2 and H3 extensions below do. For Forge Neo's own edit engines it follows Forge's own rule: the model's loader flag and its **Enable Reference** setting, the img2img picture as Forge prepared it, and the size Forge's **Maximum Side Length for Reference Images** handed it to the model at.

| Model | How Snapback knows | On by default | Threshold | Notes |
| --- | --- | --- | --- | --- |
| Ideogram 4.6 dev | [forge-neo-ideogram](https://github.com/aoleg/forge-neo-ideogram), with **[Ideogram 4] Enable Reference** | yes | 15 | Ideogram 4.6's own values; draws on the original's grid, so no alignment check; listed as **Ideogram 4** in **[Snapback] Models** |
| FIBO 2 Edit | [fibo2-forge-neo](https://github.com/aoleg/fibo2-forge-neo) 0.3.3 or later | yes | 20 | one picture, no ImageStitch, both sides multiples of 16 |
| Flux.2 Klein | Forge Neo, **[Klein] Enable Reference** | yes | 20 | set **Maximum Side Length for Reference Images** to 0, see below |
| Qwen-Image-Edit | Forge Neo | yes | 25 | brightens the whole picture by 6 to 18 levels: see [the tone shift](#remove-overall-tone-shift) |
| MiniMax-H3-Image | [pruna-P-H3-Image-forge-neo](https://github.com/aoleg/pruna-P-H3-Image-forge-neo) 0.21 or later | no | 25 | not on the original's grid: always aligned first. At 16 MP it re-draws about half the picture |
| P-H3-Image | the same extension | no | 25 | its usual 8 MP not measured |
| Flux Kontext, Anima, Qwen-Image 2.1, Krea 2, MOSS-Image | Forge Neo (Kontext always, the others with their **Enable Reference**) | no | 15 | not measured: Ideogram 4.6's values |

"On by default" means measured: the threshold is the lowest at which a typical edit of that model leaves under 0.1 % of the area it was told to keep marked as changed. Tick the others in **[Snapback] Models** to try them.

**Flux.2 Klein: set Maximum Side Length for Reference Images to 0** (Settings → Stable Diffusion). Forge hands Klein the picture to edit at about 1 MP by default, and Klein then draws a full-size picture from it shifted by 2 to 10 pixels and zoomed by up to 1 %. Snapback lines the two up again, but Klein also re-draws more of the picture that way. With the picture at full size, Klein stayed on the original's grid in 19 of 32 edits instead of none, and the share of the kept area that changed by more than 8 levels fell from 30 % to 21 %, at about the same time per edit.

## Settings

Under **Settings → Extensions → Snapback**. There are no controls in the generation tab; API callers use `override_settings`, for example `{"snapback_enabled": false}`.

- **[Snapback] Enable**: on by default. Turn it off for an edit that restyles the whole picture, and for an edit of something thin (see [Limits](#limits)).
- **[Snapback] Models**: the models it runs for; the measured ones are ticked.
- **[Snapback] Also for other models**: off by default. For a model extension that answers Snapback with a preset this version does not know yet; it then gets Ideogram 4.6's values.
- **[Snapback] Change threshold**, **Blur**, **Feather**: 0 uses each model's own value. The threshold (0 to 255) is how different a pixel must be, after the blur, to count as changed: lower it when a subtle change you asked for is missing from the result, raise it when too much of the picture is kept from the edit. The blur (pixels at the size the model saw the picture) is what keeps re-drawn texture from counting; the feather is the width of the blend around a changed area.
- **[Snapback] Alignment**: **Warp back** (default) moves an edit that came back shifted or slightly zoomed onto the original before comparing; **Skip when misaligned** leaves such an edit as generated; **Off** compares without checking.
- **[Snapback] Remove overall tone shift**: see below.

### Remove overall tone shift

Some models make the whole picture a few levels brighter or darker on an edit. Measured on "keep everything" edits, Qwen-Image-Edit brightened every picture by 6 to 18 levels, and FIBO 2, Klein and P-H3-Image shifted a few pictures by up to 13. Where that shift and the re-drawn texture together cross the threshold, the area counts as changed and keeps the edit's tone, in patches.

**Auto** (the default) leaves a shift of up to 20 levels out of the comparison: the untouched pixels then come back at the original's tone, and the changed area is matched to it as well. A larger shift is taken as intended and kept. **On** removes a shift of any size; **Off** never does, for an edit meant to change the brightness, contrast or colour of the whole picture. A whole-picture change smaller than the threshold is put back either way: for such an edit, turn Snapback off.

![Qwen-Image-Edit added a balloon to a poster and made the whole picture 10 to 22 levels brighter. With the tone shift left in, much of the sky and the lighthouse keeps the edit; with Auto, mostly the balloon and some re-drawn details do. The result has the original's colours with the balloon added.](images/tone_shift.jpg)

## How it works

1. **Is it an edit?** For every finished img2img picture, Snapback asks the loaded model's extension, or applies Forge's rule for its own engines ([Models](#models)). txt2img, inpainting with a mask, latent-upscale resizing and models that are not ticked are left alone.
2. **Line up.** For models that do not promise to draw on the original's grid, SIFT features of both pictures are matched and an affine transform is fitted, ignoring the edited area. Under half a pixel: nothing to do. Up to 16 pixels, or 1 % of the long edge if that is more, with the zoom within 3 %: the edit is warped back onto the original. More, rotated or sheared: the edit is not of this picture's frame, and it is left as generated. Too little matching detail: compared as it is.
3. **Find the change at the size the model saw.** Both pictures are brought down to the size the model was handed the picture at (MiniMax-H3-Image gets it with its short edge at 1024 to 2048 pixels whatever the output size; Forge hands Klein about 1 MP), at most 4 MP, because detail finer than that was drawn anew, not changed. There, the overall tone shift is taken out ([above](#remove-overall-tone-shift)), and the difference is blurred and compared with the threshold.
4. **Blend.** Around the changed area the edit fades out over the feather; the edit's colour is matched to the original's in a ring around the change, so the seam does not show; every pixel the blend does not reach is copied from the original. If Forge's img2img colour correction then changes every pixel, Snapback copies the untouched ones again afterwards.

![Edits that came back off the original's grid. Klein moved a lake picture by 6 pixels; MiniMax-H3-Image zoomed a living room by 0.4 %. As generated, the difference from the original outlines every edge; warped back, mostly the areas the model re-drew remain. Not aligned, much of both pictures would keep the edit; aligned, far less does.](images/alignment.jpg)

## Limits

- **Thin changes.** The blur that keeps re-drawn texture from counting also hides a change a few pixels wide: remove a necklace chain, a wire or a line of small text, and the thin part comes back from the original while the larger parts go. The console says so when it sees it. For such an edit, turn Snapback off or lower the blur.
- **Restyles.** An edit of the whole picture keeps the edit nearly everywhere anyway; a subtle restyle can be partly undone. Turn Snapback off; the console says so when an edit changed more than half the picture.
- **Snapback keeps only what the model kept.** Told to keep everything, MiniMax-H3-Image turned a portrait into a full-length figure in a room, and Qwen-Image-Edit took a painting off the wall and re-coloured a whole poster. Snapback leaves such changes in place: it cannot tell them from the edit you asked for.
- **Re-drawn areas stay re-drawn.** Foliage, bookshelves and hair are often re-drawn rather than drifted, and count as changed. Nothing of the edit is lost there; less of the original comes back.
- **Lowering the threshold well below a model's value** can mark more, not less, with the tone shift on Auto, when the model also changed the contrast: Qwen-Image-Edit brightened the mid and light tones of one picture and darkened its shadows, and removing the average shift left the shadows off by more than 15 levels.
- **Inpainting** pastes the original back by its own mask, and is left alone. **txt2img** with ImageStitch pictures only has no original of the output's frame.
- **Order.** Snapback runs before Extras scripts enabled in the main UI, so an upscaler gets the restored picture. A script that resizes the picture between the two passes keeps Snapback from re-copying after colour correction.

## Infotext and console

Each restored picture says what was done, for example:

```
Snapback: klein, threshold 20, blur 8, feather 60, changed 7%, tone shift -3/-4/-6 removed
Snapback align: warped back 3.2 px (scale 0.9994 x 0.9965, dx -1.8, dy 1.2)
```

`judged at 1536x1024` appears when the change was found at a smaller size than the output; `tone shift ... kept` when Auto took the shift as intended; `Snapback: h3image, skipped, ...` when the edit did not line up with the original. Pasting the infotext changes nothing: it is information only.

The console says when an answer from a model extension cannot be used (once per model and reason), when an edit was warped back, when an edit was left as generated because it did not line up, when an edit changed more than half the picture, and when thin changes were put back from the original.

## For extension authors

A model extension tells Snapback which generations are edits, and what to restore them from, through one method on the loaded model; Snapback never imports a model extension.

```python
# on the object Forge loads as shared.sd_model
def snapback_info(self, p, image):
    # None: not an edit, leave the picture alone
    return {
        "version": 1,
        "reference": picture,       # PIL image of the picture that was edited, exactly image.size
        "seen_size": (w, h),        # the size the model saw it at (image.size if handed over at full size)
        "preset": "ideogram4",      # Snapback's preset for this model
        "params": {"threshold": 20},  # optional: threshold, blur, feather over the preset
        "align": "none",            # optional: "auto" (check and warp back) or "none" (drawn on the grid)
    }
```

Snapback checks the answer: a wrong size, a missing key or a value out of range leaves the picture as generated, with one console line. A new optional key keeps version 1; a new required key or a changed meaning makes it version 2. Snapback reads every version up to its `API_VERSION`.

A model extension with a snapback of its own steps aside while Snapback runs: at generation time, `sys.modules.get("forge_snapback")` is there with `API_VERSION` at least the version it answers with. Snapback takes its package out of `sys.modules` when it cannot run, and an extension disabled in Forge's Extensions tab is never imported, so the model extension's own snapback comes back by itself. Snapback's own off switch does not bring it back: the user chose Snapback's settings. [forge-neo-ideogram](https://github.com/aoleg/forge-neo-ideogram) (`forge_ideogram4/native/snapback.py`) is the reference.

## Credits

- **[Ideogram](https://github.com/ideogram-oss/ideogram4.6)** for Snapback itself, the idea and the code: `diff_snapback` (`src/ideogram4/snapback.py`) in the inference code of Ideogram 4.6, where it runs after every edit by default, released under Apache-2.0. This extension ports it unchanged; the per-model thresholds, the alignment step, finding the change at the size the model saw and the tone-shift option are additions made here. Not affiliated with or endorsed by Ideogram.
- **[Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)** by Haoming02
- **[eduardoabreu81](https://github.com/eduardoabreu81)** for the [FIBO 2 extension](https://github.com/eduardoabreu81/fibo2-forge-neo) and the [MiniMax H3 extension](https://github.com/eduardoabreu81/minimax-h3-forge-neo) the H3 one is forked from
- **[OpenCV](https://opencv.org/)** for SIFT, the robust affine fit and the image operations

## License

[AGPL-3.0](LICENSE). The snapback algorithm is Ideogram's, ported from the Apache-2.0 inference code of Ideogram 4.6; see [NOTICE](NOTICE) and [LICENSE-APACHE](LICENSE-APACHE).

Snapback uses no model's weights: it compares the edit with the picture you edited and copies pixels, so each model's own licence governs the pictures you make with it, and Snapback changes nothing about that.
