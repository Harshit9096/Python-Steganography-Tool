"""One least-significant bit per eligible byte; MSB-first packet bit order."""
from .packet import HEADER, StegoError, packet_length


def embed(raw: bytearray, slots: int, position, packet: bytes) -> None:
    if len(packet) * 8 > slots:
        raise StegoError(f"Not enough capacity: needs {len(packet):,} packet bytes; available {slots // 8:,}.")
    bit_index = 0
    for value in packet:
        for shift in range(7, -1, -1):
            p = position(bit_index)
            raw[p] = (raw[p] & 0xFE) | ((value >> shift) & 1)
            bit_index += 1


def extract(raw: bytes, slots: int, position) -> bytes:
    def read_bytes(start, length):
        result = bytearray(length)
        for i in range(length):
            value = 0
            for j in range(8):
                value = (value << 1) | (raw[position((start + i) * 8 + j)] & 1)
            result[i] = value
        return bytes(result)

    if slots < HEADER.size * 8:
        raise StegoError("Carrier is too small to contain embedded data.")
    header = read_bytes(0, HEADER.size)
    length = packet_length(header)
    if length * 8 > slots:
        raise StegoError("Embedded data is incomplete or the carrier has been altered.")
    return header + read_bytes(HEADER.size, length - HEADER.size)
