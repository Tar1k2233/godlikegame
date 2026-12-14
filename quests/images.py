from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 50_000_000


class BadImage(Exception):
    pass


def normalize_photo(uploaded, max_side: int = 1600, quality: int = 82) -> ContentFile:
    """Перевіряє, що це справді фото, повертає за EXIF, зменшує і зберігає як JPEG без метаданих (GPS тощо)."""
    try:
        img = Image.open(uploaded)
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise BadImage() from e
    img.thumbnail((max_side, max_side))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return ContentFile(buf.getvalue(), name="photo.jpg")
