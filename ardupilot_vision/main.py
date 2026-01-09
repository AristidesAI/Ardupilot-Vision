#!/usr/bin/env python3
"""ArduPilot Vision - Main entry point.

Machine vision integration for ArduPilot drones and planes.

Usage:
    ardupilot-vision [--config CONFIG] [--simulation] [--no-api]

Examples:
    # Run with default configuration
    ardupilot-vision

    # Run with custom config file
    ardupilot-vision --config /path/to/config.yaml

    # Run in simulation mode (no hardware required)
    ardupilot-vision --simulation

    # Run without API server
    ardupilot-vision --no-api
"""

import argparse
import signal
import sys
import time
from pathlib import Path
from typing import Optional

from ardupilot_vision.config.settings import Settings
from ardupilot_vision.utils.logger import setup_logger, configure_from_settings
from ardupilot_vision.mavlink.connection import MAVLinkConnection, MAVLinkConfig
from ardupilot_vision.mavlink.geofence import GeofenceManager
from ardupilot_vision.vision.camera import Camera, CameraConfig
from ardupilot_vision.vision.detector import ObjectDetector, DetectorConfig
from ardupilot_vision.vision.tracker import ObjectTracker, TrackerConfig
from ardupilot_vision.mission.controller import MissionController, MissionConfig
from ardupilot_vision.api.server import APIServer


