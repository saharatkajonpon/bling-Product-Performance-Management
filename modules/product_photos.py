"""รูปสินค้าที่เพิ่มจากแอป เก็บบนเครื่องแยกตามโหมด."""
import base64
import hashlib
import io
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from modules.settings import path

MAX_BYTES = 5 * 1024 * 1024


def _jpeg(image, size):
    image.thumbnail((size, size))
    result = io.BytesIO()
    image.save(result, format="JPEG", quality=84, optimize=True)
    return result.getvalue()


def prepare(content):
    """แปลงรูปเป็น JPEG ขนาดเหมาะกับแอป พร้อมตัดข้อมูลกำกับไฟล์ต้นฉบับ."""
    from PIL import Image, ImageOps

    if not content or len(content) > MAX_BYTES:
        raise ValueError("เลือกไฟล์รูปขนาดไม่เกิน 5 MB")
    try:
        with Image.open(io.BytesIO(content)) as source:
            if source.format not in ("JPEG", "PNG", "WEBP") or source.width * source.height > 20_000_000:
                raise ValueError
            fixed = ImageOps.exif_transpose(source).convert("RGBA")
            fixed.thumbnail((720, 720))
            background = Image.new("RGB", fixed.size, "white")
            background.paste(fixed, mask=fixed.getchannel("A"))
            return _jpeg(background, 720)
    except (OSError, ValueError, Image.DecompressionBombError) as ex:
        raise ValueError("เปิดรูปไม่ได้ กรุณาใช้ JPG, PNG หรือ WebP ไม่เกิน 20 ล้านพิกเซล") from ex


def data_uri(content):
    return "data:image/jpeg;base64," + base64.b64encode(content).decode("ascii")


def _photo_path(pid, real):
    name = hashlib.sha256(str(pid).encode("utf-8")).hexdigest() + ".jpg"
    return Path(path("data", "local_product_photos", "real" if real else "demo", name))


@lru_cache(maxsize=512)
def source(pid, real, size):
    try:
        content = _photo_path(pid, real).read_bytes()
    except OSError:
        return None
    if size <= 120:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as image:
            content = _jpeg(image, 144)
    return data_uri(content)


def stage(pid, real, content):
    """เขียนรูปให้พร้อมก่อนบันทึกสินค้า ส่งคืนไฟล์ชั่วคราวกับปลายทาง."""
    dest = _photo_path(pid, real)
    dest.parent.mkdir(parents=True, exist_ok=True)
    filename = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".tmp", delete=False) as temporary:
            filename = Path(temporary.name)
            temporary.write(content)
    except OSError:
        if filename is not None:
            filename.unlink(missing_ok=True)
        raise
    return filename, dest


def publish(staged):
    temporary, dest = staged
    os.replace(temporary, dest)
    source.cache_clear()
