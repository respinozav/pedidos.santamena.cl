import io

from PIL import Image, ImageOps

MAX_PRODUCT_IMAGE_BYTES = 400 * 1024


def compress_jpeg_to_max_bytes(raw_bytes: bytes, max_bytes: int = MAX_PRODUCT_IMAGE_BYTES) -> bytes:
    """Validate JPEG magic bytes and compress/resize with Pillow until <= max_bytes."""
    if not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("La imagen debe ser un archivo JPG/JPEG válido")

    if len(raw_bytes) <= max_bytes:
        return raw_bytes

    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        current = img
        for _ in range(8):
            for quality in (85, 76, 68, 58, 48, 38):
                buffer = io.BytesIO()
                current.save(buffer, format="JPEG", quality=quality, optimize=True)
                data = buffer.getvalue()
                if len(data) <= max_bytes:
                    return data

            new_width = max(1, int(current.width * 0.8))
            new_height = max(1, int(current.height * 0.8))
            if new_width == current.width and new_height == current.height:
                break
            current = current.resize((new_width, new_height), Image.Resampling.LANCZOS)

    raise ValueError("No fue posible reducir la imagen por debajo de 400 KB")
