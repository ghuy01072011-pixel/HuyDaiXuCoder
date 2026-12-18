# HuyDaixu CoderX 2.0

AI coding workspace dùng API tương thích OpenAI Chat Completions.

## Cài đặt
1. Cài Python 3.10 trở lên.
2. Giải nén ZIP, mở terminal tại thư mục dự án.
3. Tạo môi trường và cài thư viện:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Nếu chạy trên Render, nhập API key trong mục Environment Variables với tên `FOSTA_API_KEY` (không cần tạo file ẩn `.env`).
5. Chạy:
   ```bash
   python main.py
   ```
   Hoặc:
   ```bash
   uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
   ```
6. Mở http://127.0.0.1:8000

## Deploy trên Render
1. Tạo **Web Service** và kết nối repository chứa source này.
2. Chọn Runtime **Python**.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python main.py` (hoặc `uvicorn main:app --host 0.0.0.0 --port $PORT`).
5. Trong Environment, thêm `FOSTA_API_KEY` và các biến cần thiết. Render tự cấp `PORT`; ứng dụng đã bind `0.0.0.0` và đọc biến này.
6. Sau khi deploy, kiểm tra `https://TEN-MIEN.onrender.com/ping` phải trả JSON có `"status":"alive"`.

### Auto-ping và giới hạn Render Free
- Ứng dụng có `/ping` và `/api/ping`; tiến trình nền tự gọi `KEEP_ALIVE_URL` (hoặc `RENDER_EXTERNAL_URL` do Render cung cấp) mỗi `PING_INTERVAL` giây, mặc định 60 giây.
- Có thể đặt `KEEP_ALIVE_URL=https://TEN-MIEN.onrender.com` trong Environment nếu Render không cung cấp URL tự động.
- **Quan trọng:** auto-ping nội bộ chỉ là biện pháp best-effort, không phải cam kết uptime. Render Free có thể vẫn sleep theo chính sách nền tảng; muốn luôn hoạt động ổn định cần gói không sleep/paid hoặc dịch vụ giám sát bên ngoài được phép.

## Tính năng
- Chat AI qua `POST /v1/chat/completions`.
- Lấy models và usage.
- AI ghi file vào `workspace/<project>/`.
- Duyệt, sửa, lưu, xoá file qua API.
- Preview các trang HTML.
- Kiểm tra cú pháp Python/JavaScript/PHP nếu runtime tương ứng có sẵn.
- Xuất ZIP dự án.

## Lưu ý quan trọng
- Không đặt API key trong HTML/JavaScript phía trình duyệt. Trên Render, lưu key trong Environment Variables.
- Preview HTML chạy trong iframe sandbox. Đây là preview frontend, không phải môi trường chạy đầy đủ PHP/Node/Flask.
- Kiểm tra chỉ phân tích cú pháp; không chạy `npm install`, script build, server hoặc mã AI sinh ra. Không chạy mã không tin cậy trên máy chủ thật.
- API `/api/*` hiện chưa có đăng nhập. Khi public trên Render, hãy bổ sung authentication, giới hạn truy cập và sandbox/container riêng; không để lộ API key.
- Tên model mặc định lấy theo ví dụ người dùng cung cấp. Nếu API báo model không tồn tại, sửa `FOSTA_MODEL` thành model thực tế trả về từ `/api/models`.
- Nếu nhà cung cấp không hỗ trợ Chat Completions hoặc format phản hồi khác, cần điều chỉnh adapter trong `main.py`.
