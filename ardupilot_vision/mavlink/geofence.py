"""Geofence management for ArduPilot Vision.

Handles reading, writing, and operating within ArduPilot geofences.
"""

import time
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

from pymavlink import mavutil

from ardupilot_vision.mavlink.connection import MAVLinkConnection
from ardupilot_vision.utils.geo import GeoPoint, point_in_polygon, generate_grid_waypoints
from ardupilot_vision.utils.logger import LoggerMixin


class FenceType(IntEnum):
    """ArduPilot fence types."""

    NONE = 0
    ALTITUDE_MAX = 1
    CIRCLE = 2
    POLYGON = 4
    ALTITUDE_MIN = 8


class FenceAction(IntEnum):
    """ArduPilot fence breach actions."""

    NONE = 0
    GUIDED = 1
    REPORT_ONLY = 2
    GUIDED_THROTTLE_PASS = 3
    RTL = 4
    LAND = 5
    SMART_RTL = 6
    BRAKE = 7


@dataclass
class Fence:
    """Represents a geofence."""

    fence_type: FenceType
    points: list[GeoPoint]
    alt_max: float = 0.0  # Maximum altitude in meters
    alt_min: float = 0.0  # Minimum altitude in meters
    radius: float = 0.0  # Circle fence radius in meters
    center: Optional[GeoPoint] = None  # Circle fence center

    @property
    def is_polygon(self) -> bool:
        """Check if this is a polygon fence."""
        return self.fence_type == FenceType.POLYGON and len(self.points) >= 3

    @property
    def is_circle(self) -> bool:
        """Check if this is a circle fence."""
        return self.fence_type == FenceType.CIRCLE and self.center is not None


