# ArduPilot Vision - API Reference

## Overview

ArduPilot Vision provides a REST API for monitoring and controlling the vision system. The API runs on port 5000 by default.

## Authentication

If authentication is enabled in the configuration, include the API key in requests:

```bash
# Using header
curl -H "X-API-Key: your-api-key" http://localhost:5000/api/status

# Using query parameter
curl http://localhost:5000/api/status?api_key=your-api-key
```

## Endpoints

### Health Check

Check if the API server is running.

```
GET /health
```

**Response:**
```json
{
  "status": "ok",
  "timestamp": 1704800000.0
}
```

---

### System Status

Get overall system status including all components.

```
GET /api/status
```

**Response:**
```json
{
  "timestamp": 1704800000.0,
  "components": {
    "mavlink": {
      "connected": true,
      "armed": false,
      "mode": "LOITER",
      "battery": {
        "voltage": 12.6,
        "remaining": 85
      },
      "gps": {
        "fix_type": 3,
        "satellites": 12
      },
      "position": {
        "lat": -35.363261,
        "lon": 149.165230,
        "alt": 30.5
      }
    },
    "mission": {
      "state": "IDLE",
      "running": false,
      "progress": 0
    },
    "detector": {
      "loaded": true,
      "avg_inference_ms": 25.3
    },
    "tracker": {
      "total_count": 15,
      "active_count": 3,
      "class_counts": {
        "sheep": 12,
        "cow": 3
      }
    }
  }
}
```

---

### Vehicle Telemetry

Get detailed vehicle telemetry.

```
GET /api/vehicle
```

**Response:**
```json
{
  "connected": true,
  "armed": false,
  "mode": "LOITER",
  "position": {
    "lat": -35.363261,
    "lon": 149.165230,
    "alt": 30.5,
    "relative_alt": 30.0
  },
  "attitude": {
    "roll": 0.5,
    "pitch": -1.2,
    "yaw": 45.0
  },
  "velocity": {
    "groundspeed": 5.2,
    "airspeed": 6.1,
    "vx": 3.5,
    "vy": 2.1,
    "vz": -0.5
  },
  "battery": {
    "voltage": 12.6,
    "current": 8.5,
    "remaining": 85
  },
  "gps": {
    "fix_type": 3,
    "satellites": 12
  },
  "home": {
    "lat": -35.363000,
    "lon": 149.165000,
    "alt": 584.0
  }
}
```

---

### Set Flight Mode

Change the vehicle flight mode.

```
POST /api/vehicle/mode
```

**Request Body:**
```json
{
  "mode": "GUIDED"
}
```

**Response:**
```json
{
  "success": true,
  "mode": "GUIDED"
}
```

---

### Go To Position

Command vehicle to fly to a position (GUIDED mode required).

```
POST /api/vehicle/goto
```

**Request Body:**
```json
{
  "lat": -35.363500,
  "lon": 149.165500,
  "alt": 50.0
}
```

**Response:**
```json
{
  "success": true,
  "target": {
    "lat": -35.363500,
    "lon": 149.165500,
    "alt": 50.0
  }
}
```

---

### Mission Status

Get current mission status.

```
GET /api/mission
```

**Response:**
```json
{
  "state": "SCANNING",
  "running": true,
  "progress": 45.5,
  "current_waypoint": 5,
  "total_waypoints": 12,
  "images_captured": 150,
  "detections": 23,
  "active_tracks": 5,
  "class_counts": {
    "sheep": 18,
    "cow": 5
  },
  "elapsed_seconds": 245.6
}
```

---

### Start Mission

Start the survey mission.

```
POST /api/mission/start
```

**Optional Request Body:**
```json
{
  "waypoints": [
    {"lat": -35.363, "lon": 149.165, "alt": 30},
    {"lat": -35.364, "lon": 149.166, "alt": 30}
  ]
}
```

**Response:**
```json
{
  "success": true,
  "state": "INITIALIZING"
}
```

---

### Stop Mission

Stop the current mission.

```
POST /api/mission/stop
```

**Response:**
```json
{
  "success": true,
  "state": "IDLE"
}
```

---

### Pause Mission

Pause the current mission.

```
POST /api/mission/pause
```

**Response:**
```json
{
  "success": true,
  "state": "PAUSED"
}
```

---

### Resume Mission

Resume a paused mission.

```
POST /api/mission/resume
```

**Response:**
```json
{
  "success": true,
  "state": "NAVIGATING"
}
```

---

### Mission Result

Get the result of a completed mission.

```
GET /api/mission/result
```

**Response:**
```json
{
  "success": true,
  "total_detections": 45,
  "class_counts": {
    "sheep": 38,
    "cow": 7
  },
  "waypoints_visited": 12,
  "total_waypoints": 12,
  "duration_seconds": 485.3,
  "images_captured": 240,
  "error_message": ""
}
```

