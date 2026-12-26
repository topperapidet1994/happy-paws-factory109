from __future__ import annotations

import base64
import io
import json
import os
from typing import Any, Dict, List, Optional, Tuple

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
    "gemini-4-hydrogen",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash-preview",
]


def get_gemini_api_key(override_key: str = "") -> str:
    if override_key and override_key.strip():
        return override_key.strip()
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        secret_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if secret_key:
            return secret_key
    except Exception:
        pass
    return ""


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


def _discover_available_models(api_key: str) -> List[str]:
    try:
        resp = requests.get(
            f"[https://generativelanguage.googleapis.com/v1beta/models?key=](https://generativelanguage.googleapis.com/v1beta/models?key=){api_key}",
            timeout=15,
        )
        if resp.status_code != 200:
            return []
        items = (resp.json() or {}).get("models") or []
        names: List[str] = []
        for item in items:
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            raw_name = str(item.get("name") or "")
            short_name = raw_name.split("/")[-1]
            if "flash" in short_name or "hydrogen" in short_name:
                names.append(short_name)
        return names
    except Exception:
        return []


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
    base_candidates = [preferred_model] + [m for m in MODEL_CANDIDATES if m != preferred_model]
    models: List[str] = []
    for m in discovered + base_candidates:
        if m and m not in models:
            models.append(m)

    errors: List[str] = []

    for model_name in models:
        url = (
            f"[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/)"
            f"{model_name}:generateContent?key={key}"
        )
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
            resp = requests.post(url, json=payload, timeout=45)
            if resp.status_code in (404, 429):
                errors.append(f"{model_name}: {resp.status_code}")
                continue
            resp.raise_for_status()
            data = resp.json()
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
