# SPEC 01 — Nâng cấp giao diện chuyên nghiệp & dữ liệu mẫu thực tế (SPMS demo)

Phạm vi: **Bước 1 (UI shell)** + **Bước 2 (seed data)**. Không thêm module mới, không đổi model/migration.
Stack giữ nguyên: Django 5 + Bootstrap 5.3 (CDN) + Bootstrap Icons + Chart.js. Không thêm package Python.

## 0. Ràng buộc chung (bắt buộc)

- **Không đổi** `gate/models.py`, không tạo migration mới.
- **Giữ nguyên** tên URL (`login`, `register`, `logout`, `bookings`, `egate`, `dashboard`), tên field form (`username`, `password`, `full_name`, `plate_number`, `container_no`, `action_type`, `scheduled_time`, `gate_image`, `manual_plate`, `manual_container`) và luồng nghiệp vụ trong `views.py` (đặt lịch, quét e-Gate, cấp ô bãi, ghi log).
- Mọi chữ hiển thị bằng **tiếng Việt có dấu**. Không còn hiện mã kỹ thuật thô (`OPERATOR`, `CUSTOMER`, `UNKNOWN` trong nhãn…) ở chỗ người xem đọc.
- Không dùng ảnh ngoài (bỏ `placehold.co`). Logo / minh hoạ dùng **SVG inline** hoặc CSS.
- Tên thương hiệu: **SPMS** — tagline "Smart Port Management System". Không dùng tên/logo của cảng hoặc công ty có thật.
- Không chạy lệnh shell, không chạy git. Chỉ sửa/tạo file.

## 1. Design system

Tạo `gate/static/gate/css/spms.css` (load sau Bootstrap trong base). Settings đã có `django.contrib.staticfiles` + `STATIC_URL`; dùng `{% load static %}`.

| Token | Giá trị | Dùng cho |
|---|---|---|
| `--spms-navy` | `#0B1F3A` | Sidebar, panel thương hiệu |
| `--spms-navy-2` | `#132C52` | Hover / active item sidebar |
| `--spms-primary` | `#1565D8` | Nút chính, link, active |
| `--spms-teal` | `#0EA5A4` | Điểm nhấn phụ |
| `--spms-success` | `#16A34A` | Mở barrier / hoàn thành |
| `--spms-warning` | `#F59E0B` | Chờ qua cổng |
| `--spms-danger` | `#DC2626` | Từ chối |
| `--spms-bg` | `#F3F5F9` | Nền trang |
| `--spms-surface` | `#FFFFFF` | Card |
| `--spms-border` | `#E3E8EF` | Viền card/bảng |
| `--spms-text` | `#0F172A` | Chữ chính |
| `--spms-muted` | `#64748B` | Chữ phụ |

- Font: **Be Vietnam Pro** (Google Fonts, weights 400/500/600/700), fallback `system-ui`. Số liệu KPI và biển số/container dùng `font-variant-numeric: tabular-nums`.
- Override biến Bootstrap: `--bs-primary`, `--bs-body-font-family`, `--bs-body-bg`, `--bs-border-color`, `--bs-border-radius` = `10px`.
- Card: nền trắng, viền 1px `--spms-border`, bóng rất nhẹ (`0 1px 2px rgba(15,23,42,.06)`), **không** dùng header màu đặc (`bg-primary`, `bg-dark`). Header card: chữ 600, nền trắng, viền dưới.
- Badge trạng thái dạng "soft pill": nền màu nhạt + chữ màu đậm (vd. success: nền `#DCFCE7`, chữ `#166534`). Tạo class `.badge-soft-success|warning|danger|info|neutral`.
- Biển số xe hiển thị dạng "biển số" `.plate`: nền vàng nhạt `#FEF9C3` hoặc trắng, viền đậm 1px, font mono, chữ 600.
- Mã container `.cont-no`: font mono, 4 chữ đầu đậm (có thể chỉ cần font mono + letter-spacing).

## 2. Khung ứng dụng (app shell) — `gate/templates/gate/base.html`

Bố cục cho trang **đã đăng nhập**:

