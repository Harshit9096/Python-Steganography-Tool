"""Binary envelope shared by the image, WAV and PDF carriers."""
import hashlib
import hmac
import os
import struct
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

MAGIC = b"STGLAB01"
HEADER = struct.Struct(">8sIB")   # magic, body length, encryption flag
MAX_SECRET = 4 * 1024 * 1024
MAX_NAME = 255
MAX_PACKET = MAX_SECRET + 1024
ITERATIONS = 600_000


class StegoError(ValueError):
    """A friendly, actionable error to display in the UI."""


@dataclass(frozen=True)
class Payload:
    kind: str
    name: str
    data: bytes
    encrypted: bool = False


def safe_name(name: str) -> str:
    # Names in a packet are suggestions, never destination paths.
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if ord(c) >= 32 and c not in '<>:"|?*')
    name = name.strip(" .") or "extracted.bin"
    if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        name = "_" + name
    while len(name.encode("utf-8")) > MAX_NAME:
        name = name[:-1]
    return name


def _key(password: str, salt: bytes) -> bytes:
    if not password or len(password) > 1024:
        raise StegoError("Enter a password (1–1024 characters).")
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS
    ).derive(password.encode("utf-8"))


def make_packet(kind: str, name: str, data: bytes, password: str = "") -> bytes:
    if kind not in ("text", "file"):
        raise StegoError("Unknown payload type.")
    if not data:
        raise StegoError("The secret is empty.")
    if len(data) > MAX_SECRET:
        raise StegoError("Secret exceeds the 4 MiB limit.")
    if kind == "text":
        data.decode("utf-8")
        filename = b""
    else:
        filename = safe_name(name).encode("utf-8")
    plain = struct.pack(">BH", int(kind == "file"), len(filename)) + filename + data
    if password:
        salt, nonce = os.urandom(16), os.urandom(12)
        flag = 1
        length = len(plain) + 16 + 12 + 16
        header = HEADER.pack(MAGIC, length, flag)
        body = salt + nonce + AESGCM(_key(password, salt)).encrypt(nonce, plain, header)
    else:
        header = HEADER.pack(MAGIC, len(plain) + 32, 0)
        body = plain + hashlib.sha256(header + plain).digest()
    return header + body


def packet_length(header: bytes) -> int:
    if len(header) != HEADER.size:
        raise StegoError("This carrier is too small to contain SteganoLab data.")
    magic, body_size, flag = HEADER.unpack(header)
    if magic != MAGIC:
        raise StegoError("No SteganoLab data was found in this file.")
    if flag not in (0, 1) or body_size < (48 if flag else 36) or body_size + HEADER.size > MAX_PACKET:
        raise StegoError("The embedded data header is invalid or damaged.")
    return HEADER.size + body_size


def open_packet(packet: bytes, password: str = "") -> Payload:
    header = packet[:HEADER.size]
    if packet_length(header) != len(packet):
        raise StegoError("The embedded data is incomplete or corrupted.")
    _, _, flag = HEADER.unpack(header)
    body = packet[HEADER.size:]
    if flag:
        if not password:
            raise StegoError("This data is encrypted. Enter its password and try again.")
        salt, nonce, ciphertext = body[:16], body[16:28], body[28:]
        try:
            plain = AESGCM(_key(password, salt)).decrypt(nonce, ciphertext, header)
        except InvalidTag as exc:
            raise StegoError("Incorrect password or damaged encrypted data.") from exc
    else:
        plain, digest = body[:-32], body[-32:]
        if not hmac.compare_digest(digest, hashlib.sha256(header + plain).digest()):
            raise StegoError("The embedded data failed its integrity check.")
    if len(plain) < 4:
        raise StegoError("Invalid embedded payload.")
    kind, n = struct.unpack(">BH", plain[:3])
    if kind not in (0, 1) or n > MAX_NAME or (kind == 0 and n != 0) or n >= len(plain) - 3:
        raise StegoError("Invalid embedded payload metadata.")
    try:
        name = safe_name(plain[3:3+n].decode("utf-8")) if kind else "secret.txt"
        data = plain[3+n:]
        if kind == 0:
            data.decode("utf-8")
    except UnicodeError as exc:
        raise StegoError("Invalid UTF-8 in embedded data.") from exc
    if len(data) > MAX_SECRET:
        raise StegoError("Embedded secret exceeds the 4 MiB limit.")
    return Payload("file" if kind else "text", name, data, bool(flag))
