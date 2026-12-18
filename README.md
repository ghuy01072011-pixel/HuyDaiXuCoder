# HuyDaiXu CoderX — Mobile Studio

Giao diện điện thoại có thanh điều hướng **Files / Code / Run / AI Chat** kiểu IDE mobile. Desktop vẫn giữ bố cục nhiều panel.

## Thư mục gọn
Toàn bộ mã nguồn và thư viện giao diện đã được gom phẳng ở thư mục gốc, không cần thư mục `vendor/`. Khi chạy, ứng dụng tự tạo các thư mục dữ liệu cần thiết để lưu dự án và file xuất.

## Đổi API trên Render
Render → Web Service → Environment:
- `FOSTA_BASE_URL` = `https://codex.fosta.app/v1`
- `FOSTA_API_KEY` = API key mới
- `FOSTA_MODEL` = model cần dùng
- `STUDIO_PASSWORD` = mật khẩu riêng để bảo vệ ứng dụng

Lưu thay đổi để Render deploy lại. API key không đặt trong HTML/JavaScript.
Muốn đổi giá trị mặc định trong code thì mở `config.py`, phần `DEFAULTS` gần đầu file.

API mặc định đã được cấu hình sẵn ở phía máy chủ. Trong ứng dụng vẫn có Cài đặt API để thay Base URL, API Key và model; cấu hình lưu trong `config.json`. Không chia sẻ ZIP công khai vì file cấu hình máy chủ có thông tin xác thực API.

## Render
- Build Command: `pip install -r requirements.txt`
- Start Command: `python main.py`
- Server tự bind `0.0.0.0` và dùng `PORT` Render cấp.
- Kiểm tra: `/ping` hoặc `/api/ping`.
- Tự ping `/ping` mỗi 60 giây khi Render có `RENDER_EXTERNAL_URL`. Đây là best-effort, không đảm bảo bỏ sleep của gói Free.

**Bắt buộc đặt `STUDIO_PASSWORD` trên Render.** Ứng dụng có khả năng chạy code và lệnh terminal; nếu chưa đặt mật khẩu, server từ chối phục vụ.

## Chạy local
Python 3.8+; không cần thư viện ngoài:
```bash
python main.py
```
Mở `http://localhost:8688`.
