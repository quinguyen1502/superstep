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

## Đọc tệp trong workflow {#workflows}

Workflow không tự động đọc được mọi bộ sưu tập Storage. Người quản lý bộ sưu tập cần cấp quyền đọc trên tab **Quyền workflow** của bộ sưu tập trước:

- **Bộ sưu tập cá nhân**: Chỉ cấp quyền được cho workflow thuộc cùng chủ sở hữu.
- **Bộ sưu tập nhóm**: Chỉ cấp quyền được cho workflow thuộc sở hữu của một thành viên hiện tại trong nhóm và đã được chia sẻ cho nhóm đó.

Trong tab **Cài đặt** của node **LLM**, bật **Đọc tệp Storage**, chọn bộ sưu tập và chọn một trong hai nguồn tệp:

- **Tệp đã chọn**: Chọn cố định một tệp sẵn sàng trong bộ sưu tập.
- **ID tệp từ trường state**: Gắn một trường state kiểu string (ví dụ `doc_id`) truyền ID tệp lúc chạy workflow.

![Node LLM được cấu hình đọc tệp Storage cùng trace sau khi chạy](../images/storage-workflow.png)

Khi chạy, máy chủ kiểm tra lại quyền truy cập bộ sưu tập của người chạy, quyền đọc đã cấp cho workflow và phạm vi sở hữu/nhóm trước khi đọc tối đa `STUDIO_STORAGE_READ_MAX_KB` KiB (mặc định `64`) nội dung UTF-8 `.txt` hoặc `.csv` đưa thẳng vào lần gọi model. Nội dung tệp chỉ tồn tại tạm thời ở ranh giới gọi model và không bao giờ lưu vào state, trace hay checkpoint. Nếu bộ sưu tập hoặc tệp bị xoá hay bị thu hồi quyền, phần Cài đặt sẽ ẩn thông tin không còn quyền xem và hướng dẫn bạn chọn tệp khác hoặc khôi phục quyền.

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
| Xuất workflow sang Python và TypeScript | Không | Từ chối xuất nếu workflow có cấu hình đọc tệp Storage (`STORAGE_EXPORT_UNAVAILABLE`). |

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
| Ngân sách đọc của node LLM | `STUDIO_STORAGE_READ_MAX_KB` | `64` KiB (UTF-8 `.txt`, `.csv`) |

## Sao lưu, khôi phục, nâng cấp và tắt tính năng {#backup-and-recovery}

Do dữ liệu tệp nằm ngoài cơ sở dữ liệu quan hệ, **chỉ sao lưu cơ sở dữ liệu là không đủ để khôi phục Kho lưu trữ**. Luôn sao lưu siêu dữ liệu trong cơ sở dữ liệu (`storage_collections`, `storage_files`, `storage_workflow_grants`) cùng lúc với các tệp nội dung ở backend lưu trữ.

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
