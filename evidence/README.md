# Bằng chứng chạy trên thiết bị

`qdc/benchmark-final/` chứa chín lượt đo không bật quay màn hình, ba lượt cho mỗi chế độ. `benchmark-summary.csv` là trung vị theo chế độ. Tạo lại bảng và đối chiếu log từng frame bằng:

```powershell
& '.\.venv\Scripts\python.exe' tools/summarize_benchmark.py --runs evidence/qdc/benchmark-final --output evidence/qdc/benchmark-summary.csv
```

`qdc/demo-final/` chứa log và ảnh chụp của ba lượt riêng dùng dựng video demo. Bật quay màn hình tạo thêm tải, vì vậy số đo trong video khác bảng benchmark. File `recordings.json` lưu SHA-256 của ba bản ghi gốc; video đã dựng được phát hành trong release v0.3.0 và bộ ZIP nộp bài.

`qdc/device-and-artifacts.json` ghi cấu hình thiết bị và SHA-256 APK, model, clip. APK cài trên thiết bị đã được tải về và so khớp với APK phát hành. Backend là ONNX Runtime CPU với bốn intra-op threads.

FPS là số kết quả hoàn thành chia thời gian thực. p95 tính trên frame được hiển thị, từ mốc phát dự kiến tới khi `onDraw` hoàn tất. Tỷ lệ trễ tính trên toàn bộ slot, gồm cả slot bị bỏ. Các số đếm là dự đoán chưa được kiểm chứng với nhãn độc lập.
