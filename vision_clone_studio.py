"""
vision_clone_studio.py
Standalone Vision Worksheet Cloner + Batch Generator (1-100 pages, 8.5x11 in, full borders)
+ Categorized GitHub Image Uploader.
Plugs into app.py without modifying existing worksheet generator logic.
"""
import base64
import io
import json
import os
import random
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st
from PIL import Image, ImageOps
from weasyprint import HTML


BORDER_CSS_MAP = {
    "Classic Solid": "2px solid #0f172a",
    "Classic Double": "4px double #0f172a",
    "Thick Frame": "3px solid #0f172a",
    "Dashed Fun": "2.5px dashed #0f172a",
}


def _img_to_data_uri(img: Image.Image, max_side: int = 512) -> str:
    work = img.convert("RGBA").copy()
    w, h = work.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        work = work.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def analyze_worksheet_image(raw_bytes: bytes, default_count: int = 8) -> Dict[str, Any]:
    """
    Heuristic PIL layout analyzer: detects aspect ratio, header band,
    approximate grid rows/cols, and seeds editable problem slots.
    """
    img = Image.open(io.BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    aspect = round(w / max(1, h), 3)
    is_landscape = w > h

    gray = img.convert("L").resize((240, max(1, int(240 * h / max(1, w)))))
    gw, gh = gray.size
    px = gray.load()

    header_ratio = 0.16
    for y in range(int(gh * 0.08), int(gh * 0.35)):
        dark = sum(1 for x in range(gw) if px[x, y] < 140)
        if dark > gw * 0.55:
            header_ratio = round(min(0.28, max(0.12, y / float(gh))), 3)
            break

    cols = 2 if w >= h * 0.70 else 1
    rows = max(2, min(5, (default_count + cols - 1) // cols))
    total_slots = max(default_count, rows * cols)

    problems = []
    for i in range(1, total_slots + 1):
        problems.append(
            {
                "num": i,
                "prompt": f"Solve {i}: ____ + ____ = ?",
                "answer": "",
                "image_category": "general",
                "image_uri": "",
            }
        )

    return {
        "source_size": {"width": w, "height": h, "aspect": aspect, "landscape": is_landscape},
        "header_ratio": header_ratio,
        "title": "Cloned Worksheet",
        "grade_label": "Grade 1",
        "directions": "Directions: Solve each problem and write your answer in the box.",
        "columns": cols,
        "rows": rows,
        "border_name": "Classic Double",
        "border_style": BORDER_CSS_MAP["Classic Double"],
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
    """
    Replicates the cloned layout across 1..100 pages.
    Supports either keeping edited prompts OR auto-randomizing non-repeating math problems.
    """
    rng = random.Random(int(seed))
    base_probs = spec.get("problems", [])
    per_page = max(1, len(base_probs))
    pages: List[Dict[str, Any]] = []

    for p_num in range(1, int(total_pages) + 1):
        seen_expr = set()
        page_probs: List[Dict[str, Any]] = []
        for idx in range(per_page):
            tmpl = base_probs[idx]
            img_uri = image_uris[(p_num + idx) % len(image_uris)] if image_uris else tmpl.get("image_uri", "")

            if auto_math_mode == "Keep Edited Prompts":
                prompt = str(tmpl.get("prompt", ""))
                answer = str(tmpl.get("answer", ""))
            else:
                op = "+"
                if auto_math_mode == "Random Subtraction":
                    op = "-"
                elif auto_math_mode == "Mixed (+/-)":
                    op = rng.choice(["+", "-"])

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
                op_disp = "+" if op == "+" else "−"
                prompt = f"{a} {op_disp} {b} ="
                answer = str(ans_val)

            page_probs.append(
                {
                    "num": idx + 1,
                    "prompt": prompt,
                    "answer": answer,
                    "image_uri": img_uri,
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
    title = str(spec.get("title", "Cloned Worksheet"))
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
                        f"<div style='text-align:center;margin:4px 0;'>"
                        f"<img src='{pr['image_uri']}' style='max-height:{max(40, min(86, row_h - 68))}px;max-width:100%;object-fit:contain;'/>"
                        f"</div>"
                    )
                ans_txt = str(pr.get("answer", "")).strip() if answer_mode else ""
                box_html = (
                    f"<span style='display:inline-block;min-width:62px;height:28px;line-height:26px;"
                    f"padding:0 6px;border:2px solid {ans_color if answer_mode else '#0f172a'};"
                    f"border-radius:6px;background:{'#fff5f5' if answer_mode else '#ffffff'};"
                    f"color:{ans_color};font-weight:800;text-align:center;vertical-align:middle;'>{ans_txt}</span>"
                )
                tds.append(
                    f"<td class='cell' style='width:{col_pct}%;height:{row_h}px;'>"
                    f"<div class='q-num'>{pr.get('num', i+j+1)}.</div>"
                    f"{img_tag}"
                    f"<div class='q-prompt'>{pr.get('prompt', '')} {box_html}</div>"
                    f"</td>"
                )
            rows_html.append(f"<tr>{''.join(tds)}</tr>")

        badge = " · ANSWER KEY" if answer_mode else ""
        hdr_color = ans_color if answer_mode else "#0f172a"
        sub_txt = f"{grade_label} · Set {p['page_num']}" if grade_label else f"Set {p['page_num']}"

        sheets.append(
            f"""
            <section class="sheet">
              <table class="hdr" style="border-bottom-color:{hdr_color};">
                <tr>
                  <td style="text-align:left;vertical-align:middle;">
                    <div class="title">{title}{badge}</div>
                    <div class="sub">{sub_txt}</div>
                  </td>
                  <td style="width:28%;text-align:right;vertical-align:middle;font-weight:700;font-size:10.5pt;">
                    Score: <span style="display:inline-block;width:44px;height:22px;border:1.6px solid #0f172a;border-radius:4px;vertical-align:middle;text-align:center;color:{ans_color};">{len(probs) if answer_mode else ''}</span> / {len(probs)}
                  </td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ___________________________</td>
                  <td style="text-align:right;">Date: ____________</td>
                </tr>
              </table>
              <div class="dir">{directions}</div>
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
  .sheet {{
    width: 8.02in; height: 10.52in;
    border: {border_css}; border-radius: 10px;
    padding: 12px 14px 28px 14px;
    overflow: hidden; page-break-after: always; position: relative;
  }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 2px solid #0f172a; padding-bottom: 6px; margin-bottom: 8px; table-layout: fixed; }}
  .title {{ font-size: 18pt; font-weight: 800; line-height: 1.1; }}
  .sub {{ font-size: 9.5pt; color: #475569; margin-top: 2px; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 7px; }}
  .dir {{ font-weight: 700; font-size: 10.5pt; border-left: 4px solid #0f172a; padding: 4px 10px; margin-bottom: 9px; }}
  table.grid {{ width: 100%; border-collapse: separate; border-spacing: 8px 8px; table-layout: fixed; }}
  td.cell {{
    border: 1.6px solid #0f172a; border-radius: 8px;
    padding: 8px 10px; vertical-align: middle; background: #ffffff; overflow: hidden;
  }}
  .q-num {{ font-size: 11pt; font-weight: 800; color: #475569; margin-bottom: 4px; }}
  .q-prompt {{ font-size: 14pt; font-weight: 800; text-align: center; line-height: 1.25; }}
  .foot {{
    position: absolute; left: 14px; right: 14px; bottom: 7px;
    border-top: 1px solid #64748b; padding-top: 3px; font-size: 8.5pt; color: #475569; overflow: hidden;
  }}
</style></head><body>{''.join(sheets)}</body></html>"""


def generate_python_replicator_code(spec: Dict[str, Any], total_pages: int = 10) -> str:
    safe_spec = {k: v for k, v in spec.items() if k != "problems"}
    safe_spec["problems"] = [
        {k: v for k, v in p.items() if k != "image_uri"} for p in spec.get("problems", [])
    ]
    dumped = json.dumps(safe_spec, ensure_ascii=False, indent=2)
    return (
        "from weasyprint import HTML\n"
        "from vision_clone_studio import _generate_batch_pages, build_cloned_pack_html\n\n"
        f"SPEC = {dumped}\n\n"
        f"pages = _generate_batch_pages(SPEC, total_pages={total_pages}, seed=20261224, "
        "auto_math_mode='Mixed (+/-)', num_min=1, num_max=20, image_uris=[])\n"
        "html = build_cloned_pack_html(SPEC, pages, store_name='Happy Paws Learning', answer_mode=False)\n"
        "HTML(string=html, base_url='.').write_pdf('cloned_pack_8.5x11.pdf')\n"
    )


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
        get_req = urllib.request.Request(f"{api_url}?ref={branch}", headers=headers, method="GET")
        try:
            with urllib.request.urlopen(get_req, timeout=20) as resp:
                existing = json.loads(resp.read().decode("utf-8"))
                sha = existing.get("sha")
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

        put_req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="PUT",
        )
        try:
            with urllib.request.urlopen(put_req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                raw_url = f"https://raw.githubusercontent.com/{owner_repo}/{branch}/{path}"
                results.append(
                    {
                        "file": fname,
                        "status": "updated" if sha else "created",
                        "path": body.get("content", {}).get("path", path),
                        "raw_url": raw_url,
                    }
                )
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")[:180]
            results.append({"file": fname, "status": f"error ({e.code}): {detail}", "path": path})
    return results


def render_vision_clone_studio(default_store_name: str = "Happy Paws Learning") -> None:
    st.subheader("Vision Clone Studio (โคลนต้นฉบับ · สร้าง 1–100 หน้า ขนาด 8.5×11\")")

    tab_clone, tab_gh = st.tabs(["1. วิเคราะห์ภาพ & สร้างใบงานสูงสุด 100 หน้า", "2. อัปโหลดภาพเป็นหมวดขึ้น GitHub"])

    with tab_clone:
        left, right = st.columns([1.05, 1.25], gap="large")
        with left:
            ref_file = st.file_uploader("อัปโหลดภาพใบงานต้นแบบ", type=["png", "jpg", "jpeg", "webp"], key="vc_ref_img")
            slot_count = st.slider("จำนวนกล่องโจทย์ต่อหน้า", 2, 12, 8, key="vc_slots")
            if ref_file is not None and st.button("วิเคราะห์ภาพต้นฉบับ", type="primary", use_container_width=True):
                st.session_state["vc_spec"] = analyze_worksheet_image(ref_file.getvalue(), default_count=slot_count)

            spec: Optional[Dict[str, Any]] = st.session_state.get("vc_spec")
            if spec:
                spec["title"] = st.text_input("หัวข้อใบงาน", value=spec.get("title", "Cloned Worksheet"), key="vc_title")
                spec["grade_label"] = st.text_input("ระดับชั้น", value=spec.get("grade_label", "Grade 1"), key="vc_grade")
                spec["directions"] = st.text_input("คำสั่ง", value=spec.get("directions", ""), key="vc_dir")

                c1, c2 = st.columns(2)
                spec["columns"] = c1.number_input("คอลัมน์", 1, 3, int(spec.get("columns", 2)), key="vc_cols")
                border_name = c2.selectbox(
                    "รูปแบบกรอบ",
                    list(BORDER_CSS_MAP.keys()),
                    index=list(BORDER_CSS_MAP.keys()).index(spec.get("border_name", "Classic Double"))
                    if spec.get("border_name") in BORDER_CSS_MAP
                    else 1,
                    key="vc_border_name",
                )
                spec["border_name"] = border_name
                spec["border_style"] = BORDER_CSS_MAP[border_name]

                st.markdown("**ตั้งค่าสร้างหลายหน้า (8.5×11 นิ้ว)**")
                b1, b2 = st.columns(2)
                total_pages = b1.number_input("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=10, step=1, key="vc_pages")
                seed = b2.number_input("Seed (สุ่มไม่ซ้ำ)", min_value=1, value=20261224, step=1, key="vc_seed")

                auto_math_mode = st.selectbox(
                    "โหมดโจทย์เมื่อสร้างหลายหน้า",
                    ["Keep Edited Prompts", "Random Addition", "Random Subtraction", "Mixed (+/-)"],
                    index=0,
                    key="vc_math_mode",
                )
                num_min, num_max = 1, 20
                if auto_math_mode != "Keep Edited Prompts":
                    n1, n2 = st.columns(2)
                    num_min = int(n1.number_input("เลขต่ำสุด", min_value=0, max_value=999, value=1, key="vc_min"))
                    num_max = int(n2.number_input("เลขสูงสุด", min_value=num_min, max_value=9999, value=20, key="vc_max"))

                include_key = st.checkbox("สร้างหน้า Answer Key แนบท้ายชุด", value=True, key="vc_inc_key")

                swap_imgs = st.file_uploader(
                    "เปลี่ยนภาพประกอบในใบงาน (เลือกได้หลายภาพ)",
                    type=["png", "jpg", "jpeg", "webp"],
                    accept_multiple_files=True,
                    key="vc_swap_imgs",
                )
                image_uris: List[str] = (
                    [_img_to_data_uri(Image.open(io.BytesIO(f.getvalue()))) for f in swap_imgs]
                    if swap_imgs
                    else []
                )

                df_in = pd.DataFrame(
                    [
                        {
                            "num": p["num"],
                            "prompt": p["prompt"],
                            "answer": p["answer"],
                            "image_category": p["image_category"],
                        }
                        for p in spec["problems"]
                    ]
                )
                edited = st.data_editor(df_in, hide_index=True, use_container_width=True, height=180, key="vc_editor")
                for row_dict, p in zip(edited.to_dict(orient="records"), spec["problems"]):
                    p["prompt"] = row_dict["prompt"]
                    p["answer"] = row_dict["answer"]
                    p["image_category"] = row_dict["image_category"]

                with st.expander("ดูโค้ด Python ที่สร้างจากต้นฉบับ"):
                    st.code(generate_python_replicator_code(spec, total_pages=int(total_pages)), language="python")

        with right:
            spec = st.session_state.get("vc_spec")
            if spec:
                preview_pages = _generate_batch_pages(
                    spec=spec,
                    total_pages=1,
                    seed=int(st.session_state.get("vc_seed", 20261224)),
                    auto_math_mode=str(st.session_state.get("vc_math_mode", "Keep Edited Prompts")),
                    num_min=int(st.session_state.get("vc_min", 1)),
                    num_max=int(st.session_state.get("vc_max", 20)),
                    image_uris=image_uris if "image_uris" in locals() else [],
                )
                preview_html = build_cloned_pack_html(
                    spec, preview_pages, store_name=default_store_name, answer_mode=False
                )
                st.components.v1.html(preview_html, height=740, scrolling=True)

                if st.button(
                    f"สร้าง PDF ขนาด 8.5×11\" ({int(st.session_state.get('vc_pages', 10))} หน้า)",
                    type="primary",
                    use_container_width=True,
                    key="vc_gen_pdf",
                ):
                    n_pages = int(st.session_state.get("vc_pages", 10))
                    with st.spinner(f"กำลังสร้างใบงาน {n_pages} หน้า ขนาด 8.5×11\"..."):
                        batch_pages = _generate_batch_pages(
                            spec=spec,
                            total_pages=n_pages,
                            seed=int(st.session_state.get("vc_seed", 20261224)),
                            auto_math_mode=str(st.session_state.get("vc_math_mode", "Keep Edited Prompts")),
                            num_min=int(st.session_state.get("vc_min", 1)),
                            num_max=int(st.session_state.get("vc_max", 20)),
                            image_uris=image_uris if "image_uris" in locals() else [],
                        )
                        ws_html = build_cloned_pack_html(
                            spec, batch_pages, store_name=default_store_name, answer_mode=False
                        )
                        ws_pdf = HTML(string=ws_html, base_url=".").write_pdf()
                        st.session_state["vc_ws_pdf"] = ws_pdf

                        if st.session_state.get("vc_inc_key", True):
                            key_html = build_cloned_pack_html(
                                spec, batch_pages, store_name=default_store_name, answer_mode=True
                            )
                            st.session_state["vc_key_pdf"] = HTML(string=key_html, base_url=".").write_pdf()
                        else:
                            st.session_state["vc_key_pdf"] = None

                if st.session_state.get("vc_ws_pdf"):
                    d1, d2 = st.columns(2)
                    d1.download_button(
                        "ดาวน์โหลด Worksheets PDF (8.5×11\")",
                        data=st.session_state["vc_ws_pdf"],
                        file_name=f"cloned_{int(st.session_state.get('vc_pages', 10))}p_8.5x11.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )
                    if st.session_state.get("vc_key_pdf"):
                        d2.download_button(
                            "ดาวน์โหลด Answer Key PDF",
                            data=st.session_state["vc_key_pdf"],
                            file_name=f"cloned_{int(st.session_state.get('vc_pages', 10))}p_answer_key.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                        )
            else:
                st.info("อัปโหลดภาพใบงานต้นแบบด้านซ้าย แล้วกด **วิเคราะห์ภาพต้นฉบับ**")

    with tab_gh:
        secret_token = ""
        secret_repo = ""
        secret_branch = "main"
        try:
            gh_sec = st.secrets.get("github", {})
            secret_token = str(gh_sec.get("token", ""))
            secret_repo = str(gh_sec.get("repo", ""))
            secret_branch = str(gh_sec.get("branch", "main"))
        except Exception:
            pass

        g1, g2, g3 = st.columns([1.4, 1.4, 0.8])
        gh_repo = g1.text_input("GitHub Repo (owner/repo)", value=secret_repo, key="gh_repo")
        gh_branch = g2.text_input("Branch", value=secret_branch, key="gh_branch")
        gh_base = g3.text_input("Base Folder", value="assets/images", key="gh_base")

        gh_token = st.text_input(
            "GitHub Token (เว้นว่างได้หากตั้งไว้ใน st.secrets['github']['token'])",
            value=secret_token,
            type="password",
            key="gh_token",
        )
        category = st.text_input("หมวดภาพ (เช่น animals-cats, fruits, clocks)", value="animals-cats", key="gh_cat")
        gh_files = st.file_uploader(
            "เลือกภาพที่จะอัปโหลดเข้าหมวดนี้",
            type=["png", "jpg", "jpeg", "webp", "svg"],
            accept_multiple_files=True,
            key="gh_files",
        )

        if st.button("อัปโหลดขึ้น GitHub ตามหมวด", type="primary", disabled=not (gh_repo and gh_token and gh_files)):
            with st.spinner("กำลังอัปโหลดภาพขึ้น GitHub..."):
                res = upload_images_to_github(
                    token=gh_token,
                    repo=gh_repo,
                    branch=gh_branch,
                    base_dir=gh_base,
                    category=category,
                    files=gh_files,
                )
            st.dataframe(pd.DataFrame(res), use_container_width=True, hide_index=True)
