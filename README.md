# SteganoLab — Python + PyWebView desktop application

A small offline educational steganography utility with a dark/light desktop interface.
It hides UTF-8 messages or arbitrary files in supported image and audio carriers, or embeds them as a named PDF attachment. The same app extracts data from files it creates.

## 1. Requirements and first run (Windows)

- Windows 10/11, Python 3.10 or newer (Python 3.11/3.12 recommended).
- Microsoft Edge WebView2 Runtime for the modern Windows renderer. On many Windows installations it is already present. If not, get the Evergreen runtime from Microsoft's official site and install it.
- Internet access is normally necessary to install Python dependencies **once**. The app itself makes no external network requests; once installed it works offline.

Extract the entire ZIP. Open its `SteganoLab` folder in VS Code. Open a terminal in that folder.

### PowerShell (recommended; no activation needed)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

If the `py` launcher is unavailable, replace the first line with `python -m venv .venv`.

On subsequent runs, only the last command is required. Alternatively, double-click `run.bat`, which creates the virtual environment and installs dependencies when needed.

Do not open `frontend/index.html` by double-clicking it and do not use VS Code Live Server for the full application. They can display the frontend, but only `main.py` starts the PyWebView bridge and Python backend.

### Package installation explained

| Package | Role |
|---|---|
| pywebview | Opens an operating-system desktop window and exposes Python methods to JavaScript. |
| Pillow | Reads PNG/BMP pixels and saves a lossless PNG. |
| pypdf | Reads and clones PDF documents and adds/extracts attachments. |
| cryptography | Derives an encryption key and performs authenticated AES-GCM encryption. |
| wave, struct, hashlib, base64, pathlib | Standard Python library; no separate installation required. |

## 2. Use the application

1. Run the app and choose **Image**, **Audio**, or **PDF** from the sidebar.
2. Select **Encode**.
3. Select or drop a carrier file. Use the included sample files in `samples/` to try the tool immediately.
4. Choose **Text message** and enter some text, or choose **File** and select a nonempty file.
5. Optionally enable **Password protection** and enter the same password twice.
6. Select **Encode file**. The app checks available capacity and generates the new carrier in memory.
7. Select **Save file**. The operating system's save dialog opens. Choose a new destination; keep the original input.
8. Switch to **Decode** in the same workspace, select the encoded file and enter the original password if needed.
9. Select **Extract secret**. Copy or save decoded text, or save the recovered file. Extracted files are never opened or executed by this app.

## 3. Project structure

```text
SteganoLab/
├── main.py                       # Application entry point
├── run.bat                       # Windows setup/launch helper
├── requirements.txt              # External Python dependencies
├── create_samples.py             # Recreate the included test carriers
├── frontend/
│   ├── index.html                # Page layout and controls
│   ├── style.css                 # Theme, layout, responsive styles
│   └── script.js                 # UI state, events, bridge calls
├── backend/
│   ├── __init__.py
│   ├── api.py                    # Methods exposed to JavaScript
│   ├── service.py                # Media selection and orchestration
│   ├── packet.py                 # Binary format, checksum and encryption
│   ├── lsb.py                    # Generic bit-level encoder/decoder
│   ├── image_steganography.py    # RGB LSB implementation
│   ├── audio_steganography.py    # PCM WAV LSB implementation
│   └── pdf_steganography.py      # PDF attachment implementation
├── samples/                      # Example image, audio, PDF and text
├── tests/
│   └── test_steganolab.py        # Python automated tests
├── .gitignore
└── README.md
```

## 4. Step-by-step code explanation

### Step 1 — Start the application: main.py

Python imports the PyWebView library as `webview`, creates an `API` instance and passes it to `webview.create_window()`:

```python
api = API()
window = webview.create_window(
    "SteganoLab",
    "frontend/index.html",
    js_api=api
)
webview.start()
```

This simplified excerpt shows the essential integration. The actual file also sets the window size, resource path and private mode. The local HTML file acts as the frontend. PyWebView uses the operating system's web renderer and makes the methods in the API instance available to JavaScript.

There is no Flask/Django server to maintain, no Node.js backend and no database. PyWebView can use a local internal server to deliver static frontend resources; the project does not require an external server.

### Step 2 — Create the frontend: index.html

The HTML defines a sidebar, workspace header, operation buttons, carrier selection, secret data selection, password input and result panel.

For example, an HTML file input opens the operating system's file chooser:

```html
<input id="carrier-input" type="file" accept=".png,.bmp" hidden>
<button id="browse-carrier">Choose file</button>
```

JavaScript connects the button to the file input. The `accept` attribute guides the picker but is not security validation: Python checks the actual carrier format separately.

### Step 3 — Design and theme the UI: style.css

CSS variables hold reusable colors. The root element has a theme attribute:

