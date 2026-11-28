"""콘텐츠 창고: 구글 시트(실제 운영) 또는 CSV 파일(테스트용)."""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from .common import COLUMNS, ROOT, env

SHEET_TAB = "캘린더"
REPORT_TAB = "리포트"


class CsvStore:
    """로컬 테스트용. data/calendar.csv 를 시트처럼 써요."""

    def __init__(self, path: Path | None = None):
        self.path = path or ROOT / "data" / "calendar.csv"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def _read(self) -> list[dict]:
        with open(self.path, encoding="utf-8-sig", newline="") as f:
            return [{c: (r.get(c) or "") for c in COLUMNS} for r in csv.DictReader(f)]

    def _write(self, rows: list[dict]) -> None:
        with open(self.path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in COLUMNS})

    def rows(self) -> list[dict]:
        return [dict(r, _row=i + 2) for i, r in enumerate(self._read())]

    def update(self, row: dict, changes: dict) -> None:
        data = self._read()
        data[row["_row"] - 2].update({k: str(v) for k, v in changes.items()})
        self._write(data)
        row.update(changes)

    def append(self, values: dict) -> None:
        data = self._read()
        data.append({c: str(values.get(c, "")) for c in COLUMNS})
        self._write(data)

    def write_report(self, title: str, text: str) -> None:
        out = self.path.parent / "reports"
        out.mkdir(exist_ok=True)
        (out / f"{datetime.now():%Y-%m-%d}.md").write_text(f"# {title}\n\n{text}\n", encoding="utf-8")


class SheetStore:
    """구글 시트. 첫 행이 칸 이름, 2행부터 게시물 한 줄씩."""

    def __init__(self):
        import gspread

        info = json.loads(env("GOOGLE_SERVICE_ACCOUNT_JSON"))
        client = gspread.service_account_from_dict(info)
        self.book = client.open_by_key(env("SHEET_ID"))
        try:
            self.ws = self.book.worksheet(SHEET_TAB)
        except gspread.WorksheetNotFound:
            self.ws = self.book.add_worksheet(SHEET_TAB, rows=200, cols=len(COLUMNS))
        self._header: list[str] | None = None

    def header(self) -> list[str]:
        if self._header is None:
            self._header = self.ws.row_values(1)
        return self._header

    def ensure_header(self) -> None:
        """칸 이름이 없거나 빠졌으면 1행을 채워요."""
        current = self.ws.row_values(1)
        missing = [c for c in COLUMNS if c not in current]
        if not current:
            self.ws.update([COLUMNS], "A1")
        elif missing:
            self.ws.update([current + missing], "A1")
        self._header = None

    def rows(self) -> list[dict]:
        values = self.ws.get_all_values()
        if not values:
            return []
        head = values[0]
        out = []
        for i, line in enumerate(values[1:], start=2):
            r = {c: "" for c in COLUMNS}
            r.update({h: (line[j] if j < len(line) else "") for j, h in enumerate(head) if h})
            if any(v.strip() for v in line):
                out.append(dict(r, _row=i))
        return out

    def update(self, row: dict, changes: dict) -> None:
        import gspread.utils as u

        head = self.header()
        cells = []
        for key, value in changes.items():
            if key not in head:
                continue
            a1 = u.rowcol_to_a1(row["_row"], head.index(key) + 1)
            cells.append({"range": a1, "values": [[str(value)]]})
        if cells:
            self.ws.batch_update(cells, value_input_option="USER_ENTERED")
        row.update(changes)

    def append(self, values: dict) -> None:
        head = self.header()
        self.ws.append_row([str(values.get(h, "")) for h in head], value_input_option="USER_ENTERED")

    def write_report(self, title: str, text: str) -> None:
        import gspread

        try:
            ws = self.book.worksheet(REPORT_TAB)
        except gspread.WorksheetNotFound:
            ws = self.book.add_worksheet(REPORT_TAB, rows=200, cols=2)
            ws.update([["날짜", "리포트"]], "A1")
        ws.append_row([title, text])


def open_store(local: bool):
    return CsvStore() if local else SheetStore()
