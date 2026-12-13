"""게시물 큐 — 매일 Claude(편집장)가 posts/ 에 올린 게시물을 GitHub Actions가 발행·측정해요.

폴더 하나 = 게시물 하나:
  posts/20261201-1930-salary/post.json   ← 기획·원고·썸네일 정보 + 성과 기록
  posts/20261201-1930-salary/01.jpg …    ← 카드 이미지 (Claude가 그려서 올림)

post.json 주요 칸:
  id, when("YYYY-MM-DD HH:MM", 한국 시간), format("card" | "thread"), status
  status: draft(대기) → ready(발행 예약) → published → (error / hold)
  topic, pillar(콘텐츠 기둥), hook_type(훅 종류), cover_style, trend_ref(참고한 트렌드·분석 메모)
  title, caption, threads, slides[{headline, body[]}], cta, cover{style, hook, big, badge, items, sub}
  발행 후 자동 기록: published_at, request_id, instagram{id,url}, threads_post{id,url},
                    metrics{"h24":{…}, "d3":{…}, "d7":{…}}, comments[{text, at}]

이 파일의 명령은 run.py 에서 불러요:
  build <폴더>     카드 이미지 그리기 (Claude가 씀)
  publish-queue    시간 된 ready 게시물 발행 (Actions)
  collect          성과·댓글·계정 팔로워 수집 + data/performance.json 갱신 (Actions)
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from .common import ROOT, Slide, load_config, now, parse_when

POSTS = ROOT / "posts"
DATA = ROOT / "data"
CHECKPOINTS = [("h24", timedelta(hours=24)), ("d3", timedelta(days=3)), ("d7", timedelta(days=7))]


def log(msg: str) -> None:
    print(msg, flush=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, post: dict) -> None:
    path.write_text(json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def all_posts() -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(POSTS.glob("*/post.json")):
        try:
            out.append((p, load(p)))
        except Exception as e:  # noqa: BLE001
            log(f"  ! {p} 읽기 실패: {e}")
    return out


# ── 카드 이미지 그리기 ─────────────────────────
def build(folder: str) -> list[Path]:
    from .render import render_card_news
    cfg = load_config()
    d = ROOT / folder if not Path(folder).is_absolute() else Path(folder)
    post = load(d / "post.json")
    slides = [Slide(s["headline"], list(s.get("body", [])), s.get("kind", "text"), s.get("rows"), s.get("big", ""))
              for s in post.get("slides", [])]
    paths = render_card_news(post["title"], slides, post.get("cta") or "저장해두고 친구에게도 보내주세요",
                             cfg, d, cover=post.get("cover"))
    post["cover_style"] = (post.get("cover") or {}).get("style", post.get("cover_style", ""))
    save(d / "post.json", post)
    log(f"[그리기] {d.name}: {len(paths)}장")
    return paths


# ── 발행 ──────────────────────────────────────
def cycle_start(t: datetime, day: int) -> datetime:
    """업로드 한도 주기 시작일 (예: 매달 28일)."""
    import calendar
    def at(y, m):
        return t.replace(year=y, month=m, day=min(day, calendar.monthrange(y, m)[1]),
                         hour=0, minute=0, second=0, microsecond=0)
    cur = at(t.year, t.month)
    if t >= cur:
        return cur
    y, m = (t.year - 1, 12) if t.month == 1 else (t.year, t.month - 1)
    return at(y, m)


def usage(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    t = now(cfg)
    st = cycle_start(t, int(cfg["publish"].get("cycle_start_day", 1) or 1))
    plats = _platforms(cfg)
    posts = all_posts()
    used = sum(upload_cost(p, plats) for _, p in posts if p.get("status") == "published"
               and str(p.get("published_at", "")) >= st.strftime("%Y-%m-%d %H:%M"))
    scheduled = sum(upload_cost(p, plats) for _, p in posts if p.get("status") == "ready")
    return {"cycle_start": st.strftime("%Y-%m-%d"), "limit": cfg["publish"].get("monthly_limit"),
            "used": used, "scheduled": scheduled,
            "unit": "플랫폼별 업로드 (카드 1편 = 인스타1 + 스레드1 = 2)"}


def _platforms(cfg: dict) -> list[str]:
    return [p for p, on in (("instagram", cfg["publish"]["instagram"]),
                            ("threads", cfg["publish"]["threads"])) if on]


def upload_cost(post: dict, platforms: list[str]) -> int:
    """Upload-Post 한도는 '플랫폼별'로 센다 (2026-12-12 429 오류: 'This upload (2 platforms)').
    카드 1편을 인스타+스레드에 올리면 2회 차감."""
    if post.get("uploads"):
        return int(post["uploads"])
    if post.get("format") == "thread":
        return 1
    return max(1, len(platforms))


def publish_queue(dry_run: bool = False) -> int:
    cfg = load_config()
    t = now(cfg)
    platforms = _platforms(cfg)
    due = []
    for path, post in all_posts():
        when = parse_when(post.get("when", ""), cfg)
        if post.get("status") == "ready" and when and when <= t:
            due.append((path, post))
    log(f"[발행] 지금 올릴 게시물 {len(due)}개")
    if not due:
        return 0
    limit = int(cfg["publish"].get("monthly_limit", 0) or 0)
    start = cycle_start(t, int(cfg["publish"].get("cycle_start_day", 1) or 1)).strftime("%Y-%m-%d %H:%M")
    used = sum(upload_cost(p, platforms) for _, p in all_posts() if p.get("status") == "published"
               and str(p.get("published_at", "")) >= start)
    if limit:
        fit, left = [], limit - used
        for item in due:
            c = upload_cost(item[1], platforms)
            if c <= left:
                fit.append(item)
                left -= c
        if not fit:
            log(f"  - 이번 주기 업로드 한도({limit}회, 플랫폼별)를 다 써서 보류해요 (사용 {used}). 다음 주기까지 대기")
            return 0
        due = fit
    from .uploadpost import UploadPost
    up = None if dry_run else UploadPost()
    n = 0
    for path, post in due[:2]:  # 한 번에 최대 2개 (몰아서 올리지 않기)
        try:
            if dry_run:
                res = {"request_id": "TEST"}
            elif post.get("format") == "thread":
                res = up.text(post.get("threads") or post["title"])
            else:
                files = sorted(path.parent.glob("*.jpg"))
                if not files:
                    raise RuntimeError("카드 이미지가 없어요 (build 먼저)")
                res = up.carousel_files(files, post.get("caption", ""), post.get("threads", ""), platforms,
                                        threads_topic=post.get("threads_topic", ""),
                                        text_first=post.get("threads_layout", "text_first") == "text_first")
            post.update(status="published", published_at=t.strftime("%Y-%m-%d %H:%M"),
                        request_id=res.get("request_id", ""),
                        uploads=1 if post.get("format") == "thread" else len(platforms))
            errs = {k: v for k, v in res.items() if k.endswith("_error")}
            if errs:
                post["publish_errors"] = errs
            n += 1
            log(f"  ✓ {post['id']} 발행")
        except Exception as e:  # noqa: BLE001
            # 한도 초과(429)는 게시물 문제가 아님 → 'hold'로 두고 편집장이 다음 주기에 다시 예약
            limit_hit = "monthly limit" in str(e) or "429" in str(e)
            post.update(status="hold" if limit_hit else "error", error=str(e)[:500])
            log(f"  ✗ {post.get('id')} 발행 실패: {e}")
        save(path, post)
    return n


# ── 성과·댓글 수집 ────────────────────────────
def _num(v):
    return v if isinstance(v, (int, float)) else 0


def collect(dry_run: bool = False) -> None:
    cfg = load_config()
    t = now(cfg)
    from .uploadpost import UploadPost
    up = None if dry_run else UploadPost()
    free = not cfg["publish"].get("collect_reads", True)
    checkpoints = [c for c in CHECKPOINTS if c[0] == "d3"] if free else CHECKPOINTS
    changed = 0
    for path, post in all_posts():
        if post.get("status") != "published" or not post.get("request_id") or post["request_id"] == "TEST":
            continue
        pub = parse_when(post.get("published_at", ""), cfg)
        if not pub:
            continue
        metrics = post.setdefault("metrics", {})
        due = [name for name, delta in checkpoints if name not in metrics and t >= pub + delta]
        # 스레드 수치가 비어서 기록된 체크포인트는 3일 동안 다시 시도 (스레드 조회 일시 실패 대비)
        if post.get("threads_post", {}).get("id"):
            due += [name for name, delta in checkpoints
                    if name in metrics and not metrics[name].get("threads")
                    and pub + delta <= t < pub + delta + timedelta(days=3)]
        need_ids = not free and not post.get("instagram", {}).get("url")
        if not due and not need_ids:
            continue
        if dry_run:
            continue
        try:
            a = up.post_analytics(post["request_id"])
        except Exception as e:  # noqa: BLE001
            log(f"  ! {post['id']} 성과 조회 실패 (다음에 재시도): {e}")
            continue
        plats = a.get("platforms") or {}
        for key, name in (("instagram", "instagram"), ("threads", "threads_post")):
            p = plats.get(key) or {}
            if p.get("platform_post_id") or p.get("post_url"):
                post[name] = {"id": str(p.get("platform_post_id") or ""), "url": p.get("post_url") or ""}
        ig = (plats.get("instagram") or {}).get("post_metrics") or {}
        th = (plats.get("threads") or {}).get("post_metrics") or {}
        for name in due:
            views = _num(ig.get("views")) or _num(ig.get("reach"))
            snap = {
                "at": t.strftime("%Y-%m-%d %H:%M"),
                "views": views, "reach": _num(ig.get("reach")), "likes": _num(ig.get("likes")),
                "comments": _num(ig.get("comments")), "saves": _num(ig.get("saves")),
                "shares": _num(ig.get("shares")), "profile_activity": ig.get("profile_activity") or {},
                "threads": {k: v for k, v in th.items() if isinstance(v, (int, float))},
            }
            if views:
                snap["save_rate"] = round(snap["saves"] / views, 4)
                snap["share_rate"] = round(snap["shares"] / views, 4)
                snap["engage_rate"] = round((snap["likes"] + snap["comments"] + snap["saves"] + snap["shares"]) / views, 4)
            metrics[name] = snap
        # 댓글 (아이디는 저장하지 않고 글만 — 개인정보 보호)
        ig_id = post.get("instagram", {}).get("id")
        if ig_id and not free:
            try:
                cm = up.comments("instagram", ig_id)
                post["comments"] = [{"text": c.get("text", "")[:300], "at": c.get("timestamp", "")}
                                    for c in cm][:50]
            except Exception as e:  # noqa: BLE001
                log(f"  ! {post['id']} 댓글 조회 실패: {e}")
        th_id = post.get("threads_post", {}).get("id")
        if th_id and not free:
            try:
                cm = up.comments("threads", th_id)
                # 글 없는 답글 = 우리 이미지 이어달기(text_first) → 제외
                post["threads_comments"] = [{"text": c.get("text", "")[:300], "at": c.get("timestamp", "")}
                                            for c in cm if (c.get("text") or "").strip()][:50]
            except Exception as e:  # noqa: BLE001
                log(f"  ! {post['id']} 스레드 댓글 조회 실패: {e}")
        save(path, post)
        changed += 1
        log(f"  ✓ {post['id']} 성과 기록 ({', '.join(due) or '주소'})")
    log(f"[성과] 갱신 {changed}개")

    # 계정 팔로워 하루 1번 기록
    DATA.mkdir(exist_ok=True)
    acc_file = DATA / "account.jsonl"
    today = t.strftime("%Y-%m-%d")
    lines = acc_file.read_text(encoding="utf-8").splitlines() if acc_file.exists() else []
    if not dry_run and not free and not any(json.loads(l).get("date") == today for l in lines if l.strip()):
        try:
            prof = up.profile_analytics(["instagram", "threads"])
            row = {"date": today}
            for plat in ("instagram", "threads"):
                d = prof.get(plat) or {}
                row[plat] = {k: d.get(k) for k in ("followers", "reach", "views", "profileViews",
                                                   "likes", "comments", "shares", "saves") if k in d}
            with acc_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            log(f"[계정] 팔로워 기록: {row.get('instagram', {}).get('followers')}")
        except Exception as e:  # noqa: BLE001
            log(f"  ! 계정 분석 조회 실패: {e}")
    export()


# ── 분석용 요약 파일 ──────────────────────────
def _score(m: dict) -> float:
    """썸네일·주제 비교용 점수: 저장·공유를 크게, 좋아요·댓글을 작게. (조회 대비)"""
    v = m.get("views") or 0
    if not v:
        return 0.0
    return (m.get("saves", 0) * 3 + m.get("shares", 0) * 4 + m.get("comments", 0) * 2 + m.get("likes", 0)) / v


def export() -> dict:
    rows, by = [], {"cover_style": {}, "pillar": {}, "hook_type": {}, "hour": {}}
    for _, post in all_posts():
        if post.get("status") != "published":
            continue
        m = post.get("metrics", {})
        best = m.get("d7") or m.get("d3") or m.get("h24") or {}
        hour = (post.get("published_at") or "")[11:13]
        row = {k: post.get(k, "") for k in ("id", "published_at", "format", "topic", "pillar",
                                             "hook_type", "cover_style", "title")}
        row.update(views=best.get("views", 0), saves=best.get("saves", 0), shares=best.get("shares", 0),
                   likes=best.get("likes", 0), comments=best.get("comments", 0),
                   score=round(_score(best), 4), checkpoint=next((c for c in ("d7", "d3", "h24") if c in m), ""),
                   url=post.get("instagram", {}).get("url", ""))
        rows.append(row)
        if best:
            for dim, val in (("cover_style", row["cover_style"]), ("pillar", row["pillar"]),
                             ("hook_type", row["hook_type"]), ("hour", hour)):
                if not val:
                    continue
                s = by[dim].setdefault(val, {"n": 0, "views": 0, "score_sum": 0.0})
                s["n"] += 1
                s["views"] += row["views"]
                s["score_sum"] += row["score"]
    for dim in by.values():
        for s in dim.values():
            s["score"] = round(s.pop("score_sum") / s["n"], 4) if s["n"] else 0
            s["avg_views"] = round(s["views"] / s["n"]) if s["n"] else 0
    acc = []
    f = DATA / "account.jsonl"
    if f.exists():
        acc = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()][-60:]
    out = {"updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "usage": usage(), "posts": rows, "by": by,
           "account": acc}
    DATA.mkdir(exist_ok=True)
    (DATA / "performance.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out
