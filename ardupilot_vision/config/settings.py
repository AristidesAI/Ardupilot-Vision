"""Configuration management for ArduPilot Vision.

Loads configuration from YAML files and provides access to settings.
"""

import os
from pathlib import Path
from typing import Any, Optional

import yaml


class Settings:
    """Configuration manager that loads and provides access to settings.

    Settings are loaded from YAML files with the following priority:
    1. User config file (if specified)
    2. config.yaml in current directory
    3. Default config bundled with package

    Example:
        settings = Settings()
        settings.load()
        mavlink_port = settings.get("mavlink.serial.port")
    """

    DEFAULT_CONFIG_PATH = Path(__file__).parent / "default_config.yaml"

    def __init__(self, config_path: Optional[str] = None):
        """Initialize settings manager.

        Args:
            config_path: Optional path to user configuration file.
        """
        self._config: dict = {}
        self._config_path = config_path
        self._loaded = False

    def load(self) -> None:
        """Load configuration from files.

        Loads default config first, then overlays user config if available.
        """
        # Load default configuration
        self._config = self._load_yaml(self.DEFAULT_CONFIG_PATH)

        # Determine user config path
        user_config_path = self._get_user_config_path()

        # Overlay user configuration if exists
        if user_config_path and user_config_path.exists():
            user_config = self._load_yaml(user_config_path)
            self._deep_merge(self._config, user_config)

        # Apply environment variable overrides
        self._apply_env_overrides()

        self._loaded = True

    def _get_user_config_path(self) -> Optional[Path]:
        """Determine the user configuration file path."""
        if self._config_path:
            return Path(self._config_path)

        # Check for config.yaml in current directory
        local_config = Path.cwd() / "config.yaml"
        if local_config.exists():
            return local_config

        # Check for config in home directory
        home_config = Path.home() / ".config" / "ardupilot-vision" / "config.yaml"
        if home_config.exists():
            return home_config

        return None

    @staticmethod
    def _load_yaml(path: Path) -> dict:
        """Load a YAML configuration file."""
        with open(path, "r") as f:
            return yaml.safe_load(f) or {}

    def _deep_merge(self, base: dict, overlay: dict) -> None:
        """Deep merge overlay into base dictionary."""
        for key, value in overlay.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def _apply_env_overrides(self) -> None:
        """Apply environment variable overrides.

        Environment variables are prefixed with ARDUVISION_ and use
        double underscores for nested keys.
        Example: ARDUVISION_MAVLINK__SERIAL__PORT=/dev/ttyUSB0
        """
        prefix = "ARDUVISION_"
        for key, value in os.environ.items():
            if key.startswith(prefix):
                config_key = key[len(prefix):].lower().replace("__", ".")
                self._set_nested(config_key, value)

    def _set_nested(self, key: str, value: str) -> None:
        """Set a nested configuration value using dot notation."""
        keys = key.split(".")
        current = self._config

        for k in keys[:-1]:
            if k not in current:
                current[k] = {}
            current = current[k]

        # Try to preserve type
        final_key = keys[-1]
        if final_key in current:
            original = current[final_key]
            if isinstance(original, bool):
                current[final_key] = value.lower() in ("true", "1", "yes")
            elif isinstance(original, int):
                current[final_key] = int(value)
            elif isinstance(original, float):
                current[final_key] = float(value)
            else:
                current[final_key] = value
        else:
            current[final_key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration value using dot notation.

        Args:
            key: Configuration key using dot notation (e.g., "mavlink.serial.port")
            default: Default value if key is not found

        Returns:
            The configuration value or default if not found.
        """
        if not self._loaded:
            self.load()

        keys = key.split(".")
        current = self._config

        for k in keys:
            if isinstance(current, dict) and k in current:
                current = current[k]
            else:
                return default

        return current

    def get_section(self, section: str) -> dict:
        """Get an entire configuration section.

        Args:
            section: Section name (e.g., "mavlink", "vision")

        Returns:
            Dictionary containing the section's configuration.
        """
        return self.get(section, {})

    @property
    def mavlink(self) -> dict:
        """Get MAVLink configuration section."""
        return self.get_section("mavlink")

    @property
    def vision(self) -> dict:
        """Get vision configuration section."""
        return self.get_section("vision")

    @property
    def mission(self) -> dict:
        """Get mission configuration section."""
        return self.get_section("mission")

    @property
    def api(self) -> dict:
        """Get API configuration section."""
        return self.get_section("api")

    @property
    def is_simulation_mode(self) -> bool:
        """Check if running in simulation mode."""
        return self.get("general.simulation_mode", False)

    @property
    def log_level(self) -> str:
        """Get the configured log level."""
        return self.get("general.log_level", "INFO")

    def to_dict(self) -> dict:
        """Return the full configuration as a dictionary."""
        if not self._loaded:
            self.load()
        return self._config.copy()

    def save(self, path: Optional[str] = None) -> None:
        """Save current configuration to a YAML file.

        Args:
            path: Path to save configuration. If not provided, saves to
                  the user config path or creates a new config.yaml.
        """
        save_path = Path(path) if path else Path.cwd() / "config.yaml"
        with open(save_path, "w") as f:
            yaml.safe_dump(self._config, f, default_flow_style=False)
