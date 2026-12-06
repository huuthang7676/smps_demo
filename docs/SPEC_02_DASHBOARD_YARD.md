# SPEC 02 — Dashboard trung tâm điều hành & Module Sơ đồ bãi container (SPMS demo)

Phạm vi: **Bước 3 (Dashboard)** + **Bước 4 (Sơ đồ bãi + tra cứu container)**.
Nền tảng: kế thừa toàn bộ SPEC_01 (design system `spms.css`, app shell `base.html`, dữ liệu `seed_data`).
Stack giữ nguyên: Django 5 + Bootstrap 5.3 + Bootstrap Icons + Chart.js **4.4.1** (đã pin trong `dashboard.html`). Không thêm package Python, không thêm thư viện JS khác.

## 0. Ràng buộc chung (bắt buộc)

- **Không đổi** `gate/models.py`, không tạo migration.
- Giữ nguyên các URL name hiện có và luồng nghiệp vụ (đặt lịch, quét e-Gate, cấp ô bãi). Chỉ **thêm** URL/view/template mới và **thêm** context.
- Giữ nguyên kiểu dáng SPEC_01: card trắng viền `--spms-border`, badge soft, `.plate`, `.cont-no`, token màu `--spms-*`. CSS mới viết **nối tiếp** vào `gate/static/gate/css/spms.css` dưới tiêu đề `/* === SPEC 02 === */`.
- Sau khi sửa CSS, **tăng version** link CSS trong `base.html` và `base_auth.html` từ `?v=1.0.1` thành `?v=1.1.0`.
- Mọi chữ hiển thị tiếng Việt có dấu. Mọi mốc thời gian tính theo giờ địa phương (`timezone.localtime`, `TIME_ZONE = Asia/Ho_Chi_Minh`).
- Dữ liệu cho biểu đồ/sơ đồ truyền từ view sang JS bằng filter **`json_script`** (không nhúng `{{ }}` thô vào JS).
- Không dùng ảnh ngoài. Không chạy lệnh shell / git.

## 1. Dashboard trung tâm điều hành — `dashboard_view` + `dashboard.html`

### 1.1 Bộ lọc khoảng thời gian
- GET `?range=today|7d|14d`, mặc định `14d`. Giá trị lạ → `14d`.
- Thanh lọc dạng segmented control ở góc phải tiêu đề trang (hoặc dòng đầu nội dung): "Hôm nay · 7 ngày · 14 ngày", mục đang chọn được tô.
- `page_subtitle` đổi theo range: "Cổng & bãi container — hôm nay / 7 ngày gần nhất / 14 ngày gần nhất".
- `today` = từ 00:00 hôm nay (giờ địa phương) đến hiện tại; `7d` = 7 ngày lịch gần nhất tính cả hôm nay; `14d` tương tự.

### 1.2 Thẻ KPI (giữ 4 thẻ hiện có, tính **theo range**)
Tổng lượt quét · Thời gian xử lý TB (thanh tiến độ so với 180s) · Tỷ lệ thông qua · Tỷ lệ lấp đầy bãi (thẻ này luôn là hiện trạng, không theo range).
Thêm dòng nhỏ "so với kỳ trước" cho 3 thẻ đầu: so sánh với khoảng thời gian liền trước có cùng độ dài (với `today` so với hôm qua **cùng khung giờ 00:00 → giờ hiện tại**). Hiển thị mũi tên ▲/▼ + % chênh; màu xanh khi tốt (lượt quét tăng, thời gian giảm, tỷ lệ thông qua tăng), đỏ khi xấu. Nếu kỳ trước = 0 thì hiển thị "—".

### 1.3 Biểu đồ (Chart.js 4.4.1, responsive, `maintainAspectRatio: false` trong khung cao cố định)
Bố cục lưới (≥ xl): hàng 1: [A 8/12] [B 4/12]; hàng 2: [C 6/12] [D 6/12]; hàng 3: [E 4/12] [F 4/12] [doughnut hiện có 4/12]; hàng 4: bảng nhật ký 10 lượt gần nhất (giữ nguyên).

