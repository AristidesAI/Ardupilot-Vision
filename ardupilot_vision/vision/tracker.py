"""Object tracking across video frames.

Provides simple centroid-based tracking for counting objects
and maintaining identity across frames.
"""

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from ardupilot_vision.vision.detector import Detection
from ardupilot_vision.utils.logger import LoggerMixin


@dataclass
class TrackedObject:
    """Represents a tracked object across frames."""

    object_id: int
    class_id: int
    class_name: str
    centroid: tuple[int, int]
    bbox: tuple[int, int, int, int]
    confidence: float
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    frames_tracked: int = 1
    disappeared_frames: int = 0

    @property
    def age_seconds(self) -> float:
        """Get time since first detection."""
        return self.last_seen - self.first_seen

    @property
    def is_stable(self) -> bool:
        """Check if object has been tracked for multiple frames."""
        return self.frames_tracked >= 3

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "object_id": self.object_id,
            "class_id": self.class_id,
            "class_name": self.class_name,
            "centroid": self.centroid,
            "bbox": list(self.bbox),
            "confidence": self.confidence,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "frames_tracked": self.frames_tracked,
            "age_seconds": self.age_seconds,
        }


@dataclass
class TrackerConfig:
    """Object tracker configuration."""

    max_disappeared_frames: int = 30
    max_distance_threshold: int = 50  # pixels
    enable_counting: bool = True
    count_min_frames: int = 3  # Minimum frames to count as valid

    @classmethod
    def from_settings(cls, settings) -> "TrackerConfig":
        """Create config from Settings object."""
        tracker = settings.get("vision.tracker", {})

        return cls(
            max_disappeared_frames=tracker.get("max_disappeared_frames", 30),
            max_distance_threshold=tracker.get("max_distance_threshold", 50),
            enable_counting=tracker.get("enable_counting", True),
        )


