#!/usr/bin/env python3
"""output_numbered の目次 JSON に identifier を振る。

ファイル名順に、各号の bib.identifier を I1, I2, ... で上書きする。
article は全ファイルを通した A1, A2, ... とし、号をまたいで重複させない。
既存の bib.identifier は捨てる。

使い方:
  python assign_identifiers.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUTPUT_DIR = BASE / "output_numbered"


def with_identifier(record: dict, identifier: str) -> dict:
    rest = {key: value for key, value in record.items() if key != "identifier"}
    return {"identifier": identifier, **rest}


def assign(paths: list[Path]) -> None:
    article_number = 1
    for index, path in enumerate(paths, start=1):
        issue = json.loads(path.read_text(encoding="utf-8"))
        bib = issue.get("bib")
        if not isinstance(bib, dict):
            raise SystemExit(f"bib がありません: {path.name}")
        articles = issue.get("article")
        if not isinstance(articles, list):
            raise SystemExit(f"article がありません: {path.name}")
        issue["bib"] = with_identifier(bib, f"I{index}")
        numbered = []
        first = article_number
        for article in articles:
            if not isinstance(article, dict):
                continue
            numbered.append(with_identifier(article, f"A{article_number}"))
            article_number += 1
        issue["article"] = numbered
        path.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        last = article_number - 1
        print(f"{path.name}: bib I{index}, article A{first}-A{last}", flush=True)


def main() -> None:
    paths = sorted(OUTPUT_DIR.glob("*.json"))
    if not paths:
        raise SystemExit(f"JSON がありません: {OUTPUT_DIR}")
    assign(paths)


if __name__ == "__main__":
    main()
    sys.exit(0)
