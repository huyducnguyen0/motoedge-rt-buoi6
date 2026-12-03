# Đối chiếu bài tập buổi 6

Phiên bản 0.3.0 được kiểm chứng trên thiết bị Mobile Android tại Qualcomm Device Cloud. Bộ nộp gồm source Public, model, hướng dẫn, video, báo cáo và APK.

| Yêu cầu kỹ thuật | Cách đáp ứng | Bằng chứng |
|---|---|---|
| Thu nhận ảnh/video trong trường hợp QDC | Clip lưu trên Android, giải mã theo nhịp 15 FPS | MediaMetadataRetriever trong MainActivity.java, video demo |
| Ít nhất một model Computer Vision | File yolo26n.onnx, đầu vào 640×640 | models/MODEL_CARD.md, SHA-256 trong log |
| Inference trực tiếp trên Edge | ONNX Runtime chạy CPU trong APK | Detector.java, summary.json của thiết bị |
| Tiền xử lý | RGB, giữ tỉ lệ, thêm viền, chia 255, NCHW | Detector.java và detect.py |
| Hậu xử lý | Lọc confidence, NMS, đổi tọa độ | Core.java và detect.py |
| Logic bài toán | Track ID, điểm neo qua vạch, đếm hai hướng | Core.java, events.csv, giao diện |
| Hiển thị kết quả | Khung xe, ID, bộ đếm, thông số | Ảnh màn hình và video QDC |
| Android hoặc Ubuntu | APK Android 10+, arm64-v8a | APK đã cài và chạy thành công trên Android 17 |
| Inference time, FPS, độ trễ | Đo sau warm-up, log từng slot | evidence/qdc/benchmark-final và benchmark-summary.csv |
| Tối ưu hiệu năng | 4 luồng CPU và ba lịch detector | SessionOptions, scheduler và bảng đối chiếu |

GPU/DSP/NPU là phần khuyến khích trong đề. Bản nộp hiện sử dụng CPU. Kết quả đo mô tả cấu hình và backend thực tế.

| Sản phẩm bắt buộc | Vị trí |
|---|---|
| Toàn bộ source code trên GitHub | https://github.com/huyducnguyen0/motoedge-rt-buoi6 |
| Model hoặc đường dẫn tải | models/yolo26n.onnx trong ZIP, hoặc file tương ứng tại release v0.3.0 |
| README | README.md và docs/ |
| Video 2–5 phút | demo/MotoEdgeRT_Demo.mp4, 150 giây |
| Báo cáo ngắn | report/BaoCao_MotoEdgeRT.docx và PDF |
| Ứng dụng Android | app/MotoEdgeRT-0.3.0-debug.apk |

ZIP có SHA256SUMS.txt và SOURCE_COMMIT.txt để kiểm tra nội dung và truy vết source. Model trong APK đã được đối chiếu với model rời. APK trên thiết bị đã được tải về và đối chiếu SHA-256 với APK đóng gói.

Số đếm phụ thuộc detector, tracker và lịch dò. Clip mẫu thấp độ phân giải và chưa có nhãn thật độc lập. Báo cáo giữ nguyên các kết quả thử nghiệm và nêu giới hạn này.
