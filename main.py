from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import os, json, zipfile, io, re, ast, subprocess, shutil, asyncio, logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import httpx

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
WORKSPACE = (BASE_DIR / "workspace").resolve()
STATIC = BASE_DIR
WORKSPACE.mkdir(exist_ok=True)

API_BASE = os.getenv("FOSTA_BASE_URL", "https://codex.fosta.app/v1").rstrip("/")
API_KEY = os.getenv("FOSTA_API_KEY", "sk-00eab046c62fd5b2-qjicy8ms7cgqorb0-89617763")
MODEL = os.getenv("FOSTA_MODEL", "gpt-6.2-sol")
MAX_FILE_BYTES = int(os.getenv("MAX_FILE_BYTES", "1000000"))
MAX_FILES = int(os.getenv("MAX_FILES", "80"))
PORT = int(os.getenv("PORT", "8000"))
HOST = os.getenv("HOST", "0.0.0.0")
PING_INTERVAL = max(30, int(os.getenv("PING_INTERVAL", "60")))
KEEP_ALIVE = os.getenv("KEEP_ALIVE", "true").lower() in ("1", "true", "yes", "on")
KEEP_ALIVE_URL = os.getenv("KEEP_ALIVE_URL", "").strip().rstrip("/")
if not KEEP_ALIVE_URL:
    KEEP_ALIVE_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("huydaixu-coderx")

async def keep_alive_loop():
    if not KEEP_ALIVE:
        logger.info("Auto-ping đang tắt (KEEP_ALIVE=false).")
        return
    if not KEEP_ALIVE_URL:
        logger.warning("Chưa có KEEP_ALIVE_URL/RENDER_EXTERNAL_URL; auto-ping chưa hoạt động.")
        return
    ping_url = KEEP_ALIVE_URL if KEEP_ALIVE_URL.endswith("/ping") else KEEP_ALIVE_URL + "/ping"
    logger.info("Auto-ping bật: %s mỗi %s giây", ping_url, PING_INTERVAL)
    await asyncio.sleep(8)  # Đợi web server khởi động xong.
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        while True:
            try:
                response = await client.get(ping_url)
                logger.info("Auto-ping: HTTP %s", response.status_code)
            except Exception as exc:
                logger.warning("Auto-ping thất bại: %s", exc)
            await asyncio.sleep(PING_INTERVAL)

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(keep_alive_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

app = FastAPI(title="HuyDaixu CoderX", version="2.2.0", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    project: str = "my-website"

def safe_project(name: str) -> Path:
    name = re.sub(r"[^a-zA-Z0-9._-]", "-", name or "my-website").strip(".-")[:60]
    if not name: name = "my-website"
    path = (WORKSPACE / name).resolve()
    if WORKSPACE not in path.parents:
        raise HTTPException(400, "Tên dự án không hợp lệ")
    path.mkdir(parents=True, exist_ok=True)
    return path

def safe_file(base: Path, rel: str) -> Path:
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or any(part in ("", ".", "..") for part in rel.split("/")):
        raise HTTPException(400, "Đường dẫn file không hợp lệ")
    target = (base / rel).resolve()
    if base not in target.parents:
        raise HTTPException(400, "Không được truy cập ngoài workspace")
    return target

SYSTEM_PROMPT = """Bạn là HuyDaixu CoderX, kỹ sư phần mềm cấp cao.
Nhiệm vụ: tạo/sửa dự án thực tế, code đầy đủ, nhất quán, không viết ví dụ sơ sài.
Luôn giữ tương thích với cấu trúc file hiện có được cung cấp trong ngữ cảnh.
Khi cần tạo hoặc cập nhật file, hãy trả về DUY NHẤT một JSON object hợp lệ theo mẫu:
{"message":"Tóm tắt ngắn bằng tiếng Việt","files":[{"path":"index.html","content":"toàn bộ nội dung file"}]}
Không dùng markdown fence quanh JSON. Chỉ đưa các file cần tạo/cập nhật; mỗi file phải có nội dung hoàn chỉnh.
Không được yêu cầu người dùng dán API key vào code. Không tự ý tạo file .env hoặc ghi bí mật.
Ưu tiên giao diện responsive, code sạch, xử lý lỗi, bảo mật đầu vào. Không tuyên bố đã chạy thử nếu chưa có kết quả test.
Nếu yêu cầu chỉ hỏi kiến thức, trả lời JSON với files=[] và message là câu trả lời."""

async def fosta_post(endpoint: str, payload=None):
    if not API_KEY:
        raise HTTPException(503, "Chưa cấu hình FOSTA_API_KEY trong file .env")
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(180.0)) as client:
        try:
            response = await client.post(f"{API_BASE}{endpoint}", headers=headers, json=payload or {})
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            detail = e.response.text[:1200]
            raise HTTPException(e.response.status_code, f"Fosta API: {detail}")
        except httpx.HTTPError as e:
            raise HTTPException(502, f"Không kết nối được API: {e}")

def extract_result(data):
    # Chat Completions format
    try:
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
        return content or ""
    except (KeyError, IndexError, TypeError):
        pass
    # Responses API format
    chunks = []
    for item in data.get("output", []):
        for part in item.get("content", []):
            if part.get("type") in ("output_text", "text"):
                chunks.append(part.get("text", ""))
    if chunks: return "\n".join(chunks)
    return data.get("message", "") or json.dumps(data, ensure_ascii=False)

def parse_ai_payload(content):
    raw = content.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict) and isinstance(obj.get("files", []), list):
            return obj.get("message", "AI đã hoàn thành."), obj.get("files", [])
    except json.JSONDecodeError:
        pass
    # Fallback: recognize fenced blocks with a file path in the fence label.
    matches = re.findall(r"```(?:[\w.+-]+:)?([^\n`]+\.[\w.-]+)\n(.*?)```", content, re.S)
    if matches:
        return "AI trả về code theo định dạng dự phòng.", [{"path": p.strip(), "content": c} for p, c in matches]
    return content, []

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/style.css")
def style_css():
    return FileResponse(BASE_DIR / "style.css", media_type="text/css")

