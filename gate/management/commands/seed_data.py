import random
from collections import defaultdict
from datetime import datetime, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Avg
from django.utils import timezone

from gate.models import GateLog, User, VehicleBooking, YardSlot
from gate.yard import build_stacks_by_block, pick_lowest_free_slot_in_block

# Mục tiêu số ô lấp đầy theo khu (mỗi khu 72 ô): A ≈ 87.5%, B ≈ 73.6%, C ≈ 63.9%, D ≈ 54.2% (tổng 201/288 ≈ 69.8%)
BLOCK_OCCUPANCY_TARGETS = {
    'A': 63,
    'B': 53,
    'C': 46,
    'D': 39,
}

ISO6346_CHAR_VALUES = {
    'A': 10, 'B': 12, 'C': 13, 'D': 14, 'E': 15, 'F': 16, 'G': 17,
    'H': 18, 'I': 19, 'J': 20, 'K': 21, 'L': 23, 'M': 24, 'N': 25,
    'O': 26, 'P': 27, 'Q': 28, 'R': 29, 'S': 30, 'T': 31, 'U': 32,
    'V': 34, 'W': 35, 'X': 36, 'Y': 37, 'Z': 38,
}

OWNER_CODES = [
    'MSKU', 'MAEU', 'TEMU', 'OOLU', 'CMAU', 'HLXU',
    'EGLV', 'ONEU', 'COSU', 'TGHU', 'SEGU', 'TCNU',
]

PLATE_PREFIXES = ['15C', '15H', '16H', '29C', '29H', '34C', '14C', '89C']

REJECT_REASONS = [
    "Xe chưa đặt lịch hẹn hoặc sai mã container",
    "Không đọc được biển số/mã container từ ảnh",
    "Lịch hẹn đã quá khung giờ cho phép",
    "Mã container không khớp phiếu hẹn",
]

# Trọng số lưu lượng theo giờ (00h–23h): cao điểm 07–10h & 13–16h, thấp 22–05h
HOURLY_WEIGHTS = [
    2, 1, 1, 1, 2, 3,      # 00–05h
    5, 12, 15, 16, 14, 8,  # 06–11h
    6, 13, 16, 15, 12, 8,  # 12–17h
    7, 5, 4, 3, 2, 2,      # 18–23h
]


def iso6346_check_digit(owner_code_4: str, serial_6: str) -> int:
    """Tính chữ số kiểm tra (check digit) chuẩn ISO 6346 cho mã container."""
    prefix = str(owner_code_4).strip().upper()
    serial = str(serial_6).strip()
    if len(prefix) != 4 or len(serial) != 6 or not serial.isdigit():
        raise ValueError("Mã ISO 6346 yêu cầu 4 chữ cái đầu và 6 chữ số serial.")

    code = prefix + serial
    total = 0
    for idx, ch in enumerate(code):
        if ch.isdigit():
            val = int(ch)
        else:
            val = ISO6346_CHAR_VALUES[ch]
        total += val * (2 ** idx)
    return (total % 11) % 10


def _generate_container_no(used_containers: set) -> str:
    while True:
        owner = random.choice(OWNER_CODES)
        serial = f"{random.randint(100000, 999999)}"
        check = iso6346_check_digit(owner, serial)
        cont = f"{owner}{serial}{check}"
        if cont not in used_containers:
            used_containers.add(cont)
            return cont


def _generate_plate() -> str:
    prefix = random.choice(PLATE_PREFIXES)
    return f"{prefix}-{random.randint(100, 999)}.{random.randint(10, 99)}"


