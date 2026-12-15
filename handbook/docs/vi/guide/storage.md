# Kho lưu trữ

Kho lưu trữ riêng tư (Storage) cung cấp thư viện tệp có kiểm soát truy cập trong Studio, cho phép bạn tải tệp lên một lần và dùng lại trong các workflow được cấp quyền.

Kho lưu trữ (Storage) được bật mặc định (`STUDIO_ENABLE_STORAGE=1`). Để tắt, hãy đặt `STUDIO_ENABLE_STORAGE=0` trên cả tiến trình API và worker. Ở chế độ demo công khai (`STUDIO_DEMO_MODE=true`), các bộ sưu tập mẫu chỉ mở ở chế độ đọc và thao tác đọc tệp từ workflow bị tắt. Xem [Cấu hình](../reference/configuration.md#storage-preview).

## Bộ sưu tập, tải lên và xem trước {#library}

Mở **Kho lưu trữ** từ thanh điều hướng Studio để xem các bộ sưu tập cá nhân hoặc của nhóm mà bạn có quyền truy cập. Người dùng có quyền `resources.manage` có thể tạo bộ sưu tập, tải tệp lên và xoá tệp hoặc bộ sưu tập trống; người xem chỉ có thể duyệt, xem trước và tải tệp xuống.

![Bộ sưu tập Kho lưu trữ với danh sách tệp và nút đổi bố cục](../images/storage-library.png)

- **Quyền sở hữu**: Để trống nhóm nếu tạo bộ sưu tập cá nhân, hoặc chọn một nhóm để chia sẻ quyền xem với các thành viên trong nhóm. Chỉ người quản lý bộ sưu tập (chủ sở hữu cá nhân hoặc thành viên nhóm có quyền `resources.manage`) mới được tải tệp lên, cấp quyền workflow hoặc xoá.
- **Tải lên an toàn khi thử lại**: Nhấn **Tải tệp lên** để mở hộp thoại tải tệp, kéo thả tệp hoặc chọn tệp từ máy. Mỗi lần tải lên tạo một khoá định danh an toàn để khi thử lại sẽ không sinh bản sao trùng lặp. Tệp tải dở hoặc chưa kiểm tra toàn vẹn sẽ không xuất hiện trong danh sách hay hộp chọn của workflow.
- **Bố cục danh sách và lưới**: Chuyển đổi giữa **Danh sách** và **Lưới** (lưu riêng trên trình duyệt), thu gọn hoặc mở rộng thanh bên bộ sưu tập và tìm kiếm tệp theo tên.
- **Xem trước giới hạn dung lượng**: Mở trực tiếp các tệp văn bản UTF-8 CSV/TSV (chế độ Bảng và Văn bản thô), JSON định dạng đẹp, văn bản thuần, hình ảnh, PDF, âm thanh hoặc video ngay trên trình duyệt. Tệp quá lớn hoặc định dạng khác sẽ hiện nút **Tải xuống**.
- **Xác nhận khi xoá**: Khi xoá tệp hoặc bộ sưu tập trống, bạn phải gõ đúng tên mục đó để xác nhận. Không thể xoá bộ sưu tập khi bên trong vẫn còn tệp.

## Đọc và ghi tệp trong workflow {#workflows}

Workflow không tự động truy cập được mọi bộ sưu tập Storage. Người quản lý bộ sưu tập cần cấp quyền trên tab **Quyền workflow** của bộ sưu tập trước (`read`, `write`, hoặc `read_write`; thao tác ghi yêu cầu quyền `resources.manage`):

- **Node LLM (Cài đặt → Đọc tệp Storage)**: Chọn tệp cố định hoặc gắn một trường state (`doc_id`) để đọc tối đa `STUDIO_STORAGE_READ_MAX_KB` KiB (mặc định `64`) nội dung UTF-8 `.txt`, `.csv`, `.md` hoặc `.json` đưa thẳng vào prompt.
- **Node Storage (`read_file`, `write_file`, `list_files`)**: Node chuyên biệt trên canvas để đọc tệp, liệt kê/tìm tệp trong bộ sưu tập hoặc ghi tệp văn bản UTF-8 (`.txt`/`.csv`/`.md`/`.json`) với khoá idempotent theo lần chạy và không ghi khi `dry_run`.
- **Công cụ Storage cho Agent (`list_files`, `read_file`, `write_file`)**: Cho phép Agent gọi thao tác đọc/liệt kê/ghi có kiểm soát trong một bộ sưu tập theo quyền workflow đã cấp.

Khi thực thi, máy chủ kiểm tra lại quyền truy cập bộ sưu tập của người chạy, cấp quyền (`read`, `write`, `read_write`) và phạm vi sở hữu/nhóm. Nội dung tệp không bao giờ lưu vào state, trace hay checkpoint. Các trigger công khai từ chối đọc Storage (`STORAGE_TRIGGER_UNAVAILABLE`), còn workflow xuất sang Python/TypeScript sẽ gọi Public v1 Storage API của Superstep bằng `SUPERSTEP_URL` và token `sttok_` từ biến môi trường.

## Liên kết chia sẻ công khai {#public-shares}

Người quản lý bộ sưu tập có thể mở tab **Liên kết chia sẻ** (hoặc nhấn biểu tượng chia sẻ ở từng dòng tệp) để tạo liên kết chỉ đọc cho cả bộ sưu tập hoặc một tệp riêng lẻ, kèm tuỳ chọn thời hạn (`24 giờ`, `7 ngày`, `30 ngày`, `90 ngày`, hoặc không hết hạn).

- **Bảo mật token**: Token chia sẻ (`stsh_…`) chỉ nằm trong fragment URL (`/storage-view#<token>`) và gửi qua header `X-Storage-Share` tới `/api/public/v1/storage-view`, không lộ ra nhật ký truy cập hay header `Referer`. Hệ thống chỉ lưu mã băm SHA-256 trong `storage_shares`.
- **Quản lý vòng đời**: Có thể đổi liên kết để vô hiệu hoá URL cũ ngay lập tức hoặc thu hồi bằng hộp thoại xác nhận nhập đúng tên. Tệp tải về luôn đính kèm `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`, `Cache-Control: no-store` và giới hạn tần suất (`STUDIO_PUBLIC_STORAGE_RATE_IP`, `STUDIO_PUBLIC_STORAGE_RATE_LINK`).

## Công cụ Storage trong Studio MCP {#studio-mcp}

Máy chủ Studio Authoring MCP (`/mcp/studio`, phạm vi `studio:read` và `studio:write`) cung cấp 6 công cụ Storage không huỷ hoại cho trợ lý AI:

- `studio_list_storage_collections`, `studio_list_storage_files`, `studio_read_storage_file` (`studio:read`)
- `studio_create_storage_collection`, `studio_upload_storage_text_file`, `studio_grant_storage_workflow` (`studio:write`)

## Storage API v1 và các SDK {#api-and-sdks}

Dịch vụ bên ngoài có thể thao tác trên một bộ sưu tập qua REST API công khai (`/api/v1/storage/collections/{collection_id}/files`) bằng Bearer token giới hạn phạm vi (`sttok_…`) tạo trong **Quyền workflow → Token API Kho lưu trữ** (`read`, `write`, `read_write`, tuỳ chọn **Cho phép xoá tệp**).

=== "Python SDK"

    ```python
    from superstep import StorageClient

    with StorageClient(base_url="https://studio.example.com", collection_id="<collection_id>", token="sttok_...") as storage:
        uploaded = storage.upload_file("notes.md", "# Tóm tắt\nSẵn sàng\n", content_type="text/markdown")
        files = storage.list_files(q="notes")
        data = storage.download_file(uploaded["id"])
    ```

=== "TypeScript SDK"

    ```ts
    import { StorageClient } from '@superstep/sdk'

    const storage = new StorageClient({
      baseUrl: 'https://studio.example.com',
      collectionId: '<collection_id>',
      token: 'sttok_...',
    })
    const uploaded = await storage.uploadFile('notes.md', '# Tóm tắt\nSẵn sàng\n', { contentType: 'text/markdown' })
    const files = await storage.listFiles({ q: 'notes' })
    const bytes = await storage.downloadFile(uploaded.id)
    ```

### Phạm vi chạy được hỗ trợ {#execution-scope}

| Bề mặt hoặc trigger | Có đọc được tệp Storage? | Hành vi |
| --- | --- | --- |
| Chạy trực tiếp trong Studio (`ui`) | Có | Đọc tệp UTF-8 `.txt`/`.csv` khi quyền workflow và người chạy hợp lệ. |
| **Kiểm thử workflow** trong Studio (`test`) | Có | Kiểm tra quyền và đọc nội dung giới hạn khi chạy test. |
| Workflow con trong **Subgraph** (`ui` hoặc `test`) | Có | Kiểm tra theo quyền riêng của workflow con và phạm vi nhóm/chủ sở hữu tương ứng. |
| Trigger API / webhook (`api`) | Không | Báo lỗi tường minh (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Lịch chạy tự động (`schedule`) | Không | Báo lỗi tường minh (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Studio Chat, trang chat công khai `/c/{slug}`, trigger chat (`chat`) | Không | Báo lỗi tường minh (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Chế độ demo (`STUDIO_DEMO_MODE=true`) | Không | Có thể duyệt, xem trước và tải xuống các tệp Storage mẫu ở chế độ chỉ đọc, còn việc đọc Storage khi chạy workflow vẫn bị tắt (`STORAGE_TRIGGER_UNAVAILABLE`, hoặc `STORAGE_DISABLED` nếu đặt `STUDIO_ENABLE_STORAGE=0`). |
| Chạy thử workflow chưa lưu | Không | Bị từ chối (`STORAGE_GRANT_DENIED`). |
| Sandbox node Code (Python / TypeScript) | Không | Node Code không có credential Storage, không truy cập mạng và không mount thư mục Storage. |
| Xuất workflow sang Python và TypeScript | Có (qua Storage API v1) | Sinh hàm `storage_call` / `storageCall` đọc `SUPERSTEP_URL`, `STORAGE_COLLECTION_<n>_ID`, `STORAGE_COLLECTION_<n>_TOKEN` (`sttok_`) và `STORAGE_FILE_<m>_ID` từ biến môi trường; không chép ID hay bí mật Studio vào mã, và chạy mock an toàn khi chưa cấu hình. |

## Nơi lưu trữ, giới hạn và tệp đính kèm chat {#backends-and-limits}

Đặt biến `STUDIO_STORAGE_BACKEND` để chọn nơi lưu nội dung tệp:

- **`fs` (mặc định)**: Lưu các tệp trong thư mục `STUDIO_STORAGE_FS_PATH` (`/data/storage` trong container). Hãy gắn cùng một volume bền vững cho cả `api` và `worker`. Thư mục này phải tách riêng khỏi thư mục cơ sở dữ liệu và `STUDIO_ATTACHMENT_FS_PATH`.
- **`s3`**: Lưu đối tượng lên bucket tương thích S3 (`STUDIO_STORAGE_S3_BUCKET`, tuỳ chọn `STUDIO_STORAGE_S3_PREFIX` kèm hậu tố `storage-library/` tự động). Dùng chính sách bucket riêng tư và bật quy tắc hết hạn cho các lượt tải nhiều phần còn dang dở.

Tệp đính kèm trong chat (`STUDIO_ATTACHMENT_STORAGE`) vẫn giữ bảng dữ liệu, khoá lưu trữ và tiến trình dọn dẹp hoàn toàn độc lập với Kho lưu trữ riêng tư.

| Giới hạn | Biến môi trường | Giá trị mặc định |
| --- | --- | --- |
| Dung lượng tối đa mỗi tệp tải lên | `STUDIO_STORAGE_MAX_FILE_MB` | `10` MiB |
| Hạn mức dung lượng mỗi bộ sưu tập | `STUDIO_STORAGE_MAX_COLLECTION_MB` | `512` MiB |
| Số tệp tối đa mỗi bộ sưu tập | `STUDIO_STORAGE_MAX_COLLECTION_FILES` | `1.000` tệp |
| Ngân sách đọc của workflow | `STUDIO_STORAGE_READ_MAX_KB` | `64` KiB (UTF-8 `.txt`, `.csv`, `.md`, `.json`) |
| Giới hạn request chia sẻ công khai theo IP | `STUDIO_PUBLIC_STORAGE_RATE_IP` | `120` request / phút |
| Giới hạn request chia sẻ công khai theo link | `STUDIO_PUBLIC_STORAGE_RATE_LINK` | `300` request / phút |

## Sao lưu, khôi phục, nâng cấp và tắt tính năng {#backup-and-recovery}

Do dữ liệu tệp nằm ngoài cơ sở dữ liệu quan hệ, **chỉ sao lưu cơ sở dữ liệu là không đủ để khôi phục Kho lưu trữ**. Luôn sao lưu siêu dữ liệu trong cơ sở dữ liệu (`storage_collections`, `storage_files`, `storage_workflow_grants`, `storage_shares`, `storage_api_tokens`) cùng lúc với các tệp nội dung ở backend lưu trữ.

### Sao lưu và khôi phục với Filesystem (`fs`)

1. Tạm dừng ghi hoặc thực hiện trong cửa sổ bảo trì, sau đó sao lưu cơ sở dữ liệu (chép file SQLite hoặc chạy `pg_dump` với PostgreSQL).
2. Nén toàn bộ thư mục `STUDIO_STORAGE_FS_PATH` cùng bản sao lưu cơ sở dữ liệu (ví dụ `tar -czf storage-fs.tar.gz -C /data storage`).
3. Khi khôi phục sang máy chủ hoặc container mới, khôi phục cơ sở dữ liệu trước, giải nén thư mục Storage vào **đúng đường dẫn `STUDIO_STORAGE_FS_PATH` ban đầu**, rồi khởi động Superstep với cấu hình đó.

### Sao lưu và khôi phục với S3 (`s3`)

1. Bật versioning hoặc replication trên bucket `STUDIO_STORAGE_S3_BUCKET`, và sao lưu toàn bộ các đối tượng dưới tiền tố `<prefix>/storage-library/` đồng thời với bản sao lưu cơ sở dữ liệu (`pg_dump` hoặc bản chép SQLite).
2. Khi khôi phục, khôi phục cả cơ sở dữ liệu lẫn các đối tượng dưới `<prefix>/storage-library/` và giữ nguyên `STUDIO_STORAGE_S3_ENDPOINT`, `STUDIO_STORAGE_S3_BUCKET`, `STUDIO_STORAGE_S3_PREFIX`.

Nếu chỉ khôi phục cơ sở dữ liệu mà mất dữ liệu tệp, thao tác đọc sẽ báo lỗi `STORAGE_FILE_NOT_FOUND`. Nếu chép tệp sang đường dẫn, bucket, endpoint hoặc prefix khác mà chưa di trú bản ghi, thao tác đọc sẽ báo lỗi `STORAGE_BACKEND_UNAVAILABLE`.

### Nâng cấp và tắt tính năng

Migration cho Kho lưu trữ chỉ mang tính bổ sung và tự động chạy khi khởi động. Việc hạ cấp qua các migration này được bảo vệ an toàn, yêu cầu thu hồi quyền workflow và dọn bộ sưu tập trống trước khi hạ phiên bản để tránh sót tham chiếu mồ côi.

Để tắt tính năng mà không làm mất dữ liệu, đặt `STUDIO_ENABLE_STORAGE=0` rồi khởi động lại API và worker. Các bộ sưu tập, tệp, quyền workflow và dữ liệu trên đĩa hoặc S3 vẫn được giữ nguyên vẹn và hoạt động lại bình thường khi bạn đặt lại `STUDIO_ENABLE_STORAGE=1`.