| Mã | Biểu đồ | Dữ liệu | Kiểu |
|---|---|---|---|
| A | **Xu hướng lưu lượng & tỷ lệ thông qua** | Mỗi ngày trong range (với `today`: mỗi giờ 0→giờ hiện tại): số lượt quét (cột) + tỷ lệ thông qua % (đường, trục phải 0–100) | bar + line, 2 trục Y |
| B | **Lưu lượng theo giờ** | 24 cột giờ 0–23: số lượt **hôm nay**, kèm đường **trung bình/giờ của 14 ngày trước hôm nay** | bar + line |
| C | **Phân bố thời gian xử lý** | Đếm lượt theo nhóm: ≤15s, 16–20s, 21–25s, 26–30s, 31–45s, >45s (theo range) | bar; cột >45s màu cảnh báo |
| D | **Lấp đầy bãi theo khu** | Khu A, B, C, D: % ô đã lấp + "x/72 ô" | bar ngang, 0–100%; ≥85% màu cảnh báo, ≥95% màu nguy hiểm |
| E | **Lý do từ chối** | Đếm `reject_reason` của log REJECTED trong range, sắp giảm dần | danh sách thanh ngang thuần HTML (không cần Chart.js): tên lý do, số lượt, thanh %; trống → "Không có lượt từ chối" |
| F | **Hiệu suất ca trực** | Theo từng nhân viên cổng (`operator.full_name`) trong range: số lượt, tỷ lệ thông qua, thời gian TB | bảng nhỏ 3 cột số |

- Màu: lượt quét `--spms-primary`, tỷ lệ thông qua `--spms-teal`, trung bình `--spms-muted` nét đứt, cảnh báo `--spms-warning`, nguy hiểm `--spms-danger`. Đọc màu từ CSS variable bằng `getComputedStyle` để đồng bộ token.
- Font Chart.js: `Chart.defaults.font.family = 'Be Vietnam Pro'`; tooltip tiếng Việt (vd. "28 lượt", "92,3%").
- Nhãn ngày dạng `dd/mm`, nhãn giờ dạng `07h`.
- Mỗi card biểu đồ có header: tiêu đề + mô tả ngắn muted (vd. "Cột: lượt quét · Đường: tỷ lệ thông qua").

### 1.4 Triển khai view
- Tách helper thuần Python trong **`gate/analytics.py`** (module mới) để test được:
  - `get_range_bounds(range_key, now) -> (start, end, prev_start, prev_end)`
  - `kpi_summary(logs_qs) -> dict(total, approved, rejected, approval_rate, avg_seconds)`
  - `daily_series(logs_qs, start, end)`, `hourly_series(...)`, `processing_buckets(logs_qs)`, `occupancy_by_block()`, `reject_reasons(logs_qs)`, `operator_performance(logs_qs)`
- Tổng hợp có thể làm bằng Python trên queryset đã lọc (dữ liệu < 1000 dòng) — ưu tiên rõ ràng hơn tối ưu. Chuyển `created_at` sang giờ địa phương trước khi nhóm theo ngày/giờ.
- Truyền 1 object JSON `dashboard_data` qua `{{ dashboard_data|json_script:"dashboard-data" }}`.

## 2. Module Sơ đồ bãi container — URL mới `yard/`

### 2.1 Định tuyến & quyền
- `path('yard/', views.yard_view, name='yard')`, `@login_required`. Cả hai vai trò đều xem được (khách hàng chỉ đọc).
- Sidebar (`base.html`), nhóm **GIÁM SÁT**, thêm mục **"Sơ đồ bãi"** (`bi-grid-3x3-gap`) **trên** Dashboard KPI, active khi `url_name == 'yard'`.
- `page_title`: "Sơ đồ bãi container"; `page_subtitle`: "4 khu · 24 bay · 288 vị trí — cập nhật theo thời gian thực".

### 2.2 Mô hình dữ liệu hiển thị (không đổi model)
`YardSlot.slot_code` = `"{khu}-{bay:02}-{hàng:02}-{tầng:02}"` (vd. `A-04-02-01`): 4 khu A–D × 6 bay × 4 hàng × 3 tầng.
Một **chồng (stack)** = (khu, bay, hàng) gồm 3 tầng. View dựng cấu trúc:
```json
{"blocks": [{"code": "A", "occupied": 51, "total": 72,
   "stacks": [{"bay": 1, "row": 1, "height": 2,
               "tiers": [{"tier": 1, "slot": "A-01-01-01", "container": "MSKU1234565"},
                         {"tier": 2, "slot": "A-01-01-02", "container": "TEMU7654321"},
                         {"tier": 3, "slot": "A-01-01-03", "container": null}]}, ...]}],
 "totals": {"occupied": 206, "total": 288, "rate": 71.5},
 "highlight": "A-01-01-02"}
```
`height` = số tầng đã có container. Truyền qua `json_script`, render bằng JS thuần.

