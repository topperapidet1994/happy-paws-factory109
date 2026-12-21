"""
illustrations.py
สร้างรูปภาพประกอบใบงานเป็น SVG (คมชัดไม่แตก ไม่ต้องใช้ไฟล์ภายนอก)
"""
import math


def number_line(start=0, end=10, step=1, highlight=None, jump_from=None, jump_to=None, width=520):
    """เส้นจำนวน"""
    highlight = highlight or []
    step = max(step, 1)
    span = max(end - start, 1)
    n = max(span // step, 1)
    pad, h = 42, 78
    parts = [
        f'<svg viewBox="0 0 {width} {h}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{width}px;height:auto;display:block;margin:6px 0;">'
    ]
    y = h - 34
    parts.append(
        f'<line x1="{pad}" y1="{y}" x2="{width-pad}" y2="{y}" '
        f'stroke="#334155" stroke-width="2.5" stroke-linecap="round"/>'
    )
    parts.append(
        f'<polygon points="{width-pad+8},{y} {width-pad},{y-5} {width-pad},{y+5}" fill="#334155"/>'
    )

    if jump_from is not None and jump_to is not None:
        x1 = pad + (width - 2 * pad) * (jump_from - start) / span
        x2 = pad + (width - 2 * pad) * (jump_to - start) / span
        mx = (x1 + x2) / 2
        my = y - 28 - abs(x2 - x1) * 0.12
        parts.append(
            f'<path d="M {x1:.1f} {y-8} Q {mx:.1f} {my:.1f} {x2:.1f} {y-8}" '
            f'fill="none" stroke="#d97706" stroke-width="2.5" stroke-dasharray="5,3"/>'
        )
        parts.append(
            f'<polygon points="{x2:.1f},{y-6} {x2-5:.1f},{y-15} {x2+5:.1f},{y-15}" fill="#d97706"/>'
        )

    for i in range(n + 1):
        val = start + i * step
        x = pad + (width - 2 * pad) * i / n
        col = "#d97706" if val in highlight else "#334155"
        parts.append(
            f'<line x1="{x:.1f}" y1="{y-7}" x2="{x:.1f}" y2="{y+7}" stroke="{col}" stroke-width="2.2"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y+27}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="14" font-weight="700" fill="{col}">{val}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def fraction_circle(numerator=1, denominator=4, size=130):
    """วงกลมเศษส่วน"""
    cx = cy = size / 2
    r = size * 0.40
    parts = [
        f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
    ]
    for i in range(denominator):
        a1 = math.radians(i * 360 / denominator - 90)
        a2 = math.radians((i + 1) * 360 / denominator - 90)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
        large = 1 if (360 / denominator) > 180 else 0
        fill = "#d97706" if i < numerator else "#ffffff"
        parts.append(
            f'<path d="M {cx:.1f} {cy:.1f} L {x1:.1f} {y1:.1f} '
            f'A {r:.1f} {r:.1f} 0 {large} 1 {x2:.1f} {y2:.1f} Z" '
            f'fill="{fill}" stroke="#334155" stroke-width="2"/>'
        )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="#334155" stroke-width="2.2"/>'
    )
    parts.append("</svg>")
    return "".join(parts)


def fraction_compare_svg(f1=(1, 2), f2=(1, 4), size=110):
    """วงกลมเศษส่วน 2 วงเคียงกันพร้อมช่องวงกลมตรงกลางสำหรับใส่ <, >, ="""
    def _circle(num, den, ox):
        cx, cy = ox + size / 2, size / 2
        r = size * 0.38
        out = []
        for i in range(den):
            a1 = math.radians(i * 360 / den - 90)
            a2 = math.radians((i + 1) * 360 / den - 90)
            x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
            x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
            large = 1 if (360 / den) > 180 else 0
            fill = "#d97706" if i < num else "#ffffff"
            out.append(
                f'<path d="M {cx:.1f} {cy:.1f} L {x1:.1f} {y1:.1f} '
                f'A {r:.1f} {r:.1f} 0 {large} 1 {x2:.1f} {y2:.1f} Z" '
                f'fill="{fill}" stroke="#334155" stroke-width="2"/>'
            )
        out.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="#334155" stroke-width="2.2"/>'
        )
        return "".join(out)

    gap = 44
    total_w = size * 2 + gap
    mid_x = size + gap / 2
    mid_y = size / 2
    return (
        f'<svg viewBox="0 0 {total_w} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{total_w}px;height:auto;display:inline-block;margin:4px;">'
        + _circle(f1[0], f1[1], 0)
        + f'<circle cx="{mid_x}" cy="{mid_y}" r="16" fill="#f8fafc" stroke="#334155" stroke-width="2" stroke-dasharray="3,2"/>'
        + _circle(f2[0], f2[1], size + gap)
        + "</svg>"
    )


