"""Object detection using TensorFlow Lite with Edge TPU support.

Provides YOLO/SSD object detection optimized for the AIY Vision Bonnet.
"""

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from ardupilot_vision.utils.logger import LoggerMixin


@dataclass
class Detection:
    """Represents a detected object."""

    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[int, int, int, int]  # (x1, y1, x2, y2) in pixels

    @property
    def center(self) -> tuple[int, int]:
        """Get center point of bounding box."""
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    @property
    def area(self) -> int:
        """Get area of bounding box in pixels."""
        x1, y1, x2, y2 = self.bbox
        return (x2 - x1) * (y2 - y1)

    @property
    def width(self) -> int:
        """Get width of bounding box."""
        return self.bbox[2] - self.bbox[0]

    @property
    def height(self) -> int:
        """Get height of bounding box."""
        return self.bbox[3] - self.bbox[1]

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "class_id": self.class_id,
            "class_name": self.class_name,
            "confidence": self.confidence,
            "bbox": list(self.bbox),
            "center": self.center,
            "area": self.area,
        }


@dataclass
class DetectorConfig:
    """Object detector configuration."""

    model_path: str = ""
    labels_path: str = ""
    confidence_threshold: float = 0.5
    use_edge_tpu: bool = True
    target_classes: list[int] = field(default_factory=list)
    input_size: tuple[int, int] = (300, 300)  # Model input size

    @classmethod
    def from_settings(cls, settings) -> "DetectorConfig":
        """Create config from Settings object."""
        detector = settings.get("vision.detector", {})

        return cls(
            model_path=detector.get("model_path", ""),
            labels_path=detector.get("labels_path", ""),
            confidence_threshold=detector.get("confidence_threshold", 0.5),
            use_edge_tpu=detector.get("use_edge_tpu", True),
            target_classes=detector.get("target_classes", []),
        )


# COCO class labels (80 classes)
COCO_LABELS = {
    0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 4: "airplane",
    5: "bus", 6: "train", 7: "truck", 8: "boat", 9: "traffic light",
    10: "fire hydrant", 11: "stop sign", 12: "parking meter", 13: "bench",
    14: "bird", 15: "cat", 16: "dog", 17: "horse", 18: "sheep",
    19: "cow", 20: "elephant", 21: "bear", 22: "zebra", 23: "giraffe",
    24: "backpack", 25: "umbrella", 26: "handbag", 27: "tie", 28: "suitcase",
    29: "frisbee", 30: "skis", 31: "snowboard", 32: "sports ball", 33: "kite",
    34: "baseball bat", 35: "baseball glove", 36: "skateboard", 37: "surfboard",
    38: "tennis racket", 39: "bottle", 40: "wine glass", 41: "cup", 42: "fork",
    43: "knife", 44: "spoon", 45: "bowl", 46: "banana", 47: "apple",
    48: "sandwich", 49: "orange", 50: "broccoli", 51: "carrot", 52: "hot dog",
    53: "pizza", 54: "donut", 55: "cake", 56: "chair", 57: "couch",
    58: "potted plant", 59: "bed", 60: "dining table", 61: "toilet", 62: "tv",
    63: "laptop", 64: "mouse", 65: "remote", 66: "keyboard", 67: "cell phone",
    68: "microwave", 69: "oven", 70: "toaster", 71: "sink", 72: "refrigerator",
    73: "book", 74: "clock", 75: "vase", 76: "scissors", 77: "teddy bear",
    78: "hair drier", 79: "toothbrush",
}


