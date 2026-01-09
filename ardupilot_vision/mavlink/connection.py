"""MAVLink connection handler for ArduPilot communication.

Provides connection management and telemetry streaming for ArduPilot
flight controllers via serial or UDP connections.
"""

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

from pymavlink import mavutil

from ardupilot_vision.utils.logger import LoggerMixin


class ConnectionType(Enum):
    """MAVLink connection types."""

    SERIAL = "serial"
    UDP = "udp"
    TCP = "tcp"


class FlightMode(Enum):
    """Common ArduPilot flight modes."""

    STABILIZE = 0
    ACRO = 1
    ALT_HOLD = 2
    AUTO = 3
    GUIDED = 4
    LOITER = 5
    RTL = 6
    CIRCLE = 7
    LAND = 9
    DRIFT = 11
    SPORT = 13
    FLIP = 14
    AUTOTUNE = 15
    POSHOLD = 16
    BRAKE = 17
    THROW = 18
    AVOID_ADSB = 19
    GUIDED_NOGPS = 20
    SMART_RTL = 21
    FLOWHOLD = 22
    FOLLOW = 23
    ZIGZAG = 24
    SYSTEMID = 25
    AUTOROTATE = 26
    AUTO_RTL = 27


@dataclass
class VehicleState:
    """Current state of the vehicle."""

    # Position
    lat: float = 0.0
    lon: float = 0.0
    alt: float = 0.0  # meters above home
    alt_msl: float = 0.0  # meters above sea level
    relative_alt: float = 0.0

    # Attitude (degrees)
    roll: float = 0.0
    pitch: float = 0.0
    yaw: float = 0.0

    # Velocity (m/s)
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    groundspeed: float = 0.0
    airspeed: float = 0.0

    # Status
    armed: bool = False
    mode: str = "UNKNOWN"
    mode_num: int = 0

    # Battery
    battery_voltage: float = 0.0
    battery_current: float = 0.0
    battery_remaining: int = 100

    # GPS
    gps_fix_type: int = 0
    gps_satellites: int = 0

    # Home position
    home_lat: float = 0.0
    home_lon: float = 0.0
    home_alt: float = 0.0

    # Timestamps
    last_heartbeat: float = 0.0
    last_position_update: float = 0.0

    @property
    def is_connected(self) -> bool:
        """Check if vehicle connection is alive."""
        return (time.time() - self.last_heartbeat) < 3.0


@dataclass
class MAVLinkConfig:
    """MAVLink connection configuration."""

    connection_type: ConnectionType = ConnectionType.SERIAL
    serial_port: str = "/dev/ttyAMA0"
    serial_baudrate: int = 57600
    udp_host: str = "127.0.0.1"
    udp_port: int = 14550
    source_system: int = 255
    source_component: int = 0
    target_system: int = 1
    target_component: int = 1
    timeout: float = 5.0

    @classmethod
    def from_settings(cls, settings) -> "MAVLinkConfig":
        """Create config from Settings object."""
        mavlink = settings.mavlink
        conn_type = ConnectionType(mavlink.get("connection_type", "serial"))

        serial = mavlink.get("serial", {})
        udp = mavlink.get("udp", {})

        return cls(
            connection_type=conn_type,
            serial_port=serial.get("port", "/dev/ttyAMA0"),
            serial_baudrate=serial.get("baudrate", 57600),
            udp_host=udp.get("host", "127.0.0.1"),
            udp_port=udp.get("port", 14550),
        )


