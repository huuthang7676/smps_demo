from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from gate.models import User, VehicleBooking, YardSlot, GateLog

class Command(BaseCommand):
    help = "Tạo dữ liệu mẫu cho demo SPMS"

    def handle(self, *args, **kwargs):
        # 1. Tạo 2 tài khoản mẫu
        customer, _ = User.objects.get_or_create(
            username='khachhang1',
            defaults={'full_name': 'Công ty Logistics Hoàng Hà', 'role': 'CUSTOMER'}
        )
        customer.set_password('123456')
        customer.save()

        operator, _ = User.objects.get_or_create(
            username='congvien1',
            defaults={'full_name': 'Nguyễn Văn An (Trực cổng 01)', 'role': 'OPERATOR'}
        )
        operator.set_password('123456')
        operator.save()

        # 2. Tạo 10 ô vị trí trên bãi
        for i in range(1, 11):
            YardSlot.objects.get_or_create(slot_code=f"A-04-02-0{i}")

        # 3. Tạo 1 lịch hẹn sẵn sàng để test quét e-Gate ngay
        VehicleBooking.objects.get_or_create(
            booking_code='BK-20270501-001',
            defaults={
                'user': customer,
                'plate_number': '15C-123.45',
                'container_no': 'MSKU1234567',
                'action_type': 'DROP_OFF',
                'scheduled_time': timezone.now() + timedelta(hours=2),
                'status': 'PENDING'
            }
        )

        # 4. Tạo 2 log mẫu để Dashboard có sẵn biểu đồ đẹp
        if GateLog.objects.count() == 0:
            GateLog.objects.create(
                operator=operator, scanned_plate='15C-888.99',
                scanned_container='TEMU9876543', process_seconds=16, gate_result='APPROVED'
            )
            GateLog.objects.create(
                operator=operator, scanned_plate='16H-456.78',
                scanned_container='OOLU1122334', process_seconds=19, gate_result='APPROVED'
            )

        self.stdout.write(self.style.SUCCESS("Đã nạp dữ liệu mẫu thành công!"))