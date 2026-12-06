from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from .models import YardSlot
from .yard import BLOCKS, parse_slot_code

VALID_RANGES = ('today', '7d', '14d')

RANGE_SUBTITLES = {
    'today': 'Cổng & bãi container — hôm nay',
    '7d': 'Cổng & bãi container — 7 ngày gần nhất',
    '14d': 'Cổng & bãi container — 14 ngày gần nhất',
}


def normalize_range_key(range_key):
    """Chuẩn hoá tham số range từ query string; giá trị lạ trả về '14d'."""
    key = str(range_key or '').strip().lower()
    return key if key in VALID_RANGES else '14d'


def get_range_subtitle(range_key):
    return RANGE_SUBTITLES[normalize_range_key(range_key)]


def _to_local(dt):
    if dt is None:
        return timezone.localtime(timezone.now())
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return timezone.localtime(dt)


def get_range_bounds(range_key, now=None):
    """
    Trả về (start, end, prev_start, prev_end) theo múi giờ địa phương:
    - today: 00:00 hôm nay -> now; kỳ trước là 00:00 hôm qua -> cùng giờ hôm qua.
    - 7d / 14d: 7 hoặc 14 ngày lịch gần nhất tính cả hôm nay (00:00 ngày đầu -> now);
      kỳ trước liền kề (prev_end == start) và có cùng độ dài (prev_end - prev_start == end - start).
    """
    key = normalize_range_key(range_key)
    local_now = _to_local(now)
    today_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)

    if key == 'today':
        start = today_start
        end = local_now
        prev_start = today_start - timedelta(days=1)
        prev_end = local_now - timedelta(days=1)
        return start, end, prev_start, prev_end

    days = 7 if key == '7d' else 14
    start = today_start - timedelta(days=days - 1)
    end = local_now
    duration = end - start
    prev_end = start
    prev_start = prev_end - duration
    return start, end, prev_start, prev_end


def kpi_summary(logs_qs):
    """Tính các chỉ số KPI cơ bản trên tập GateLog."""
    logs = list(logs_qs)
    total = len(logs)
    approved = sum(1 for log in logs if log.gate_result == 'APPROVED')
    rejected = sum(1 for log in logs if log.gate_result == 'REJECTED')
    approval_rate = round((approved / total) * 100, 1) if total > 0 else 0.0
    avg_seconds = round(sum(log.process_seconds for log in logs) / total, 1) if total > 0 else 0.0
    return {
        'total': total,
        'approved': approved,
        'rejected': rejected,
        'approval_rate': approval_rate,
        'avg_seconds': avg_seconds,
    }


def compute_kpi_delta(current_val, previous_val, higher_is_better=True):
    """Tính chênh lệch % so với kỳ trước cho thẻ KPI."""
    if previous_val is None or previous_val == 0:
        return {
            'display': '—',
            'pct': None,
            'direction': 'flat',
            'css_class': 'kpi-delta-neutral',
        }

    diff_pct = round(((current_val - previous_val) / previous_val) * 100, 1)
    if diff_pct == 0:
        return {
            'display': '0,0%',
            'pct': 0.0,
            'direction': 'flat',
            'css_class': 'kpi-delta-neutral',
        }

    formatted = f"{abs(diff_pct):.1f}".replace('.', ',')
    if diff_pct > 0:
        is_good = higher_is_better
        return {
            'display': f"▲ {formatted}%",
            'pct': diff_pct,
            'direction': 'up',
            'css_class': 'kpi-delta-good' if is_good else 'kpi-delta-bad',
        }

    is_good = not higher_is_better
    return {
        'display': f"▼ {formatted}%",
        'pct': diff_pct,
        'direction': 'down',
        'css_class': 'kpi-delta-good' if is_good else 'kpi-delta-bad',
    }


def daily_series(logs_qs, start, end):
    """
    Biểu đồ A — Xu hướng lưu lượng & tỷ lệ thông qua:
    - Nếu start và end cùng ngày địa phương (`today`): nhóm theo từng giờ 0 -> end.hour (nhãn '00h', ...).
    - Ngược lại (`7d`, `14d`): nhóm theo từng ngày lịch từ start.date() -> end.date() (nhãn 'dd/mm').
    """
    start_local = _to_local(start)
    end_local = _to_local(end)
    logs = list(logs_qs)

    same_day = start_local.date() == end_local.date()

    if same_day:
        buckets = list(range(0, end_local.hour + 1))
        total_by_bucket = {h: 0 for h in buckets}
        approved_by_bucket = {h: 0 for h in buckets}

        for log in logs:
            ldt = _to_local(log.created_at)
            if ldt.date() != start_local.date():
                continue
            h = ldt.hour
            if h in total_by_bucket:
                total_by_bucket[h] += 1
                if log.gate_result == 'APPROVED':
                    approved_by_bucket[h] += 1

        labels = [f"{h:02d}h" for h in buckets]
        counts = [total_by_bucket[h] for h in buckets]
        # Theo giờ mỗi giờ chỉ vài lượt → tỷ lệ từng giờ dao động 0–100% gây hiểu nhầm.
        # Dùng tỷ lệ thông qua LŨY KẾ từ 00:00 đến hết mỗi giờ.
        approval_rates = []
        cum_total = cum_approved = 0
        for h in buckets:
            cum_total += total_by_bucket[h]
            cum_approved += approved_by_bucket[h]
            approval_rates.append(
                round((cum_approved / cum_total) * 100, 1) if cum_total > 0 else None
            )
        return {
            'mode': 'hourly',
            'labels': labels,
            'counts': counts,
            'approval_rates': approval_rates,
            'rate_label': 'Tỷ lệ thông qua lũy kế (%)',
        }

    dates = []
    cursor = start_local.date()
    end_date = end_local.date()
    while cursor <= end_date:
        dates.append(cursor)
        cursor += timedelta(days=1)

    total_by_date = {d: 0 for d in dates}
    approved_by_date = {d: 0 for d in dates}

    for log in logs:
        d = _to_local(log.created_at).date()
        if d in total_by_date:
            total_by_date[d] += 1
            if log.gate_result == 'APPROVED':
                approved_by_date[d] += 1

    labels = [d.strftime('%d/%m') for d in dates]
    counts = [total_by_date[d] for d in dates]
    approval_rates = [
        round((approved_by_date[d] / total_by_date[d]) * 100, 1)
        if total_by_date[d] > 0 else None
        for d in dates
    ]
    return {
        'mode': 'daily',
        'labels': labels,
        'counts': counts,
        'approval_rates': approval_rates,
    }