class ArduPilotVision:
    """Main application class for ArduPilot Vision.

    Coordinates all components and manages the application lifecycle.

    Example:
        app = ArduPilotVision()
        app.run()
    """

    def __init__(
        self,
        config_path: Optional[str] = None,
        simulation_mode: bool = False,
        enable_api: bool = True,
    ):
        """Initialize the application.

        Args:
            config_path: Path to configuration file
            simulation_mode: Run without hardware
            enable_api: Enable REST API server
        """
        self.simulation_mode = simulation_mode
        self.enable_api = enable_api

        # Load settings
        self.settings = Settings(config_path)
        self.settings.load()

        # Override simulation mode from command line
        if simulation_mode:
            self.settings._config["general"]["simulation_mode"] = True

        # Setup logging
        self.logger = configure_from_settings(self.settings)
        self.logger.info("ArduPilot Vision starting...")
        self.logger.info(f"Simulation mode: {self.settings.is_simulation_mode}")

        # Components (initialized in setup())
        self.mavlink: Optional[MAVLinkConnection] = None
        self.geofence: Optional[GeofenceManager] = None
        self.camera: Optional[Camera] = None
        self.detector: Optional[ObjectDetector] = None
        self.tracker: Optional[ObjectTracker] = None
        self.mission: Optional[MissionController] = None
        self.api_server: Optional[APIServer] = None

        # State
        self._running = False
        self._shutdown_requested = False

        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self._shutdown_requested = True

    def setup(self) -> bool:
        """Initialize all components.

        Returns:
            True if setup successful
        """
        self.logger.info("Initializing components...")

        try:
            # Initialize MAVLink connection
            if not self.settings.is_simulation_mode:
                self._setup_mavlink()
            else:
                self.logger.info("Skipping MAVLink in simulation mode")

            # Initialize camera
            self._setup_camera()

            # Initialize detector
            self._setup_detector()

            # Initialize tracker
            self._setup_tracker()

            # Initialize mission controller
            self._setup_mission_controller()

            # Initialize API server
            if self.enable_api:
                self._setup_api_server()

            self.logger.info("All components initialized")
            return True

        except Exception as e:
            self.logger.error(f"Setup failed: {e}")
            return False

    def _setup_mavlink(self) -> None:
        """Initialize MAVLink connection."""
        config = MAVLinkConfig.from_settings(self.settings)
        self.mavlink = MAVLinkConnection(config)

        if self.mavlink.connect():
            self.mavlink.start_telemetry()
            self.logger.info("MAVLink connected")

            # Initialize geofence manager
            self.geofence = GeofenceManager(
                self.mavlink,
                margin_m=self.settings.get("geofence.margin_meters", 10.0),
            )
        else:
            self.logger.warning("MAVLink connection failed")

    def _setup_camera(self) -> None:
        """Initialize camera."""
        config = CameraConfig.from_settings(self.settings)
        self.camera = Camera(
            config=config,
            simulation_mode=self.settings.is_simulation_mode,
        )
        self.camera.start()
        self.logger.info("Camera initialized")

    def _setup_detector(self) -> None:
        """Initialize object detector."""
        config = DetectorConfig.from_settings(self.settings)
        self.detector = ObjectDetector(config)

        if config.model_path and Path(config.model_path).exists():
            self.detector.load_model()
            self.logger.info("Detector model loaded")
        else:
            self.logger.warning(
                "No model path configured, detector will use dummy mode"
            )

    def _setup_tracker(self) -> None:
        """Initialize object tracker."""
        config = TrackerConfig.from_settings(self.settings)
        self.tracker = ObjectTracker(config)
        self.logger.info("Tracker initialized")

    def _setup_mission_controller(self) -> None:
        """Initialize mission controller."""
        config = MissionConfig.from_settings(self.settings)
        self.mission = MissionController(
            mavlink=self.mavlink,
            geofence=self.geofence,
            camera=self.camera,
            detector=self.detector,
            tracker=self.tracker,
            config=config,
        )
        self.logger.info("Mission controller initialized")

    def _setup_api_server(self) -> None:
        """Initialize API server."""
        self.api_server = APIServer(
            settings=self.settings,
            mission_controller=self.mission,
            mavlink_connection=self.mavlink,
            detector=self.detector,
            tracker=self.tracker,
        )
        self.api_server.start()
        self.logger.info("API server started")

    def run(self) -> int:
        """Run the main application loop.

        Returns:
            Exit code (0 for success)
        """
        if not self.setup():
            return 1

        self._running = True
        self.logger.info("ArduPilot Vision running. Press Ctrl+C to stop.")

        try:
            while self._running and not self._shutdown_requested:
                # Main loop - monitor system status
                self._update()
                time.sleep(1.0)

        except KeyboardInterrupt:
            self.logger.info("Keyboard interrupt received")

        finally:
            self.shutdown()

        return 0

    def _update(self) -> None:
        """Main loop update - called periodically."""
        # Log status periodically
        if self.mavlink and self.mavlink.is_connected:
            state = self.mavlink.state
            self.logger.debug(
                f"Position: {state.lat:.6f}, {state.lon:.6f}, {state.alt:.1f}m | "
                f"Mode: {state.mode} | Battery: {state.battery_remaining}%"
            )

        if self.mission and self.mission.is_running:
            status = self.mission.get_status()
            self.logger.debug(
                f"Mission: {status['state']} | "
                f"Progress: {status['progress']:.1f}% | "
                f"Detections: {status['detections']}"
            )

    def shutdown(self) -> None:
        """Shutdown all components cleanly."""
        self.logger.info("Shutting down...")
        self._running = False

        # Stop mission if running
        if self.mission and self.mission.is_running:
            self.mission.stop()

        # Stop API server
        if self.api_server:
            self.api_server.stop()

        # Stop camera
        if self.camera:
            self.camera.stop()

        # Disconnect MAVLink
        if self.mavlink:
            self.mavlink.disconnect()

        self.logger.info("Shutdown complete")

    def start_mission(self) -> bool:
        """Start a survey mission.

        Returns:
            True if mission started
        """
        if not self.mission:
            self.logger.error("Mission controller not initialized")
            return False

        # Generate waypoints from geofence if available
        if self.geofence and self.geofence.fence:
            grid_config = self.settings.get("mission.grid", {})
            waypoints = self.geofence.generate_survey_waypoints(
                spacing_m=grid_config.get("overlap_percent", 20.0),
                altitude_m=grid_config.get("altitude_meters", 30.0),
            )
            self.mission.set_waypoints(waypoints)

        return self.mission.start()


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="ArduPilot Vision - Machine vision integration for ArduPilot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "-c", "--config",
        type=str,
        default=None,
        help="Path to configuration file",
    )

    parser.add_argument(
        "-s", "--simulation",
        action="store_true",
        help="Run in simulation mode (no hardware required)",
    )

    parser.add_argument(
        "--no-api",
        action="store_true",
        help="Disable REST API server",
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose (debug) logging",
    )

    parser.add_argument(
        "--version",
        action="version",
        version="ArduPilot Vision 0.1.0",
    )

    return parser.parse_args()


def main() -> int:
    """Main entry point."""
    args = parse_args()

    # Setup basic logging for startup
    if args.verbose:
        setup_logger(level="DEBUG")
    else:
        setup_logger(level="INFO")

    # Create and run application
    app = ArduPilotVision(
        config_path=args.config,
        simulation_mode=args.simulation,
        enable_api=not args.no_api,
    )

    return app.run()


if __name__ == "__main__":
    sys.exit(main())
