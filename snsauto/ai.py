"""Claude로 원고·캡션·스레드 글·릴스 대본·주간 리포트 만들기."""
from __future__ import annotations

import json
import re

from .common import F_CARD, F_REEL, F_THREAD, env

STYLE = (
    "말투: 친구한테 알려주듯 해요체. 이모지 쓰지 않기. "
    "확실하지 않은 금액·날짜·제도 이름은 문장 끝에 [확인필요]를 붙이기. "
    "출력은 JSON 하나만, 다른 말 없이."
)


def _card_prompt(row: dict, cfg: dict) -> str:
    a, n = cfg["account"], cfg["ai"]["slides"]
    body_slides = n - 2  # 표지·마지막 장 제외
    return f"""너는 {a['audience']} 대상 {a['topic']} 인스타 계정의 에디터야.
주제: {row['주제']}
참고 제목(비어 있으면 새로 지어): {row.get('제목', '')}

{n}장짜리 카드뉴스 원고를 써줘.
- title: 표지 제목. 숫자 + 손해/이득이 들어가고 22자 이내. 가장 중요한 단어 하나를 **이렇게** 감싸기
- slides: 본문 {body_slides}장. 첫 장은 "이런 사람 꼭 보세요"(대상 3가지), 나머지는 항목 하나씩
  - headline: 15자 이내 큰 글씨
  - body: 설명 2~3줄, 줄마다 25자 이내
- cta: 마지막 장 문구 (저장/공유를 부르는 한 문장)
- caption: 검색 키워드 3개를 자연스럽게 넣은 캡션, 마지막 줄은 댓글을 부르는 질문, 해시태그 2개
- threads: 같은 내용을 스레드용 텍스트로. 첫 줄은 숫자/궁금증 훅, 한 줄에 하나씩 목록, 500자 이내, 마지막은 질문, 반말
{STYLE}
형식: {{"title": "", "slides": [{{"headline": "", "body": ["", ""]}}], "cta": "", "caption": "", "threads": ""}}"""


def _reel_prompt(row: dict, cfg: dict) -> str:
    a = cfg["account"]
    return f"""주제: {row['주제']}
{a['audience']}이 "이거 나잖아" 하고 친구에게 보내고 싶어지는 15~25초 공감 상황극 릴스를 기획해줘.
- title: 영상 첫 화면 자막 (상황 설명 한 줄)
- script: 장면 3~5개. 각 장면을 "장면1) 행동 / 대사 / 자막" 형식으로 줄바꿈해서. 혼자 폰으로 찍을 수 있게(1인 2역 가능). 마지막은 반전 또는 현실 공감 한 방
- caption: 친구 태그를 부르는 한 문장 + 프로필 유도 문구 + 해시태그 2개
- threads: 같은 상황을 스레드용 공감 글로. 반말, 300자 이내, 마지막은 질문
{STYLE}
형식: {{"title": "", "script": "", "caption": "", "threads": ""}}"""


def _thread_prompt(row: dict, cfg: dict) -> str:
    a = cfg["account"]
    return f"""주제: {row['주제']}
{a['audience']} 대상 스레드 글을 써줘. 첫 줄은 숫자나 궁금증으로 스크롤을 멈추게, 한 줄에 메시지 하나, 목록형, 500자 이내, 마지막은 대화를 여는 질문, 반말.
{STYLE}
형식: {{"title": "", "threads": ""}}"""


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("AI 응답에서 JSON을 찾지 못했어요:\n" + text[:300])
    return json.loads(m.group(0))


