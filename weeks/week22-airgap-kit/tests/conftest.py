"""A pretend PyPI: wheels we make ourselves, served over HTTP on localhost."""

from __future__ import annotations

import base64
import hashlib
import io
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

PYPI = "https://files.pythonhosted.org/packages"


def make_wheel(folder: Path, name: str, version: str, tag: str, requires: list[str] = ()) -> Path:
    """A real, installable wheel: one module, METADATA, WHEEL and RECORD."""
    module = name.replace("-", "_")
    filename = f"{module}-{version}-{tag}.whl"
    dist = f"{module}-{version}.dist-info"
    files = {
        f"{module}/__init__.py": f'VERSION = "{version}"\n',
        f"{dist}/METADATA": "Metadata-Version: 2.1\n"
        f"Name: {name}\nVersion: {version}\n" + "".join(f"Requires-Dist: {r}\n" for r in requires),
        f"{dist}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
        f"Tag: {tag}\n",
    }
    record = []
    for path, text in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=")
        record.append(f"{path},sha256={digest.decode()},{len(text.encode())}")
    record.append(f"{dist}/RECORD,,")
    files[f"{dist}/RECORD"] = "\n".join(record) + "\n"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for path, text in files.items():
            zf.writestr(zipfile.ZipInfo(path, (2020, 1, 1, 0, 0, 0)), text)
    (folder / filename).write_bytes(buffer.getvalue())
    return folder / filename


def entry(path: Path, base: str = PYPI) -> str:
    data = path.read_bytes()
    return (
        f'{{ url = "{base}/{path.name}", size = {len(data)}, '
        f'hashes = {{ sha256 = "{hashlib.sha256(data).hexdigest()}" }} }}'
    )


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "pypi"
    root.mkdir()
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a: None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    (root / "packages").mkdir()
    # wheels go in pypi/packages/, like files.pythonhosted.org/packages/
    yield root / "packages", f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
