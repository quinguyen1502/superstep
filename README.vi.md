<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/superstep-mark-dark.svg">
    <img src="frontend/public/brand/superstep-mark.svg" alt="Superstep logo" width="140" height="140">
  </picture>

  <h3><b>Superstep</b></h3>
  <p>Studio LangGraph trực quan, mã nguồn mở<br>Kéo thả đồ thị • Theo dõi run trực tiếp • Duyệt bởi con người • Node code Python &amp; TypeScript</p>

  <p>
    <a href="https://github.com/quinguyen1502/superstep/stargazers"><img src="https://img.shields.io/github/stars/quinguyen1502/superstep?style=social" alt="GitHub stars"></a>
    <a href="LICENSE"><img src="https://img.shields.io/github/license/quinguyen1502/superstep" alt="License"></a>
    <a href="https://github.com/quinguyen1502/superstep/actions/workflows/ci.yml"><img src="https://github.com/quinguyen1502/superstep/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="https://quinguyen1502.github.io/superstep/vi/"><img src="https://github.com/quinguyen1502/superstep/actions/workflows/handbook.yml/badge.svg" alt="Handbook"></a>
  </p>

  <a href="README.md">English</a> · <b>Tiếng Việt</b>
</div>

<p align="center"><b>Dựng workflow LangGraph trên trình duyệt và chạy chúng như một dịch vụ.</b></p>

<p align="center"><a href="https://quinguyen1502.github.io/superstep/vi/">Tài liệu</a> • <a href="https://quinguyen1502.github.io/superstep/vi/#video">Video bắt đầu nhanh</a> • <a href="https://quinguyen1502.github.io/superstep/vi/reference/api/">HTTP API</a> • <a href="https://quinguyen1502.github.io/superstep/vi/run/public-api/">API công khai và SDK</a> • <a href="https://quinguyen1502.github.io/superstep/vi/reference/architecture/">Kiến trúc</a></p>

<img src="handbook/docs/vi/images/overview.png" alt="Trình soạn thảo Superstep: workflow rẽ nhánh, cài đặt node, run đang chờ người duyệt và khung Chat" width="100%">

<table>
  <tr>
    <td width="33%" align="center"><img src="handbook/docs/vi/images/chat-tab.png" alt="Chat với workflow" width="100%"><p>Chat với workflow</p></td>
    <td width="33%" align="center"><img src="handbook/docs/vi/images/datasets-grid.png" alt="Bảng tập dữ liệu với các cột có kiểu và tổng hợp cột" width="100%"><p>Bảng tập dữ liệu và tổng hợp</p></td>
    <td width="33%" align="center"><img src="handbook/docs/vi/images/settings-usage.png" alt="Bảng điều khiển Sử dụng hiển thị tỉ lệ run thành công, số token và chi phí ước tính" width="100%"><p>Bảng theo dõi sử dụng</p></td>
  </tr>
</table>

## Vì sao chọn Superstep?

<table>
  <tr>
    <td width="50%" valign="top"><b>Đồ thị trực quan</b><br>Kéo node, nối cạnh; lưu dạng JSON, biên dịch thành <code>StateGraph</code> của LangGraph</td>
    <td width="50%" valign="top"><b>Run trực tiếp</b><br>Trace và thay đổi state của từng node khi đang chạy; debug từng bước và chạy tới node chọn</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>Con người duyệt</b><br>Dừng chờ duyệt trong studio, Slack, Telegram, email hoặc Teams; hỗ trợ AI duyệt</td>
    <td width="50%" valign="top"><b>Trigger</b><br>HTTP API có token, webhook có chữ ký, lịch cron, lệnh chat</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>Code Python & TypeScript</b><br>Node code trong sandbox Docker khoá chặt với môi trường có phiên bản; mọi model, MCP và pgvector</td>
    <td width="50%" valign="top"><b>Xuất workflow</b><br>Xem và xuất mã LangGraph sang Python hoặc TypeScript kèm liên kết Dataset</td>
  </tr>
</table>

## Bắt đầu nhanh

```bash
git clone https://github.com/quinguyen1502/superstep.git
cd superstep && ./dev.sh
```

