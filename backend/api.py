"""Small JavaScript-to-Python bridge. All carrier processing stays local."""
import base64
import binascii
import os
from pathlib import Path
import tempfile
import threading
from . import service
from .packet import MAX_SECRET, StegoError, safe_name


def response_error(exc):
    if isinstance(exc, StegoError):
        return {"ok": False, "error": str(exc)}
    # Detailed exceptions are useful during development, but not displayed as HTML.
    return {"ok": False, "error": f"Operation failed ({type(exc).__name__}). Check the file and try again."}


class API:
    def __init__(self):
        self._window = None
        self._lock = threading.RLock()
        self._carrier = None
        self._secret = None
        self._result = None

    def clear(self):
        with self._lock:
            self._carrier = self._secret = self._result = None
            return {"ok": True}

    def clear_file(self, role):
        with self._lock:
            if role == "carrier":
                self._carrier = None
            elif role == "secret":
                self._secret = None
            else:
                return {"ok": False, "error": "Unknown file role."}
            self._result = None
            return {"ok": True}

    def load_file(self, role, media, name, encoded):
        """Receive a file the user picked or dropped. Base64 is transport, not encryption."""
        with self._lock:
            try:
                if role not in ("carrier", "secret"):
                    raise StegoError("Unknown file role.")
                self.clear_file(role)
                limit = service.MAX_CARRIER if role == "carrier" else MAX_SECRET
                if not isinstance(encoded, str) or len(encoded) > ((limit + 2) // 3) * 4:
                    raise StegoError(f"File exceeds the {limit // 1048576} MiB limit.")
                try:
                    raw = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise StegoError("Unable to transfer this file.") from exc
                if not raw or len(raw) > limit:
                    raise StegoError("File is empty or exceeds the size limit.")
                name = safe_name(name)
                if role == "carrier":
                    if media not in service.TYPES or Path(name).suffix.lower() not in service.TYPES[media][2]:
                        raise StegoError("Select a file in the supported format for this workspace.")
                    details = service.inspect(media, raw)
                    self._carrier = (media, name, raw)
                    return {"ok": True, "name": name, "size": len(raw), **details}
                self._secret = (name, raw)
                return {"ok": True, "name": name, "size": len(raw)}
            except Exception as exc:
                return response_error(exc)

    def process(self, media, mode, kind, text, password):
        with self._lock:
            self._result = None
            try:
                if self._carrier is None or self._carrier[0] != media:
                    raise StegoError("Select the carrier file first.")
                if not isinstance(password, str) or len(password) > 1024:
                    raise StegoError("Password is too long.")
                _, name, carrier = self._carrier
                if mode == "encode":
                    if kind == "text":
                        secret_name, secret = "", text.encode("utf-8")
                    elif kind == "file" and self._secret:
                        secret_name, secret = self._secret
                    else:
                        raise StegoError("Select a secret file first.")
                    return_data = service.encode(media, carrier, kind, secret_name, secret, password)
                    result_name = safe_name(Path(name).stem + "_stego" + service.TYPES[media][1])
                    self._result = (result_name, return_data)
                    return {"ok": True, "kind": "carrier", "name": result_name, "size": len(return_data),
                            "encrypted": bool(password)}
                if mode != "decode":
                    raise StegoError("Unknown operation.")
                payload = service.decode(media, carrier, password)
                self._result = (payload.name, payload.data)
                result = {"ok": True, "kind": payload.kind, "name": payload.name, "size": len(payload.data),
                          "encrypted": payload.encrypted}
                if payload.kind == "text":
                    result["text"] = payload.data.decode("utf-8")
                return result
            except Exception as exc:
                return response_error(exc)

    def save_result(self):
        with self._lock:
            try:
                if not self._result:
                    raise StegoError("There is no result to save.")
                if self._window is None:
                    raise StegoError("Save is available only in the desktop application.")
                import webview
                name, data = self._result
                dialog = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
                picked = self._window.create_file_dialog(dialog, save_filename=name)
                if not picked:
                    return {"ok": True, "cancelled": True}
                path = Path(picked[0] if isinstance(picked, (list, tuple)) else picked)
                # Do not silently append or change the destination chosen by the user.
                expected = Path(name).suffix.lower()
                if expected and path.suffix.lower() != expected:
                    raise StegoError(f"Choose a filename ending in {expected} to preserve the file type.")
                temp_name = None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                        temp_name = tmp.name
                        tmp.write(data)
                    os.replace(temp_name, path)
                finally:
                    if temp_name and os.path.exists(temp_name):
                        os.unlink(temp_name)
                return {"ok": True, "name": path.name}
            except Exception as exc:
                return response_error(exc)