def fraction_bar(numerator=1, denominator=4, width=260, height=44):
    """แท่งเศษส่วน"""
    w = width / max(denominator, 1)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{width}px;height:auto;display:block;margin:6px 0;">'
    ]
    for i in range(denominator):
        fill = "#d97706" if i < numerator else "#ffffff"
        parts.append(
            f'<rect x="{i*w:.1f}" y="2" width="{w:.1f}" height="{height-4}" '
            f'fill="{fill}" stroke="#334155" stroke-width="2"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def clock(hour=3, minute=0, size=150):
    """นาฬิกาเข็ม"""
    cx = cy = size / 2
    r = size * 0.43
    parts = [
        f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
    ]
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#fff" stroke="#334155" stroke-width="3"/>')
    for h in range(1, 13):
        ang = math.radians(h * 30 - 90)
        x = cx + (r - 16) * math.cos(ang)
        y = cy + (r - 16) * math.sin(ang)
        parts.append(
            f'<text x="{x:.1f}" y="{y+4:.1f}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="{size*0.105:.1f}" '
            f'font-weight="700" fill="#334155">{h}</text>'
        )
    for m in range(60):
        ang = math.radians(m * 6 - 90)
        r1 = r - (7 if m % 5 == 0 else 4)
        x1, y1 = cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)
        x2, y2 = cx + r * math.cos(ang), cy + r * math.sin(ang)
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="1.2"/>'
        )
    ha = math.radians((hour % 12) * 30 + minute * 0.5 - 90)
    hx, hy = cx + r * 0.48 * math.cos(ha), cy + r * 0.48 * math.sin(ha)
    parts.append(
        f'<line x1="{cx}" y1="{cy}" x2="{hx:.1f}" y2="{hy:.1f}" '
        f'stroke="#1e293b" stroke-width="4.5" stroke-linecap="round"/>'
    )
    ma = math.radians(minute * 6 - 90)
    mx, my = cx + r * 0.72 * math.cos(ma), cy + r * 0.72 * math.sin(ma)
    parts.append(
        f'<line x1="{cx}" y1="{cy}" x2="{mx:.1f}" y2="{my:.1f}" '
        f'stroke="#d97706" stroke-width="3" stroke-linecap="round"/>'
    )
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="4.5" fill="#1e293b"/>')
    parts.append("</svg>")
    return "".join(parts)


def ten_frame(filled=4, total=10, size=170):
    """กรอบสิบ (Ten Frame)"""
    cols = 5
    rows = max(total // cols, 1)
    pad = 6
    cw = (size - pad * (cols + 1)) / cols
    ch = (size * rows / cols - pad * (rows + 1)) / rows
    h = pad + rows * (ch + pad)
    parts = [
        f'<svg viewBox="0 0 {size} {h:.1f}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
    ]
    idx = 0
    for r in range(rows):
        for c in range(cols):
            x = pad + c * (cw + pad)
            y = pad + r * (ch + pad)
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{ch:.1f}" '
                f'fill="#fff" stroke="#334155" stroke-width="1.8" rx="3"/>'
            )
            if idx < filled:
                parts.append(
                    f'<circle cx="{x+cw/2:.1f}" cy="{y+ch/2:.1f}" r="{min(cw,ch)*0.32:.1f}" fill="#d97706"/>'
                )
            idx += 1
    parts.append("</svg>")
    return "".join(parts)


def base_ten(hundreds=1, tens=2, ones=3):
    """บล็อกฐานสิบ (แท่งร้อย/สิบ/หน่วย)"""
    w = 260
    h = 90
    parts = [
        f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{w}px;height:auto;display:block;margin:6px 0;">'
    ]
    x = 12
    for _ in range(hundreds):
        parts.append(
            f'<rect x="{x}" y="10" width="46" height="46" fill="#93c5fd" stroke="#1d4ed8" stroke-width="1.5"/>'
        )
        for i in range(1, 10):
            parts.append(
                f'<line x1="{x + i*4.6:.1f}" y1="10" x2="{x + i*4.6:.1f}" y2="56" stroke="#1d4ed8" stroke-width="0.6"/>'
            )
            parts.append(
                f'<line x1="{x}" y1="{10 + i*4.6:.1f}" x2="{x+46}" y2="{10 + i*4.6:.1f}" stroke="#1d4ed8" stroke-width="0.6"/>'
            )
        x += 54
    for _ in range(tens):
        parts.append(
            f'<rect x="{x}" y="10" width="11" height="46" fill="#fcd34d" stroke="#b45309" stroke-width="1.5"/>'
        )
        for i in range(1, 10):
            parts.append(
                f'<line x1="{x}" y1="{10 + i*4.6:.1f}" x2="{x+11}" y2="{10 + i*4.6:.1f}" stroke="#b45309" stroke-width="0.6"/>'
            )
        x += 16
    for _ in range(ones):
        parts.append(
            f'<rect x="{x}" y="34" width="10" height="10" fill="#86efac" stroke="#15803d" stroke-width="1.3"/>'
        )
        x += 13
    parts.append("</svg>")
    return "".join(parts)


