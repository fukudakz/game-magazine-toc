# game-magazine-toc

ゲーム雑誌の目次スキャンを、`toc.json` の Schema に沿った JSON に構造化する。対象は Beep、ゲーメスト、マルカツファミコン。

処理の流れは次のとおり。

1. `structure_toc.py` が Beep の PDF を読む
2. `structure_toc_images.py` がゲーメストとマルカツファミコンの画像を読む
3. `assign_identifiers.py` が `output/` の JSON に号と記事の identifier を振る

## 必要なもの

- Python 3
- Beep 用: `pypdfium2`, `certifi`
- 画像用: `Pillow`
- API キー: このフォルダの `luna-key.txt`

スクリプト内の実行例は `/opt/anaconda3/bin/python` を使っている。

```bash
/opt/anaconda3/bin/python -m pip install pypdfium2 certifi Pillow
```

## 入力

| 誌 | 置き場所 | 1号の単位 |
|---|---|---|
| Beep | `input/Beep スキャン/*.pdf` | PDF 1ファイル |
| ゲーメスト | `input/ゲーメスト/<発行年月>/` | フォルダ内の画像 |
| マルカツファミコン | `input/マルカツファミコン/` | ファイル名の `1986_1(1)` までが同じ画像 |

ゲーメストのフォルダ名は `1993-01` や `1998-05-30-06-15` のような発行年月。画像はファイル名の自然順で読む。

マルカツファミコンのファイル名は `1986_1(1)_1.jpg` の形。末尾の番号がページ順になる。`1986_1(12)_.jpg` のように番号が無いファイルは先頭側に来る。

`input/series.csv` は誌の一覧で、構造化スクリプトは読まない。

## `structure_toc.py`

Beep の PDF 全ページを JPEG にし、`gpt-6-luna` に送って目次 JSON を作る。掲載ページは記事名の行末にある黒丸の白文字から読む。

```bash
/opt/anaconda3/bin/python structure_toc.py
/opt/anaconda3/bin/python structure_toc.py "input/Beep スキャン/Beep 1985. 01.pdf"
```

引数を省略すると、スクリプト内の `DEFAULT_PDFS`（Beep 1985年1月号から5月号）を処理する。相対パスは、このフォルダからのパスとして解決する。

結果は `output/<PDFのファイル名>.json`。同じ名前の JSON が既にあれば、その PDF は飛ばす。JSON にできない応答は `output/<PDFのファイル名>.raw.txt` に残す。

## `structure_toc_images.py`

ゲーメストとマルカツファミコンの目次画像を、同じ Schema で構造化する。画像は長辺 2048 ピクセルまでに縮小して送る。

```bash
/opt/anaconda3/bin/python structure_toc_images.py
/opt/anaconda3/bin/python structure_toc_images.py ゲーメスト
/opt/anaconda3/bin/python structure_toc_images.py マルカツファミコン
```

引数を省略すると両方を処理する。`ゲーメスト` または `マルカツファミコン` を付けると、その誌だけを処理する。結果は次の名前で `output/` に書く。

- `ゲーメスト 1993-01.json`
- `マルカツファミコン 1986_1(1).json`

既存の JSON は飛ばす。印字の個別資料 ID が無いときは、`bib.identifier` を `RCGSa0000000` にする。JSON にできない応答は `output/<号のラベル>.raw.txt` に残す。API エラーや通信エラーの号は記録せず、次の号へ進む。

## `assign_identifiers.py`

`output/*.json` をファイル名順に読み、identifier を振り直して `output_numbered/` に書く。`output/` は変更しない。

```bash
python assign_identifiers.py
```

- 各号の `bib.identifier` を `I1`, `I2`, ... で上書きする
- 記事の `identifier` を、全ファイルを通した `A1`, `A2`, ... にする
- `output_numbered/` に残っている別ファイルの番号は使い、その続きから振る
- 元の `RCGSa` 番号は捨てる

## 出力 JSON

Schema は `toc.json`。必須は `bib` と `article`。ゲーム索引がある号だけ `gameIndex` を付ける。

`bib`:

| 項目 | 内容 |
|---|---|
| `identifier` | 構造化直後は `RCGSa` + 数字7桁。番号振り後は `I1` など |
| `title` | 誌名 |
| `volume` | 巻号の数値 |
| `issued` | 発行年4桁 |
| `llm-model` | `gpt-6-luna` |

`article` の各件:

| 項目 | 内容 |
|---|---|
| `category` | `strategy`, `interview`, `submission`, `advance`, `review`, `misc`, `column`, `comic` のうち該当するもの |
| `title` | 記事名 |
| `page` | 誌面に印刷された掲載ページ |
| `description` | タイトルの前に置かれた文言。無ければ省略 |
| `lead` | リード文。無ければ省略 |
| `creator` | 執筆者。無ければ省略 |
| `interviewee` | インタビュー対象者。無ければ省略 |
| `identifier` | `assign_identifiers.py` のあとだけ付く |

## フォルダ

```
structure_toc.py
structure_toc_images.py
assign_identifiers.py
toc.json
luna-key.txt
input/
output/
output_numbered/
```

`luna-key.txt` と `input/` のスキャン本体は Git に含めない。`input/series.csv` だけ追跡する。
