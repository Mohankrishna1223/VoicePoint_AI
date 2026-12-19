import math
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode


def clamp(value):
    return max(0, min(1, value))


class GestureState:
    """Require an open pointing hand before accepting a sustained pinch."""

    def __init__(self):
        self.last_click = -1
        self.reset()

    def reset(self):
        self.position = self.anchor = self.pinching = None
        self.armed = False
        self.last_seen = -1

    def update(self, points, now):
        if not points or now - self.last_seen > .35:
            self.reset()
        if not points:
            return {"mode": "absent"}
        self.last_seen = now
        def distance(a, b):
            return math.dist(points[a], points[b])

        palm = distance(0, 9)
        if palm < .07:
            self.reset()
            return {"mode": "absent"}

        ratio = distance(4, 8) / palm
        raised = [points[i][1] + .12 * palm < points[i-2][1] for i in (8, 12, 16, 20)]
        result = {"mode": "rest", "landmarks": points}
        if raised == [True, True, False, False] and ratio > .45:
            y = points[9][1]
            if self.anchor is None:
                self.anchor = y
            delta = y - self.anchor
            self.armed = False
            self.pinching = None
            return dict(result, mode="scroll", dy=0 if abs(delta) < .055 else round(max(-1, min(1, delta*6))*55))

        self.anchor = None
        if ratio < .34 and self.armed:
            if self.pinching is None:
                self.pinching = now
            click = now - self.pinching >= .08 and now - self.last_click > .55
            if click:
                self.last_click = now
                self.armed = False
            return dict(result, mode="click" if click else "hold", xy=self.position)

        self.pinching = None
        if not raised[0] or raised[1] or raised[2] or raised[3]:
            self.armed = False
            return result
        if ratio > .48:
            self.armed = True
            target = [clamp((v - .15) / .7) for v in points[8]]
            if self.position is None:
                self.position = target
            diff = math.dist(target, self.position)
            if diff > .004:
                gain = min(.68, .18 + 3 * diff)
                self.position = [a + gain * (b-a) for a, b in zip(self.position, target)]
        return dict(result, mode="point", xy=self.position) if self.armed else result


class OpenCVGestureTracker:
    def __init__(self):
        self.state = GestureState()
        self.model = HandLandmarker.create_from_options(HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(Path(__file__).with_name("hand_landmarker.task"))),
            running_mode=RunningMode.VIDEO, num_hands=1,
            min_hand_detection_confidence=.65, min_tracking_confidence=.6))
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
        return self.state.update(points, now)