def array_grid(rows=3, cols=4, size=150):
    """ตารางจุดสำหรับการคูณ"""
    pad = 14
    w = size
    h = max(50, int(size * rows / max(cols, 1)))
    parts = [
        f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{w}px;height:auto;display:inline-block;margin:4px;">'
    ]
    step_x = (w - 2 * pad) / max(cols - 1, 1) if cols > 1 else 0
    step_y = (h - 2 * pad) / max(rows - 1, 1) if rows > 1 else 0
    for r in range(rows):
        for c in range(cols):
            cx = pad + c * step_x if cols > 1 else w / 2
            cy = pad + r * step_y if rows > 1 else h / 2
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="#2c5aa0"/>')
    parts.append("</svg>")
    return "".join(parts)


def bar_model(parts_list=None, total=None, width=320, height=48):
    """Bar model (Singapore Math)"""
    parts_list = parts_list or [20, 15]
    s = sum(parts_list)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{width}px;height:auto;display:block;margin:6px 0;">'
    ]
    x = 4
    colors = ["#93c5fd", "#fcd34d", "#86efac", "#fca5a5"]
    for i, val in enumerate(parts_list):
        bw = (width - 8) * val / max(s, 1)
        parts.append(
            f'<rect x="{x:.1f}" y="8" width="{bw:.1f}" height="{height-16}" '
            f'fill="{colors[i%4]}" stroke="#334155" stroke-width="1.8"/>'
        )
        parts.append(
            f'<text x="{x+bw/2:.1f}" y="{height/2+5:.1f}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="13" font-weight="700" fill="#1e293b">{val}</text>'
        )
        x += bw
    if total is not None:
        parts.append(
            f'<text x="{width/2:.1f}" y="{height-2}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="11" fill="#64748b">Total = {total}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def shape_svg(shape="triangle", color="#2c5aa0", label="", size=110):
    """รูปเรขาคณิต"""
    parts = [
        f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
    ]
    if shape == "triangle":
        pts = f"{size/2},12 {size-12},{size-16} 12,{size-16}"
        parts.append(f'<polygon points="{pts}" fill="{color}" fill-opacity="0.25" stroke="{color}" stroke-width="3"/>')
    elif shape == "square":
        parts.append(f'<rect x="16" y="16" width="{size-32}" height="{size-32}" fill="{color}" fill-opacity="0.25" stroke="{color}" stroke-width="3"/>')
    elif shape == "rectangle":
        parts.append(f'<rect x="10" y="28" width="{size-20}" height="{size-56}" fill="{color}" fill-opacity="0.25" stroke="{color}" stroke-width="3"/>')
    else:
        parts.append(f'<circle cx="{size/2}" cy="{size/2}" r="{size/2-16}" fill="{color}" fill-opacity="0.25" stroke="{color}" stroke-width="3"/>')
    if label:
        parts.append(
            f'<text x="{size/2}" y="{size/2+6}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="15" font-weight="700" fill="#1e293b">{label}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def rectangle_dims(length=6, width=4, unit="cm", size=140):
    """รูปสี่เหลี่ยมผืนผ้าพร้อมตัวเลขความยาวด้าน สำหรับโจทย์หาพื้นที่และเส้นรอบรูป"""
    max_side = max(length, width, 1)
    rw = max(56, (length / max_side) * (size - 52))
    rh = max(40, (width / max_side) * (size - 58))
    x0 = (size - rw) / 2
    y0 = (size - rh) / 2 - 4
    return (
        f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
        f'fill="#e0f2fe" stroke="#0369a1" stroke-width="2.5"/>'
        f'<text x="{size/2:.1f}" y="{y0+rh+16:.1f}" text-anchor="middle" '
        f'font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f172a">{length} {unit}</text>'
        f'<text x="{x0+rw+6:.1f}" y="{y0+rh/2+4:.1f}" text-anchor="start" '
        f'font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f172a">{width} {unit}</text>'
        "</svg>"
    )


def percent_grid(percent=25, size=110):
    """ตาราง 10x10 (100 ช่อง) แรเงาตามค่าร้อยละ"""
    pad = 5
    cell = (size - pad * 2) / 10
    parts = [
        f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{size}px;height:auto;display:inline-block;margin:4px;">'
    ]
    count = 0
    for _r in range(10):
        for _c in range(10):
            x = pad + _c * cell
            y = pad + _r * cell
            fill = "#d97706" if count < percent else "#ffffff"
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                f'fill="{fill}" stroke="#94a3b8" stroke-width="0.6"/>'
            )
            count += 1
    parts.append(
        f'<rect x="{pad}" y="{pad}" width="{size-2*pad}" height="{size-2*pad}" '
        f'fill="none" stroke="#334155" stroke-width="1.8"/>'
    )
    parts.append("</svg>")
    return "".join(parts)
