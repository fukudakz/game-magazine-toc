#!/usr/bin/env python3
"""ゲーメストとマルカツファミコンの目次画像を、toc.json に沿って構造化する。

ゲーメストは input/ゲーメスト/<フォルダ>/ の画像を1号にする。
マルカツファミコンは 1986_1(1)_1.jpg の「1986_1(1)」までを1号にし、末尾の番号順に読む。
API キーは luna-key.txt。結果は output/<誌名> <号>.json。

使い方:
  /opt/anaconda3/bin/python structure_toc_images.py
  /opt/anaconda3/bin/python structure_toc_images.py ゲーメスト
  /opt/anaconda3/bin/python structure_toc_images.py マルカツファミコン
"""

from __future__ import annotations

import base64
import io
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

from structure_toc import (
    API_ROOT,
    CACHE_KEY,
    CACHE_TTL,
    MODEL,
    OUTPUT_DIR,
    SCHEMA_PATH,
    TIMEOUT,
    load_key,
    parse_issue,
    response_text,
    ssl_context,
)

BASE = Path(__file__).resolve().parent
GAMEST_DIR = BASE / "input" / "ゲーメスト"
MARUKATSU_DIR = BASE / "input" / "マルカツファミコン"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
MAX_EDGE = 2048

INSTRUCTION = """\
ゲーム雑誌の目次スキャンから、指定の JSON Schema に従う目次 JSON を1つだけ返してください。
渡す画像は1号分です。スキャン順に並んでいます。目次に写っている記事を記録してください。

掲載ページは、記事名の行末にある黒丸の中の白文字、または行末に印刷されたページ番号です。その数字を読み、記事の page に整数で入れてください。白抜き数字を落とさないでください。スキャンの通し番号やファイル名の連番ではなく、誌面に印刷されたページ番号です。
category は Schema の8つの値のうち、その記事に該当するものだけを配列で記録してください。回数ではありません。同じ値は一度だけです。
description は記事タイトルの前に置かれた文言です。lead はリード文です。interviewee はインタビュー対象者で、複数いれば全員です。無い項目はキーを省略してください。
bib.identifier はページにある「RCGSa」と続く数字7桁です。手書きの別番号は identifier にしません。印字が無いときは RCGSa0000000 としてください。
bib.title は誌名、bib.volume は巻号の数値、bib.issued は発行年4桁です。
bib.llm-model は gpt-6-luna です。
gameIndex はゲーム索引があるときだけ作り、無ければキーを出さないでください。
Schema に無いプロパティは出力しないでください。JSON だけを返し、オブジェクトを閉じたあと別の JSON を続けないでください。"""


def natural_key(name: str) -> list[int | str]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def jpeg_bytes(path: Path) -> bytes:
    with Image.open(path) as image:
        converted = ImageOps.exif_transpose(image).convert("RGB")
        converted.thumbnail((MAX_EDGE, MAX_EDGE))
        buffer = io.BytesIO()
        converted.save(buffer, format="JPEG", quality=85)
        return buffer.getvalue()


def api_json(key: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{API_ROOT}/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl_context()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        message = f"API {exc.code} /responses {detail[:500]}"
        if exc.code in (401, 403):
            raise SystemExit(message) from exc
        raise RuntimeError(message) from exc


def request_body(schema: str, images: list[bytes], note: str) -> dict:
    content: list[dict] = [{"type": "input_text", "text": note}]
    for index, image in enumerate(images, start=1):
        encoded = base64.b64encode(image).decode("ascii")
        content.append({"type": "input_text", "text": f"スキャン {index}/{len(images)}"})
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:image/jpeg;base64,{encoded}",
                "detail": "high",
            }
        )
    return {
        "model": MODEL,
        "input": [
            {
                "role": "developer",
                "content": [
                    {
                        "type": "input_text",
                        "text": INSTRUCTION + "\n\nJSON Schema:\n" + schema,
                        "prompt_cache_breakpoint": {"mode": "explicit", "ttl": CACHE_TTL},
                    }
                ],
            },
            {"role": "user", "content": content},
        ],
        "prompt_cache_key": CACHE_KEY,
        "prompt_cache_options": {"mode": "explicit", "ttl": CACHE_TTL},
        "reasoning": {"effort": "high"},
        "max_output_tokens": 32000,
        "store": False,
    }


