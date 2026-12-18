#!/usr/bin/env python3
"""output の目次 JSON に identifier を振り、output_numbered へ書く。

ファイル名順に、各号の bib.identifier を I1, I2, ... で上書きする。
article は全ファイルを通した A1, A2, ... とし、号をまたいで重複させない。
output_numbered に既にある別ファイルの identifier は残し、その続きから振る。
元の output は変更しない。既存の bib.identifier は捨てる。

使い方:
  python assign_identifiers.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE_DIR = BASE / "output"
DEST_DIR = BASE / "output_numbered"


def serial(identifier: str) -> int:
    digits = "".join(char for char in identifier if char.isdigit())
    return int(digits) if digits else 0


def with_identifier(record: dict, identifier: str) -> dict:
    rest = {key: value for key, value in record.items() if key != "identifier"}
    return {"identifier": identifier, **rest}


def kept_maximums(replacing: set[str]) -> tuple[int, int]:
    issue_max = 0
    article_max = 0
    for path in DEST_DIR.glob("*.json"):
        if path.name in replacing:
            continue
        issue = json.loads(path.read_text(encoding="utf-8"))
        bib = issue.get("bib")
        if isinstance(bib, dict):
            issue_max = max(issue_max, serial(str(bib.get("identifier", ""))))
        for article in issue.get("article") or []:
            if isinstance(article, dict):
                article_max = max(article_max, serial(str(article.get("identifier", ""))))
    return issue_max, article_max


def assign(paths: list[Path]) -> None:
    issue_number, article_number = kept_maximums({path.name for path in paths})
    issue_number += 1
    article_number += 1
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    for path in paths:
        issue = json.loads(path.read_text(encoding="utf-8"))
        bib = issue.get("bib")
        if not isinstance(bib, dict):
            raise SystemExit(f"bib がありません: {path.name}")
        articles = issue.get("article")
        if not isinstance(articles, list):
            raise SystemExit(f"article がありません: {path.name}")
        issue["bib"] = with_identifier(bib, f"I{issue_number}")
        numbered = []
        first = article_number
        for article in articles:
            if not isinstance(article, dict):
                continue
            numbered.append(with_identifier(article, f"A{article_number}"))
            article_number += 1
        issue["article"] = numbered
        dest = DEST_DIR / path.name
        dest.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        last = article_number - 1
        print(f"{path.name}: bib I{issue_number}, article A{first}-A{last}", flush=True)
        issue_number += 1


def main() -> None:
    paths = sorted(SOURCE_DIR.glob("*.json"))
    if not paths:
        raise SystemExit(f"JSON がありません: {SOURCE_DIR}")
    assign(paths)


if __name__ == "__main__":
    main()
    sys.exit(0)
