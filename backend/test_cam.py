import cv2
import time

print("Opening camera 0...")
cap = cv2.VideoCapture(0)
time.sleep(1)
if not cap.isOpened():
    print("Camera 0 failed to open")
else:
    ret, frame = cap.read()
    print(f"Cam 0 Read success: {ret}, Frame shape: {frame.shape if frame is not None else None}")
    cap.release()

print("Opening camera 1...")
cap = cv2.VideoCapture(1)
time.sleep(1)
if not cap.isOpened():
    print("Camera 1 failed to open")
else:
    ret, frame = cap.read()
    print(f"Cam 1 Read success: {ret}, Frame shape: {frame.shape if frame is not None else None}")
    cap.release()
