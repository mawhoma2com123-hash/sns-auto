"""자동화 단계: 원고 → 디자인 → 발행 → 성과 수집 → 주간 리포트.

각 단계는 시트의 '상태' 칸을 보고 할 일만 골라서 처리해요.
"""
from __future__ import annotations

import os
import traceback
from datetime import timedelta

from . import ai
from .common import (
    F_CARD, F_REEL, F_THREAD, ROOT,
    S_APPROVED, S_DESIGNED, S_DRAFTED, S_ERROR, S_IDEA, S_MEASURED, S_PUBLISHED, S_SUGGEST,
    format_script, now, parse_script, parse_when, slug_for,
)
from .render import render_card_news

FORMATS = (F_CARD, F_REEL, F_THREAD)


def log(msg: str) -> None:
    print(msg, flush=True)


def _fail(store, row, step: str, err: Exception) -> None:
    log(f"  ✗ {row['_row']}행 {step} 실패: {err}")
    traceback.print_exc()
    store.update(row, {"상태": S_ERROR, "메모": f"[{step} 실패] {err}"[:450]})


# 계정 문제(크레딧 부족·키 오류·사용량 초과)는 글 탓이 아니라서 줄을 "오류"로 바꾸지 않고 멈춰요.
ACCOUNT_ERRORS = ("credit balance", "invalid x-api-key", "authentication_error",
                  "permission_error", "rate_limit", "overloaded", "billing")


def _is_account_error(err) -> bool:
    t = str(err).lower()
    return any(k in t for k in ACCOUNT_ERRORS)


def reset_failed(store, only_account=False) -> int:
    """원고 단계에서 실패한 줄을 다시 '아이디어'로 돌려요."""
    n = 0
    for r in store.rows():
        memo = r.get("메모", "")
        if r["상태"].strip() == S_ERROR and memo.startswith("[원고 실패]"):
            if only_account and not _is_account_error(memo):
                continue
            store.update(r, {"상태": S_IDEA, "메모": ""}); n += 1
    return n


# ── 1. 원고 ─────────────────────────────────────
def step_draft(store, cfg, demo=False) -> None:
    healed = reset_failed(store, only_account=True)
    if healed:
        log(f"[원고] 계정 문제로 멈췄던 {healed}개를 다시 시도해요.")
    todo = [r for r in store.rows()
            if r["상태"].strip() == S_IDEA and r["포맷"].strip() in FORMATS and r["주제"].strip()]
    log(f"[원고] 쓸 게시물 {len(todo)}개")
    if todo and not demo and not os.environ.get("ANTHROPIC_API_KEY"):
        log("  - ANTHROPIC_API_KEY 가 아직 없어서 원고 쓰기는 건너뛰어요.")
        return
    for row in todo:
        try:
            d = ai.draft(row, cfg, demo=demo)
            changes = {"제목": d.get("title", ""), "캡션": d.get("caption", ""),
                       "스레드": d.get("threads", ""), "상태": S_DRAFTED}
            if row["포맷"].strip() == F_CARD:
                changes["원고"] = format_script(d["slides"], d.get("cta", "저장해두고 친구에게도 보내주세요"))
            if row["포맷"].strip() == F_REEL:
                changes["릴스대본"] = d.get("script", "")
            store.update(row, changes)
            log(f"  ✓ {row['_row']}행 「{changes['제목']}」")
        except Exception as e:  # noqa: BLE001 — 한 줄이 실패해도 나머지는 계속
            if _is_account_error(e):
                log(f"  ! Claude 계정 문제로 원고 쓰기를 멈춰요 (시트는 그대로 둠): {str(e)[:200]}")
                log("    → 크레딧 충전이나 키를 확인하면 다음 실행 때 자동으로 이어서 써요.")
                return
            _fail(store, row, "원고", e)


# ── 2. 디자인 (카드뉴스만) ──────────────────────
def step_render(store, cfg) -> None:
    todo = [r for r in store.rows() if r["상태"].strip() == S_APPROVED and r["포맷"].strip() == F_CARD]
    log(f"[디자인] 만들 카드뉴스 {len(todo)}개")
    for row in todo:
        try:
            slides, cta = parse_script(row["원고"])
            if not slides:
                raise ValueError("원고 칸이 비었거나 형식이 달라요 ([2] 큰 글씨 … 형식)")
            folder = f"media/{slug_for(row, cfg)}"
            paths = render_card_news(row["제목"], slides, cta or "저장해두고 친구에게도 보내주세요",
                                     cfg, ROOT / folder)
            store.update(row, {"이미지": folder, "상태": S_DESIGNED})
            log(f"  ✓ {row['_row']}행 → {folder} ({len(paths)}장)")
        except Exception as e:  # noqa: BLE001
            _fail(store, row, "디자인", e)


