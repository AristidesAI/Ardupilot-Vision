"""API routes for ArduPilot Vision.

Defines all REST API endpoints for monitoring and control.
"""

import base64
import io
import time

from flask import Blueprint, jsonify, request, current_app
from PIL import Image

from ardupilot_vision.api.server import require_api_key


def register_routes(app):
    """Register all API routes with the Flask app."""

    # Health check (no auth required)
    @app.route("/health", methods=["GET"])
    def health():
        """Health check endpoint."""
        return jsonify({
            "status": "ok",
            "timestamp": time.time(),
        })

    # System status
    @app.route("/api/status", methods=["GET"])
    @require_api_key
    def system_status():
        """Get overall system status."""
        status = {
            "timestamp": time.time(),
            "components": {},
        }

        # MAVLink status
        if current_app.mavlink:
            state = current_app.mavlink.state
            status["components"]["mavlink"] = {
                "connected": current_app.mavlink.is_connected,
                "armed": state.armed,
                "mode": state.mode,
                "battery": {
                    "voltage": state.battery_voltage,
                    "remaining": state.battery_remaining,
                },
                "gps": {
                    "fix_type": state.gps_fix_type,
                    "satellites": state.gps_satellites,
                },
                "position": {
                    "lat": state.lat,
                    "lon": state.lon,
                    "alt": state.alt,
                },
            }
        else:
            status["components"]["mavlink"] = {"connected": False}

        # Mission status
        if current_app.mission_controller:
            status["components"]["mission"] = current_app.mission_controller.get_status()
        else:
            status["components"]["mission"] = {"state": "NOT_INITIALIZED"}

        # Detector status
        if current_app.detector:
            status["components"]["detector"] = {
                "loaded": current_app.detector.is_loaded,
                "avg_inference_ms": current_app.detector.average_inference_time * 1000,
            }
        else:
            status["components"]["detector"] = {"loaded": False}

        # Tracker status
        if current_app.tracker:
            status["components"]["tracker"] = current_app.tracker.get_summary()
        else:
            status["components"]["tracker"] = {"active": False}

        return jsonify(status)

    # Vehicle endpoints
    @app.route("/api/vehicle", methods=["GET"])
    @require_api_key
    def vehicle_status():
        """Get vehicle telemetry."""
        if not current_app.mavlink:
            return jsonify({"error": "MAVLink not connected"}), 503

        state = current_app.mavlink.state

        return jsonify({
            "connected": current_app.mavlink.is_connected,
            "armed": state.armed,
            "mode": state.mode,
            "position": {
                "lat": state.lat,
                "lon": state.lon,
                "alt": state.alt,
                "relative_alt": state.relative_alt,
            },
            "attitude": {
                "roll": state.roll,
                "pitch": state.pitch,
                "yaw": state.yaw,
            },
            "velocity": {
                "groundspeed": state.groundspeed,
                "airspeed": state.airspeed,
                "vx": state.vx,
                "vy": state.vy,
                "vz": state.vz,
            },
            "battery": {
                "voltage": state.battery_voltage,
                "current": state.battery_current,
                "remaining": state.battery_remaining,
            },
            "gps": {
                "fix_type": state.gps_fix_type,
                "satellites": state.gps_satellites,
            },
            "home": {
                "lat": state.home_lat,
                "lon": state.home_lon,
                "alt": state.home_alt,
            },
        })

    @app.route("/api/vehicle/mode", methods=["POST"])
    @require_api_key
    def set_vehicle_mode():
        """Set vehicle flight mode."""
        if not current_app.mavlink:
            return jsonify({"error": "MAVLink not connected"}), 503

        data = request.get_json()
        mode = data.get("mode")

        if not mode:
            return jsonify({"error": "Mode not specified"}), 400

        success = current_app.mavlink.set_mode(mode)

        return jsonify({
            "success": success,
            "mode": mode,
        })

    @app.route("/api/vehicle/goto", methods=["POST"])
    @require_api_key
    def goto_position():
        """Command vehicle to fly to position."""
        if not current_app.mavlink:
            return jsonify({"error": "MAVLink not connected"}), 503

        data = request.get_json()
        lat = data.get("lat")
        lon = data.get("lon")
        alt = data.get("alt", 30.0)

        if lat is None or lon is None:
            return jsonify({"error": "lat and lon required"}), 400

        success = current_app.mavlink.goto(lat, lon, alt)

        return jsonify({
            "success": success,
            "target": {"lat": lat, "lon": lon, "alt": alt},
        })

    # Mission endpoints
    @app.route("/api/mission", methods=["GET"])
    @require_api_key
    def mission_status():
        """Get current mission status."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        return jsonify(current_app.mission_controller.get_status())

    @app.route("/api/mission/start", methods=["POST"])
    @require_api_key
    def start_mission():
        """Start the mission."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        data = request.get_json() or {}

        # Optionally set waypoints from request
        waypoints = data.get("waypoints")
        if waypoints:
            from ardupilot_vision.utils.geo import GeoPoint
            wp_list = [
                GeoPoint(lat=wp["lat"], lon=wp["lon"], alt=wp.get("alt"))
                for wp in waypoints
            ]
            current_app.mission_controller.set_waypoints(wp_list)

        success = current_app.mission_controller.start()

        return jsonify({
            "success": success,
            "state": current_app.mission_controller.state.name,
        })

    @app.route("/api/mission/stop", methods=["POST"])
    @require_api_key
    def stop_mission():
        """Stop the current mission."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        current_app.mission_controller.stop()

        return jsonify({
            "success": True,
            "state": current_app.mission_controller.state.name,
        })

    @app.route("/api/mission/pause", methods=["POST"])
    @require_api_key
    def pause_mission():
        """Pause the current mission."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        current_app.mission_controller.pause()

        return jsonify({
            "success": True,
            "state": current_app.mission_controller.state.name,
        })

    @app.route("/api/mission/resume", methods=["POST"])
    @require_api_key
    def resume_mission():
        """Resume a paused mission."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        current_app.mission_controller.resume()

        return jsonify({
            "success": True,
            "state": current_app.mission_controller.state.name,
        })

    @app.route("/api/mission/result", methods=["GET"])
    @require_api_key
    def mission_result():
        """Get mission result."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        result = current_app.mission_controller.get_result()
        if result:
            return jsonify(result.to_dict())
        return jsonify({"message": "No result available"})

    # Detection endpoints
    @app.route("/api/detections", methods=["GET"])
    @require_api_key
    def get_detections():
        """Get current detection counts."""
        if not current_app.tracker:
            return jsonify({"error": "Tracker not initialized"}), 503

        return jsonify(current_app.tracker.get_summary())

    @app.route("/api/detections/reset", methods=["POST"])
    @require_api_key
    def reset_detections():
        """Reset detection counts."""
        if not current_app.tracker:
            return jsonify({"error": "Tracker not initialized"}), 503

        current_app.tracker.reset()

        return jsonify({
            "success": True,
            "message": "Detection counts reset",
        })

    # Camera endpoints
    @app.route("/api/camera/capture", methods=["POST"])
    @require_api_key
    def capture_image():
        """Capture an image and optionally run detection."""
        # This would require access to the camera
        # For now, return a placeholder response
        return jsonify({
            "message": "Capture functionality available in full implementation",
            "timestamp": time.time(),
        })

    @app.route("/api/camera/snapshot", methods=["GET"])
    @require_api_key
    def get_snapshot():
        """Get a camera snapshot as base64 encoded image."""
        # This would capture and return an image
        return jsonify({
            "message": "Snapshot functionality available in full implementation",
            "timestamp": time.time(),
        })

    # Configuration endpoints
    @app.route("/api/config", methods=["GET"])
    @require_api_key
    def get_config():
        """Get current configuration."""
        if not current_app.settings:
            return jsonify({"error": "Settings not available"}), 503

        # Return safe subset of config (exclude sensitive data)
        config = current_app.settings.to_dict()

        # Remove sensitive fields
        if "api" in config and "auth" in config["api"]:
            config["api"]["auth"]["api_key"] = "***"

        return jsonify(config)

    @app.route("/api/config", methods=["PUT"])
    @require_api_key
    def update_config():
        """Update configuration (limited fields)."""
        data = request.get_json()

        if not data:
            return jsonify({"error": "No data provided"}), 400

        # Only allow updating certain safe fields
        allowed_fields = [
            "vision.detector.confidence_threshold",
            "vision.detector.target_classes",
            "mission.grid.altitude_meters",
            "mission.grid.speed_mps",
        ]

        updated = []
        for field in allowed_fields:
            if field in data:
                # Would update settings here
                updated.append(field)

        return jsonify({
            "success": True,
            "updated_fields": updated,
        })

    # Geofence endpoints
    @app.route("/api/geofence", methods=["GET"])
    @require_api_key
    def get_geofence():
        """Get current geofence."""
        if not current_app.mavlink:
            return jsonify({"error": "MAVLink not connected"}), 503

        from ardupilot_vision.mavlink.geofence import GeofenceManager
        geofence_mgr = GeofenceManager(current_app.mavlink)

        if geofence_mgr.fence:
            fence = geofence_mgr.fence
            return jsonify({
                "enabled": geofence_mgr.is_fence_enabled,
                "type": fence.fence_type.name,
                "points": [{"lat": p.lat, "lon": p.lon} for p in fence.points],
            })

        return jsonify({"message": "No geofence configured"})

    @app.route("/api/geofence/download", methods=["POST"])
    @require_api_key
    def download_geofence():
        """Download geofence from flight controller."""
        if not current_app.mavlink:
            return jsonify({"error": "MAVLink not connected"}), 503

        from ardupilot_vision.mavlink.geofence import GeofenceManager
        geofence_mgr = GeofenceManager(current_app.mavlink)

        success = geofence_mgr.download_fence()

        if success and geofence_mgr.fence:
            return jsonify({
                "success": True,
                "points": len(geofence_mgr.fence.points),
            })

        return jsonify({
            "success": False,
            "message": "Failed to download geofence",
        })

    @app.route("/api/geofence/survey", methods=["POST"])
    @require_api_key
    def generate_survey():
        """Generate survey waypoints from geofence."""
        if not current_app.mission_controller:
            return jsonify({"error": "Mission controller not initialized"}), 503

        data = request.get_json() or {}
        spacing = data.get("spacing_m", 50.0)
        overlap = data.get("overlap_percent", 20.0)

        waypoints = current_app.mission_controller.generate_survey_waypoints(
            spacing_m=spacing,
            overlap_percent=overlap,
        )

        return jsonify({
            "success": True,
            "waypoints": len(waypoints),
            "waypoint_list": [
                {"lat": wp.lat, "lon": wp.lon, "alt": wp.alt}
                for wp in waypoints
            ],
        })

    # Utility endpoints
    @app.route("/api/logs", methods=["GET"])
    @require_api_key
    def get_logs():
        """Get recent log entries."""
        # Would return recent log entries
        return jsonify({
            "message": "Log retrieval available in full implementation",
        })

    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error"}), 500
