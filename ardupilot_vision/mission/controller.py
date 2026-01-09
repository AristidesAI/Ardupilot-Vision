"""Mission controller for ArduPilot Vision.

Manages the state machine for vision missions and coordinates
between the flight controller, camera, and detector.
"""

import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from queue import Queue, Empty
from typing import Callable, Optional

from ardupilot_vision.mavlink.connection import MAVLinkConnection
from ardupilot_vision.mavlink.geofence import GeofenceManager
from ardupilot_vision.vision.camera import Camera
from ardupilot_vision.vision.detector import ObjectDetector
from ardupilot_vision.vision.tracker import ObjectTracker
from ardupilot_vision.utils.geo import GeoPoint
from ardupilot_vision.utils.logger import LoggerMixin


class MissionState(Enum):
    """Mission state machine states."""

    IDLE = auto()          # Not running, waiting for mission
    INITIALIZING = auto()  # Setting up components
    PREFLIGHT = auto()     # Pre-flight checks
    TAKEOFF = auto()       # Taking off
    NAVIGATING = auto()    # Flying to waypoint
    SCANNING = auto()      # At waypoint, scanning area
    PROCESSING = auto()    # Processing vision results
    RETURNING = auto()     # Returning to home
    LANDING = auto()       # Landing
    COMPLETE = auto()      # Mission complete
    ERROR = auto()         # Error state
    PAUSED = auto()        # Mission paused


@dataclass
class MissionResult:
    """Results from a completed mission."""

    success: bool
    total_detections: int
    class_counts: dict[str, int] = field(default_factory=dict)
    waypoints_visited: int = 0
    total_waypoints: int = 0
    duration_seconds: float = 0.0
    images_captured: int = 0
    error_message: str = ""

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "total_detections": self.total_detections,
            "class_counts": self.class_counts,
            "waypoints_visited": self.waypoints_visited,
            "total_waypoints": self.total_waypoints,
            "duration_seconds": self.duration_seconds,
            "images_captured": self.images_captured,
            "error_message": self.error_message,
        }


@dataclass
class MissionConfig:
    """Mission configuration."""

    waypoints: list[GeoPoint] = field(default_factory=list)
    altitude_m: float = 30.0
    speed_mps: float = 5.0
    scan_duration_seconds: float = 5.0
    auto_arm: bool = False
    auto_takeoff: bool = False
    return_to_launch: bool = True

    @classmethod
    def from_settings(cls, settings) -> "MissionConfig":
        """Create config from Settings object."""
        mission = settings.get("mission", {})
        grid = mission.get("grid", {})

        return cls(
            altitude_m=grid.get("altitude_meters", 30.0),
            speed_mps=grid.get("speed_mps", 5.0),
        )


