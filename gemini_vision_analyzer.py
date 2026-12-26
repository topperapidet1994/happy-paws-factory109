from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass
import http.client
import io
import json
import os
import re
from typing import Any, Dict, Iterator, List, Optional, Tuple
import urllib.error
import urllib.request
from urllib.parse import urlparse

from PIL import Image, ImageOps
import requests
import streamlit as st

from card_pipeline import (
    DetectionResult,
    QuestionCard,
    _clamp_bbox,
    sort_reading_order,
    suppress_nested_boxes,
)

MODEL_CANDIDATES = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-hydrogen",
    "gemini-helium",
]

_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

_VALID_FRAME_STYLES = ("double", "dashed", "rounded")
_VALID_CARD_STYLES = ("rounded", "dashed", "sharp")
_VALID_FONT_PRESETS = ("auto", "penmanship", "noto_thai", "sarabun")
_VALID_MATH_MODES = (
    "mul_2x1",
    "mul_table",
    "add_2d",
    "sub_2d",
    "ten_frame_tf",
    "clock_read",
)


@dataclass
class WorksheetBlueprintSpec:
    title: str = "Multiplication Practice"
    subtitle: str = "Directions: Complete each problem carefully."
    accent_hex: str = "#1E3A5F"
    frame_style: str = "double"       # double | dashed | rounded
    card_style: str = "rounded"       # rounded | dashed | sharp
    font_preset: str = "auto"         # auto | penmanship | noto_thai | sarabun
    cols: int = 4
    rows: int = 5
    math_mode: str = "mul_2x1"        # mul_2x1 | mul_table | add_2d | sub_2d | ten_frame_tf | clock_read
    min_a: int = 12
    max_a: int = 99
    min_b: int = 2
    max_b: int = 9
    show_name_line: bool = True
    show_score_box: bool = True
    source_note: str = "Local Blueprint"


def _contains_thai(text: str) -> bool:
    return any("\u0e00" <= ch <= "\u0e7f" for ch in (text or ""))


def _ensure_english_text(text: str, fallback: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned or _contains_thai(cleaned):
        return fallback
    return cleaned


def _normalize_hex_color(val: Any, fallback: str = "#1E3A5F") -> str:
    s = str(val or "").strip()
    if not s.startswith("#"):
        s = "#" + s
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", s):
        return s.upper()
    return fallback


def _infer_local_blueprint(prompt_th: str) -> WorksheetBlueprintSpec:
    p = (prompt_th or "").lower()
    spec = WorksheetBlueprintSpec(source_note="Local Blueprint")

    if any(k in p for k in ("นาฬิกา", "เวลา", "clock", "time")):
        spec.title = "Telling Time Clocks"
        spec.subtitle = "Directions: Read the time shown on each clock."
        spec.math_mode = "clock_read"
        spec.cols, spec.rows = 3, 4
        spec.accent_hex = "#2B5B84"
        spec.frame_style = "rounded"
    elif any(k in p for k in ("ten frame", "สิบช่อง", "นับรูป", "ป.1", "count")):
        spec.title = "Ten Frame True or False"
        spec.subtitle = "Directions: Count the dots and decide True or False."
        spec.math_mode = "ten_frame_tf"
        spec.cols, spec.rows = 2, 5
        spec.accent_hex = "#2E7D6B"
        spec.frame_style = "dashed"
    elif any(k in p for k in ("บวก", "add", "addition")):
        spec.title = "Addition Practice"
        spec.subtitle = "Directions: Add each pair of numbers carefully."
        spec.math_mode = "add_2d"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1E3A5F"
    elif any(k in p for k in ("ลบ", "sub", "subtraction")):
        spec.title = "Subtraction Practice"
        spec.subtitle = "Directions: Subtract and find each difference."
        spec.math_mode = "sub_2d"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#6D3B6E"
    elif any(k in p for k in ("สูตรคูณ", "แม่", "times table", "table")):
        spec.title = "Times Tables Drill"
        spec.subtitle = "Directions: Find each product accurately."
        spec.math_mode = "mul_table"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1F4E78"
    else:
        spec.title = "Multiplication Practice"
        spec.subtitle = "Directions: Multiply vertically and write each answer."
        spec.math_mode = "mul_2x1"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1E3A5F"

    if any(k in p for k in ("น่ารัก", "เด็ก", "ประ", "สดใส", "cute", "kids")):
        spec.frame_style = "dashed"
        spec.card_style = "rounded"
    if any(k in p for k in ("ลายมือ", "penmanship")):
        spec.font_preset = "penmanship"
    return spec


def _clean_secret(val: str) -> str:
    s = str(val or "").strip().strip('"').strip("'")
    return re.sub(r"\s+", "", s)


def _normalize_gemini_url(url: str) -> str:
    s = str(url or "").strip()
    md_match = re.match(r"^\[([^\]]+)\]\(([^)]+)\)$", s)
    if md_match:
        s = md_match.group(2).strip()
    if s.startswith("[https://"):
        s = s[1:].split("]", 1)[0]
    return s


def get_gemini_api_key(override_key: str = "") -> str:
    if override_key and _clean_secret(override_key):
        return _clean_secret(override_key)
    env_key = _clean_secret(os.environ.get("GEMINI_API_KEY", ""))
    if env_key:
        return env_key
    try:
        secret_key = _clean_secret(str(st.secrets.get("GEMINI_API_KEY", "")))
        if secret_key:
            return secret_key
    except Exception:
        pass
    return ""


def _sanitize_proxies(proxies: Dict[str, str]) -> Dict[str, str]:
    clean: Dict[str, str] = {}
    for k, v in (proxies or {}).items():
        ks = str(k or "").strip()
        vs = str(v or "").strip()
        if not ks or not vs:
            continue
        if ks.startswith("[") or vs.startswith("["):
            continue
        if "://" not in vs:
            continue
        clean[ks] = vs
    return clean


def _build_no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=None),
    )


