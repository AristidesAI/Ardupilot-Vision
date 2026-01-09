# ArduPilot Vision - Functions Reference

This document provides detailed documentation for all public classes and functions in ArduPilot Vision.

---

## Table of Contents

- [Configuration Module](#configuration-module)
- [MAVLink Module](#mavlink-module)
- [Vision Module](#vision-module)
- [Mission Module](#mission-module)
- [Utilities Module](#utilities-module)
- [API Module](#api-module)

---

## Configuration Module

**Location:** `ardupilot_vision/config/`

### Class: `Settings`

Manages application configuration with YAML file support, environment variable overrides, and dot-notation access.

```python
from ardupilot_vision.config import Settings
```

#### Constructor

```python
Settings(config_path: Optional[str] = None)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `config_path` | `str` | Optional path to a custom configuration YAML file |

#### Methods

##### `load() -> None`

Loads configuration from files. Called automatically on first access.

```python
settings = Settings("/path/to/config.yaml")
settings.load()
```

**Behavior:**
1. Loads default configuration from `default_config.yaml`
2. Overlays user configuration if found
3. Applies environment variable overrides (prefixed with `ARDUVISION_`)

---

##### `get(key: str, default: Any = None) -> Any`

Retrieves a configuration value using dot notation.

| Parameter | Type | Description |
|-----------|------|-------------|
| `key` | `str` | Dot-separated path to configuration value |
| `default` | `Any` | Value to return if key not found |

**Returns:** Configuration value or default

```python
# Get nested configuration values
port = settings.get("mavlink.serial.port", "/dev/ttyAMA0")
threshold = settings.get("vision.detector.confidence_threshold", 0.5)
```

---

##### `get_section(section: str) -> dict`

Retrieves an entire configuration section as a dictionary.

| Parameter | Type | Description |
|-----------|------|-------------|
| `section` | `str` | Top-level section name |

**Returns:** Dictionary containing the section's configuration

```python
mavlink_config = settings.get_section("mavlink")
# Returns: {"connection_type": "serial", "serial": {"port": "...", ...}}
```

---

##### `save(path: Optional[str] = None) -> None`

Saves current configuration to a YAML file.

| Parameter | Type | Description |
|-----------|------|-------------|
| `path` | `str` | Optional output path. Defaults to `./config.yaml` |

```python
settings.save("/etc/ardupilot-vision/config.yaml")
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `mavlink` | `dict` | MAVLink configuration section |
| `vision` | `dict` | Vision configuration section |
| `mission` | `dict` | Mission configuration section |
| `api` | `dict` | API configuration section |
| `is_simulation_mode` | `bool` | Whether running in simulation mode |
| `log_level` | `str` | Configured logging level |

---

## MAVLink Module

**Location:** `ardupilot_vision/mavlink/`

### Class: `MAVLinkConnection`

Manages MAVLink communication with ArduPilot flight controllers.

```python
from ardupilot_vision.mavlink import MAVLinkConnection, MAVLinkConfig
```

#### Constructor

```python
MAVLinkConnection(config: Optional[MAVLinkConfig] = None)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `config` | `MAVLinkConfig` | Connection configuration. Uses defaults if None |

#### Methods

##### `connect() -> bool`

Establishes connection to the flight controller.

**Returns:** `True` if connection successful

```python
conn = MAVLinkConnection(config)
if conn.connect():
    print("Connected to flight controller")
```

**Behavior:**
1. Opens serial/UDP connection
2. Waits for heartbeat message
3. Requests telemetry data streams

---

##### `disconnect() -> None`

Closes the connection and stops telemetry processing.

```python
conn.disconnect()
```

---

##### `start_telemetry() -> None`

Starts the background telemetry processing thread.

```python
conn.start_telemetry()
# Vehicle state is now updated automatically
while True:
    print(f"Position: {conn.state.lat}, {conn.state.lon}")
    time.sleep(1)
```

---

##### `stop_telemetry() -> None`

Stops the telemetry processing thread.

---

##### `set_mode(mode: str) -> bool`

Sets the flight mode.

| Parameter | Type | Description |
|-----------|------|-------------|
| `mode` | `str` | Mode name (e.g., "GUIDED", "AUTO", "LOITER") |

**Returns:** `True` if command sent successfully

```python
conn.set_mode("GUIDED")
```

---

##### `arm(force: bool = False) -> bool`

Arms the vehicle.

| Parameter | Type | Description |
|-----------|------|-------------|
| `force` | `bool` | Force arm even if pre-arm checks fail |

**Returns:** `True` if command sent

```python
conn.arm()
```

---

##### `disarm(force: bool = False) -> bool`

Disarms the vehicle.

| Parameter | Type | Description |
|-----------|------|-------------|
| `force` | `bool` | Force disarm even if in flight |

**Returns:** `True` if command sent

---

##### `goto(lat: float, lon: float, alt: float) -> bool`

Commands the vehicle to fly to a position. Requires GUIDED mode.

| Parameter | Type | Description |
|-----------|------|-------------|
| `lat` | `float` | Target latitude in degrees |
| `lon` | `float` | Target longitude in degrees |
| `alt` | `float` | Target altitude relative to home (meters) |

**Returns:** `True` if command sent

```python
conn.set_mode("GUIDED")
conn.goto(-35.363261, 149.165230, 50.0)
```

---

##### `trigger_camera() -> bool`

Triggers the camera shutter via MAVLink.

**Returns:** `True` if command sent

```python
conn.trigger_camera()
```

---

##### `register_callback(msg_type: str, callback: Callable) -> None`

Registers a callback function for a specific MAVLink message type.

| Parameter | Type | Description |
|-----------|------|-------------|
| `msg_type` | `str` | MAVLink message type (e.g., "HEARTBEAT") |
| `callback` | `Callable` | Function to call with message as argument |

```python
def on_position(msg):
    print(f"New position: {msg.lat/1e7}, {msg.lon/1e7}")

conn.register_callback("GLOBAL_POSITION_INT", on_position)
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `state` | `VehicleState` | Current vehicle state (position, attitude, battery, etc.) |
| `is_connected` | `bool` | Whether connected to vehicle |

---

### Class: `VehicleState`

Dataclass containing current vehicle telemetry.

| Field | Type | Description |
|-------|------|-------------|
| `lat` | `float` | Latitude in degrees |
| `lon` | `float` | Longitude in degrees |
| `alt` | `float` | Altitude above home (meters) |
| `roll` | `float` | Roll angle (degrees) |
| `pitch` | `float` | Pitch angle (degrees) |
| `yaw` | `float` | Yaw angle (degrees) |
| `groundspeed` | `float` | Ground speed (m/s) |
| `airspeed` | `float` | Airspeed (m/s) |
| `armed` | `bool` | Whether vehicle is armed |
| `mode` | `str` | Current flight mode name |
| `battery_voltage` | `float` | Battery voltage (V) |
| `battery_remaining` | `int` | Battery remaining (%) |
| `gps_fix_type` | `int` | GPS fix type (0-6) |
| `gps_satellites` | `int` | Number of visible satellites |

---

### Class: `GeofenceManager`

Manages ArduPilot geofence operations.

```python
from ardupilot_vision.mavlink import GeofenceManager
```

#### Constructor

```python
GeofenceManager(connection: MAVLinkConnection, margin_m: float = 10.0)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `connection` | `MAVLinkConnection` | Active MAVLink connection |
| `margin_m` | `float` | Safety margin inside fence (meters) |

#### Methods

##### `download_fence(timeout: float = 10.0) -> bool`

Downloads fence from flight controller.

| Parameter | Type | Description |
|-----------|------|-------------|
| `timeout` | `float` | Timeout in seconds |

**Returns:** `True` if fence downloaded successfully

```python
manager = GeofenceManager(conn)
if manager.download_fence():
    print(f"Fence has {len(manager.fence.points)} points")
```

---

##### `upload_fence(fence: Fence) -> bool`

Uploads a fence to the flight controller.

| Parameter | Type | Description |
|-----------|------|-------------|
| `fence` | `Fence` | Fence object to upload |

**Returns:** `True` if upload successful

---

##### `enable_fence(enable: bool = True) -> bool`

Enables or disables the geofence.

| Parameter | Type | Description |
|-----------|------|-------------|
| `enable` | `bool` | True to enable, False to disable |

**Returns:** `True` if command sent

---

##### `is_inside_fence(point: GeoPoint) -> bool`

Checks if a point is inside the current fence.

| Parameter | Type | Description |
|-----------|------|-------------|
| `point` | `GeoPoint` | Geographic point to check |

**Returns:** `True` if inside fence (or no fence defined)

```python
from ardupilot_vision.utils.geo import GeoPoint

point = GeoPoint(lat=-35.363, lon=149.165)
if manager.is_inside_fence(point):
    print("Point is inside geofence")
```

---

##### `generate_survey_waypoints(spacing_m: float, altitude_m: float, overlap_percent: float) -> list[GeoPoint]`

Generates a grid of survey waypoints covering the fenced area.

| Parameter | Type | Description |
|-----------|------|-------------|
| `spacing_m` | `float` | Spacing between grid lines (meters) |
| `altitude_m` | `float` | Waypoint altitude (meters) |
| `overlap_percent` | `float` | Overlap between adjacent images |

**Returns:** List of waypoints in optimal traversal order

```python
waypoints = manager.generate_survey_waypoints(
    spacing_m=50.0,
    altitude_m=30.0,
    overlap_percent=20.0
)
print(f"Generated {len(waypoints)} survey waypoints")
```

---

## Vision Module

**Location:** `ardupilot_vision/vision/`

### Class: `Camera`

High-level camera interface with multiple backend support.

```python
from ardupilot_vision.vision import Camera, CameraConfig
```

#### Constructor

```python
Camera(
    config: Optional[CameraConfig] = None,
    backend: Optional[str] = None,
    simulation_mode: bool = False
)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `config` | `CameraConfig` | Camera configuration |
| `backend` | `str` | Force specific backend ('picamera2', 'opencv', 'simulated') |
| `simulation_mode` | `bool` | Use simulated camera |

#### Methods

##### `start() -> None`

Starts the camera.

```python
camera = Camera(CameraConfig(resolution=(640, 480)))
camera.start()
```

---

##### `stop() -> None`

Stops the camera and releases resources.

---

##### `capture() -> np.ndarray`

Captures a single frame.

**Returns:** Image as numpy array in RGB format (height, width, 3)

```python
frame = camera.capture()
print(f"Captured frame: {frame.shape}")  # e.g., (480, 640, 3)
```

---

##### `capture_pil() -> PIL.Image.Image`

Captures a single frame as a PIL Image.

**Returns:** PIL Image in RGB mode

```python
image = camera.capture_pil()
image.save("capture.jpg")
```

---

##### `save_capture(path: str) -> str`

Captures and saves an image to file.

| Parameter | Type | Description |
|-----------|------|-------------|
| `path` | `str` | Output file path |

**Returns:** Path to saved file

```python
camera.save_capture("/tmp/capture.jpg")
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `is_running` | `bool` | Whether camera is running |
| `capture_count` | `int` | Total number of captures |
| `last_capture_time` | `float` | Timestamp of last capture |

---

### Class: `ObjectDetector`

TensorFlow Lite object detector with Edge TPU support.

```python
from ardupilot_vision.vision import ObjectDetector, DetectorConfig
```

#### Constructor

```python
ObjectDetector(config: Optional[DetectorConfig] = None)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `config` | `DetectorConfig` | Detector configuration |

#### Methods

##### `load_model() -> bool`

Loads the TFLite model.

**Returns:** `True` if model loaded successfully

```python
config = DetectorConfig(
    model_path="/opt/models/ssd_mobilenet_edgetpu.tflite",
    labels_path="/opt/models/coco_labels.txt",
    confidence_threshold=0.5,
    use_edge_tpu=True
)
detector = ObjectDetector(config)
if detector.load_model():
    print("Model loaded successfully")
```

---

##### `detect(image: np.ndarray) -> list[Detection]`

Runs object detection on an image.

| Parameter | Type | Description |
|-----------|------|-------------|
| `image` | `np.ndarray` | Input image (RGB format, any size) |

**Returns:** List of Detection objects

```python
frame = camera.capture()
detections = detector.detect(frame)

for det in detections:
    print(f"{det.class_name}: {det.confidence:.2f} at {det.bbox}")
```

---

##### `filter_by_class(detections: list[Detection], class_ids: list[int]) -> list[Detection]`

Filters detections by class ID.

| Parameter | Type | Description |
|-----------|------|-------------|
| `detections` | `list[Detection]` | List of detections |
| `class_ids` | `list[int]` | Class IDs to keep |

**Returns:** Filtered list of detections

```python
# Keep only sheep (18) and cows (19)
filtered = detector.filter_by_class(detections, [18, 19])
```

---

##### `count_by_class(detections: list[Detection]) -> dict[str, int]`

Counts detections by class.

| Parameter | Type | Description |
|-----------|------|-------------|
| `detections` | `list[Detection]` | List of detections |

**Returns:** Dictionary mapping class names to counts

```python
counts = detector.count_by_class(detections)
# Returns: {"sheep": 5, "cow": 2, "person": 1}
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `is_loaded` | `bool` | Whether model is loaded |
| `average_inference_time` | `float` | Average inference time (seconds) |
| `labels` | `dict[int, str]` | Class labels dictionary |

---

### Class: `Detection`

Dataclass representing a detected object.

| Field | Type | Description |
|-------|------|-------------|
| `class_id` | `int` | COCO class ID |
| `class_name` | `str` | Human-readable class name |
| `confidence` | `float` | Detection confidence (0-1) |
| `bbox` | `tuple[int, int, int, int]` | Bounding box (x1, y1, x2, y2) |

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `center` | `tuple[int, int]` | Center point of bounding box |
| `area` | `int` | Area of bounding box (pixels²) |
| `width` | `int` | Width of bounding box |
| `height` | `int` | Height of bounding box |

---

### Class: `ObjectTracker`

Centroid-based object tracker for counting unique objects across frames.

```python
from ardupilot_vision.vision import ObjectTracker, TrackerConfig
```

#### Constructor

```python
ObjectTracker(config: Optional[TrackerConfig] = None)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `config` | `TrackerConfig` | Tracker configuration |

#### Methods

##### `update(detections: list[Detection]) -> list[TrackedObject]`

Updates tracker with new detections from current frame.

| Parameter | Type | Description |
|-----------|------|-------------|
| `detections` | `list[Detection]` | Detections from current frame |

**Returns:** List of currently tracked objects

```python
tracker = ObjectTracker()

for frame in video_frames:
    detections = detector.detect(frame)
    tracked = tracker.update(detections)

    for obj in tracked:
        print(f"Object {obj.object_id}: {obj.class_name} (tracked {obj.frames_tracked} frames)")
```

---

##### `reset() -> None`

Resets all tracking state and counts.

```python
tracker.reset()
```

---

##### `get_object(object_id: int) -> Optional[TrackedObject]`

Gets a specific tracked object by ID.

| Parameter | Type | Description |
|-----------|------|-------------|
| `object_id` | `int` | Object ID to retrieve |

**Returns:** TrackedObject or None if not found

---

##### `get_objects_by_class(class_name: str) -> list[TrackedObject]`

Gets all tracked objects of a specific class.

| Parameter | Type | Description |
|-----------|------|-------------|
| `class_name` | `str` | Class name to filter by |

**Returns:** List of matching tracked objects

```python
sheep = tracker.get_objects_by_class("sheep")
print(f"Currently tracking {len(sheep)} sheep")
```

---

##### `get_summary() -> dict`

Gets tracking summary as a dictionary.

**Returns:** Summary dictionary with counts and active objects

```python
summary = tracker.get_summary()
# Returns: {
#     "total_count": 45,
#     "active_count": 5,
#     "class_counts": {"sheep": 38, "cow": 7},
#     "frame_count": 1200,
#     "active_objects": [...]
# }
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `active_objects` | `list[TrackedObject]` | Currently tracked objects |
| `stable_objects` | `list[TrackedObject]` | Objects tracked for multiple frames |
| `total_count` | `int` | Total unique objects counted |
| `class_counts` | `dict[str, int]` | Counts by class name |
| `active_count` | `int` | Number of currently tracked objects |
| `frame_count` | `int` | Number of frames processed |

---

### Class: `TrackedObject`

Dataclass representing a tracked object.

| Field | Type | Description |
|-------|------|-------------|
| `object_id` | `int` | Unique object identifier |
| `class_id` | `int` | COCO class ID |
| `class_name` | `str` | Human-readable class name |
| `centroid` | `tuple[int, int]` | Current center position |
| `bbox` | `tuple[int, int, int, int]` | Current bounding box |
| `confidence` | `float` | Latest detection confidence |
| `first_seen` | `float` | Timestamp when first detected |
| `last_seen` | `float` | Timestamp of last detection |
| `frames_tracked` | `int` | Number of frames tracked |
| `disappeared_frames` | `int` | Frames since last detection |

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `age_seconds` | `float` | Time since first detection |
| `is_stable` | `bool` | Tracked for 3+ frames |

---

## Mission Module

**Location:** `ardupilot_vision/mission/`

### Class: `MissionController`

Controls vision mission execution with a state machine.

```python
from ardupilot_vision.mission import MissionController, MissionConfig
```

#### Constructor

```python
MissionController(
    mavlink: Optional[MAVLinkConnection] = None,
    geofence: Optional[GeofenceManager] = None,
    camera: Optional[Camera] = None,
    detector: Optional[ObjectDetector] = None,
    tracker: Optional[ObjectTracker] = None,
    config: Optional[MissionConfig] = None
)
```

#### Methods

##### `set_waypoints(waypoints: list[GeoPoint]) -> None`

Sets mission waypoints.

| Parameter | Type | Description |
|-----------|------|-------------|
| `waypoints` | `list[GeoPoint]` | List of waypoints to visit |

```python
from ardupilot_vision.utils.geo import GeoPoint

waypoints = [
    GeoPoint(lat=-35.363, lon=149.165, alt=30),
    GeoPoint(lat=-35.364, lon=149.166, alt=30),
]
controller.set_waypoints(waypoints)
```

---

##### `generate_survey_waypoints(spacing_m: float, overlap_percent: float) -> list[GeoPoint]`

Generates survey waypoints from the geofence.

| Parameter | Type | Description |
|-----------|------|-------------|
| `spacing_m` | `float` | Grid spacing in meters |
| `overlap_percent` | `float` | Image overlap percentage |

**Returns:** List of generated waypoints

---

##### `start() -> bool`

Starts the mission.

**Returns:** `True` if mission started successfully

```python
if controller.start():
    print("Mission started")
```

---

##### `stop() -> None`

Stops the current mission.

---

##### `pause() -> None`

Pauses the current mission.

---

##### `resume() -> None`

Resumes a paused mission.

---

##### `get_status() -> dict`

Gets current mission status.

**Returns:** Status dictionary

```python
status = controller.get_status()
print(f"State: {status['state']}")
print(f"Progress: {status['progress']:.1f}%")
print(f"Detections: {status['detections']}")
```

---

##### `get_result() -> Optional[MissionResult]`

Gets the result of a completed mission.

**Returns:** MissionResult or None if not complete

```python
result = controller.get_result()
if result:
    print(f"Counted {result.total_detections} objects")
    print(f"Class counts: {result.class_counts}")
```

---

##### `on_state_change(callback: Callable[[MissionState], None]) -> None`

Registers a state change callback.

| Parameter | Type | Description |
|-----------|------|-------------|
| `callback` | `Callable` | Function called with new state |

```python
def on_state(state):
    print(f"Mission state changed to: {state.name}")

controller.on_state_change(on_state)
```

---

##### `on_detection(callback: Callable[[list], None]) -> None`

Registers a detection callback.

| Parameter | Type | Description |
|-----------|------|-------------|
| `callback` | `Callable` | Function called with tracked objects |

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `state` | `MissionState` | Current mission state |
| `is_running` | `bool` | Whether mission is actively running |
| `current_waypoint` | `GeoPoint` | Current target waypoint |
| `progress` | `float` | Mission progress (0-100%) |

---

### Enum: `MissionState`

Mission state machine states.

| State | Description |
|-------|-------------|
| `IDLE` | Not running, waiting for mission |
| `INITIALIZING` | Setting up components |
| `PREFLIGHT` | Pre-flight checks |
| `TAKEOFF` | Taking off |
| `NAVIGATING` | Flying to waypoint |
| `SCANNING` | At waypoint, scanning area |
| `PROCESSING` | Processing vision results |
| `RETURNING` | Returning to home |
| `LANDING` | Landing |
| `COMPLETE` | Mission complete |
| `ERROR` | Error state |
| `PAUSED` | Mission paused |

---

### Vision Tasks

#### Class: `CountObjectsTask`

Counts objects of specified classes over a duration.

```python
from ardupilot_vision.mission.tasks import CountObjectsTask

task = CountObjectsTask(
    target_classes=["sheep", "cow"],
    duration_seconds=10.0,
    min_confidence=0.5
)
result = task.execute(camera, detector, tracker)
print(f"Total count: {result.data['total_count']}")
```

---

#### Class: `SurveyAreaTask`

Surveys an area visiting multiple waypoints.

```python
from ardupilot_vision.mission.tasks import SurveyAreaTask

task = SurveyAreaTask(
    waypoints=survey_waypoints,
    scan_time_per_point=3.0
)
result = task.execute(camera, detector, tracker)
print(f"Waypoints surveyed: {result.data['waypoints_surveyed']}")
```

---

#### Class: `ChangeDetectionTask`

Detects changes between a baseline and current image.

```python
from ardupilot_vision.mission.tasks import ChangeDetectionTask

task = ChangeDetectionTask(change_threshold=0.3)

# Capture baseline
result1 = task.execute(camera, detector)

# Wait for changes...
time.sleep(60)

# Compare with baseline
result2 = task.execute(camera, detector)
print(f"New objects: {result2.data['new_objects']}")
print(f"Missing objects: {result2.data['missing_objects']}")
```

---

#### Class: `ContinuousMonitorTask`

Monitors until specific objects are detected.

```python
from ardupilot_vision.mission.tasks import ContinuousMonitorTask

task = ContinuousMonitorTask(
    trigger_classes=["person"],
    trigger_count=1,
    timeout_seconds=60.0
)
result = task.execute(camera, detector)

if result.data.get("triggered"):
    print("Person detected!")
```

---

## Utilities Module

**Location:** `ardupilot_vision/utils/`

### Geographic Functions

```python
from ardupilot_vision.utils.geo import (
    GeoPoint,
    haversine_distance,
    bearing,
    destination_point,
    point_in_polygon,
    generate_grid_waypoints
)
```

#### Class: `GeoPoint`

Represents a geographic point.

| Field | Type | Description |
|-------|------|-------------|
| `lat` | `float` | Latitude in degrees |
| `lon` | `float` | Longitude in degrees |
| `alt` | `float` | Altitude in meters (optional) |

```python
point = GeoPoint(lat=-35.363, lon=149.165, alt=30.0)
```

---

#### `haversine_distance(point1: GeoPoint, point2: GeoPoint) -> float`

Calculates great-circle distance between two points.

| Parameter | Type | Description |
|-----------|------|-------------|
| `point1` | `GeoPoint` | First point |
| `point2` | `GeoPoint` | Second point |

**Returns:** Distance in meters

```python
p1 = GeoPoint(lat=-35.363, lon=149.165)
p2 = GeoPoint(lat=-35.364, lon=149.166)
distance = haversine_distance(p1, p2)
print(f"Distance: {distance:.1f} meters")
```

---

#### `bearing(point1: GeoPoint, point2: GeoPoint) -> float`

Calculates initial bearing from point1 to point2.

**Returns:** Bearing in degrees (0-360)

```python
heading = bearing(p1, p2)
print(f"Heading: {heading:.1f}°")
```

---

#### `destination_point(start: GeoPoint, bearing_deg: float, distance_m: float) -> GeoPoint`

Calculates destination point given start, bearing, and distance.

| Parameter | Type | Description |
|-----------|------|-------------|
| `start` | `GeoPoint` | Starting point |
| `bearing_deg` | `float` | Bearing in degrees |
| `distance_m` | `float` | Distance in meters |

**Returns:** Destination GeoPoint

```python
# Find point 100m north of start
dest = destination_point(start, bearing_deg=0, distance_m=100)
```

---

#### `point_in_polygon(point: GeoPoint, polygon: list[GeoPoint]) -> bool`

Checks if a point is inside a polygon using ray casting.

| Parameter | Type | Description |
|-----------|------|-------------|
| `point` | `GeoPoint` | Point to check |
| `polygon` | `list[GeoPoint]` | Polygon vertices |

**Returns:** `True` if point is inside

```python
fence = [
    GeoPoint(-35.360, 149.160),
    GeoPoint(-35.360, 149.170),
    GeoPoint(-35.370, 149.170),
    GeoPoint(-35.370, 149.160),
]
test_point = GeoPoint(-35.365, 149.165)

if point_in_polygon(test_point, fence):
    print("Point is inside fence")
```

---

#### `generate_grid_waypoints(polygon: list[GeoPoint], spacing_m: float, altitude_m: float, overlap_percent: float) -> list[GeoPoint]`

Generates a lawnmower pattern of waypoints covering a polygon.

| Parameter | Type | Description |
|-----------|------|-------------|
| `polygon` | `list[GeoPoint]` | Survey area polygon |
| `spacing_m` | `float` | Grid spacing in meters |
| `altitude_m` | `float` | Waypoint altitude |
| `overlap_percent` | `float` | Image overlap percentage |

**Returns:** List of waypoints in optimal order

```python
waypoints = generate_grid_waypoints(
    polygon=fence_points,
    spacing_m=50.0,
    altitude_m=30.0,
    overlap_percent=20.0
)
```

---

### Logging Functions

```python
from ardupilot_vision.utils.logger import setup_logger, get_logger
```

#### `setup_logger(name: str, level: str, log_file: str, ...) -> logging.Logger`

Sets up and configures a logger.

| Parameter | Type | Description |
|-----------|------|-------------|
| `name` | `str` | Logger name |
| `level` | `str` | Log level (DEBUG, INFO, WARNING, ERROR) |
| `log_file` | `str` | Optional log file path |
| `max_size_mb` | `int` | Max file size before rotation |
| `backup_count` | `int` | Number of backup files |

**Returns:** Configured Logger

```python
logger = setup_logger(
    name="my_module",
    level="DEBUG",
    log_file="/var/log/my_module.log"
)
logger.info("Module initialized")
```

---

#### `get_logger(name: str) -> logging.Logger`

Gets an existing logger or creates one with defaults.

| Parameter | Type | Description |
|-----------|------|-------------|
| `name` | `str` | Logger name |

**Returns:** Logger instance

```python
logger = get_logger("ardupilot_vision.vision")
logger.debug("Processing frame")
```

---

## API Module

**Location:** `ardupilot_vision/api/`

### Class: `APIServer`

Wrapper for running the Flask API server.

```python
from ardupilot_vision.api import APIServer
```

#### Constructor

```python
APIServer(
    settings: Optional[Settings] = None,
    mission_controller=None,
    mavlink_connection=None,
    detector=None,
    tracker=None
)
```

#### Methods

##### `start() -> None`

Starts the API server in a background thread.

```python
server = APIServer(settings, mission_controller=controller)
server.start()
print(f"API running on http://0.0.0.0:5000")
```

---

##### `stop() -> None`

Stops the API server.

```python
server.stop()
```

---

##### `update_components(...) -> None`

Updates component references after server start.

```python
server.update_components(
    mission_controller=new_controller,
    detector=new_detector
)
```

---

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `is_running` | `bool` | Whether server is running |

---

### `create_app(...) -> Flask`

Factory function to create the Flask application.

```python
from ardupilot_vision.api.server import create_app

app = create_app(
    settings=settings,
    mission_controller=controller,
    mavlink_connection=conn,
    detector=detector,
    tracker=tracker
)

# Run with Gunicorn or other WSGI server
```

---

### `@require_api_key`

Decorator to require API key authentication.

```python
from ardupilot_vision.api.server import require_api_key

@app.route("/api/custom")
@require_api_key
def custom_endpoint():
    return jsonify({"status": "ok"})
```
