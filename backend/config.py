from pathlib import Path
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Backend .env overrides a project-root .env. Existing process env vars win over both.
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env", override=True)
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"
MODEL_DIR = BASE_DIR / "models"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Avoid permission warnings on Windows AppData/Roaming by storing Ultralytics config locally
os.environ.setdefault("YOLO_CONFIG_DIR", str(DATA_DIR / "ultralytics"))

DATABASE_URL = os.getenv(
    "DATABASE_URL", f"sqlite:///{(DATA_DIR / 'conveyor_fruits.db').as_posix()}"
)

# Primary fruit categories highlighted on the dashboard
PRIMARY_FRUIT_CATEGORIES = ["apple", "orange", "banana", "mango", "grapes"]

# Supported video and image upload extensions
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "500"))

# Fast processing resolution & YOLO inference size
PROCESS_MAX_WIDTH = int(os.getenv("PROCESS_MAX_WIDTH", "640"))
YOLO_IMG_SIZE = int(os.getenv("YOLO_IMG_SIZE", "640"))

# Model configuration: checks FRUIT_MODEL_PATH env var, then custom local weights, then yolov8n-seg.pt
_CUSTOM_MODEL = MODEL_DIR / "fruit_yolov8n-seg.pt"
_DEFAULT_MODEL = MODEL_DIR / "yolov8n-seg.pt"

if os.getenv("FRUIT_MODEL_PATH"):
    YOLO_MODEL_PATH = os.getenv("FRUIT_MODEL_PATH", "")
elif _CUSTOM_MODEL.exists():
    YOLO_MODEL_PATH = str(_CUSTOM_MODEL)
else:
    YOLO_MODEL_PATH = str(_DEFAULT_MODEL)

DEFAULT_CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.20"))
DEFAULT_IOU_THRESHOLD = float(os.getenv("IOU_THRESHOLD", "0.45"))

# Fruit classes recognized from COCO pretrained weights + common fruit dataset labels
KNOWN_FRUIT_CLASSES = {
    "apple",
    "orange",
    "banana",
    "mango",
    "grapes",
    "grape",
    "strawberry",
    "pineapple",
    "watermelon",
    "pear",
    "peach",
    "kiwi",
    "lemon",
    "lime",
    "pomegranate",
    "papaya",
    "plum",
    "cherry",
    "avocado",
    "tomato",
    "fruit",
}
