"""Small, self-contained corner marks. Never resolve a URL or open a user file."""
import base64
import struct
import zlib

MARKS = {
    "arrow": ("導覽箭頭", "M3 25V7h10m16 0v18H19M8 16h15m-6-6 6 6-6 6"),
    "screen": ("簡報幕", "M3 5h26v17H3zM16 22v6M10 28h12M13 10l7 4-7 4z"),
    "pages": ("疊頁", "M4 9h18v19H4zM10 9V4h18v18h-6M9 15h8M9 20h6"),
    "spark": ("星芒", "M16 3v26M3 16h26M7 7l18 18M7 25 25 7"),
}
PREFIX = "data:image/png;base64,"


def validate_icon(value):
    if not isinstance(value, str):
        raise ValueError("圖示格式不正確")
    if value in MARKS or value == "none":
        return
    if not value.startswith(PREFIX) or len(value) > 131072:
        raise ValueError("請選擇內建圖示或使用試播匯出的 PNG")
    data = base64.b64decode(value[len(PREFIX):],validate=True)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("圖示不是 PNG")
    i, parts, pixels = 8, [], bytearray()
    while i + 12 <= len(data):
        n, key = struct.unpack_from(">I4s",data,i)
        end = i + n + 12
        if (end > len(data) or key not in (b"IHDR",b"IDAT",b"IEND",b"sRGB") or
                zlib.crc32(data[i+4:end-4]) != int.from_bytes(data[end-4:end],"big")):
            raise ValueError("圖示已損壞或包含額外資訊")
        payload = data[i+8:end-4]
        if key == b"IHDR":
            if parts or n!=13:
                raise ValueError("PNG 圖示標頭有誤")
            width,height,bits,kind,compression,filters,interlaced=struct.unpack(">IIBBBBB",payload)
            if (width!=96 or height!=96 or bits!=8 or kind!=6 or compression or filters or interlaced):
                raise ValueError("請在試播重新選擇 PNG 圖示")
        elif key == b"IDAT":
            pixels.extend(payload)
        elif key == b"IEND" and (n or end!=len(data)):
            raise ValueError("PNG 圖示尾端有誤")
        i=end
        parts.append(key)
    if i!=len(data) or parts[:1]!=[b"IHDR"] or not pixels or parts[-1:]!=[b"IEND"]:
        raise ValueError("PNG 圖示不完整")
    expected=96*(96*4+1)
    try:
        decoder=zlib.decompressobj()
        raw=decoder.decompress(pixels,expected+1)
        if len(raw)!=expected or not decoder.eof or decoder.unused_data or any(b>4 for b in raw[::385]):
            raise ValueError("PNG 圖示像素有誤")
    except zlib.error as exc:
        raise ValueError("PNG 圖示無法解碼") from exc


def mark(value):
    validate_icon(value)
    if value == "none":
        return ""
    if value in MARKS:
        return ('<svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" '
                'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="{MARKS[value][1]}"/></svg>')
    return f'<img src="{value}" width="28" height="28" alt="">'
