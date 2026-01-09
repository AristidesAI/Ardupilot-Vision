"""ArduPilot Vision - Machine vision integration for ArduPilot drones/planes."""

__version__ = "0.1.0"
__author__ = "ArduPilot Vision Team"

from ardupilot_vision.config.settings import Settings
from ardupilot_vision.mavlink.connection import MAVLinkConnection
from ardupilot_vision.vision.detector import ObjectDetector
from ardupilot_vision.mission.controller import MissionController

__all__ = [
    "Settings",
    "MAVLinkConnection",
    "ObjectDetector",
    "MissionController",
]
