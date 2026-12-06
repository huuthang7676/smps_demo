from datetime import datetime
from io import StringIO

from django.core.management import call_command
from django.db.models import Avg
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from gate.analytics import (
    get_range_bounds,
    occupancy_by_block,
    processing_buckets,
)
from gate.management.commands.seed_data import iso6346_check_digit
from gate.models import GateLog, User, VehicleBooking, YardSlot
from gate.yard import check_stacking_invariant, find_next_free_slot, parse_slot_code


class ISO6346CheckDigitTests(TestCase):
    def test_iso6346_standard_example(self):
        self.assertEqual(iso6346_check_digit('CSQU', '305438'), 3)


class SeedDataAndViewsTests(TestCase):
    def test_seed_data_reset_creates_realistic_dataset(self):
        out = StringIO()
        call_command('seed_data', '--reset', stdout=out)

        total_logs = GateLog.objects.count()
        self.assertGreaterEqual(total_logs, 300)

        approved_logs = GateLog.objects.filter(gate_result='APPROVED').count()
        approved_ratio = approved_logs / total_logs
        self.assertGreaterEqual(approved_ratio, 0.88)
        self.assertLessEqual(approved_ratio, 0.96)

        avg_seconds = GateLog.objects.aggregate(Avg('process_seconds'))['process_seconds__avg']
        self.assertIsNotNone(avg_seconds)
        self.assertLess(avg_seconds, 30)

        total_slots = YardSlot.objects.count()
        occupied_slots = YardSlot.objects.filter(is_occupied=True).count()
        self.assertGreater(total_slots, 0)
        occupancy = occupied_slots / total_slots
        self.assertGreaterEqual(occupancy, 0.6)
        self.assertLessEqual(occupancy, 0.8)

        self.assertTrue(
            VehicleBooking.objects.filter(
                plate_number='15C-123.45',
                container_no='MSKU1234567',
                status='PENDING',
            ).exists()
        )

        for booking in VehicleBooking.objects.all():
            cont = booking.container_no
            if cont in ('MSKU1234567', 'UNKNOWN'):
                continue
            self.assertEqual(len(cont), 11, f"Container {cont} không đủ 11 ký tự")
            expected = iso6346_check_digit(cont[:4], cont[4:10])
            self.assertEqual(int(cont[10]), expected, f"Container {cont} sai check digit ISO 6346")

    def test_operator_views_return_200_after_seed(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        logged_in = self.client.login(username='congvien1', password='123456')
        self.assertTrue(logged_in)

        self.assertEqual(self.client.get(reverse('bookings')).status_code, 200)
        self.assertEqual(self.client.get(reverse('egate')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

        resp = self.client.get(f"{reverse('bookings')}?status=COMPLETED&q=15C&page=2")
        self.assertEqual(resp.status_code, 200)

    def test_customer_cannot_access_egate_and_sees_only_own_bookings(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        logged_in = self.client.login(username='khachhang1', password='123456')
        self.assertTrue(logged_in)

        egate_resp = self.client.get(reverse('egate'))
        self.assertRedirects(egate_resp, reverse('bookings'))

        bookings_resp = self.client.get(reverse('bookings'))
        self.assertEqual(bookings_resp.status_code, 200)
        page_bookings = list(bookings_resp.context['bookings'])
        self.assertGreater(len(page_bookings), 0)
        for booking in page_bookings:
            self.assertEqual(booking.user.username, 'khachhang1')

        expected_total = VehicleBooking.objects.filter(user__username='khachhang1').count()
        self.assertEqual(bookings_resp.context['stats']['total'], expected_total)

    def test_register_forces_customer_role_even_if_operator_posted(self):
        resp = self.client.post(
            reverse('register'),
            {
                'username': 'newuser_test',
                'password': 'password123',
                'full_name': 'Công ty Thử Nghiệm',
                'role': 'OPERATOR',
            },
        )
        self.assertRedirects(resp, reverse('bookings'))
        user = User.objects.get(username='newuser_test')
        self.assertEqual(user.role, 'CUSTOMER')

    def test_login_page_accessible_when_anonymous(self):
        resp = self.client.get(reverse('login'))
        self.assertEqual(resp.status_code, 200)


class DashboardAndYardTests(TestCase):
    def test_get_range_bounds_today_7d_14d_and_invalid(self):
        tz = timezone.get_current_timezone()
        fixed_now = timezone.make_aware(datetime(2026, 4, 15, 14, 30, 0), tz)

        # today: 00:00 hôm nay -> now; kỳ trước: 00:00 hôm qua -> cùng giờ hôm qua
        s, e, ps, pe = get_range_bounds('today', fixed_now)
        self.assertEqual(s, timezone.make_aware(datetime(2026, 4, 15, 0, 0, 0), tz))
        self.assertEqual(e, fixed_now)
        self.assertEqual(ps, timezone.make_aware(datetime(2026, 4, 14, 0, 0, 0), tz))
        self.assertEqual(pe, timezone.make_aware(datetime(2026, 4, 14, 14, 30, 0), tz))
        self.assertEqual(e - s, pe - ps)

        # 7d: 7 ngày lịch tính cả hôm nay; kỳ trước liền kề và cùng độ dài
        s7, e7, ps7, pe7 = get_range_bounds('7d', fixed_now)
        self.assertEqual(s7, timezone.make_aware(datetime(2026, 4, 9, 0, 0, 0), tz))
        self.assertEqual(e7, fixed_now)
        self.assertEqual((e7.date() - s7.date()).days + 1, 7)
        self.assertEqual(pe7, s7)
        self.assertEqual(pe7 - ps7, e7 - s7)

        # 14d và giá trị lạ đều trả cùng khoảng 14 ngày lịch
        s14, e14, ps14, pe14 = get_range_bounds('14d', fixed_now)
        self.assertEqual((e14.date() - s14.date()).days + 1, 14)
        self.assertEqual(pe14, s14)
        self.assertEqual(pe14 - ps14, e14 - s14)
        self.assertEqual(get_range_bounds('xyz', fixed_now), (s14, e14, ps14, pe14))

    def test_processing_buckets_counts_correctly(self):
        op = User.objects.create_user(
            username='op_bucket',
            password='123',
            full_name='Nhân viên thử nghiệm',
            role='OPERATOR',
        )
        for sec in (10, 18, 50):
            GateLog.objects.create(
                booking=None,
                operator=op,
                scanned_plate='15C-100.01',
                scanned_container='MSKU1234565',
                process_seconds=sec,
                gate_result='APPROVED',
            )

        res = processing_buckets(GateLog.objects.all())
        self.assertEqual(res['labels'], ['≤15s', '16–20s', '21–25s', '26–30s', '31–45s', '>45s'])
        self.assertEqual(res['counts'], [1, 1, 0, 0, 0, 1])

    def test_dashboard_ranges_and_data_consistency(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        self.assertTrue(self.client.login(username='congvien1', password='123456'))

        required_keys = (
            'trend',
            'hourly',
            'processing',
            'block_occupancy',
            'reject_reasons',
            'operators',
            'kpi',
            'doughnut',
        )
        for range_param in ('today', '7d', '14d', 'xyz'):
            resp = self.client.get(f"{reverse('dashboard')}?range={range_param}")
            self.assertEqual(resp.status_code, 200)
            dd = resp.context['dashboard_data']
            for k in required_keys:
                self.assertIn(k, dd)
            self.assertEqual(sum(dd['trend']['counts']), dd['kpi']['total'])
            if range_param == 'xyz':
                self.assertEqual(dd['range'], '14d')

    def test_seed_data_preserves_stacking_invariant(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        self.assertEqual(check_stacking_invariant(), [])

        slot_map = {s.slot_code: s for s in YardSlot.objects.all()}
        for slot in slot_map.values():
            if not slot.is_occupied:
                continue
            block, bay, row, tier = parse_slot_code(slot.slot_code)
            for lower_tier in range(1, tier):
                below_code = f"{block}-{bay:02d}-{row:02d}-{lower_tier:02d}"
                self.assertTrue(
                    slot_map[below_code].is_occupied,
                    f"Vi phạm bất biến xếp chồng: {slot.slot_code} có container nhưng {below_code} trống",
                )

    def test_seed_data_block_occupancy_order(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        occ = {b['code']: b['rate'] for b in occupancy_by_block()}
        self.assertGreater(occ['A'], occ['B'])
        self.assertGreater(occ['B'], occ['C'])
        self.assertGreater(occ['C'], occ['D'])

    def test_find_next_free_slot_and_egate_dropoff_stacking_invariant(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        next_slot = find_next_free_slot()
        self.assertIsNotNone(next_slot)
        self.assertFalse(next_slot.is_occupied)

        block, bay, row, tier = parse_slot_code(next_slot.slot_code)
        # Khu D có tỷ lệ lấp đầy thấp nhất nên được ưu tiên
        self.assertEqual(block, 'D')
        for lower_tier in range(1, tier):
            below_code = f"{block}-{bay:02d}-{row:02d}-{lower_tier:02d}"
            self.assertTrue(YardSlot.objects.get(slot_code=below_code).is_occupied)

        self.assertTrue(self.client.login(username='congvien1', password='123456'))
        resp = self.client.post(
            reverse('egate'),
            {
                'manual_plate': '15C-123.45',
                'manual_container': 'MSKU1234567',
            },
        )
        self.assertEqual(resp.status_code, 200)
        scan_result = resp.context['scan_result']
        self.assertEqual(scan_result['status'], 'APPROVED')
        self.assertTrue(scan_result['can_view_on_yard'])
        self.assertEqual(scan_result['yard_location'], next_slot.slot_code)
        self.assertContains(resp, 'Xem trên sơ đồ bãi')
        self.assertEqual(check_stacking_invariant(), [])

    def test_yard_view_accessible_for_both_roles_and_has_full_grid(self):
        call_command('seed_data', '--reset', stdout=StringIO())

        for username in ('congvien1', 'khachhang1'):
            self.assertTrue(self.client.login(username=username, password='123456'))
            resp = self.client.get(reverse('yard'))
            self.assertEqual(resp.status_code, 200)
            yd = resp.context['yard_data']
            self.assertEqual(len(yd['blocks']), 4)
            for block in yd['blocks']:
                self.assertEqual(len(block['stacks']), 24)
            self.assertEqual(yd['totals']['total'], 288)
            self.client.logout()

    def test_yard_lookup_and_highlight(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        self.assertTrue(self.client.login(username='congvien1', password='123456'))

        occupied = YardSlot.objects.filter(is_occupied=True).exclude(container_no__isnull=True).first()
        self.assertIsNotNone(occupied)

        resp_found = self.client.get(f"{reverse('yard')}?q={occupied.container_no}")
        self.assertEqual(resp_found.status_code, 200)
        sr_found = resp_found.context['search_result']
        self.assertTrue(sr_found['found'])
        self.assertFalse(sr_found['not_found'])
        self.assertEqual(sr_found['slot'].slot_code, occupied.slot_code)
        self.assertEqual(resp_found.context['yard_data']['highlight'], occupied.slot_code)

        resp_missing = self.client.get(f"{reverse('yard')}?q=ZZZZ0000000")
        self.assertEqual(resp_missing.status_code, 200)
        sr_missing = resp_missing.context['search_result']
        self.assertFalse(sr_missing['found'])
        self.assertTrue(sr_missing['not_found'])

        resp_hl_ok = self.client.get(f"{reverse('yard')}?highlight=A-01-01-01")
        self.assertEqual(resp_hl_ok.status_code, 200)
        self.assertEqual(resp_hl_ok.context['yard_data']['highlight'], 'A-01-01-01')

        resp_hl_bad = self.client.get(f"{reverse('yard')}?highlight=khong-ton-tai")
        self.assertEqual(resp_hl_bad.status_code, 200)
        self.assertIsNone(resp_hl_bad.context['yard_data']['highlight'])

    def test_customer_lookup_hides_other_customers_bookings(self):
        call_command('seed_data', '--reset', stdout=StringIO())
        other_booking = VehicleBooking.objects.filter(
            user__username='khachhang2',
            status='COMPLETED',
        ).first()
        self.assertIsNotNone(other_booking)

        self.assertTrue(self.client.login(username='khachhang1', password='123456'))
        resp = self.client.get(f"{reverse('yard')}?q={other_booking.container_no}")
        self.assertEqual(resp.status_code, 200)

        sr = resp.context['search_result']
        self.assertEqual(sr['bookings'], [])
        self.assertTrue(any(ev['kind'] == 'log' for ev in sr['timeline']))
        timeline_booking_codes = [
            ev['booking_code'] for ev in sr['timeline'] if ev['kind'] == 'booking'
        ]
        self.assertNotIn(other_booking.booking_code, timeline_booking_codes)
        self.assertNotContains(resp, other_booking.booking_code)
