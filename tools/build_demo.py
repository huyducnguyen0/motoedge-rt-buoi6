"""Dựng video thuyết minh bằng chữ từ ba bản ghi màn hình QDC và log đo."""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
W,H,FPS = 1080,1920,30
BG,INK,ACCENT = '#f5f7fa','#172338','#1a5678'
NAMES = {'every':'Dò mọi frame','periodic':'Dò mỗi 3 frame','adaptive':'Lịch thích nghi'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recordings',type=Path,required=True)
    parser.add_argument('--benchmark',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'demo'/'MotoEdgeRT_Demo.mp4')
    parser.add_argument('--work',type=Path,default=ROOT/'.tools'/'demo-work')
    parser.add_argument('--font',type=Path,default=Path('C:/Windows/Fonts/segoeui.ttf'))
    args = parser.parse_args()
    args.work.mkdir(parents=True,exist_ok=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    font_path = str(args.font) if args.font.exists() else 'DejaVuSans.ttf'
    fonts = {size:ImageFont.truetype(font_path,size) for size in (26,30,34,38,42,46,52,60,72)}

    def wrapped(draw,text,x,y,size=42,width=920,fill=INK,spacing=14):
        words = text.split()
        lines, current = [], ''
        for word in words:
            trial = (current+' '+word).strip()
            if current and draw.textlength(trial,font=fonts[size]) > width:
                lines.append(current)
                current = word
            else:
                current = trial
        if current:
            lines.append(current)
        for line in lines:
            draw.text((x,y),line,font=fonts[size],fill=fill)
            y += size+spacing
        return y

    def page(title):
        frame = Image.new('RGB',(W,H),BG)
        draw = ImageDraw.Draw(frame)
        draw.text((70,65),'MotoEdge RT',font=fonts[34],fill=ACCENT)
        wrapped(draw,title,70,150,size=60,width=940)
        return frame,draw

    intro,draw = page('Đếm xe máy trên Android Snapdragon')
    y = 410
    for text in (
        'Bài tập buổi 6 · Computer Vision on Edge AI',
        'APK 0.3.0 chạy trên thiết bị Qualcomm Device Cloud.',
        'Đầu vào là clip giao thông lưu ngay trên Android.',
        'YOLO phát hiện xe. Tracker giữ ID. Bộ đếm xác nhận lượt qua vạch.',
    ):
        y = wrapped(draw,text,70,y,size=42)+55
    wrapped(draw,'Bản ghi màn hình phát ở tốc độ gốc. Phần suy luận chạy trên CPU của thiết bị.',70,1610,size=34)

    architecture,draw = page('Một frame đi qua những bước nào?')
    y = 380
    for label in ('Video trên Android','Giải mã khung hình','Chọn dò hoặc dự đoán',
                  'RGB, chuẩn hóa, tensor 640','YOLO ONNX và hậu xử lý',
                  'Tracker và đếm qua vạch','Giao diện, CSV và JSON'):
        draw.rounded_rectangle((70,y,1010,y+112),radius=18,fill='#e6edf4')
        draw.text((100,y+28),label,font=fonts[42],fill=INK)
        y += 155
    wrapped(draw,'Replay mục tiêu 15 FPS. Mỗi slot có ngân sách khoảng 66,67 ms.',70,1590,size=38)
    wrapped(draw,'Khung xanh là quan sát. Khung vàng là vị trí tracker dự đoán.',70,1740,size=30)

    benchmark = [json.loads(p.read_text(encoding='utf-8')) for p in args.benchmark.glob('*/summary.json')]
    groups = {mode:[r for r in benchmark if r.get('status')=='complete' and r.get('mode')==mode] for mode in NAMES}
    if any(not group for group in groups.values()):
        raise ValueError('Benchmark data must contain all three modes.')
    results,draw = page('Đọc kết quả cùng giới hạn')
    caption = ('Ba lượt demo có quay màn hình. Số đo lấy từ log của từng lượt.'
        if args.benchmark.resolve() == args.recordings.resolve()
        else 'Số đo trên thiết bị. Bảng dùng trung vị của các lần chạy cùng chế độ.')
    wrapped(draw,caption,70,360,size=38)
    x_positions = (70,360,540,720,900)
    for x,text in zip(x_positions,('Chế độ','Infer.','FPS','p95','Trễ')):
        draw.text((x,550),text,font=fonts[34],fill=ACCENT)
    y = 640
    for mode,group in groups.items():
        values = (NAMES[mode].replace('Dò ',''),f'{median(r["mean_inference_ms"] for r in group):.1f}',
                  f'{median(r["delivered_fps_wall"] for r in group):.2f}',
                  f'{median(r["p95_release_to_draw_ms"] for r in group):.1f}',
                  f'{median(r["deadline_miss_fraction"] for r in group)*100:.1f}%')
        for x,text in zip(x_positions,values):
            draw.text((x,y),text,font=fonts[30],fill=INK)
        y += 100
    wrapped(draw,'Inference và p95 tính bằng ms. p95 đo từ mốc phát đến khi giao diện vẽ xong.',70,1000,size=34)
    wrapped(draw,'Tỷ lệ trễ tính cả frame xử lý xong muộn và frame bị bỏ. Luồng màn hình về Windows nằm ngoài phép đo.',70,1180,size=34)
    wrapped(draw,'Số đếm còn nhạy với ID bị đổi và che khuất. Cần nhãn thật để đánh giá độ chính xác.',70,1410,size=38)
    wrapped(draw,'Video nguồn © Nick Nguyen · CC BY-SA 2.0. Trích đoạn đã thêm khung, ID và bộ đếm.',70,1630,size=30)
    wrapped(draw,'github.com/huyducnguyen0/motoedge-rt-buoi6',70,1795,size=26)

    normalized = {}
    for mode in NAMES:
        source = args.recordings/f'{mode}-01'/'screen.mp4'
        if not source.is_file():
            raise ValueError(f'Missing real QDC recording {source}')
        output = args.work/f'{mode}-30fps.mp4'
        subprocess.run([ffmpeg,'-y','-i',str(source),'-t','30','-vf','fps=30',
            '-an','-c:v','libx264','-preset','veryfast','-crf','19',str(output)],
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
        normalized[mode] = output

    error_path = args.work/'ffmpeg-encode.log'
    error_log = error_path.open('wb')
    encoder = subprocess.Popen([ffmpeg,'-y','-f','rawvideo','-pix_fmt','rgb24',
        '-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264',
        '-preset','veryfast','-crf','22','-pix_fmt','yuv420p','-movflags','+faststart',
        '-metadata','title=MotoEdge RT - Demo tren Qualcomm Device Cloud',
        '-metadata','comment=Source video Nick Nguyen, CC BY-SA 2.0; actual Android screen recordings; 150-second annotated walkthrough.',
        str(args.output)],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=error_log)

    def static(frame,seconds):
        data = frame.tobytes()
        for _ in range(seconds*FPS):
            encoder.stdin.write(data)

    try:
        static(intro,15)
        static(architecture,15)
        for mode in NAMES:
            cap = cv2.VideoCapture(str(normalized[mode]))
            base = Image.new('RGB',(W,H),BG)
            draw = ImageDraw.Draw(base)
            draw.text((60,28),NAMES[mode],font=fonts[52],fill=INK)
            draw.text((60,100),'Bản ghi màn hình Android QDC · tốc độ gốc',font=fonts[30],fill=ACCENT)
            draw.text((60,1840),'Model 640 · ONNX Runtime CPU · APK 0.3.0',font=fonts[30],fill=INK)
            last = None
            for index in range(30*FPS):
                ok,frame = cap.read()
                if ok:
                    last = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                if last is None:
                    raise ValueError('Recording contains no decodable frame.')
                picture = Image.fromarray(last)
                picture.thumbnail((960,1650),Image.Resampling.LANCZOS)
                canvas = base.copy()
                canvas.paste(picture,((W-picture.width)//2,170))
                encoder.stdin.write(canvas.tobytes())
            cap.release()
            print('Rendered',mode,flush=True)
        static(results,30)
    finally:
        encoder.stdin.close()
    code = encoder.wait()
    error_log.close()
    if code:
        raise RuntimeError(error_path.read_text(errors='replace')[-2000:])
    check = cv2.VideoCapture(str(args.output))
    count,fps = check.get(cv2.CAP_PROP_FRAME_COUNT),check.get(cv2.CAP_PROP_FPS)
    check.release()
    if abs(count/fps-150) > 0.1:
        raise ValueError('Demo duration must be 150 seconds.')
    print(args.output,'150 seconds',flush=True)


if __name__ == '__main__':
    main()