class ObjectTracker(LoggerMixin):
    """Simple centroid-based object tracker.

    Tracks objects across video frames using centroid distance matching.
    Provides counting functionality for objects that persist across frames.

    Example:
        tracker = ObjectTracker(config)

        for frame in video_frames:
            detections = detector.detect(frame)
            tracked = tracker.update(detections)

            for obj in tracked:
                print(f"Object {obj.object_id}: {obj.class_name}")

        print(f"Total counted: {tracker.total_count}")
    """

    def __init__(self, config: Optional[TrackerConfig] = None):
        """Initialize tracker.

        Args:
            config: Tracker configuration
        """
        self.config = config or TrackerConfig()

        # Active tracked objects
        self._objects: OrderedDict[int, TrackedObject] = OrderedDict()

        # Object ID counter
        self._next_object_id = 0

        # Counting statistics
        self._total_count = 0
        self._class_counts: dict[str, int] = {}
        self._counted_ids: set[int] = set()

        # Performance tracking
        self._frame_count = 0

    def update(self, detections: list[Detection]) -> list[TrackedObject]:
        """Update tracker with new detections.

        Args:
            detections: List of detections from current frame

        Returns:
            List of currently tracked objects
        """
        self._frame_count += 1

        # If no detections, increment disappeared counter for all objects
        if not detections:
            self._mark_all_disappeared()
            return list(self._objects.values())

        # Get centroids from detections
        input_centroids = np.array([d.center for d in detections])

        # If no existing objects, register all detections
        if not self._objects:
            for det in detections:
                self._register(det)
            return list(self._objects.values())

        # Get existing object centroids
        object_ids = list(self._objects.keys())
        object_centroids = np.array([
            self._objects[oid].centroid for oid in object_ids
        ])

        # Compute distance matrix
        distances = self._compute_distances(object_centroids, input_centroids)

        # Match objects to detections using Hungarian algorithm (simplified)
        rows, cols = self._match_objects(distances)

        # Track which have been updated
        used_rows = set()
        used_cols = set()

        # Update matched objects
        for row, col in zip(rows, cols):
            if distances[row, col] <= self.config.max_distance_threshold:
                object_id = object_ids[row]
                self._update_object(object_id, detections[col])
                used_rows.add(row)
                used_cols.add(col)

        # Handle unmatched existing objects (disappeared)
        for row in range(len(object_ids)):
            if row not in used_rows:
                object_id = object_ids[row]
                self._mark_disappeared(object_id)

        # Handle unmatched detections (new objects)
        for col in range(len(detections)):
            if col not in used_cols:
                self._register(detections[col])

        return list(self._objects.values())

    def _compute_distances(
        self, centroids_a: np.ndarray, centroids_b: np.ndarray
    ) -> np.ndarray:
        """Compute Euclidean distance matrix between two sets of centroids."""
        # Expand dimensions for broadcasting
        a = centroids_a[:, np.newaxis, :]  # (N, 1, 2)
        b = centroids_b[np.newaxis, :, :]  # (1, M, 2)

        # Compute distances
        distances = np.sqrt(np.sum((a - b) ** 2, axis=2))  # (N, M)

        return distances

    def _match_objects(
        self, distances: np.ndarray
    ) -> tuple[list[int], list[int]]:
        """Match existing objects to new detections.

        Uses a greedy algorithm for simplicity. For better results,
        consider using scipy.optimize.linear_sum_assignment.
        """
        rows = []
        cols = []

        # Create a copy to mark used entries
        dist_copy = distances.copy()

        # Greedy matching: always pick the minimum distance
        num_matches = min(distances.shape)

        for _ in range(num_matches):
            # Find minimum distance
            min_idx = np.unravel_index(np.argmin(dist_copy), dist_copy.shape)
            row, col = min_idx

            if dist_copy[row, col] > self.config.max_distance_threshold * 2:
                break

            rows.append(row)
            cols.append(col)

            # Mark row and column as used
            dist_copy[row, :] = float("inf")
            dist_copy[:, col] = float("inf")

        return rows, cols

    def _register(self, detection: Detection) -> int:
        """Register a new object.

        Args:
            detection: Detection to register

        Returns:
            New object ID
        """
        object_id = self._next_object_id
        self._next_object_id += 1

        self._objects[object_id] = TrackedObject(
            object_id=object_id,
            class_id=detection.class_id,
            class_name=detection.class_name,
            centroid=detection.center,
            bbox=detection.bbox,
            confidence=detection.confidence,
        )

        self.logger.debug(f"Registered new object {object_id}: {detection.class_name}")
        return object_id

    def _update_object(self, object_id: int, detection: Detection) -> None:
        """Update an existing object with new detection."""
        obj = self._objects[object_id]
        obj.centroid = detection.center
        obj.bbox = detection.bbox
        obj.confidence = detection.confidence
        obj.last_seen = time.time()
        obj.frames_tracked += 1
        obj.disappeared_frames = 0

        # Update counting if enabled
        if self.config.enable_counting:
            self._update_count(obj)

    def _update_count(self, obj: TrackedObject) -> None:
        """Update counting statistics for an object."""
        # Only count if object has been tracked for minimum frames
        if obj.frames_tracked < self.config.count_min_frames:
            return

        # Only count each object once
        if obj.object_id in self._counted_ids:
            return

        self._counted_ids.add(obj.object_id)
        self._total_count += 1

        # Update class counts
        class_name = obj.class_name
        self._class_counts[class_name] = self._class_counts.get(class_name, 0) + 1

        self.logger.info(
            f"Counted object {obj.object_id}: {class_name} "
            f"(total: {self._total_count})"
        )

    def _mark_disappeared(self, object_id: int) -> None:
        """Mark an object as disappeared for one frame."""
        if object_id not in self._objects:
            return

        self._objects[object_id].disappeared_frames += 1

        # Remove if disappeared for too long
        if self._objects[object_id].disappeared_frames > self.config.max_disappeared_frames:
            self._deregister(object_id)

    def _mark_all_disappeared(self) -> None:
        """Mark all objects as disappeared."""
        for object_id in list(self._objects.keys()):
            self._mark_disappeared(object_id)

    def _deregister(self, object_id: int) -> None:
        """Remove an object from tracking."""
        if object_id in self._objects:
            obj = self._objects[object_id]
            self.logger.debug(
                f"Deregistered object {object_id}: {obj.class_name} "
                f"(tracked {obj.frames_tracked} frames)"
            )
            del self._objects[object_id]

    def reset(self) -> None:
        """Reset tracker state."""
        self._objects.clear()
        self._next_object_id = 0
        self._total_count = 0
        self._class_counts.clear()
        self._counted_ids.clear()
        self._frame_count = 0
        self.logger.info("Tracker reset")

    def get_object(self, object_id: int) -> Optional[TrackedObject]:
        """Get a specific tracked object by ID."""
        return self._objects.get(object_id)

    def get_objects_by_class(self, class_name: str) -> list[TrackedObject]:
        """Get all tracked objects of a specific class."""
        return [
            obj for obj in self._objects.values()
            if obj.class_name == class_name
        ]

    @property
    def active_objects(self) -> list[TrackedObject]:
        """Get list of currently tracked objects."""
        return list(self._objects.values())

    @property
    def stable_objects(self) -> list[TrackedObject]:
        """Get objects that have been tracked for multiple frames."""
        return [obj for obj in self._objects.values() if obj.is_stable]

    @property
    def total_count(self) -> int:
        """Get total count of unique objects seen."""
        return self._total_count

    @property
    def class_counts(self) -> dict[str, int]:
        """Get counts by class."""
        return self._class_counts.copy()

    @property
    def active_count(self) -> int:
        """Get number of currently tracked objects."""
        return len(self._objects)

    @property
    def frame_count(self) -> int:
        """Get number of frames processed."""
        return self._frame_count

    def get_summary(self) -> dict:
        """Get tracking summary."""
        return {
            "total_count": self._total_count,
            "active_count": len(self._objects),
            "class_counts": self._class_counts.copy(),
            "frame_count": self._frame_count,
            "active_objects": [obj.to_dict() for obj in self._objects.values()],
        }