```
┌──────────┬──────────────────────────────────────────────┐
│ SIDEBAR  │ TOPBAR: [☰ mobile] Tiêu đề trang / mô tả      │
│ 248px    │         ......  🕒 đồng hồ  | avatar Tên  ▾   │
│ logo     ├──────────────────────────────────────────────┤
│ nav      │ messages (toast)                              │
│ ...      │ {% block content %}                           │
│ footer   │                                               │
└──────────┴──────────────────────────────────────────────┘
```

- **Sidebar** (nền `--spms-navy`, cố định trái, cao 100vh):
  - Logo: SVG inline (biểu tượng cẩu container hoặc container + sóng, 32px, màu trắng/teal) + chữ "SPMS" đậm + dòng nhỏ "Smart Port".
  - Nhóm menu có tiêu đề nhỏ in hoa mờ:
    - **VẬN HÀNH**: Đặt lịch xe (`bi-calendar2-check`) · Cổng tự động e-Gate (`bi-upc-scan`, chỉ hiện với OPERATOR)
    - **GIÁM SÁT**: Dashboard KPI (`bi-speedometer2`)
  - Item active: nền `--spms-navy-2`, thanh 3px màu teal bên trái. Xác định active bằng `request.resolver_match.url_name`.
  - Chân sidebar: trạng thái hệ thống "● Hệ thống hoạt động bình thường" (chấm xanh) + "v1.0 · Demo build".
- **Topbar** (trắng, viền dưới, sticky):
  - Trái: `{% block page_title %}` (h1 nhỏ ~20px, 600) + `{% block page_subtitle %}` (muted, 13px).
  - Phải: đồng hồ thời gian thực `HH:MM:SS · dd/mm/yyyy` (JS nhỏ), avatar tròn chữ cái đầu của `user.full_name`, tên + **nhãn vai trò tiếng Việt** (`user.get_role_display` hoặc rút gọn: "Khách hàng" / "Nhân viên cổng"), dropdown có "Đăng xuất".
- **Responsive**: dưới breakpoint `lg` sidebar ẩn, thành **offcanvas** Bootstrap, mở bằng nút ☰ trên topbar. (Hiện tại menu biến mất hẳn ở màn hẹp — đây là bug phải hết.)
- **Messages**: hiển thị dạng toast góc trên phải, tự ẩn sau 5s. Thêm vào `settings.py`:
  ```python
  from django.contrib.messages import constants as message_constants
  MESSAGE_TAGS = {message_constants.ERROR: 'danger'}
  ```
  (hiện `messages.error` sinh class `alert-error` không tồn tại trong Bootstrap).
- Mọi trang con khai báo `page_title` / `page_subtitle`.
- Tạo `gate/templates/gate/base_auth.html` cho trang **chưa đăng nhập** (login, register) — không sidebar/topbar.
- Pin version Chart.js: `https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js`, đặt trong `{% block extra_js %}` của base.

## 3. Trang Đăng nhập / Đăng ký (`login.html`, `register.html` → extends `base_auth.html`)

- Layout chia đôi màn hình (≥ lg): **trái 55%** panel thương hiệu nền gradient navy → `#0E3A6E`, có họa tiết lưới/đường sóng bằng SVG/CSS, logo lớn, tiêu đề "Hệ thống Quản lý Cảng biển Thông minh", 3 điểm nổi bật có icon:
  - "Đặt lịch xe trực tuyến — giảm ùn tắc cổng"
  - "e-Gate nhận diện AI — thông quan dưới 3 phút"
  - "Giám sát KPI vận hành theo thời gian thực"
  - Dòng nhỏ dưới cùng: "© 2026 SPMS · Đồ án môn Quản lý dự án".
- **Phải 45%**: form trên nền trắng, tiêu đề "Đăng nhập", mô tả muted, input có icon (`bi-person`, `bi-lock`), nút chính full width.
- Login: giữ khối "Tài khoản demo" nhưng trình bày thành 2 thẻ nhỏ bấm được (icon + "Khách hàng / Chủ hàng — khachhang1" và "Nhân viên cổng — congvien1"); bấm là điền và **tự submit**.
- Dưới màn hình lg: ẩn panel trái, form ở giữa.
- **Register**: bỏ lựa chọn vai trò khỏi form. Trong `register_view` ép `role='CUSTOMER'` (nhân viên cổng do quản trị cấp). Giữ các field còn lại. Kiểm tra field rỗng không làm crash (`.get(..., '')`).

