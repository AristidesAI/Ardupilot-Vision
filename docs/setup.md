# ArduPilot Vision - Setup Guide

## Hardware Requirements

### Required Components

1. **Raspberry Pi Zero W2**
   - With headers soldered (for AIY Vision Hat)
   - MicroSD card (16GB+ recommended)

2. **Google AIY Vision Kit** (or components)
   - Vision Bonnet (with Edge TPU)
   - Raspberry Pi Camera Module
   - Arcade button and LED (optional)

3. **ArduPilot Flight Controller**
   - Pixhawk, Cube, or compatible
   - Configured for ArduPlane or ArduCopter

4. **Connection Hardware**
   - Serial cable (UART to Pixhawk telemetry port)
   - Or: WiFi connection via MAVLink router

## Software Installation

### 1. Raspberry Pi OS Setup

Flash Raspberry Pi OS Lite (64-bit recommended) to your SD card.

Configure for headless operation:
```bash
# Enable SSH
touch /boot/ssh

# Configure WiFi (optional)
cat > /boot/wpa_supplicant.conf << EOF
country=US
ctrl_interface=DIR=/var/run/wpa_supplicant GROUP=netdev
update_config=1

network={
    ssid="YOUR_NETWORK"
    psk="YOUR_PASSWORD"
}
EOF
```

### 2. System Dependencies

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python and pip
sudo apt install -y python3 python3-pip python3-venv

# Install camera dependencies
sudo apt install -y libcamera-dev libcamera-apps

# Install build tools
sudo apt install -y build-essential cmake

# Enable camera and I2C
sudo raspi-config
# -> Interface Options -> Camera -> Enable
# -> Interface Options -> I2C -> Enable
```

### 3. Edge TPU Runtime

```bash
# Add Coral repository
echo "deb https://packages.cloud.google.com/apt coral-edgetpu-stable main" | sudo tee /etc/apt/sources.list.d/coral-edgetpu.list
curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo apt-key add -

# Install Edge TPU runtime
sudo apt update
sudo apt install -y libedgetpu1-std

# For maximum performance (uses more power)
# sudo apt install -y libedgetpu1-max
```

### 4. ArduPilot Vision Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/ardupilot-vision.git
cd ardupilot-vision

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install the package
pip install -e .

# Install AIY Vision dependencies (on Pi only)
pip install -e ".[aiy]"
```

### 5. TFLite Model Setup

Download a pre-trained Edge TPU model:

```bash
# Create models directory
sudo mkdir -p /opt/ardupilot-vision/models

# Download COCO SSD MobileNet v2
wget -O /tmp/ssd_mobilenet.zip \
  https://github.com/google-coral/test_data/raw/master/ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite

sudo mv /tmp/ssd_mobilenet.zip /opt/ardupilot-vision/models/

# Download labels
wget -O /opt/ardupilot-vision/models/coco_labels.txt \
  https://raw.githubusercontent.com/google-coral/test_data/master/coco_labels.txt
```

## Configuration

### 1. Create Configuration File

```bash
# Copy default config
cp ardupilot_vision/config/default_config.yaml config.yaml
```

### 2. Configure MAVLink Connection

For serial connection (recommended):
```yaml
mavlink:
  connection_type: serial
  serial:
    port: /dev/ttyAMA0
    baudrate: 57600
```

For UDP connection:
```yaml
mavlink:
  connection_type: udp
  udp:
    host: 127.0.0.1
    port: 14550
```

### 3. Configure Vision Settings

```yaml
vision:
  detector:
    model_path: /opt/ardupilot-vision/models/ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite
    labels_path: /opt/ardupilot-vision/models/coco_labels.txt
    confidence_threshold: 0.5
    use_edge_tpu: true
    target_classes:
      - 18  # sheep
      - 19  # cow
      - 0   # person
```

### 4. Configure API Server

```yaml
api:
  enabled: true
  host: 0.0.0.0
  port: 5000
  auth:
    enabled: true
    api_key: "your-secure-api-key"
```

## ArduPilot Configuration

### Serial Port Setup

On the flight controller, configure a telemetry port:

```
SERIAL2_PROTOCOL = 2 (MAVLink2)
SERIAL2_BAUD = 57
```

### Geofence Setup

Enable and configure geofence:

```
FENCE_ENABLE = 1
FENCE_TYPE = 7  (Alt + Circle + Polygon)
FENCE_ACTION = 1  (RTL)
```

Upload fence points using Mission Planner or QGroundControl.

## Running the System

### Basic Usage

```bash
# Activate virtual environment
source venv/bin/activate

# Run with default settings
ardupilot-vision

# Run in simulation mode (no hardware)
ardupilot-vision --simulation

# Run with custom config
ardupilot-vision --config /path/to/config.yaml
```

### As a Systemd Service

Create `/etc/systemd/system/ardupilot-vision.service`:

```ini
[Unit]
Description=ArduPilot Vision Service
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/ardupilot-vision
Environment=PATH=/home/pi/ardupilot-vision/venv/bin
ExecStart=/home/pi/ardupilot-vision/venv/bin/ardupilot-vision
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable ardupilot-vision
sudo systemctl start ardupilot-vision
```

## Verification

### Test Camera

```python
from ardupilot_vision.vision.camera import Camera, CameraConfig

camera = Camera(CameraConfig())
camera.start()
frame = camera.capture()
print(f"Captured frame: {frame.shape}")
camera.stop()
```

### Test Detector

```python
from ardupilot_vision.vision.detector import ObjectDetector, DetectorConfig

config = DetectorConfig(
    model_path="/opt/ardupilot-vision/models/ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite",
    labels_path="/opt/ardupilot-vision/models/coco_labels.txt",
)
detector = ObjectDetector(config)
detector.load_model()
print(f"Model loaded: {detector.is_loaded}")
```

### Test MAVLink

```python
from ardupilot_vision.mavlink.connection import MAVLinkConnection, MAVLinkConfig

config = MAVLinkConfig(serial_port="/dev/ttyAMA0")
conn = MAVLinkConnection(config)
if conn.connect():
    print(f"Connected! Mode: {conn.state.mode}")
    conn.disconnect()
```

## Troubleshooting

### Camera Not Found

```bash
# Check camera is detected
libcamera-still -o test.jpg

# Check permissions
sudo usermod -a -G video pi
```

### Edge TPU Not Detected

```bash
# Check USB device
lsusb | grep Google

# Check runtime
python3 -c "from tflite_runtime.interpreter import load_delegate; load_delegate('libedgetpu.so.1')"
```

### MAVLink Connection Issues

```bash
# Check serial port
ls -la /dev/ttyAMA0

# Disable serial console
sudo raspi-config
# -> Interface Options -> Serial Port -> No (shell) -> Yes (hardware)

# Test with mavproxy
mavproxy.py --master=/dev/ttyAMA0 --baudrate=57600
```

### API Not Accessible

```bash
# Check if running
curl http://localhost:5000/health

# Check firewall
sudo ufw allow 5000
```