```css
:root {
  --bg: #101217;
  --text: #f0f3f8;
}
:root[data-theme="light"] {
  --bg: #f3f5f9;
  --text: #172134;
}
body {
  background: var(--bg);
  color: var(--text);
}
```

The actual stylesheet also contains the sidebar, two-column workspace, cards, drop zones, capacity meter and responsive breakpoints. At narrower window widths the two columns stack vertically. The window uses the normal OS title bar, so there are no custom window-control implementations.

### Step 4 — Handle user interaction: script.js

The `state` object tracks selected media, encode/decode mode, payload type, selected files and the current result.

When a file is selected, the frontend reads it using the browser's FileReader and sends its base64 representation to Python. Base64 here is just a way to send binary bytes over the JavaScript/Python bridge. It is not encryption.

The `pywebviewready` event signals when the bridge can be used. A backend call looks like:

```javascript
const result = await window.pywebview.api.process(
  "image", "encode", "text", "Hello", ""
);
```

The implementation uses a shared `call()` helper and checks the returned `ok` field. The result is then rendered using textContent or input values instead of injecting user-provided HTML. Buttons are temporarily disabled during processing. Switching workspace or mode clears the current form; save results first.

The drag-and-drop events use the same `loadFile()` path as the browse button, so both input methods perform the same validation.

### Step 5 — Bridge frontend and backend: api.py

The API is intentionally small:

| Method | Parameters | Responsibility |
|---|---|---|
| load_file | role, media, name, encoded | Convert base64 to bytes; check size and format; store selected file in memory. |
| clear_file | role | Remove one selected file and invalidate the pending result. |
| clear | none | Clear both selected files and pending result. |
| process | media, mode, kind, text, password | Dispatch encode/decode; keep output bytes in memory. |
| save_result | none | Open native save dialog and write the result. |

Each method returns a JSON-compatible dictionary such as `{"ok": true, "name": "cover_stego.png"}` or `{"ok": false, "error": "..."}`.

The Python class receives no arbitrary destination path from JavaScript. Saving uses the path explicitly chosen in the native dialog. The output is written to a temporary file in the destination folder and then moved into place. An existing destination can be replaced if the user confirms/chooses it in the OS dialog. The result does not automatically overwrite the original carrier.

### Step 6 — Route the chosen media: service.py

The service holds a mapping of supported media to algorithms. It verifies carrier limits, creates the packet through `make_packet()`, then calls the chosen media module. The decode path reverses those steps.

```python
packet = make_packet(kind, name, secret, password)
result = module.encode(carrier, packet)
```

This separation lets you reuse the algorithms in a CLI, a test or another user interface later.

### Step 7 — Package the secret: packet.py

A carrier may contain text or a file. The algorithm must know where the secret ends and what type it is, so all three carriers use the same binary envelope.

The 13-byte header contains a fixed 8-byte identifier (`STGLAB01`), a 4-byte big-endian body length and a 1-byte encryption flag. The plain body stores a 1-byte payload type, 2-byte filename length, filename bytes (only for a file) and secret bytes.

Without a password, the body includes a SHA-256 checksum to help detect accidental corruption. This is not a keyed integrity mechanism and does not stop deliberate modification.

With a password:

- A fresh 16-byte salt and 12-byte nonce are generated using Python's OS randomness.
- PBKDF2-HMAC-SHA256 with 600,000 iterations derives a 32-byte key.
- AES-256-GCM encrypts and authenticates the body and authenticates the header as associated data.
- The salt, nonce, ciphertext and authentication tag are stored in the envelope; the password itself is not embedded.

A wrong password or modified encrypted packet raises an error. There is no password recovery.
Use a strong, unique password; the application is a learning project, not an audited security product.

### Step 8 — Image steganography: image_steganography.py + lsb.py

A color pixel has red, green and blue channels. Each channel typically stores an 8-bit value from 0 to 255. The least significant bit is the rightmost bit.

Example: `11001000` (200) can store a secret bit of 1 by becoming `11001001` (201).

```python
new_value = (old_value & 0xFE) | secret_bit
```

`old_value & 0xFE` clears the LSB. OR inserts the desired bit. The change is at most one in each eligible channel. The generic `lsb.py` module writes packet bits in order and extracts them in the same order.

The image module loads a PNG or BMP with Pillow, converts it to RGB or RGBA, and passes the eligible byte positions to the LSB module. For RGBA it skips all alpha-channel bytes. It always saves a lossless PNG output.

The raw packet capacity is `floor(width * height * 3 / 8)` bytes. A 640 × 400 image therefore holds 96,000 packet bytes, including metadata.
This is not a stealth-optimized method: sequential LSB patterns may be detected by analysis. Pixel alterations, resizing, image normalization and JPEG conversion may destroy the packet.

### Step 9 — Audio steganography: audio_steganography.py

