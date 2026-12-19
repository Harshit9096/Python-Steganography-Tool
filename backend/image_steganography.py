"""RGB-channel LSB steganography. Always export a lossless PNG."""
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from . import lsb
from .packet import StegoError

MAX_PIXELS = 12_000_000


def _load(data):
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in {"PNG", "BMP"}:
                raise StegoError("Select a PNG or BMP image.")
            if source.width * source.height > MAX_PIXELS:
                raise StegoError("Image exceeds 12 megapixels.")
            if getattr(source, "n_frames", 1) != 1:
                raise StegoError("Animated images are not supported.")
            alpha = "A" in source.getbands() or "transparency" in source.info
            return source.convert("RGBA" if alpha else "RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise StegoError("Cannot read this PNG or BMP image.") from exc


def inspect(data):
    img = _load(data)
    return {"detail": f"{img.width} × {img.height} px · {img.mode}", "capacity": img.width * img.height * 3 // 8}


def _position(img):
    # Skip alpha, if present.
    return (lambda i: i + i // 3) if img.mode == "RGBA" else (lambda i: i)


def encode(data, packet):
    img = _load(data)
    raw = bytearray(img.tobytes())
    lsb.embed(raw, img.width * img.height * 3, _position(img), packet)
    output = BytesIO()
    Image.frombytes(img.mode, img.size, bytes(raw)).save(output, format="PNG")
    return output.getvalue()


def decode(data):
    img = _load(data)
    return lsb.extract(img.tobytes(), img.width * img.height * 3, _position(img))
