import os
import re
import time

class OCRService:
    @staticmethod
    def extract_plate_and_container(image_file, manual_plate="", manual_container=""):
        """
        Mô phỏng AI OCR đọc biển số xe & mã container từ ảnh camera cổng.
        Quy ước tên file mẫu: <BIEN_SO>_<MA_CONT>.jpg (VD: 15C-123.45_MSKU1234567.jpg)
        """
        time.sleep(0.8)  # Giả lập độ trễ xử lý mô hình AI

        # Nếu nhân viên nhập tay bổ sung (Luồng ngoại lệ 3a)
        if manual_plate.strip() and manual_container.strip():
            return {
                "plate": manual_plate.strip().upper(),
                "container_no": manual_container.strip().upper(),
                "source": "Nhập tay đối soát (Manual Override)"
            }

        if image_file:
            filename = os.path.splitext(image_file.name)[0]
            if "_" in filename:
                parts = filename.split("_", 1)
                plate = parts[0].strip().upper()
                cont = re.sub(r'[^A-Z0-9]', '', parts[1].upper())
                return {
                    "plate": plate,
                    "container_no": cont,
                    "source": "AI Camera OCR tự động"
                }

        return {
            "plate": "UNKNOWN",
            "container_no": "UNKNOWN",
            "source": "Không nhận diện được ký tự"
        }