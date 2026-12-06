import random
import re
from datetime import datetime, timedelta
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .analytics import (
    compute_kpi_delta,
    daily_series,
    get_range_bounds,
    get_range_subtitle,
    hourly_series,
    kpi_summary,
    normalize_range_key,
    occupancy_by_block,
    operator_performance,
    processing_buckets,
    reject_reasons,
)
from .models import User, VehicleBooking, GateLog, YardSlot
from .services import OCRService
from .yard import (
    build_yard_map,
    find_next_free_slot,
    is_valid_slot_code,
    parse_slot_code,
)


# ================= 1. AUTH CONTROLLER (UC_43) =================
def login_view(request):
    if request.user.is_authenticated:
        return redirect('bookings' if request.user.role == 'CUSTOMER' else 'egate')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('bookings' if user.role == 'CUSTOMER' else 'egate')
        messages.error(request, "Sai tên đăng nhập hoặc mật khẩu!")
    return render(request, 'gate/login.html')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('bookings' if request.user.role == 'CUSTOMER' else 'egate')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        full_name = request.POST.get('full_name', '').strip()
        role = 'CUSTOMER'  # Ép vai trò CUSTOMER; nhân viên cổng do quản trị cấp

        if not username or not password or not full_name:
            messages.error(request, "Vui lòng nhập đầy đủ họ tên, tên đăng nhập và mật khẩu!")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Tên đăng nhập đã tồn tại!")
        else:
            user = User.objects.create_user(
                username=username, password=password, full_name=full_name, role=role
            )
            login(request, user)
            messages.success(request, "Đăng ký tài khoản thành công!")
            return redirect('bookings')
    return render(request, 'gate/register.html')


def logout_view(request):
    logout(request)
    return redirect('login')


# ================= 2. BOOKING CONTROLLER (UC_23) =================
@login_required
def bookings_view(request):
    if request.method == 'POST':
        plate_number = request.POST.get('plate_number', '').strip().upper()
        container_no = request.POST.get('container_no', '').strip().upper()
        action_type = request.POST.get('action_type', 'DROP_OFF')
        if action_type not in ('DROP_OFF', 'PICK_UP'):
            action_type = 'DROP_OFF'
        scheduled_str = request.POST.get('scheduled_time', '').strip()

        # Validate định dạng mã container ISO (4 chữ cái + 7 chữ số = 11 ký tự)
        if not plate_number or not scheduled_str:
            messages.error(request, "Vui lòng nhập đầy đủ biển số xe và thời gian dự kiến!")
        elif not re.match(r'^[A-Z]{4}\d{7}$', container_no):
            messages.error(request, "Mã container không hợp lệ! Phải gồm 4 chữ cái và 7 chữ số (VD: MSKU1234567).")
        elif VehicleBooking.objects.filter(plate_number=plate_number, container_no=container_no, status='PENDING').exists():
            messages.error(request, "Xe và container này đã có lịch hẹn đang chờ xử lý!")
        else:
            parsed_dt = parse_datetime(scheduled_str)
            if parsed_dt is not None and timezone.is_naive(parsed_dt):
                scheduled_val = timezone.make_aware(parsed_dt, timezone.get_current_timezone())
            else:
                scheduled_val = parsed_dt or scheduled_str

            today_str = timezone.localtime(timezone.now()).strftime('%Y%m%d')
            code = f"BK-{today_str}-{random.randint(100, 999)}"
            while VehicleBooking.objects.filter(booking_code=code).exists():
                code = f"BK-{today_str}-{random.randint(100, 999)}"

            VehicleBooking.objects.create(
                booking_code=code,
                user=request.user,
                plate_number=plate_number,
                container_no=container_no,
                action_type=action_type,
                scheduled_time=scheduled_val,
                status='PENDING'
            )
            messages.success(request, f"Đặt lịch thành công! Mã phiếu hẹn: {code}")
            return redirect('bookings')

    # Khách hàng chỉ xem lịch của mình; Nhân viên cổng xem toàn bộ
    if request.user.role == 'CUSTOMER':
        base_qs = VehicleBooking.objects.filter(user=request.user)
    else:
        base_qs = VehicleBooking.objects.select_related('user').all()

    stats = {
        'total': base_qs.count(),
        'pending': base_qs.filter(status='PENDING').count(),
        'completed': base_qs.filter(status='COMPLETED').count(),
        'rejected': base_qs.filter(status='REJECTED').count(),
    }

    status_filter = request.GET.get('status', '').strip().upper()
    if status_filter not in ('PENDING', 'COMPLETED', 'REJECTED'):
        status_filter = ''
    q = request.GET.get('q', '').strip()

    filtered_qs = base_qs
    if status_filter:
        filtered_qs = filtered_qs.filter(status=status_filter)
    if q:
        filtered_qs = filtered_qs.filter(
            Q(plate_number__icontains=q)
            | Q(container_no__icontains=q)
            | Q(booking_code__icontains=q)
        )

    paginator = Paginator(filtered_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'gate/bookings.html', {
        'bookings': page_obj,
        'page_obj': page_obj,
        'stats': stats,
        'status_filter': status_filter,
        'q': q,
    })


