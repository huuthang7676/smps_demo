from io import StringIO

from django.core.management import call_command
from django.db.models import Avg
from django.test import TestCase
from django.urls import reverse

from gate.management.commands.seed_data import iso6346_check_digit
from gate.models import GateLog, User, VehicleBooking, YardSlot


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
