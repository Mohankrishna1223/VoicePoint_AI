import time

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode


from backend.config import HAND_MODEL


class OpenCVGestureTracker:
    def __init__(self):
        self.model = HandLandmarker.create_from_options(HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(HAND_MODEL)),
            running_mode=RunningMode.VIDEO, num_hands=1,
            min_hand_detection_confidence=.45, min_hand_presence_confidence=.45,
            min_tracking_confidence=.45))
        self.timestamp = 0

    def process(self, data):
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None or frame.shape[:2] != (360, 480):
            raise ValueError("Invalid frame")
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        now = time.monotonic()
        self.timestamp = max(self.timestamp + 1, int(now * 1000))
        hands = self.model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb),
                                           self.timestamp).hand_landmarks
        points = [[round(p.x, 4), round(p.y, 4)] for p in hands[0]] if hands else []
        return points
