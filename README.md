# HUYDAIXUVN CODERX VIP AI v4.0

Nền tảng AI IDE viết code, tạo website nhiều file, quản lý dự án, chỉnh sửa trực tiếp, chạy thử website và tự động kiểm tra/sửa lỗi bằng câu lệnh tiếng Việt.

## Nâng cấp chính trong v4.0.0-vip
- **Giao diện Premium Dark Theme (#8B5CF6 / hồng nhẹ)**: card solid sắc nét, responsive riêng cho Desktop & Mobile.
- **SQLite Persistent Storage (`studio_db.py`)**: tự động lưu lịch sử phiên bản file (trước mỗi lần ghi đè/xóa), lịch sử tác vụ AI Coding Agent và đồng bộ phiên chat.
- **Bảo mật nâng cao (`security.py`)**:
  - HTTP Security Headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
  - Rate Limiting theo IP & nhóm endpoint.
  - CSRF / Same-Origin check cho request POST.
  - Bộ lọc chặn lệnh shell nguy hiểm trong runner.
  - Tách bỏ toàn bộ secret (`FOSTA_API_KEY`, `STUDIO_PASSWORD`, `*_API_KEY`) khỏi môi trường subprocess khi chạy code/preview/terminal.
  - Che API key / token (`redact`) trong log & thông báo lỗi.
- **AI Engine (`api_client.py` + `config.py`)**:
  - Hỗ trợ file `.env` (tự nạp, không ghi đè biến môi trường hệ thống).
  - Bảo toàn API key mặc định/đã cấu hình, không bao giờ gửi API key gốc về trình duyệt.
  - Hỗ trợ `timeout` cấu hình ngay trong Cài đặt UI (`15–600s`).
  - Tự retry khi gặp lỗi tạm thời `429 / 502 / 503 / 504`.
  - Hỗ trợ stream `reasoning_content` / `thinking` từ các model suy luận.
- **AI Coding Agent nền (`background_agent.py`)**:
  - Quy trình chuẩn: **Phân tích yêu cầu → Đọc dự án → Lập kế hoạch → Sinh source code → Ghi file → Kiểm tra cú pháp → Tự sửa lỗi → Hoàn tất**.
  - Sửa lỗi tự động nối prefix `project/` khi AI trả đường dẫn tương đối (`client/index.php`).
  - Tự động nối tiếp (`finish_reason == "length"`) khi phản hồi dài.
  - Theo dõi tiến độ `%`, Log, **Retry**, **Tiếp tục**, **Dừng** và xem lịch sử trong tab **AI TASKS**.
- **File Explorer & Editor nâng cấp**:
  - Tìm kiếm file theo **Tên** hoặc **Nội dung code (grep)** ngay trong Explorer.
  - Upload nhiều file và **Upload cả thư mục** (`webkitdirectory`).
  - API & chức năng **Sao chép**, **Di chuyển**, **Tải file đơn**, **Tải ZIP**, **Đổi tên / Nhân bản dự án**.
  - **Lịch sử phiên bản file** & khôi phục 1 click (`↺ Lịch sử`).
- **Problems (Kiểm tra cú pháp thực tế)**:
  - Tab **PROBLEMS** quét cú pháp thật bằng `py_compile` (`.py`), `json.load` (`.json`), `node --check` (`.js`), `php -l` (`.php`).
  - Nút **AI sửa** gửi thẳng lỗi sang khung chat AI để sửa.
- **Preview chuyên nghiệp**:
  - Chuyển đổi khung xem **Desktop / Tablet / Mobile**, **Toàn màn hình**, **Live Reload** khi lưu file.
- **Project Templates thực tế (`templates.py`)**:
  - `html-landing`: Landing Page VIP dark/purple responsive.
  - `php-auth-portal`: Cấu trúc PHP đầy đủ (`index.php`, `client/`, `admin/`, `includes/`, `data/*.json`, `assets/`).
  - `python-web-api`: Web & REST API Python thuần.
  - `node-web-app`: Node.js HTTP Web App.

## Cấu trúc thư mục
```text
├── main.py              # HTTP Server, Routing, REST API, SSE Chat, Keep-alive
├── config.py            # Cấu hình & .env loader (bảo toàn API Key)
├── security.py          # Security Headers, Rate Limit, CSRF, Command Guard, Redact
├── studio_db.py         # SQLite: file_versions, agent_tasks, chat_sessions
├── api_client.py        # OpenAI-compatible AI Client (stream, thinking, retry)
├── background_agent.py  # AI Coding Agent chạy nền + auto syntax fix
├── workspace.py         # Quản lý file/folder, search, copy/move, ZIP import/export
├── templates.py         # Kho mẫu dự án thực tế
├── runner.py            # Thực thi code an toàn & check_syntax()
├── ptyshell.py          # Terminal PTY tương tác thật
├── phpserver.py         # PHP Web Server (php -S) cho từng dự án
├── phpinstaller.py      # Tự phát hiện & hỗ trợ cài PHP
├── index.html           # Giao diện IDE chính
├── style.css            # Stylesheet nền
├── vip-v4.css           # Theme Dark/Purple VIP v4.0
├── vip-v4.js            # Module tính năng VIP v4.0
├── app.js               # Core IDE logic (Explorer, Editor, Chat, Modals)
├── agent-build.js       # Frontend Agent tạo dự án
├── agent-exec.js        # Frontend Agent chạy lệnh
├── php-panel.js         # Bảng điều khiển PHP Server
├── shell.js             # Giao diện Terminal PTY
├── mobile.js            # Điều hướng Mobile Dock & khóa zoom
├── vendor.js / .css     # CodeMirror Editor tích hợp sẵn
├── .env.example         # Mẫu biến môi trường
├── requirements.txt     # Chỉ dùng Python standard library
└── run.sh               # Script khởi động nhanh
```

## Cài đặt & chạy Local
Yêu cầu: **Python 3.8+** (không bắt buộc cài thêm thư viện ngoài).

```bash
cp .env.example .env
# Mở .env để tùy chỉnh FOSTA_BASE_URL, FOSTA_API_KEY, FOSTA_MODEL nếu cần
python3 main.py
```
Mở trình duyệt tại: `http://localhost:8688`

## Deploy lên Render / VPS
1. Đưa source code lên GitHub hoặc VPS.
2. Trên **Render → Web Service → Environment**, đặt:
   - `FOSTA_BASE_URL` = `https://codex.fosta.app/v1`
   - `FOSTA_API_KEY` = API key của bạn
   - `FOSTA_MODEL` = model bạn muốn dùng (khuyến nghị model hỗ trợ context dài & vision)
   - `STUDIO_PASSWORD` = mật khẩu mạnh để bảo vệ IDE
3. **Build Command**: `pip install -r requirements.txt`
4. **Start Command**: `python3 main.py`
5. Health check / chống sleep: `GET /ping` (không yêu cầu mật khẩu).

## Bảo mật
- Tuyệt đối không commit file `.env` hoặc API key cá nhân lên repository công khai.
- Đặt `STUDIO_PASSWORD` mạnh khi triển khai công khai trên Render hoặc VPS.
