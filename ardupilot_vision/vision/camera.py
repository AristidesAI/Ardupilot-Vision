"""Camera interface for ArduPilot Vision.

Provides camera capture abstraction for different hardware backends:
- AIY Vision Bonnet camera
- PiCamera2 (standard Raspberry Pi camera)
- OpenCV (for testing/simulation)
"""

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image

from ardupilot_vision.utils.logger import LoggerMixin


@dataclass
class CameraConfig:
    """Camera configuration."""

    resolution: Tuple[int, int] = (640, 480)
    framerate: int = 15
    rotation: int = 0  # 0, 90, 180, 270
    format: str = "RGB"
    hflip: bool = False
    vflip: bool = False

    @classmethod
    def from_settings(cls, settings) -> "CameraConfig":
        """Create config from Settings object."""
        camera = settings.get("vision.camera", {})
        resolution = camera.get("resolution", [640, 480])

        return cls(
            resolution=tuple(resolution),
            framerate=camera.get("framerate", 15),
            rotation=camera.get("rotation", 0),
            format=camera.get("capture_format", "RGB"),
        )


class CameraBackend(ABC):
    """Abstract base class for camera backends."""

    @abstractmethod
    def start(self) -> None:
        """Start the camera."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Stop the camera."""
        pass

    @abstractmethod
    def capture(self) -> np.ndarray:
        """Capture a single frame.

        Returns:
            Image as numpy array in RGB format
        """
        pass

    @abstractmethod
    def is_running(self) -> bool:
        """Check if camera is running."""
        pass


class PiCamera2Backend(CameraBackend, LoggerMixin):
    """Camera backend using picamera2 (Raspberry Pi Camera)."""

    def __init__(self, config: CameraConfig):
        self.config = config
        self._camera = None
        self._running = False

    def start(self) -> None:
        try:
            from picamera2 import Picamera2

            self._camera = Picamera2()

            # Configure camera
            camera_config = self._camera.create_still_configuration(
                main={"size": self.config.resolution, "format": "RGB888"},
            )
            self._camera.configure(camera_config)

            # Apply rotation if needed
            if self.config.rotation:
                # picamera2 handles rotation via transform
                pass

            self._camera.start()
            self._running = True
            self.logger.info("PiCamera2 started")

        except ImportError:
            raise RuntimeError("picamera2 not available - install with: pip install picamera2")
        except Exception as e:
            raise RuntimeError(f"Failed to start camera: {e}")

    def stop(self) -> None:
        if self._camera:
            self._camera.stop()
            self._camera.close()
            self._camera = None
        self._running = False
        self.logger.info("PiCamera2 stopped")

    def capture(self) -> np.ndarray:
        if not self._running or not self._camera:
            raise RuntimeError("Camera not running")

        frame = self._camera.capture_array()

        # Apply rotation if needed
        if self.config.rotation == 90:
            frame = np.rot90(frame, k=1)
        elif self.config.rotation == 180:
            frame = np.rot90(frame, k=2)
        elif self.config.rotation == 270:
            frame = np.rot90(frame, k=3)

        return frame

    def is_running(self) -> bool:
        return self._running


class AIYVisionBackend(CameraBackend, LoggerMixin):
    """Camera backend using AIY Vision Kit."""

    def __init__(self, config: CameraConfig):
        self.config = config
        self._running = False

    def start(self) -> None:
        try:
            # AIY Vision Kit uses a different camera interface
            from aiy.vision.inference import CameraInference
            from aiy.vision.models import face_detection

            # Note: AIY Vision Kit camera is managed by the inference engine
            self._running = True
            self.logger.info("AIY Vision camera ready")

        except ImportError:
            raise RuntimeError("AIY Vision Kit not available")
        except Exception as e:
            raise RuntimeError(f"Failed to start AIY camera: {e}")

    def stop(self) -> None:
        self._running = False
        self.logger.info("AIY Vision camera stopped")

    def capture(self) -> np.ndarray:
        if not self._running:
            raise RuntimeError("Camera not running")

        try:
            from picamera2 import Picamera2

            # AIY Vision uses standard pi camera under the hood
            with Picamera2() as camera:
                camera.start()
                frame = camera.capture_array()
                camera.stop()

            return frame

        except Exception as e:
            raise RuntimeError(f"AIY capture failed: {e}")

    def is_running(self) -> bool:
        return self._running


class OpenCVBackend(CameraBackend, LoggerMixin):
    """Camera backend using OpenCV (for testing/simulation)."""

    def __init__(self, config: CameraConfig, device_id: int = 0):
        self.config = config
        self.device_id = device_id
        self._cap = None
        self._running = False

    def start(self) -> None:
        try:
            import cv2

            self._cap = cv2.VideoCapture(self.device_id)
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.resolution[0])
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.resolution[1])
            self._cap.set(cv2.CAP_PROP_FPS, self.config.framerate)

            if not self._cap.isOpened():
                raise RuntimeError("Failed to open camera")

            self._running = True
            self.logger.info(f"OpenCV camera {self.device_id} started")

        except ImportError:
            raise RuntimeError("OpenCV not available - install with: pip install opencv-python")
        except Exception as e:
            raise RuntimeError(f"Failed to start camera: {e}")

    def stop(self) -> None:
        if self._cap:
            self._cap.release()
            self._cap = None
        self._running = False
        self.logger.info("OpenCV camera stopped")

    def capture(self) -> np.ndarray:
        if not self._running or not self._cap:
            raise RuntimeError("Camera not running")

        import cv2

        ret, frame = self._cap.read()
        if not ret:
            raise RuntimeError("Failed to capture frame")

        # Convert BGR to RGB
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Apply rotation if needed
        if self.config.rotation == 90:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif self.config.rotation == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif self.config.rotation == 270:
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)

        return frame

    def is_running(self) -> bool:
        return self._running


