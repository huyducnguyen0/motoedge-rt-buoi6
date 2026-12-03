# Cài MotoEdge RT trên QDC

Quy trình này dùng phiên Mobile Android thật có screen mirroring và SSH. Tạo hoặc chọn SSH key của tài khoản QDC, lưu file PEM trên máy đang kết nối. Các bước dưới đây bắt đầu tại màn hình cấu hình phiên sau khi tạo key.

1. Bấm **Close** ở hộp báo đã tạo key thành công. Giữ key vừa tạo đang chọn ở trường SSH Public Key.
2. Kiểm tra chế độ phiên có bật SSH. Screen mirroring cho phép xem và điều khiển màn hình. SSH tạo kết nối từ Windows để cài APK và lấy log bằng ADB.
3. Ở phần **Package**, chọn **Application**. Bấm khu vực Upload và chọn `D:\AI\EdgeAI\motoedge-rt\android\app\build\outputs\apk\debug\app-debug.apk`.
4. Hoàn tất tên và thời lượng phiên theo biểu mẫu, bấm nút gửi/tạo phiên ở cuối trang. Tài liệu QDC gọi bước gửi là **Submit Job**.
5. Chờ phiên chuyển sang đang chạy và hiện màn hình Android. Bấm **Connect**.
6. Trong hướng dẫn kết nối, sao chép dòng bắt đầu bằng `ssh -i`. Dòng này xác định cổng ADB và địa chỉ phiên. Thay đường dẫn key trong dòng đó bằng đường dẫn PEM thực tế đã lưu trên Windows. Có thể gửi dòng lệnh trong chat để Codex thực hiện.
7. Sau khi SSH được thiết lập, giữ tiến trình kết nối chạy trong suốt lần thử app. Kiểm tra bằng `adb devices` qua đúng cổng của tunnel. Khi dùng cổng tùy chọn, cần truyền cùng cổng cho ADB.

[Hướng dẫn tạo phiên chính thức](https://qdc.qualcomm.com/support/user-guide/interactive-sessions/create-session).

[Hướng dẫn Mobile Session và kết nối ADB](https://qdc.qualcomm.com/support/user-guide/interactive-sessions/interact-with-devices/mobile-session).

## Chạy app trên màn hình QDC

Mở MotoEdge RT, chọn **Video mẫu**, giữ **Dò mọi frame**, **Xe máy**, **Vạch dọc**, vị trí **50%** rồi bấm **Chạy**. App nạp model, warm-up ba lượt và phát clip theo đồng hồ 15 FPS. Clip mẫu dài 20 giây. Xe được quan sát trực tiếp có khung xanh, vị trí dự đoán có khung vàng. Chiều `+` là trái sang phải khi dùng vạch dọc.

Sau khi hiện **Hoàn thành**, ghi lại bộ đếm và xuất log. Đổi sang **Dò mỗi 3 frame**, chạy lại cùng clip và cùng vạch. Sau đó làm tương tự với **Lịch thích nghi**. So sánh số lần gọi detector, p95, số frame bị bỏ và số đếm. Cần có số lượt thật do người xem clip gán nhãn để đánh giá lỗi đếm.

## Dùng ADB sau khi đã kết nối

Script sau kiểm tra có đúng một thiết bị trực tuyến rồi cài và mở APK. Có thể dùng `-Serial` khi nhiều thiết bị cùng được kết nối, và `-AdbPort` khi tunnel dùng cổng khác 5037.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-qdc.ps1
```

Để tự bắt đầu video mẫu sau khi mở APK, thêm `-AutoPlay`. Thêm `-Mode periodic` hoặc `-Mode adaptive` để chọn chế độ. Mỗi lần thử cần chờ lần trước hoàn thành.

Các lần chạy ghi log vào thư mục app trên thiết bị. Lệnh sau lấy log về Windows khi dùng cổng ADB 5037.

```powershell
& '.\.tools\android-sdk\platform-tools\adb.exe' pull /sdcard/Android/data/vn.motoedge.rt/files/runs outputs/qdc-runs
```

Mỗi thư mục lần chạy có `frames.csv`, `events.csv`, `summary.json`. Trạng thái `complete` thể hiện vòng lặp xử lý đã hoàn thành. `cancelled` là người dùng dừng, `error` đi kèm thông báo lỗi. Thư mục log cần được tải về trước khi kết thúc phiên QDC vì thiết bị thường được làm sạch sau phiên.