def image_files(folder: Path) -> list[Path]:
    return sorted(
        (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda path: natural_key(path.name),
    )


def gamest_issues() -> list[tuple[str, str, list[Path]]]:
    groups = []
    for folder in sorted((path for path in GAMEST_DIR.iterdir() if path.is_dir()), key=lambda path: path.name):
        images = image_files(folder)
        if not images:
            continue
        label = f"ゲーメスト {folder.name}"
        note = (
            f"この号はゲーメストです。フォルダ名 {folder.name} は発行年月（年-月）の手がかりです。"
            "誌面の表記を優先し、bib.issued は年4桁、bib.volume は誌面の巻号にしてください。"
        )
        groups.append((label, note, images))
    return groups


def marukatsu_page_key(path: Path) -> tuple[int, str]:
    page = path.stem.rsplit("_", 1)[1]
    return (int(page), path.name) if page.isdigit() else (0, path.name)


def marukatsu_issues() -> list[tuple[str, str, list[Path]]]:
    buckets: dict[str, list[Path]] = {}
    for path in MARUKATSU_DIR.iterdir():
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES or "_" not in path.stem:
            continue
        issue, _page = path.stem.rsplit("_", 1)
        buckets.setdefault(issue, []).append(path)
    groups = []
    for issue in sorted(buckets, key=natural_key):
        images = sorted(buckets[issue], key=marukatsu_page_key)
        matched = re.fullmatch(r"(\d{4})_(\d+)\((\d+)\)", issue)
        year, volume, number = matched.groups() if matched else ("", "", "")
        label = f"マルカツファミコン {issue}"
        note = (
            f"この号はマルカツファミコン（マル勝ファミコン）です。ファイル名の号キーは {issue} で、"
            f"年 {year}、巻 {volume}、号 {number} の手がかりです。"
            "誌面の表記を優先し、bib.issued は年4桁、bib.volume は誌面の巻または号の数値にしてください。"
        )
        groups.append((label, note, images))
    return groups


def structure_issue(key: str, schema: str, label: str, note: str, images: list[Path]) -> None:
    dest = OUTPUT_DIR / f"{label}.json"
    if dest.is_file():
        print(f"{label}: skip {dest.name}", flush=True)
        return
    encoded = [jpeg_bytes(path) for path in images]
    print(f"{label}: {len(encoded)} pages", flush=True)
    try:
        payload = api_json(key, request_body(schema, encoded, note))
        issue = parse_issue(response_text(payload))
    except json.JSONDecodeError as exc:
        raw = OUTPUT_DIR / f"{label}.raw.txt"
        raw.write_text(response_text(payload) if "payload" in locals() else "", encoding="utf-8")
        print(f"{label}: JSON にできません。原文は {raw.name}。{exc}", flush=True)
        return
    except (RuntimeError, TimeoutError, urllib.error.URLError, OSError) as exc:
        print(f"{label}: {exc}", flush=True)
        return
    dest.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{dest.name} article {len(issue.get('article') or [])}", flush=True)


def selected_groups(argv: list[str]) -> list[tuple[str, str, list[Path]]]:
    if not argv:
        if not GAMEST_DIR.is_dir() or not MARUKATSU_DIR.is_dir():
            raise SystemExit("画像フォルダがありません")
        return gamest_issues() + marukatsu_issues()
    name = argv[0]
    if name in ("ゲーメスト", "gamest"):
        if not GAMEST_DIR.is_dir():
            raise SystemExit("画像フォルダがありません")
        return gamest_issues()
    if name in ("マルカツファミコン", "marukatsu"):
        if not MARUKATSU_DIR.is_dir():
            raise SystemExit("画像フォルダがありません")
        return marukatsu_issues()
    raise SystemExit("対象は ゲーメスト か マルカツファミコン です")


def main(argv: list[str]) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    key = load_key()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    groups = selected_groups(argv)
    print(f"{len(groups)} issues", flush=True)
    for label, note, images in groups:
        structure_issue(key, schema, label, note, images)


if __name__ == "__main__":
    main(sys.argv[1:])
    sys.exit(0)
