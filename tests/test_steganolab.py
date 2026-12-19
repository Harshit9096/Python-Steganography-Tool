"""Run: python -m unittest discover -s tests -v"""
import base64
from io import BytesIO
import unittest
import tempfile
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import wave
from PIL import Image
from pypdf import PdfReader, PdfWriter

from backend import service
from backend.api import API
from backend.packet import HEADER, StegoError, make_packet, open_packet, packet_length


def image(mode="RGB", fmt="PNG"):
    stream = BytesIO()
    color = (100, 155, 200, 127) if mode == "RGBA" else (100, 155, 200)
    Image.new(mode, (160, 100), color).save(stream, format=fmt)
    return stream.getvalue()


def audio(width=2, channels=2):
    stream = BytesIO()
    with wave.open(stream, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(8000)
        w.writeframes(bytes([120, 1, 2, 3][:width]) * 8192 * channels)
    return stream.getvalue()


def pdf():
    stream = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=400, height=600)
    writer.add_metadata({"/Title": "Carrier document"})
    writer.add_attachment("existing.txt", b"Keep me")
    writer.write(stream)
    return stream.getvalue()


class SteganoTests(unittest.TestCase):
    def test_text_all_carriers(self):
        for media, carrier in [("image", image()), ("image", image(fmt="BMP")),
                               ("audio", audio()), ("pdf", pdf())]:
            with self.subTest(media=media):
                secret = "Hello, नमस्ते 🌍".encode()
                encoded = service.encode(media, carrier, "text", "", secret)
                result = service.decode(media, encoded)
                self.assertEqual((result.kind, result.data), ("text", secret))
                self.assertFalse(result.encrypted)

    def test_encrypted_files_all_carriers(self):
        for media, carrier in [("image", image()), ("audio", audio()), ("pdf", pdf())]:
            with self.subTest(media=media):
                secret = bytes(range(256)) * 2
                encoded = service.encode(media, carrier, "file", "sample.bin", secret, "strong test password")
                result = service.decode(media, encoded, "strong test password")
                self.assertEqual((result.kind, result.name, result.data), ("file", "sample.bin", secret))
                self.assertTrue(result.encrypted)
                with self.assertRaisesRegex(StegoError, "Incorrect password"):
                    service.decode(media, encoded, "wrong")

    def test_password_required(self):
        with self.assertRaisesRegex(StegoError, "encrypted"):
            open_packet(make_packet("text", "", b"test", "pw"))

    def test_random_salt_and_nonce(self):
        self.assertNotEqual(make_packet("text", "", b"test", "pw"), make_packet("text", "", b"test", "pw"))

    def test_corruption_detected(self):
        packet = bytearray(make_packet("file", "test.bin", b"hello"))
        packet[-1] ^= 1
        with self.assertRaisesRegex(StegoError, "integrity"):
            open_packet(bytes(packet))

    def test_truncated_packet(self):
        with self.assertRaisesRegex(StegoError, "incomplete"):
            open_packet(make_packet("text", "", b"hello")[:-1])

    def test_malformed_header(self):
        with self.assertRaises(StegoError):
            packet_length(b"\0" * HEADER.size)

    def test_unencoded_carriers(self):
        for media, carrier in [("image", image()), ("audio", audio()), ("pdf", pdf())]:
            with self.subTest(media=media), self.assertRaisesRegex(StegoError, "No SteganoLab"):
                service.decode(media, carrier)

    def test_capacity(self):
        carrier = image()
        capacity = service.inspect("image", carrier)["capacity"]
        with self.assertRaisesRegex(StegoError, "Not enough capacity"):
            service.encode("image", carrier, "text", "", b"x" * capacity)

    def test_alpha_and_pixels(self):
        original = image("RGBA")
        out = service.encode("image", original, "text", "", b"hello")
        before = Image.open(BytesIO(original)).tobytes()
        after = Image.open(BytesIO(out)).tobytes()
        self.assertEqual(before[3::4], after[3::4])
        self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(before, after)))

    def test_pcm_variants(self):
        for width in (1, 2, 3, 4):
            with self.subTest(width=width):
                original = audio(width, channels=1)
                out = service.encode("audio", original, "text", "", b"hello")
                self.assertEqual(service.decode("audio", out).data, b"hello")
                with wave.open(BytesIO(original), "rb") as a, wave.open(BytesIO(out), "rb") as b:
                    self.assertEqual(a.getparams(), b.getparams())
                    aa, bb = a.readframes(a.getnframes()), b.readframes(b.getnframes())
                    for i in range(len(aa)):
                        if i % width:
                            self.assertEqual(aa[i], bb[i])
                        else:
                            self.assertLessEqual(abs(aa[i] - bb[i]), 1)

    def test_pdf_preservation(self):
        out = service.encode("pdf", pdf(), "text", "", b"hello")
        reader = PdfReader(BytesIO(out))
        self.assertEqual(len(reader.pages), 1)
        self.assertEqual(reader.metadata.title, "Carrier document")
        self.assertEqual(reader.attachments["existing.txt"], [b"Keep me"])
        with self.assertRaisesRegex(StegoError, "already contains"):
            service.encode("pdf", out, "text", "", b"again")

    def test_invalid_inputs(self):
        for media in ("image", "audio", "pdf"):
            with self.subTest(media=media), self.assertRaises(StegoError):
                service.inspect(media, b"garbage")

    def test_empty_secret(self):
        with self.assertRaisesRegex(StegoError, "empty"):
            make_packet("text", "", b"")

    def test_secret_name_sanitized(self):
        payload = open_packet(make_packet("file", "../../CON.txt", b"test"))
        self.assertEqual(payload.name, "_CON.txt")

    def test_bridge_roundtrip(self):
        api = API()
        carrier = base64.b64encode(image()).decode()
        loaded = api.load_file("carrier", "image", "source.png", carrier)
        self.assertTrue(loaded["ok"])
        result = api.process("image", "encode", "text", "hi!", "")
        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "source_stego.png")
        data = api._result[1]
        api.clear()
        self.assertTrue(api.load_file("carrier", "image", "source_stego.png", base64.b64encode(data).decode())["ok"])
        result = api.process("image", "decode", "text", "", "")
        self.assertEqual(result["text"], "hi!")
        self.assertTrue(api.clear_file("carrier")["ok"])
        self.assertFalse(api.process("image", "decode", "text", "", "")["ok"])

    def test_bridge_save_with_simulated_dialog(self):
        api = API()
        self.assertTrue(api.load_file("carrier", "image", "cover.png", base64.b64encode(image()).decode())["ok"])
        self.assertTrue(api.process("image", "encode", "text", "save test", "")["ok"])
        fake_webview = SimpleNamespace(FileDialog=SimpleNamespace(SAVE=1))
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {"webview": fake_webview}):
            target = Path(directory) / "output.png"
            api._window = SimpleNamespace(create_file_dialog=lambda *a, **kw: str(target))
            self.assertTrue(api.save_result()["ok"])
            self.assertEqual(service.decode("image", target.read_bytes()).data, b"save test")
            api._window = SimpleNamespace(create_file_dialog=lambda *a, **kw: None)
            self.assertTrue(api.save_result()["cancelled"])

    def test_bridge_wrong_type_clears_old_carrier(self):
        api = API()
        api.load_file("carrier", "image", "source.png", base64.b64encode(image()).decode())
        self.assertFalse(api.load_file("carrier", "image", "bad.wav", "aGk=")["ok"])
        self.assertFalse(api.process("image", "encode", "text", "hi", "")["ok"])


if __name__ == "__main__":
    unittest.main()
