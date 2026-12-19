import asyncio
import base64
from pathlib import Path
import time
import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode

MODEL_PATH = str(Path(__file__).parent / "hand_landmarker.task")


class OpenCVGestureTracker:
    """Tracks hand landmarks via OpenCV + MediaPipe HandLandmarker with EMA cursor smoothing."""

    def __init__(self, smoothing: float = 0.18, dead_zone: float = 0.008, cooldown: float = 0.45):
        self.smoothing = smoothing
        self.dead_zone = dead_zone
        self.cooldown = cooldown

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=RunningMode.IMAGE,
            num_hands=1,
            min_hand_detection_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        self.landmarker = HandLandmarker.create_from_options(options)
        self.smooth_x = None
        self.smooth_y = None
        self.last_tap_time = 0.0
        self.was_index_down = False
        self.was_both_down = False

    def _process_frame(self, frame):
        flipped = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(flipped, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect(mp_image)

        small = cv2.resize(flipped, (320, 240))
        _, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
        frame_b64 = base64.b64encode(buf).decode("ascii")

        if not result.hand_landmarks:
            self.smooth_x = None
            self.smooth_y = None
            self.was_index_down = False
            self.was_both_down = False
            return {"detected": False, "frame": frame_b64}

        lm = result.hand_landmarks[0]
        raw_x = lm[8].x
        raw_y = lm[8].y

        if self.smooth_x is None:
            self.smooth_x, self.smooth_y = raw_x, raw_y
        else:
            dx = raw_x - self.smooth_x
            dy = raw_y - self.smooth_y
            if abs(dx) > self.dead_zone or abs(dy) > self.dead_zone:
                self.smooth_x += self.smoothing * dx
                self.smooth_y += self.smoothing * dy

        # Finger-down detection: tip y below (greater than) PIP joint y
        index_down = lm[8].y > lm[6].y
        middle_down = lm[12].y > lm[10].y
        both_down = index_down and middle_down

        now = time.time()
        left_click = False
        right_click = False

        if now - self.last_tap_time > self.cooldown:
            if both_down and not self.was_both_down:
                right_click = True
                self.last_tap_time = now
            elif index_down and not middle_down and not self.was_index_down:
                left_click = True
                self.last_tap_time = now

        self.was_index_down = index_down
        self.was_both_down = both_down

        return {
            "detected": True,
            "frame": frame_b64,
            "x": round(self.smooth_x, 4),
            "y": round(self.smooth_y, 4),
            "left_click": left_click,
            "right_click": right_click,
            "landmarks": [[round(p.x, 3), round(p.y, 3)] for p in lm],
        }

    async def stream(self, websocket):
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            await websocket.send_json({"error": "Could not open webcam (index 0)."})
            return

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    await asyncio.sleep(0.03)
                    continue

                payload = self._process_frame(frame)
                await websocket.send_json(payload)
                await asyncio.sleep(0.03)
        finally:
            cap.release()