class MissionController(LoggerMixin):
    """Controls vision mission execution.

    Manages the complete mission lifecycle:
    1. Pre-flight initialization and checks
    2. Takeoff coordination
    3. Waypoint navigation
    4. Vision scanning at each waypoint
    5. Result aggregation
    6. Return to launch

    Example:
        controller = MissionController(
            mavlink=mavlink_conn,
            camera=camera,
            detector=detector,
        )

        # Set up mission
        controller.set_waypoints(waypoints)

        # Start mission
        controller.start()

        # Wait for completion
        while controller.is_running:
            print(f"State: {controller.state.name}")
            time.sleep(1)

        # Get results
        result = controller.get_result()
        print(f"Counted: {result.total_detections}")
    """

    def __init__(
        self,
        mavlink: Optional[MAVLinkConnection] = None,
        geofence: Optional[GeofenceManager] = None,
        camera: Optional[Camera] = None,
        detector: Optional[ObjectDetector] = None,
        tracker: Optional[ObjectTracker] = None,
        config: Optional[MissionConfig] = None,
    ):
        """Initialize mission controller.

        Args:
            mavlink: MAVLink connection to flight controller
            geofence: Geofence manager
            camera: Camera interface
            detector: Object detector
            tracker: Object tracker
            config: Mission configuration
        """
        self.mavlink = mavlink
        self.geofence = geofence
        self.camera = camera
        self.detector = detector
        self.tracker = tracker or ObjectTracker()
        self.config = config or MissionConfig()

        # State management
        self._state = MissionState.IDLE
        self._previous_state = MissionState.IDLE
        self._state_lock = threading.Lock()

        # Mission data
        self._waypoints: list[GeoPoint] = []
        self._current_waypoint_idx = 0
        self._start_time: float = 0
        self._images_captured = 0

        # Threading
        self._running = False
        self._mission_thread: Optional[threading.Thread] = None
        self._command_queue: Queue = Queue()

        # Callbacks
        self._state_callbacks: list[Callable[[MissionState], None]] = []
        self._detection_callbacks: list[Callable[[list], None]] = []

        # Result
        self._result: Optional[MissionResult] = None

    @property
    def state(self) -> MissionState:
        """Get current mission state."""
        with self._state_lock:
            return self._state

    @property
    def is_running(self) -> bool:
        """Check if mission is running."""
        return self._running and self._state not in (
            MissionState.IDLE,
            MissionState.COMPLETE,
            MissionState.ERROR,
        )

    @property
    def current_waypoint(self) -> Optional[GeoPoint]:
        """Get current target waypoint."""
        if 0 <= self._current_waypoint_idx < len(self._waypoints):
            return self._waypoints[self._current_waypoint_idx]
        return None

    @property
    def progress(self) -> float:
        """Get mission progress as percentage."""
        if not self._waypoints:
            return 0.0
        return (self._current_waypoint_idx / len(self._waypoints)) * 100

    def set_waypoints(self, waypoints: list[GeoPoint]) -> None:
        """Set mission waypoints.

        Args:
            waypoints: List of waypoints to visit
        """
        self._waypoints = waypoints.copy()
        self.logger.info(f"Set {len(waypoints)} waypoints")

    def generate_survey_waypoints(
        self,
        spacing_m: float = 50.0,
        overlap_percent: float = 20.0,
    ) -> list[GeoPoint]:
        """Generate survey waypoints from geofence.

        Args:
            spacing_m: Grid spacing in meters
            overlap_percent: Overlap between images

        Returns:
            List of waypoints
        """
        if not self.geofence or not self.geofence.fence:
            self.logger.error("No geofence available for survey")
            return []

        waypoints = self.geofence.generate_survey_waypoints(
            spacing_m=spacing_m,
            altitude_m=self.config.altitude_m,
            overlap_percent=overlap_percent,
        )

        self._waypoints = waypoints
        return waypoints

    def start(self) -> bool:
        """Start the mission.

        Returns:
            True if mission started successfully
        """
        if self._running:
            self.logger.warning("Mission already running")
            return False

        if not self._waypoints:
            self.logger.error("No waypoints set")
            return False

        self._running = True
        self._start_time = time.time()
        self._current_waypoint_idx = 0
        self._images_captured = 0
        self._result = None

        # Reset tracker
        if self.tracker:
            self.tracker.reset()

        # Start mission thread
        self._mission_thread = threading.Thread(
            target=self._mission_loop, daemon=True
        )
        self._mission_thread.start()

        self.logger.info("Mission started")
        return True

    def stop(self) -> None:
        """Stop the mission."""
        self._running = False

        if self._mission_thread:
            self._mission_thread.join(timeout=5.0)
            self._mission_thread = None

        self._set_state(MissionState.IDLE)
        self.logger.info("Mission stopped")

    def pause(self) -> None:
        """Pause the mission."""
        if self._state not in (MissionState.IDLE, MissionState.COMPLETE, MissionState.ERROR):
            self._previous_state = self._state
            self._set_state(MissionState.PAUSED)
            self.logger.info("Mission paused")

    def resume(self) -> None:
        """Resume a paused mission."""
        if self._state == MissionState.PAUSED:
            self._set_state(self._previous_state)
            self.logger.info("Mission resumed")

    def _set_state(self, new_state: MissionState) -> None:
        """Set mission state and trigger callbacks."""
        with self._state_lock:
            old_state = self._state
            self._state = new_state

        if old_state != new_state:
            self.logger.info(f"State: {old_state.name} -> {new_state.name}")
            for callback in self._state_callbacks:
                try:
                    callback(new_state)
                except Exception as e:
                    self.logger.error(f"State callback error: {e}")

    def on_state_change(self, callback: Callable[[MissionState], None]) -> None:
        """Register a state change callback."""
        self._state_callbacks.append(callback)

    def on_detection(self, callback: Callable[[list], None]) -> None:
        """Register a detection callback."""
        self._detection_callbacks.append(callback)

    def _mission_loop(self) -> None:
        """Main mission execution loop."""
        self._set_state(MissionState.INITIALIZING)

        try:
            # Initialize components
            if not self._initialize():
                self._set_state(MissionState.ERROR)
                return

            # Pre-flight checks
            self._set_state(MissionState.PREFLIGHT)
            if not self._preflight_checks():
                self._set_state(MissionState.ERROR)
                return

            # Main waypoint loop
            while self._running and self._current_waypoint_idx < len(self._waypoints):
                if self._state == MissionState.PAUSED:
                    time.sleep(0.5)
                    continue

                waypoint = self._waypoints[self._current_waypoint_idx]

                # Navigate to waypoint
                self._set_state(MissionState.NAVIGATING)
                if not self._navigate_to_waypoint(waypoint):
                    continue

                # Scan at waypoint
                self._set_state(MissionState.SCANNING)
                self._scan_at_waypoint()

                # Move to next waypoint
                self._current_waypoint_idx += 1

            # Return to launch
            if self._running and self.config.return_to_launch:
                self._set_state(MissionState.RETURNING)
                self._return_to_launch()

            # Complete
            self._set_state(MissionState.COMPLETE)
            self._finalize_results()

        except Exception as e:
            self.logger.error(f"Mission error: {e}")
            self._result = MissionResult(
                success=False,
                total_detections=self.tracker.total_count if self.tracker else 0,
                error_message=str(e),
            )
            self._set_state(MissionState.ERROR)

        finally:
            self._running = False

    def _initialize(self) -> bool:
        """Initialize mission components."""
        # Start camera
        if self.camera:
            try:
                self.camera.start()
            except Exception as e:
                self.logger.error(f"Camera init failed: {e}")
                return False

        # Load detector model
        if self.detector and not self.detector.is_loaded:
            self.detector.load_model()

        return True

    def _preflight_checks(self) -> bool:
        """Perform pre-flight checks."""
        if not self.mavlink:
            self.logger.warning("No MAVLink connection (simulation mode)")
            return True

        # Check connection
        if not self.mavlink.is_connected:
            self.logger.error("Not connected to flight controller")
            return False

        state = self.mavlink.state

        # Check GPS
        if state.gps_fix_type < 3:
            self.logger.warning(f"GPS fix type: {state.gps_fix_type} (need 3+)")

        # Check battery
        if state.battery_remaining < 20:
            self.logger.error(f"Battery too low: {state.battery_remaining}%")
            return False

        self.logger.info("Pre-flight checks passed")
        return True

    def _navigate_to_waypoint(self, waypoint: GeoPoint) -> bool:
        """Navigate to a waypoint.

        Args:
            waypoint: Target waypoint

        Returns:
            True if navigation successful
        """
        if not self.mavlink:
            # Simulation mode - just wait briefly
            time.sleep(0.5)
            return True

        # Send goto command
        self.mavlink.goto(waypoint.lat, waypoint.lon, waypoint.alt or self.config.altitude_m)

        # Wait until we reach the waypoint
        timeout = 120.0  # 2 minute timeout
        start = time.time()

        while self._running and (time.time() - start) < timeout:
            if self._state == MissionState.PAUSED:
                time.sleep(0.5)
                continue

            state = self.mavlink.state
            current = GeoPoint(lat=state.lat, lon=state.lon)

            # Check if close enough (within 5 meters)
            from ardupilot_vision.utils.geo import haversine_distance
            distance = haversine_distance(current, waypoint)

            if distance < 5.0:
                self.logger.info(f"Reached waypoint {self._current_waypoint_idx + 1}")
                return True

            time.sleep(0.5)

        self.logger.warning("Waypoint navigation timeout")
        return False

    def _scan_at_waypoint(self) -> None:
        """Perform vision scanning at current waypoint."""
        scan_start = time.time()

        while self._running and (time.time() - scan_start) < self.config.scan_duration_seconds:
            if self._state == MissionState.PAUSED:
                time.sleep(0.1)
                continue

            # Capture and process frame
            if self.camera and self.detector:
                try:
                    frame = self.camera.capture()
                    self._images_captured += 1

                    # Detect objects
                    detections = self.detector.detect(frame)

                    # Update tracker
                    if self.tracker:
                        tracked = self.tracker.update(detections)

                        # Trigger callbacks
                        for callback in self._detection_callbacks:
                            try:
                                callback(tracked)
                            except Exception as e:
                                self.logger.error(f"Detection callback error: {e}")

                except Exception as e:
                    self.logger.error(f"Scan error: {e}")

            time.sleep(0.1)  # ~10 FPS

    def _return_to_launch(self) -> None:
        """Return to launch location."""
        if not self.mavlink:
            return

        self.mavlink.set_mode("RTL")
        self.logger.info("Returning to launch")

        # Wait for RTL to complete (simplified)
        time.sleep(5.0)

    def _finalize_results(self) -> None:
        """Finalize mission results."""
        duration = time.time() - self._start_time

        self._result = MissionResult(
            success=True,
            total_detections=self.tracker.total_count if self.tracker else 0,
            class_counts=self.tracker.class_counts if self.tracker else {},
            waypoints_visited=self._current_waypoint_idx,
            total_waypoints=len(self._waypoints),
            duration_seconds=duration,
            images_captured=self._images_captured,
        )

        self.logger.info(
            f"Mission complete: {self._result.total_detections} objects detected "
            f"in {duration:.1f}s"
        )

    def get_result(self) -> Optional[MissionResult]:
        """Get mission result."""
        return self._result

    def get_status(self) -> dict:
        """Get current mission status."""
        return {
            "state": self._state.name,
            "running": self._running,
            "progress": self.progress,
            "current_waypoint": self._current_waypoint_idx,
            "total_waypoints": len(self._waypoints),
            "images_captured": self._images_captured,
            "detections": self.tracker.total_count if self.tracker else 0,
            "active_tracks": self.tracker.active_count if self.tracker else 0,
            "class_counts": self.tracker.class_counts if self.tracker else {},
            "elapsed_seconds": time.time() - self._start_time if self._start_time else 0,
        }
