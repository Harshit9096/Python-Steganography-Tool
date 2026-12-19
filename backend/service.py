"""Coordinate carrier and envelope modules; usable without PyWebView."""
from . import image_steganography, audio_steganography, pdf_steganography
from .packet import MAX_SECRET, StegoError, make_packet, open_packet

MAX_CARRIER = 20 * 1024 * 1024
TYPES = {
    "image": (image_steganography, ".png", {".png", ".bmp"}),
    "audio": (audio_steganography, ".wav", {".wav"}),
    "pdf": (pdf_steganography, ".pdf", {".pdf"}),
}


def _module(media, data):
    if media not in TYPES:
        raise StegoError("Unknown carrier type.")
    if not data or len(data) > MAX_CARRIER:
        raise StegoError("Select a nonempty carrier of up to 20 MiB.")
    return TYPES[media][0]


def inspect(media, data):
    return _module(media, data).inspect(data)


def encode(media, carrier, kind, name, secret, password=""):
    module = _module(media, carrier)
    packet = make_packet(kind, name, secret, password)
    result = module.encode(carrier, packet)
    if len(result) > MAX_CARRIER:
        raise StegoError("Output exceeds 20 MiB and could not be re-opened by this app. Use a smaller carrier.")
    return result


def decode(media, carrier, password=""):
    return open_packet(_module(media, carrier).decode(carrier), password)