@contextmanager
def _isolated_no_proxy_env() -> Iterator[None]:
    proxy_keys = [k for k in list(os.environ.keys()) if "proxy" in k.lower()]
    saved_env = {k: os.environ.get(k) for k in proxy_keys}
    orig_getproxies = urllib.request.getproxies
    orig_opener = urllib.request._opener
    try:
        for k in proxy_keys:
            os.environ.pop(k, None)
        urllib.request.getproxies = lambda: {}  # type: ignore[assignment]
        urllib.request.install_opener(_build_no_proxy_opener())
        yield
    finally:
        urllib.request._opener = orig_opener
        urllib.request.getproxies = orig_getproxies  # type: ignore[assignment]
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _prepare_jpeg_b64(image_bytes: bytes, max_side: int = 1600) -> Tuple[str, Tuple[int, int]]:
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.LANCZOS,
        )
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return base64.b64encode(buf.getvalue()).decode("ascii"), (w, h)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def _https_client_request(
    method: str,
    url: str,
    headers: Dict[str, str],
    body_bytes: Optional[bytes],
    timeout: int = 45,
) -> Tuple[int, str]:
    parsed = urlparse(url)
    host = parsed.hostname or "generativelanguage.googleapis.com"
    port = parsed.port or 443
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")

    req_headers = dict(headers)
    req_headers.setdefault("Host", host)
    req_headers.setdefault("Connection", "close")

    conn = http.client.HTTPSConnection(host, port=port, timeout=timeout)
    try:
        conn.request(method, path, body=body_bytes, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        return int(resp.status), raw
    finally:
        conn.close()


def _request_gemini(
    method: str,
    url: str,
    headers: Dict[str, str],
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 45,
) -> Tuple[int, str]:
    clean_url = _normalize_gemini_url(url)
    body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    errs: List[str] = []

    with _isolated_no_proxy_env():
        session = requests.Session()
        session.trust_env = False
        session.proxies = {}
        try:
            resp = session.request(method, clean_url, headers=headers, data=body_bytes, timeout=timeout)
            return resp.status_code, resp.text
        except Exception as exc:
            errs.append(f"requests: {exc}")
        finally:
            session.close()

        try:
            opener = _build_no_proxy_opener()
            req = urllib.request.Request(clean_url, data=body_bytes, headers=headers, method=method)
            with opener.open(req, timeout=timeout) as r:
                status = int(getattr(r, "status", 200) or 200)
                return status, r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return int(e.code), e.read().decode("utf-8", errors="replace")
        except Exception as exc2:
            errs.append(f"urllib: {exc2}")

        try:
            return _https_client_request(method, clean_url, headers=headers, body_bytes=body_bytes, timeout=timeout)
        except Exception as exc3:
            errs.append(f"https.client: {exc3}")
            raise RuntimeError(" | ".join(errs)) from exc3


def _discover_available_models(api_key: str) -> List[str]:
    url = _GEMINI_BASE
    headers = {"x-goog-api-key": api_key}
    try:
        status_code, raw_json = _request_gemini("GET", url, headers=headers, timeout=15)
        if status_code != 200:
            return []
        items = (json.loads(raw_json) or {}).get("models") or []
        names: List[str] = []
        for item in items:
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            raw_name = str(item.get("name") or "")
            short_name = raw_name.split("/")[-1].strip()
            if any(k in short_name for k in ("flash", "hydrogen", "helium", "carbon", "neon")):
                names.append(short_name)
        return names
    except Exception:
        return []


def design_worksheet_blueprint_with_gemini(
    prompt_th: str,
    api_key: str = "",
    preferred_model: str = "gemini-3.8-flash",
    ref_image_bytes: Optional[bytes] = None,
) -> Tuple[WorksheetBlueprintSpec, str]:
    fallback = _infer_local_blueprint(prompt_th)
    key = get_gemini_api_key(api_key)
    if not key:
        return fallback, "Local Blueprint (English output enforced; no GEMINI_API_KEY)"

    system_prompt = (
        "You are a master printable worksheet designer for US Letter (8.5x11 in) educational packs.\n"
        "The user may describe the worksheet in Thai, but ALL worksheet output fields "
        "(title, subtitle) MUST be written in natural English ONLY—never Thai.\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "title": "English worksheet title",\n'
        '  "subtitle": "Directions: concise English directions",\n'
        '  "accent_hex": "#1E3A5F",\n'
        '  "frame_style": "double | dashed | rounded",\n'
        '  "card_style": "rounded | dashed | sharp",\n'
        '  "font_preset": "auto | penmanship | noto_thai | sarabun",\n'
        '  "cols": 4,\n'
        '  "rows": 5,\n'
        '  "math_mode": "mul_2x1 | mul_table | add_2d | sub_2d | ten_frame_tf | clock_read",\n'
        '  "min_a": 12, "max_a": 99, "min_b": 2, "max_b": 9,\n'
        '  "show_name_line": true,\n'
        '  "show_score_box": true\n'
        "}\n"
        "Rules: cols in [1..5], rows in [2..8], English only, no markdown."
    )

    parts: List[Dict[str, Any]] = [{"text": f"{system_prompt}\n\nUser description: {prompt_th}"}]
    if ref_image_bytes:
        b64_img, _ = _prepare_jpeg_b64(ref_image_bytes, max_side=1280)
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64_img}})

    discovered = _discover_available_models(key)
    pref = _clean_secret(preferred_model)
    base_candidates = [pref] + [m for m in MODEL_CANDIDATES if m != pref]
    models: List[str] = []
    for m in discovered + base_candidates:
        m_clean = re.sub(r"[^A-Za-z0-9._-]", "", m or "")
        if m_clean and m_clean not in models:
            models.append(m_clean)

    headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    errors: List[str] = []

    for model_name in models:
        url = f"{_GEMINI_BASE}/{model_name}:generateContent"
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.35, "responseMimeType": "application/json"},
        }
        try:
            status_code, resp_text = _request_gemini("POST", url, headers=headers, payload=payload, timeout=40)
            if status_code in (400, 401, 403, 404, 429):
                detail = (resp_text or "")[:120].replace("\n", " ")
                errors.append(f"{model_name}: {status_code} {detail}")
                if status_code in (401, 403):
                    break
                continue
            if status_code >= 400:
                errors.append(f"{model_name}: HTTP {status_code}")
                continue
            data = json.loads(resp_text)
            cands = data.get("candidates") or []
            raw_parts = ((cands[0] or {}).get("content") or {}).get("parts") or []
            raw_json = "".join(str(p.get("text", "")) for p in raw_parts if isinstance(p, dict))
            obj = _extract_json_object(raw_json)

            frame_style = str(obj.get("frame_style") or fallback.frame_style).strip()
            card_style = str(obj.get("card_style") or fallback.card_style).strip()
            font_preset = str(obj.get("font_preset") or fallback.font_preset).strip()
            math_mode = str(obj.get("math_mode") or fallback.math_mode).strip()

            spec = WorksheetBlueprintSpec(
                title=_ensure_english_text(obj.get("title"), fallback.title)[:80],
                subtitle=_ensure_english_text(obj.get("subtitle"), fallback.subtitle)[:120],
                accent_hex=_normalize_hex_color(obj.get("accent_hex"), fallback.accent_hex),
                frame_style=frame_style if frame_style in _VALID_FRAME_STYLES else fallback.frame_style,
                card_style=card_style if card_style in _VALID_CARD_STYLES else fallback.card_style,
                font_preset=font_preset if font_preset in _VALID_FONT_PRESETS else fallback.font_preset,
                cols=max(1, min(5, int(obj.get("cols", fallback.cols) or fallback.cols))),
                rows=max(2, min(8, int(obj.get("rows", fallback.rows) or fallback.rows))),
                math_mode=math_mode if math_mode in _VALID_MATH_MODES else fallback.math_mode,
                min_a=max(1, int(obj.get("min_a", fallback.min_a) or fallback.min_a)),
                max_a=max(2, int(obj.get("max_a", fallback.max_a) or fallback.max_a)),
                min_b=max(1, int(obj.get("min_b", fallback.min_b) or fallback.min_b)),
                max_b=max(2, int(obj.get("max_b", fallback.max_b) or fallback.max_b)),
                show_name_line=bool(obj.get("show_name_line", True)),
                show_score_box=bool(obj.get("show_score_box", True)),
                source_note=f"Gemini ({model_name})",
            )
            if spec.max_a < spec.min_a:
                spec.min_a, spec.max_a = spec.max_a, spec.min_a
            if spec.max_b < spec.min_b:
                spec.min_b, spec.max_b = spec.max_b, spec.min_b
            return spec, f"Designed by {model_name} (English enforced)"
        except Exception as exc:
            errors.append(f"{model_name}: {exc}")

    return fallback, "Fallback Blueprint (" + " | ".join(errors[:3]) + ")"


