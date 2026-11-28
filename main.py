from collections import defaultdict, deque
from pathlib import Path
import threading
import time
import uuid

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO

APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"
OUTPUT_DIR = APP_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="MotionTrack AI")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
_model = None
_model_lock = threading.Lock()
_live_history = defaultdict(lambda: deque(maxlen=30))
MAX_UPLOAD_BYTES = 500 * 1024 * 1024


def get_model():
    global _model
    if _model is None:
        _model = YOLO("yolo11n.pt")
    return _model


def draw_results(frame, result, history):
    annotated = frame.copy()
    rows = []
    boxes = result.boxes
    if boxes is None:
        return annotated, rows
    now = time.time()
    for box in boxes:
        if box.id is None:
            continue
        track_id = int(box.id[0].item())
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        label = get_model().names.get(cls_id, str(cls_id))
        points = history[track_id]
        points.append((cx, cy, now))
        speed = 0.0
        if len(points) >= 2:
            old_x, old_y, old_t = points[0]
            speed = float(np.hypot(cx - old_x, cy - old_y) / max(now - old_t, 0.001))
        color = (60 + (track_id * 37) % 190, 220, 90 + (track_id * 19) % 150)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        title = f"ID {track_id} | {label} {conf:.0%}"
        cv2.rectangle(annotated, (x1, max(0, y1 - 25)),
                      (x1 + min(260, len(title) * 9), y1), color, -1)
        cv2.putText(annotated, title, (x1 + 4, max(16, y1 - 7)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (15, 15, 15), 1, cv2.LINE_AA)
        trail = list(points)
        for i in range(1, len(trail)):
            cv2.line(annotated, trail[i - 1][:2], trail[i][:2], color, 2)
        cv2.circle(annotated, (cx, cy), 4, color, -1)
        rows.append({"id": track_id, "class": label, "confidence": round(conf, 3),
                     "x": cx, "y": cy, "speed_px_s": round(speed, 1)})
    cv2.putText(annotated, f"Tracked objects: {len(rows)}", (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (40, 230, 120), 2, cv2.LINE_AA)
    return annotated, rows


@app.get("/", response_class=HTMLResponse)
def home():
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
def status():
    return {"status": "ok", "model": "YOLO11n", "tracker": "ByteTrack"}


@app.post("/api/live-reset")
def live_reset():
    global _live_history
    with _model_lock:
        _live_history = defaultdict(lambda: deque(maxlen=30))
        if _model is not None:
            try:
                _model.predictor = None
            except Exception:
                pass
    return {"ok": True}


@app.post("/api/live-frame")
async def live_frame(file: UploadFile = File(...)):
    raw = await file.read()
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "Kuvaa ei voitu lukea")
    try:
        with _model_lock:
            result = get_model().track(frame, persist=True, tracker="bytetrack.yaml",
                                       conf=0.25, verbose=False)[0]
            annotated, rows = draw_results(frame, result, _live_history)
        ok, encoded = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not ok:
            raise RuntimeError("JPEG-koodaus epäonnistui")
        return StreamingResponse(iter([encoded.tobytes()]), media_type="image/jpeg",
                                 headers={"X-Tracked-Count": str(len(rows))})
    except Exception as exc:
        raise HTTPException(500, f"Seuranta epäonnistui: {exc}")


@app.post("/api/analyze-video")
async def analyze_video(file: UploadFile = File(...)):
    suffix = Path(file.filename or "video.mp4").suffix.lower()
    if suffix not in {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}:
        raise HTTPException(400, "Tuettuja tiedostomuotoja ovat MP4, MOV, AVI, MKV ja WebM.")
    job_id = uuid.uuid4().hex
    input_path = OUTPUT_DIR / f"{job_id}_input{suffix}"
    output_path = OUTPUT_DIR / f"{job_id}_tracked.mp4"
    size = 0
    try:
        with input_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Videon enimmäiskoko on 500 Mt.")
                out.write(chunk)
        cap = cv2.VideoCapture(str(input_path))
        if not cap.isOpened():
            raise HTTPException(400, "Videotiedoston avaaminen epäonnistui.")
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps or fps <= 0 or fps > 120:
            fps = 25.0
        writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"),
                                 fps, (width, height))
        if not writer.isOpened():
            cap.release()
            raise HTTPException(500, "Videotulosteen luominen epäonnistui.")
        history = defaultdict(lambda: deque(maxlen=30))
        count_frames = 0
        try:
            with _model_lock:
                model = get_model()
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    result = model.track(frame, persist=(count_frames > 0),
                                          tracker="bytetrack.yaml", conf=0.25,
                                          verbose=False)[0]
                    annotated, _ = draw_results(frame, result, history)
                    writer.write(annotated)
                    count_frames += 1
        finally:
            cap.release()
            writer.release()
        if count_frames == 0:
            raise HTTPException(400, "Videossa ei ollut luettavia ruutuja.")
        return FileResponse(output_path, media_type="video/mp4",
                            filename="motiontrack_analyzed.mp4")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"Videon analysointi epäonnistui: {exc}")
    finally:
        input_path.unlink(missing_ok=True)
