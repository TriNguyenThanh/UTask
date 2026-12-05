# Demo Chatbot Agent (Hướng A — không sửa `apps/web`)

Giao diện demo độc lập kiểm thử luồng chatbot AI Service qua Nginx Gateway (`http://localhost:8080`).

Mã demo nằm tại [index.html](index.html); các luồng cần đối chiếu được tổng hợp
tại [pipelines.md](pipelines.md). Đây là công cụ thử nghiệm độc lập, chưa phải
giao diện chatbot đã tích hợp vào `apps/web`. Luồng thật với backend và nhà
cung cấp mô hình **Chưa xác minh** trong lần kiểm tra trước commit này.

## 1. Điều kiện phía Backend

- Bật Docker Compose có profile `ai-service` (cùng `core-service`, `postgres`, `redis`, `nginx`).
- Chat routes AI Service luôn được khởi tạo; demo này dùng fixture với
  `MOCK_TEST=true` (chỉ development/test), không gọi REST Work.
- Cấu hình `AI_MODEL`, `AI_LLM_API_BASE`, `AI_LLM_API_KEY` hợp lệ.
- Tài khoản đăng nhập dùng để test phải có `user_id` nằm trong danh sách `members` của [`apps/ai-service/src/infrastructure/fixtures/chat.json`](../../../../apps/ai-service/src/infrastructure/fixtures/chat.json) (ví dụ Leader Minh: `00000000-0000-4000-8000-000000000001`).

## 2. Chạy Demo HTML

Chạy bằng HTTP server local để hợp lệ CORS của Nginx (`http://localhost:*`, không mở bằng `file://`):

```bash
uv run --no-project --python 3.12 python -m http.server 5500 --directory docs/web/demos/chatbot-agent
```

Mở trình duyệt tại `http://localhost:5500`.

## 3. Các kịch bản có thể thử trực tiếp

1. **Đăng nhập giống `apps/web` (Phương án 1):** Mở `http://localhost:5500` sẽ thấy màn hình đăng nhập cấu trúc `AuthLayout` + `LoginForm` gọi `POST /api/auth/login` (hoặc mở phần *Tùy chọn Demo* để dán sẵn Bearer token khi test độc lập AI Service). Sau khi đăng nhập mới vào Workspace và hiện nút nổi chatbot.
2. Mở/ẩn panel bằng nút nổi ở góc dưới bên phải và nút **Ẩn** trên thanh tiêu đề (ẩn panel không hủy lượt đang chạy).
3. Chọn đối tượng ngữ cảnh (`Project`, `Task UTASK-1`, `Sprint 1`) để kiểm tra `initial_target`.
4. Gửi tin nhắn qua `POST /api/ai/v1/chat/turns` và theo dõi tiến độ `SSE` (`GET /api/ai/v1/chat/turns/{id}/events`), thử nút **Hủy**.
5. Xem 3 dạng kết quả (`answer` + `sources`, `clarification` chọn nhanh, `plan` Trước/Sau + chỉnh sửa qua `POST /revisions`).
6. **Kiểm tra F5 & Đăng xuất:** Nhấn **F5** để kiểm tra thử khôi phục qua `POST /api/auth/refresh` (cookie + `X-CSRFToken`) và fallback giữ tạm token trong `sessionStorage` theo Phương án 1 để nối lại lượt/kế hoạch; bấm **Đăng xuất** để thu hồi phiên trên Identity (`DELETE /api/auth/sessions/{id}`) và xóa sạch `sessionStorage`.