Mở <http://localhost:5173> và tạo tài khoản bằng **Đăng ký** (ngoài production
còn có sẵn tài khoản demo `admin@example.com` / `admin123`). Tài liệu API ở
<http://localhost:8000/docs>. Node LLM trả lời bằng bản mock offline cố định
cho tới khi bạn thêm credential của model. Phần
[Bắt đầu nhanh](https://quinguyen1502.github.io/superstep/vi/start/quickstart/)
hướng dẫn dựng, chạy, duyệt và gọi workflow đầu tiên trong khoảng mười phút.

Để chạy một instance với Docker, cài CLI `superstep` (cũng có thể gọi `sstep`) và để CLI thiết lập:

```bash
curl -fsSL https://raw.githubusercontent.com/quinguyen1502/superstep/main/scripts/install.sh | sh
superstep install           # sau đó: superstep doctor, upgrade, backup
```

Hoặc tự chạy đủ stack (Postgres có pgvector, Redis, API, worker, nginx):

```bash
cp .env.example .env        # đặt JWT_SECRET và POSTGRES_PASSWORD
docker compose up --build   # http://localhost:8080
```

## Tính năng

1. **Trình soạn thảo trực quan.** Xây dựng workflow với node LLM, Agent,
   Condition, Human và Code. Bắt đầu từ thư viện mẫu, dùng state có kiểu,
   reducer và tham chiếu `{{state.field}}` được Studio kiểm tra trước khi chạy.
2. **Tập dữ liệu (Datasets).** Tạo bảng cá nhân hoặc nhóm với cột có kiểu,
   kiểm tra hợp lệ, phân quyền theo phạm vi và nhập/xuất CSV. Cấu hình cột
   Formula và Relation (`STUDIO_ENABLE_DATASET_RELATIONS=1`), theo dõi lưới
   cập nhật trực tiếp, chia sẻ link chỉ đọc hoặc tích hợp qua SDK Python và
   TypeScript có kiểu tĩnh. Kết hợp bộ lọc lồng nhau, gom nhóm, ghim cột và
   tổng hợp cột; dán hoặc điền hàng loạt có hoàn tác. Node Dataset và công cụ
   Agent đọc, ghi và tổng hợp dòng trong giới hạn quyền của workflow.
   [Hướng dẫn Tập dữ liệu](https://quinguyen1502.github.io/superstep/vi/guide/datasets/)
3. **Kho lưu trữ riêng tư (Private Storage).** Thư viện bộ sưu tập và tệp tùy
   chọn (`fs` hoặc S3) kèm xem trước trong Studio, cấp quyền cho từng workflow
   và đọc nội dung UTF-8 `.txt`/`.csv` có giới hạn dung lượng trực tiếp trong
   node LLM.
   [Hướng dẫn Kho lưu trữ](https://quinguyen1502.github.io/superstep/vi/guide/storage/)
4. **Trace của run:** thời gian, token và chi phí từng node, input, output và
   state diff của mỗi bước, debug từng bước và chạy tới node đã chọn. Test case
   kiểm tra kết quả workflow, và có thể so sánh giữa các lần chạy test.
5. **Node Agent:** model tự chọn và gọi các công cụ bạn cho phép (công cụ máy
   chủ MCP, yêu cầu HTTP, thao tác Google Drive/Sheets, công cụ trình duyệt,
   hàm có sẵn, tìm trong kho tri thức) tới khi trả lời được, có giới hạn số
   vòng và bước duyệt trước các công cụ bạn đánh dấu. Các Agent có thể chuyển
   giao hội thoại cho nhau, chat tiếp tục với agent trả lời gần nhất, minh họa
   qua mẫu Bộ phận hỗ trợ.
   [Hướng dẫn Công cụ trình duyệt](https://quinguyen1502.github.io/superstep/vi/guide/browser/)
6. **Duyệt giữa chừng (human-in-the-loop):** node Human dừng run tại
   checkpoint; duyệt trong hộp Duyệt của studio, hoặc qua Slack, Telegram,
   WhatsApp, email hay Teams; hạn chờ gửi nhắc, chuyển người duyệt hoặc cho run
   hết hạn. AI duyệt có thể gợi ý câu trả lời hoặc tự động duyệt theo quy tắc,
   kèm giới hạn hằng ngày, nút ngắt khẩn và thông báo tới chủ run.
7. **Chat và SDK nhúng:** chat với workflow ngay trong Studio, trên trang công
   khai, bằng bộ công cụ `@superstep/react` hoặc qua widget nhúng cấu hình
   được; người dùng có thể sửa/tạo lại nhánh hội thoại và đính kèm ảnh hay tài
   liệu đi tới node LLM và Agent. Xác thực người dùng cuối bằng token ký từ
   bên thứ ba; lưu tệp trong database, thư mục hoặc S3 và di chuyển giữa các
   backend bằng `superstep attachments migrate`.
8. **Trigger và lịch chạy.** Khởi chạy run đồng bộ hoặc bất đồng bộ với token
   của workflow, hoặc kích hoạt từ Slack hay Telegram. Cấu hình webhook kết quả
   có chữ ký và retry. Đặt lịch cron theo múi giờ trong Studio, hoặc quản lý và
   xem trước qua SDK Python và TypeScript.
   [API lịch chạy công khai](https://quinguyen1502.github.io/superstep/vi/run/public-api/#schedules)
9. **Độ tin cậy:** checkpoint trong database, job của worker có lease, side
   effect thực hiện gần như đúng một lần (effectively-once) nhờ idempotency
   key và sổ ghi kết quả.
10. **Model và công cụ:** OpenAI, Anthropic, OpenRouter, Ollama, LM Studio và
    server tương thích OpenAI; kho tri thức pgvector; máy chủ MCP; node code
    Python và TypeScript với môi trường thư viện có phiên bản trong container
    Docker khoá chặt.
    [Hướng dẫn Môi trường chạy Code](https://quinguyen1502.github.io/superstep/vi/operate/code-runtime/)
11. **Vận hành và quan sát hệ thống.** Theo dõi token và chi phí ước tính theo
    model, người dùng và nhóm. Đặt ngân sách tháng kèm cảnh báo, giám sát tỉ lệ
    run thành công, độ sẵn sàng API và thu thập metric/trace qua OpenTelemetry.
    Studio có phân quyền vai trò, nhật ký audit và lịch sử phiên bản workflow.
    CLI cài đặt, nâng cấp, sao lưu và kiểm tra hệ thống.
    [Hướng dẫn Quan sát hệ thống](https://quinguyen1502.github.io/superstep/vi/operate/observability/)
12. **Xuất workflow.** Dùng tab Code để xem mã LangGraph sinh ra cho node đang
    chọn. Xuất các workflow được hỗ trợ thành file Python hoặc TypeScript
    (LangGraph.js) hoặc dự án chạy được độc lập, kèm liên kết Dataset Formula
    và Relation khi áp dụng.
    [Hướng dẫn Xuất mã](https://quinguyen1502.github.io/superstep/vi/guide/python-export/)

## Cách hoạt động

```mermaid
flowchart LR
  UI[Trình soạn thảo<br/>React Flow] -- REST + WebSocket --> API[FastAPI]
  SVC[Dịch vụ khác] -- "POST /api/hooks/…/runs" --> API
  API --> DB[(SQLite hoặc<br/>Postgres + pgvector)]
  API -- job --> Q[(Bộ nhớ hoặc Redis)] --> W[Worker]
  API & W --> G[LangGraph StateGraph]
  G --> M[Nhà cung cấp LLM] & T[HTTP · MCP · SMTP] & S[Sandbox Docker]
```

Run khởi chạy từ trình soạn thảo được thực thi ngay trong process API và gửi sự kiện qua
WebSocket. Run gọi qua API, run theo lịch và run được khôi phục đi qua hàng
đợi tới worker. Chi tiết:
[Kiến trúc](https://quinguyen1502.github.io/superstep/vi/reference/architecture/).

## Triển khai

**Demo trực tuyến:** [superstep-demo.onrender.com](https://superstep-demo.onrender.com) (bấm "Dùng thử demo"). Bản demo chạy trên gói miễn phí của Render: lần tải đầu có thể mất khoảng 30 giây trong lúc máy chủ khởi động lại, dữ liệu được đặt lại mỗi khi máy chủ nghỉ, và thay đổi không được lưu. Node Code, HTTP và Send email đang tắt, model trả lời bằng mock; xem [docs/deploy/demo.vi.md](docs/deploy/demo.vi.md).

Trên máy chủ của bạn, `superstep install` dựng image all-in-one hoặc đủ stack, còn `superstep upgrade`, `backup` và `doctor` hỗ trợ vận hành ([CLI](https://quinguyen1502.github.io/superstep/vi/operate/cli/)).

Triển khai image all-in-one (giao diện, API và WebSocket trên một cổng; SQLite trên volume hoặc Postgres):

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/quinguyen1502/superstep)
[![Deploy to Heroku](https://www.herokucdn.com/deploy/button.svg)](https://www.heroku.com/deploy?template=https://github.com/quinguyen1502/superstep)
[![Deploy to DO](https://www.deploytodo.com/do-btn-blue.svg)](https://cloud.digitalocean.com/apps/new?repo=https://github.com/quinguyen1502/superstep/tree/main)
[![Deploy to Koyeb](https://www.koyeb.com/static/images/deploy/button.svg)](https://app.koyeb.com/deploy?type=docker&image=ghcr.io/quinguyen1502/superstep:latest&name=superstep&ports=8000;http;/&env%5BSTUDIO_ADMIN_EMAILS%5D=&env%5BJWT_SECRET%5D=&env%5BSTUDIO_SECRET_KEY%5D=&env%5BDATABASE_URL%5D=)

Fly.io, Railway, Zeabur, Northflank, Coolify và Dokploy (cách đầy đủ tính năng với sandbox Docker), các biến thể Postgres và worker, tài khoản admin đầu tiên và các biến môi trường:
[`docs/deploy/`](docs/deploy/README.vi.md). Trên các nền tảng được quản lý, node Code chạy trực tiếp trên server (không có sandbox Docker); hãy đọc hướng dẫn trước.

## Tài liệu

| Chủ đề | Phần trong handbook |
| --- | --- |
| Cài đặt, bắt đầu nhanh, khái niệm | [Bắt đầu](https://quinguyen1502.github.io/superstep/vi/start/) |
| Trình soạn thảo, node, state, node Agent, chế độ Code, trình duyệt, Dataset, Storage | [Xây dựng](https://quinguyen1502.github.io/superstep/vi/guide/) |
| Trace, test, chat, bộ React, widget, duyệt giữa chừng, trigger, lịch chạy | [Chạy](https://quinguyen1502.github.io/superstep/vi/run/) |
| Triển khai, CLI, tài khoản, vai trò, nhà cung cấp, kênh duyệt, môi trường Code, quan sát | [Vận hành](https://quinguyen1502.github.io/superstep/vi/operate/) |
| Cấu hình, HTTP API, mã lỗi, kiến trúc | [Tham chiếu](https://quinguyen1502.github.io/superstep/vi/reference/) |
| Khởi chạy workflow từ dịch vụ khác: SDK Python và TypeScript, tham chiếu API công khai | [API công khai và SDK](https://quinguyen1502.github.io/superstep/vi/run/public-api/), [tham chiếu](https://quinguyen1502.github.io/superstep/vi/reference/public-api/) |

Mã nguồn handbook nằm ở [`handbook/`](handbook/README.md). Mọi biến môi trường
có trong [`.env.example`](.env.example) và mọi mã lỗi trong
[`docs/api-errors.md`](docs/api-errors.md).

## Phát triển

```bash
cd backend && .venv/bin/python -m pytest -q
npm ci
npm run build && npm run lint && npm test
npm run test:e2e
```

| Đường dẫn | Nội dung |
| --- | --- |
| `backend/app/` | App FastAPI: router → service → repository và engine LangGraph ([các lớp](docs/backend-architecture.md)) |
| `frontend/` | React, TypeScript, Vite, React Flow, Tailwind v4, shadcn/ui ([quy tắc UI](docs/ui-conventions.md)) |
| `packages/react/` | Bộ giao diện React chat dùng chung (`@superstep/react`) và widget nhúng cấu hình được (`window.Superstep`) |
| `handbook/` | Site tài liệu (Zensical) |
| `sdk/` | Client Python (`superstep`) và TypeScript (`@superstep/sdk`) cho API công khai ([SDK](sdk/README.md)); spec ở `docs/api/openapi.public.json` |
| `scripts/promo/` | Công cụ render video bắt đầu nhanh |
| `.factory/` | Quy trình giao việc (AI Software Factory); kho của nó lưu requirement, decision, task, review và QA |

## Đóng góp

Thay đổi đi theo quy trình trong [`AGENTS.md`](AGENTS.md): một requirement và
một task trong kho của factory, branch `factory/task-<id>-<name>`, kiểm tra,
review, và merge sau khi có người duyệt. Xem
[Phát triển](https://quinguyen1502.github.io/superstep/vi/reference/development/)
để biết cách cài môi trường test và quy ước của từng lớp.

## Giấy phép

[MIT](LICENSE)