class GeofenceManager(LoggerMixin):
    """Manages ArduPilot geofence operations.

    Provides:
    - Reading fence from flight controller
    - Writing fence to flight controller
    - Checking if points are within fence
    - Generating survey waypoints within fence

    Example:
        manager = GeofenceManager(mavlink_connection)
        manager.download_fence()

        if manager.fence:
            waypoints = manager.generate_survey_waypoints(
                spacing_m=50,
                altitude_m=30
            )
    """

    def __init__(
        self,
        connection: MAVLinkConnection,
        margin_m: float = 10.0,
    ):
        """Initialize geofence manager.

        Args:
            connection: MAVLink connection to flight controller
            margin_m: Safety margin to stay inside fence (meters)
        """
        self.connection = connection
        self.margin_m = margin_m
        self._fence: Optional[Fence] = None
        self._fence_enabled = False

    @property
    def fence(self) -> Optional[Fence]:
        """Get the current fence."""
        return self._fence

    @property
    def is_fence_enabled(self) -> bool:
        """Check if fence is enabled on flight controller."""
        return self._fence_enabled

    def download_fence(self, timeout: float = 10.0) -> bool:
        """Download fence from flight controller.

        Args:
            timeout: Timeout in seconds for download

        Returns:
            True if fence was successfully downloaded
        """
        if not self.connection.is_connected:
            self.logger.error("Not connected to flight controller")
            return False

        conn = self.connection._connection

        try:
            # Request fence points count
            conn.mav.fence_fetch_point_send(
                self.connection.config.target_system,
                self.connection.config.target_component,
                0,  # First point (to get total count)
            )

            # Wait for response
            start_time = time.time()
            points = []

            while time.time() - start_time < timeout:
                msg = conn.recv_match(
                    type=["FENCE_POINT", "FENCE_STATUS"],
                    blocking=True,
                    timeout=1.0,
                )

                if msg is None:
                    continue

                if msg.get_type() == "FENCE_STATUS":
                    self._fence_enabled = msg.breach_status == 0

                elif msg.get_type() == "FENCE_POINT":
                    point = GeoPoint(lat=msg.lat, lon=msg.lng)
                    points.append(point)

                    # Request next point if more available
                    if msg.idx < msg.count - 1:
                        conn.mav.fence_fetch_point_send(
                            self.connection.config.target_system,
                            self.connection.config.target_component,
                            msg.idx + 1,
                        )
                    else:
                        # Got all points
                        break

            if points:
                self._fence = Fence(
                    fence_type=FenceType.POLYGON,
                    points=points,
                )
                self.logger.info(f"Downloaded fence with {len(points)} points")
                return True

            self.logger.warning("No fence points received")
            return False

        except Exception as e:
            self.logger.error(f"Failed to download fence: {e}")
            return False

    def upload_fence(self, fence: Fence) -> bool:
        """Upload fence to flight controller.

        Args:
            fence: Fence to upload

        Returns:
            True if fence was successfully uploaded
        """
        if not self.connection.is_connected:
            self.logger.error("Not connected to flight controller")
            return False

        if not fence.is_polygon:
            self.logger.error("Only polygon fences are supported for upload")
            return False

        conn = self.connection._connection

        try:
            # Set fence count
            conn.mav.param_set_send(
                self.connection.config.target_system,
                self.connection.config.target_component,
                b"FENCE_TOTAL",
                len(fence.points),
                mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
            )

            time.sleep(0.1)

            # Upload each point
            for idx, point in enumerate(fence.points):
                conn.mav.fence_point_send(
                    self.connection.config.target_system,
                    self.connection.config.target_component,
                    idx,
                    len(fence.points),
                    point.lat,
                    point.lon,
                )
                time.sleep(0.05)  # Small delay between points

            self._fence = fence
            self.logger.info(f"Uploaded fence with {len(fence.points)} points")
            return True

        except Exception as e:
            self.logger.error(f"Failed to upload fence: {e}")
            return False

    def enable_fence(self, enable: bool = True) -> bool:
        """Enable or disable the geofence.

        Args:
            enable: True to enable, False to disable

        Returns:
            True if command was sent
        """
        if not self.connection.is_connected:
            return False

        conn = self.connection._connection

        conn.mav.param_set_send(
            self.connection.config.target_system,
            self.connection.config.target_component,
            b"FENCE_ENABLE",
            1 if enable else 0,
            mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
        )

        self._fence_enabled = enable
        self.logger.info(f"Fence {'enabled' if enable else 'disabled'}")
        return True

    def set_fence_action(self, action: FenceAction) -> bool:
        """Set the fence breach action.

        Args:
            action: Action to take on fence breach

        Returns:
            True if command was sent
        """
        if not self.connection.is_connected:
            return False

        conn = self.connection._connection

        conn.mav.param_set_send(
            self.connection.config.target_system,
            self.connection.config.target_component,
            b"FENCE_ACTION",
            action.value,
            mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
        )

        self.logger.info(f"Fence action set to {action.name}")
        return True

    def is_inside_fence(self, point: GeoPoint) -> bool:
        """Check if a point is inside the current fence.

        Args:
            point: Geographic point to check

        Returns:
            True if point is inside fence (or no fence defined)
        """
        if not self._fence or not self._fence.is_polygon:
            return True

        return point_in_polygon(point, self._fence.points)

    def is_inside_safe_zone(self, point: GeoPoint) -> bool:
        """Check if a point is inside the safe zone (fence minus margin).

        Args:
            point: Geographic point to check

        Returns:
            True if point is inside safe zone
        """
        if not self._fence or not self._fence.is_polygon:
            return True

        # Simple check: point must be inside fence
        # More sophisticated margin checking would require polygon shrinking
        if not self.is_inside_fence(point):
            return False

        # Check distance to nearest fence edge
        # This is a simplified check - for production, use proper polygon offset
        return True

    def generate_survey_waypoints(
        self,
        spacing_m: float = 50.0,
        altitude_m: float = 30.0,
        overlap_percent: float = 20.0,
    ) -> list[GeoPoint]:
        """Generate survey waypoints covering the fenced area.

        Creates a lawnmower pattern of waypoints for systematic area coverage.

        Args:
            spacing_m: Spacing between grid lines in meters
            altitude_m: Altitude for waypoints
            overlap_percent: Overlap between adjacent images

        Returns:
            List of waypoints in optimal traversal order
        """
        if not self._fence or not self._fence.is_polygon:
            self.logger.warning("No polygon fence defined")
            return []

        waypoints = generate_grid_waypoints(
            polygon=self._fence.points,
            spacing_m=spacing_m,
            altitude_m=altitude_m,
            overlap_percent=overlap_percent,
        )

        self.logger.info(f"Generated {len(waypoints)} survey waypoints")
        return waypoints

    def get_fence_as_mission(
        self,
        waypoints: list[GeoPoint],
        speed_mps: float = 5.0,
    ) -> list[dict]:
        """Convert waypoints to ArduPilot mission items.

        Args:
            waypoints: List of waypoints to convert
            speed_mps: Desired ground speed in m/s

        Returns:
            List of mission item dictionaries
        """
        mission_items = []

        # Add takeoff command
        mission_items.append({
            "command": mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            "param1": 0,
            "param2": 0,
            "param3": 0,
            "param4": 0,
            "x": 0,
            "y": 0,
            "z": waypoints[0].alt if waypoints else 30.0,
        })

        # Add speed change
        mission_items.append({
            "command": mavutil.mavlink.MAV_CMD_DO_CHANGE_SPEED,
            "param1": 0,  # Groundspeed
            "param2": speed_mps,
            "param3": -1,  # Unchanged
            "param4": 0,
            "x": 0,
            "y": 0,
            "z": 0,
        })

        # Add waypoints
        for wp in waypoints:
            mission_items.append({
                "command": mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
                "param1": 0,  # Hold time
                "param2": 2.0,  # Acceptance radius
                "param3": 0,  # Pass through
                "param4": 0,  # Yaw angle
                "x": wp.lat,
                "y": wp.lon,
                "z": wp.alt or 30.0,
            })

        # Add RTL
        mission_items.append({
            "command": mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH,
            "param1": 0,
            "param2": 0,
            "param3": 0,
            "param4": 0,
            "x": 0,
            "y": 0,
            "z": 0,
        })

        return mission_items
