"""실행 파일.

사용법 (터미널):
  python run.py --local --demo setup draft          # 테스트: API 키 없이 원고 만들기
  python run.py --local approve-all render          # 테스트: 전부 승인 처리하고 카드뉴스 그리기
  python run.py setup                               # 실제: 구글 시트에 칸 이름 + 21개 일정 넣기
  python run.py draft render                        # 실제: 원고 쓰고 승인된 것 디자인
  python run.py publish insights report             # 실제: 발행·성과 수집·리포트

GitHub Actions가 매시간 자동으로 실행하니까, 평소엔 직접 칠 일이 없어요.
"""
from __future__ import annotations

import argparse
import csv
import sys

from snsauto import steps
from snsauto.common import COLUMNS, ROOT, S_APPROVED, S_DRAFTED, load_config
from snsauto.store import open_store


def setup(store, local: bool) -> None:
    if not local:
        store.ensure_header()
    if store.rows():
        print("[준비] 시트에 이미 내용이 있어서 샘플 일정은 넣지 않았어요.")
        return
    with open(ROOT / "calendar_sample.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        store.append({c: r.get(c, "") for c in COLUMNS})
    print(f"[준비] 30일 일정 {len(rows)}개를 넣었어요.")


def approve_all(store) -> None:
    """테스트용: 원고완료를 전부 승인으로."""
    n = 0
    for r in store.rows():
        if r["상태"].strip() == S_DRAFTED:
            store.update(r, {"상태": S_APPROVED}); n += 1
    print(f"[테스트] {n}개 승인 처리")


def main() -> int:
    p = argparse.ArgumentParser(description="SNS 콘텐츠 자동화")
    p.add_argument("steps", nargs="+",
                   choices=["setup", "draft", "render", "publish", "insights", "report", "approve-all", "retry",
                            "build", "publish-queue", "collect", "export", "check-key"])
    p.add_argument("--dir", default="", help="build 할 게시물 폴더 (예: posts/20261201-1930-salary)")
    p.add_argument("--local", action="store_true", help="구글 시트 대신 data/calendar.csv 사용 (발행은 테스트로만)")
    p.add_argument("--demo", action="store_true", help="AI 대신 예시 원고 사용 (API 키 불필요)")
    p.add_argument("--dry-run", action="store_true", help="실제로 올리지 않고 흉내만")
    p.add_argument("--force-report", action="store_true", help="요일·시간 상관없이 리포트 실행")
    a = p.parse_args()

    cfg = load_config()
    queue_cmds = {"build", "publish-queue", "collect", "export", "check-key"}
    if set(a.steps) <= queue_cmds:  # 새 방식: 시트 없이 posts/ 폴더만 사용
        from snsauto import postqueue as q
        for s in a.steps:
            if s == "build":
                q.build(a.dir)
            elif s == "publish-queue":
                q.publish_queue(dry_run=a.dry_run)
            elif s == "collect":
                q.collect(dry_run=a.dry_run)
            elif s == "export":
                q.export()
            elif s == "check-key":
                from snsauto.uploadpost import UploadPost
                print("[키 확인]", UploadPost().check())
        return 0
    store = open_store(a.local)
    dry = a.dry_run or a.local

    for s in a.steps:
        if s == "setup":
            setup(store, a.local)
        elif s == "draft":
            steps.step_draft(store, cfg, demo=a.demo)
        elif s == "render":
            steps.step_render(store, cfg)
        elif s == "publish":
            steps.step_publish(store, cfg, dry_run=dry)
        elif s == "insights":
            steps.step_insights(store, cfg, dry_run=dry)
        elif s == "report":
            steps.step_report(store, cfg, demo=a.demo, force=a.force_report)
        elif s == "retry":
            print(f"[다시 시도] 원고 실패 {steps.reset_failed(store)}개를 '아이디어'로 돌렸어요.")
        elif s == "approve-all":
            approve_all(store)
    return 0


if __name__ == "__main__":
    sys.exit(main())
