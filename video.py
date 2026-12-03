"""Chạy video, tracker, đếm qua vạch và đo các chế độ gọi detector."""

import argparse
import csv
import hashlib
import json
import platform
from pathlib import Path
from time import perf_counter, sleep

import cv2
import numpy as np
import onnxruntime as ort

from detect import MODEL_PATH, PROJECT_DIR, VEHICLE_CLASSES, postprocess, preprocess, save_image
from tracking import LineCounter, Tracker


def should_detect(mode, index, last_index, motion, tracks, axis, position, width, height):
    gap = index - last_index
    if mode == 'every':
        return True
    if mode == 'periodic':
        return gap >= 3
    coordinate = 0 if axis == 'vertical' else 1
    dimension = width if coordinate == 0 else height
    near_line = any(abs(((t.box[0] + t.box[2]) / 2 if coordinate == 0 else t.box[3])
                        / dimension - position) < 0.08 for t in tracks)
    return gap >= 6 or not tracks or motion > 8 or (near_line and gap >= 2)


def draw_frame(frame, tracks, counter, mode, action):
    height, width = frame.shape[:2]
    line = round(counter.position * (width if counter.axis == 'vertical' else height))
    endpoints = ((line, 0), (line, height - 1)) if counter.axis == 'vertical' else ((0, line), (width - 1, line))
    cv2.line(frame, *endpoints, (255, 180, 20), 2)
    for track in tracks:
        x1, y1, x2, y2 = map(round, track.box)
        color = (50, 240, 110) if track.observed else (30, 210, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f'ID {track.track_id}' + ('' if track.observed else ' predicted')
        cv2.putText(frame, label, (max(x1, 0), max(y1 - 4, 40)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    cv2.rectangle(frame, (0, 0), (width, 36), (25, 25, 25), -1)
    text = f"{mode} | {action} | + {counter.counts['negative_to_positive']} / - {counter.counts['positive_to_negative']}"
    cv2.putText(frame, text, (6, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return frame


def run(args):
    if not args.input.is_file():
        raise ValueError(f'Missing input video: {args.input}')
    if any(args.output_dir.resolve() == parent for parent in (args.input.resolve(),)):
        raise ValueError('Output directory must differ from input file.')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = args.output_dir / 'summary.json'
    summary_path.unlink(missing_ok=True)
    cap = cv2.VideoCapture(str(args.input))
    if not cap.isOpened():
        raise ValueError('Could not open video.')
    session = ort.InferenceSession(str(args.model), providers=['CPUExecutionProvider'])
    model_input = session.get_inputs()[0]
    shape = model_input.shape
    if len(shape) != 4 or shape[:2] != [1, 3] or not all(isinstance(v, int) for v in shape[2:]):
        raise ValueError(f'Expected a static NCHW model, got {shape}')
    for _ in range(3):
        session.run(None, {model_input.name: np.zeros(shape, np.float32)})
    source_fps = cap.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(source_fps) or source_fps <= 0:
        raise ValueError('Video has invalid FPS metadata.')
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    video_path = args.output_dir / 'annotated.mp4'
    if video_path.resolve() == args.input.resolve():
        raise ValueError('Output video would overwrite input.')
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*'mp4v'), args.replay_fps, (width, height))
    if not writer.isOpened():
        raise ValueError('Could not create output video.')
    tracker, counter = Tracker(), LineCounter(args.line_axis, args.line_position)
    periods = 1.0 / args.replay_fps
    allowed = VEHICLE_CLASSES if args.classes == 'vehicles' else {3}
    records, events, services, latencies, inference_times = [], [], [], [], []
    previous_thumb = None
    last_detection = -100
    index = dropped = missed = 0
    started = perf_counter()
    try:
        while args.max_frames == 0 or index < args.max_frames:
            read_start = perf_counter()
            ok, frame = cap.read()
            read_end = perf_counter()
            if not ok:
                break
            release = started + index * periods if args.realtime else read_start
            if args.realtime:
                sleep(max(0, release - perf_counter()))
            pipeline_start = perf_counter()
            deadline = release + periods
            timestamp = index / args.replay_fps
            record = {'frame': index, 'source_timestamp_s': index / source_fps,
                      'replay_timestamp_s': timestamp, 'action': 'drop', 'motion': 0,
                      'inference_ms': 0, 'service_ms': 0, 'release_to_overlay_ms': '', 'deadline_miss': 1}
            if args.realtime and pipeline_start >= deadline:
                dropped += 1
                missed += 1
                draw_frame(frame, [], counter, args.mode, 'DROP')
            else:
                thumb = cv2.cvtColor(cv2.resize(frame, (64, 48)), cv2.COLOR_BGR2GRAY)
                motion = 0 if previous_thumb is None else float(cv2.absdiff(thumb, previous_thumb).mean())
                previous_thumb = thumb
                detect_now = should_detect(args.mode, index, last_detection, motion, tracker.tracks,
                                           args.line_axis, args.line_position, width, height)
                detections = None
                inference_ms = 0
                if detect_now:
                    tensor, _, transform = preprocess(frame, shape[2:])
                    inference_start = perf_counter()
                    raw = session.run(None, {model_input.name: tensor})[0]
                    inference_ms = (perf_counter() - inference_start) * 1000
                    decoded, _ = postprocess(raw, frame.shape, transform, args.confidence)
                    detections = [d for d in decoded if d['class_id'] in allowed]
                    last_detection = index
                    inference_times.append(inference_ms)
                tracks = tracker.update(detections, timestamp)
                events.extend(counter.update(tracks, width, height, timestamp))
                action = 'DETECT' if detect_now else 'PREDICT'
                draw_frame(frame, tracks, counter, args.mode, action)
                ready = perf_counter()
                service_ms = ((read_end - read_start) + (ready - pipeline_start)) * 1000
                latency_ms = (ready - release) * 1000
                late = ready > deadline
                missed += int(late)
                services.append(service_ms)
                latencies.append(latency_ms)
                record.update(action=action.lower(), motion=motion, inference_ms=inference_ms,
                              service_ms=service_ms, release_to_overlay_ms=latency_ms, deadline_miss=int(late))
            writer.write(frame)
            records.append(record)
            if index == 0:
                save_image(args.output_dir / 'preview.jpg', frame)
            if index % 150 == 0:
                print(f'{args.mode}: frame {index}, counts {counter.counts}', flush=True)
            index += 1
    finally:
        cap.release()
        writer.release()
    elapsed = perf_counter() - started
    if not records:
        raise ValueError('No video frame was decoded.')
    with (args.output_dir / 'frames.csv').open('w', newline='', encoding='utf-8') as file:
        csv_writer = csv.DictWriter(file, fieldnames=records[0].keys())
        csv_writer.writeheader()
        csv_writer.writerows(records)
    (args.output_dir / 'events.json').write_text(json.dumps(events, indent=2), encoding='utf-8')
    summary = {
        'status': 'complete', 'mode': args.mode, 'execution': 'paced_replay' if args.realtime else 'offline',
        'platform': platform.platform(), 'runtime': ort.__version__, 'providers': session.get_providers(),
        'model_sha256': hashlib.sha256(args.model.read_bytes()).hexdigest(),
        'input_sha256': hashlib.sha256(args.input.read_bytes()).hexdigest(),
        'input_source_fps': source_fps, 'replay_fps': args.replay_fps, 'input_size_wh': [width,height],
        'frames_received': index, 'frames_processed': index-dropped, 'frames_dropped': dropped,
        'detector_calls': len(inference_times), 'total_detector_ms': sum(inference_times),
        'mean_inference_ms': float(np.mean(inference_times)) if inference_times else None,
        'processing_fps': 1000 / float(np.mean(services)) if services else None,
        'delivered_fps_wall': (index-dropped)/elapsed,
        'p95_release_to_overlay_ms': float(np.percentile(latencies,95)) if latencies else None,
        'deadline_miss_fraction': missed/index, 'deadline_ms': periods*1000,
        'counted_classes': args.classes, 'counts': counter.counts,
        'line_axis': args.line_axis, 'line_position': args.line_position,
        'timing_scope': 'Warm-up 3 calls. Latency ends when overlay is ready, before file encoding. All received slots contribute to deadline miss fraction, including dropped slots. p95 uses delivered outputs only. Offline deadline misses describe service budget only.',
        'tracker': 'Greedy same-class IoU/center association with constant-velocity prediction. Observed crossings only. At most one count per ID per direction.',
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=PROJECT_DIR/'data'/'hanoi.mp4')
    parser.add_argument('--model', type=Path, default=MODEL_PATH)
    parser.add_argument('--output-dir', type=Path, default=PROJECT_DIR/'outputs'/'video-every')
    parser.add_argument('--mode', choices=('every','periodic','adaptive'), default='every')
    parser.add_argument('--classes', choices=('motorcycle','vehicles'), default='motorcycle')
    parser.add_argument('--line-axis', choices=('vertical','horizontal'), default='vertical')
    parser.add_argument('--line-position', type=float, default=0.5)
    parser.add_argument('--replay-fps', type=float, default=15)
    parser.add_argument('--confidence', type=float, default=0.25)
    parser.add_argument('--max-frames', type=int, default=0)
    parser.add_argument('--realtime', action='store_true')
    options = parser.parse_args()
    if not 0 < options.line_position < 1 or not 0 < options.confidence < 1:
        parser.error('Line position and confidence must be between 0 and 1.')
    if not np.isfinite(options.replay_fps) or options.replay_fps <= 0 or options.max_frames < 0:
        parser.error('FPS must be positive and max-frames must be nonnegative.')
    run(options)
