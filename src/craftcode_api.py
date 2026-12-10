"""Backward-compatible alias for the legacy local import style.

This module keeps older user code such as:
    from craftcode_api import MinecraftAPI
working after the library is installed via pip.
"""

from pycraftide_lib.craftcode_api import *  # noqa: F401,F403
