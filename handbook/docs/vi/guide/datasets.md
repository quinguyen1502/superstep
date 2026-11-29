# Tập dữ liệu

Tập dữ liệu là một bảng có kiểu, thuộc về bạn hoặc một nhóm. Workflow có thể tra
cứu và ghi dòng. Dự án xuất ra có thể dùng cùng các dòng đó qua API Superstep
hoặc qua cơ sở SQLite hay PostgreSQL riêng.

## Soạn thảo {#authoring}

Mở **Tập dữ liệu** từ điều hướng của studio.

**Dòng dữ liệu**, **Định nghĩa cột** và **Quyền truy cập** là các thẻ có liên kết trực tiếp.
Trình duyệt lưu thứ tự, độ rộng và trạng thái ẩn cột riêng cho từng tập dữ liệu.
Bạn có thể chọn 25, 50 hoặc 100 dòng mỗi trang. Phạm vi đang hiển thị phản ánh
kết quả tìm kiếm và bộ lọc hiện tại.

![Lưới Phiếu hỗ trợ](../images/datasets-grid.png)

[Xem lưới ở giao diện tối](../images/datasets-grid-dark.png)

Trên màn hình hẹp, danh mục xếp dưới tiêu đề và lưới cuộn ngang.

![Tập dữ liệu trên màn hình hẹp](../images/datasets-narrow.png)

- **Tạo** hỏi tên, mô tả không bắt buộc, và phạm vi cá nhân hoặc nhóm. Hãy thêm
  cột trước lần nhập đầu nếu bạn đã biết các trường.
- Mỗi cột có nhãn, khoá ổn định, và kiểu: văn bản, số, boolean, ngày, ngày giờ,
  email, hoặc chọn. Cột có thể bắt buộc hoặc duy nhất. Khoá không đổi khi bạn
  đổi nhãn, nên ánh xạ trong workflow vẫn đúng.
- Bắt buộc được chọn khi thêm cột. Duy nhất có thể bật sau trong **Sửa cột**,
  ví dụ sau khi nhập CSV chưa có khoá. Studio kiểm tra các dòng hiện có trước.
  Nếu có dòng trùng giá trị, Studio cho biết số dòng và dẫn tới các dòng đó để
  bạn sửa. Không thể tắt Duy nhất khi còn workflow dùng trường này để tìm dòng
  cho Upsert hoặc Xoá dòng.
- Lưới sửa dòng. Lần lưu gửi revision của dòng. Nếu người khác đã lưu trước,
  Studio bảo bạn tải lại thay vì ghi đè sửa đổi đó.
- Xoá tập dữ liệu, cột, hoặc quyền yêu cầu bạn gõ đúng tên mục đó. Khi xoá một
  dòng, Studio gọi tên dòng theo trường duy nhất đầu tiên, hoặc theo ID dòng
  nếu dòng không có giá trị duy nhất.
- Xoá cột sẽ xoá giá trị của cột đó trong mọi dòng. Khoá của cột vẫn được giữ
  nên không dùng lại được, và cột đã xoá không tính vào giới hạn 100 cột.
- Cột bắt buộc thêm vào tập dữ liệu đã có dòng cần giá trị mặc định. Mọi dòng
  hiện có nhận giá trị mặc định, miễn là không dòng nào vượt giới hạn 64 KiB.
- **Tìm trong bảng** và bộ lọc **Chứa** không phân biệt chữ hoa chữ thường, nên
  "webhook" cũng tìm thấy "Webhook", và "đơn" tìm thấy "ĐƠN". Sắp xếp văn bản
  cũng không phân biệt chữ hoa chữ thường. **Bằng** và khoá duy nhất khớp đúng
  giá trị. **Không bằng** khớp cả ô để trống. Mỗi điều kiện lọc có giải thích
  cho toán tử của nó.

