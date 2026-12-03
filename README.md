# MotoEdge RT

Ứng dụng Android phát hiện, bám vết và đếm lượt xe máy qua vạch trong video giao thông. Mô hình chạy trực tiếp trên CPU của thiết bị Snapdragon tại Qualcomm Device Cloud. Bộ lập lịch thử ba cách gọi detector để quan sát quan hệ giữa chi phí xử lý, độ trễ và số đếm.

Phiên bản nộp bài 0.3.0 đã chạy hết video 20 giây trên QDC. Thiết bị báo `QUALCOMM Art for arm64`, SoC `SM8975`, Android `17`. Model chạy bằng ONNX Runtime CPU, bốn intra-op threads. APK đã build, kiểm tra chữ ký, hoàn thành lint với 0 lỗi chặn build và kiểm tra lõi Java trên JVM. Các số đếm trong log là dự đoán, cần nhãn độc lập để đánh giá độ chính xác.

[Mã nguồn GitHub](https://github.com/huyducnguyen0/motoedge-rt-buoi6) và [bộ phát hành 0.3.0](https://github.com/huyducnguyen0/motoedge-rt-buoi6/releases/tag/v0.3.0).

## Chạy bản nộp

APK dành cho Android 10 trở lên, arm64-v8a. Cài APK, mở **MotoEdge RT**, chọn **Video mẫu**, giữ **Xe máy**, **Vạch dọc**, vị trí **50%**, chọn **Dò mọi frame** rồi bấm **Chạy**. Sau khi hoàn thành, app hiển thị số đếm, thời gian inference, FPS đầu ra và p95. Bấm **Xuất log ZIP** để lưu CSV/JSON. Chạy tiếp hai chế độ còn lại với cùng clip và vạch để đối chiếu.

ZIP nộp bài có sẵn trọng số trong `models/` và clip trong `data/`. Khi clone repo, tải đúng hai file bằng lệnh sau rồi chạy bài thực hành.

```powershell
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' download_artifacts.py
& '.\.venv\Scripts\python.exe' detect.py
```

## Kiến trúc ứng dụng

```mermaid
flowchart TD
    A[Video Android] --> B[Giải mã frame theo lịch 15 FPS]
    B --> C[Bộ lập lịch detector]
    C --> D[Resize giữ tỉ lệ, RGB, chuẩn hóa, NCHW]
    D --> E[YOLO ONNX 640 trên CPU]
    E --> F[Lọc confidence và NMS]
    F --> G[Tracker và dự đoán chuyển động]
    C -->|Bỏ lượt dò| G
    G --> H[Đếm qua vạch]
    H --> I[Giao diện và log]
```

Detector nhận float32 `[1,3,640,640]` và trả `[1,84,8400]`. Dùng confidence 0,25, NMS cùng lớp ở IoU 0,50. Tracker tự cài ghép tham lam các khung cùng lớp, dùng vận tốc để dự đoán giữa các lượt dò. Lượt qua vạch cần detection thật, tối thiểu hai lần quan sát và vượt vùng đệm 1% quanh vạch. Mỗi ID được tính một lượt theo mỗi hướng. Bản này dùng model 640 và lịch theo thời gian. [Thông tin model](models/MODEL_CARD.md).

## Các mốc thực hành

| Mốc | Học gì và làm gì | Kết quả cần kiểm tra |
|---|---|---|
| 1 | Ảnh, tensor, tiền xử lý, inference, hậu xử lý | Ảnh khoanh xe và JSON khớp nhau |
| 2 | Đọc video thành chuỗi khung hình, xử lý từng khung | Video có khung xe và log theo frame |
| 3 | Giữ ID xe, xác định xe qua vạch và hướng qua | Bộ đếm đối chiếu với số lượt đếm thủ công |
| 4 | Đưa pipeline vào APK, chạy video trên Android QDC | APK chạy trên Snapdragon, log và video demo |
| 5 | Đo baseline trên thiết bị, thử các cấu hình model khả dụng | Thời gian inference, FPS, độ trễ, lỗi đếm |
| 6 | Thiết kế lịch chạy detector, so sánh với lịch cố định | Bảng kết quả trên video giữ riêng để đánh giá |
| 7 | Tổng hợp kết quả và hướng dẫn tái lập | Repo GitHub, model, README, APK, video 2–5 phút, báo cáo |

Mỗi mốc gồm giải thích đầu vào và đầu ra, chạy mã nguồn, đọc kết quả, rồi kiểm tra một tình huống thay đổi. Mục tiêu ban đầu là video camera cố định và một vạch đếm. Mốc 5 quyết định có đủ lợi ích để kết hợp 320/640 hay chỉ thay đổi tần suất dò. Bản hiện tại dùng model 640 và thử tần suất dò. GPU/DSP/NPU được chọn sau khi kiểm tra tương thích trên thiết bị.

## Bài thực hành 1

Model của bộ nộp nằm trong `models/yolo26n.onnx`, tải lại bằng `download_artifacts.py` khi clone GitHub. Chương trình cũng hỗ trợ file ở thư mục cha như bài thực hành trước. SHA-256 của model đã chạy được ghi trong mỗi `results.json` để đối chiếu.

Ảnh mẫu nằm ở `data/street.jpg`. Chương trình nhận ảnh, chuẩn bị tensor, gọi model và vẽ các phương tiện được phát hiện.

Mở PowerShell và chạy lần đầu bằng lệnh sau. Script dùng Python 3.12 đã có trên máy, tạo môi trường `.venv` trong dự án và cài thư viện tại đó.

```powershell
Set-Location 'D:\AI\EdgeAI\motoedge-rt'
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

`ExecutionPolicy Bypass` chỉ áp dụng cho tiến trình PowerShell chạy script này. Có thể chạy từng lệnh tương đương để nhìn rõ các bước.

```powershell
Set-Location 'D:\AI\EdgeAI\motoedge-rt'
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' detect.py
```

Các lần chạy tiếp theo chỉ cần lệnh cuối cùng. Mỗi lần chạy lại vào cùng thư mục output sẽ cập nhật kết quả của lần trước. Dùng `--output-dir` để lưu riêng từng thí nghiệm.

## Đọc từng bước trong detect.py

1. `main()` đọc ảnh. Ảnh gốc có chiều rộng 3984 và chiều cao 2656 pixel. OpenCV biểu diễn ảnh bằng mảng số với ba kênh màu theo thứ tự BGR.
2. `preprocess()` thu nhỏ ảnh nhưng giữ tỉ lệ, thêm viền xám để đủ 640×640, đổi màu sang RGB và chia giá trị màu cho 255. Kết quả có shape `[1, 3, 640, 640]`. Bốn chiều lần lượt là số ảnh, số kênh màu, chiều cao và chiều rộng.
3. `session.run()` gọi ONNX Runtime để tính dự đoán từ các trọng số đã có trong file model. Lần này model chạy bằng CPU. Output thực tế của file đang dùng có shape `[1, 84, 8400]`.
4. `postprocess()` đọc 8400 ứng viên. Mỗi ứng viên gồm 4 giá trị vị trí và 80 điểm lớp. Hàm chọn lớp có điểm cao nhất, lọc theo ngưỡng và dùng NMS để giảm các khung cùng lớp chồng lấn. Sau đó hàm đưa tọa độ từ ảnh model về ảnh gốc.
5. `annotate()` vẽ các khung đã chọn. `#1`, `#2` là số thứ tự trong một ảnh. Đến mốc tracking, mình sẽ thêm ID tồn tại qua nhiều khung hình.

Tên 80 lớp sử dụng thứ tự COCO của Ultralytics. Model hiện có output 80 lớp và thiếu metadata tên lớp. Việc giải mã dùng thứ tự COCO như notebook bài trước. Khi thay bằng model tự huấn luyện cần xác nhận lại số lớp và thứ tự nhãn.

Tài liệu đầu ra ONNX và danh sách nhãn dùng để đối chiếu. [ONNX output format](https://docs.ultralytics.com/integrations/onnx#output-format) và [COCO names](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/cfg/datasets/coco.yaml).

## Mở các kết quả

Sau khi chạy, xem thư mục `outputs/lesson-01/`.

| File | Ý nghĩa |
|---|---|
| `detections.jpg` | Ảnh gốc được thêm các khung phương tiện |
| `model-input.jpg` | Ảnh 640×640 sau thu nhỏ và thêm viền |
| `results.json` | Nhãn, điểm, tọa độ, số lượng, cấu hình và thông tin runtime |
| `raw-output.npy` | Output số học trực tiếp từ model, trước lọc và NMS |

Với ảnh mẫu và ngưỡng 0,25, kết quả đã chạy trước đó phát hiện 2 ô tô, 1 xe máy và 3 người. Chế độ mặc định `vehicles` vẽ 3 phương tiện. Số lượng này phản ánh dự đoán trên ảnh và ngưỡng đã chọn. Đánh giá độ chính xác cần nhãn thật làm đối chiếu.

Một phần kết quả của xe máy có dạng sau. Tọa độ được làm tròn cho dễ đọc.

```json
{
  "class_id": 3,
  "label": "motorcycle",
  "confidence": 0.587,
  "bbox_xyxy_pixels": [1034, 1267, 2559, 2633]
}
```

Hai giá trị đầu là góc trên trái và hai giá trị sau là góc dưới phải, tính bằng pixel ảnh gốc. `confidence` là điểm model dùng để xếp hạng/lọc dự đoán. Muốn biết độ chính xác của hệ thống, mình cần chạy trên dữ liệu có nhãn rồi so sánh dự đoán với nhãn thật.

Để đọc tensor bằng Python, chạy lệnh dưới đây trong thư mục dự án.

```powershell
& '.\.venv\Scripts\python.exe' -c "import numpy as np; a=np.load('outputs/lesson-01/raw-output.npy'); print(a.shape); print(a[0, :4, 0])"
```

## Thực nghiệm đầu tiên

Chạy ba ngưỡng vào ba thư mục riêng để quan sát khung nào bị giữ hoặc loại. Mã nguồn và ảnh đầu vào giống nhau, chỉ ngưỡng thay đổi.

```powershell
& '.\.venv\Scripts\python.exe' detect.py --confidence 0.25 --output-dir outputs/conf-025
& '.\.venv\Scripts\python.exe' detect.py --confidence 0.60 --output-dir outputs/conf-060
& '.\.venv\Scripts\python.exe' detect.py --confidence 0.90 --output-dir outputs/conf-090
```

Kết quả mong đợi với ảnh mẫu là 3, 2 và 0 khung phương tiện. Xe máy có điểm khoảng 0,587 nên bị loại ở ngưỡng 0,60. Hai ô tô cũng bị loại ở ngưỡng 0,90. Số lượng ít đi cho thấy tác dụng của bộ lọc. Muốn kết luận tốt hơn hay kém hơn phải đối chiếu từng vật với nhãn thật.

Để nhìn cả người đi xe, thêm `--classes all`. Để chỉ khoanh xe máy, thêm `--classes motorcycle`. Để dùng ảnh của mình, thêm `--input` cùng đường dẫn ảnh.

Mốc 1 hoàn thành khi có thể giải thích vì sao ảnh cần đổi thành tensor, vì sao cần hậu xử lý và vì sao cùng một model có thể hiện số khung khác nhau khi đổi ngưỡng.

## Phép đo hiện tại và phép đo trên thiết bị

`single_run_timing_ms` ghi thời gian tiền xử lý, một lượt inference đầu tiên và hậu xử lý trên CPU Windows. Việc khởi tạo model, đọc ảnh, vẽ và ghi file được tính ngoài phạm vi đó. Các giá trị này giúp quan sát pipeline. Benchmark Android sau này sẽ thêm warm-up, nhiều lượt chạy, độ trễ toàn pipeline, FPS và chính sách xử lý frame trễ.

Để cài APK và lấy log trên Android QDC, cần ADB qua kết nối SSH của phiên thiết bị. Mốc 4 sẽ kiểm tra kết nối thiết bị rồi mới đo kết quả tại đó. [Hướng dẫn Mobile Session của Qualcomm](https://qdc.qualcomm.com/support/user-guide/interactive-sessions/interact-with-devices/mobile-session).

## Nguồn ảnh

Ảnh `street.jpg` có tên “Ho Chi Minh City, Vietnam, Street traffic.jpg”, tác giả Vyacheslav Argenberg, giấy phép CC BY 4.0. Ảnh mẫu được giữ nguyên. Ảnh kết quả được thêm khung và nhãn, ảnh input được thu nhỏ và thêm viền. [Trang ảnh gốc](https://commons.wikimedia.org/wiki/File:Ho_Chi_Minh_City,_Vietnam,_Street_traffic.jpg) và [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Bài thực hành 2 và 3

Video là chuỗi ảnh có mốc thời gian. `video.py` dùng lại `preprocess()` và `postprocess()` trong bài 1 cho mỗi khung hình. `tracking.py` liên kết các khung xe cùng lớp bằng độ chồng lấn và khoảng cách, dự đoán chuyển động từ các lần quan sát trước. Đây là tracker baseline tự cài để học và kiểm tra luồng dữ liệu. Khi xe che nhau hoặc chạy sát nhau, ID vẫn có thể bị đổi và cần cải thiện bằng tracker tham chiếu như ByteTrack trong bước đánh giá tiếp.

Mỗi track có ID, khung gần nhất, vận tốc ước lượng và thời điểm quan sát gần nhất. Khi scheduler chủ động bỏ lượt dò, tracker dự đoán vị trí và vẽ nhãn `predicted`. Khi đã chạy detector mà không tìm thấy xe, track được giữ tối đa 0,8 giây để có cơ hội nối lại nhưng được ẩn khỏi kết quả của frame đó.

Bộ đếm theo dõi điểm giữa cạnh dưới khung xe. Với vạch dọc, chiều `+` là trái sang phải. Với vạch ngang, chiều `+` là trên xuống dưới. Điểm phải đi ra ngoài vùng đệm 1% kích thước ảnh ở mỗi bên vạch trước khi xác nhận đổi phía. Mỗi ID được tính tối đa một lượt theo mỗi hướng. Lượt qua vạch được xác nhận ở frame có detection, sau ít nhất hai lần quan sát track.

Chuẩn bị clip và chạy bản dò mọi frame.

```powershell
& '.\.venv\Scripts\python.exe' prepare_sample.py
& '.\.venv\Scripts\python.exe' video.py --mode every --output-dir outputs/video-every
```

Clip mẫu là 20 giây giao thông Hà Nội, 400×300 pixel, 300 frame ở 15 FPS. [Nguồn và giấy phép clip](data/VIDEO-SOURCE.md).

Trong thư mục output, `annotated.mp4` là video có ID và bộ đếm. `events.json` ghi các lượt qua vạch. `frames.csv` ghi từng frame và hành động đã chọn. `summary.json` tổng hợp cấu hình, số đếm và phép đo.

Thử ba chính sách bằng `--mode every`, `--mode periodic` hoặc `--mode adaptive`. `periodic` dò mỗi 3 frame. `adaptive` dò khi thay đổi cảnh vượt ngưỡng, khi chưa có track, khi xe ở gần vạch hoặc khi đã bỏ 6 lượt dò. Các luật hiện tại là phương án thử ban đầu.

Trong lần kiểm tra offline đầu tiên, `every`, `periodic`, `adaptive` lần lượt xuất 3, 2, 0 lượt trái sang phải. Các số đó cho thấy thay đổi lịch dò ảnh hưởng đến kết quả tracker. Chất lượng của chính sách thích nghi còn cần cải thiện. Chưa có nhãn đếm thủ công để kết luận số lượt đúng.

Để replay theo đồng hồ 15 FPS, thêm `--realtime`. Ví dụ sau tạo thư mục riêng cho log replay.

```powershell
& '.\.venv\Scripts\python.exe' video.py --mode every --realtime --output-dir outputs/replay-every
```

Khi xử lý chậm hơn thời điểm phát, các slot đã hết deadline được ghi là `drop`. Tỷ lệ trễ dùng toàn bộ slot đã nhận, bao gồm slot bị bỏ. p95 tính trên các kết quả có đầu ra và được đọc cùng tỷ lệ bỏ frame. Video xuất ra giữ cả slot bị bỏ và đánh dấu DROP. `processing_fps` là nghịch đảo thời gian dịch vụ trung bình, `delivered_fps_wall` là số đầu ra hoàn thành chia thời gian thực của lần chạy. Các phép đo Windows phục vụ kiểm tra pipeline. Những lần kiểm tra đồng thời với build Android chịu tải nền từ tiến trình build.

## Bản Android dùng cho QDC

App có video mẫu sẵn, lựa chọn video bằng bộ chọn file Android, lựa chọn nhóm xe, vị trí/hướng vạch, ba chế độ dò và xuất ZIP chứa CSV/JSON. Model chạy bằng CPU, bốn luồng xử lý nội bộ của ONNX Runtime. APK dành cho Android 10 trở lên, ABI arm64-v8a. Clip có sẵn giúp thao tác trực tiếp trên màn hình QDC.

Sau khi có Android SDK platform 36, Build Tools 36.0.0 và JDK 17 hoặc 21, build bằng lệnh dưới đây. Trên máy hiện tại SDK được đặt tại `.tools/android-sdk`. Script tự tìm JDK đã có trong bộ nhớ đệm Gradle, hoặc nhận `-JavaHome` và `-SdkRoot`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-android.ps1
```

APK được ghi ở `android/app/build/outputs/apk/debug/app-debug.apk`. `Core.java` chứa giải mã output, tracker và bộ đếm. `Detector.java` chuẩn bị Bitmap và gọi ONNX Runtime. `MainActivity.java` đọc clip, điều phối replay, vẽ lên màn hình và lưu log.

App replay 15 FPS theo đồng hồ đơn điệu của thiết bị. Phép đo bắt đầu sau ba lượt warm-up. Mốc kết thúc độ trễ là hoàn tất `ImageView.onDraw`, bao gồm giải mã video và cập nhật giao diện. Log ghi thiết bị, Android, runtime, số lần inference, FPS, p95, tỷ lệ trễ, số frame bị bỏ và số lượt qua vạch. Luồng màn hình QDC về Windows được tính ngoài phép đo trên thiết bị.

Hướng dẫn thao tác QDC theo từng bước được ghi trong [QDC.md](docs/QDC.md).

## Kiểm tra hồi quy

Các ca kiểm tra bảo vệ việc giữ ID qua lượt bỏ dò, nối lại sau mất detection ngắn, hết hạn track, vùng đệm chống rung, hạn chế đếm lặp theo hướng và giữ riêng các lớp xe.

```powershell
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests -v
```

`tests/CoreCheck.java` chạy phần lõi Java thật của APK trên JVM, kiểm tra thêm việc giải mã raw output ONNX cho ra cùng ba phương tiện với Python. Dữ liệu chạy thực tế trên QDC nằm trong `evidence/qdc/benchmark-final`.

## Kết quả QDC của bản nộp

Thiết bị báo Qualcomm Art for arm64, SM8975, Android 17. Mỗi chế độ được đo ba lượt, xoay vòng thứ tự. Các giá trị dưới đây là trung vị theo chế độ, lấy từ log đã đối chiếu từng frame.

| Chế độ | Inference ms | FPS đầu ra | p95 ms | Trễ deadline % | Frame bỏ |
|---|---:|---:|---:|---:|---:|
| Mọi frame | 25,0 | 15,01 | 66,3 | 5,0 | 0 |
| Mỗi 3 frame | 45,2 | 14,10 | 118,3 | 43,7 | 18 |
| Thích nghi | 31,3 | 14,01 | 83,2 | 18,7 | 20 |

p95 đo từ mốc phát dự kiến đến khi giao diện vẽ xong. Tỷ lệ trễ tính cả slot hoàn thành muộn và slot bị bỏ. p95 được đọc cùng tỷ lệ bỏ frame. Số đếm chiều dương lần lượt nằm trong các khoảng 4–4, 0–0 và 1–2 giữa ba lượt của từng chế độ. Đây là số dự đoán, cần nhãn độc lập để đánh giá độ chính xác.

Log gốc, bảng CSV tổng hợp và SHA-256 của APK đã cài nằm trong [evidence/qdc](evidence/qdc). Các lượt quay màn hình trong video là lượt demo riêng, có thể có số đo khác với bộ benchmark khi bật quay màn hình.

## Đối chiếu sản phẩm cần nộp

| Mục trong đề | Sản phẩm |
|---|---|
| Source code trên GitHub | Repo Public hiện tại |
| Model hoặc link tải | `models/yolo26n.onnx` trong ZIP và model trong release |
| README mô tả bài toán, kiến trúc, cài và chạy | File này, `docs/LEARNING.md`, `docs/QDC.md` |
| Video demo 2–5 phút | `demo/MotoEdgeRT_Demo.mp4`, 2 phút 30 giây, có chú thích tiếng Việt |
| Báo cáo ngắn | `report/BaoCao_MotoEdgeRT.docx` và PDF trong ZIP, bản sao ở `docs/report/` |
| APK Android | `app/MotoEdgeRT-0.3.0-debug.apk` trong ZIP và APK trong release |

[Checklist theo đề](docs/SUBMISSION_CHECKLIST.md) ghi vị trí bằng chứng cho từng yêu cầu kỹ thuật. Bản này dùng CPU và lịch theo thời gian với model 640. Tracker và chính sách thích nghi còn cần đánh giá trên nhiều clip có nhãn.