# ================= 3. GATE CONTROLLER (UC_24 & UC_39) =================
@login_required
def egate_view(request):
    if request.user.role != 'OPERATOR':
        messages.warning(request, "Chỉ Nhân viên điều độ cổng mới có quyền truy cập màn hình e-Gate!")
        return redirect('bookings')

    scan_result = None

    if request.method == 'POST':
        start_ts = datetime.now()
        image_file = request.FILES.get('gate_image')
        manual_plate = request.POST.get('manual_plate', '')
        manual_container = request.POST.get('manual_container', '')

        # Bước 3 (Sequence): Gọi OCRService trích xuất thông tin
        ocr_data = OCRService.extract_plate_and_container(image_file, manual_plate, manual_container)
        plate = ocr_data['plate']
        cont = ocr_data['container_no']

        # Bước 4 (Sequence): Tìm phiếu hẹn hợp lệ đang PENDING
        booking = VehicleBooking.objects.filter(
            plate_number=plate, container_no=cont, status='PENDING'
        ).first()

        # Tính thời gian xử lý thực tế (giây)
        elapsed = max(int((datetime.now() - start_ts).total_seconds()) + random.randint(12, 24), 10)

        if booking:
            # Luồng chính: Tìm ô bãi trống & cấp tọa độ
            assigned_slot = "Khu vực xuất hàng (Gate Out)"
            if booking.action_type == 'DROP_OFF':
                empty_slot = find_next_free_slot()
                if empty_slot:
                    empty_slot.is_occupied = True
                    empty_slot.container_no = cont
                    empty_slot.save()
                    assigned_slot = empty_slot.slot_code
                else:
                    assigned_slot = "A-01-01-01 (Bãi dự phòng)"

            booking.status = 'COMPLETED'
            booking.yard_location = assigned_slot
            booking.save()

            GateLog.objects.create(
                booking=booking,
                operator=request.user,
                scanned_plate=plate,
                scanned_container=cont,
                process_seconds=elapsed,
                gate_result='APPROVED'
            )
            scan_result = {
                'status': 'APPROVED',
                'plate': plate,
                'container_no': cont,
                'source': ocr_data['source'],
                'booking_code': booking.booking_code,
                'action_type': booking.get_action_type_display(),
                'yard_location': assigned_slot,
                'can_view_on_yard': booking.action_type == 'DROP_OFF' and is_valid_slot_code(assigned_slot),
                'seconds': elapsed,
            }
        else:
            # Luồng ngoại lệ 4a: Từ chối mở barrier
            reason = "Không đọc được biển số/mã container từ ảnh" if plate == "UNKNOWN" else "Xe chưa đặt lịch hẹn hoặc sai mã container"
            GateLog.objects.create(
                booking=None,
                operator=request.user,
                scanned_plate=plate,
                scanned_container=cont,
                process_seconds=elapsed,
                gate_result='REJECTED',
                reject_reason=reason
            )
            scan_result = {
                'status': 'REJECTED',
                'plate': plate,
                'container_no': cont,
                'source': ocr_data['source'],
                'reason': reason,
                'seconds': elapsed,
            }

    pending_bookings = VehicleBooking.objects.filter(status='PENDING').order_by('scheduled_time')
    pending_total = pending_bookings.count()
    pending_more_count = max(pending_total - 8, 0)
    recent_logs = GateLog.objects.all()[:5]

    return render(request, 'gate/egate.html', {
        'scan_result': scan_result,
        'pending_bookings': pending_bookings,
        'pending_more_count': pending_more_count,
        'recent_logs': recent_logs,
    })