def hourly_series(logs_qs, now=None, history_days=14):
    """
    Biểu đồ B — Lưu lượng theo giờ (00h–23h):
    - today: số lượt quét hôm nay theo từng giờ
    - avg_14d: trung bình/giờ của 14 ngày lịch liền trước hôm nay
    """
    local_now = _to_local(now)
    today_date = local_now.date()
    hist_start = today_date - timedelta(days=history_days)
    hist_end = today_date - timedelta(days=1)

    today_counts = [0] * 24
    hist_counts = [0] * 24

    for log in logs_qs:
        ldt = _to_local(log.created_at)
        ldate = ldt.date()
        h = ldt.hour
        if ldate == today_date:
            today_counts[h] += 1
        elif hist_start <= ldate <= hist_end:
            hist_counts[h] += 1

    avg_14d = [round(c / history_days, 2) if history_days > 0 else 0.0 for c in hist_counts]
    labels = [f"{h:02d}h" for h in range(24)]
    return {
        'labels': labels,
        'today': today_counts,
        'avg_14d': avg_14d,
    }


def processing_buckets(logs_qs):
    """
    Biểu đồ C — Phân bố thời gian xử lý theo 6 nhóm:
    ≤15s, 16–20s, 21–25s, 26–30s, 31–45s, >45s.
    """
    labels = ['≤15s', '16–20s', '21–25s', '26–30s', '31–45s', '>45s']
    counts = [0, 0, 0, 0, 0, 0]

    for log in logs_qs:
        sec = log.process_seconds
        if sec <= 15:
            counts[0] += 1
        elif sec <= 20:
            counts[1] += 1
        elif sec <= 25:
            counts[2] += 1
        elif sec <= 30:
            counts[3] += 1
        elif sec <= 45:
            counts[4] += 1
        else:
            counts[5] += 1

    return {
        'labels': labels,
        'counts': counts,
    }


def occupancy_by_block(slots=None):
    """Biểu đồ D — Tỷ lệ lấp đầy bãi theo 4 khu A, B, C, D."""
    if slots is None:
        slots = list(YardSlot.objects.all())
    else:
        slots = list(slots)

    totals = {b: 0 for b in BLOCKS}
    occupied = {b: 0 for b in BLOCKS}

    for slot in slots:
        parsed = parse_slot_code(slot.slot_code)
        if not parsed:
            continue
        block = parsed[0]
        totals[block] += 1
        if slot.is_occupied:
            occupied[block] += 1

    result = []
    for block in BLOCKS:
        tot = totals[block]
        occ = occupied[block]
        rate = round((occ / tot) * 100, 1) if tot > 0 else 0.0
        result.append({
            'code': block,
            'label': f"Khu {block}",
            'occupied': occ,
            'total': tot,
            'rate': rate,
            'detail': f"{occ}/{tot} ô",
        })
    return result


def reject_reasons(logs_qs):
    """Biểu đồ E — Lý do từ chối (chỉ đếm log REJECTED, sắp giảm dần)."""
    counter = Counter()
    total_rejected = 0
    for log in logs_qs:
        if log.gate_result != 'REJECTED':
            continue
        total_rejected += 1
        reason = (log.reject_reason or '').strip() or 'Lý do khác'
        counter[reason] += 1

    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        {
            'reason': reason,
            'count': count,
            'pct': round((count / total_rejected) * 100, 1) if total_rejected > 0 else 0.0,
        }
        for reason, count in items
    ]


def operator_performance(logs_qs):
    """Biểu đồ F — Hiệu suất ca trực theo từng nhân viên cổng."""
    stats = defaultdict(lambda: {'name': '', 'total': 0, 'approved': 0, 'seconds': 0})

    for log in logs_qs:
        op = log.operator
        key = log.operator_id
        entry = stats[key]
        if not entry['name']:
            entry['name'] = (op.full_name or '').strip() or op.username
        entry['total'] += 1
        if log.gate_result == 'APPROVED':
            entry['approved'] += 1
        entry['seconds'] += log.process_seconds

    rows = []
    for entry in stats.values():
        tot = entry['total']
        rows.append({
            'name': entry['name'],
            'total': tot,
            'approved': entry['approved'],
            'approval_rate': round((entry['approved'] / tot) * 100, 1) if tot > 0 else 0.0,
            'avg_seconds': round(entry['seconds'] / tot, 1) if tot > 0 else 0.0,
        })

    rows.sort(key=lambda r: (-r['total'], r['name']))
    return rows