## 4. Trang Đặt lịch xe (`bookings.html`)

- `page_title`: "Lịch hẹn xe ra/vào cảng"; subtitle: khách hàng → "Quản lý phiếu hẹn của {{ user.full_name }}", nhân viên → "Toàn bộ phiếu hẹn trong hệ thống".
- Hàng 4 thẻ thống kê nhỏ phía trên (theo phạm vi user đang xem): Tổng phiếu · Chờ qua cổng · Hoàn thành · Từ chối. Tính trong view (thêm vào context, không đổi logic cũ).
- Cột trái (col-lg-4): form tạo phiếu, card header "Tạo phiếu hẹn mới". Input có hint nhỏ; mã container có `pattern="[A-Za-z]{4}[0-9]{7}"` + `title` hướng dẫn. Loại tác nghiệp dạng 2 nút radio-card (Hạ container / Lấy container) thay cho select (vẫn `name="action_type"`).
- Cột phải (col-lg-8): bảng phiếu hẹn.
  - Toolbar: tab lọc trạng thái (Tất cả / Chờ qua cổng / Hoàn thành / Từ chối) + ô tìm kiếm (biển số, container, mã phiếu). Lọc **phía server** qua GET `?status=&q=`.
  - **Phân trang** server-side bằng `django.core.paginator.Paginator`, 12 dòng/trang, giữ tham số lọc khi chuyển trang.
  - Cột: Mã phiếu · Biển số (`.plate`) · Container (`.cont-no`) · Tác nghiệp (icon ↓ hạ / ↑ lấy + chữ) · **Giờ hẹn** (`scheduled_time|date:"H:i d/m/Y"`) · Vị trí bãi · Trạng thái (badge soft). Nhân viên cổng thấy thêm cột **Khách hàng** (`b.user.full_name`).
  - Trạng thái trống: icon + "Không có phiếu hẹn phù hợp".

## 5. Trang e-Gate (`egate.html`)

- `page_title`: "Cổng tự động e-Gate"; subtitle: "Làn 01 · Cổng B — Nhận diện biển số & container bằng AI".
- Cột trái: **khung camera** kiểu CCTV: nền đen tỉ lệ 16:9, góc trên trái "● LIVE" đỏ nhấp nháy + "CAM-01 · LÀN 01", góc trên phải đồng hồ chạy, khung nhắm (4 góc vuông) ở giữa, đường quét ngang chạy lên xuống (CSS animation). Khi chọn ảnh thì ảnh thay vào khung (giữ `previewImg`, `id="imgPreview"` có thể đổi sang thẻ img bên trong khung).
- Dưới camera: input file (giữ `name="gate_image"`), gợi ý quy ước tên file.
- Khối "Xe đang chờ (đã đặt lịch)": danh sách dạng chip/list (biển số + container + giờ hẹn), bấm để điền; tối đa 8 dòng (`pending_bookings|slice:":8"`), có dòng "và N xe khác" nếu nhiều hơn. Giữ nút "Thử xe chưa đặt lịch".
- Nhập tay: 2 input (giữ id `manualPlate`, `manualCont`).
- Nút submit lớn "Quét AI OCR & đối soát". Khi submit: nút disabled + spinner + chữ "Đang nhận diện…".
- Cột phải "Kết quả xử lý & điều khiển barrier":
  - Chờ: icon barrier/đèn + "Đang chờ xe vào làn…".
  - APPROVED: banner xanh lớn "MỞ BARRIER — CHO PHÉP XE VÀO", thời gian xử lý nổi bật kèm "Đạt KPI < 180 giây", bảng chi tiết (mã phiếu, biển số, container, tác nghiệp, **vị trí bãi chỉ định** nổi bật), nguồn nhận diện.
  - REJECTED: banner đỏ "TỪ CHỐI — GIỮ ĐÓNG BARRIER", lý do, giá trị quét được (nếu `UNKNOWN` hiển thị "Không nhận diện được"), hướng dẫn "Chuyển xe sang làn kiểm tra thủ công".
  - Bên dưới: danh sách 5 lượt quét gần nhất của ca (cần thêm `recent_logs = GateLog.objects.all()[:5]` vào context e-Gate).

