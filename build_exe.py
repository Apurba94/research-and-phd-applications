"""Build the Windows program: python build_exe.py  ->  dist/Research and PhD Applications.exe

Creates a private virtual environment in .venv, installs PyInstaller there, draws the icon and packs the app."""
import os
import struct
import subprocess
import sys
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = "Research and PhD Applications"
VENV = os.path.join(ROOT, ".venv")
BLUE, WHITE, GOLD = (47, 95, 208, 255), (255, 255, 255, 255), (246, 196, 83, 255)


def pixel(x, y):
    """A graduation cap on a rounded blue square, in unit coordinates."""
    r = 0.2
    dx, dy = max(r - x, x - (1 - r), 0), max(r - y, y - (1 - r), 0)
    if dx * dx + dy * dy > r * r:
        return (0, 0, 0, 0)
    if abs(x - 0.5) / 0.38 + abs(y - 0.38) / 0.17 <= 1:                     # board
        return WHITE
    if 0.30 <= x <= 0.70 and 0.47 <= y <= 0.66 and abs(x - 0.5) / 0.38 + abs(y - 0.38) / 0.17 > 1.12:  # cap body
        return WHITE
    if 0.80 <= x <= 0.84 and 0.40 <= y <= 0.72:                             # tassel
        return GOLD
    return BLUE


def png(size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            samples = [pixel((x + i / 4) / size, (y + j / 4) / size) for i in (0.5, 1.5, 2.5, 3.5) for j in (0.5, 1.5, 2.5, 3.5)]
            alpha = sum(s[3] for s in samples) / 16
            if alpha == 0:
                rows += b"\0\0\0\0"
            else:
                rows += bytes(int(sum(s[k] * s[3] for s in samples) / (16 * alpha)) for k in range(3)) + bytes([int(alpha)])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def write_icon(path):
    sizes = [16, 32, 48, 64, 128, 256]
    images = [png(s) for s in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for s, img in zip(sizes, images):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    with open(path, "wb") as fh:
        fh.write(head + entries + b"".join(images))
    with open(os.path.splitext(path)[0] + ".png", "wb") as fh:
        fh.write(png(64))


def main():
    py = os.path.join(VENV, "Scripts", "python.exe")
    if not os.path.exists(py):
        subprocess.check_call([sys.executable, "-m", "venv", VENV])
    if subprocess.call([py, "-m", "PyInstaller", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
        subprocess.check_call([py, "-m", "pip", "install", "--quiet", "pyinstaller==6.22.3"])
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    icon = os.path.join(ROOT, "assets", "app.ico")
    write_icon(icon)
    subprocess.check_call([py, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--name", NAME,
                           "--icon", icon, "--add-data", os.path.join(ROOT, "assets", "app.png") + os.pathsep + "assets",
                           "--hidden-import", "tkinter", "--exclude-module", "unittest",
                           os.path.join(ROOT, "run_app.py")], cwd=ROOT)
    print(os.path.join(ROOT, "dist", NAME + ".exe"))


if __name__ == "__main__":
    main()
