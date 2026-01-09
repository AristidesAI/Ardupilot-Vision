"""Vision task definitions for ArduPilot Vision.

Provides specific task implementations for common vision operations
like object counting, area surveying, and change detection.
"""

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

import numpy as np
from PIL import Image

from ardupilot_vision.vision.detector import Detection, ObjectDetector
from ardupilot_vision.vision.tracker import ObjectTracker
from ardupilot_vision.vision.camera import Camera
from ardupilot_vision.utils.geo import GeoPoint
from ardupilot_vision.utils.logger import LoggerMixin


class TaskStatus(Enum):
    """Task execution status."""

    PENDING = auto()
    RUNNING = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass
class TaskResult:
    """Base result from a vision task."""

    status: TaskStatus
    message: str = ""
    duration_seconds: float = 0.0
    data: dict = field(default_factory=dict)


class VisionTask(ABC, LoggerMixin):
    """Abstract base class for vision tasks.

    Vision tasks are discrete operations that can be executed
    at a specific location or over a period of time.
    """

    def __init__(self, name: str = "vision_task"):
        self.name = name
        self.status = TaskStatus.PENDING
        self._start_time: float = 0
        self._end_time: float = 0

    @abstractmethod
    def execute(
        self,
        camera: Camera,
        detector: ObjectDetector,
        tracker: Optional[ObjectTracker] = None,
    ) -> TaskResult:
        """Execute the vision task.

        Args:
            camera: Camera interface
            detector: Object detector
            tracker: Optional object tracker

        Returns:
            Task result
        """
        pass

    def _start(self) -> None:
        """Mark task as started."""
        self.status = TaskStatus.RUNNING
        self._start_time = time.time()
        self.logger.info(f"Task '{self.name}' started")

    def _complete(self, success: bool = True, message: str = "") -> TaskResult:
        """Mark task as completed and return result."""
        self._end_time = time.time()
        duration = self._end_time - self._start_time

        self.status = TaskStatus.COMPLETED if success else TaskStatus.FAILED

        self.logger.info(
            f"Task '{self.name}' {'completed' if success else 'failed'} "
            f"in {duration:.2f}s"
        )

        return TaskResult(
            status=self.status,
            message=message,
            duration_seconds=duration,
        )


class CountObjectsTask(VisionTask):
    """Task to count objects of specified classes.

    Captures multiple frames and counts unique objects using the tracker.

    Example:
        task = CountObjectsTask(
            target_classes=["sheep", "cow"],
            duration_seconds=10.0,
        )
        result = task.execute(camera, detector, tracker)
        print(f"Counted: {result.data['total_count']}")
    """

    def __init__(
        self,
        target_classes: Optional[list[str]] = None,
        duration_seconds: float = 5.0,
        min_confidence: float = 0.5,
    ):
        """Initialize count task.

        Args:
            target_classes: Class names to count (None = all)
            duration_seconds: How long to scan
            min_confidence: Minimum detection confidence
        """
        super().__init__(name="count_objects")
        self.target_classes = target_classes
        self.duration_seconds = duration_seconds
        self.min_confidence = min_confidence

    def execute(
        self,
        camera: Camera,
        detector: ObjectDetector,
        tracker: Optional[ObjectTracker] = None,
    ) -> TaskResult:
        self._start()

        if tracker is None:
            tracker = ObjectTracker()
            tracker.reset()

        frame_count = 0
        total_detections = 0

        try:
            end_time = time.time() + self.duration_seconds

            while time.time() < end_time:
                # Capture frame
                frame = camera.capture()
                frame_count += 1

                # Detect objects
                detections = detector.detect(frame)

                # Filter by target classes if specified
                if self.target_classes:
                    detections = [
                        d for d in detections
                        if d.class_name in self.target_classes
                    ]

                # Filter by confidence
                detections = [
                    d for d in detections
                    if d.confidence >= self.min_confidence
                ]

                total_detections += len(detections)

                # Update tracker
                tracker.update(detections)

                time.sleep(0.1)  # ~10 FPS

            result = self._complete(success=True)
            result.data = {
                "total_count": tracker.total_count,
                "class_counts": tracker.class_counts,
                "frames_processed": frame_count,
                "raw_detections": total_detections,
            }
            return result

        except Exception as e:
            self.logger.error(f"Count task error: {e}")
            return self._complete(success=False, message=str(e))


