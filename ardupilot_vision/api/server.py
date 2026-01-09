"""Flask REST API server for ArduPilot Vision.

Provides HTTP endpoints for monitoring and controlling the vision system.
"""

import threading
from functools import wraps
from typing import Optional

from flask import Flask, jsonify, request

from ardupilot_vision.config.settings import Settings
from ardupilot_vision.utils.logger import get_logger


logger = get_logger("api")


def create_app(
    settings: Optional[Settings] = None,
    mission_controller=None,
    mavlink_connection=None,
    detector=None,
    tracker=None,
) -> Flask:
    """Create and configure the Flask application.

    Args:
        settings: Application settings
        mission_controller: Mission controller instance
        mavlink_connection: MAVLink connection instance
        detector: Object detector instance
        tracker: Object tracker instance

    Returns:
        Configured Flask application
    """
    app = Flask(__name__)

    # Store instances in app context
    app.settings = settings
    app.mission_controller = mission_controller
    app.mavlink = mavlink_connection
    app.detector = detector
    app.tracker = tracker

    # Configure from settings
    if settings:
        api_config = settings.api
        app.config["DEBUG"] = api_config.get("debug", False)

        # API key authentication
        if api_config.get("auth", {}).get("enabled", False):
            app.config["API_KEY"] = api_config["auth"].get("api_key", "")

    # Register routes
    from ardupilot_vision.api.routes import register_routes
    register_routes(app)

    return app


def require_api_key(f):
    """Decorator to require API key authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        from flask import current_app

        api_key = current_app.config.get("API_KEY")
        if not api_key:
            # No API key configured, allow access
            return f(*args, **kwargs)

        # Check header
        provided_key = request.headers.get("X-API-Key")
        if not provided_key:
            # Check query parameter
            provided_key = request.args.get("api_key")

        if provided_key != api_key:
            return jsonify({"error": "Unauthorized", "message": "Invalid API key"}), 401

        return f(*args, **kwargs)

    return decorated


class APIServer:
    """Wrapper for running the Flask API server.

    Provides methods for starting/stopping the server in a background thread.

    Example:
        server = APIServer(settings, mission_controller)
        server.start()

        # ... application running ...

        server.stop()
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        mission_controller=None,
        mavlink_connection=None,
        detector=None,
        tracker=None,
    ):
        """Initialize API server.

        Args:
            settings: Application settings
            mission_controller: Mission controller instance
            mavlink_connection: MAVLink connection instance
            detector: Object detector instance
            tracker: Object tracker instance
        """
        self.settings = settings or Settings()
        self.mission_controller = mission_controller
        self.mavlink = mavlink_connection
        self.detector = detector
        self.tracker = tracker

        self.app: Optional[Flask] = None
        self._server_thread: Optional[threading.Thread] = None
        self._running = False

        # Server configuration
        api_config = self.settings.api if settings else {}
        self.host = api_config.get("host", "0.0.0.0")
        self.port = api_config.get("port", 5000)

    def start(self) -> None:
        """Start the API server in a background thread."""
        if self._running:
            logger.warning("API server already running")
            return

        # Create app
        self.app = create_app(
            settings=self.settings,
            mission_controller=self.mission_controller,
            mavlink_connection=self.mavlink,
            detector=self.detector,
            tracker=self.tracker,
        )

        # Start server thread
        self._running = True
        self._server_thread = threading.Thread(
            target=self._run_server,
            daemon=True,
        )
        self._server_thread.start()

        logger.info(f"API server started on http://{self.host}:{self.port}")

    def _run_server(self) -> None:
        """Run the Flask server."""
        try:
            # Use Werkzeug's simple server
            from werkzeug.serving import make_server

            self._server = make_server(
                self.host,
                self.port,
                self.app,
                threaded=True,
            )
            self._server.serve_forever()

        except Exception as e:
            logger.error(f"API server error: {e}")
            self._running = False

    def stop(self) -> None:
        """Stop the API server."""
        if not self._running:
            return

        self._running = False

        if hasattr(self, "_server"):
            self._server.shutdown()

        if self._server_thread:
            self._server_thread.join(timeout=5.0)
            self._server_thread = None

        logger.info("API server stopped")

    @property
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running

    def update_components(
        self,
        mission_controller=None,
        mavlink_connection=None,
        detector=None,
        tracker=None,
    ) -> None:
        """Update component references.

        Useful when components are initialized after the server starts.
        """
        if self.app:
            if mission_controller:
                self.app.mission_controller = mission_controller
            if mavlink_connection:
                self.app.mavlink = mavlink_connection
            if detector:
                self.app.detector = detector
            if tracker:
                self.app.tracker = tracker
