# 雑誌目次サイト

`output_numbered/` の目次 JSON と `input/series.csv` から、静的サイトを作る。シリーズ、号、記事のページと、Pagefind の検索がある。

データはビルド時に読む。JSON を直しただけでは、表示中のサイトは変わらない。

## 必要なもの

- Node.js 20 以降（GitHub Pages のビルドは 22）
- リポジトリ直下の `output_numbered/*.json`
- リポジトリ直下の `input/series.csv`

各 JSON の号と記事には `identifier` が必要。`assign_identifiers.py` が `I1`、`A1` の形で振る。

## 手元で見る

```bash
cd site
npm ci
npm run dev
```

`http://localhost:4321` で開ける。開発サーバでは検索索引が無いので、検索は「検索索引はビルド後に使えます。」と出る。

検索も含めて確認するとき:

```bash
npm run build
npm run preview
```

`npm run build` は Astro で `dist/` を作り、続けて Pagefind の索引を書く。

## JSON を更新したあと

サイトが読むのは `output/` ではなく `output_numbered/`。構造化 JSON を更新したら、先に番号を振り直す。

```bash
# リポジトリ直下
python assign_identifiers.py

cd site
npm run build
```

手元の開発サーバを動かしているときは、`assign_identifiers.py` のあと `npm run dev` を起動し直す。

公開サイトは `main` への push で更新する。`.github/workflows/pages.yml` が `site` で `npm ci` と `npm run build` を実行し、`site/dist` を GitHub Pages に出す。`output_numbered/` の変更も同じ push に含める。

## ページ

| URL | 内容 |
|---|---|
| `/` | シリーズと号の一覧 |
| `/id/S1/` | シリーズ |
| `/id/I1/` | 号の目次 |
| `/id/A1/` | 記事 |
| `/search/` | タイトル、リード、ID の検索 |

シリーズ ID は `series.csv` の `identifier`。号と記事の ID は `output_numbered/` の `identifier`。

誌の対応は、JSON の `bib.title` とファイル名を `series.csv` の `name` / `alternateName` に当てて決める。当たらないファイルがあるとビルドが止まる。

## 環境変数

| 変数 | 既定 | 用途 |
|---|---|---|
| `SITE_URL` | `http://localhost:4321` | Astro の `site` |
| `BASE_PATH` | `/` | 公開パス。プロジェクト Pages では `/リポジトリ名/` |

## 構成

```
site/
  astro.config.mjs
  package.json
  src/lib/catalog.ts      JSON と series.csv を読む
  src/pages/index.astro
  src/pages/id/[id].astro
  src/pages/search.astro
  src/layouts/Base.astro
  src/styles/global.css
```