class MAVLinkConnection(LoggerMixin):
    """Manages MAVLink connection to ArduPilot flight controller.

    Provides:
    - Connection management (serial/UDP)
    - Telemetry streaming and parsing
    - Command sending (waypoints, modes, guided commands)
    - Message callbacks for custom handling

    Example:
        conn = MAVLinkConnection(config)
        conn.connect()
        conn.start_telemetry()

        while conn.state.is_connected:
            print(f"Position: {conn.state.lat}, {conn.state.lon}")
            time.sleep(1)
    """

    def __init__(self, config: Optional[MAVLinkConfig] = None):
        """Initialize MAVLink connection.

        Args:
            config: Connection configuration. Uses defaults if None.
        """
        self.config = config or MAVLinkConfig()
        self._connection: Optional[mavutil.mavlink_connection] = None
        self._state = VehicleState()
        self._running = False
        self._telemetry_thread: Optional[threading.Thread] = None
        self._callbacks: dict[str, list[Callable]] = {}
        self._lock = threading.Lock()

    @property
    def state(self) -> VehicleState:
        """Get current vehicle state."""
        with self._lock:
            return self._state

    @property
    def is_connected(self) -> bool:
        """Check if connected to vehicle."""
        return self._connection is not None and self._state.is_connected

    def connect(self) -> bool:
        """Establish connection to the flight controller.

        Returns:
            True if connection successful
        """
        try:
            connection_string = self._get_connection_string()
            self.logger.info(f"Connecting to {connection_string}")

            self._connection = mavutil.mavlink_connection(
                connection_string,
                source_system=self.config.source_system,
                source_component=self.config.source_component,
            )

            # Wait for heartbeat
            self.logger.info("Waiting for heartbeat...")
            msg = self._connection.wait_heartbeat(timeout=self.config.timeout)

            if msg is None:
                self.logger.error("No heartbeat received")
                return False

            self.config.target_system = msg.get_srcSystem()
            self.config.target_component = msg.get_srcComponent()

            self.logger.info(
                f"Connected to system {self.config.target_system}, "
                f"component {self.config.target_component}"
            )

            # Request data streams
            self._request_data_streams()

            return True

        except Exception as e:
            self.logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self) -> None:
        """Close the connection."""
        self.stop_telemetry()
        if self._connection:
            self._connection.close()
            self._connection = None
        self.logger.info("Disconnected")

    def _get_connection_string(self) -> str:
        """Build connection string for pymavlink."""
        if self.config.connection_type == ConnectionType.SERIAL:
            return f"{self.config.serial_port},{self.config.serial_baudrate}"
        elif self.config.connection_type == ConnectionType.UDP:
            return f"udpin:{self.config.udp_host}:{self.config.udp_port}"
        elif self.config.connection_type == ConnectionType.TCP:
            return f"tcp:{self.config.udp_host}:{self.config.udp_port}"
        else:
            raise ValueError(f"Unknown connection type: {self.config.connection_type}")

    def _request_data_streams(self) -> None:
        """Request telemetry data streams from flight controller."""
        if not self._connection:
            return

        # Request all streams at 4Hz
        self._connection.mav.request_data_stream_send(
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_DATA_STREAM_ALL,
            4,  # Rate in Hz
            1,  # Start streaming
        )

    def start_telemetry(self) -> None:
        """Start background telemetry processing thread."""
        if self._running:
            return

        self._running = True
        self._telemetry_thread = threading.Thread(
            target=self._telemetry_loop, daemon=True
        )
        self._telemetry_thread.start()
        self.logger.info("Telemetry thread started")

    def stop_telemetry(self) -> None:
        """Stop the telemetry processing thread."""
        self._running = False
        if self._telemetry_thread:
            self._telemetry_thread.join(timeout=2.0)
            self._telemetry_thread = None
        self.logger.info("Telemetry thread stopped")

    def _telemetry_loop(self) -> None:
        """Background loop for processing incoming messages."""
        while self._running and self._connection:
            try:
                msg = self._connection.recv_match(blocking=True, timeout=1.0)
                if msg:
                    self._process_message(msg)
            except Exception as e:
                self.logger.error(f"Telemetry error: {e}")
                time.sleep(0.1)

    def _process_message(self, msg) -> None:
        """Process an incoming MAVLink message."""
        msg_type = msg.get_type()

        with self._lock:
            if msg_type == "HEARTBEAT":
                self._state.last_heartbeat = time.time()
                self._state.armed = msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                self._state.mode_num = msg.custom_mode
                # Get mode name from flight controller type
                if hasattr(self._connection, "flightmode"):
                    self._state.mode = self._connection.flightmode

            elif msg_type == "GLOBAL_POSITION_INT":
                self._state.lat = msg.lat / 1e7
                self._state.lon = msg.lon / 1e7
                self._state.alt = msg.alt / 1000
                self._state.relative_alt = msg.relative_alt / 1000
                self._state.vx = msg.vx / 100
                self._state.vy = msg.vy / 100
                self._state.vz = msg.vz / 100
                self._state.last_position_update = time.time()

            elif msg_type == "ATTITUDE":
                self._state.roll = msg.roll * 180 / 3.14159
                self._state.pitch = msg.pitch * 180 / 3.14159
                self._state.yaw = msg.yaw * 180 / 3.14159

            elif msg_type == "VFR_HUD":
                self._state.airspeed = msg.airspeed
                self._state.groundspeed = msg.groundspeed
                self._state.alt = msg.alt

            elif msg_type == "SYS_STATUS":
                self._state.battery_voltage = msg.voltage_battery / 1000
                self._state.battery_current = msg.current_battery / 100
                self._state.battery_remaining = msg.battery_remaining

            elif msg_type == "GPS_RAW_INT":
                self._state.gps_fix_type = msg.fix_type
                self._state.gps_satellites = msg.satellites_visible

            elif msg_type == "HOME_POSITION":
                self._state.home_lat = msg.latitude / 1e7
                self._state.home_lon = msg.longitude / 1e7
                self._state.home_alt = msg.altitude / 1000

        # Trigger callbacks
        self._trigger_callbacks(msg_type, msg)

    def register_callback(self, msg_type: str, callback: Callable) -> None:
        """Register a callback for a specific message type.

        Args:
            msg_type: MAVLink message type (e.g., "HEARTBEAT", "GLOBAL_POSITION_INT")
            callback: Function to call with message as argument
        """
        if msg_type not in self._callbacks:
            self._callbacks[msg_type] = []
        self._callbacks[msg_type].append(callback)

    def _trigger_callbacks(self, msg_type: str, msg) -> None:
        """Trigger registered callbacks for a message type."""
        if msg_type in self._callbacks:
            for callback in self._callbacks[msg_type]:
                try:
                    callback(msg)
                except Exception as e:
                    self.logger.error(f"Callback error for {msg_type}: {e}")

    def set_mode(self, mode: str) -> bool:
        """Set the flight mode.

        Args:
            mode: Mode name (e.g., "GUIDED", "AUTO", "LOITER")

        Returns:
            True if command was sent successfully
        """
        if not self._connection:
            return False

        mode_id = self._connection.mode_mapping().get(mode)
        if mode_id is None:
            self.logger.error(f"Unknown mode: {mode}")
            return False

        self._connection.set_mode(mode_id)
        self.logger.info(f"Set mode to {mode}")
        return True

    def arm(self, force: bool = False) -> bool:
        """Arm the vehicle.

        Args:
            force: Force arm even if pre-arm checks fail

        Returns:
            True if command was sent
        """
        if not self._connection:
            return False

        self._connection.arducopter_arm() if not force else self._connection.mav.command_long_send(
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
            0,
            1,  # Arm
            21196 if force else 0,  # Force arm magic number
            0, 0, 0, 0, 0,
        )
        self.logger.info("Arm command sent")
        return True

    def disarm(self, force: bool = False) -> bool:
        """Disarm the vehicle.

        Args:
            force: Force disarm even if in flight

        Returns:
            True if command was sent
        """
        if not self._connection:
            return False

        self._connection.arducopter_disarm() if not force else self._connection.mav.command_long_send(
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
            0,
            0,  # Disarm
            21196 if force else 0,  # Force disarm magic number
            0, 0, 0, 0, 0,
        )
        self.logger.info("Disarm command sent")
        return True

    def goto(self, lat: float, lon: float, alt: float) -> bool:
        """Command vehicle to fly to a position (requires GUIDED mode).

        Args:
            lat: Target latitude
            lon: Target longitude
            alt: Target altitude (relative to home)

        Returns:
            True if command was sent
        """
        if not self._connection:
            return False

        self._connection.mav.set_position_target_global_int_send(
            0,  # time_boot_ms
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            0b0000111111111000,  # type_mask (only position enabled)
            int(lat * 1e7),
            int(lon * 1e7),
            alt,
            0, 0, 0,  # velocity
            0, 0, 0,  # acceleration
            0, 0,  # yaw, yaw_rate
        )
        self.logger.info(f"Goto command: {lat}, {lon}, {alt}m")
        return True

    def set_home(self, lat: float, lon: float, alt: float) -> bool:
        """Set the home position.

        Args:
            lat: Home latitude
            lon: Home longitude
            alt: Home altitude (MSL)

        Returns:
            True if command was sent
        """
        if not self._connection:
            return False

        self._connection.mav.command_long_send(
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_CMD_DO_SET_HOME,
            0,
            0,  # Use specified location
            0, 0, 0,
            lat, lon, alt,
        )
        self.logger.info(f"Set home: {lat}, {lon}, {alt}m")
        return True

    def trigger_camera(self) -> bool:
        """Trigger camera shutter.

        Returns:
            True if command was sent
        """
        if not self._connection:
            return False

        self._connection.mav.command_long_send(
            self.config.target_system,
            self.config.target_component,
            mavutil.mavlink.MAV_CMD_DO_DIGICAM_CONTROL,
            0,
            0, 0, 0, 0,
            1,  # Trigger
            0, 0,
        )
        self.logger.info("Camera trigger sent")
        return True

    def send_statustext(self, text: str, severity: int = 6) -> bool:
        """Send a status text message to the GCS.

        Args:
            text: Message text (max 50 characters)
            severity: Severity level (0-7, 6=INFO)

        Returns:
            True if message was sent
        """
        if not self._connection:
            return False

        self._connection.mav.statustext_send(severity, text.encode()[:50])
        return True
