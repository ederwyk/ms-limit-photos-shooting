"""Gera 1000 arquivos JPG de teste com metadados EXIF na pasta 'test'."""

import os
import random
from datetime import datetime, timedelta
from PIL import Image
import piexif

OUTPUT_DIR = "test"
TOTAL_FILES = 1000
MIN_PER_SECOND = 5
MAX_PER_SECOND = 20


def create_test_image(filepath, dt_str):
    """Cria uma imagem 1x1 com DateTimeOriginal definido."""
    img = Image.new("RGB", (1, 1), color=(0, 0, 0))
    exif_dict = {"Exif": {}, "0th": {}, "1st": {}, "GPS": {}}
    encoded = dt_str.encode("ascii")
    exif_dict["Exif"][piexif.ExifIFD.DateTimeOriginal] = encoded
    exif_dict["Exif"][piexif.ExifIFD.DateTimeDigitized] = encoded
    exif_dict["0th"][piexif.ImageIFD.DateTime] = encoded
    exif_bytes = piexif.dump(exif_dict)
    img.save(filepath, "JPEG", exif=exif_bytes)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    base_dt = datetime(2025, 6, 15, 10, 0, 0)
    file_index = 0
    remaining = TOTAL_FILES

    while remaining > 0:
        # Quantidade de fotos neste segundo (5 a 20)
        count = min(random.randint(MIN_PER_SECOND, MAX_PER_SECOND), remaining)
        dt_str = base_dt.strftime("%Y:%m:%d %H:%M:%S")

        for _ in range(count):
            file_index += 1
            filename = f"IMG_{file_index:04d}.jpg"
            filepath = os.path.join(OUTPUT_DIR, filename)
            create_test_image(filepath, dt_str)

        remaining -= count
        base_dt += timedelta(seconds=1)

    print(f"{file_index} arquivos criados em '{OUTPUT_DIR}/'")


if __name__ == "__main__":
    main()