## 6. Trang Dashboard (`dashboard.html`) — chỉ restyle

- `page_title`: "Dashboard KPI điều hành"; subtitle: "Cổng & bãi container — 14 ngày gần nhất".
- 4 thẻ KPI trắng (không nền màu đặc): icon tròn màu nhạt bên trái, nhãn muted, số lớn. Thẻ thời gian xử lý có thanh tiến độ so với mục tiêu 180s và chữ "Đạt mục tiêu" xanh nếu < 180. Thẻ lấp đầy bãi hiển thị `%` + "x / y ô" + progress bar (tính `occupancy_rate` trong view).
- Doughnut Chart.js màu `--spms-success`/`--spms-danger`, cutout 70%, số tỷ lệ thông qua ở giữa, legend dưới.
- Bảng nhật ký: dùng `.plate`, `.cont-no`, badge soft, thời gian `H:i d/m`, lý do từ chối. Hiện 10 dòng.

## 7. Cấu hình (`spms_demo/settings.py`)

- `LANGUAGE_CODE = 'vi'`, `TIME_ZONE = 'Asia/Ho_Chi_Minh'` (giữ `USE_TZ = True`).
- `MESSAGE_TAGS` như mục 2.
- Tạo `.gitignore` ở gốc: `__pycache__/`, `*.pyc`, `.venv/`, `*.sqlite3-journal`, `.env`.

## 8. Dữ liệu mẫu — viết lại `gate/management/commands/seed_data.py`

Mục tiêu: mở Dashboard thấy số liệu "như đang vận hành thật" (≈ 92% thông qua, ~20s xử lý, bãi lấp ~70%).

- Tham số `--reset`: xoá `GateLog`, `VehicleBooking`, `YardSlot` (không xoá user) rồi tạo lại. Không có `--reset` mà đã có dữ liệu → báo và dừng.
- `random.seed(2026)` để kết quả lặp lại được. Mọi datetime **timezone-aware** (`timezone.localtime()` / `Asia/Ho_Chi_Minh`).
- **Người dùng** (mật khẩu đều `123456`, dùng `update_or_create` để chạy lại được):
  - Giữ `khachhang1` — "Công ty Logistics Hoàng Hà" (CUSTOMER), `congvien1` — "Nguyễn Văn An (Trực cổng 01)" (OPERATOR).
  - Thêm 4 khách hàng hư cấu: "Vận tải Minh Phát", "Logistics Đông Hải", "Tân Cảng Express", "Vận tải Biển Xanh" (username `khachhang2..5`).
  - Thêm 2 nhân viên: "Trần Thị Bình (Trực cổng 02)", "Lê Quốc Cường (Trực cổng 03)" (`congvien2..3`).
