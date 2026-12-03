# Model ONNX dùng trong MotoEdge RT

File đầu vào `yolo26n.onnx` được cung cấp trong thư mục EdgeAI từ bài thực hành trước. Dự án dùng nguyên trọng số và triển khai bằng ONNX Runtime 1.32.0.

| Thuộc tính | Giá trị |
|---|---|
| Đầu vào | float32, NCHW, `[1,3,640,640]` |
| Tiền xử lý | Giữ tỉ lệ, đệm RGB 114, chuyển sang RGB, chia 255 |
| Đầu ra đã kiểm tra | float32, `[1,84,8400]` |
| Giải mã | 4 tọa độ cx,cy,w,h và 80 điểm lớp |
| Nhãn | Thứ tự COCO như notebook bài trước |
| Confidence | 0,25 |
| NMS | Cùng lớp, IoU 0,50 |
| Backend Android đã thử | CPU, 4 intra-op threads |

SHA-256 của file dùng trong APK và các lần đo được ghi dưới đây.

```text
236833a5d62c4ef098b44530fc4a1b9ae9c1a5be7236dcecc6dd634150d2f17e
```

[Tải model của bản nộp](https://github.com/huyducnguyen0/motoedge-rt-buoi6/releases/download/v0.3.0/yolo26n.onnx).

File hiện có thiếu metadata tên lớp. Kết quả kiểm tra raw output và ảnh mẫu phù hợp với cách giải mã COCO trong notebook. Tên file do bài thực hành cung cấp được dùng làm định danh model. Khi thay trọng số cần kiểm tra lại shape, nhãn, tiền xử lý và điều kiện sử dụng từ nguồn cung cấp trọng số.