def analyze_with_gemini(
    image_bytes: bytes,
    api_key: str = "",
    preferred_model: str = "gemini-3.8-flash",
) -> Tuple[Optional[DetectionResult], str]:
    key = get_gemini_api_key(api_key)
    if not key:
        return None, "ยังไม่ได้ตั้ง GEMINI_API_KEY (ใส่ใน Secrets, Env หรือช่องกรอกในหน้า Studio)"

    b64_img, orig_size = _prepare_jpeg_b64(image_bytes)
    prompt = (
        "Analyze this elementary math worksheet image and return ONLY valid JSON with this schema:\n"
        "{\n"
        '  "title": "short worksheet title",\n'
        '  "layout": "e.g. 5 rows x 2 cols",\n'
        '  "cards": [\n'
        "    {\n"
        '      "qid": 1,\n'
        '      "bbox": [x0, y0, x1, y1],\n'
        '      "kind": "ten_frame_tf | ten_frame | clock_read | clock_draw | picture_count | fraction_bar | compare_boxes | math_card",\n'
        '      "detected_text": "concise summary of problem/question",\n'
        '      "dots_count": 0,\n'
        '      "shown_value": 0,\n'
        '      "has_tf": false,\n'
        '      "answer": ""\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Rules: bbox values must be normalized floats in [0, 1]. Order cards in reading order. No markdown."
    )

    discovered = _discover_available_models(key)
    pref = _clean_secret(preferred_model)
    base_candidates = [pref] + [m for m in MODEL_CANDIDATES if m != pref]
    models: List[str] = []
    for m in discovered + base_candidates:
        m_clean = re.sub(r"[^A-Za-z0-9._-]", "", m or "")
        if m_clean and m_clean not in models:
            models.append(m_clean)

    errors: List[str] = []
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": key,
    }

    for model_name in models:
        url = f"{_GEMINI_BASE}/{model_name}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        try:
            status_code, resp_text = _request_gemini("POST", url, headers=headers, payload=payload, timeout=45)
            if status_code in (400, 401, 403, 404, 429):
                detail = (resp_text or "")[:140].replace("\n", " ")
                errors.append(f"{model_name}: {status_code} {detail}")
                if status_code in (401, 403):
                    break
                continue
            if status_code >= 400:
                raise RuntimeError(f"HTTP {status_code}: {(resp_text or '')[:140]}")
            data = json.loads(resp_text)
            candidates = data.get("candidates") or []
            parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
            parsed = _extract_json_object(text)

            raw_cards = parsed.get("cards") or []
            bboxes: List[Any] = []
            meta_list: List[Dict[str, Any]] = []
            for idx, item in enumerate(raw_cards, start=1):
                if not isinstance(item, dict):
                    continue
                bb = item.get("bbox")
                if not (isinstance(bb, (list, tuple)) and len(bb) == 4):
                    continue
                clamped = _clamp_bbox((bb[0], bb[1], bb[2], bb[3]))
                bboxes.append(clamped)
                meta_list.append(
                    {
                        "qid": int(item.get("qid", idx)),
                        "kind": str(item.get("kind", "math_card")).strip() or "math_card",
                        "detected_text": str(item.get("detected_text", "")).strip(),
                        "dots_count": max(0, min(20, int(item.get("dots_count", 0) or 0))),
                        "shown_value": max(0, min(20, int(item.get("shown_value", 0) or 0))),
                        "has_tf": bool(item.get("has_tf", False)),
                        "answer": str(item.get("answer", "")).strip(),
                    }
                )

            dedup_boxes = suppress_nested_boxes(bboxes, containment_thresh=0.72)
            ordered_boxes = sort_reading_order(dedup_boxes)

            cards: List[QuestionCard] = []
            for i, box in enumerate(ordered_boxes, start=1):
                m = meta_list[i - 1] if i - 1 < len(meta_list) else {}
                kind = m.get("kind", "math_card")
                has_tf = bool(m.get("has_tf", False))
                cards.append(
                    QuestionCard(
                        qid=i,
                        card_bbox=box,
                        kind=kind,
                        visual_bbox=box,
                        dots_count=int(m.get("dots_count", 0)),
                        shown_value=int(m.get("shown_value", 0)),
                        detected_text=m.get("detected_text", kind),
                        has_tf=has_tf,
                        options=["True", "False"] if has_tf else [],
                        answer=m.get("answer", ""),
                        confidence=0.95,
                        debug_label=f"#{i} {kind}",
                    )
                )

            title = str(parsed.get("title") or "Gemini Detected Worksheet").strip()
            layout = str(parsed.get("layout") or f"{len(cards)} cards").strip()
            warnings = [] if cards else ["Gemini ไม่ได้ส่งกรอบการ์ดกลับมา"]
            return (
                DetectionResult(
                    page_size=orig_size,
                    detected_title=title,
                    detected_layout=layout,
                    cards=cards,
                    warnings=warnings,
                ),
                f"สำเร็จด้วย {model_name}",
            )
        except Exception as exc:
            errors.append(f"{model_name}: {exc}")

    return None, "เรียก Gemini ไม่สำเร็จ (" + " | ".join(errors) + ")"