def ask(prompt: str, cfg: dict, max_tokens: int = 2500) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    msg = client.messages.create(
        model=cfg["ai"]["model"],
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def draft(row: dict, cfg: dict, demo: bool = False) -> dict:
    """포맷에 맞는 원고를 dict로 돌려줘요."""
    fmt = row["포맷"].strip()
    if demo:
        return _demo(fmt, row)
    prompt = {F_CARD: _card_prompt, F_REEL: _reel_prompt, F_THREAD: _thread_prompt}[fmt](row, cfg)
    return _parse_json(ask(prompt, cfg))


def weekly_report(rows_text: str, cfg: dict, demo: bool = False) -> dict:
    if demo:
        return {"summary": "(데모) 이번 주 성과 데이터가 아직 없어요.", "ideas": []}
    prompt = f"""{cfg['account']['audience']} 대상 {cfg['account']['topic']} 계정의 이번 주 게시물 성과야.
{rows_text}

공유율(공유÷조회)과 저장률(저장÷조회) 기준으로 잘된 2개와 안 된 2개를 골라 왜 그런지 가설을 한 줄씩 쓰고,
다음 주에 해볼 주제 5개를 제안해줘. 각 주제는 포맷(카드뉴스/릴스/스레드)과 함께.
출력은 JSON 하나만: {{"summary": "여러 줄 텍스트", "ideas": [{{"포맷": "", "주제": ""}}]}}"""
    return _parse_json(ask(prompt, cfg))


# ── 데모용 (API 키 없이 흐름 테스트) ──────────────
def _demo(fmt: str, row: dict) -> dict:
    if fmt == F_CARD:
        return {
            "title": "한 달에 **5만 원** 새는 구독 서비스 체크리스트",
            "slides": [
                {"headline": "이런 사람 꼭 보세요", "body": ["구독 서비스 3개 이상 쓰는 사람", "카드 명세서 안 보는 사람", "무료 체험 해지 자주 까먹는 사람"]},
                {"headline": "1. OTT 겹치기", "body": ["보는 건 하나인데 결제는 셋?", "이번 달 본 것만 남기고 해지해요"]},
                {"headline": "2. 무료 체험 자동결제", "body": ["체험 끝나면 바로 유료 전환돼요", "가입한 날 캘린더에 해지일 적기"]},
                {"headline": "3. 연간 결제 잊은 앱", "body": ["1년에 한 번이라 기억이 안 나요", "앱스토어 구독 목록에서 확인"]},
                {"headline": "4. 안 쓰는 클라우드", "body": ["용량 추가 결제, 진짜 필요해요?", "사진 정리만 해도 무료로 충분"]},
                {"headline": "5. 멤버십 중복", "body": ["통신사·카드 혜택에 이미 있을 수도", "혜택 겹치는지 한 번만 확인"]},
            ],
            "cta": "저장해두고 이번 주말에 하나씩 해지해요",
            "caption": "구독료 정리, 사회초년생 고정비 줄이기의 시작이에요.\n이번 달 카드 명세서 열어보고 구독 서비스부터 체크해보세요.\n\n여러분은 구독 몇 개 쓰고 있어요?\n\n#고정비줄이기 #사회초년생",
            "threads": "구독료로 매달 5만 원 날리는 중일 수도 있음\n\nOTT 2개 이상 → 하나만 남기기\n무료 체험 → 가입한 날 해지일 적기\n연간 결제 → 앱스토어 구독 목록 확인\n클라우드 → 사진 정리 먼저\n멤버십 → 통신사·카드 혜택 겹치는지\n\n너는 구독 몇 개 쓰고 있어?",
        }
    if fmt == F_REEL:
        return {
            "title": "첫 월급날 통장 확인한 사회초년생",
            "script": "장면1) 출근길, 폰 알림 보고 미소 / \"드디어 월급!\" / 자막: 첫 월급날 아침\n장면2) 점심에 친구들한테 쏨 / \"오늘은 내가 살게\" / 자막: 기분 최고\n장면3) 저녁, 월세·카드값 자동이체 알림 연속 / (말없이 표정 굳음) / 자막: 오후 6시\n장면4) 통장 잔고 화면 클로즈업 / \"…어디 갔지?\" / 자막: 월급은 스쳐갈 뿐",
            "caption": "첫 월급 받은 친구 태그하기\n월급 지키는 법은 프로필에 정리해뒀어요\n\n#사회초년생 #첫월급",
            "threads": "첫 월급 들어온 날 아침엔 부자였는데\n저녁에 자동이체 알림 4개 연속으로 오니까 현실 자각함\n\n다들 첫 월급 어디에 썼어?",
        }
    return {"title": row.get("주제", ""), "threads": f"{row.get('주제', '')}\n\n(데모 글)\n\n너는 어떻게 생각해?"}
