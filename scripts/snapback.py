# Snapback for Forge Neo
# Entry point: Forge Neo imports every scripts/*.py at startup, before the UI and before any generation. Importing
# the package here is what model extensions look for (forge_snapback in sys.modules); when Snapback cannot run, the
# package is taken out again so that their own snapback takes over. Any failure leaves Forge Neo unchanged and says
# so in the console.
#
# The one script class finishes edits in img2img (forge_snapback/hook.py). It has no controls; its options are
# under Settings -> Extensions -> Snapback.

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ENABLED = False


def _withdraw():
    for name in [n for n in sys.modules if n == "forge_snapback" or n.startswith("forge_snapback.")]:
        del sys.modules[name]


try:
    import forge_snapback
    from forge_snapback import compat

    _problems = compat.check()
    if _problems:
        compat.report(_problems)
        _withdraw()
    else:
        ENABLED = True
except Exception:
    print("[Snapback] failed to enable, Forge Neo is unchanged:")
    traceback.print_exc()
    _withdraw()

if ENABLED:
    from modules import script_callbacks, scripts

    from forge_snapback import hook, settings

    script_callbacks.on_ui_settings(settings.register)
    print(f"[Snapback] {forge_snapback.__version__} enabled (Ideogram's snapback, Apache-2.0)")

    class Snapback(scripts.Script):
        def title(self):
            return "Snapback"

        def show(self, is_img2img):
            return scripts.AlwaysVisible if is_img2img else False

        def postprocess_image(self, p, pp, *args):
            try:
                hook.postprocess_image(p, pp)
            except Exception:
                # the picture as generated is still a result
                print("[Snapback] failed, the picture is left as generated:")
                traceback.print_exc()

        def postprocess_image_after_composite(self, p, pp, *args):
            try:
                hook.postprocess_image_after_composite(p, pp)
            except Exception:
                print("[Snapback] failed after colour correction, the picture is left as it was:")
                traceback.print_exc()
