"""Generate harmless local test carriers in the samples folder."""
from pathlib import Path
import math
import struct
import wave
from PIL import Image
from pypdf import PdfWriter

output = Path(__file__).resolve().parent / "samples"
output.mkdir(exist_ok=True)

# Original synthetic RGB gradient; no external assets needed.
width, height = 640, 400
rgb = bytearray()
for y in range(height):
    for x in range(width):
        rgb.extend((30 + x * 150 // width, 50 + y * 140 // height, 145 + x * 70 // width))
Image.frombytes("RGB", (width, height), bytes(rgb)).save(output / "cover.png")

rate = 44100
with wave.open(str(output / "cover.wav"), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * 440 * i / rate)))
                           for i in range(rate * 3)))

writer = PdfWriter()
writer.add_blank_page(width=595, height=842)
writer.add_metadata({"/Title": "SteganoLab sample carrier"})
writer.write(output / "cover.pdf")
(output / "secret.txt").write_text("Hello from SteganoLab!", encoding="utf-8")
print("Sample carriers generated in", output)