Thẻ **Dòng dữ liệu** tự cập nhật các dòng, nhóm và thống kê đang xem khi có
thay đổi từ studio, tệp CSV được nhập, workflow hoặc ứng dụng kết nối. Bộ lọc,
thứ tự sắp xếp và vị trí cuộn được giữ khi có thể. Studio giữ bản nháp của ô
hoặc dòng và cập nhật sau khi bạn lưu hoặc huỷ. Nếu người khác đã lưu cùng dòng,
chọn **Tải giá trị hiện tại** để xem giá trị mới và xem lại bản nháp trước khi lưu.
Studio kiểm tra thay đổi khi bạn quay lại thẻ hoặc kết nối lại. Nếu mất quyền
truy cập, studio sẽ đóng lưới.

Bạn cần `resources.manage` để tạo tập dữ liệu hoặc đổi dòng. Ai nhìn thấy tập
dữ liệu thì đọc được dòng. Khi thiếu quyền đó, các nút tạo, sửa, nhập, và xoá vẫn
hiện nhưng bị tắt, kèm ghi chú giải thích lý do. Liên kết tới tập dữ liệu đã bị
xoá, hoặc bạn không mở được, hiện "Không tìm thấy tập dữ liệu" kèm đường quay lại
danh mục.

Tập dữ liệu cá nhân do chủ sở hữu quản lý. Tập dữ liệu nhóm do thành viên đã tạo
nó và quản trị viên quản lý. Các thành viên khác trong nhóm có
`resources.manage` thêm, sửa, nhập và xoá dòng. Chỉ người quản lý mới sửa tập dữ
liệu, đổi cột, quản lý quyền truy cập và token, hoặc xoá tập dữ liệu. Studio hiện
các thao tác này ở trạng thái tắt, kèm giải thích, cho các thành viên khác. Quản
trị viên có thể chuyển tập dữ liệu nhóm cho thành viên khác bằng **Chuyển quyền
sở hữu** trong menu tập dữ liệu.

## Công thức và Liên kết {#formula-relation}

