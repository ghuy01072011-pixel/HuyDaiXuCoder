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
4. Sao chép `.env.example` thành `.env`, nhập API key MỚI vào `FOSTA_API_KEY`.
5. Chạy:
   ```bash
   python main.py
   ```
   Hoặc:
   ```bash
   uvicorn main:app --host 127.0.0.1 --port 8000
   ```
6. Mở http://127.0.0.1:8000

## Tính năng
- Chat AI qua `POST /v1/chat/completions`.
- Lấy models và usage.
- AI ghi file vào `workspace/<project>/`.
- Duyệt, sửa, lưu, xoá file qua API.
- Preview các trang HTML.
- Kiểm tra cú pháp Python/JavaScript/PHP nếu runtime tương ứng có sẵn.
- Xuất ZIP dự án.

## Lưu ý quan trọng
- Không commit hoặc chia sẻ `.env`. Không đặt API key trong HTML/JavaScript phía trình duyệt.
- Preview HTML chạy trong iframe sandbox. Đây là preview frontend, không phải môi trường chạy đầy đủ PHP/Node/Flask.
- Kiểm tra chỉ phân tích cú pháp; không chạy `npm install`, script build, server hoặc mã AI sinh ra. Không chạy mã không tin cậy trên máy chủ thật.
- API `/api/*` hiện chưa có đăng nhập. Chỉ chạy trên `127.0.0.1`; không public lên Internet nếu chưa bổ sung authentication, HTTPS, giới hạn truy cập và sandbox/container riêng.
- Tên model mặc định lấy theo ví dụ người dùng cung cấp. Nếu API báo model không tồn tại, sửa `FOSTA_MODEL` thành model thực tế trả về từ `/api/models`.
- Nếu nhà cung cấp không hỗ trợ Chat Completions hoặc format phản hồi khác, cần điều chỉnh adapter trong `main.py`.
