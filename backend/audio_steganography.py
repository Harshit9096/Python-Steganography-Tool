"""Modify the least significant bit of each little-endian PCM WAV sample."""
import wave
from io import BytesIO
from . import lsb
from .packet import StegoError


def _load(data):
    try:
        with wave.open(BytesIO(data), "rb") as w:
            params = w.getparams()
            if params.comptype != "NONE" or params.sampwidth not in (1, 2, 3, 4):
                raise StegoError("Only uncompressed 8/16/24/32-bit PCM WAV is supported.")
            expected = params.nframes * params.nchannels * params.sampwidth
            if expected > len(data):
                raise StegoError("WAV sample data appears incomplete.")
            frames = w.readframes(params.nframes)
            if len(frames) != expected:
                raise StegoError("WAV sample data is truncated.")
            return params, frames
    except (wave.Error, EOFError, OSError, ValueError) as exc:
        if isinstance(exc, StegoError):
            raise
        raise StegoError("Cannot read this PCM WAV file.") from exc


def inspect(data):
    p, raw = _load(data)
    return {"detail": f"{p.nframes / p.framerate:.2f} s · {p.framerate:,} Hz · {p.sampwidth * 8}-bit · {p.nchannels} ch", "capacity": len(raw) // p.sampwidth // 8}


def encode(data, packet):
    p, frames = _load(data)
    raw = bytearray(frames)
    lsb.embed(raw, len(raw) // p.sampwidth, lambda i: i * p.sampwidth, packet)
    output = BytesIO()
    with wave.open(output, "wb") as w:
        w.setparams(p)
        w.writeframes(raw)
    return output.getvalue()


def decode(data):
    p, raw = _load(data)
    return lsb.extract(raw, len(raw) // p.sampwidth, lambda i: i * p.sampwidth)
