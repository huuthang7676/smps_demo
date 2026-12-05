from django.db import models
from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    ROLE_CHOICES = (
        ('CUSTOMER', 'Khách hàng / Chủ hàng'),
        ('OPERATOR', 'Nhân viên cổng (e-Gate)'),
    )
    full_name = models.CharField(max_length=100, verbose_name="Họ tên / Doanh nghiệp")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='CUSTOMER')

    class Meta:
        db_table = 'users'


class VehicleBooking(models.Model):
    ACTION_CHOICES = (
        ('DROP_OFF', 'Hạ container vào bãi'),
        ('PICK_UP', 'Lấy container khỏi bãi'),
    )
    STATUS_CHOICES = (
        ('PENDING', 'Chờ qua cổng'),
        ('COMPLETED', 'Đã hoàn thành'),
        ('REJECTED', 'Bị từ chối'),
    )
    booking_code = models.CharField(max_length=25, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bookings')
    plate_number = models.CharField(max_length=20)
    container_no = models.CharField(max_length=20)
    action_type = models.CharField(max_length=20, choices=ACTION_CHOICES)
    scheduled_time = models.DateTimeField()
    yard_location = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')

    class Meta:
        db_table = 'vehicle_bookings'
        ordering = ['-id']


class GateLog(models.Model):
    RESULT_CHOICES = (
        ('APPROVED', 'Mở Barrier'),
        ('REJECTED', 'Từ chối'),
    )
    booking = models.ForeignKey(VehicleBooking, on_delete=models.SET_NULL, null=True, blank=True)
    operator = models.ForeignKey(User, on_delete=models.CASCADE)
    scanned_plate = models.CharField(max_length=20)
    scanned_container = models.CharField(max_length=20)
    process_seconds = models.IntegerField()
    gate_result = models.CharField(max_length=20, choices=RESULT_CHOICES)
    reject_reason = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'gate_logs'
        ordering = ['-created_at']


class YardSlot(models.Model):
    slot_code = models.CharField(max_length=30, unique=True)
    container_no = models.CharField(max_length=20, null=True, blank=True)
    is_occupied = models.BooleanField(default=False)

    class Meta:
        db_table = 'yard_slots'