# ── 3. 발행 ─────────────────────────────────────
def media_base_url() -> str:
    """이미지 공개 주소. GitHub Actions에서는 저장소 주소로 자동 계산."""
    base = os.environ.get("MEDIA_BASE_URL", "").strip()
    if not base and os.environ.get("GITHUB_REPOSITORY"):
        branch = os.environ.get("GITHUB_REF_NAME", "main")
        base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{branch}"
    return base.rstrip("/")


def _ready(row) -> bool:
    fmt, st = row["포맷"].strip(), row["상태"].strip()
    if fmt == F_CARD:
        return st == S_DESIGNED
    if fmt == F_REEL:
        return st == S_APPROVED and bool(row["영상URL"].strip())
    if fmt == F_THREAD:
        return st == S_APPROVED
    return False


def step_publish(store, cfg, dry_run=False) -> None:
    t = now(cfg)
    due = [r for r in store.rows()
           if _ready(r) and (parse_when(r["발행일시"], cfg) or t + timedelta(days=999)) <= t]
    log(f"[발행] 지금 올릴 게시물 {len(due)}개")
    if not due:
        return

    if cfg["publish"].get("backend", "uploadpost") == "uploadpost":
        _publish_uploadpost(store, cfg, due, dry_run)
        return

    ig = th = None
    use_ig, use_th = cfg["publish"]["instagram"], cfg["publish"]["threads"]
    if not dry_run:
        from .meta import Instagram, Threads
        ig = Instagram(cfg) if use_ig else None
        th = Threads() if use_th and os.environ.get("THREADS_ACCESS_TOKEN") else None

    for row in due:
        fmt = row["포맷"].strip()
        changes, notes = {}, []
        try:
            # 인스타그램
            if use_ig and fmt in (F_CARD, F_REEL):
                if fmt == F_CARD:
                    files = sorted((ROOT / row["이미지"]).glob("*.jpg"))
                    urls = [f"{media_base_url()}/{row['이미지']}/{f.name}" for f in files]
                    if dry_run:
                        log(f"  (테스트) 인스타 캐러셀 {len(urls)}장 발행할 예정")
                        changes["인스타ID"] = "TEST"
                    else:
                        changes["인스타ID"] = ig.publish_carousel(urls, row["캡션"])
                else:
                    if dry_run:
                        log("  (테스트) 인스타 릴스 발행할 예정")
                        changes["인스타ID"] = "TEST"
                    else:
                        video = row["영상URL"].strip()
                        if not video.startswith("http"):  # 저장소에 올린 파일 경로 (예: media/reels/1208.mp4)
                            video = f"{media_base_url()}/{video.lstrip('/')}"
                        changes["인스타ID"] = ig.publish_reel(video, row["캡션"])
            # 스레드 (실패해도 인스타 발행은 유지)
            if use_th and row["스레드"].strip():
                try:
                    if dry_run:
                        log("  (테스트) 스레드 글 발행할 예정")
                        changes["스레드ID"] = "TEST"
                    elif th:
                        changes["스레드ID"] = th.publish_text(row["스레드"])
                    else:
                        notes.append("스레드 토큰 없음 — 직접 올려주세요")
                except Exception as e:  # noqa: BLE001
                    notes.append(f"스레드 실패: {e}")
            changes["상태"] = S_PUBLISHED
            if dry_run:
                notes.append("테스트 발행")
            if notes:
                changes["메모"] = " / ".join(notes)[:450]
            store.update(row, changes)
            log(f"  ✓ {row['_row']}행 「{row['제목']}」 발행")
        except Exception as e:  # noqa: BLE001
            _fail(store, row, "발행", e)


def _video_url(row) -> str:
    video = row["영상URL"].strip()
    if not video.startswith("http"):  # 저장소에 올린 파일 경로 (예: media/reels/1208.mp4)
        video = f"{media_base_url()}/{video.lstrip('/')}"
    return video


