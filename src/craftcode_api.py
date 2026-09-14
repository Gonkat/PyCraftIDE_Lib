"""Compatibility shim for older imports.

This project exposes the public API via pycraftide_lib, but some legacy code and
examples still import the old module name ``craftcode_api`` directly.
"""

from pycraftide_lib.craftcode_api import *  # noqa: F401,F403
