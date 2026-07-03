# Legal QA Chatbot - RAG cho tài liệu Phụ Lục

Ứng dụng này là một backend RESTful đơn giản cho phép người dùng hỏi đáp trên một tài liệu pháp lý đã cung cấp:

```text
attachfile001 (1)/Phu luc/Phu luc I.pdf
```

Hệ thống dùng mô hình RAG: tài liệu được trích xuất thành văn bản, chia thành nhiều đoạn nhỏ, lưu vào SQLite, sau đó khi người dùng đặt câu hỏi thì backend tìm các đoạn liên quan và gửi chúng làm ngữ cảnh cho OpenAI API để sinh câu trả lời kèm nguồn tham chiếu.

## Kiến Trúc Tổng Quan

```text
Browser UI
   |
   | HTTP REST
   v
FastAPI Backend
   |
   |-- Import tài liệu PDF
   |-- Tách text và chia chunk
   |-- Tìm chunk liên quan theo keyword
   |-- Gọi OpenAI API để sinh câu trả lời
   |
   v
SQLite Database
   |
   |-- documents
   |-- document_chunks
   |-- conversations
   |-- messages
   |-- message_citations
```

Không dùng Docker, PostgreSQL hay vector database. Phiên bản hiện tại ưu tiên chạy local đơn giản với SQLite và OpenAI API.

## Thành Phần Chính

- `FastAPI`: cung cấp REST API và giao diện chat đơn giản tại `/`.
- `SQLite`: lưu tài liệu, metadata, các đoạn văn bản đã chia nhỏ, lịch sử hội thoại và citation.
- `SQLAlchemy`: ORM để thao tác database.
- `OpenAI API`: sinh câu trả lời dựa trên các đoạn nguồn được retrieval.
- `pdftotext`: trích xuất text từ PDF.
- `app/retrieval.py`: tìm các chunk phù hợp với câu hỏi bằng keyword matching.

## Luồng Import Tài Liệu

Khi gọi:

```http
POST /admin/import-documents
```

Backend sẽ:

1. Đọc đường dẫn tài liệu từ biến môi trường `DOCUMENT_ROOTS`.
2. Tính checksum để nhận biết tài liệu đã thay đổi hay chưa.
3. Dùng `pdftotext` để trích xuất nội dung PDF.
4. Chuẩn hóa text.
5. Chia text thành các chunk nhỏ.
6. Lưu metadata tài liệu vào bảng `documents`.
7. Lưu các chunk vào bảng `document_chunks`.

Với cấu hình hiện tại, hệ thống chỉ import:

```text
attachfile001 (1)/Phu luc/Phu luc I.pdf
```

## Luồng Hỏi Đáp RAG

Khi người dùng gửi câu hỏi qua UI hoặc API:

```http
POST /chat
```

Backend xử lý như sau:

1. Lưu câu hỏi của người dùng vào bảng `messages`.
2. Tách câu hỏi thành các keyword.
3. Tìm các chunk có keyword trùng với câu hỏi.
4. Nếu không có keyword phù hợp, hệ thống fallback về các chunk đầu của tài liệu.
5. Ghép các chunk liên quan thành context.
6. Gửi câu hỏi và context tới OpenAI API.
7. Lưu câu trả lời assistant vào bảng `messages`.
8. Lưu nguồn tham chiếu vào bảng `message_citations`.
9. Trả về answer và citation cho UI/API.

## Database Schema

Các bảng chính:

- `documents`: thông tin tài liệu, đường dẫn file, checksum, trạng thái import, metadata.
- `document_chunks`: các đoạn text nhỏ được tách từ tài liệu.
- `conversations`: thông tin phiên hội thoại.
- `messages`: lịch sử tin nhắn user và assistant.
- `message_citations`: nguồn tham chiếu được dùng cho từng câu trả lời.

Database mặc định:

```text
legal_chatbot.db
```

File này được tạo tự động khi ứng dụng khởi động.

## Cấu Trúc Mã Nguồn

```text
app/
  main.py             FastAPI app, REST endpoints, simple UI
  config.py           Đọc cấu hình từ .env
  database.py         Kết nối SQLite và tạo bảng
  models.py           SQLAlchemy models
  schemas.py          Pydantic request/response schemas
  ingestion.py        Import và xử lý tài liệu
  text_processing.py  Chuẩn hóa text, chia page/chunk
  retrieval.py        Tìm chunk liên quan
  openai_service.py   Gọi OpenAI API

tests/
  test_retrieval.py
  test_text_processing.py
  test_ui.py
```

## Cấu Hình

Tạo file `.env` từ mẫu:

```bash
cp .env.example .env
```

Các biến chính:

```env
DATABASE_URL=sqlite:///./legal_chatbot.db
OPENAI_API_KEY=
OPENAI_CHAT_MODEL=gpt-4.1
DOCUMENT_ROOTS=attachfile001 (1)/Phu luc/Phu luc I.pdf
RETRIEVAL_TOP_K=8
```

Điền OpenAI API key vào:

```env
OPENAI_API_KEY=your_api_key_here
```

## Cách Chạy Local

Cài dependencies:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Chạy server:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở UI:

```text
http://127.0.0.1:8000/
```

Swagger API docs:

```text
http://127.0.0.1:8000/docs
```

## API Chính

- `GET /`: giao diện chat đơn giản.
- `GET /health`: kiểm tra server.
- `POST /admin/import-documents`: import tài liệu Phụ Lục vào SQLite.
- `GET /documents`: danh sách tài liệu đã import.
- `GET /documents/{document_id}`: chi tiết tài liệu.
- `POST /conversations`: tạo hội thoại mới.
- `GET /conversations/{conversation_id}`: xem lịch sử hội thoại.
- `POST /chat`: gửi câu hỏi và nhận câu trả lời kèm nguồn.

Ví dụ hỏi qua API:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"Tài liệu này nói về nội dung gì?"}'
```

## Citation

Mỗi câu trả lời từ `/chat` có dạng:

```json
{
  "conversation_id": 1,
  "answer": "...",
  "citations": [
    {
      "document_id": 1,
      "chunk_id": 10,
      "source_label": "Phu luc I",
      "page_number": 1,
      "section_ref": null,
      "excerpt": "..."
    }
  ]
}
```

Citation giúp người dùng biết câu trả lời dựa trên đoạn nào trong tài liệu.

## Giới Hạn Hiện Tại

- Retrieval hiện tại là keyword-based, chưa dùng embeddings/vector search.
- Chỉ tập trung RAG trên một tài liệu Phụ Lục.
- Nếu câu hỏi dùng từ quá khác với nội dung tài liệu, kết quả retrieval có thể chưa chính xác.
- Đây là bản local đơn giản, chưa có authentication hoặc phân quyền admin.

## Kiểm Thử

Chạy test:

```bash
python -m pytest tests
```

Chạy kiểm tra compile:

```bash
python -m compileall app tests
```
