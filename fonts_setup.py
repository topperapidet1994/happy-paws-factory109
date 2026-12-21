"""
fonts_setup.py
ตรวจหาฟอนต์ในโฟลเดอร์ assets/fonts และสร้าง CSS @font-face แบบปลอดภัย
(ลดโอกาส WeasyPrint ค้างตอนรอ Google Fonts บนเครือข่ายช้า)
"""
from pathlib import Path
from typing import Dict, List


SUPPORTED_EXTS = (".ttf", ".otf", ".woff2")


def discover_local_fonts(fonts_dir: str = "assets/fonts") -> List[Dict[str, str]]:
    """คืนรายการฟอนต์ที่พบในเครื่อง: [{'family': ..., 'file': ..., 'format': ...}]"""
    root = Path(fonts_dir)
    if not root.exists() or not root.is_dir():
        return []

    found: List[Dict[str, str]] = []
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTS:
            continue
        ext = path.suffix.lower()
        fmt = "truetype" if ext == ".ttf" else ("opentype" if ext == ".otf" else "woff2")
        family = path.stem.replace("_", " ").replace("-", " ").strip()
        found.append({
            "family": family,
            "file": path.name,
            "format": fmt,
        })
    return found


def build_font_face_css(fonts_dir: str = "assets/fonts", include_google_fallback: bool = True) -> str:
    """สร้างบล็อก CSS สำหรับฝังใน <style> ของเทมเพลต Jinja2"""
    blocks: List[str] = []

    if include_google_fallback:
        blocks.append(
            "@import url('https://fonts.googleapis.com/css2?family=Comic+Neue:wght@400;700"
            "&family=Fredoka:wght@500;600;700&family=Nunito:wght@400;600;700&display=swap');"
        )

    for font in discover_local_fonts(fonts_dir):
        blocks.append(
            f"@font-face {{\n"
            f"  font-family: '{font['family']}';\n"
            f"  src: url('{fonts_dir.strip('/')}/{font['file']}') format('{font['format']}');\n"
            f"  font-weight: 400 700;\n"
            f"  font-style: normal;\n"
            f"}}"
        )

    return "\n".join(blocks)