### 2.3 Giao diện
- Hàng thẻ tóm tắt trên cùng: Tổng vị trí · Đã sử dụng · Còn trống · Tỷ lệ lấp đầy.
- Chú thích màu (legend) theo `height`: 0 tầng = trống (xám rất nhạt), 1 = xanh nhạt, 2 = xanh vừa, 3 = đầy (navy). Dùng 4 sắc độ của `--spms-primary`/`--spms-navy`, chữ trên ô đảm bảo tương phản.
- **Lưới sơ đồ**: 4 card khu (A, B, C, D) xếp 2×2 (≥ xl) hoặc 1 cột (màn hẹp). Trong mỗi card: lưới **6 cột bay × 4 hàng**, nhãn cột "Bay 01…06", nhãn hàng "H1…H4". Mỗi ô là 1 chồng, hiển thị số `height/3` nhỏ và 3 vạch tầng (mô phỏng chồng container nhìn từ trên). Header card khu: "Khu A" + "51/72 ô · 71%" + thanh tiến độ mỏng.
- **Bấm 1 ô** → panel chi tiết (offcanvas phải trên màn hẹp; cột phải cố định 360px trên ≥ xl) hiển thị: mã chồng `A-01-01`, danh sách tầng **từ trên xuống** (tầng 3 → 1), mỗi tầng: mã vị trí, mã container (`.cont-no`) hoặc "Trống". Với container có lịch sử, có link "Tra cứu" → `?q=<container>`.
- Ô đang chọn có viền `--spms-teal` 2px. Hover ô: tooltip `title` "A-01-01 · 2/3 tầng".

### 2.4 Tra cứu container (trên cùng trang `yard/`)
- Ô tìm kiếm "Nhập mã container (VD: MSKU1234565)" → GET `?q=`. Chuẩn hoá: upper, bỏ khoảng trắng.
- View tìm:
  - `YardSlot` có `container_no == q` → vị trí hiện tại.
  - `VehicleBooking` có `container_no == q` (mới nhất trước) và `GateLog` có `scanned_container == q`.
- Kết quả hiển thị card "Kết quả tra cứu" phía trên sơ đồ:
  - **Đang trong bãi**: vị trí (badge lớn), khu/bay/hàng/tầng tách rõ, và **ô tương ứng trên sơ đồ được highlight** (viền teal + hiệu ứng nhấp nháy nhẹ 3 lần) + tự cuộn tới.
  - **Dòng thời gian** (timeline dọc): mỗi phiếu hẹn (mã phiếu, tác nghiệp, giờ hẹn, khách hàng, trạng thái) và mỗi lượt quét (giờ, kết quả, nhân viên, thời gian xử lý), sắp theo thời gian giảm dần.
  - Không tìm thấy gì → thông báo "Không tìm thấy container {q} trong hệ thống" + gợi ý kiểm tra định dạng ISO.
- Khách hàng (CUSTOMER) tra cứu: chỉ hiển thị phiếu hẹn của chính họ trong timeline; vị trí bãi và lượt quét vẫn hiển thị.

### 2.5 Highlight từ e-Gate
- GET `?highlight=<slot_code>` (vd. `A-01-01-02`) → highlight chồng chứa vị trí đó + mở sẵn panel chi tiết. Slot không tồn tại → bỏ qua, không lỗi.
- Trong `egate.html`, khi kết quả **APPROVED** và tác nghiệp là hạ container (vị trí bãi khớp định dạng mã ô), thêm nút **"Xem trên sơ đồ bãi"** → `{% url 'yard' %}?highlight={{ scan_result.yard_location }}`.

## 3. Dữ liệu mẫu — chỉnh `gate/management/commands/seed_data.py`

