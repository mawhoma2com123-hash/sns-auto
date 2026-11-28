"""설정 읽기, 시간 계산, 원고 파싱 같은 공통 도구."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parent.parent

# 시트 칸 이름 (구글 시트 1행과 똑같아야 함)
COLUMNS = [
    "발행일시", "포맷", "주제", "제목", "원고", "캡션", "스레드", "릴스대본",
    "상태", "이미지", "영상URL", "인스타ID", "스레드ID",
    "조회", "공유", "저장", "팔로우", "공유율", "메모",
]

# 상태 흐름
S_SUGGEST = "제안"        # 주간 리포트가 제안한 주제 (사람이 골라서 '아이디어'로 바꿈)
S_IDEA = "아이디어"
S_DRAFTED = "원고완료"
S_APPROVED = "승인"       # ← 사람이 직접 바꾸는 유일한 단계
S_DESIGNED = "디자인완료"
S_PUBLISHED = "발행완료"
S_MEASURED = "성과수집완료"
S_ERROR = "오류"

F_CARD = "카드뉴스"
F_REEL = "릴스"
F_THREAD = "스레드"


def load_config() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def tz(cfg: dict) -> ZoneInfo:
    return ZoneInfo(cfg["publish"]["timezone"])


def now(cfg: dict) -> datetime:
    return datetime.now(tz(cfg))


def parse_when(value: str, cfg: dict) -> datetime | None:
    """'2026-12-07 19:30' → 한국 시간 datetime. 비어 있거나 형식이 틀리면 None."""
    value = (value or "").strip().replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=tz(cfg))
        except ValueError:
            continue
    return None


def slug_for(row: dict, cfg: dict) -> str:
    """이미지 폴더 이름: 발행일시 기준 (예: 20261207-1930)."""
    when = parse_when(row.get("발행일시", ""), cfg)
    if when:
        return when.strftime("%Y%m%d-%H%M")
    return f"row{row['_row']}"


def env(name: str, required: bool = True) -> str | None:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise RuntimeError(f"환경변수 {name} 가 비어 있어요. README의 '비밀값 등록'을 확인하세요.")
    return value or None


# ── 원고 형식 ──────────────────────────────────
# 시트의 '원고' 칸은 사람이 읽고 고치기 쉽게 이렇게 저장해요:
#
#   [2] 이런 사람 꼭 보세요
#   구독 서비스 3개 이상
#   ...
#   [3] 큰 글씨 한 줄
#   설명 줄 1
#   설명 줄 2
#
# [번호] 뒤가 큰 글씨, 그 아래 줄들이 설명이에요.

@dataclass
class Slide:
    headline: str
    body: list[str]
    kind: str = "text"      # text | list | table(비교표) | stat(큰 숫자)
    rows: list = None       # table: [["항목","A","B"], [...]] 첫 줄은 머리글
    big: str = ""           # stat: 크게 보여줄 숫자 (예: "17%")


_MARK = re.compile(r"^\s*\[(\d+)\]\s*(.*)$")
_LAST = re.compile(r"^\s*\[마지막\]\s*(.*)$")


def parse_script(text: str) -> tuple[list[Slide], str]:
    """원고 칸 → (본문 장 목록, 마지막 장 문구)."""
    slides: list[Slide] = []
    cta = ""
    for line in (text or "").splitlines():
        last = _LAST.match(line)
        m = _MARK.match(line)
        if last:
            cta = last.group(1).strip()
        elif m:
            slides.append(Slide(headline=m.group(2).strip(), body=[]))
        elif line.strip() and slides and not cta:
            slides[-1].body.append(line.strip().lstrip("-• ").strip())
    return slides, cta


def format_script(slides: list[dict], cta: str) -> str:
    out = []
    for i, s in enumerate(slides, start=2):
        out.append(f"[{i}] {s['headline'].strip()}")
        out.extend(line.strip() for line in s.get("body", []) if line.strip())
    out.append(f"[마지막] {cta.strip()}")
    return "\n".join(out)