class ObjectDetector(LoggerMixin):
    """TensorFlow Lite object detector with Edge TPU support.

    Provides YOLO/SSD-style object detection optimized for embedded hardware.

    Example:
        detector = ObjectDetector(config)
        detector.load_model()

        frame = camera.capture()
        detections = detector.detect(frame)

        for det in detections:
            print(f"{det.class_name}: {det.confidence:.2f}")
    """

    def __init__(self, config: Optional[DetectorConfig] = None):
        """Initialize detector.

        Args:
            config: Detector configuration
        """
        self.config = config or DetectorConfig()
        self._interpreter = None
        self._labels: dict[int, str] = {}
        self._input_details = None
        self._output_details = None
        self._model_loaded = False

        # Performance stats
        self._inference_count = 0
        self._total_inference_time = 0.0

    def load_model(self) -> bool:
        """Load the TFLite model.

        Returns:
            True if model loaded successfully
        """
        try:
            # Try to import TFLite runtime
            try:
                from tflite_runtime.interpreter import Interpreter
                if self.config.use_edge_tpu:
                    try:
                        from tflite_runtime.interpreter import load_delegate
                        edge_tpu_delegate = load_delegate("libedgetpu.so.1")
                    except (ImportError, ValueError):
                        self.logger.warning("Edge TPU delegate not available, using CPU")
                        edge_tpu_delegate = None
                else:
                    edge_tpu_delegate = None
            except ImportError:
                # Fallback to full TensorFlow
                import tensorflow as tf
                Interpreter = tf.lite.Interpreter
                edge_tpu_delegate = None
                self.logger.info("Using TensorFlow Lite (full TF)")

            # Load model
            model_path = self.config.model_path
            if not model_path or not Path(model_path).exists():
                self.logger.warning("Model path not found, using dummy detector")
                self._model_loaded = False
                return False

            if edge_tpu_delegate:
                self._interpreter = Interpreter(
                    model_path=model_path,
                    experimental_delegates=[edge_tpu_delegate],
                )
                self.logger.info("Loaded model with Edge TPU acceleration")
            else:
                self._interpreter = Interpreter(model_path=model_path)
                self.logger.info("Loaded model for CPU inference")

            self._interpreter.allocate_tensors()
            self._input_details = self._interpreter.get_input_details()
            self._output_details = self._interpreter.get_output_details()

            # Get input size from model
            input_shape = self._input_details[0]["shape"]
            self.config.input_size = (input_shape[1], input_shape[2])

            # Load labels
            self._load_labels()

            self._model_loaded = True
            self.logger.info(
                f"Model loaded: input size {self.config.input_size}, "
                f"{len(self._labels)} labels"
            )
            return True

        except Exception as e:
            self.logger.error(f"Failed to load model: {e}")
            return False

    def _load_labels(self) -> None:
        """Load class labels from file or use defaults."""
        labels_path = self.config.labels_path

        if labels_path and Path(labels_path).exists():
            with open(labels_path, "r") as f:
                for idx, line in enumerate(f):
                    label = line.strip()
                    if label:
                        self._labels[idx] = label
            self.logger.info(f"Loaded {len(self._labels)} labels from file")
        else:
            # Use COCO labels as default
            self._labels = COCO_LABELS.copy()
            self.logger.info("Using default COCO labels")

    def detect(self, image: np.ndarray) -> list[Detection]:
        """Run object detection on an image.

        Args:
            image: Input image as numpy array (RGB format, any size)

        Returns:
            List of Detection objects
        """
        if not self._model_loaded:
            return self._dummy_detect(image)

        start_time = time.time()

        # Preprocess image
        input_tensor = self._preprocess(image)

        # Run inference
        self._interpreter.set_tensor(self._input_details[0]["index"], input_tensor)
        self._interpreter.invoke()

        # Get outputs
        # Standard SSD output format:
        # - boxes: [1, N, 4] - normalized coordinates (ymin, xmin, ymax, xmax)
        # - classes: [1, N] - class indices
        # - scores: [1, N] - confidence scores
        # - count: [1] - number of detections

        boxes = self._interpreter.get_tensor(self._output_details[0]["index"])
        classes = self._interpreter.get_tensor(self._output_details[1]["index"])
        scores = self._interpreter.get_tensor(self._output_details[2]["index"])

        # Handle different output shapes
        if len(self._output_details) > 3:
            count = int(self._interpreter.get_tensor(self._output_details[3]["index"])[0])
        else:
            count = len(scores[0])

        # Convert to detections
        detections = self._postprocess(
            boxes[0], classes[0], scores[0], count, image.shape
        )

        # Update stats
        inference_time = time.time() - start_time
        self._inference_count += 1
        self._total_inference_time += inference_time

        if self._inference_count % 100 == 0:
            avg_time = self._total_inference_time / self._inference_count
            self.logger.debug(f"Avg inference time: {avg_time*1000:.1f}ms")

        return detections

    def _preprocess(self, image: np.ndarray) -> np.ndarray:
        """Preprocess image for model input.

        Args:
            image: Input image (RGB, any size)

        Returns:
            Preprocessed tensor ready for inference
        """
        # Resize to model input size
        pil_image = Image.fromarray(image)
        pil_image = pil_image.resize(self.config.input_size, Image.BILINEAR)
        input_array = np.array(pil_image)

        # Check input type requirements
        input_dtype = self._input_details[0]["dtype"]

        if input_dtype == np.uint8:
            # Quantized model expects uint8
            input_tensor = input_array.astype(np.uint8)
        else:
            # Float model expects normalized values
            input_tensor = (input_array / 255.0).astype(np.float32)

        # Add batch dimension
        input_tensor = np.expand_dims(input_tensor, axis=0)

        return input_tensor

    def _postprocess(
        self,
        boxes: np.ndarray,
        classes: np.ndarray,
        scores: np.ndarray,
        count: int,
        image_shape: tuple,
    ) -> list[Detection]:
        """Convert model outputs to Detection objects.

        Args:
            boxes: Bounding boxes (N, 4) - normalized coordinates
            classes: Class indices (N,)
            scores: Confidence scores (N,)
            count: Number of valid detections
            image_shape: Original image shape for coordinate scaling

        Returns:
            List of Detection objects
        """
        detections = []
        height, width = image_shape[:2]

        for i in range(min(count, len(scores))):
            score = float(scores[i])

            # Filter by confidence
            if score < self.config.confidence_threshold:
                continue

            class_id = int(classes[i])

            # Filter by target classes if specified
            if self.config.target_classes and class_id not in self.config.target_classes:
                continue

            # Convert normalized coordinates to pixels
            # SSD format: (ymin, xmin, ymax, xmax)
            ymin, xmin, ymax, xmax = boxes[i]
            x1 = int(xmin * width)
            y1 = int(ymin * height)
            x2 = int(xmax * width)
            y2 = int(ymax * height)

            # Clamp to image bounds
            x1 = max(0, min(x1, width - 1))
            y1 = max(0, min(y1, height - 1))
            x2 = max(0, min(x2, width - 1))
            y2 = max(0, min(y2, height - 1))

            # Get class name
            class_name = self._labels.get(class_id, f"class_{class_id}")

            detections.append(
                Detection(
                    class_id=class_id,
                    class_name=class_name,
                    confidence=score,
                    bbox=(x1, y1, x2, y2),
                )
            )

        return detections

    def _dummy_detect(self, image: np.ndarray) -> list[Detection]:
        """Dummy detection for testing without a model.

        Returns random detections for testing purposes.
        """
        import random

        detections = []
        height, width = image.shape[:2]

        # Generate 0-3 random detections
        for _ in range(random.randint(0, 3)):
            x1 = random.randint(0, width - 100)
            y1 = random.randint(0, height - 100)
            x2 = x1 + random.randint(50, 100)
            y2 = y1 + random.randint(50, 100)

            class_id = random.choice([0, 18, 19])  # person, sheep, cow
            class_name = COCO_LABELS.get(class_id, "unknown")

            detections.append(
                Detection(
                    class_id=class_id,
                    class_name=class_name,
                    confidence=random.uniform(0.5, 0.99),
                    bbox=(x1, y1, x2, y2),
                )
            )

        return detections

    def detect_pil(self, image: Image.Image) -> list[Detection]:
        """Run detection on a PIL Image.

        Args:
            image: PIL Image in RGB mode

        Returns:
            List of Detection objects
        """
        return self.detect(np.array(image))

    def filter_by_class(
        self, detections: list[Detection], class_ids: list[int]
    ) -> list[Detection]:
        """Filter detections by class ID.

        Args:
            detections: List of detections
            class_ids: Class IDs to keep

        Returns:
            Filtered list of detections
        """
        return [d for d in detections if d.class_id in class_ids]

    def count_by_class(self, detections: list[Detection]) -> dict[str, int]:
        """Count detections by class.

        Args:
            detections: List of detections

        Returns:
            Dictionary mapping class names to counts
        """
        counts: dict[str, int] = {}
        for det in detections:
            counts[det.class_name] = counts.get(det.class_name, 0) + 1
        return counts

    @property
    def is_loaded(self) -> bool:
        """Check if model is loaded."""
        return self._model_loaded

    @property
    def average_inference_time(self) -> float:
        """Get average inference time in seconds."""
        if self._inference_count == 0:
            return 0.0
        return self._total_inference_time / self._inference_count

    @property
    def labels(self) -> dict[int, str]:
        """Get class labels."""
        return self._labels.copy()
