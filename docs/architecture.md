# ArduPilot Vision - Architecture

## Overview

ArduPilot Vision is a machine vision integration system for ArduPilot-based drones and planes. It runs on a Raspberry Pi Zero W2 with a Google AIY Vision Hat, using TensorFlow Lite with Edge TPU acceleration for real-time object detection.

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    ArduPilot Vision                         │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │   MAVLink   │  │   Vision    │  │    Mission          │ │
│  │  Interface  │◄─┤   Engine    │◄─┤   Controller        │ │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
│         │                │                     │            │
│  ┌──────▼──────┐  ┌──────▼──────┐  ┌──────────▼──────────┐ │
│  │  Geofence   │  │   Object    │  │    Task             │ │
│  │  Manager    │  │   Tracker   │  │    Scheduler        │ │
│  └─────────────┘  └─────────────┘  └─────────────────────┘ │
│                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │   Config    │  │   Logger    │  │    REST API         │ │
│  │   Manager   │  │  /Monitor   │  │    Server           │ │
│  └─────────────┘  └─────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## Component Descriptions

### MAVLink Interface (`mavlink/`)

Handles all communication with the ArduPilot flight controller.

- **connection.py**: Manages serial/UDP connections using pymavlink
- **geofence.py**: Reads/writes geofence polygons, generates survey waypoints

Key features:
- Dual connection support (Serial UART and UDP)
- Automatic telemetry streaming
- Vehicle state tracking (position, attitude, battery, GPS)
- Command sending (waypoints, mode changes, arm/disarm)

### Vision Engine (`vision/`)

Processes camera frames and detects objects.

- **camera.py**: Abstracted camera interface with multiple backends
  - PiCamera2 for Raspberry Pi
  - AIY Vision Kit support
  - OpenCV for testing
  - Simulated camera for development

- **detector.py**: TensorFlow Lite object detection
  - Edge TPU acceleration support
  - COCO 80-class pre-trained models
  - Configurable confidence thresholds

- **tracker.py**: Centroid-based object tracking
  - Maintains object identity across frames
  - Counts unique objects
  - Handles object appearance/disappearance

### Mission Controller (`mission/`)

Orchestrates the complete mission lifecycle.

- **controller.py**: State machine for mission execution
  - States: IDLE → INITIALIZING → PREFLIGHT → NAVIGATING → SCANNING → COMPLETE
  - Waypoint navigation
  - Vision scanning coordination

- **tasks.py**: Specific vision task implementations
  - CountObjectsTask: Count objects of specified classes
  - SurveyAreaTask: Survey an area with multiple waypoints
  - ChangeDetectionTask: Detect changes between images
  - ContinuousMonitorTask: Monitor for specific objects

### Configuration (`config/`)

YAML-based configuration management.

- **settings.py**: Configuration loading and access
- **default_config.yaml**: Default settings

Features:
- Environment variable overrides (ARDUVISION_*)
- Dot-notation access (e.g., `settings.get("mavlink.serial.port")`)
- Automatic type preservation

### REST API (`api/`)

Flask-based HTTP API for monitoring and control.

- **server.py**: Flask application and server management
- **routes.py**: API endpoint definitions

Endpoints:
- `/api/status` - System status
- `/api/vehicle` - Vehicle telemetry
- `/api/mission/*` - Mission control
- `/api/detections` - Detection counts
- `/api/geofence` - Geofence operations

### Utilities (`utils/`)

Common utilities used across the system.

- **logger.py**: Centralized logging with file rotation
- **geo.py**: Geographic calculations (distance, bearing, polygon operations)

## Data Flow

### Detection Pipeline

```
Camera → Capture Frame → Detector → Detections → Tracker → Counted Objects
                              ↓
                         TFLite Model
                         (Edge TPU)
```

### Mission Execution Flow

```
1. Load Configuration
2. Connect to MAVLink
3. Download Geofence
4. Generate Survey Waypoints
5. Start Mission Loop:
   a. Navigate to waypoint
   b. Scan area (capture + detect + track)
   c. Move to next waypoint
6. Return to Launch
7. Report Results
```

## Threading Model

The system uses multiple threads:

1. **Main Thread**: Application lifecycle, user interaction
2. **Telemetry Thread**: MAVLink message processing
3. **Mission Thread**: Mission execution state machine
4. **API Thread**: Flask HTTP server

Thread safety is ensured through:
- Locks for shared state (VehicleState, TrackedObjects)
- Thread-safe queues for commands
- Daemon threads for background operations

## Hardware Integration

### Raspberry Pi Zero W2

- 1GHz quad-core ARM Cortex-A53
- 512MB RAM
- Optimizations:
  - Use TFLite with Edge TPU delegation
  - Frame skipping for real-time operation
  - Efficient image formats (RGB888)

### Google AIY Vision Hat

- Vision Bonnet with Edge TPU
- Camera connector
- GPIO for status LEDs

### ArduPilot Connection

- Serial: `/dev/ttyAMA0` at 57600 baud
- UDP: Port 14550 via MAVLink router

## Extending the System

### Adding New Vision Tasks

1. Create a new class inheriting from `VisionTask`
2. Implement the `execute()` method
3. Register in `mission/tasks.py`

```python
class MyCustomTask(VisionTask):
    def execute(self, camera, detector, tracker):
        # Implementation
        return TaskResult(status=TaskStatus.COMPLETED)
```

### Adding New Detection Classes

1. Train a custom TFLite model
2. Compile for Edge TPU using edgetpu_compiler
3. Update configuration with model path and labels

### Adding New API Endpoints

1. Add route in `api/routes.py`
2. Use `@require_api_key` decorator if authentication needed
3. Access components via `current_app.mission_controller`, etc.