- **Ô bãi**: block A–D × bay 01–06 × row 01–04 × tier 1–3 = 288 ô, mã `"{block}-{bay:02}-{row:02}-{tier:02}"` (giống định dạng cũ `A-04-02-01`). Dùng `bulk_create`.
- **Mã container**: chuẩn ISO 6346 **có check digit đúng**. Viết hàm `iso6346_check_digit(owner_code_4, serial_6)`. Owner code chọn từ: `MSKU, MAEU, TEMU, OOLU, CMAU, HLXU, EGLV, ONEU, COSU, TGHU, SEGU, TCNU`.
- **Biển số**: dạng `NNL-NNN.NN`, tỉnh chọn từ `15C, 15H, 16H, 29C, 29H, 34C, 14C, 89C` (VD `15C-482.17`).
- **Lịch hẹn + log** trải trong **14 ngày qua + hôm nay**:
  - Lưu lượng theo giờ: cao điểm 07–10h và 13–16h, thấp 22–05h. Tổng ~25–35 lượt quét/ngày (≈ 400 log).
  - ~92% lượt quét **APPROVED**: mỗi lượt gắn với 1 `VehicleBooking` trạng thái `COMPLETED` (`scheduled_time` trước giờ quét 0–45 phút), `yard_location` = mã ô bãi (DROP_OFF) hoặc "Khu vực xuất hàng (Gate Out)" (PICK_UP). Tỷ lệ DROP_OFF ~55%.
  - ~8% **REJECTED**: `booking=None` (hoặc kèm booking `REJECTED` cho trường hợp hết hạn), lý do chọn từ:
    "Xe chưa đặt lịch hẹn hoặc sai mã container", "Không đọc được biển số/mã container từ ảnh", "Lịch hẹn đã quá khung giờ cho phép", "Mã container không khớp phiếu hẹn". Với lỗi không đọc được thì `scanned_plate`/`scanned_container` = `UNKNOWN`.
  - `process_seconds`: APPROVED 11–32 (phân bố lệch về ~18), REJECTED 25–75.
  - `operator` phân bổ đều 3 nhân viên; `user` của booking phân bổ cho 5 khách hàng, `khachhang1` chiếm ~30%.
  - `GateLog.created_at` là `auto_now_add` → sau khi tạo phải `GateLog.objects.filter(pk=...).update(created_at=...)` (hoặc bulk_create rồi update) để đặt đúng thời điểm quá khứ.
  - `booking_code` duy nhất: `BK-YYYYMMDD-NNN` (NNN tăng dần theo ngày của `scheduled_time`).
- **Bãi**: các ô được cấp cho DROP_OFF đánh dấu `is_occupied=True` + `container_no`. Thêm container tồn bãi ngẫu nhiên để tổng lấp đầy ≈ 68–72%.
- **Phiếu chờ (PENDING)** cho phiên demo: 10–12 phiếu `scheduled_time` từ bây giờ đến +2 ngày, **bắt buộc có** phiếu cũ: `15C-123.45` / `MSKU1234567` / DROP_OFF / user `khachhang1` / +1 giờ (giữ cho kịch bản demo quen thuộc), và ít nhất 3 phiếu khác của `khachhang1`.
- Cuối lệnh in tóm tắt: số user, ô bãi (đã lấp/tổng, %), booking theo trạng thái, log (approved/rejected, %), thời gian xử lý trung bình.

## 9. Kiểm thử — `gate/tests.py`

Viết test Django (`django.test.TestCase`) chạy được bằng `python manage.py test gate`:
1. `iso6346_check_digit('CSQU', '305438') == 3` (ví dụ chuẩn ISO).
2. Chạy `call_command('seed_data', '--reset')`: có ≥ 300 log, tỷ lệ approved trong [0.88, 0.96], trung bình `process_seconds` < 30, lấp đầy bãi trong [0.6, 0.8], tồn tại booking PENDING `15C-123.45`/`MSKU1234567`, mọi container của booking (trừ `MSKU1234567` và `UNKNOWN`) qua được check digit.
3. Sau seed, đăng nhập `congvien1` → GET `bookings`, `egate`, `dashboard` trả 200; `bookings?status=COMPLETED&q=15C&page=2` trả 200.
4. Đăng nhập `khachhang1` → GET `egate` redirect về `bookings`; bookings chỉ chứa phiếu của chính họ.
5. POST `register` với `role=OPERATOR` → user tạo ra có `role == 'CUSTOMER'`.
6. Trang `login` GET trả 200 khi chưa đăng nhập.

## 10. Tiêu chí nghiệm thu

- `python manage.py check` sạch; `python manage.py test gate` xanh.
- `python manage.py seed_data --reset` chạy < 30s, in tóm tắt đúng mục 8.
- Ở 1440px và 375px: mọi trang dùng được, có điều hướng (offcanvas ở mobile), không tràn ngang ngoài bảng.
- Luồng demo: đăng nhập nhân viên cổng → e-Gate chọn `15C-123.45` → APPROVED + cấp ô bãi → Dashboard số liệu cập nhật.
- Không còn chữ `OPERATOR`/`CUSTOMER` hiển thị, không còn `placehold.co`.