Bạn có thể tạo cột Công thức và Liên kết khi quản trị viên bật
[cấu hình xem trước](../reference/configuration.md#dataset-preview).

**Công thức** tính giá trị chỉ đọc từ các trường trong cùng một dòng. Ví dụ,
với tập dữ liệu Phiếu hỗ trợ có hai cột số `hours` và `rate`, mở
**Định nghĩa cột → Thêm cột → Công thức**. Chọn kiểu kết quả Số và nhập
`[hours] * [rate]`. Dùng **Xem trước** trước khi lưu. Studio tính chi phí cho
các dòng hiện có rồi tính lại khi bạn sửa đầu vào. Bạn có thể lọc, sắp xếp
hoặc tính tổng kết quả trong thẻ Dòng dữ liệu. Nếu thiếu đầu vào, kết quả có
thể trống. Khi một dòng tính bị lỗi, ô hiển thị lỗi và giá trị tính để trống.

**Liên kết** nối một dòng với một dòng trong tập dữ liệu khác cùng phạm vi
cá nhân hoặc nhóm. Trong Phiếu hỗ trợ, thêm cột Liên kết, chọn Công ty làm
tập dữ liệu đích và Tên làm cột hiển thị. Trong thẻ Dòng dữ liệu, chọn ô rồi
nhấn Enter hoặc nhấp đúp để tìm và chọn công ty. Lưới hiển thị tên hiện tại
cho người có quyền đọc tập dữ liệu Công ty. Đổi tên công ty vẫn giữ liên kết.
Hãy gỡ liên kết trước khi xoá dòng công ty đang được tham chiếu.

Người có vai trò Người xem và có quyền đọc cả hai tập dữ liệu có thể xem
kết quả tính và tên đã liên kết. CSV xuất kết quả Công thức và ID dòng đích
của cột Liên kết. Trình chọn dòng và tên hiển thị cần quyền đọc tập dữ liệu
đích. Liên kết chia sẻ công khai bỏ qua cột Liên kết.

## Quyền truy cập {#access}

Thẻ **Quyền truy cập** cấp cho một workflow đã lưu quyền đọc hoặc ghi. Workflow
không có quyền đó không chạy được node Tập dữ liệu hoặc công cụ Tập dữ liệu trên
bảng này. Xoá dòng là một quyền riêng: chọn **Cho phép xoá dòng** trên quyền đã
cấp. Chỉ quyền đọc và ghi thì không được Xoá dòng.

Phát hành token Tập dữ liệu cho dự án xuất ra gọi API Superstep. Token chỉ
hiện một lần. Xoay token vẫn giữ người đã phát hành, nên khoá mới có cùng quyền.
Thu hồi token thì các lần gọi sau dừng. Token cũng cần **Cho phép
xoá dòng** thì dự án mới xoá được dòng. Người không nhìn thấy tập dữ liệu nhận
kết quả không tìm thấy, kể cả khi tải CSV.

Nơi bắt đầu lần chạy quyết định quyền đã cấp cho phép gì:

| Lần chạy bắt đầu từ | Tìm, Lấy, Thêm, Thêm hoặc cập nhật | Xoá dòng |
| --- | --- | --- |
| Chạy trong Studio, lịch chạy, hoặc kiểm thử workflow | Khi có quyền | Khi có quyền và **Cho phép xoá dòng** |
| Chat trong Studio, chat công khai, hoặc trigger API | Khi có quyền | Không bao giờ |
| Chế độ demo | Không bao giờ | Không bao giờ |

Công cụ workflow theo lần chạy đã gọi nó. Workflow chưa lưu không dùng được tập
dữ liệu. Gỡ quyền cũng chặn lần chạy đang chờ tiếp tục.

Quyền ghi mà không có quyền đọc được chèn và upsert dòng nhưng không bao giờ
nhận giá trị ô. Kết quả chỉ có mã dòng, revision và cho biết dòng có được thêm
mới hay không, dù là run thật, run kiểm thử hay gỡ lỗi, hoặc lần ghi được
thử lại. Node Tập dữ liệu có quyền chỉ ghi không chọn được trường trả về; node
đã lưu mà vẫn yêu cầu trường sẽ lỗi `DATASET_GRANT_DENIED` trước khi ghi. Công
cụ của Agent không có **Tìm dòng** chỉ đưa cho mô hình các mã định danh đó, kể
cả khi có quyền đọc và ghi. Upsert vẫn cho biết đã có dòng mang khoá đó hay
chưa. Nếu điều này cần được giữ kín, hãy dùng **Thêm dòng**. Upsert không đổi giá
trị nào thì giữ nguyên revision và thời điểm cập nhật của dòng.

### Chia sẻ khung xem chỉ đọc {#share-links}

Người quản lý tập dữ liệu có thể mở **Quyền truy cập → Liên kết chia sẻ →
Tạo liên kết chia sẻ**, đặt tên cho khung xem và chọn các cột công khai.
Thêm **Bộ lọc cố định** để giới hạn các dòng được hiển thị. Bộ lọc có thể
dùng cột riêng tư và vẫn giữ cột đó ngoài khung xem công khai. Chọn
**Xem trước** để kiểm tra các cột và dòng trước khi tạo liên kết.

Sao chép địa chỉ công khai khi liên kết xuất hiện. Bất kỳ ai có địa chỉ đó
đều có thể mở khung xem mà không cần tài khoản Superstep. Khách có thể
chuyển trang và tìm trong các cột văn bản công khai. Các thay đổi của dòng
khớp bộ lọc sẽ hiển thị vào lần truy cập tiếp theo. Khung xem chỉ có quyền đọc.

**Đổi liên kết** thay thế địa chỉ ngay lập tức và hiển thị địa chỉ mới một lần.
**Thu hồi liên kết chia sẻ** sẽ xoá quyền truy cập. Lần truy cập tiếp theo qua
địa chỉ cũ hoặc đã thu hồi sẽ báo liên kết không khả dụng. Một thay đổi
không tương thích ở cột được dùng cũng có thể vô hiệu hoá liên kết. Khi đó,
kiểm tra cột và bộ lọc hiện tại, tạo liên kết mới và thu hồi liên kết cũ.

## CSV {#csv}

**Nhập CSV** xem trước tệp trước khi ghi.

![Xem trước và ánh xạ cột khi nhập CSV](../images/datasets-csv.png)

- Tệp là UTF-8, tối đa 1 MiB và 1.000 bản ghi. Bắt buộc có dòng tiêu đề.
- Bản xem trước gợi ý khoá trường và kiểu cho mỗi cột. Bạn có thể đổi ánh xạ,
  bỏ qua một cột, và sửa lược đồ trước khi nhập.
- Giá trị có số 0 hoặc dấu `+` ở đầu, như `00123` hay `+84901234567`, và số dài
  hơn 15 chữ số được gợi ý là văn bản để không mất dữ liệu. Đổi kiểu cột sang
  Số nếu muốn đọc chúng là số.
- Việc nhập là nguyên tử. Nếu có dòng không hợp lệ, hoặc trùng giá trị duy nhất,
  thì không ghi gì. Bản xem trước liệt kê tối đa 100 lỗi theo thứ tự dòng, kèm
  số lỗi của mỗi loại. Mỗi lỗi nêu nhãn cột và giá trị bị từ chối, rút gọn khi
  quá dài.
- **Xuất CSV** cần quyền đọc. Tệp gồm mọi dòng. Giá trị mà bảng tính coi là công
  thức được thêm dấu nháy đơn ở đầu. Khi nhập, dấu nháy đó được bỏ đi, nên xuất
  rồi nhập lại cho đúng các giá trị cũ. Bản tải về tối đa 16 MiB.
- Khi nhập CSV, cột Công thức được bỏ qua. Để nhập liên kết, hãy ánh xạ rõ
  cột chứa ID dòng đích vào cột Liên kết đã có. Bạn cần quyền truy cập vào
  tập dữ liệu đích. Nếu có ID không hợp lệ, toàn bộ lần nhập bị huỷ.

## Workflow và xuất dự án {#workflows-and-export}

Node Tập dữ liệu có thể tìm dòng, lấy một dòng, chèn dòng, upsert dòng, hoặc
xoá dòng. **Xoá dòng** chọn dòng theo id dòng lấy từ state, hoặc theo một trường
duy nhất và giá trị của nó, rồi trả về id dòng đã xoá. Nếu dòng đã không còn thì
bước đó lỗi.

Công cụ của Agent mặc định chỉ đọc. Trong **Thao tác Agent được dùng**, bạn có
thể cho phép thêm **Thêm dòng** và **Thêm hoặc cập nhật dòng**, rồi chọn các
trường Agent được ghi. Thêm hoặc cập nhật cần một trường khoá duy nhất. Công cụ
của Agent không xoá được dòng. Agent ghi bằng quyền ghi của workflow. Gọi lại
cùng một lệnh của mô hình thì không ghi hai lần. Vết chạy chỉ hiện thao tác và
số dòng, không hiện giá trị.

Node Tập dữ liệu có thể đọc và lọc theo ID dòng liên kết. Khi chèn hoặc cập nhật
bằng Upsert, hãy ánh xạ ID dòng đích và cấp quyền đọc tập dữ liệu đích cho
workflow bên cạnh quyền ghi tập dữ liệu nguồn. Công cụ của Agent có thể đọc
và lọc ID liên kết theo quyền trên nguồn. Thao tác đọc trả về giá trị Công thức.
Studio tính lại giá trị này khi đầu vào thay đổi.

Nhiều node và công cụ dùng cùng một tập dữ liệu thì chung một binding khi xuất.

Dự án Python và TypeScript liệt kê tập dữ liệu đích thành binding riêng trong
`datasets.json`. Hai binding liên kết qua API phải dùng chung địa chỉ Superstep.
Để ghi liên kết, cần token ghi cho nguồn và token đọc cho đích. Kết quả đọc
qua API hay workflow trả về ID dòng đích. Muốn xem tên, hãy đọc dòng đích bằng
quyền truy cập riêng. Xem [đặc tả API công khai](../reference/public-api.md)
để biết cấu trúc yêu cầu Connected và mã lỗi.

Ở tab **Mã**, **Dự án .zip** liệt kê từng binding. Chọn API Superstep, SQLite,
hoặc PostgreSQL. Đồ thị sinh ra đọc lựa chọn đó từ biến môi trường, nên lúc
triển khai có thể đổi backend mà không cần xuất lại. Đặt:

- `DATASET_N_BACKEND` là `superstep`, `sqlite`, hoặc `postgresql`
- `DATASET_N_ID` là id đích, hoặc một tên ổn định trong cơ sở dữ liệu của bạn
- `DATASET_N_API_URL` và `DATASET_N_API_TOKEN` cho API Superstep
- `DATASET_N_SQLITE_PATH` hoặc `DATASET_N_POSTGRES_DSN` cho cơ sở độc lập

Chạy `python agent.py --setup-datasets` hoặc lệnh TypeScript tương ứng trước
lần chạy đầu. Setup lặp lại vẫn an toàn. Lệnh tạo các bảng của dự án và giữ
những dòng đã có. Xoá dòng và thao tác ghi của Agent cũng chạy trên cơ sở dữ
liệu độc lập. Khi thử lại đúng yêu cầu trong thời hạn lưu biên nhận, hệ thống
trả mã dòng và kết quả chèn ban đầu, kèm giá trị hiện tại nếu dòng còn tồn tại.
Sau khi nâng cấp bản xuất độc lập, hãy chạy lại lệnh thiết lập để chuyển đổi
biên nhận cũ. Ảnh chụp tắt trừ khi bạn chọn **Kèm các dòng hiện tại** cho
binding độc lập. Khi đó gói chứa tối đa 1.000 dòng trong
`dataset-snapshots.json`. Setup chỉ nhập dòng ảnh chụp khi id đó chưa được lưu,
và từ chối ảnh chụp có lược đồ không khớp binding.

Với SQLite hoặc PostgreSQL độc lập, hai binding liên kết dùng ID tập dữ liệu
khác nhau trong cùng một cơ sở dữ liệu. Chọn **Kèm các dòng hiện tại** riêng cho từng binding. Để khôi phục một dòng nguồn có liên kết, hãy giữ ID dòng đích trong
cơ sở dữ liệu hoặc chọn kèm ảnh chụp của binding đích. Nếu thiếu dòng đích,
lần thiết lập sẽ hoàn tác giao dịch của cơ sở dữ liệu đó.

Trước khi chạy một quy trình có thể ghi dữ liệu, Studio yêu cầu xác nhận một
lần trong phiên trình duyệt. Kiểm thử quy trình chỉ mô phỏng thao tác ghi.
Nhật ký nút tập dữ liệu hiển thị thao tác, kết quả, số dòng và thời gian.
Bạn có thể mở phần dữ liệu thô khi cần. Người quản lý có thể dùng **Cấp quyền**
trong thông báo thiếu quyền để mở thẻ **Quyền truy cập** với quy trình đã chọn.

Mã truy cập hợp lệ nhưng thiếu quyền thao tác trả về `403 DATASET_TOKEN_SCOPE`.
Mã không hợp lệ, đã bị thu hồi hoặc thuộc tập dữ liệu khác trả về
`401 AUTH_TOKEN_INVALID`.

## Sao lưu, nâng cấp, và giới hạn {#backup-upgrade-and-limits}

Sao lưu tệp SQLite độc lập bằng cách chép tệp khi không có tiến trình ghi, hoặc
sao lưu PostgreSQL bằng `pg_dump`. Cơ sở Superstep giữ dòng của Studio trong
các bảng `dataset_rows`. Hãy giữ các bảng đó khi bạn lùi một phiên bản ứng
dụng. Thay đổi lược đồ chỉ thêm. Đừng xoá bảng để hoàn tác một lần nâng cấp.

Trước khi bật xem trước cho môi trường dùng chung, hãy kiểm tra hai runtime
có thể ghi liên kết và khôi phục ảnh chụp trong cơ sở dữ liệu thử nghiệm.
Tạo và kiểm tra khả năng khôi phục bản sao lưu gồm tập dữ liệu nguồn, đích,
quyền truy cập, các liên kết và thông tin Công thức.

Để quay lại chế độ trước khi bật xem trước trên phiên bản hiện tại, hãy tắt
các tuỳ chọn soạn thảo. Công thức hiện có vẫn được tính lại. Bạn vẫn đọc được
ID liên kết và có thể gỡ liên kết trong Studio. Việc tạo cột và gán liên kết mới
bị tắt.

Trước khi hạ xuống phiên bản chưa hiểu các cột này, hãy tạm dừng ghi vào các
tập dữ liệu liên quan rồi khôi phục bản sao lưu trước khi bật. Nếu cần giữ dữ
liệu mới, hãy xuất ra và xoá các cột không tương thích qua Studio trước khi
hạ phiên bản. Chỉ dùng bản ứng dụng cũ để ghi khi đã xử lý các cột này.

Giới hạn được hỗ trợ:

| Giới hạn | Giá trị |
| --- | --- |
| Số cột | 100 cột đang dùng, 200 khi tính cả cột đã xoá |
| Số dòng trong một tập dữ liệu | 25.000 |
| Một dòng | 64 KiB |
| Nhập CSV | 1 MiB và 1.000 bản ghi |
| Xuất CSV | 16 MiB |
| Ảnh chụp trong một dự án | 1.000 dòng |

Biên nhận ghi Dataset mặc định giữ mã hàng và kết quả trong 30 ngày. Khi thử lại cùng một yêu cầu, hệ thống trả về cùng mã hàng và kết quả chèn, kèm giá trị hiện tại nếu người gọi có quyền đọc. Nếu hàng đã bị xóa, hệ thống chỉ trả mã định danh cho đến khi biên nhận hết hạn. Sau khi hết hạn, thao tác ghi có thể chạy lại.

## Phân loại phiếu hỗ trợ {#support-ticket-triage}

1. Dùng cột **Số tự động** làm mã phiếu và cột **URL** cho liên kết tham chiếu.
   Đặt cột mức ưu tiên thành kiểu **Số**, rồi yêu cầu số nguyên từ 1 đến 5
   trong **Sửa cột**. Studio kiểm tra giá trị khi sửa ô hoặc dán. Mã phiếu
   được cấp khi thêm dòng.
2. Chọn ô mức ưu tiên đầu tiên rồi dán một cột giá trị từ bảng tính. Mở rộng
   vùng chọn bằng **Shift + ↓**. Trong menu bảng nhớ tạm, chọn thao tác điền
   xuống để chép giá trị ở ô đầu vào các ô còn lại. Dùng **Hoàn tác** để
   đảo ngược thao tác gần nhất trên vùng ô.
3. Mở bộ lọc và thêm điều kiện trạng thái bằng **Đang mở**. Thêm một nhóm
   điều kiện mức ưu tiên theo phép **HOẶC** rồi áp dụng. Bật hàng thống kê
   và chọn phép **Tổng** ở cột mức ưu tiên. Tổng tính trên mọi dòng khớp,
   kể cả các trang khác. Nhóm theo đội rồi mở một đội để xem các phiếu khớp.
4. Cấp quyền đọc cho workflow của Agent trong thẻ **Quyền truy cập**. Trong
   công cụ Tập dữ liệu, bật thao tác tổng hợp, chọn các trường đội, trạng thái
   và mức ưu tiên, rồi cho phép các bộ lọc cần dùng. Hỏi Agent tổng mức ưu
   tiên của các phiếu đang mở theo từng đội. Agent có thể trả lời từ kết quả
   tổng hợp theo nhóm.

![Phiếu hỗ trợ đã lọc, nhóm theo đội và có hàng thống kê mức ưu tiên](../images/datasets-triage.png)

[Xem lưới ở giao diện tối](../images/datasets-triage-dark.png)
