import io
from pathlib import Path

from PIL import Image, ImageOps

MAX_PRODUCT_IMAGE_BYTES = 400 * 1024
LOGO_PATH = Path(__file__).resolve().parents[2] / "assets" / "santa-mena-logo.jpg"


def _apply_logo_watermark(image: Image.Image) -> Image.Image:
    """Overlay a larger semi-transparent Santa Mena logo watermark centered on the image."""
    if not LOGO_PATH.is_file():
        return image

    with Image.open(LOGO_PATH) as raw_logo:
        logo = ImageOps.exif_transpose(raw_logo).convert("RGBA")

    target_width = max(140, int(image.width * 0.85))
    ratio = target_width / max(1, logo.width)
    target_height = max(1, int(logo.height * ratio))

    max_height = max(120, int(image.height * 0.85))
    if target_height > max_height:
        target_height = max_height
        target_width = max(1, int(logo.width * (target_height / max(1, logo.height))))

    logo = logo.resize((target_width, target_height), Image.Resampling.LANCZOS)

    # Make near-white background transparent and keep logo strokes semi-transparent.
    alpha = logo.convert("L").point(lambda lum: 0 if lum > 235 else 145)
    logo.putalpha(alpha)

    base = image.convert("RGBA")
    pos_x = max(0, (base.width - target_width) // 2)
    pos_y = max(0, (base.height - target_height) // 2)

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    overlay.paste(logo, (pos_x, pos_y), logo)
    return Image.alpha_composite(base, overlay).convert("RGB")


def compress_jpeg_to_max_bytes(raw_bytes: bytes, max_bytes: int = MAX_PRODUCT_IMAGE_BYTES) -> bytes:
    """Validate JPEG magic bytes, apply logo watermark, and compress/resize until <= max_bytes."""
    if not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("La imagen debe ser un archivo JPG/JPEG válido")

    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        img = _apply_logo_watermark(img)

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
