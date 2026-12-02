import base64
import io
import random
import unittest
import uuid
from decimal import Decimal

from PIL import Image
from pydantic import ValidationError

from app.schemas.dto import ProductInput
from app.services.images import MAX_PRODUCT_IMAGE_BYTES, compress_jpeg_to_max_bytes


def _make_large_jpeg(width: int = 1600, height: int = 1600) -> bytes:
    """Create a noisy high-entropy JPEG larger than 400 KB."""
    rng = random.Random(42)
    raw_pixels = bytes(rng.randrange(256) for _ in range(width * height * 3))
    img = Image.frombytes("RGB", (width, height), raw_pixels)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


class TestImageOptimization(unittest.TestCase):
    def test_compress_jpeg_reduces_large_image_below_400kb(self) -> None:
        large_jpeg = _make_large_jpeg()
        self.assertGreater(len(large_jpeg), MAX_PRODUCT_IMAGE_BYTES)

        compressed = compress_jpeg_to_max_bytes(large_jpeg, MAX_PRODUCT_IMAGE_BYTES)
        self.assertLessEqual(len(compressed), MAX_PRODUCT_IMAGE_BYTES)
        self.assertTrue(compressed.startswith(b"\xff\xd8\xff"))

    def test_compress_jpeg_applies_watermark_even_for_small_image(self) -> None:
        white_img = Image.new("RGB", (400, 400), (255, 255, 255))
        buf = io.BytesIO()
        white_img.save(buf, format="JPEG", quality=95)
        small_jpeg = buf.getvalue()
        self.assertLessEqual(len(small_jpeg), MAX_PRODUCT_IMAGE_BYTES)

        processed = compress_jpeg_to_max_bytes(small_jpeg, MAX_PRODUCT_IMAGE_BYTES)
        self.assertLessEqual(len(processed), MAX_PRODUCT_IMAGE_BYTES)
        with Image.open(io.BytesIO(processed)) as result_img:
            extrema = result_img.convert("L").getextrema()
            self.assertLess(extrema[0], 250)

    def test_compress_jpeg_rejects_non_jpeg_bytes(self) -> None:
        with self.assertRaises(ValueError):
            compress_jpeg_to_max_bytes(b"\x89PNG\r\n\x1a\nfake", MAX_PRODUCT_IMAGE_BYTES)

    def test_product_input_rejects_image_over_400kb(self) -> None:
        oversized = b"\xff\xd8\xff" + b"a" * (MAX_PRODUCT_IMAGE_BYTES + 1)
        encoded = base64.b64encode(oversized).decode("ascii")
        with self.assertRaises(ValidationError):
            ProductInput(
                categoria_id=uuid.uuid4(),
                nombre="Producto Test",
                precio=Decimal("1000.00"),
                cantidad=Decimal("1.0"),
                imagen_url=encoded,
            )


if __name__ == "__main__":
    unittest.main()
