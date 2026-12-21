"""
score_tracker.py
สร้างหน้าตารางบันทึกคะแนนและพัฒนาการนักเรียน (Classroom Progress Tracker)
"""
from typing import List


def build_score_tracker_html(
    store_name: str,
    grade: str,
    topics: List[str],
    variants_per_topic: int,
    font_family: str = "Nunito",
    primary_color: str = "#2c5aa0",
) -> str:
    grade_label = "Kindergarten" if grade == "K" else f"Grade {grade}"
    cols = [f"{t} V{v}" for t in topics for v in range(1, variants_per_topic + 1)][:10]
    if not cols:
        cols = ["Set 1", "Set 2", "Set 3", "Set 4"]

    th_cells = "".join(f"<th>{c}</th>" for c in cols)
    td_cells = "".join("<td></td>" for _ in cols)
    student_rows = "\n".join(
        f"<tr><td class='stu'>{i}.</td>{td_cells}<td class='note'></td></tr>"
        for i in range(1, 19)
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  @page {{ size: Letter landscape; margin: 0.45in; }}
  body {{
    font-family: "{font_family}", "Nunito", sans-serif;
    color: #0f172a;
    margin: 0;
    font-size: 9.5pt;
  }}
  .top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    border-bottom: 3px solid {primary_color};
    padding-bottom: 6px;
    margin-bottom: 10px;
  }}
  h1 {{ margin: 0; font-size: 16pt; color: {primary_color}; }}
  .meta {{ color: #475569; font-size: 9.5pt; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 6px; text-align: center; }}
  th {{ background: #f1f5f9; color: {primary_color}; font-weight: 700; }}
  td.stu {{ text-align: left; width: 155px; color: #334155; }}
  td.note {{ width: 110px; }}
  tr:nth-child(even) td {{ background: #fafafa; }}
</style>
</head>
<body>
  <div class="top">
    <h1>Student Score &amp; Progress Tracker ({grade_label})</h1>
    <div class="meta">{store_name} · Teacher: _________________ · Term: _________</div>
  </div>
  <table>
    <thead>
      <tr>
        <th style="text-align:left;">Student Name</th>
        {th_cells}
        <th>Notes</th>
      </tr>
    </thead>
    <tbody>
      {student_rows}
    </tbody>
  </table>
</body>
</html>"""