Sơ đồ bãi hiển thị theo tầng nên dữ liệu phải **đúng vật lý**: container không thể nằm lơ lửng.
- **Bất biến xếp chồng**: với mọi chồng (khu, bay, hàng), nếu tầng *t* có container thì mọi tầng < *t* cũng có container. Khi chọn ô để lấp (cả ô cấp cho DROP_OFF lẫn container tồn bãi top-up), chỉ chọn **ô thấp nhất còn trống của một chồng** chưa đầy.
- Giữ nguyên các mục tiêu SPEC_01 (lấp đầy ~68–72% tổng, ~92% thông quan, …). Cho phép các khu lệch nhau để biểu đồ D có ý nghĩa: mục tiêu xấp xỉ A ≈ 85–90%, B ≈ 70–78%, C ≈ 60–68%, D ≈ 50–58% (tổng vẫn ~68–72%).
- `views.egate_view` hiện chọn `YardSlot.objects.filter(is_occupied=False).first()` (thứ tự id = thứ tự `slot_code` tăng dần), có thể trả về ô tầng 2–3 của chồng mà tầng dưới trống sau khi seed. **Sửa** việc chọn ô trong `egate_view` sang dùng một hàm chung (đặt trong `gate/yard.py`, module mới) `find_next_free_slot()` trả về ô tầng thấp nhất còn trống của chồng đầu tiên chưa đầy, theo thứ tự khu → bay → hàng, **ưu tiên khu có tỷ lệ lấp đầy thấp nhất**. Seed dùng cùng logic xếp chồng (có thể dùng hàm khác trong `gate/yard.py` cho phân bổ theo mục tiêu từng khu). Phần còn lại của luồng e-Gate giữ nguyên.
- Lượt quét **hôm nay** phải trải từ 00:00 đến giờ hiện tại theo trọng số giờ (đã có) — giữ nguyên.

## 4. Kiểm thử — bổ sung vào `gate/tests.py` (giữ nguyên 6 test cũ, tất cả phải xanh)

1. `get_range_bounds`: với `now` cố định, `today` bắt đầu 00:00 giờ địa phương; `7d` dài 7 ngày lịch; kỳ trước liền kề, cùng độ dài.
2. `processing_buckets`: tạo log với 10s, 18s, 50s → đếm đúng nhóm ≤15, 16–20, >45.
3. Sau `seed_data --reset`: `GET dashboard?range=today|7d|14d|xyz` đều 200; `response.context['dashboard_data']` có đủ khóa cho A–F; tổng các cột A bằng `kpi.total`.
4. **Bất biến xếp chồng** sau seed: không có ô `is_occupied=True` nào mà ô tầng dưới cùng chồng trống.
5. Lấp đầy theo khu sau seed: A > B > C > D.
6. `find_next_free_slot()` trả về ô mà các tầng dưới (nếu có) đều đã có container; sau khi quét e-Gate APPROVED một xe DROP_OFF, bất biến xếp chồng vẫn giữ.
7. `GET yard/` 200 cho cả `congvien1` và `khachhang1`; context có 4 khu, mỗi khu 24 chồng, tổng 288 ô.
8. `GET yard/?q=<container đang trong bãi>` → context có vị trí đúng; `?q=ZZZZ0000000` → không lỗi, cờ không tìm thấy; `?highlight=A-01-01-01` và `?highlight=khong-ton-tai` đều 200.
9. Khách hàng tra cứu container của khách hàng khác: timeline không chứa phiếu hẹn của người khác.

## 5. Tiêu chí nghiệm thu
- `python manage.py check` sạch, `python manage.py test gate` xanh toàn bộ.
- Dashboard ở 1440px: 6 khối biểu đồ + doughnut + bảng hiển thị không tràn ngang; đổi range cập nhật cả KPI lẫn biểu đồ.
- Sơ đồ bãi ở 1440px thấy cả 4 khu không cần cuộn ngang; ở 375px dùng được (1 cột, panel chi tiết dạng offcanvas).
- Luồng demo: e-Gate quét `15C-123.45` → APPROVED → bấm "Xem trên sơ đồ bãi" → chồng được highlight, panel mở ra đúng container `MSKU1234567`.
- Console trình duyệt không có lỗi JS.
