# VibraSense AI ⚡
> **Autonomous Structural Health Monitoring via Computer Vision & Edge AI**  
> *Real-time Micro-Vibration Analysis • Sub-pixel Optical Flow • FFT Frequency Spectral Decomposition • Automated Threat Classification*

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics-00FFFF?style=for-the-badge&logo=yolo&logoColor=black)](https://ultralytics.com)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.10-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)](https://opencv.org)
[![Supabase](https://img.shields.io/badge/Supabase-Database%20%26%20Storage-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com)
[![Three.js](https://img.shields.io/badge/Three.js-3D%20Canvas-000000?style=for-the-badge&logo=three.js&logoColor=white)](https://threejs.org)
[![Deploy on Railway](https://img.shields.io/badge/Deploy-Railway-0B0D0E?style=for-the-badge&logo=railway&logoColor=white)](https://railway.app)

---

## 📌 Executive Summary

Civil infrastructure—including bridges, towers, industrial turbines, overpasses, and high-rises—suffers continuous structural degradation caused by environmental strain, seismic micro-tremors, traffic loads, and mechanical fatigue. Traditional structural health monitoring (SHM) relies on expensive physical accelerometers, strain gauges, and manual periodic inspections, which are prone to delays and single-point sensor failures.

**VibraSense AI** presents a non-contact, camera-based **Autonomous Structural Health Monitoring Platform**. By combining high-speed computer vision, optical flow tracking, and deep learning-based object detection, VibraSense AI detects structural keypoints in video streams, quantifies micro-vibrations in real time, computes spectral frequency distributions, and calculates dynamic structural health scores—all without attaching a single physical sensor to the structure.

---

## 🚀 Key Technological Innovations

- 🎯 **YOLOv8 Landmark Detection & Hybrid Contour Fallback**: Automatically locates structural components (bridges, towers, beams) within camera frames. If deep learning object confidence drops, an adaptive Canny-edge contour detector dynamically acquires structural bounding geometry.
- 📐 **Sub-Pixel Lucas-Kanade Optical Flow**: Tracks Good Features to Track (GFTT) keypoints across sequential frames to extract horizontal (\(dx\)) and vertical (\(dy\)) micro-displacements with sub-pixel precision.
- 📊 **Fast Fourier Transform (FFT) Spectral Analysis**: Converts temporal pixel-intensity oscillations into frequency spectrum distributions (\(Hz\)), isolating structural resonance peaks and operational frequencies.
- 🛡️ **ECC Frame Stabilization**: Real-time Enhanced Correlation Coefficient (ECC) image alignment cancels ambient camera shake and environmental wind movement before displacement computation.
- ⚡ **Zero-Lag Threaded IP Streaming**: Custom multi-threaded camera pipeline grabs latest frames directly from MJPEG/RTSP feeds without buffer queue delay.
- 🚨 **Sustained Danger Trigger & Supabase Cloud Alerts**: Automatically triggers visual snapshot captures when displacement exceeds safety thresholds (\(\ge 3\text{ seconds}\)), uploads high-res proof to cloud storage, and dispatches alerts to emergency contacts.
- 🌐 **Cyberpunk Telemetry HUD & Control Dashboard**: Features a 3D Three.js canvas landing page, dynamic canvas gauges, FFT spectrum visualizers, live WebSocket telemetry, historical CSV export, and contact management.

---

## 🏗️ System Architecture & Processing Pipeline

```mermaid
flowchart TD
    A[📹 Video Input Stream\nWebcam / IP Cam / Uploaded MP4] --> B[⚡ Threaded Frame Grabber\nZero-Lag Buffer Management]
    B --> C[🛡️ ECC Frame Stabilizer\nCamera Shake Cancellation]
    C --> D{🤖 YOLOv8 Structural Detection}
    D -- Detected --> E[🎯 GFTT Keypoint Extraction\nJoint Corner Identification]
    D -- Low Conf --> F[📐 Adaptive Canny Contour Detector]
    F --> E
    E --> G[🌊 Lucas-Kanade Optical Flow\nMicro-Displacement Vector Math]
    G --> H[📊 Temporal FFT Analysis\nFrequency Spectrum Extraction]
    H --> I[⚖️ Structural Health Index SHI\nDynamic Health Score Computation]
    I --> J{🚨 Threat Threshold Check}
    J -- DANGER Persistent >=3s --> K[☁️ Supabase Storage Upload\nSnapshot + Emergency Alert Dispatch]
    J -- Normal / Warning --> L[📡 WebSocket /ws/stream\nReal-Time Telemetry Broadcast]
    K --> L
    L --> M[💻 Cyberpunk HUD & Control Dashboard\nThree.js Canvas + Dynamic Visualizers]
```

---

## 🧮 Mathematical & Engineering Formulations

### 1. Root Mean Square (RMS) Micro-Displacement
For $N$ tracked structural keypoints between consecutive frames $t$ and $t+1$:
$$\text{RMS} = \sqrt{\frac{1}{N} \sum_{i=1}^{N} \left( (x_i^{t+1} - x_i^t)^2 + (y_i^{t+1} - y_i^t)^2 \right)}$$
$$\text{Displacement (mm)} = \text{RMS} \times S_{\text{pixel-to-mm}}$$

### 2. Fast Fourier Transform (FFT) Spectral Decomposition
Converts normalized frame intensity time series $S(t)$ into frequency domain components $X(f)$:
$$X(f) = \int_{-\infty}^{\infty} S(t) \, e^{-i 2\pi f t} \, dt$$
The dominant peak frequency $f_{\text{dom}} = \arg\max_f |X(f)|$ identifies the structural resonance mode.

### 3. Dynamic Structural Health Index (SHI)
$$\text{SHI} = \max\left(0, 100 - \left(60 \times \frac{\text{RMS}_{\text{mm}}}{\theta_{\text{danger}}}\right) - P_{\text{threat}}\right)$$
Where $\theta_{\text{danger}}$ is the configured safety threshold and $P_{\text{threat}}$ is the severity penalty deduction.

---

## 🛠️ Tech Stack

| Layer | Technology / Library |
| :--- | :--- |
| **Backend Framework** | Python 3.11, FastAPI, Uvicorn, Asyncio |
| **Computer Vision / AI** | YOLOv8 (Ultralytics), OpenCV 4.10, PyTorch, NumPy, SciPy |
| **Database & Cloud Storage** | Supabase PostgreSQL, Supabase Storage API |
| **Frontend UI/UX** | HTML5, Vanilla CSS3 (Custom Glassmorphism Design System), Three.js |
| **Real-Time Data** | WebSockets (`ws://`), RESTful JSON APIs |
| **Deployment Engine** | Railway, Nixpacks, Docker |

---

## 💻 Quick Start & Installation

### Prerequisites
- Python 3.10+
- `pip` & `venv`

### 1. Clone & Set Up Environment
```bash
# Clone repository
git clone https://github.com/Rishikmanche/ai-vibration-analysis.git
cd ai-vibration-analysis

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Create a `.env` file in the root or `backend/` directory:
```env
SUPABASE_URL=https://your-supabase-project.supabase.co
SUPABASE_KEY=your-supabase-anon-key
```

### 3. Run Application Locally
```bash
# Start FastAPI backend server
python3 backend/main.py

# Or via Uvicorn CLI:
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Open your browser and navigate to:
- **Landing Page**: `http://localhost:8000/`
- **Control Center Dashboard**: `http://localhost:8000/dashboard`
- **Interactive OpenAPI Docs**: `http://localhost:8000/docs`

---

## 🛰️ API & WebSocket Specification

### REST Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves interactive Three.js landing page |
| `GET` | `/dashboard` | Serves real-time Control Center HUD |
| `GET` | `/api/dashboard` | System status, uptime, hardware device info |
| `POST` | `/api/source` | Switch video input source (`webcam`, `video`, `ipcam`) |
| `GET` | `/api/reports` | Paginated structural health reports with filters |
| `POST` | `/api/seed-demo` | Seeds 30 historical reports & 8 notification alerts for demonstration |
| `GET` | `/api/alerts` | Fetches notification alert audit log |
| `GET` | `/api/contacts` | List emergency response contacts |
| `POST` | `/api/contacts` | Add/update emergency contact |
| `DELETE` | `/api/contacts/{id}` | Delete contact |
| `GET` | `/api/export` | Download full historical telemetry as CSV |

### WebSocket Endpoint (`/ws/stream`)
Real-time full-duplex stream providing annotated JPEG frames and analytical telemetry at ~30 FPS:
```json
{
  "type": "frame",
  "frame": "/9j/4AAQSkZJRg...",
  "detected": true,
  "class_name": "BRIDGE",
  "confidence": 0.942,
  "frequency": 3.42,
  "amplitude": 0.1842,
  "health_score": 94.5,
  "threat_level": "NORMAL",
  "max_tension": { "index": 3, "label": "Joint-03", "value": 0.215 },
  "fft_spectrum": [{ "frequency": 0.5, "magnitude": 0.12 }],
  "timestamp": "2026-08-10T04:30:00.000Z"
}
```

---

## 🚢 Cloud Deployment (Railway)

VibraSense AI includes pre-configured deployment manifests for Railway:
- `Procfile`: Configured with `web: uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- `nixpacks.toml`: Pre-installs Linux system dependencies (`libgl1`, `ffmpeg`, `libglib2.0-0`) required for headless OpenCV execution.

To deploy on Railway:
1. Connect your GitHub repository to Railway.
2. Add `SUPABASE_URL` and `SUPABASE_KEY` under Environment Variables.
3. Deploy! Railway automatically detects `nixpacks.toml` and starts the application.

---

## 🏆 IIT Hackathon Review & Demonstration Checklist

- [x] **Zero-Sensor Setup**: Demonstrates how video streams replace physical hardware sensors.
- [x] **Real-Time Simulation Mode**: Built-in fallback algorithm provides dynamic structural telemetry even when physical webcam feeds are offline.
- [x] **Full-Stack Integration**: Complete pipeline from PyTorch YOLOv8 & OpenCV to FastAPI WebSockets and Supabase Cloud DB.
- [x] **Enterprise Readiness**: Historical CSV data export, multi-contact emergency dispatch, and persistent cloud storage.

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for more information.

---
*Built with precision for Advanced AI Infrastructure Engineering.*