class Command(BaseCommand):
    help = "Tạo dữ liệu mẫu thực tế (28 ngày vận hành + bãi container + phiên demo) cho SPMS"

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help="Xoá dữ liệu GateLog, VehicleBooking, YardSlot cũ (giữ User) và tạo lại từ đầu.",
        )

    def handle(self, *args, **options):
        # Console Windows (cp1252) không in được tiếng Việt → ép UTF-8 để không crash khi in tóm tắt
        stream = getattr(self.stdout, '_out', None)
        if hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(encoding='utf-8', errors='replace')
            except (ValueError, OSError):
                pass

        reset = options.get('reset', False)

        if not reset and (
            GateLog.objects.exists()
            or VehicleBooking.objects.exists()
            or YardSlot.objects.exists()
        ):
            self.stdout.write(
                self.style.WARNING(
                    "Cơ sở dữ liệu đã có dữ liệu mẫu. Chạy lại với tham số --reset để xoá và nạp mới."
                )
            )
            return

        random.seed(2026)
        now = timezone.localtime(timezone.now())
        tz = timezone.get_current_timezone()

        with transaction.atomic():
            if reset:
                GateLog.objects.all().delete()
                VehicleBooking.objects.all().delete()
                YardSlot.objects.all().delete()

            # 1. Tạo / cập nhật người dùng (5 khách hàng, 3 nhân viên cổng)
            customer_specs = [
                ('khachhang1', 'Công ty Logistics Hoàng Hà'),
                ('khachhang2', 'Vận tải Minh Phát'),
                ('khachhang3', 'Logistics Đông Hải'),
                ('khachhang4', 'Tân Cảng Express'),
                ('khachhang5', 'Vận tải Biển Xanh'),
            ]
            operator_specs = [
                ('congvien1', 'Nguyễn Văn An (Trực cổng 01)'),
                ('congvien2', 'Trần Thị Bình (Trực cổng 02)'),
                ('congvien3', 'Lê Quốc Cường (Trực cổng 03)'),
            ]

            customers = []
            for username, full_name in customer_specs:
                user, _ = User.objects.update_or_create(
                    username=username,
                    defaults={'full_name': full_name, 'role': 'CUSTOMER'},
                )
                user.set_password('123456')
                user.save()
                customers.append(user)

            operators = []
            for username, full_name in operator_specs:
                user, _ = User.objects.update_or_create(
                    username=username,
                    defaults={'full_name': full_name, 'role': 'OPERATOR'},
                )
                user.set_password('123456')
                user.save()
                operators.append(user)

            # 2. Tạo 288 ô bãi (block A–D × bay 01–06 × row 01–04 × tier 01–03)
            slot_objects = []
            for block in ('A', 'B', 'C', 'D'):
                for bay in range(1, 7):
                    for row in range(1, 5):
                        for tier in range(1, 4):
                            slot_objects.append(
                                YardSlot(
                                    slot_code=f"{block}-{bay:02d}-{row:02d}-{tier:02d}",
                                    is_occupied=False,
                                    container_no=None,
                                )
                            )
            YardSlot.objects.bulk_create(slot_objects)
            all_slots = list(YardSlot.objects.all())
            stacks_by_block = build_stacks_by_block(all_slots)

            # Lập kế hoạch phân bổ theo mục tiêu từng khu (A > B > C > D), trộn thứ tự chọn khu
            block_allocation_plan = []
            for blk, target_cnt in BLOCK_OCCUPANCY_TARGETS.items():
                block_allocation_plan.extend([blk] * target_cnt)
            random.shuffle(block_allocation_plan)

            # 3. Sinh mốc thời gian quét trong 28 ngày qua + hôm nay
            scan_timestamps = []
            # 28 ngày quá khứ: Dashboard "14 ngày" có kỳ trước đầy đủ để so sánh
            for day_offset in range(28, 0, -1):
                day_date = (now - timedelta(days=day_offset)).date()
                daily_count = random.randint(25, 31)
                day_times = []
                for _ in range(daily_count):
                    hour = random.choices(range(24), weights=HOURLY_WEIGHTS, k=1)[0]
                    minute = random.randint(0, 59)
                    second = random.randint(0, 59)
                    dt = timezone.make_aware(
                        datetime(day_date.year, day_date.month, day_date.day, hour, minute, second),
                        tz,
                    )
                    day_times.append(dt)
                day_times.sort()
                scan_timestamps.extend(day_times)

            # Hôm nay (day_offset == 0): chỉ lấy thời điểm trước hiện tại
            if now.hour > 0 or now.minute >= 5:
                today_date = now.date()
                avail_hours = list(range(0, now.hour + 1))
                avail_weights = [HOURLY_WEIGHTS[h] for h in avail_hours]
                today_target = max(2, round(random.randint(25, 31) * (now.hour + 1) / 24))
                today_times = []
                for _ in range(today_target):
                    hour = random.choices(avail_hours, weights=avail_weights, k=1)[0]
                    if hour == now.hour:
                        max_min = max(0, now.minute - 2)
                        minute = random.randint(0, max_min)
                    else:
                        minute = random.randint(0, 59)
                    second = random.randint(0, 59)
                    dt = timezone.make_aware(
                        datetime(today_date.year, today_date.month, today_date.day, hour, minute, second),
                        tz,
                    )
                    if dt < now:
                        today_times.append(dt)
                today_times.sort()
                scan_timestamps.extend(today_times)

            total_scans = len(scan_timestamps)
            approved_total = round(total_scans * 0.92)
            result_flags = [True] * approved_total + [False] * (total_scans - approved_total)
            random.shuffle(result_flags)

            dropoff_total = round(approved_total * 0.55)
            action_flags = ['DROP_OFF'] * dropoff_total + ['PICK_UP'] * (approved_total - dropoff_total)
            random.shuffle(action_flags)

            # Giữ tối đa ~175 ô cho DROP_OFF gần nhất đang tồn bãi, phần còn lại top-up để đạt đúng mục tiêu từng khu
            max_live_dropoff_slots = min(dropoff_total, 175, len(block_allocation_plan))
            live_dropoff_start_idx = dropoff_total - max_live_dropoff_slots
            plan_cursor = 0

            used_containers = {'MSKU1234567'}
            day_counters = defaultdict(int)
            customer_weights = [30, 18, 18, 17, 17]

            def next_booking_code(sched_dt: datetime) -> str:
                d_str = timezone.localtime(sched_dt).strftime('%Y%m%d')
                day_counters[d_str] += 1
                return f"BK-{d_str}-{day_counters[d_str]:03d}"

            bookings_to_create = []
            log_blueprints = []  # (booking_code_or_none, operator, plate, cont, seconds, result, reason, target_dt)
            action_idx = 0
            dropoff_seen = 0
            slots_to_update = []

            for idx, scan_dt in enumerate(scan_timestamps):
                operator = operators[idx % len(operators)]
                is_approved = result_flags[idx]

                if is_approved:
                    action_type = action_flags[action_idx]
                    action_idx += 1

                    customer = random.choices(customers, weights=customer_weights, k=1)[0]
                    plate = _generate_plate()
                    cont = _generate_container_no(used_containers)
                    sched_dt = scan_dt - timedelta(minutes=random.randint(0, 45))
                    b_code = next_booking_code(sched_dt)

                    if action_type == 'DROP_OFF':
                        if dropoff_seen >= live_dropoff_start_idx and plan_cursor < len(block_allocation_plan):
                            target_block = block_allocation_plan[plan_cursor]
                            plan_cursor += 1
                            slot = pick_lowest_free_slot_in_block(stacks_by_block, target_block, rng=random)
                            if slot is not None:
                                slot.is_occupied = True
                                slot.container_no = cont
                                slots_to_update.append(slot)
                                yard_loc = slot.slot_code
                            else:
                                yard_loc = random.choice(all_slots).slot_code
                        else:
                            yard_loc = random.choice(all_slots).slot_code
                        dropoff_seen += 1
                    else:
                        yard_loc = "Khu vực xuất hàng (Gate Out)"

                    bookings_to_create.append(
                        VehicleBooking(
                            booking_code=b_code,
                            user=customer,
                            plate_number=plate,
                            container_no=cont,
                            action_type=action_type,
                            scheduled_time=sched_dt,
                            yard_location=yard_loc,
                            status='COMPLETED',
                        )
                    )
                    process_sec = int(round(random.triangular(11, 32, 17)))
                    log_blueprints.append(
                        (b_code, operator, plate, cont, process_sec, 'APPROVED', None, scan_dt)
                    )
                else:
                    reason = random.choice(REJECT_REASONS)
                    process_sec = random.randint(25, 75)

                    if reason == "Không đọc được biển số/mã container từ ảnh":
                        log_blueprints.append(
                            (None, operator, 'UNKNOWN', 'UNKNOWN', process_sec, 'REJECTED', reason, scan_dt)
                        )
                    elif reason == "Lịch hẹn đã quá khung giờ cho phép":
                        customer = random.choices(customers, weights=customer_weights, k=1)[0]
                        plate = _generate_plate()
                        cont = _generate_container_no(used_containers)
                        sched_dt = scan_dt - timedelta(hours=random.randint(3, 6))
                        b_code = next_booking_code(sched_dt)
                        bookings_to_create.append(
                            VehicleBooking(
                                booking_code=b_code,
                                user=customer,
                                plate_number=plate,
                                container_no=cont,
                                action_type=random.choice(['DROP_OFF', 'PICK_UP']),
                                scheduled_time=sched_dt,
                                yard_location=None,
                                status='REJECTED',
                            )
                        )
                        log_blueprints.append(
                            (b_code, operator, plate, cont, process_sec, 'REJECTED', reason, scan_dt)
                        )
                    else:
                        plate = _generate_plate()
                        cont = _generate_container_no(used_containers)
                        log_blueprints.append(
                            (None, operator, plate, cont, process_sec, 'REJECTED', reason, scan_dt)
                        )

            # 4. Bổ sung container tồn bãi theo bất biến xếp chồng để đạt mục tiêu từng khu (tổng ≈ 69.8%)
            while plan_cursor < len(block_allocation_plan):
                target_block = block_allocation_plan[plan_cursor]
                plan_cursor += 1
                slot = pick_lowest_free_slot_in_block(stacks_by_block, target_block, rng=random)
                if slot is None:
                    continue
                slot.is_occupied = True
                slot.container_no = _generate_container_no(used_containers)
                slots_to_update.append(slot)

            if slots_to_update:
                YardSlot.objects.bulk_update(slots_to_update, ['is_occupied', 'container_no'], batch_size=200)

            # 5. Tạo 12 phiếu chờ (PENDING) cho phiên demo (bao gồm phiếu kinh điển 15C-123.45 / MSKU1234567)
            demo_sched = now + timedelta(hours=1)
            bookings_to_create.append(
                VehicleBooking(
                    booking_code=next_booking_code(demo_sched),
                    user=customers[0],  # khachhang1
                    plate_number='15C-123.45',
                    container_no='MSKU1234567',
                    action_type='DROP_OFF',
                    scheduled_time=demo_sched,
                    yard_location=None,
                    status='PENDING',
                )
            )

            # 4 phiếu PENDING khác cho khachhang1 + 7 phiếu cho khachhang2..5
            pending_owners = [customers[0]] * 4 + [
                customers[1], customers[2], customers[3], customers[4],
                customers[1], customers[2], customers[3],
            ]
            pending_offsets_hours = [2, 5, 14, 26, 0.5, 3, 6, 10, 18, 30, 42]
            for cust, hrs in zip(pending_owners, pending_offsets_hours):
                p_sched = now + timedelta(minutes=int(hrs * 60))
                bookings_to_create.append(
                    VehicleBooking(
                        booking_code=next_booking_code(p_sched),
                        user=cust,
                        plate_number=_generate_plate(),
                        container_no=_generate_container_no(used_containers),
                        action_type=random.choices(['DROP_OFF', 'PICK_UP'], weights=[55, 45], k=1)[0],
                        scheduled_time=p_sched,
                        yard_location=None,
                        status='PENDING',
                    )
                )

            VehicleBooking.objects.bulk_create(bookings_to_create, batch_size=200)
            booking_by_code = {
                b.booking_code: b for b in VehicleBooking.objects.all()
            }

            # 6. Tạo GateLog và cập nhật created_at về đúng thời điểm quá khứ
            gate_logs = [
                GateLog(
                    booking=booking_by_code.get(b_code) if b_code else None,
                    operator=op,
                    scanned_plate=plate,
                    scanned_container=cont,
                    process_seconds=sec,
                    gate_result=res,
                    reject_reason=reason,
                )
                for (b_code, op, plate, cont, sec, res, reason, _dt) in log_blueprints
            ]
            created_logs = GateLog.objects.bulk_create(gate_logs, batch_size=200)

            if created_logs and created_logs[0].pk is not None:
                for log_obj, bp in zip(created_logs, log_blueprints):
                    log_obj.created_at = bp[7]
                GateLog.objects.bulk_update(created_logs, ['created_at'], batch_size=200)
            else:
                # Fallback nếu DB backend không hỗ trợ RETURNING pk cho bulk_create
                fetched_logs = list(GateLog.objects.order_by('id'))
                for log_obj, bp in zip(fetched_logs, log_blueprints):
                    GateLog.objects.filter(pk=log_obj.pk).update(created_at=bp[7])

        # 7. In tóm tắt dữ liệu sau khi nạp
        total_users = User.objects.count()
        total_slots = YardSlot.objects.count()
        occupied_slots = YardSlot.objects.filter(is_occupied=True).count()
        occ_pct = round(occupied_slots / total_slots * 100, 1) if total_slots else 0

        bk_total = VehicleBooking.objects.count()
        bk_pending = VehicleBooking.objects.filter(status='PENDING').count()
        bk_completed = VehicleBooking.objects.filter(status='COMPLETED').count()
        bk_rejected = VehicleBooking.objects.filter(status='REJECTED').count()

        log_total = GateLog.objects.count()
        log_approved = GateLog.objects.filter(gate_result='APPROVED').count()
        log_rejected = GateLog.objects.filter(gate_result='REJECTED').count()
        app_pct = round(log_approved / log_total * 100, 1) if log_total else 0
        avg_sec = round(GateLog.objects.aggregate(Avg('process_seconds'))['process_seconds__avg'] or 0, 1)

        self.stdout.write(self.style.SUCCESS("=== NẠP DỮ LIỆU MẪU SPMS THÀNH CÔNG ==="))
        self.stdout.write(f"• Người dùng      : {total_users} (5 khách hàng, 3 nhân viên cổng)")
        self.stdout.write(f"• Ô bãi container : {occupied_slots}/{total_slots} ô đã lấp ({occ_pct}%)")
        self.stdout.write(
            f"• Phiếu hẹn xe    : {bk_total} (Chờ: {bk_pending} | Hoàn thành: {bk_completed} | Từ chối: {bk_rejected})"
        )
        self.stdout.write(
            f"• Nhật ký e-Gate  : {log_total} (Mở barrier: {log_approved} [{app_pct}%] | Từ chối: {log_rejected})"
        )
        self.stdout.write(f"• Xử lý trung bình: {avg_sec} giây/lượt")
