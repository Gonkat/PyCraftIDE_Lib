"""PyCraftIDE_Lib — core library for PyCraftIDE.

Публичный API реэкспортируется из ``craftcode_api``, чтобы пользователи
пакета могли писать:

    from pycraftide_lib import MinecraftAPI
    mc = MinecraftAPI()

вместо старого (пред-pip) ``from craftcode_api import MinecraftAPI``.
"""

from .craftcode_api import (
    MinecraftAPI,
    # dataclasses
    Vec3,
    PlayerInfo,
    PlayerHealth,
    WorldInfo,
    BlockEntry,
    GuideMeta,
    ChatEvent,
    # exceptions
    MinecraftAPIError,
    APIConnectionError,
    CommandError,
    GuideError,
)

__version__ = "0.1.0"

__all__ = [
    "MinecraftAPI",
    "Vec3",
    "PlayerInfo",
    "PlayerHealth",
    "WorldInfo",
    "BlockEntry",
    "GuideMeta",
    "ChatEvent",
    "MinecraftAPIError",
    "APIConnectionError",
    "CommandError",
    "GuideError",
]


def main():
    """Entry point for the ``pycraftide`` console script (see pyproject.toml)."""
    print("pycraftide-lib — Python-клиент PyCraft. Импортируй MinecraftAPI:\n"
          "    from pycraftide_lib import MinecraftAPI")