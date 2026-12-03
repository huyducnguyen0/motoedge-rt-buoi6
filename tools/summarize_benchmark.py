"""Đối chiếu log từng frame với summary rồi tạo bảng tổng hợp có thể tái lập."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    runs = []
    for path in sorted(args.runs.glob('*/summary.json')):
        run = json.loads(path.read_text(encoding='utf-8'))
        if run.get('status') != 'complete':
            raise ValueError(f'Incomplete run: {path}')
        with (path.parent/'frames.csv').open(encoding='utf-8',newline='') as file:
            rows = list(csv.DictReader(file))
        with (path.parent/'events.csv').open(encoding='utf-8',newline='') as file:
            events = list(csv.DictReader(file))
        assert [int(row['frame']) for row in rows] == list(range(run['frames_received'])),path
        processed = [row for row in rows if row['action'] != 'drop']
        detector = [row for row in rows if row['action'] == 'detect']
        assert len(processed) == run['frames_processed'],path
        assert len(rows)-len(processed) == run['frames_dropped'],path
        assert len(detector) == run['detector_calls'],path
        assert abs(sum(int(r['deadline_miss']) for r in rows)/len(rows)-run['deadline_miss_fraction']) < 1e-8,path
        latencies = sorted(float(row['release_to_draw_ms']) for row in processed)
        assert abs(latencies[math.ceil(len(latencies)*.95)-1]-run['p95_release_to_draw_ms']) < .002,path
        mean_inference = sum(float(row['inference_ms']) for row in detector)/len(detector)
        assert abs(mean_inference-run['mean_inference_ms']) < .002,path
        counts = Counter(event['direction'] for event in events)
        assert counts['positive'] == run['positive_count'] and counts['negative'] == run['negative_count'],path
        assert len({(e['track_id'],e['direction']) for e in events}) == len(events),path
        run['run_id'] = path.parent.name
        runs.append(run)
    groups = {mode:[run for run in runs if run['mode']==mode] for mode in ('every','periodic','adaptive')}
    assert all(group for group in groups.values()),'All three modes are required'
    output = []
    for mode,group in groups.items():
        output.append({
            'mode':mode, 'runs':len(group),
            'median_inference_ms':median(r['mean_inference_ms'] for r in group),
            'median_delivered_fps':median(r['delivered_fps_wall'] for r in group),
            'median_p95_ms':median(r['p95_release_to_draw_ms'] for r in group),
            'median_deadline_miss_percent':median(r['deadline_miss_fraction']*100 for r in group),
            'median_dropped_frames':median(r['frames_dropped'] for r in group),
            'min_positive_count':min(r['positive_count'] for r in group),
            'max_positive_count':max(r['positive_count'] for r in group),
            'min_detector_calls':min(r['detector_calls'] for r in group),
            'max_detector_calls':max(r['detector_calls'] for r in group),
        })
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('w',encoding='utf-8',newline='') as file:
        writer = csv.DictWriter(file,fieldnames=output[0].keys())
        writer.writeheader()
        writer.writerows(output)
    args.output.with_suffix('.json').write_text(json.dumps({'validated_runs':len(runs),'summary':output},indent=2),encoding='utf-8')
    print(json.dumps(output,indent=2))
    print('Validated all per-frame and crossing logs:',len(runs),'runs')


if __name__ == '__main__':
    main()
