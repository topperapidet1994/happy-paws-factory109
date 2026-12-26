"""
vision_clone_studio.py
100% Local Python 3 Vision Worksheet Cloner (NO Gemini API, NO network calls for analysis).
Uses PIL + Connected-Components + Projection Profile + optional pytesseract OCR,
clones layout/borders/crops into 8.5x11" PDF (1-100 pages + Answer Key),
and includes Categorized GitHub Image Uploader.
"""
import base64
import io
import json
import os
import random
import re
import urllib.error
import urllib.request
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from weasyprint import HTML

try:
    import pytesseract  # type: ignore
    _HAS_OCR = True
except Exception:
    pytesseract = None
    _HAS_OCR = False


BORDER_CSS_MAP = {
    "Classic Solid": "2px solid #0f172a",
    "Classic Double": "4px double #0f172a",
    "Thick Frame": "3px solid #0f172a",
    "Dashed Fun": "2.5px dashed #0f172a",
}


def _pil_to_uri(img: Image.Image, max_side: int = 512) -> str:
    work = img.convert("RGBA").copy()
    w, h = work.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        work = work.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    r, g, b = [max(0, min(255, int(v))) for v in rgb]
    return f"#{r:02x}{g:02x}{b:02x}"


def _detect_border_color_and_style(img: Image.Image) -> Tuple[str, str]:
    w, h = img.size
    rgb = img.convert("RGB")
    px = rgb.load()
    samples: List[Tuple[int, int, int]] = []
    inset = max(4, int(min(w, h) * 0.025))
    for x in range(inset, w - inset, max(1, w // 48)):
        for y in (inset, h - inset - 1):
            c = px[x, y]
            if (c[0] + c[1] + c[2]) < 620:
                samples.append(c)
    if not samples:
        return "#0f172a", BORDER_CSS_MAP["Classic Double"]
    avg = tuple(sum(c[i] for c in samples) // len(samples) for i in range(3))
    hex_col = _rgb_to_hex(avg)
    return hex_col, f"3px solid {hex_col}"


def _connected_components_stats(gray_crop: Image.Image) -> Tuple[int, float, float]:
    """
    Fast local connected-component analysis (4-neighbor BFS) on a resized cell crop.
    Returns: (component_count, largest_area_ratio, ink_ratio)
    """
    work = gray_crop.resize((120, 80), Image.Resampling.BILINEAR)
    w, h = work.size
    px = work.load()
    mask = [[1 if px[x, y] < 185 else 0 for x in range(w)] for y in range(h)]
    total_ink = sum(sum(row) for row in mask)
    ink_ratio = total_ink / float(w * h)

    visited = [[False] * w for _ in range(h)]
    comp_count = 0
    largest_area = 0

    for y in range(h):
        for x in range(w):
            if mask[y][x] == 0 or visited[y][x]:
                continue
            comp_count += 1
            area = 0
            q = deque([(x, y)])
            visited[y][x] = True
            while q:
                cx, cy = q.popleft()
                area += 1
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] == 1 and not visited[ny][nx]:
                        visited[ny][nx] = True
                        q.append((nx, ny))
            if area > largest_area:
                largest_area = area

    return comp_count, largest_area / float(w * h), ink_ratio


def _ocr_box_text(crop_img: Image.Image) -> str:
    if not _HAS_OCR or pytesseract is None:
        return ""
    try:
        txt = pytesseract.image_to_string(crop_img.convert("L"), config="--psm 6")
        return " ".join(txt.split()).strip()[:90]
    except Exception:
        return ""


def _infer_kind_from_cell(comp_count: int, largest_ratio: float, ink_ratio: float, ocr_text: str) -> str:
    low = ocr_text.lower()
    if ":" in low or "am" in low or "pm" in low or "clock" in low:
        return "clock"
    if "true" in low and "false" in low:
        return "tf"
    if any(k in low for k in ("a)", "b)", "c)", "choose")):
        return "mcq"
    if largest_ratio > 0.14 and ink_ratio > 0.08:
        return "picture_count"
    if comp_count >= 12 and ink_ratio > 0.06:
        return "picture_count"
    return "fill_box"


def analyze_worksheet_image_local(raw_bytes: bytes, file_name: str = "worksheet") -> Dict[str, Any]:
    """
    100% local Python 3 analyzer:
    - Detects border color, header band, rows, columns, cell crops
    - Classifies each cell via connected components + optional pytesseract
    - Draws red/blue overlay boxes for instant verification
    """
    orig = Image.open(io.BytesIO(raw_bytes))
    orig = ImageOps.exif_transpose(orig).convert("RGB")
    w, h = orig.size
    border_hex, border_css = _detect_border_color_and_style(orig)

    aw = 600
    ah = max(1, int(round(h * (aw / float(w)))))
    gray = orig.convert("L").resize((aw, ah), Image.Resampling.BILINEAR)
    edges = gray.filter(ImageFilter.FIND_EDGES)
    e_px = edges.load()
    g_px = gray.load()

    # Header divider detection
    header_y = int(ah * 0.16)
    best_score = 0.0
    for y in range(int(ah * 0.08), int(ah * 0.34)):
        dark_h = sum(1 for x in range(int(aw * 0.08), int(aw * 0.92)) if g_px[x, y] < 150 or e_px[x, y] > 55)
        score = dark_h / float(aw * 0.84)
        if score > 0.60 and score >= best_score:
            best_score = score
            header_y = y

    body_top = min(ah - 20, header_y + int(ah * 0.035))
    body_bot = int(ah * 0.945)

    # Row dividers
    row_ink = [
        sum(1 for x in range(int(aw * 0.07), int(aw * 0.93)) if g_px[x, y] < 170) / float(aw * 0.86)
        for y in range(body_top, body_bot)
    ]
    h_seps = [body_top]
    for i in range(1, len(row_ink) - 1):
        if row_ink[i] > 0.42 and row_ink[i] >= row_ink[i - 1] and row_ink[i] >= row_ink[i + 1]:
            y_abs = body_top + i
            if y_abs - h_seps[-1] > int(ah * 0.085):
                h_seps.append(y_abs)
    h_seps.append(body_bot)

    y_bands = [(h_seps[i], h_seps[i + 1]) for i in range(len(h_seps) - 1) if (h_seps[i + 1] - h_seps[i]) > int(ah * 0.08)]
    if len(y_bands) < 2:
        n_fb = 5
        step = (body_bot - body_top) / float(n_fb)
        y_bands = [(int(body_top + k * step), int(body_top + (k + 1) * step)) for k in range(n_fb)]

    # Column valley detection
    col_ink = [
        sum(1 for y in range(body_top, body_bot) if g_px[x, y] < 170) / float(max(1, body_bot - body_top))
        for x in range(int(aw * 0.06), int(aw * 0.94))
    ]
    x_start = int(aw * 0.06)
    mid_lo, mid_hi = int(len(col_ink) * 0.40), int(len(col_ink) * 0.60)
    mid_valley = min(range(mid_lo, mid_hi), key=lambda i: col_ink[i]) if mid_hi > mid_lo else len(col_ink) // 2
    has_two_cols = (w >= h * 0.62) and (col_ink[mid_valley] < 0.25)
    if has_two_cols:
        x_mid = x_start + mid_valley
        x_bands = [(int(aw * 0.05), max(int(aw * 0.08), x_mid - 4)), (min(int(aw * 0.92), x_mid + 4), int(aw * 0.95))]
    else:
        x_bands = [(int(aw * 0.05), int(aw * 0.95))]

    overlay = orig.resize((aw, ah), Image.Resampling.BILINEAR).copy()
    odraw = ImageDraw.Draw(overlay)
    odraw.rectangle((0, 0, aw - 1, header_y), outline="#2563eb", width=2)

    problems: List[Dict[str, Any]] = []
    visual_cells = 0
    clock_cells = 0
    idx = 0

    for r_idx, (y0, y1) in enumerate(y_bands):
        for c_idx, (x0, x1) in enumerate(x_bands):
            idx += 1
            ox0, oy0 = max(0, int(x0 * w / float(aw))), max(0, int(y0 * h / float(ah)))
            ox1, oy1 = min(w, int(x1 * w / float(aw))), min(h, int(y1 * h / float(ah)))
            crop = orig.crop((ox0, oy0, max(ox0 + 1, ox1), max(oy0 + 1, oy1)))
            crop_uri = _pil_to_uri(crop, max_side=420)

            comp_cnt, largest_ratio, ink_ratio = _connected_components_stats(crop.convert("L"))
            ocr_txt = _ocr_box_text(crop)
            kind = _infer_kind_from_cell(comp_cnt, largest_ratio, ink_ratio, ocr_txt)
            if kind == "picture_count":
                visual_cells += 1
            elif kind == "clock":
                clock_cells += 1

            prompt_txt = ocr_txt if ocr_txt else f"[{kind} · {comp_cnt} parts]"
            odraw.rectangle((x0, y0, x1, y1), outline="#dc2626", width=2)
            odraw.text((x0 + 6, y0 + 4), f"#{idx}:{kind[:3]}", fill="#dc2626")

            problems.append(
                {
                    "num": idx,
                    "row": r_idx + 1,
                    "col": c_idx + 1,
                    "kind": kind,
                    "prompt": prompt_txt,
                    "answer": "",
                    "use_crop": True,
                    "crop_uri": crop_uri,
                    "override_uri": "",
                }
            )

    hdr_crop = orig.crop((0, 0, w, max(24, int(h * (header_y / float(ah))))))
    hdr_ocr = _ocr_box_text(hdr_crop)
    detected_title = hdr_ocr.splitlines()[0][:42] if hdr_ocr else os.path.splitext(file_name)[0]

    if clock_cells >= max(1, len(problems) // 2):
        topic_guess = "Telling Time / Clocks"
    elif visual_cells >= max(1, len(problems) // 2):
        topic_guess = "Picture Counting / Visual Math"
    else:
        topic_guess = f"{len(x_bands)}-Col Grid Worksheet"

    ov_buf = io.BytesIO()
    overlay.save(ov_buf, format="PNG", optimize=True)

    return {
        "source_name": file_name,
        "parser_mode": "Local PIL + CC" + (" + OCR" if _HAS_OCR else ""),
        "detected_topic": topic_guess,
        "grade_label": "Grade 1",
        "title": detected_title or "Cloned Worksheet",
        "directions": "Directions: Solve each problem and write your answer in the box.",
        "columns": len(x_bands),
        "rows": len(y_bands),
        "border_hex": border_hex,
        "border_name": "Detected Border",
        "border_style": border_css,
        "overlay_png": ov_buf.getvalue(),
        "problems": problems,
    }


def _generate_batch_pages(
    spec: Dict[str, Any],
    total_pages: int,
    seed: int,
    auto_math_mode: str,
    num_min: int,
    num_max: int,
    image_uris: List[str],
) -> List[Dict[str, Any]]:
    rng = random.Random(int(seed))
    base_probs = spec.get("problems", [])
    per_page = max(1, len(base_probs))
    pages: List[Dict[str, Any]] = []

    for p_num in range(1, int(total_pages) + 1):
        seen_expr = set()
        page_probs: List[Dict[str, Any]] = []
        for idx in range(per_page):
            tmpl = base_probs[idx]
            if image_uris:
                img_uri = image_uris[(p_num + idx) % len(image_uris)]
                show_img = True
            elif tmpl.get("override_uri"):
                img_uri = tmpl["override_uri"]
                show_img = True
            elif tmpl.get("use_crop", True):
                img_uri = tmpl.get("crop_uri", "")
                show_img = bool(img_uri) and (auto_math_mode == "Clone Exact Analyzed")
            else:
                img_uri = ""
                show_img = False

            if auto_math_mode in ("Clone Exact Analyzed", "Keep Edited Prompts"):
                prompt = str(tmpl.get("prompt", ""))
                answer = str(tmpl.get("answer", ""))
            else:
                op = "+" if auto_math_mode == "Random Addition" else ("-" if auto_math_mode == "Random Subtraction" else rng.choice(["+", "-"]))
                a = rng.randint(num_min, num_max)
                b = rng.randint(num_min, num_max)
                for _ in range(30):
                    if op == "-" and b > a:
                        a, b = b, a
                    key = (a, op, b)
                    if key not in seen_expr:
                        seen_expr.add(key)
                        break
                    a = rng.randint(num_min, num_max)
                    b = rng.randint(num_min, num_max)
                ans_val = a + b if op == "+" else a - b
                prompt = f"{a} {'+' if op == '+' else '−'} {b} ="
                answer = str(ans_val)

            page_probs.append(
                {
                    "num": idx + 1,
                    "kind": str(tmpl.get("kind", "fill_box")),
                    "prompt": prompt,
                    "answer": answer,
                    "image_uri": img_uri if show_img else "",
                }
            )
        pages.append({"page_num": p_num, "problems": page_probs})
    return pages


def build_cloned_pack_html(
    spec: Dict[str, Any],
    pages: List[Dict[str, Any]],
    store_name: str = "Happy Paws Learning",
    answer_mode: bool = False,
) -> str:
    cols = max(1, min(3, int(spec.get("columns", 2))))
    col_pct = round(100.0 / cols, 2)
    border_css = str(spec.get("border_style", BORDER_CSS_MAP["Classic Double"]))
    border_hex = str(spec.get("border_hex", "#0f172a"))
    title = str(spec.get("title", "Cloned Worksheet"))
    topic_sub = str(spec.get("detected_topic", ""))
    grade_label = str(spec.get("grade_label", ""))
    directions = str(spec.get("directions", ""))
    total_pages = len(pages)
    ans_color = "#b91c1c"

    sheets: List[str] = []
    for p in pages:
        probs = p["problems"]
        n_rows = max(1, (len(probs) + cols - 1) // cols)
        grid_h = 770
        row_h = int((grid_h - (n_rows - 1) * 8) / n_rows)

        rows_html: List[str] = []
        for i in range(0, len(probs), cols):
            tds: List[str] = []
            for j in range(cols):
                if i + j >= len(probs):
                    tds.append(f"<td style='width:{col_pct}%;visibility:hidden;'></td>")
                    continue
                pr = probs[i + j]
                img_tag = ""
                if pr.get("image_uri"):
                    img_tag = (
                        f"<div style='text-align:center;margin:3px 0;'>"
                        f"<img src='{pr['image_uri']}' style='max-height:{max(44, min(115, row_h - 52))}px;max-width:100%;object-fit:contain;'/>"
                        f"</div>"
                    )
                ans_txt = str(pr.get("answer", "")).strip() if answer_mode else ""
                box_html = (
                    f"<span style='display:inline-block;min-width:58px;height:26px;line-height:24px;"
                    f"padding:0 6px;border:2px solid {ans_color if answer_mode else border_hex};"
                    f"border-radius:6px;background:{'#fff5f5' if answer_mode else '#ffffff'};"
                    f"color:{ans_color};font-weight:800;text-align:center;vertical-align:middle;'>{ans_txt}</span>"
                )
                tds.append(
                    f"<td class='cell' style='width:{col_pct}%;height:{row_h}px;border-color:{border_hex};'>"
                    f"<div class='q-num'>{pr.get('num', i+j+1)}.</div>"
                    f"{img_tag}"
                    f"<div class='q-prompt'>{pr.get('prompt', '')} {box_html}</div>"
                    f"</td>"
                )
            rows_html.append(f"<tr>{''.join(tds)}</tr>")

        badge = " · ANSWER KEY" if answer_mode else ""
        hdr_color = ans_color if answer_mode else border_hex
        sub_parts = [x for x in (grade_label, topic_sub, f"Set {p['page_num']}") if x]
        sheets.append(
            f"""
            <section class="sheet" style="border:{border_css};">
              <table class="hdr" style="border-bottom-color:{hdr_color};">
                <tr>
                  <td style="text-align:left;vertical-align:middle;">
                    <div class="title">{title}{badge}</div>
                    <div class="sub">{' · '.join(sub_parts)}</div>
                  </td>
                  <td style="width:28%;text-align:right;vertical-align:middle;font-weight:700;font-size:10.5pt;">
                    Score: <span style="display:inline-block;width:44px;height:22px;border:1.6px solid {border_hex};border-radius:4px;vertical-align:middle;text-align:center;color:{ans_color};">{len(probs) if answer_mode else ''}</span> / {len(probs)}
                  </td>
                </tr>
              </table>
              <table class="meta">
                <tr><td>Name: ___________________________</td><td style="text-align:right;">Date: ____________</td></tr>
              </table>
              <div class="dir" style="border-left-color:{border_hex};">{directions}</div>
              <table class="grid" style="height:{grid_h}px;">{''.join(rows_html)}</table>
              <div class="foot">
                <span style="float:left;">{store_name}</span>
                <span style="float:right;">Page {p['page_num']} of {total_pages}</span>
              </div>
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  @page {{ size: 8.5in 11in; margin: 0.24in; }}
  body {{ font-family: Arial, sans-serif; color: #0f172a; margin: 0; background: #ffffff; }}
  .sheet {{ width: 8.02in; height: 10.52in; border-radius: 10px; padding: 12px 14px 28px 14px; overflow: hidden; page-break-after: always; position: relative; }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 2px solid #0f172a; padding-bottom: 6px; margin-bottom: 8px; table-layout: fixed; }}
  .title {{ font-size: 18pt; font-weight: 800; line-height: 1.1; }}
  .sub {{ font-size: 9.5pt; color: #475569; margin-top: 2px; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 7px; }}
  .dir {{ font-weight: 700; font-size: 10.5pt; border-left: 4px solid #0f172a; padding: 4px 10px; margin-bottom: 9px; }}
  table.grid {{ width: 100%; border-collapse: separate; border-spacing: 8px 8px; table-layout: fixed; }}
  td.cell {{ border: 1.6px solid #0f172a; border-radius: 8px; padding: 6px 8px; vertical-align: middle; background: #ffffff; overflow: hidden; }}
  .q-num {{ font-size: 10.5pt; font-weight: 800; color: #475569; margin-bottom: 2px; }}
  .q-prompt {{ font-size: 13pt; font-weight: 800; text-align: center; line-height: 1.2; }}
  .foot {{ position: absolute; left: 14px; right: 14px; bottom: 7px; border-top: 1px solid #64748b; padding-top: 3px; font-size: 8.5pt; color: #475569; overflow: hidden; }}
</style></head><body>{''.join(sheets)}</body></html>"""


def _sanitize_slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "").strip().lower()).strip("-")
    return slug or "uncategorized"


def upload_images_to_github(
    token: str,
    repo: str,
    branch: str,
    base_dir: str,
    category: str,
    files: List[Any],
    commit_message: Optional[str] = None,
) -> List[Dict[str, str]]:
    owner_repo = repo.strip().strip("/")
    clean_base = base_dir.strip().strip("/")
    cat_slug = _sanitize_slug(category)
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "Happy-Paws-Vision-Clone-Studio",
    }
    results: List[Dict[str, str]] = []
    for f in files:
        raw = f.getvalue()
        if not raw:
            continue
        fname = os.path.basename(f.name)
        path = "/".join(p for p in [clean_base, cat_slug, fname] if p)
        api_url = f"https://api.github.com/repos/{owner_repo}/contents/{path}"
        sha: Optional[str] = None
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{api_url}?ref={branch}", headers=headers), timeout=20) as resp:
                sha = json.loads(resp.read().decode("utf-8")).get("sha")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                results.append({"file": fname, "status": f"error ({e.code})", "path": path})
                continue
        payload: Dict[str, Any] = {
            "message": commit_message or f"Add {cat_slug}/{fname} via Vision Clone Studio",
            "content": base64.b64encode(raw).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha
        try:
            with urllib.request.urlopen(
                urllib.request.Request(api_url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="PUT"),
                timeout=30,
            ) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                results.append({
                    "file": fname,
                    "status": "updated" if sha else "created",
                    "path": body.get("content", {}).get("path", path),
                    "raw_url": f"https://raw.githubusercontent.com/{owner_repo}/{branch}/{path}",
                })
        except urllib.error.HTTPError as e:
            results.append({"file": fname, "status": f"error ({e.code})", "path": path})
    return results


def render_vision_clone_studio(default_store_name: str = "Happy Paws Learning") -> None:
    st.markdown(
        "<style>"
        "div[data-testid='stVerticalBlock'] > div { gap: 0.34rem; }"
        ".vc-box { border:1px solid #cbd5e1; border-radius:10px; padding:0.4rem; background:#fff; }"
        "</style>",
        unsafe_allow_html=True,
    )

    left, right = st.columns([0.96, 1.44], gap="medium")
    analysis_id = int(st.session_state.get("vc_analysis_id", 0))

    with left:
        t_clone, t_batch, t_gh = st.tabs(["1. Clone", "2. Batch 1–100", "3. GitHub"])

        with t_clone:
            ref_file = st.file_uploader("Reference Image", type=["png", "jpg", "jpeg", "webp"], key="vc_ref_img", label_visibility="collapsed")
            if ref_file is not None and st.button("Analyze Local (Fast)", type="primary", use_container_width=True):
                new_spec = analyze_worksheet_image_local(ref_file.getvalue(), file_name=ref_file.name)
                st.session_state["vc_spec"] = new_spec
                st.session_state["vc_analysis_id"] = analysis_id + 1
                analysis_id = st.session_state["vc_analysis_id"]
                st.session_state.pop("vc_ws_pdf", None)
                st.session_state.pop("vc_key_pdf", None)
                st.rerun()

            spec: Optional[Dict[str, Any]] = st.session_state.get("vc_spec")
            if spec:
                st.caption(f"{spec.get('parser_mode')} · {spec.get('detected_topic')} · {spec['columns']}×{spec['rows']}")
                c1, c2 = st.columns([1.3, 0.7], gap="small")
                spec["title"] = c1.text_input("Title", value=spec.get("title", "Cloned Worksheet"), key=f"vc_title_{analysis_id}", label_visibility="collapsed")
                spec["grade_label"] = c2.text_input("Grade", value=spec.get("grade_label", "Grade 1"), key=f"vc_grade_{analysis_id}", label_visibility="collapsed")
                spec["directions"] = st.text_input("Directions", value=spec.get("directions", ""), key=f"vc_dir_{analysis_id}", label_visibility="collapsed")

                b1, b2, b3 = st.columns([0.6, 1.1, 0.8], gap="small")
                spec["columns"] = int(b1.number_input("Cols", 1, 3, int(spec.get("columns", 2)), key=f"vc_cols_{analysis_id}"))
                b_name = b2.selectbox("Border", ["Detected Border"] + list(BORDER_CSS_MAP.keys()), index=0, key=f"vc_bname_{analysis_id}", label_visibility="collapsed")
                if b_name != "Detected Border":
                    spec["border_style"] = BORDER_CSS_MAP[b_name]
                spec["border_hex"] = b3.color_picker("Color", value=spec.get("border_hex", "#0f172a"), key=f"vc_bhex_{analysis_id}", label_visibility="collapsed")

                swap_imgs = st.file_uploader("Swap Images", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"vc_swap_{analysis_id}", label_visibility="collapsed")
                if swap_imgs:
                    uris = [_pil_to_uri(Image.open(io.BytesIO(f.getvalue()))) for f in swap_imgs]
                    for i, p in enumerate(spec["problems"]):
                        p["override_uri"] = uris[i % len(uris)]

                df_in = pd.DataFrame([{"#": p["num"], "Kind": p.get("kind", "fill_box"), "Prompt": p["prompt"], "Ans": p["answer"]} for p in spec["problems"]])
                edited = st.data_editor(df_in, hide_index=True, use_container_width=True, height=150, key=f"vc_editor_{analysis_id}")
                for r_dict, p in zip(edited.to_dict(orient="records"), spec["problems"]):
                    p["kind"] = r_dict["Kind"]
                    p["prompt"] = r_dict["Prompt"]
                    p["answer"] = r_dict["Ans"]

                with st.expander("Detection Overlay"):
                    st.image(spec["overlay_png"], use_container_width=True)

        with t_batch:
            spec = st.session_state.get("vc_spec")
            p1, p2 = st.columns(2, gap="small")
            total_pages = int(p1.number_input("Pages (1–100)", 1, 100, 10, key="vc_pages"))
            seed = int(p2.number_input("Seed", 1, 99999999, 20261224, key="vc_seed"))
            auto_math_mode = st.selectbox(
                "Mode",
                ["Clone Exact Analyzed", "Keep Edited Prompts", "Random Addition", "Random Subtraction", "Mixed (+/-)"],
                key="vc_math_mode",
            )
            n1, n2 = st.columns(2, gap="small")
            num_min = int(n1.number_input("Min", 0, 999, 1, key="vc_min"))
            num_max = int(n2.number_input("Max", 0, 9999, 20, key="vc_max"))
            include_key = st.checkbox("Include Answer Key", value=True, key="vc_inc_key")

            if st.button(f"Generate {total_pages} Pages (8.5×11\")", type="primary", use_container_width=True, disabled=not spec):
                batch_pages = _generate_batch_pages(spec, total_pages, seed, auto_math_mode, num_min, num_max, [])
                st.session_state["vc_ws_pdf"] = HTML(string=build_cloned_pack_html(spec, batch_pages, default_store_name, False), base_url=".").write_pdf()
                st.session_state["vc_key_pdf"] = (
                    HTML(string=build_cloned_pack_html(spec, batch_pages, default_store_name, True), base_url=".").write_pdf()
                    if include_key
                    else None
                )

        with t_gh:
            gh_sec = st.secrets.get("github", {}) if hasattr(st, "secrets") else {}
            gh_repo = st.text_input("Repo (owner/repo)", value=str(gh_sec.get("repo", "")), key="gh_repo")
            g1, g2 = st.columns(2, gap="small")
            gh_branch = g1.text_input("Branch", value=str(gh_sec.get("branch", "main")), key="gh_branch")
            gh_base = g2.text_input("Base Dir", value="assets/images", key="gh_base")
            gh_token = st.text_input("Token", value=str(gh_sec.get("token", "")), type="password", key="gh_token")
            category = st.text_input("Category", value="animals-cats", key="gh_cat")
            gh_files = st.file_uploader("Upload", type=["png", "jpg", "jpeg", "webp", "svg"], accept_multiple_files=True, key="gh_files", label_visibility="collapsed")
            if st.button("Upload to GitHub", type="primary", use_container_width=True, disabled=not (gh_repo and gh_token and gh_files)):
                res = upload_images_to_github(gh_token, gh_repo, gh_branch, gh_base, category, gh_files)
                st.dataframe(pd.DataFrame(res), use_container_width=True, hide_index=True)

    with right:
        spec = st.session_state.get("vc_spec")
        if spec:
            preview_pages = _generate_batch_pages(
                spec=spec,
                total_pages=1,
                seed=int(st.session_state.get("vc_seed", 20261224)),
                auto_math_mode=str(st.session_state.get("vc_math_mode", "Clone Exact Analyzed")),
                num_min=int(st.session_state.get("vc_min", 1)),
                num_max=int(st.session_state.get("vc_max", 20)),
                image_uris=[],
            )
            st.markdown("<div class='vc-box'>", unsafe_allow_html=True)
            st.components.v1.html(build_cloned_pack_html(spec, preview_pages, default_store_name, False), height=730, scrolling=True)
            st.markdown("</div>", unsafe_allow_html=True)

            if st.session_state.get("vc_ws_pdf"):
                d1, d2 = st.columns(2, gap="small")
                d1.download_button("Worksheets PDF (8.5×11\")", data=st.session_state["vc_ws_pdf"], file_name="cloned_worksheets_8.5x11.pdf", mime="application/pdf", use_container_width=True)
                if st.session_state.get("vc_key_pdf"):
                    d2.download_button("Answer Key PDF", data=st.session_state["vc_key_pdf"], file_name="cloned_answer_key.pdf", mime="application/pdf", use_container_width=True)
        else:
            st.info("อัปโหลดภาพใบงานต้นแบบในแท็บ **1. Clone** แล้วกด **Analyze Local (Fast)**")
