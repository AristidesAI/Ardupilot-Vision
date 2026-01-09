# Contributing to ArduPilot Vision

Thank you for your interest in contributing to ArduPilot Vision! This document provides guidelines and information for contributors.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Making Changes](#making-changes)
- [Testing](#testing)
- [Submitting Changes](#submitting-changes)
- [Style Guide](#style-guide)

## Code of Conduct

Please be respectful and constructive in all interactions. We aim to maintain a welcoming community for everyone.

## Getting Started

### Prerequisites

- Python 3.9 or higher
- Git
- A Raspberry Pi Zero W2 with AIY Vision Kit (for hardware testing)

### Finding Issues

- Check the [Issues](https://github.com/yourusername/ardupilot-vision/issues) page for open tasks
- Look for issues labeled `good first issue` for beginner-friendly tasks
- Feel free to create an issue if you find a bug or have a feature request

## Development Setup

1. **Fork the repository**

   Click the "Fork" button on GitHub to create your own copy.

2. **Clone your fork**

   ```bash
   git clone https://github.com/YOUR_USERNAME/ardupilot-vision.git
   cd ardupilot-vision
   ```

3. **Create a virtual environment**

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

4. **Install in development mode**

   ```bash
   pip install -e ".[dev]"
   ```

5. **Create a feature branch**

   ```bash
   git checkout -b feature/your-feature-name
   ```

## Making Changes

### Code Organization

```
ardupilot_vision/
├── config/      # Configuration management
├── mavlink/     # MAVLink communication
├── vision/      # Camera and detection
├── mission/     # Mission control
├── api/         # REST API
└── utils/       # Utilities
```

### Adding New Features

1. **Vision Tasks**: Add new tasks in `mission/tasks.py` by extending `VisionTask`
2. **API Endpoints**: Add routes in `api/routes.py`
3. **Camera Backends**: Add backends in `vision/camera.py` by extending `CameraBackend`
4. **Detection Models**: Document new models in the setup guide

### Documentation

- Update docstrings for all public functions
- Add examples in the `docs/` directory
- Update the README if adding major features

## Testing

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=ardupilot_vision

# Run specific test file
pytest tests/test_detector.py
```

### Writing Tests

- Place tests in the `tests/` directory
- Name test files `test_*.py`
- Use descriptive test function names

```python
def test_detector_loads_model_successfully():
    """Test that detector can load a TFLite model."""
    config = DetectorConfig(model_path="test_model.tflite")
    detector = ObjectDetector(config)
    assert detector.load_model() == True
```

### Simulation Testing

Most functionality can be tested in simulation mode:

```bash
ardupilot-vision --simulation
```

## Submitting Changes

### Commit Messages

Use clear, descriptive commit messages:

```
Add object tracking persistence across frames

- Implement centroid-based tracking
- Add configuration for max disappeared frames
- Include unit tests for tracker
```

### Pull Request Process

1. **Update your branch**

   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Push your changes**

   ```bash
   git push origin feature/your-feature-name
   ```

3. **Create a Pull Request**

   - Use a clear title describing the change
   - Reference any related issues
   - Include a description of what and why

4. **Address Review Feedback**

   - Make requested changes
   - Push additional commits
   - Mark conversations as resolved

### Pull Request Checklist

- [ ] Code follows the style guide
- [ ] Tests pass locally
- [ ] Documentation is updated
- [ ] Commit messages are clear
- [ ] No unnecessary files included

## Style Guide

### Python Style

We follow PEP 8 with these additions:

- Line length: 88 characters (Black default)
- Use type hints for function signatures
- Use docstrings for public functions

### Formatting

We use Black for code formatting:

```bash
# Format all files
black ardupilot_vision/

# Check formatting
black --check ardupilot_vision/
```

### Linting

We use flake8 for linting:

```bash
flake8 ardupilot_vision/
```

### Type Checking

We use mypy for type checking:

```bash
mypy ardupilot_vision/
```

### Example Function

```python
def detect_objects(
    image: np.ndarray,
    confidence_threshold: float = 0.5,
) -> list[Detection]:
    """Detect objects in an image.

    Args:
        image: Input image as RGB numpy array.
        confidence_threshold: Minimum confidence for detections.

    Returns:
        List of Detection objects found in the image.

    Raises:
        ValueError: If image is not a valid numpy array.

    Example:
        >>> frame = camera.capture()
        >>> detections = detect_objects(frame, confidence_threshold=0.7)
        >>> for det in detections:
        ...     print(f"{det.class_name}: {det.confidence:.2f}")
    """
    if not isinstance(image, np.ndarray):
        raise ValueError("Image must be a numpy array")

    # Implementation...
    return detections
```

## Questions?

- Open an issue for bugs or feature requests
- Check existing issues and discussions first
- Be patient - maintainers are volunteers

Thank you for contributing!
