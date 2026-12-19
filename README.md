# HuyDaiXu CoderX — AI Web Studio

IDE lập trình mobile-first: **Files / Code / Run / AI Chat**, tạo website nhiều file, quản lý cấu trúc thư mục, upload tài liệu/ảnh, chạy thử và preview ngay trong ứng dụng.

## Tính năng
- AI tạo nguyên dự án website với nhiều file/thư mục và tự ghi vào workspace.
- AI nhận ảnh mẫu giao diện (vision) và tài liệu đính kèm để phân tích trước khi tạo code. Model/API đang dùng phải hỗ trợ ảnh.
- Upload file/ảnh vào cây Files; tạo file, thư mục, sửa và lưu code.
- Preview website trong cửa sổ tích hợp; CSS/JS/ảnh tương đối được phục vụ từ workspace.
- AI Build chạy ở server nền. Đóng tab hoặc thoát trình duyệt không tự hủy job; mở lại Studio sẽ kết nối lại tiến trình và xem file đã ghi.
- Xuất/nhập ZIP dự án và chạy thử file theo runtime có sẵn trên máy chủ.

## Cấu hình Render
Render → Web Service → Environment, thêm:
- `FOSTA_BASE_URL` = `https://codex.fosta.app/v1`
- `FOSTA_API_KEY` = API key (đã có sẵn mặc định ở cấu hình máy chủ; có thể ghi đè bằng biến môi trường)
- `FOSTA_MODEL` = model có quyền truy cập và hỗ trợ vision nếu cần đọc ảnh
- `STUDIO_PASSWORD` = mật khẩu mạnh riêng để bảo vệ IDE

API key được đặt mặc định trong config.py ở phía máy chủ, không gửi xuống trình duyệt. Có thể thay bằng FOSTA_API_KEY trong Render Environment. Vì key đã được chia sẻ trong cuộc trò chuyện, hãy cân nhắc thu hồi và thay key mới trước khi dùng công khai.

Build Command: `pip install -r requirements.txt`  
Start Command: `python main.py`

Server bind `0.0.0.0` và dùng biến `PORT` của Render. Kiểm tra `/ping`.

**Lưu ý về chạy nền:** job tiếp tục khi bạn đóng trình duyệt miễn là tiến trình server còn chạy. Nếu Render khởi động lại, deploy lại hoặc đưa dịch vụ Free vào trạng thái sleep, tiến trình đang chạy có thể bị dừng. Muốn tác vụ nền dài ổn định, dùng dịch vụ Render luôn hoạt động hoặc VPS.

## Chạy local
Python 3.8+; không cần thư viện ngoài:
```bash
python main.py
```
Mở `http://localhost:8688`.

## Cập nhật v3.2.0
- Giao diện & nút bấm to rõ hơn, khóa phóng to web (pinch/double-tap/Ctrl+wheel).
- AI viết nhanh hơn (`max_tokens=32768`, stream tốc độ trực tiếp), mặc định bật **🤖 Tự đọc file** và **⚡ Tự áp dụng** để tự đọc dự án & tự tạo thư mục/file mới với **FULL CODE không rút gọn**.
- Tự động tạo `demo/index.html` mặc định khi dự án trống và có trang fallback thân thiện thay vì trả JSON lỗi 404.
- **Auto-ping `/ping` mỗi 60 giây** ở cả server (`_keep_alive`, tự nhận `RENDER_EXTERNAL_URL` / `KEEP_ALIVE_URL` hoặc loopback) lẫn trình duyệt. Route `/ping` và `/api/ping` không yêu cầu `STUDIO_PASSWORD` nên có thể gắn thêm dịch vụ ngoài như **UptimeRobot** hoặc **cron-job.org** vào `https://<ten-app>.onrender.com/ping` để giữ Render không bị sleep.

## Cập nhật v3.3.0
- Bot viết code nhanh, dài, chuẩn production (`MAX_CONTINUE_LENGTH=16`, system prompt chuyên sâu không rút gọn).
- Thanh công cụ editor thêm nút **💾 Lưu**, **💾 Lưu hết** và **📦 Nhập ZIP** (kéo-thả file `.zip` vào Explorer cũng tự mở hộp thoại giải nén). Tự động lưu code (auto-save sau 1.5s) để tránh mất code.
- Cuộn thông minh trong khung chat: khi AI đang viết code, bạn kéo lên xem tin nhắn cũ **không bị giật ngược xuống**; có nút nổi **↓ Tin nhắn mới** để nhảy về cuối bất cứ lúc nào.
- Khung hiển thị code AI to, rõ nét hơn (`14px`, tương phản cao, mở sẵn tới 35 dòng kèm nút **👁 Xem full code**).