@app.get("/app.js")
def app_js():
    return FileResponse(BASE_DIR / "app.js", media_type="application/javascript")

@app.get("/ping")
@app.get("/api/ping")
def ping():
    """Endpoint nhẹ để Render hoặc dịch vụ giám sát kiểm tra trạng thái."""
    return {
        "ok": True,
        "service": "HuyDaixu CoderX",
        "status": "alive",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

@app.get("/api/status")
def status():
    return {
        "ok": True, "configured": bool(API_KEY), "model": MODEL,
        "base_url": API_BASE, "host": HOST, "port": PORT,
        "auto_ping": KEEP_ALIVE and bool(KEEP_ALIVE_URL),
        "ping_interval_seconds": PING_INTERVAL,
    }

@app.get("/api/models")
async def models():
    if not API_KEY: raise HTTPException(503, "Chưa cấu hình API key trong .env")
    headers = {"Authorization": f"Bearer {API_KEY}"}
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.get(f"{API_BASE}/models", headers=headers)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(502, str(e))

@app.get("/api/usage")
async def usage():
    if not API_KEY: raise HTTPException(503, "Chưa cấu hình API key trong .env")
    headers = {"Authorization": f"Bearer {API_KEY}"}
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.get(f"{API_BASE}/usage", headers=headers)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(502, str(e))

@app.post("/api/chat")
async def chat(req: ChatRequest):
    project_dir = safe_project(req.project)
    context_files = []
    for p in sorted(project_dir.rglob("*")):
        if p.is_file() and len(context_files) < MAX_FILES:
            try:
                rel = p.relative_to(project_dir).as_posix()
                content = p.read_text("utf-8", errors="replace")
                context_files.append({"path": rel, "content": content[:30000]})
            except OSError: pass

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if context_files:
        messages.append({"role": "system", "content": "Các file hiện có của dự án (chỉ sửa khi cần):\n" + json.dumps(context_files, ensure_ascii=False)})
    for item in req.history[-12:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            messages.append({"role": role, "content": content[:12000]})
    messages.append({"role": "user", "content": req.message[:20000]})

    payload = {"model": MODEL, "messages": messages, "temperature": 0.2}
    data = await fosta_post("/chat/completions", payload)
    content = extract_result(data)
    message, generated = parse_ai_payload(content)
    saved = []
    if len(generated) > MAX_FILES:
        raise HTTPException(413, "AI tạo quá số lượng file cho phép")
    for item in generated:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("content"), str):
            continue
        target = safe_file(project_dir, item["path"])
        body = item["content"]
        if len(body.encode("utf-8")) > MAX_FILE_BYTES:
            raise HTTPException(413, f"File quá lớn: {item['path']}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        saved.append({"path": item["path"].replace("\\", "/"), "bytes": len(body.encode("utf-8"))})
    return {"ok": True, "message": message, "files": saved, "project": project_dir.name}

@app.get("/api/files")
def list_files(project: str = "my-website"):
    base = safe_project(project)
    result = []
    for p in sorted(base.rglob("*")):
        if p.is_file():
            result.append({"path": p.relative_to(base).as_posix(), "bytes": p.stat().st_size})
    return {"files": result}

@app.get("/api/file")
def get_file(path: str, project: str = "my-website"):
    base = safe_project(project); target = safe_file(base, path)
    if not target.is_file(): raise HTTPException(404, "Không tìm thấy file")
    if target.stat().st_size > MAX_FILE_BYTES: raise HTTPException(413, "File quá lớn để xem")
    return {"path": path, "content": target.read_text("utf-8", errors="replace")}

@app.put("/api/file")
def put_file(body: dict):
    base = safe_project(str(body.get("project", "my-website")))
    path = body.get("path"); content = body.get("content")
    if not isinstance(path, str) or not isinstance(content, str): raise HTTPException(400, "Thiếu path/content")
    if len(content.encode("utf-8")) > MAX_FILE_BYTES: raise HTTPException(413, "File quá lớn")
    target = safe_file(base, path); target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"ok": True}

@app.delete("/api/file")
def delete_file(path: str, project: str = "my-website"):
    base = safe_project(project); target = safe_file(base, path)
    if not target.is_file(): raise HTTPException(404, "Không tìm thấy file")
    target.unlink()
    return {"ok": True}

@app.get("/api/preview/{project}/{file_path:path}")
def preview(project: str, file_path: str = "index.html"):
    base = safe_project(project); target = safe_file(base, file_path)
    if not target.is_file(): raise HTTPException(404, "Không tìm thấy trang preview")
    return FileResponse(target)

@app.post("/api/test")
def test_project(body: dict):
    base = safe_project(str(body.get("project", "my-website")))
    results = []
    # Static syntax checks only: never execute generated project code on the host.
    for p in sorted(base.rglob("*")):
        if not p.is_file(): continue
        ext = p.suffix.lower()
        try:
            if ext == ".py":
                ast.parse(p.read_text("utf-8"))
                results.append({"file": str(p.relative_to(base)), "ok": True, "message": "Python syntax OK"})
            elif ext in (".js", ".mjs", ".cjs") and shutil.which("node"):
                run = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True, timeout=10)
                results.append({"file": str(p.relative_to(base)), "ok": run.returncode == 0, "message": (run.stderr or "JavaScript syntax OK")[:1000]})
            elif ext == ".php" and shutil.which("php"):
                run = subprocess.run(["php", "-l", str(p)], capture_output=True, text=True, timeout=10)
                results.append({"file": str(p.relative_to(base)), "ok": run.returncode == 0, "message": (run.stdout + run.stderr)[:1000]})
        except Exception as e:
            results.append({"file": str(p.relative_to(base)), "ok": False, "message": str(e)})
    return {"ok": all(x["ok"] for x in results), "checks": results, "note": "Chỉ kiểm tra cú pháp tĩnh; không thực thi code dự án."}

@app.get("/api/export/{project}")
def export_project(project: str):
    base = safe_project(project)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for p in base.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(base).as_posix())
    buffer.seek(0)
    return FileResponse if False else __import__("fastapi").responses.StreamingResponse(
        buffer, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{base.name}.zip"'}
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)
