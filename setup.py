"""ArduPilot Vision - Machine vision integration for ArduPilot drones/planes."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="ardupilot-vision",
    version="0.1.0",
    author="ArduPilot Vision Team",
    description="Machine vision integration for ArduPilot using YOLO on Raspberry Pi Zero W2",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "pymavlink>=2.4.40",
        "numpy>=1.21.0",
        "Pillow>=9.0.0",
        "PyYAML>=6.0",
        "Flask>=2.0.0",
        "tflite-runtime>=2.5.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
        ],
        "aiy": [
            "picamera2>=0.3.0",
            "aiy-vision-kit>=1.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "ardupilot-vision=ardupilot_vision.main:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    package_data={
        "ardupilot_vision": ["config/*.yaml"],
    },
)