class SimulatedBackend(CameraBackend, LoggerMixin):
    """Simulated camera for testing without hardware."""

    def __init__(self, config: CameraConfig, test_images_dir: Optional[str] = None):
        self.config = config
        self.test_images_dir = Path(test_images_dir) if test_images_dir else None
        self._running = False
        self._frame_count = 0
        self._test_images: list[np.ndarray] = []

    def start(self) -> None:
        # Load test images if available
        if self.test_images_dir and self.test_images_dir.exists():
            for img_path in sorted(self.test_images_dir.glob("*.jpg")):
                img = Image.open(img_path)
                img = img.resize(self.config.resolution)
                self._test_images.append(np.array(img))
            self.logger.info(f"Loaded {len(self._test_images)} test images")

        self._running = True
        self.logger.info("Simulated camera started")

    def stop(self) -> None:
        self._running = False
        self._test_images = []
        self.logger.info("Simulated camera stopped")

    def capture(self) -> np.ndarray:
        if not self._running:
            raise RuntimeError("Camera not running")

        self._frame_count += 1

        # Return test image if available
        if self._test_images:
            idx = (self._frame_count - 1) % len(self._test_images)
            return self._test_images[idx].copy()

        # Generate synthetic frame
        frame = np.zeros(
            (self.config.resolution[1], self.config.resolution[0], 3),
            dtype=np.uint8,
        )

        # Add some pattern for visibility
        frame[::20, :] = [50, 50, 50]
        frame[:, ::20] = [50, 50, 50]

        # Add frame counter text (simple pattern)
        x = (self._frame_count * 10) % self.config.resolution[0]
        y = self.config.resolution[1] // 2
        frame[y - 10 : y + 10, x : x + 20] = [255, 255, 255]

        return frame

    def is_running(self) -> bool:
        return self._running


class Camera(LoggerMixin):
    """High-level camera interface.

    Automatically selects the best available backend based on hardware.

    Example:
        camera = Camera(config)
        camera.start()

        frame = camera.capture()
        # Process frame...

        camera.stop()
    """

    def __init__(
        self,
        config: Optional[CameraConfig] = None,
        backend: Optional[str] = None,
        simulation_mode: bool = False,
    ):
        """Initialize camera.

        Args:
            config: Camera configuration
            backend: Force specific backend ('picamera2', 'aiy', 'opencv', 'simulated')
            simulation_mode: If True, use simulated backend
        """
        self.config = config or CameraConfig()
        self._backend: Optional[CameraBackend] = None
        self._last_capture_time: float = 0
        self._capture_count: int = 0

        # Select backend
        if simulation_mode:
            self._backend = SimulatedBackend(self.config)
        elif backend:
            self._backend = self._create_backend(backend)
        else:
            self._backend = self._auto_select_backend()

    def _create_backend(self, backend: str) -> CameraBackend:
        """Create a specific camera backend."""
        backends = {
            "picamera2": lambda: PiCamera2Backend(self.config),
            "aiy": lambda: AIYVisionBackend(self.config),
            "opencv": lambda: OpenCVBackend(self.config),
            "simulated": lambda: SimulatedBackend(self.config),
        }

        if backend not in backends:
            raise ValueError(f"Unknown backend: {backend}")

        return backends[backend]()

    def _auto_select_backend(self) -> CameraBackend:
        """Automatically select best available backend."""
        # Try backends in order of preference
        backends_to_try = [
            ("picamera2", PiCamera2Backend),
            ("opencv", OpenCVBackend),
            ("simulated", SimulatedBackend),
        ]

        for name, backend_class in backends_to_try:
            try:
                backend = backend_class(self.config)
                self.logger.info(f"Selected {name} backend")
                return backend
            except Exception as e:
                self.logger.debug(f"Backend {name} not available: {e}")
                continue

        # Fallback to simulated
        self.logger.warning("No camera backend available, using simulated")
        return SimulatedBackend(self.config)

    def start(self) -> None:
        """Start the camera."""
        if self._backend:
            self._backend.start()

    def stop(self) -> None:
        """Stop the camera."""
        if self._backend:
            self._backend.stop()

    def capture(self) -> np.ndarray:
        """Capture a single frame.

        Returns:
            Image as numpy array in RGB format
        """
        if not self._backend:
            raise RuntimeError("No camera backend configured")

        frame = self._backend.capture()
        self._last_capture_time = time.time()
        self._capture_count += 1

        return frame

    def capture_pil(self) -> Image.Image:
        """Capture a single frame as PIL Image.

        Returns:
            PIL Image in RGB format
        """
        frame = self.capture()
        return Image.fromarray(frame)

    def save_capture(self, path: str) -> str:
        """Capture and save an image to file.

        Args:
            path: Output file path

        Returns:
            Path to saved file
        """
        frame = self.capture()
        img = Image.fromarray(frame)
        img.save(path)
        self.logger.info(f"Saved capture to {path}")
        return path

    @property
    def is_running(self) -> bool:
        """Check if camera is running."""
        return self._backend is not None and self._backend.is_running()

    @property
    def capture_count(self) -> int:
        """Get total number of captures."""
        return self._capture_count

    @property
    def last_capture_time(self) -> float:
        """Get timestamp of last capture."""
        return self._last_capture_time
