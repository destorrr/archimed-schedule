"""Decode, bound and re-encode uploaded raster images as PNG."""
from io import BytesIO
from PIL import Image, UnidentifiedImageError

MAX_BYTES=2*1024*1024
MAX_PIXELS=4_000_000

def sanitize_logo(raw):
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError("Размер логотипа: до 2 МБ")
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ("PNG","JPEG") or image.width*image.height>MAX_PIXELS or getattr(image,"n_frames",1)!=1:
                raise ValueError("Допустимы PNG/JPEG до 4 мегапикселей")
            image.load()
            image.thumbnail((600,300))
            out=BytesIO()
            image.convert("RGBA").save(out,format="PNG")
            return out.getvalue()
    except (OSError,UnidentifiedImageError,Image.DecompressionBombError):
        raise ValueError("Некорректное изображение") from None
