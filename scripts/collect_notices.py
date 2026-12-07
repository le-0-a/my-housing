"""Collect Seoul SH/LH public rental notices from Seoul Housing Portal listings."""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "notices.json"
BASE = "https://housing.seoul.go.kr"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SeoulHousingNoticeDashboard/1.0)"}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
SEOUL_TZ = timezone(timedelta(hours=9))

# SH pages are short and numbered; the LH list contains five pages. Collect extra
# pages so expired notices remain available as a useful archive.
SOURCES = [
    ("SH", f"{BASE}/site/main/sh/publicLease/list?cp={{page}}", 9),
    ("LH", f"{BASE}/site/main/lh/publicLease/list?cp={{page}}&cnpCdNm=%EC%84%9C%EC%9A%B8%ED%8A%B9%EB%B3%84%EC%8B%9C", 5),
]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ELIGIBLE = re.compile(r"청년|대학생|행복주택|안심주택|매입임대|장기안심|전세임대|기숙사|든든전세|희망하우징|공공임대", re.I)
EXCLUDE = re.compile(r"신혼부부|신혼·신생아|고령자|어르신|장애인|다자녀")


def text_of(cell: object) -> str:
    return " ".join(cell.stripped_strings) if hasattr(cell, "stripped_strings") else ""


def find_date(text: str) -> str | None:
    match = re.search(r"20\d{2}[-.]\d{2}[-.]\d{2}", text)
    if not match:
        return None
    return match.group(0).replace(".", "-")


def get_page(url: str) -> requests.Response:
    """Retry transient portal TLS/network failures with short backoff."""
    for attempt in range(4):
        try:
            response = SESSION.get(url, timeout=(15, 45))
            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"페이지 요청 실패: {url}")


def classify(title: str, category: str) -> str:
    value = f"{title} {category}"
    for pattern, label in [
        (r"청년안심주택|역세권청년주택", "청년안심주택"),
        (r"행복주택", "행복주택"),
        (r"매입임대", "매입임대"),
        (r"청년전세임대|전세임대", "청년전세임대"),
        (r"기숙사형|기숙사|희망하우징", "기숙사형 청년주택"),
        (r"든든전세", "든든전세주택"),
        (r"장기안심", "장기안심주택"),
    ]:
        if re.search(pattern, value):
            return label
    return category or "공공임대"


def parse_page(url: str, agency: str) -> list[dict]:
    response = get_page(url)
    # The portal advertises UTF-8. Its apparent-encoding guess can choose an
    # incompatible legacy Korean codec on some pages and corrupt titles.
    response.encoding = "utf-8"
    soup = BeautifulSoup(response.text, "html.parser")
    tables = soup.find_all("table")
    table = next((t for t in tables if "공고명" in text_of(t)), None)
    if table is None:
        raise ValueError(f"공고 목록 표를 찾지 못했습니다: {url}")
    headers = [text_of(cell) for cell in table.select("thead th")]
    if not headers:
        header_row = table.find("tr")
        headers = [text_of(cell) for cell in header_row.find_all(["th", "td"], recursive=False)] if header_row else []
    rows: list[dict] = []
    for tr in table.select("tr"):
        cells = tr.find_all("td", recursive=False)
        if not cells:
            continue
        values = [text_of(cell) for cell in cells]
        row_text = " ".join(values)
        if not ELIGIBLE.search(row_text) or EXCLUDE.search(values[headers.index("공고명")] if "공고명" in headers and headers.index("공고명") < len(values) else row_text):
            continue
        # Header labels in the Seoul portal listing tables are stable, but fall
        # back to the visible cell order for minor markup differences.
        title_idx = next((i for i, h in enumerate(headers) if "공고명" in h), 2 if agency == "LH" else 2)
        if title_idx >= len(values):
            continue
        title = values[title_idx]
        category = values[1] if len(values) > 1 else "공공임대"
        link = tr.find("a", href=True)
        if not link or not title:
            continue
        detail_url = urljoin(BASE, link["href"])
        id_ = f"{agency.lower()}-{re.sub(r'[^a-zA-Z0-9]+', '-', detail_url).strip('-')}"
        posted = None
        deadline = None
        status = ""
        for i, header in enumerate(headers):
            if i >= len(values):
                continue
            if "게시일" in header:
                posted = find_date(values[i])
            elif "마감일" in header:
                deadline = find_date(values[i])
            elif "상태" in header or "모집상태" in header:
                status = values[i]
        # Current portal table may omit headers from the static DOM response.
        if not posted:
            posted = next((find_date(v) for v in values if find_date(v)), None)
        if agency == "LH" and not deadline:
            date_cells = [find_date(v) for v in values if find_date(v)]
            deadline = date_cells[1] if len(date_cells) > 1 else None
        if not status:
            status = next((v for v in values if any(word in v for word in ("공고중", "모집중", "접수중", "마감"))), "")
        rows.append({
            "id": id_, "title": title, "agency": agency,
            "housing_type": classify(title, category), "region": "서울",
            "posted_at": posted or "확인 필요",
            "application_start": "확인 필요",
            "application_end": deadline or "확인 필요",
            "winner_announcement": "확인 필요", "url": detail_url,
            "source_status": status, "updated_at": datetime.now(SEOUL_TZ).date().isoformat(),
        })
    return rows


def main() -> int:
    try:
        old = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        old = {"updated_at": "아직 수집 전", "notices": []}
    existing = {item["id"]: item for item in old.get("notices", []) if isinstance(item, dict) and item.get("id")}
    collected: dict[str, dict] = {}
    failures = []
    for agency, url_template, pages in SOURCES:
        source_rows = []
        for page in range(1, pages + 1):
            page_url = url_template.format(page=page)
            try:
                source_rows.extend(parse_page(page_url, agency))
            except Exception as exc:  # keep collecting other pages after a page-level failure
                failures.append(f"{agency}: {exc}")
                print(f"{agency} {page}페이지 수집 실패: {exc}", file=sys.stderr)
        if source_rows:
            collected.update({item["id"]: item for item in source_rows})
            print(f"{agency}: {len(source_rows)}개 공고 수집")
        elif not any(failure.startswith(f"{agency}:") for failure in failures):
            failures.append(f"{agency}: 목록에서 공고를 하나도 읽지 못했습니다")
            print(f"{agency} 수집 실패: 목록에서 공고를 하나도 읽지 못했습니다", file=sys.stderr)
    if not collected:
        print("모든 기관 수집에 실패했습니다. 기존 JSON을 유지합니다.", file=sys.stderr)
        return 1
    # If a whole provider failed, retain that provider's previous items.
    failed_agencies = {failure.split(":", 1)[0] for failure in failures}
    for id_, item in existing.items():
        if item.get("agency") in failed_agencies:
            collected.setdefault(id_, item)
    merged = {**existing, **collected}
    # Track only source items successfully fetched today; do not expire records.
    output = {"updated_at": datetime.now(SEOUL_TZ).strftime("%Y-%m-%d %H:%M:%S KST"), "notices": sorted(merged.values(), key=lambda n: (n.get("posted_at", ""), n.get("title", "")), reverse=True)}
    DATA_FILE.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"저장 완료: {len(output['notices'])}개 공고")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
