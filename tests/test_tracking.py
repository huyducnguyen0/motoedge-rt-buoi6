"""Các ca hồi quy cho đếm qua vạch khi detector bỏ lượt hoặc mất detection."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracking import LineCounter, Tracker
from video import should_detect


def detection(x, class_id=3):
    return {'class_id': class_id, 'label': 'motorcycle', 'bbox_xyxy_pixels': [x,40,x+20,60]}


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tracker = Tracker()
        self.counter = LineCounter('vertical',0.5)

    def step(self, detections, timestamp):
        tracks = self.tracker.update(detections,timestamp)
        self.counter.update(tracks,100,100,timestamp)
        return tracks

    def test_predicted_crossing_waits_for_real_detection(self):
        first_id = self.step([detection(30)],0)[0].track_id
        self.step([detection(36)],0.1)
        self.step(None,0.2)
        self.step(None,0.3)
        self.assertEqual(sum(self.counter.counts.values()),0)
        tracks = self.step([detection(43)],0.4)
        self.assertEqual(tracks[0].track_id,first_id)
        self.assertEqual(self.counter.counts['negative_to_positive'],1)

    def test_missing_detection_is_hidden_but_can_reconnect(self):
        first_id = self.step([detection(30)],0)[0].track_id
        self.assertEqual(self.step([],0.1),[])
        self.assertEqual(self.step([detection(33)],0.2)[0].track_id,first_id)

    def test_expired_track_gets_new_id(self):
        first_id = self.step([detection(30)],0)[0].track_id
        self.assertNotEqual(self.step([detection(30)],1)[0].track_id,first_id)

    def test_repeated_crossing_is_once_per_direction(self):
        for t,x in enumerate([35,39,45,39,35,41,45]):
            self.step([detection(x)],t*0.1)
        self.assertEqual(self.counter.counts,{'negative_to_positive':1,'positive_to_negative':1})

    def test_deadband_does_not_count_jitter(self):
        for t,x in enumerate([39,40,41,40,39]):
            self.step([detection(x)],t*0.1)
        self.assertEqual(sum(self.counter.counts.values()),0)

    def test_different_classes_keep_separate_ids(self):
        tracks = self.step([detection(30),detection(30,2)],0)
        self.assertEqual(len(tracks),2)
        self.assertNotEqual(tracks[0].track_id,tracks[1].track_id)

    def test_scheduler_scans_empty_scene_and_limits_gap(self):
        self.assertTrue(should_detect('adaptive',1,0,0,[],'vertical',0.5,100,100))
        self.step([detection(0)],0)
        self.assertFalse(should_detect('adaptive',1,0,0,self.tracker.tracks,'vertical',0.5,100,100))
        self.assertTrue(should_detect('adaptive',6,0,0,self.tracker.tracks,'vertical',0.5,100,100))


if __name__ == '__main__':
    unittest.main()
