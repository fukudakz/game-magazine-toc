#!/usr/bin/env python3
"""雑誌PDFの目次を、toc.json に沿って gpt-6-luna で構造化する。

ページ画像を送る。行末の黒丸に白文字で書かれた掲載ページも、その画像から読む。
API キーは同じフォルダの luna-key.txt。

使い方:
  /opt/anaconda3/bin/python structure_toc.py
  /opt/anaconda3/bin/python structure_toc.py "input/Beep スキャン/Beep 1985. 01.pdf"

引数を省略すると、下の DEFAULT_PDFS を処理する。
結果は output/<PDFのファイル名>.json。
"""

from __future__ import annotations

import base64
import io
import json
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

import certifi
import pypdfium2

BASE = Path(__file__).resolve().parent
SCHEMA_PATH = BASE / "toc.json"
KEY_PATH = BASE / "luna-key.txt"
OUTPUT_DIR = BASE / "output"
API_ROOT = "https://api.openai.com/v1"
MODEL = "gpt-6-luna"
TIMEOUT = 900
RENDER_SCALE = 2.0
CACHE_KEY = "game-magazine-toc"
CACHE_TTL = "12h"

DEFAULT_PDFS = [
    BASE / "input" / "Beep スキャン" / "Beep 1985. 01.pdf",
    BASE / "input" / "Beep スキャン" / "Beep 1985. 02.pdf",
    BASE / "input" / "Beep スキャン" / "Beep 1985. 03.pdf",
    BASE / "input" / "Beep スキャン" / "Beep 1985. 04.pdf",
    BASE / "input" / "Beep スキャン" / "Beep 1985. 05.pdf",
]

INSTRUCTION = """\
ゲーム雑誌のスキャンから、指定の JSON Schema に従う目次 JSON を1つだけ返してください。
1つの PDF が1号です。全ページの画像を、スキャン順に渡します。

掲載ページは、記事名の行末にある黒丸の中の白文字です。その数字を読み、記事の page に整数で入れてください。白抜き数字を落とさないでください。スキャンの通し番号ではなく、誌面に印刷されたページ番号です。
category は Schema の8つの値のうち、その記事に該当するものだけを配列で記録してください。回数ではありません。同じ値は一度だけです。
description は記事タイトルの前に置かれた文言です。lead はリード文です。interviewee はインタビュー対象者で、複数いれば全員です。無い項目はキーを省略してください。
bib.identifier はページにある「RCGSa」と続く数字7桁です。手書きの別番号は identifier にしません。
bib.title は誌名、bib.volume は巻号の数値、bib.issued は発行年4桁です。
bib.llm-model は gpt-6-luna です。
gameIndex はゲーム索引があるときだけ作り、無ければキーを出さないでください。
Schema に無いプロパティは出力しないでください。JSON だけを返し、オブジェクトを閉じたあと別の JSON を続けないでください。"""


def load_key() -> str:
    if not KEY_PATH.is_file():
        raise SystemExit(f"API キーがありません: {KEY_PATH.name}")
    key = KEY_PATH.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"API キーが空です: {KEY_PATH.name}")
    return key


def ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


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
        raise SystemExit(f"API {exc.code} /responses {detail[:500]}") from exc


def page_jpegs(pdf_path: Path) -> list[bytes]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    images = []
    try:
        for index in range(len(document)):
            bitmap = document[index].render(scale=RENDER_SCALE).to_pil().convert("RGB")
            buffer = io.BytesIO()
            bitmap.save(buffer, format="JPEG", quality=85)
            images.append(buffer.getvalue())
    finally:
        document.close()
    return images


def request_body(schema: str, images: list[bytes]) -> dict:
    content: list[dict] = []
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


def response_text(payload: dict) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    parts: list[str] = []
    for item in payload.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if content.get("type") == "output_text" and content.get("text"):
                parts.append(content["text"])
    return "".join(parts)


def parse_issue(text: str) -> dict:
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1]
        body = body.rsplit("```", 1)[0]
    decoder = json.JSONDecoder()
    index = 0
    found = None
    while index < len(body):
        while index < len(body) and body[index] not in "{[":
            index += 1
        if index >= len(body):
            break
        try:
            value, end = decoder.raw_decode(body, index)
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(value, dict) and ("article" in value or "toc" in value):
            found = value
            break
        index = end
    if found is None:
        raise json.JSONDecodeError("目次 JSON がありません", body, 0)
    if "article" not in found and isinstance(found.get("toc"), list):
        found["article"] = found.pop("toc")
    bib = found.get("bib")
    if isinstance(bib, dict):
        bib["llm-model"] = MODEL
    return found


def structure_pdf(key: str, pdf_path: Path, schema: str) -> None:
    dest = OUTPUT_DIR / f"{pdf_path.stem}.json"
    if dest.is_file():
        print(f"{pdf_path.name}: skip {dest.name}", flush=True)
        return
    images = page_jpegs(pdf_path)
    print(f"{pdf_path.name}: {len(images)} pages", flush=True)
    payload = api_json(key, request_body(schema, images))
    text = response_text(payload)
    try:
        issue = parse_issue(text)
    except json.JSONDecodeError as exc:
        raw = OUTPUT_DIR / f"{pdf_path.stem}.raw.txt"
        raw.write_text(text, encoding="utf-8")
        print(f"{pdf_path.name}: JSON にできません。原文は {raw.name}。{exc}", flush=True)
        return
    dest.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{dest.name} article {len(issue.get('article') or [])}", flush=True)


def pdf_paths(argv: list[str]) -> list[Path]:
    if not argv:
        paths = DEFAULT_PDFS
    else:
        paths = [Path(arg) if Path(arg).is_absolute() else BASE / arg for arg in argv]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise SystemExit("PDF がありません: " + ", ".join(missing))
    return paths


def main(argv: list[str]) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    key = load_key()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for path in pdf_paths(argv):
        structure_pdf(key, path, schema)


if __name__ == "__main__":
    main(sys.argv[1:])
