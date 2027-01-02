"""Build web/public/favicon.ico from the icon's SVGs.

Each size is drawn from vector: 16-24 px use favicon-small.svg, the rest
favicon.svg. Every entry is stored as PNG. Run from the repository root:
    uv run --no-project --with PySide6 python web/icon/make_favicon.py
"""

from __future__ import annotations

import shutil
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
SIZES = (16, 20, 24, 32, 48, 64, 128, 256)
SMALL_UP_TO = 24


def render_png(svg: Path, size: int) -> bytes:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(str(svg)).render(painter, QRectF(0, 0, size, size))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def write_ico(path: Path, images: list[tuple[int, bytes]]) -> None:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size  # 0 means 256 in an ICONDIRENTRY
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    path.write_bytes(header + entries + blobs)


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841
    images = []
    for size in SIZES:
        name = "favicon-small.svg" if size <= SMALL_UP_TO else "favicon.svg"
        images.append((size, render_png(HERE / name, size)))
    write_ico(PUBLIC / "favicon.ico", images)
    shutil.copyfile(HERE / "favicon.svg", PUBLIC / "favicon.svg")
    (PUBLIC / "apple-touch-icon.png").write_bytes(render_png(HERE / "favicon.svg", 180))
    print(f"Wrote favicon.ico ({', '.join(str(s) for s, _ in images)} px), favicon.svg, apple-touch-icon.png")


if __name__ == "__main__":
    main()