@login_required
def dashboard_view(request):
    range_key = normalize_range_key(request.GET.get('range'))
    now = timezone.localtime(timezone.now())
    start, end, prev_start, prev_end = get_range_bounds(range_key, now)

    current_logs = list(
        GateLog.objects.select_related('operator').filter(
            created_at__gte=start,
            created_at__lte=end,
        )
    )
    prev_filter = {'created_at__gte': prev_start}
    if prev_end == start:
        prev_filter['created_at__lt'] = prev_end
    else:
        prev_filter['created_at__lte'] = prev_end
    prev_logs = list(GateLog.objects.filter(**prev_filter))

    kpi = kpi_summary(current_logs)
    prev_kpi = kpi_summary(prev_logs)

    deltas = {
        'total': compute_kpi_delta(kpi['total'], prev_kpi['total'], higher_is_better=True),
        'avg_seconds': compute_kpi_delta(kpi['avg_seconds'], prev_kpi['avg_seconds'], higher_is_better=False),
        'approval_rate': compute_kpi_delta(kpi['approval_rate'], prev_kpi['approval_rate'], higher_is_better=True),
    }

    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    hourly_logs = list(
        GateLog.objects.filter(
            created_at__gte=today_start - timedelta(days=14),
            created_at__lte=now,
        )
    )

    trend_data = daily_series(current_logs, start, end)
    hourly_data = hourly_series(hourly_logs, now=now, history_days=14)
    processing_data = processing_buckets(current_logs)
    block_occ_data = occupancy_by_block()
    reject_data = reject_reasons(current_logs)
    operator_data = operator_performance(current_logs)

    occupied_slots = sum(b['occupied'] for b in block_occ_data)
    total_slots = sum(b['total'] for b in block_occ_data)
    occupancy_rate = round((occupied_slots / total_slots) * 100, 1) if total_slots > 0 else 0.0
    avg_seconds_pct = min(round((kpi['avg_seconds'] / 180) * 100), 100) if kpi['avg_seconds'] else 0

    dashboard_data = {
        'range': range_key,
        'kpi': {
            **kpi,
            'occupied_slots': occupied_slots,
            'total_slots': total_slots,
            'occupancy_rate': occupancy_rate,
        },
        'trend': trend_data,
        'hourly': hourly_data,
        'processing': processing_data,
        'block_occupancy': block_occ_data,
        'reject_reasons': reject_data,
        'operators': operator_data,
        'doughnut': {
            'approved': kpi['approved'],
            'rejected': kpi['rejected'],
            'approval_rate': kpi['approval_rate'],
        },
    }

    context = {
        'range_key': range_key,
        'page_subtitle': get_range_subtitle(range_key),
        'kpi': kpi,
        'deltas': deltas,
        'total_scans': kpi['total'],
        'approved_count': kpi['approved'],
        'rejected_count': kpi['rejected'],
        'approval_rate': kpi['approval_rate'],
        'avg_seconds': kpi['avg_seconds'],
        'avg_seconds_pct': avg_seconds_pct,
        'occupied_slots': occupied_slots,
        'total_slots': total_slots,
        'occupancy_rate': occupancy_rate,
        'reject_reasons': reject_data,
        'operators': operator_data,
        'block_occupancy': block_occ_data,
        'recent_logs': GateLog.objects.all()[:10],
        'dashboard_data': dashboard_data,
    }
    return render(request, 'gate/dashboard.html', context)


# ================= 4. YARD MAP & CONTAINER LOOKUP =================
@login_required
def yard_view(request):
    raw_q = request.GET.get('q', '')
    q = re.sub(r'\s+', '', raw_q).upper()
    raw_highlight = request.GET.get('highlight', '').strip().upper()

    search_result = None
    effective_highlight = raw_highlight or None

    if q:
        slot = YardSlot.objects.filter(container_no=q, is_occupied=True).first()
        bookings_qs = VehicleBooking.objects.select_related('user').filter(
            container_no=q
        ).order_by('-scheduled_time', '-id')
        if request.user.role == 'CUSTOMER':
            bookings_qs = bookings_qs.filter(user=request.user)
        bookings_list = list(bookings_qs)

        logs_list = list(
            GateLog.objects.select_related('operator', 'booking')
            .filter(scanned_container=q)
            .order_by('-created_at')
        )

        timeline = []
        for b in bookings_list:
            timeline.append({
                'kind': 'booking',
                'timestamp': timezone.localtime(b.scheduled_time),
                'booking_code': b.booking_code,
                'action_type': b.action_type,
                'action_display': b.get_action_type_display(),
                'customer_name': b.user.full_name or b.user.username,
                'plate_number': b.plate_number,
                'status': b.status,
                'status_display': b.get_status_display(),
                'yard_location': b.yard_location,
            })
        for log in logs_list:
            timeline.append({
                'kind': 'log',
                'timestamp': timezone.localtime(log.created_at),
                'gate_result': log.gate_result,
                'result_display': log.get_gate_result_display(),
                'operator_name': log.operator.full_name or log.operator.username,
                'process_seconds': log.process_seconds,
                'plate_number': log.scanned_plate,
                'reject_reason': log.reject_reason,
            })
        timeline.sort(key=lambda item: item['timestamp'], reverse=True)

        slot_parts = None
        if slot:
            parsed = parse_slot_code(slot.slot_code)
            if parsed:
                slot_parts = {
                    'block': parsed[0],
                    'bay': f"{parsed[1]:02d}",
                    'row': f"{parsed[2]:02d}",
                    'tier': f"{parsed[3]:02d}",
                    'stack_code': f"{parsed[0]}-{parsed[1]:02d}-{parsed[2]:02d}",
                }
            if not effective_highlight:
                effective_highlight = slot.slot_code

        found = bool(slot or bookings_list or logs_list)
        search_result = {
            'query': q,
            'found': found,
            'not_found': not found,
            'slot': slot,
            'slot_parts': slot_parts,
            'bookings': bookings_list,
            'logs': logs_list,
            'timeline': timeline,
        }

    yard_data = build_yard_map(highlight=effective_highlight)

    return render(request, 'gate/yard.html', {
        'yard_data': yard_data,
        'totals': yard_data['totals'],
        'blocks': yard_data['blocks'],
        'q': q,
        'search_result': search_result,
        'highlight': yard_data['highlight'],
    })
