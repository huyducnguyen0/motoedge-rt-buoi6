"""Tải model và clip đúng phiên bản của bộ nộp, xác minh SHA-256 trước khi lưu."""

import hashlib
from pathlib import Path
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
RELEASE = 'https://github.com/huyducnguyen0/motoedge-rt-buoi6/releases/download/v0.3.0'
ARTIFACTS = [
    ('yolo26n.onnx', ROOT/'models'/'yolo26n.onnx',
     '236833a5d62c4ef098b44530fc4a1b9ae9c1a5be7236dcecc6dd634150d2f17e'),
    ('hanoi.mp4', ROOT/'data'/'hanoi.mp4',
     '386478446b6a13bab1ce103fc36a7885a6403976a8ec70784f28d0c2f68c0c5e'),
]


def main():
    for name, destination, expected in ARTIFACTS:
        if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == expected:
            print('Verified',destination)
            continue
        destination.parent.mkdir(parents=True,exist_ok=True)
        temporary = destination.with_suffix(destination.suffix+'.download')
        try:
            digest = hashlib.sha256()
            with urlopen(f'{RELEASE}/{name}',timeout=60) as source, temporary.open('wb') as output:
                while chunk := source.read(1024*1024):
                    output.write(chunk)
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError(f'SHA-256 mismatch for {name}')
            temporary.replace(destination)
            print('Downloaded and verified',destination)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
