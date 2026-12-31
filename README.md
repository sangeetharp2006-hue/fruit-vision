# Real-Time Fruit Detection, Instance Segmentation & Counting System

An industrial conveyor-belt vision application built with **Python (FastAPI + OpenCV + Ultralytics YOLO Instance Segmentation + ByteTrack + SQLite)** and **React.js (Vite + Recharts)** for real-time fruit detection, instance segmentation, multi-object tracking, and exact-once virtual boundary counting.

---

## Features

- **Dual Input Modes (Shared Processing Pipeline)**:
  1. **Live Camera Detection (Primary)**: Connects directly via Python OpenCV to USB webcams, laptop integrated cameras, or industrial IP cameras (RTSP streams). Includes device scanning, live preview, connection/disconnection recovery, single-session camera locking, and masked RTSP credential handling.
  2. **Video Upload Detection**: Supports `.mp4`, `.avi`, and `.mov` conveyor footage processed frame-by-frame through the exact same detection, segmentation, tracking, and counting pipeline.
- **YOLO Instance Segmentation**: Generates bounding boxes, fruit category labels, confidence scores, and pixel-level segmentation masks/contours.
- **ByteTrack Object Tracking**: Assigns persistent unique tracking IDs (`#1`, `#2`, ...) across frames as fruits move along the conveyor.
- **Configurable Virtual Boundary Crossing**:
  - Live-adjustable boundary line orientation (`Vertical` or `Horizontal`), position (`10%–90%`), and crossing direction.
  - Distinct visual overlays for **Detection Zone** (before boundary: detected & tracked, count unchanged) and **Counting Zone** (after boundary: counted once on crossing).
  - Strict duplicate-count protection per tracking ID.
- **Unified Real-Time Dashboard**: WebSocket-driven live metrics (`Total Detected`, `Total Counted`, `Currently on Conveyor`, `Total Categories`), fruit-wise counters (`Apple`, `Orange`, `Banana`, `Mango`, `Grapes`, `Other`), Bar/Pie/Timeline charts, live counting activity feed, and recent detection history.
- **SQLite Session History**: Persists every session's input source, filename/camera, start/end timestamps, fruit counts, FPS, processing time, and individual boundary-crossing events with JSON report export.

---

## Project Structure

```text
convey/
├── README.md
├── backend/
│   ├── main.py                      # FastAPI entry point & SPA serving
│   ├── config.py                    # Model paths, categories & storage config
│   ├── requirements.txt
│   ├── api/
│   │   ├── routes_camera.py         # Camera detection, connect/disconnect/reconnect, preview
│   │   ├── routes_video.py          # Video upload, metadata, preview & file stream
│   │   ├── routes_processing.py     # Start, pause, resume, stop, reset & boundary API
│   │   ├── routes_dashboard.py      # Dashboard snapshot API
│   │   ├── routes_history.py        # Session history & report endpoints
│   │   └── routes_ws.py             # WebSockets (/ws/stream, /ws/camera/preview)
│   ├── services/
│   │   ├── camera_manager.py        # OpenCV USB & RTSP camera management + locking
│   │   ├── video_manager.py         # MP4/AVI/MOV upload & frame extraction
│   │   ├── fruit_detector.py        # YOLO instance segmentation inference
│   │   ├── fruit_segmenter.py       # Mask area metrics & overlay rendering
│   │   ├── object_tracker.py        # ByteTrack multi-object tracking
│   │   ├── boundary_detector.py     # Virtual boundary line & crossing logic
│   │   ├── fruit_counter.py         # Exact-once counting & activity events
│   │   ├── video_processor.py       # Unified camera/video pipeline
│   │   ├── dashboard_service.py     # Real-time telemetry & chart data
│   │   └── database.py              # SQLAlchemy SQLite session & event storage
│   └── tests/
│       └── test_pipeline.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx
        ├── services/ (api.js, ws.js)
        ├── components/ (Layout, DashboardPanel, ProcessingCanvas, BoundaryControls, StatusBadge)
        └── pages/ (HomePage, LiveCameraPage, VideoUploadPage, DashboardPage, CameraSettingsPage, HistoryPage)
```

