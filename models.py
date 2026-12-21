"""
models.py
Schema & Validation สำหรับ Worksheet Factory (ป้องกันข้อมูลเพี้ยนก่อนเรนเดอร์ PDF)
"""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class ThemeConfig(BaseModel):
    primary: str = "#2c5aa0"
    accent_bg: str = "#e8f0fb"
    text: str = "#1a1a1a"
    font_family: str = "Nunito"


class LayoutConfig(BaseModel):
    columns: int = Field(2, ge=1, le=3)
    gap: int = Field(22, ge=0, le=60)
    row_gap: int = Field(16, ge=4, le=50)
    font_size: int = Field(12, ge=9, le=18)
    work_space: int = Field(0, ge=0, le=80)
    show_visual: bool = True
    visual_align: str = "left"
    max_svg_height: int = Field(90, ge=40, le=220)
    ak_columns: int = Field(3, ge=1, le=5)

    @field_validator("visual_align")
    @classmethod
    def _valid_align(cls, v: str) -> str:
        return v if v in ("left", "center", "right") else "left"


class MetaConfig(BaseModel):
    title: str
    subtitle: str = ""
    badge: str = ""
    difficulty_label: str = "Standard"
    directions: str = ""
    footer_left: str = "© Your Store · Personal & Classroom Use Only"
    footer_right: str = "worksheet-factory.streamlit.app"
    show_student_info: bool = True
    header_sticker_uri: Optional[str] = None
    watermark_text: Optional[str] = None


class ProblemItem(BaseModel):
    number: int
    question: str
    answer: str
    skill_tag: str = "core"
    weight: float = 1.0
    svg: Optional[str] = None
    sub_svgs: List[str] = Field(default_factory=list)


class WorksheetContext(BaseModel):
    problems: List[ProblemItem]
    theme: ThemeConfig
    layout: LayoutConfig
    meta: MetaConfig
