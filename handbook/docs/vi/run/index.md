# Chạy

Dùng [bộ giao diện React chat](chat-react.md) để ghép thành phần, hoặc [widget chat](chat-widget.md) để thêm bong bóng vào website.

Để tạo client riêng cho chat công khai, xem [Chat API](chat-api.md) và
[Xác thực bên thứ ba](chat-third-party-auth.md).

Workflow chạy được theo sáu cách. Cách nào cũng đi qua cùng một engine, tạo
cùng một kiểu trace và hiện trong lịch sử run (**Chạy → Xem tất cả**).

| Bắt đầu bởi | Cách | Nhãn trong Lịch sử |
| --- | --- | --- |
| Trình soạn thảo | **Chạy**, **Một bước** hoặc **Chạy tới đây**, qua `/ws/run` | — |
| Dịch vụ khác | `POST /api/hooks/workflows/{wid}/runs` với token của workflow | **API** |
| Client MCP | Công cụ `run_...` của workflow tại `/mcp`, với token của workflow | **API** |
| Lịch | Lịch cron gắn với workflow | **Lịch** |
| Tin nhắn chat | Một từ lệnh gửi tới Slack app hoặc bot Telegram | **Chat** |
| Người tiếp tục run | Duyệt, từ chối hoặc trả lời node Human đang chờ | — |

<div class="grid cards" markdown>

-   :material-chart-gantt:{ .lg .middle } **[Run và trace](traces.md)**

    ---

    Timeline Logs, chạy từng bước, huỷ, giới hạn và chi phí.

-   :material-account-check:{ .lg .middle } **[Duyệt bởi người](human-approval.md)**

    ---

    Run đang chờ, thông báo và duyệt qua chat.

-   :material-robot-happy-outline:{ .lg .middle } **[AI duyệt yêu cầu phê duyệt](ai-review.md)**

    ---

    Gợi ý câu trả lời, quy tắc tự động duyệt, giới hạn ngày và nút ngắt khẩn.

-   :material-api:{ .lg .middle } **[API trigger và webhook](api-triggers.md)**

    ---

    Token, run sync và async, callback có chữ ký, worker.

-   :material-code-json:{ .lg .middle } **[API công khai và SDK](public-api.md)**

    ---

    Client Python và TypeScript cho workflow, đọc/ghi Tập dữ liệu và lịch chạy.

-   :material-server-network:{ .lg .middle } **[API tương thích LangGraph](agent-server-api.md)**

    ---

    Gọi workflow đã xuất bản qua các endpoint chuẩn của LangGraph Agent Server.

-   :material-tools:{ .lg .middle } **[Workflow làm công cụ MCP](mcp-server.md)**

    ---

    Claude Desktop, Cursor và agent khác gọi workflow như một công cụ.

-   :material-calendar-clock:{ .lg .middle } **[Lịch chạy](schedules.md)**

    ---

    Cron, múi giờ và các mốc bị lỡ.

-   :material-message-text-outline:{ .lg .middle } **[Chạy từ chat](chat-triggers.md)**

    ---

    Tin nhắn tới Slack app hoặc bot Telegram chạy workflow; bot trả lời.

-   :material-currency-usd:{ .lg .middle } **[Khoản chi từ Telegram](telegram-expenses.md)**

    ---

    Mẫu đầu cuối kết hợp xét duyệt Telegram, model dự phòng và ghi Google Sheets.

-   :material-chat-processing-outline:{ .lg .middle } **[Chat](chat.md)**

    ---

    Chat với workflow ngay trong studio, có bộ nhớ và các bước.

-   :material-api:{ .lg .middle } **[Chat API](chat-api.md)**

    ---

    Contract HTTP có phiên bản và WebSocket có kiểu cho client chat tuỳ biến.

-   :material-react:{ .lg .middle } **[Bộ giao diện React chat](chat-react.md)**

    ---

    Hook `useChat` và các thành phần đồng bộ Studio từ `@superstep/react`.

-   :material-message-badge-outline:{ .lg .middle } **[Widget chat](chat-widget.md)**

    ---

    Bong bóng chat nhúng nhanh và sự kiện `window.Superstep` cho mọi website.

-   :material-cellphone-link:{ .lg .middle } **[Chat trong ứng dụng native](chat-native-webview.md)**

    ---

    Truyền token chat ngắn hạn vào WebView trên iOS, Android và React Native.

-   :material-shield-key-outline:{ .lg .middle } **[Xác thực chat bên thứ ba](chat-third-party-auth.md)**

    ---

    Cấp token chat theo từng người dùng từ backend của bạn qua chat app key.

-   :material-flask-outline:{ .lg .middle } **[Kiểm thử workflow](tests.md)**

    ---

    Test case, Chạy tất cả, so sánh với phiên bản trước.

</div>