The standard wave module reads the format and PCM samples of a WAV file. The code alters one bit in the least significant byte of each little-endian sample, rather than altering each byte of multi-byte audio samples.

For 16-bit mono samples, the bytes at positions 0, 2, 4, ... are the eligible bytes. Stereo samples are interleaved and both channels contribute capacity.

Raw packet capacity = floor(number of frames × channels / 8).

The code writes the WAV with the same basic audio parameters. Additional unknown/non-audio WAV chunks are not guaranteed to survive. MP3, floating-point WAV, compressed WAV, and transcoding are not supported.

### Step 10 — PDF embedding: pdf_steganography.py

PDF is handled differently from images and audio. The pypdf library clones the source document, then adds a file named `steganolab-payload.bin` containing the packet.

```python
writer = PdfWriter(clone_from=reader)
writer.add_attachment("steganolab-payload.bin", packet)
```

The original pages remain available. Decode searches the PDF attachment collection for that name and passes its bytes to the packet decoder.

This is **attachment embedding, not undetectable PDF steganography**. A PDF reader may show the attachment. Password encryption protects the payload contents but does not hide that an attachment exists. Password-protected source PDFs and PDFs already containing this attachment are rejected for encoding. Rewriting a PDF can invalidate digital signatures and may alter some metadata/structure. Keep originals, use ordinary unsigned documents, and don't rely on printing to PDF to preserve attachments.

### Step 11 — Extract and validate

For LSB carriers, the decoder reads the header first, verifies the identifier and declared packet length, then reads only that number of bytes. PDF decoding locates its designated attachment. The packet parser validates length and checksum or decrypts and authenticates it. File names are sanitized before being suggested in the save dialog; the user selects the final location.

### Step 12 — Tests and packaging

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The automated tests cover text and binary-file round trips in all media, incorrect and missing passwords, corruption, capacity, RGBA alpha, four PCM sample widths, preservation of PDF pages/metadata/attachments, invalid inputs the bridge's local processing methods, and saving to disk with a simulated native dialog.

The source has been checked with Python compilation and Node's JavaScript syntax checker. A browser UI test was attempted, but the environment had no working Chromium executable. A real Windows PyWebView window/dropped-file event/native save dialog was not available for testing here. The first local launch is therefore the remaining platform integration check.

Optional packaging (run on Windows, after validating the app):

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --onedir --name SteganoLab --add-data "frontend;frontend" --collect-all webview main.py
```

Open `dist/SteganoLab/SteganoLab.exe`. Keep its accompanying folder with the executable. This command is a suggested local packaging procedure, not a prebuilt or verified Windows executable. WebView2 and Windows-side dependencies can still be required.

## 5. Limits and design decisions

| Item | Implemented limit/behavior |
|---|---|
| Carriers | PNG, BMP, uncompressed PCM WAV, ordinary PDF |
| Carrier file size | 20 MiB maximum (output also limited to 20 MiB) |
| Images | 12 megapixels maximum, one frame; RGB/RGBA PNG output |
| Secret | Nonempty UTF-8 text or file, at most 4 MiB, subject to carrier capacity |
| Compatibility | Decodes SteganoLab v1 format, not arbitrary steganography tools |
| Password | Optional; user enters it again for decoding |
| Internet | Required for initial setup, not for processing |
| Theme | Dark/light switch; defaults to dark each launch |
| Privacy | Processing local to the app; no accounts, external APIs or file uploads to services |

The carrier and result live in process memory while selected, and a temporary file is created when saving. Python/browser memory is not securely erased; do not treat this tool as forensic-grade privacy protection. Use trusted files and keep originals. Never run extracted files from untrusted sources.

## 6. Troubleshooting

- **ModuleNotFoundError: webview / PIL / pypdf**: install requirements with the same Python interpreter that launches the program.
- **Blank or failed window**: ensure WebView2 Runtime is installed on Windows; check that the entire frontend folder is present.
- **Connecting to Python backend…**: launch `main.py` rather than opening the HTML in a browser.
- **Button disabled**: select a valid nonempty carrier and secret; confirm any password; verify the capacity meter.
- **No SteganoLab data found**: select an output generated by this application, not the original cover, and keep it unmodified.
- **Incorrect password**: enter exactly the original password; encrypted data cannot be recovered without it.
- **Save dialog error**: select a writable folder and preserve the required file extension. If a carrier is in use elsewhere, save with a different name.

## 7. Useful official references

- PyWebView usage: https://pywebview.flowrl.com/guide/usage
- PyWebView API: https://pywebview.flowrl.com/api/
- Pillow: https://pillow.readthedocs.io/
- Python wave: https://docs.python.org/3/library/wave.html
- pypdf: https://pypdf.readthedocs.io/
- cryptography: https://cryptography.io/en/latest/
