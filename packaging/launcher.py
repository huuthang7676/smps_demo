import os
import socket
import sys
import threading
import traceback
import webbrowser
from pathlib import Path


def _configure_utf8_streams() -> None:
    """Ensure stdout/stderr handle Vietnamese UTF-8 characters safely on Windows."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _find_free_port(host: str, start_port: int, max_offset: int = 20) -> int:
    """Find the first available TCP port on host starting from start_port."""
    for port in range(start_port, start_port + max_offset + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(
        f"Khong tim thay cong trong trong khoang {start_port}-{start_port + max_offset}."
    )


def main() -> int:
    _configure_utf8_streams()

    base_dir = Path(__file__).resolve().parent
    if str(base_dir) not in sys.path:
        sys.path.insert(0, str(base_dir))
    os.chdir(base_dir)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "spms_demo.settings")

    import django
    from django.contrib.auth import get_user_model
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    import waitress
    from whitenoise import WhiteNoise

    django.setup()

    # Ensure database schema and sample data exist if DB is empty/new
    call_command("migrate", verbosity=0)
    user_model = get_user_model()
    if not user_model.objects.exists():
        print("Đang khởi tạo dữ liệu mẫu lần đầu...")
        call_command("seed_data")

    host = "127.0.0.1"
    start_port = int(os.environ.get("SPMS_PORT", "8000"))
    port = _find_free_port(host, start_port)
    url = f"http://{host}:{port}/login/"

    application = get_wsgi_application()
    staticfiles_dir = base_dir / "staticfiles"
    if staticfiles_dir.is_dir():
        application = WhiteNoise(
            application, root=str(staticfiles_dir), prefix="static/"
        )
    else:
        application = StaticFilesHandler(application)

    if os.environ.get("SPMS_NO_BROWSER") != "1":
        timer = threading.Timer(1.0, lambda: webbrowser.open(url))
        timer.daemon = True
        timer.start()

    print("=" * 64)
    print("  SPMS — HỆ THỐNG QUẢN LÝ CẢNG BIỂN THÔNG MINH (PORTABLE)")
    print("=" * 64)
    print(f"  Địa chỉ truy cập : {url}")
    print("  Tài khoản mẫu    :")
    print("    - Khách hàng   : khachhang1 / 123456")
    print("    - Nhân viên    : congvien1  / 123456")
    print("-" * 64)
    print("  [LƯU Ý] Giữ cửa sổ này mở trong suốt quá trình sử dụng.")
    print("  Nhấn Ctrl + C hoặc đóng cửa sổ này để dừng hệ thống.")
    print("=" * 64)

    try:
        waitress.serve(application, host=host, port=port, threads=6, _quiet=True)
    except KeyboardInterrupt:
        print("\nĐã dừng hệ thống SPMS.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nĐã dừng hệ thống SPMS.")
        sys.exit(0)
    except Exception:
        traceback.print_exc()
        if os.environ.get("SPMS_NO_PAUSE") != "1":
            try:
                input("\nNhấn Enter để đóng cửa sổ...")
            except EOFError:
                pass
        sys.exit(1)