def _publish_uploadpost(store, cfg, due, dry_run) -> None:
    """Upload-Post 한 번 호출로 인스타·스레드 동시 발행."""
    platforms = [p for p, on in (("instagram", cfg["publish"]["instagram"]),
                                 ("threads", cfg["publish"]["threads"])) if on]
    up = None
    if not dry_run:
        from .uploadpost import UploadPost
        up = UploadPost()
    for row in due:
        fmt = row["포맷"].strip()
        try:
            if dry_run:
                log(f"  (테스트) {fmt} → {', '.join(platforms)} 발행할 예정")
                res = {"request_id": "TEST", "instagram": "TEST", "threads": "TEST"}
            elif fmt == F_CARD:
                files = sorted((ROOT / row["이미지"]).glob("*.jpg"))
                urls = [f"{media_base_url()}/{row['이미지']}/{f.name}" for f in files]
                res = up.carousel(urls, row["캡션"], row["스레드"], platforms)
            elif fmt == F_REEL:
                res = up.reel(_video_url(row), row["캡션"], row["스레드"], platforms)
            else:  # 스레드 글만
                res = up.text(row["스레드"] or row["제목"])
            notes = [v for k, v in res.items() if k.endswith("_error")]
            if dry_run:
                notes.append("테스트 발행")
            changes = {"상태": S_PUBLISHED,
                       # 성과 수집에 쓰는 추적 번호를 인스타ID 칸에 같이 저장
                       "인스타ID": f"{res.get('instagram', '')}|req:{res.get('request_id', '')}",
                       "스레드ID": res.get("threads", "")}
            if notes:
                changes["메모"] = " / ".join(notes)[:450]
            store.update(row, changes)
            log(f"  ✓ {row['_row']}행 「{row['제목']}」 발행")
        except Exception as e:  # noqa: BLE001
            _fail(store, row, "발행", e)


# ── 4. 성과 수집 ────────────────────────────────
def step_insights(store, cfg, dry_run=False) -> None:
    t = now(cfg)
    days = cfg["insights"]["days_after"]
    todo = []
    for r in store.rows():
        when = parse_when(r["발행일시"], cfg)
        ig_id = r["인스타ID"].strip()
        if (r["상태"].strip() == S_PUBLISHED and ig_id and "TEST" not in ig_id
                and when and t >= when + timedelta(days=days)):
            todo.append(r)
    log(f"[성과] 수치 가져올 게시물 {len(todo)}개")
    if not todo or dry_run:
        return
    if cfg["publish"].get("backend", "uploadpost") == "uploadpost":
        from .uploadpost import UploadPost
        client, key = UploadPost(), lambda r: r["인스타ID"].split("req:")[-1].strip()
    else:
        from .meta import Instagram
        client, key = Instagram(cfg), lambda r: r["인스타ID"].strip()
    for row in todo:
        try:
            m = client.insights(key(row))
            views, shares = m.get("views") or 0, m.get("shares") or 0
            rate = f"{shares / views * 100:.2f}%" if views else ""
            store.update(row, {"조회": m["views"], "공유": m["shares"], "저장": m["saved"],
                               "팔로우": m["follows"], "공유율": rate, "상태": S_MEASURED})
            log(f"  ✓ {row['_row']}행 조회 {views} · 공유 {shares}")
        except Exception as e:  # noqa: BLE001
            log(f"  ✗ {row['_row']}행 성과 수집 실패 (다음 실행 때 다시 시도): {e}")


# ── 5. 주간 리포트 ──────────────────────────────
def step_report(store, cfg, demo=False, force=False) -> None:
    t = now(cfg)
    rc = cfg["report"]
    if not force and not (t.weekday() == rc["weekday"] and t.hour == rc["hour"]):
        return
    week_ago = t - timedelta(days=7)
    rows = [r for r in store.rows()
            if r["상태"].strip() == S_MEASURED
            and (parse_when(r["발행일시"], cfg) or t) >= week_ago - timedelta(days=cfg["insights"]["days_after"])]
    log(f"[리포트] 이번 주 성과 {len(rows)}개로 요약")
    if not rows and not demo:
        store.write_report(t.strftime("%Y-%m-%d"), "이번 주 성과가 수집된 게시물이 없어요.")
        return
    lines = "\n".join(
        f"- {r['포맷']} | {r['제목']} | 조회 {r['조회']} 공유 {r['공유']} 저장 {r['저장']} 팔로우 {r['팔로우']}"
        for r in rows)
    result = ai.weekly_report(lines, cfg, demo=demo)
    store.write_report(t.strftime("%Y-%m-%d"), result.get("summary", ""))
    for idea in result.get("ideas", []):
        store.append({"포맷": idea.get("포맷", ""), "주제": idea.get("주제", ""), "상태": S_SUGGEST,
                      "메모": "주간 리포트 제안 — 쓰려면 발행일시 넣고 상태를 '아이디어'로"})
    log(f"  ✓ 리포트 저장, 다음 주 주제 제안 {len(result.get('ideas', []))}개 추가")
