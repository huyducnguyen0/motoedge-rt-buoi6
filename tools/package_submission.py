"""Đóng ZIP bộ nộp từ source đã commit và các artifact được chỉ định rõ."""

import argparse
import hashlib
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

import cv2


ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'submission'/'MotoEdgeRT_Buoi6_Submission.zip')
    args = parser.parse_args()
    source = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0')
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():
        raise ValueError('Commit the source and evidence before packaging.')
    entries = {name:ROOT/name for name in source if name}
    entries.update({
        'models/yolo26n.onnx':ROOT/'models'/'yolo26n.onnx',
        'data/hanoi.mp4':ROOT/'data'/'hanoi.mp4',
        'app/MotoEdgeRT-0.3.0-debug.apk':ROOT/'android'/'app'/'build'/'outputs'/'apk'/'debug'/'app-debug.apk',
        'demo/MotoEdgeRT_Demo.mp4':ROOT/'demo'/'MotoEdgeRT_Demo.mp4',
        'report/BaoCao_MotoEdgeRT.docx':ROOT/'docs'/'report'/'BaoCao_MotoEdgeRT.docx',
        'report/BaoCao_MotoEdgeRT.pdf':ROOT/'docs'/'report'/'BaoCao_MotoEdgeRT.pdf',
    })
    for name,path in entries.items():
        if not path.is_file():
            raise FileNotFoundError(path)
        if path.suffix.lower() in ('.pem','.key') or any(part in ('.tools','.venv','.git','outputs') for part in Path(name).parts):
            raise ValueError(f'Excluded file in submission: {name}')
    model_hash = sha256(entries['models/yolo26n.onnx'])
    assert model_hash == '236833a5d62c4ef098b44530fc4a1b9ae9c1a5be7236dcecc6dd634150d2f17e'
    with ZipFile(entries['app/MotoEdgeRT-0.3.0-debug.apk']) as apk:
        assert hashlib.sha256(apk.read('assets/yolo26n.onnx')).hexdigest() == model_hash
        assert 'lib/arm64-v8a/libonnxruntime.so' in apk.namelist()
    cap = cv2.VideoCapture(str(entries['demo/MotoEdgeRT_Demo.mp4']))
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    assert 120 <= duration <= 300,duration
    for required in ('README.md','docs/SUBMISSION_CHECKLIST.md','evidence/qdc/benchmark-summary.csv'):
        assert required in entries,required
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temporary = args.output.with_suffix('.zip.part')
    prefix = 'MotoEdgeRT_Buoi6/'
    checksums = []
    with ZipFile(temporary,'w',ZIP_DEFLATED,compresslevel=6) as archive:
        for name,path in sorted(entries.items()):
            archive.write(path,prefix+name)
            checksums.append(f'{sha256(path)}  {name}')
        commit_text = f'{commit}\nhttps://github.com/huyducnguyen0/motoedge-rt-buoi6/commit/{commit}\n'
        archive.writestr(prefix+'SOURCE_COMMIT.txt',commit_text)
        checksums.append(f'{hashlib.sha256(commit_text.encode()).hexdigest()}  SOURCE_COMMIT.txt')
        archive.writestr(prefix+'SHA256SUMS.txt','\n'.join(checksums)+'\n')
    with ZipFile(temporary) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(entries)+2
    temporary.replace(args.output)
    args.output.with_suffix('.zip.sha256').write_text(f'{sha256(args.output)}  {args.output.name}\n',encoding='ascii')
    print(args.output)
    print('Verified',len(entries),'files, model inside APK, demo duration',duration,'seconds')


if __name__ == '__main__':
    main()
