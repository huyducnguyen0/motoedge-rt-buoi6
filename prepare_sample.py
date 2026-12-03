"""Tải clip mở có nguồn rõ ràng và chuẩn bị 20 giây, 15 FPS để thử pipeline."""

import hashlib
from pathlib import Path
from urllib.request import Request, urlopen

import cv2

ROOT = Path(__file__).resolve().parent
SOURCE = 'https://upload.wikimedia.org/wikipedia/commons/c/c4/Hanoi_traffic.ogv'
ORIGINAL_SHA1 = '9996aa8c1796830d4d1bcef091c9d2e141a2fedd'


def main():
    folder = ROOT/'data'
    folder.mkdir(exist_ok=True)
    original = folder/'hanoi-original.ogv'
    if not original.exists():
        request = Request(SOURCE,headers={'User-Agent':'MotoEdgeRT/1.0 educational inference example'})
        with urlopen(request,timeout=60) as response:
            original.write_bytes(response.read())
    if hashlib.sha1(original.read_bytes()).hexdigest() != ORIGINAL_SHA1:
        raise ValueError('Downloaded sample checksum differs from Wikimedia source.')
    cap = cv2.VideoCapture(str(original))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or fps <= 0:
        raise ValueError('Could not decode source video.')
    output = folder/'hanoi.mp4'
    writer = cv2.VideoWriter(str(output),cv2.VideoWriter_fourcc(*'mp4v'),15,(400,300))
    if not writer.isOpened():
        cap.release()
        raise ValueError('Could not create sample MP4.')
    source_index = written = 0
    try:
        while written < 300:
            ok,frame = cap.read()
            if not ok:
                break
            if source_index/fps + 1e-6 >= written/15:
                writer.write(frame)
                written += 1
            source_index += 1
    finally:
        cap.release()
        writer.release()
    if written != 300:
        raise ValueError(f'Expected 300 frames, wrote {written}.')
    print(f'Saved {output}, 20 seconds, 300 frames at 15 FPS')


if __name__ == '__main__':
    main()
