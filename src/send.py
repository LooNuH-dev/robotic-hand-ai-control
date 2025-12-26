from __future__ import annotations

import argparse
import math
import queue
import threading
import time
from dataclasses import dataclass

import cv2
import mediapipe as mp
import requests


FINGER_TO_PIN = [6, 5, 4, 3, 2]  # 0=Thumb, 1=Index, 2=Middle, 3=Ring, 4=Pinky
VALID_ANGLES = [0, 30, 60, 90, 120, 150, 180]


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def smooth_angle(current: int, prev_smoothed: int, factor: float) -> int:
    if prev_smoothed == -1:
        return current
    return int(prev_smoothed * (1 - factor) + current * factor)


def calculate_vector_angle(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
    v1 = (p1[0] - p2[0], p1[1] - p2[1])
    v2 = (p3[0] - p2[0], p3[1] - p2[1])
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    det = v1[0] * v2[1] - v1[1] * v2[0]
    angle_rad = math.atan2(det, dot)
    angle_deg = math.degrees(angle_rad)
    if angle_deg < 0:
        angle_deg = 180 + angle_deg
    return angle_deg


def is_finger_bent_inward(landmarks, joint_indices: list[int], palm_center: tuple[float, float]) -> bool:
    if len(joint_indices) < 3:
        return False

    points: list[tuple[float, float]] = []
    for idx in joint_indices:
        lm = landmarks.landmark[idx]
        points.append((lm.x, lm.y))

    finger_center_x = sum(p[0] for p in points) / len(points)
    finger_center_y = sum(p[1] for p in points) / len(points)

    to_finger_x = finger_center_x - palm_center[0]
    to_finger_y = finger_center_y - palm_center[1]

    finger_vector_x = points[-1][0] - points[0][0]
    finger_vector_y = points[-1][1] - points[0][1]

    dot = to_finger_x * finger_vector_x + to_finger_y * finger_vector_y
    return dot < 0


def calculate_thumb_angle(landmarks) -> int:
    thumb_tip = landmarks.landmark[4]
    pinky_base = landmarks.landmark[17]

    distance = math.sqrt((thumb_tip.x - pinky_base.x) ** 2 + (thumb_tip.y - pinky_base.y) ** 2)
    min_dist = 0.05
    max_dist = 0.25
    distance = max(min_dist, min(max_dist, distance))

    angle = int(((distance - min_dist) / (max_dist - min_dist)) * 180)
    return clamp(angle, 0, 180)


def calculate_finger_bend_angle(landmarks, joint_indices: list[int], palm_center: tuple[float, float] | None) -> int:
    if len(joint_indices) < 3:
        return 0

    points: list[tuple[float, float]] = []
    for idx in joint_indices:
        lm = landmarks.landmark[idx]
        points.append((lm.x, lm.y))

    joint_angles: list[float] = []
    for i in range(len(points) - 2):
        joint_angles.append(calculate_vector_angle(points[i], points[i + 1], points[i + 2]))

    avg_angle = sum(joint_angles) / len(joint_angles)

    mcp_point = points[0]
    tip_point = points[-1]
    actual_distance = math.sqrt((tip_point[0] - mcp_point[0]) ** 2 + (tip_point[1] - mcp_point[1]) ** 2)

    max_distance = 0.0
    for i in range(len(points) - 1):
        seg_len = math.sqrt((points[i + 1][0] - points[i][0]) ** 2 + (points[i + 1][1] - points[i][1]) ** 2)
        max_distance += seg_len

    ratio = actual_distance / max_distance if max_distance > 0 else 1.0

    if ratio > 0.8:
        bend_angle = int((1.0 - ratio) * 180)
    elif ratio > 0.4:
        bend_angle = int((1.0 - ratio) * 180)
    else:
        normalized_ratio = ratio / 0.4
        bend_angle = int((1.0 - normalized_ratio * normalized_ratio) * 180 * 0.6 + (1.0 - ratio) * 180 * 0.4)

    if avg_angle > 150:
        angle_from_joints = int((180 - avg_angle) * 3)
    elif avg_angle > 100:
        angle_from_joints = int((180 - avg_angle) * 2)
    elif avg_angle > 60:
        angle_from_joints = int((180 - avg_angle) * 1.5)
    else:
        angle_from_joints = int(180 - avg_angle * 0.5)

    angle_from_joints = clamp(angle_from_joints, 0, 180)

    combined_angle = int(bend_angle * 0.75 + angle_from_joints * 0.25)

    if palm_center is not None:
        bent_inward = is_finger_bent_inward(landmarks, joint_indices, palm_center)
        if not bent_inward and combined_angle > 100:
            combined_angle = max(100, combined_angle - 15)

    return clamp(combined_angle, 0, 180)


def closest_valid_angle(angle: int) -> int:
    return min(VALID_ANGLES, key=lambda x: abs(x - angle))


@dataclass(frozen=True)
class Command:
    pin: int
    angle: int


class ArduinoHttpClient:
    def __init__(self, base_url: str, timeout_s: float = 0.35):
        self._url = base_url.rstrip("/") + "/send_to_arduino"
        self._timeout_s = timeout_s
        self._session = requests.Session()
        self._queue: queue.Queue[Command] = queue.Queue(maxsize=1)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        try:
            self._queue.put_nowait(Command(pin=2, angle=0))
        except queue.Full:
            pass
        self._thread.join(timeout=1.0)
        self._session.close()

    def send(self, pin: int, angle: int) -> None:
        cmd = Command(pin=pin, angle=angle)
        try:
            if self._queue.full():
                _ = self._queue.get_nowait()
            self._queue.put_nowait(cmd)
        except queue.Full:
            pass

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                cmd = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            payload = {"pin": cmd.pin, "angle": cmd.angle}
            try:
                self._session.post(self._url, json=payload, timeout=self._timeout_s)
            except requests.RequestException:
                # Silent retry: next frames will resend updated values anyway.
                pass


def run(
    camera_index: int,
    server_url: str,
    width: int,
    height: int,
    show_ui: bool,
    smoothing_factor: float,
    palm_smoothing_factor: float,
    stable_factor: float,
    angle_threshold_default: int,
    angle_threshold_fast: int,
    model_complexity: int,
) -> None:
    mp_drawing = mp.solutions.drawing_utils
    mp_hands = mp.solutions.hands

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open camera index={camera_index}")

    if width > 0:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    if height > 0:
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    client = ArduinoHttpClient(server_url)

    prev_angles = [-1, -1, -1, -1, -1]
    smoothed_angles = [-1, -1, -1, -1, -1]
    smoothed_palm_center: tuple[float, float] | None = None

    finger_joints = [
        [2, 3, 4],  # Thumb: MCP, IP, tip
        [5, 6, 7, 8],  # Index
        [9, 10, 11, 12],  # Middle
        [13, 14, 15, 16],  # Ring
        [17, 18, 19, 20],  # Pinky
    ]

    try:
        with mp_hands.Hands(
            max_num_hands=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
            model_complexity=model_complexity,
        ) as hands:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    continue

                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = hands.process(frame_rgb)

                if results.multi_hand_landmarks:
                    for hand_landmarks in results.multi_hand_landmarks:
                        wrist = hand_landmarks.landmark[0]
                        middle_mcp = hand_landmarks.landmark[9]

                        palm_center_x = (wrist.x + middle_mcp.x) / 2
                        palm_center_y = (wrist.y + middle_mcp.y) / 2

                        if smoothed_palm_center is None:
                            smoothed_palm_center = (palm_center_x, palm_center_y)
                        else:
                            smoothed_palm_center = (
                                smoothed_palm_center[0] * (1 - palm_smoothing_factor) + palm_center_x * palm_smoothing_factor,
                                smoothed_palm_center[1] * (1 - palm_smoothing_factor) + palm_center_y * palm_smoothing_factor,
                            )

                        palm_center = smoothed_palm_center

                        for i in range(5):
                            pin = FINGER_TO_PIN[i]

                            if i == 0:
                                angle = calculate_thumb_angle(hand_landmarks)
                            else:
                                if i == 2:
                                    angle = calculate_finger_bend_angle(hand_landmarks, finger_joints[i], None)
                                else:
                                    angle = calculate_finger_bend_angle(hand_landmarks, finger_joints[i], palm_center)
                                angle = 180 - angle

                            if i == 2:
                                factor = stable_factor
                            elif prev_angles[i] != -1 and abs(angle - prev_angles[i]) < 8:
                                factor = stable_factor
                            else:
                                factor = smoothing_factor

                            angle = smooth_angle(angle, smoothed_angles[i], factor)
                            smoothed_angles[i] = angle

                            threshold = angle_threshold_fast if i in (1, 2) else angle_threshold_default
                            angle_change = abs(angle - prev_angles[i]) if prev_angles[i] != -1 else threshold + 1
                            if prev_angles[i] == -1 or angle_change >= threshold:
                                angle_to_send = closest_valid_angle(angle)
                                client.send(pin, angle_to_send)
                                prev_angles[i] = angle

                            if show_ui:
                                cv2.putText(
                                    frame,
                                    f"Pin {pin} (F{i + 1}): {int(angle)} deg",
                                    (50, 50 + i * 30),
                                    cv2.FONT_HERSHEY_SIMPLEX,
                                    1,
                                    (0, 255, 0),
                                    2,
                                )

                        if show_ui:
                            mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

                if show_ui:
                    cv2.imshow("Hand Tracking", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
    finally:
        client.close()
        cap.release()
        if show_ui:
            cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="Hand tracking client that sends servo commands to Flask server.")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--server", type=str, default="http://127.0.0.1:8000", help="Flask server base URL")
    parser.add_argument("--width", type=int, default=640, help="Camera frame width (0 = keep default)")
    parser.add_argument("--height", type=int, default=480, help="Camera frame height (0 = keep default)")
    parser.add_argument("--no-ui", action="store_true", help="Disable OpenCV UI rendering for lower latency")
    parser.add_argument("--smoothing", type=float, default=0.65, help="EMA smoothing factor for angles (0..1)")
    parser.add_argument("--palm-smoothing", type=float, default=0.75, help="EMA smoothing factor for palm center (0..1)")
    parser.add_argument("--stable-factor", type=float, default=0.6, help="EMA factor for small jitter changes (0..1)")
    parser.add_argument("--threshold", type=int, default=3, help="Send threshold in degrees for most fingers")
    parser.add_argument("--threshold-fast", type=int, default=3, help="Send threshold in degrees for index/middle")
    parser.add_argument("--model-complexity", type=int, default=0, choices=[0, 1, 2], help="MediaPipe model complexity (0 fastest)")
    args = parser.parse_args()

    time.sleep(0.5)
    run(
        camera_index=args.camera,
        server_url=args.server,
        width=args.width,
        height=args.height,
        show_ui=not args.no_ui,
        smoothing_factor=float(args.smoothing),
        palm_smoothing_factor=float(args.palm_smoothing),
        stable_factor=float(args.stable_factor),
        angle_threshold_default=int(args.threshold),
        angle_threshold_fast=int(args.threshold_fast),
        model_complexity=int(args.model_complexity),
    )


if __name__ == "__main__":
    main()
