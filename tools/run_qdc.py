"""Thu log các lần chạy APK đang cài trên một thiết bị QDC đã nối qua ADB."""

import argparse
import json
from pathlib import Path
import subprocess
import shutil
import time


ROOT = Path(__file__).resolve().parents[1]
REMOTE_RUNS = '/sdcard/Android/data/vn.motoedge.rt/files/runs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=5038)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--adb', default=shutil.which('adb') or str(ROOT/'.tools'/'android-sdk'/'platform-tools'/'adb.exe'))
    parser.add_argument('--output', type=Path, default=ROOT/'outputs'/'qdc'/'benchmark')
    parser.add_argument('--record', action='store_true')
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('repeats must be positive')
    adb = [args.adb, '-P',str(args.port),'-s',args.serial]

    def call(*command, check=True, timeout=30):
        read_only = command[:2] in (('shell','ls'),('shell','cat')) or command[0] in ('exec-out','pull')
        attempts = 3 if read_only else 1
        for attempt in range(attempts):
            try:
                result = subprocess.run(adb+list(command),capture_output=True,timeout=timeout)
                break
            except subprocess.TimeoutExpired:
                if attempt == attempts-1:
                    raise
                print('Retrying read command after ADB timeout',flush=True)
                time.sleep(1)
        if check and result.returncode:
            raise RuntimeError(result.stderr.decode(errors='replace') + result.stdout.decode(errors='replace'))
        return result

    def list_runs():
        result = call('shell','ls','-1',REMOTE_RUNS,check=False)
        return {name.strip() for name in result.stdout.decode().splitlines() if name.strip()}

    args.output.mkdir(parents=True,exist_ok=True)
    modes = ['every','periodic','adaptive']
    numbers = dict.fromkeys(modes,0)
    summaries = []
    for repeat in range(args.repeats):
        order = modes[repeat % 3:] + modes[:repeat % 3]
        for mode in order:
            numbers[mode] += 1
            label = f'{mode}-{numbers[mode]:02d}'
            destination = args.output/label
            if destination.exists():
                saved = destination/'summary.json'
                if saved.is_file():
                    existing = json.loads(saved.read_text(encoding='utf-8'))
                    if existing.get('status') == 'complete' and existing.get('app_version') == '0.3.0':
                        existing['local_run'] = label
                        summaries.append(existing)
                        print('Reusing completed',label,flush=True)
                        continue
                raise ValueError(f'Incomplete output directory {destination}. Choose a fresh output directory.')
            before = list_runs()
            recording = None
            remote_video = f'/data/local/tmp/motoedge-{int(time.time())}-{label}.mp4'
            try:
                if args.record:
                    recording = subprocess.Popen(adb+['shell','screenrecord','--size','720x1600',
                        '--bit-rate','2500000','--time-limit','32',remote_video],
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                    time.sleep(1)
                    if recording.poll() is not None:
                        raise RuntimeError(recording.communicate()[1].decode(errors='replace'))
                try:
                    call('shell','am','start','-n','vn.motoedge.rt/.MainActivity','--es','mode',mode,'--ez','autoplay','true')
                except subprocess.TimeoutExpired:
                    print('Start response timed out; checking for a new run before another launch',flush=True)
                print(f'Started {label}',flush=True)
                deadline = time.monotonic()+100
                run_name = None
                summary = None
                while time.monotonic() < deadline:
                    names = list_runs()-before
                    candidates = sorted(name for name in names if name.endswith('-'+mode))
                    if candidates:
                        run_name = candidates[-1]
                        result = call('shell','cat',f'{REMOTE_RUNS}/{run_name}/summary.json',check=False)
                        if result.returncode == 0:
                            try:
                                summary = json.loads(result.stdout.decode())
                            except json.JSONDecodeError:
                                summary = None
                            if summary and summary.get('status') in ('complete','error','cancelled'):
                                break
                    time.sleep(1)
                if summary is None or summary.get('status') != 'complete':
                    raise RuntimeError(f'{label} did not complete: {summary}')
                if summary.get('app_version') != '0.3.0':
                    raise RuntimeError(f'Expected APK 0.3.0, got {summary.get("app_version")}')
                call('pull',f'{REMOTE_RUNS}/{run_name}',str(destination))
                if args.record:
                    _, errors = recording.communicate(timeout=45)
                    if recording.returncode:
                        raise RuntimeError(errors.decode(errors='replace'))
                    call('pull',remote_video,str(destination/'screen.mp4'),timeout=90)
                try:
                    screenshot = subprocess.run(adb+['exec-out','screencap','-p'],
                        capture_output=True,timeout=12,check=True)
                    (destination/'screen.png').write_bytes(screenshot.stdout)
                except (subprocess.TimeoutExpired,subprocess.CalledProcessError):
                    print('Screenshot unavailable; completed run logs are saved',flush=True)
                summary['local_run'] = label
                summaries.append(summary)
                (args.output/'runs.json').write_text(json.dumps(summaries,indent=2),encoding='utf-8')
                print(f'Completed {label}: {summary["mean_inference_ms"]:.2f} ms, '
                      f'{summary["delivered_fps_wall"]:.2f} FPS, '
                      f'counts +{summary["positive_count"]}/-{summary["negative_count"]}',flush=True)
            finally:
                if recording is not None and recording.poll() is None:
                    recording.terminate()
    print('Saved',args.output,flush=True)


if __name__ == '__main__':
    main()
