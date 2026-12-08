# Snapback for Forge Neo
# The package model extensions look for: while Snapback's hook is active, "forge_snapback" is in sys.modules with
# API_VERSION, the highest version of the snapback_info answer it reads (models.py). A model extension checks it at
# generation time and, when it is there with API_VERSION >= the version it answers with, leaves the picture to
# Snapback. scripts/snapback.py removes the package from sys.modules again when Snapback cannot run, so that a model
# extension's own snapback takes over. Nothing heavy is imported here.
#
# __version__ is the extension's release; API_VERSION is the interface's and changes only with it.

API_VERSION = 1
__version__ = "0.1.0"
