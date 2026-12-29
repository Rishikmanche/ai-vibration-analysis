"""Optional offline YOLO proposals. Run separately from the measurement app."""
import argparse
import json
from pathlib import Path


def detect(video):
    import cv2
    from ultralytics import YOLO

    weights = Path(__file__).with_name("yolov8n.pt")
    if not weights.is_file():
        raise FileNotFoundError("Missing local yolov8n.pt weights.")
    capture = cv2.VideoCapture(str(video))
    try:
        ok, first = capture.read()
    finally:
        capture.release()
    if not ok:
        raise ValueError("Cannot read the first frame.")
    result = YOLO(str(weights)).predict(first, device="cpu", verbose=False)[0]
    proposals = []
    for box in result.boxes:
        x, y, right, bottom = box.xyxy[0].round().int().tolist()
        proposals.append({"label": result.names[int(box.cls.item())],
                          "confidence": float(box.conf.item()),
                          "region": {"x": x, "y": y, "width": right - x, "height": bottom - y}})
    return proposals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    args = parser.parse_args()
    if not args.video.is_file():
        parser.error("Provide a local video file.")
    print(json.dumps(detect(args.video), indent=2))
