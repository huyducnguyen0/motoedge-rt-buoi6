"""Tracker baseline dùng chuyển động và ghép tham lam, phục vụ học và đối chiếu."""

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Track:
    track_id: int
    class_id: int
    label: str
    box: np.ndarray
    observed_box: np.ndarray
    last_observed: float
    time: float
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4))
    hits: int = 1
    observed: bool = True


def box_iou(first, second):
    overlap = np.maximum(0, np.minimum(first[2:], second[2:]) - np.maximum(first[:2], second[:2]))
    intersection = float(np.prod(overlap))
    area_first = float(np.prod(np.maximum(0, first[2:] - first[:2])))
    area_second = float(np.prod(np.maximum(0, second[2:] - second[:2])))
    return intersection / max(area_first + area_second - intersection, 1e-6)


class Tracker:
    def __init__(self, max_age=0.8):
        self.tracks = []
        self.next_id = 1
        self.max_age = max_age

    def update(self, detections, timestamp):
        # None thể hiện chủ động bỏ lượt dò. [] thể hiện đã dò nhưng không thấy xe.
        self.tracks = [t for t in self.tracks if timestamp - t.last_observed <= self.max_age]
        for track in self.tracks:
            track.box = track.box + track.velocity * (timestamp - track.time)
            track.time = timestamp
            track.observed = False
        if detections is None:
            return self.tracks

        candidates = []
        for ti, track in enumerate(self.tracks):
            for di, detection in enumerate(detections):
                if track.class_id != detection['class_id']:
                    continue
                box = np.asarray(detection['bbox_xyxy_pixels'])
                overlap = box_iou(track.box, box)
                distance = np.linalg.norm((track.box[:2] + track.box[2:] - box[:2] - box[2:]) / 2)
                diagonal = max(np.linalg.norm(track.box[2:] - track.box[:2]), 1)
                area_ratio = np.prod(box[2:] - box[:2]) / max(np.prod(track.box[2:] - track.box[:2]), 1)
                if 0.25 <= area_ratio <= 4 and (overlap >= 0.1 or distance / diagonal <= 0.5):
                    candidates.append((overlap - distance / diagonal * 0.1, ti, di))
        matched_tracks, matched_detections = set(), set()
        for _, ti, di in sorted(candidates, reverse=True):
            if ti in matched_tracks or di in matched_detections:
                continue
            track = self.tracks[ti]
            box = np.asarray(detections[di]['bbox_xyxy_pixels'], dtype=float)
            dt = max(timestamp - track.last_observed, 1e-6)
            track.velocity = 0.5 * track.velocity + 0.5 * (box - track.observed_box) / dt
            track.box = box.copy()
            track.observed_box = box.copy()
            track.last_observed = timestamp
            track.hits += 1
            track.observed = True
            matched_tracks.add(ti)
            matched_detections.add(di)
        for di, detection in enumerate(detections):
            if di in matched_detections:
                continue
            box = np.asarray(detection['bbox_xyxy_pixels'], dtype=float)
            self.tracks.append(Track(self.next_id, detection['class_id'], detection['label'],
                                     box.copy(), box.copy(), timestamp, timestamp))
            self.next_id += 1
        return [t for t in self.tracks if t.observed]


class LineCounter:
    def __init__(self, axis='vertical', position=0.5, deadband=0.01):
        self.axis, self.position, self.deadband = axis, position, deadband
        self.sides = {}
        self.counted = set()
        self.counts = {'negative_to_positive': 0, 'positive_to_negative': 0}

    def update(self, tracks, width, height, timestamp):
        events = []
        index = 0 if self.axis == 'vertical' else 1
        dimension = width if index == 0 else height
        for track in tracks:
            if not track.observed:
                continue
            anchor = [(track.box[0] + track.box[2]) / 2, track.box[3]]
            distance = anchor[index] - self.position * dimension
            if abs(distance) <= self.deadband * dimension + 1e-6:
                continue
            side = 1 if distance > 0 else -1
            previous = self.sides.get(track.track_id)
            self.sides[track.track_id] = side
            if previous is None or previous == side or track.hits < 2:
                continue
            direction = 'negative_to_positive' if side > 0 else 'positive_to_negative'
            key = (track.track_id, direction)
            if key in self.counted:
                continue
            self.counted.add(key)
            self.counts[direction] += 1
            events.append({'track_id': track.track_id, 'label': track.label,
                           'direction': direction, 'timestamp_s': timestamp})
        return events