class SurveyAreaTask(VisionTask):
    """Task to survey an area and record all detections.

    Moves through waypoints and aggregates detections.

    Example:
        task = SurveyAreaTask(
            waypoints=survey_waypoints,
            scan_time_per_point=3.0,
        )
        result = task.execute(camera, detector, tracker)
    """

    def __init__(
        self,
        waypoints: Optional[list[GeoPoint]] = None,
        scan_time_per_point: float = 3.0,
    ):
        """Initialize survey task.

        Args:
            waypoints: Survey waypoints
            scan_time_per_point: Seconds to scan at each point
        """
        super().__init__(name="survey_area")
        self.waypoints = waypoints or []
        self.scan_time_per_point = scan_time_per_point
        self._detections_by_waypoint: list[list[Detection]] = []

    def execute(
        self,
        camera: Camera,
        detector: ObjectDetector,
        tracker: Optional[ObjectTracker] = None,
    ) -> TaskResult:
        self._start()

        if tracker is None:
            tracker = ObjectTracker()
            tracker.reset()

        self._detections_by_waypoint = []
        total_frames = 0

        try:
            for idx, waypoint in enumerate(self.waypoints):
                self.logger.info(f"Scanning waypoint {idx + 1}/{len(self.waypoints)}")

                waypoint_detections = []
                end_time = time.time() + self.scan_time_per_point

                while time.time() < end_time:
                    frame = camera.capture()
                    total_frames += 1

                    detections = detector.detect(frame)
                    waypoint_detections.extend(detections)

                    tracker.update(detections)
                    time.sleep(0.1)

                self._detections_by_waypoint.append(waypoint_detections)

            result = self._complete(success=True)
            result.data = {
                "waypoints_surveyed": len(self.waypoints),
                "total_count": tracker.total_count,
                "class_counts": tracker.class_counts,
                "frames_processed": total_frames,
                "detections_by_waypoint": [
                    len(dets) for dets in self._detections_by_waypoint
                ],
            }
            return result

        except Exception as e:
            self.logger.error(f"Survey task error: {e}")
            return self._complete(success=False, message=str(e))


class ChangeDetectionTask(VisionTask):
    """Task to detect changes between two images.

    Compares current scene to a baseline and reports differences.

    Example:
        task = ChangeDetectionTask(baseline_image=previous_frame)
        result = task.execute(camera, detector)
        print(f"New objects: {result.data['new_objects']}")
    """

    def __init__(
        self,
        baseline_image: Optional[np.ndarray] = None,
        change_threshold: float = 0.3,
    ):
        """Initialize change detection task.

        Args:
            baseline_image: Reference image to compare against
            change_threshold: Threshold for pixel change detection
        """
        super().__init__(name="change_detection")
        self.baseline_image = baseline_image
        self.change_threshold = change_threshold
        self._baseline_detections: list[Detection] = []

    def set_baseline(
        self,
        image: np.ndarray,
        detections: list[Detection],
    ) -> None:
        """Set baseline image and detections.

        Args:
            image: Baseline image
            detections: Detections from baseline image
        """
        self.baseline_image = image.copy()
        self._baseline_detections = detections.copy()

    def execute(
        self,
        camera: Camera,
        detector: ObjectDetector,
        tracker: Optional[ObjectTracker] = None,
    ) -> TaskResult:
        self._start()

        if self.baseline_image is None:
            # Capture baseline
            self.baseline_image = camera.capture()
            self._baseline_detections = detector.detect(self.baseline_image)
            self.logger.info("Captured baseline image")

            return self._complete(
                success=True,
                message="Baseline captured, run again to compare"
            )

        try:
            # Capture current image
            current_image = camera.capture()
            current_detections = detector.detect(current_image)

            # Compare detections
            new_objects = []
            missing_objects = []

            # Find new objects (in current but not in baseline)
            for curr_det in current_detections:
                is_new = True
                for base_det in self._baseline_detections:
                    if self._detections_overlap(curr_det, base_det):
                        is_new = False
                        break
                if is_new:
                    new_objects.append(curr_det)

            # Find missing objects (in baseline but not in current)
            for base_det in self._baseline_detections:
                is_missing = True
                for curr_det in current_detections:
                    if self._detections_overlap(base_det, curr_det):
                        is_missing = False
                        break
                if is_missing:
                    missing_objects.append(base_det)

            # Calculate pixel-level change
            change_ratio = self._calculate_change_ratio(
                self.baseline_image, current_image
            )

            result = self._complete(success=True)
            result.data = {
                "baseline_objects": len(self._baseline_detections),
                "current_objects": len(current_detections),
                "new_objects": len(new_objects),
                "missing_objects": len(missing_objects),
                "new_object_classes": [d.class_name for d in new_objects],
                "missing_object_classes": [d.class_name for d in missing_objects],
                "pixel_change_ratio": change_ratio,
                "significant_change": change_ratio > self.change_threshold,
            }
            return result

        except Exception as e:
            self.logger.error(f"Change detection error: {e}")
            return self._complete(success=False, message=str(e))

    def _detections_overlap(
        self,
        det1: Detection,
        det2: Detection,
        iou_threshold: float = 0.5,
    ) -> bool:
        """Check if two detections overlap significantly."""
        if det1.class_id != det2.class_id:
            return False

        # Calculate IoU
        x1 = max(det1.bbox[0], det2.bbox[0])
        y1 = max(det1.bbox[1], det2.bbox[1])
        x2 = min(det1.bbox[2], det2.bbox[2])
        y2 = min(det1.bbox[3], det2.bbox[3])

        if x1 >= x2 or y1 >= y2:
            return False

        intersection = (x2 - x1) * (y2 - y1)
        area1 = det1.area
        area2 = det2.area
        union = area1 + area2 - intersection

        iou = intersection / union if union > 0 else 0
        return iou >= iou_threshold

    def _calculate_change_ratio(
        self,
        image1: np.ndarray,
        image2: np.ndarray,
    ) -> float:
        """Calculate ratio of changed pixels between two images."""
        # Ensure same size
        if image1.shape != image2.shape:
            # Resize to match
            h = min(image1.shape[0], image2.shape[0])
            w = min(image1.shape[1], image2.shape[1])
            image1 = image1[:h, :w]
            image2 = image2[:h, :w]

        # Convert to grayscale for comparison
        if len(image1.shape) == 3:
            gray1 = np.mean(image1, axis=2).astype(np.uint8)
            gray2 = np.mean(image2, axis=2).astype(np.uint8)
        else:
            gray1 = image1
            gray2 = image2

        # Calculate difference
        diff = np.abs(gray1.astype(np.int16) - gray2.astype(np.int16))
        changed_pixels = np.sum(diff > 30)  # Threshold for "changed"
        total_pixels = diff.size

        return changed_pixels / total_pixels