---

### Get Detections

Get current detection counts and tracked objects.

```
GET /api/detections
```

**Response:**
```json
{
  "total_count": 45,
  "active_count": 5,
  "class_counts": {
    "sheep": 38,
    "cow": 7
  },
  "frame_count": 1200,
  "active_objects": [
    {
      "object_id": 42,
      "class_id": 18,
      "class_name": "sheep",
      "centroid": [320, 240],
      "bbox": [280, 200, 360, 280],
      "confidence": 0.92,
      "frames_tracked": 15,
      "age_seconds": 2.5
    }
  ]
}
```

---

### Reset Detections

Reset all detection counts.

```
POST /api/detections/reset
```

**Response:**
```json
{
  "success": true,
  "message": "Detection counts reset"
}
```

---

### Get Geofence

Get the current geofence configuration.

```
GET /api/geofence
```

**Response:**
```json
{
  "enabled": true,
  "type": "POLYGON",
  "points": [
    {"lat": -35.360, "lon": 149.160},
    {"lat": -35.360, "lon": 149.170},
    {"lat": -35.370, "lon": 149.170},
    {"lat": -35.370, "lon": 149.160}
  ]
}
```

---

### Download Geofence

Download geofence from flight controller.

```
POST /api/geofence/download
```

**Response:**
```json
{
  "success": true,
  "points": 4
}
```

---

### Generate Survey Waypoints

Generate survey waypoints from geofence.

```
POST /api/geofence/survey
```

**Request Body:**
```json
{
  "spacing_m": 50.0,
  "overlap_percent": 20.0
}
```

**Response:**
```json
{
  "success": true,
  "waypoints": 24,
  "waypoint_list": [
    {"lat": -35.361, "lon": 149.161, "alt": 30.0},
    {"lat": -35.361, "lon": 149.162, "alt": 30.0}
  ]
}
```

---

### Get Configuration

Get current configuration (sensitive data redacted).

```
GET /api/config
```

**Response:**
```json
{
  "general": {
    "log_level": "INFO",
    "simulation_mode": false
  },
  "mavlink": {
    "connection_type": "serial",
    "serial": {
      "port": "/dev/ttyAMA0",
      "baudrate": 57600
    }
  },
  "vision": {
    "detector": {
      "confidence_threshold": 0.5,
      "use_edge_tpu": true
    }
  },
  "api": {
    "auth": {
      "enabled": true,
      "api_key": "***"
    }
  }
}
```

---

## Error Responses

All errors follow this format:

```json
{
  "error": "Error type",
  "message": "Detailed error message"
}
```

### Common Error Codes

| Code | Meaning |
|------|---------|
| 400 | Bad Request - Invalid parameters |
| 401 | Unauthorized - Invalid or missing API key |
| 404 | Not Found - Endpoint doesn't exist |
| 500 | Internal Server Error |
| 503 | Service Unavailable - Component not initialized |

## WebSocket Support (Future)

Real-time telemetry streaming will be available via WebSocket:

```javascript
const ws = new WebSocket('ws://localhost:5000/ws/telemetry');
ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Position:', data.position);
};
```

## Rate Limiting

The API currently has no rate limiting. For production deployments, consider adding a reverse proxy with rate limiting.

## Examples

### Python

```python
import requests

API_URL = "http://localhost:5000"
API_KEY = "your-api-key"

headers = {"X-API-Key": API_KEY}

# Get status
response = requests.get(f"{API_URL}/api/status", headers=headers)
print(response.json())

# Start mission
response = requests.post(f"{API_URL}/api/mission/start", headers=headers)
print(response.json())

# Get detections
response = requests.get(f"{API_URL}/api/detections", headers=headers)
print(f"Total counted: {response.json()['total_count']}")
```

### cURL

```bash
# Get status
curl -H "X-API-Key: your-api-key" http://localhost:5000/api/status

# Start mission
curl -X POST -H "X-API-Key: your-api-key" http://localhost:5000/api/mission/start

# Set mode
curl -X POST -H "X-API-Key: your-api-key" \
     -H "Content-Type: application/json" \
     -d '{"mode": "GUIDED"}' \
     http://localhost:5000/api/vehicle/mode
```

### JavaScript

```javascript
const API_URL = 'http://localhost:5000';
const API_KEY = 'your-api-key';

async function getStatus() {
  const response = await fetch(`${API_URL}/api/status`, {
    headers: { 'X-API-Key': API_KEY }
  });
  return response.json();
}

async function startMission() {
  const response = await fetch(`${API_URL}/api/mission/start`, {
    method: 'POST',
    headers: { 'X-API-Key': API_KEY }
  });
  return response.json();
}
```
