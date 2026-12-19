"""PDF attachment-based embedding. Attachments are visible in PDF readers."""
from io import BytesIO
from pypdf import PdfReader, PdfWriter
from .packet import MAX_PACKET, StegoError

ATTACHMENT = "steganolab-payload.bin"


def _reader(data):
    if not data.startswith(b"%PDF-"):
        raise StegoError("Select a valid PDF document.")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise StegoError("Password-protected carrier PDFs are not supported.")
        return reader
    except StegoError:
        raise
    except Exception as exc:
        raise StegoError("Cannot read this PDF document.") from exc


def inspect(data):
    reader = _reader(data)
    return {"detail": f"{len(reader.pages)} page(s) · PDF attachment", "capacity": MAX_PACKET}


def encode(data, packet):
    reader = _reader(data)
    if ATTACHMENT in reader.attachments:
        raise StegoError("This PDF already contains SteganoLab data. Use a fresh carrier.")
    writer = PdfWriter(clone_from=reader)
    writer.add_attachment(ATTACHMENT, packet)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def decode(data):
    reader = _reader(data)
    attachments = reader.attachments.get(ATTACHMENT, [])
    if not attachments:
        raise StegoError("No SteganoLab attachment was found in this PDF.")
    if len(attachments) != 1 or len(attachments[0]) > MAX_PACKET:
        raise StegoError("The PDF contains ambiguous or oversized embedded data.")
    return attachments[0]