class ContinuousMonitorTask(VisionTask):
    """Task for continuous monitoring until a condition is met.

    Monitors the scene and triggers when specified objects are detected.

    Example:
        task = ContinuousMonitorTask(
            trigger_classes=["person"],
            trigger_count=1,
            timeout_seconds=60.0,
        )
        result = task.execute(camera, detector)
        if result.data.get("triggered"):
            print("Person detected!")
    """

    def __init__(
        self,
        trigger_classes: list[str],
        trigger_count: int = 1,
        timeout_seconds: float = 60.0,
    ):
        """Initialize monitor task.

        Args:
            trigger_classes: Classes that trigger the monitor
            trigger_count: Number needed to trigger
            timeout_seconds: Maximum monitoring duration
        """
        super().__init__(name="continuous_monitor")
        self.trigger_classes = trigger_classes
        self.trigger_count = trigger_count
        self.timeout_seconds = timeout_seconds

    def execute(
        self,
        camera: Camera,
        detector: ObjectDetector,
        tracker: Optional[ObjectTracker] = None,
    ) -> TaskResult:
        self._start()

        end_time = time.time() + self.timeout_seconds
        frame_count = 0
        triggered = False
        trigger_detections = []

        try:
            while time.time() < end_time:
                frame = camera.capture()
                frame_count += 1

                detections = detector.detect(frame)

                # Check for trigger objects
                trigger_matches = [
                    d for d in detections
                    if d.class_name in self.trigger_classes
                ]

                if len(trigger_matches) >= self.trigger_count:
                    triggered = True
                    trigger_detections = trigger_matches
                    self.logger.info(
                        f"Monitor triggered: {len(trigger_matches)} "
                        f"{self.trigger_classes} detected"
                    )
                    break

                time.sleep(0.1)

            result = self._complete(success=True)
            result.data = {
                "triggered": triggered,
                "trigger_detections": [d.to_dict() for d in trigger_detections],
                "frames_processed": frame_count,
                "timed_out": not triggered,
            }
            return result

        except Exception as e:
            self.logger.error(f"Monitor task error: {e}")
            return self._complete(success=False, message=str(e))