---

## Model Weights, Dataset Training & Camera Hardware Dependencies

### 1. YOLO Instance Segmentation Weights
- **Default Out-of-the-Box Weights**: Uses Ultralytics `yolov8n-seg.pt` (automatically downloaded on first run to `backend/models/` or Ultralytics cache if not already present). Pretrained COCO weights natively detect and segment **`apple`**, **`orange`**, and **`banana`** (COCO class IDs 47, 49, 46) while filtering out non-fruit objects.
- **Custom Fruit Classes (`mango`, `grapes`, and additional fruits)**: To detect and segment **mango**, **grapes**, or specialized industrial produce varieties, place a custom-trained Ultralytics YOLO segmentation checkpoint at:
  - `backend/models/fruit_yolov8n-seg.pt`, **or**
  - set the environment variable `FRUIT_MODEL_PATH=/path/to/your_fruit_seg.pt`.
- **Training Custom Weights**:
  ```bash
  yolo segment train data=fruits_seg.yaml model=yolov8n-seg.pt epochs=100 imgsz=640
  ```
  `FruitDetector` automatically detects non-COCO custom models and activates all custom fruit classes while normalizing synonyms (`grape` -> `grapes`, `red_apple` -> `apple`, etc.).

### 2. Camera Hardware & Network Dependencies
- **USB / Laptop Cameras**: Requires an available UVC/DirectShow/V4L2 camera connected to the machine running the Python backend.
- **IP Cameras (RTSP)**: Requires network reachability from the backend host to the camera's RTSP port (typically TCP/UDP 554) and FFmpeg support (bundled with `opencv-python`).
- **GPU Acceleration (Optional)**: Runs on CPU automatically, or CUDA GPU if PyTorch with CUDA is installed.

---

## Installation & Execution

### Prerequisites
- **Python 3.10 – 3.12** (Python 3.12 recommended for PyTorch + Ultralytics wheels)
- **Node.js 18+** and **npm**

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Start the FastAPI backend:
```powershell
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup
In a separate terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser. Vite proxies `/api/*` and `/ws/*` to `http://127.0.0.1:8000`.

### Production Single-Server Mode (Optional)
Build the React app once (`cd frontend && npm run build`), then run only `uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000` and open `http://localhost:8000`.

### 3. Run Automated Tests
```powershell
cd backend
.venv\Scripts\pytest.exe -v tests/test_pipeline.py
```

---

## Cloud Deployment (Docker + Render + Neon PostgreSQL)

The repository includes a multi-stage [`Dockerfile`](./Dockerfile), [`.dockerignore`](./.dockerignore), and Render Blueprint [`render.yaml`](./render.yaml) that builds the React frontend and serves it directly from FastAPI + Uvicorn in a single container.

### 1-Click Render Blueprint Deploy
1. Go to **[Render Blueprints](https://dashboard.render.com/blueprint/new)** and connect `https://github.com/sangeetharp2006-hue/fruit-vision`.
2. Render automatically reads `render.yaml` and prompts for `DATABASE_URL`:
   - Paste your **Neon PostgreSQL pooled connection string** (`postgresql://...?sslmode=require`).
   - `FRUITVISION_AUTH_SECRET` is auto-generated securely by Render.
3. Click **Apply** to build the Docker image and start the service (verified via `GET /api/health`).

> **Note on Instance Memory**: Render's Free tier (`512 MB` RAM) works for dashboard analytics, auth, reports, and lightweight inference; upgrade the Render service plan to **Starter (`512 MB`+) / Standard (`2 GB`)** for sustained YOLOv8 video/photo segmentation under concurrent traffic.

### Local Docker Verification
```bash
docker build -t fruitvision .
docker run -p 8000:8000 --env-file backend/.env fruitvision
```
