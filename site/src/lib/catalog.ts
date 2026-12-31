import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const categoryLabels: Record<string, string> = {
  strategy: "攻略",
  interview: "インタビュー",
  submission: "投稿",
  advance: "先行",
  review: "レビュー",
  misc: "その他",
  column: "コラム",
  comic: "漫画",
};

export type Article = {
  identifier: string;
  category: string[];
  description?: string;
  creator?: string[];
  title: string;
  lead?: string;
  interviewee?: string[];
  page: number;
  issueId: string;
};

export type Series = {
  identifier: string;
  name: string;
  alternateName?: string;
  description?: string;
  wikipediaUrl?: string;
};

export type Issue = {
  identifier: string;
  title: string;
  volume: number;
  volumeLabel: string;
  issued: string;
  seriesId: string;
  articles: Article[];
};

type IssueFile = {
  bib: {
    identifier: string;
    title: string;
    volume: number;
    issued: string;
  };
  article: Array<Omit<Article, "issueId">>;
};

const dataDir = fileURLToPath(new URL("../../../output_numbered/", import.meta.url));
const seriesPath = fileURLToPath(new URL("../../../input/series.csv", import.meta.url));

function serial(id: string): number {
  return Number(id.replace(/\D/g, "")) || 0;
}

function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  const source = text.replace(/^\uFEFF/, "");
  for (let index = 0; index < source.length; index += 1) {
    const char = source[index];
    if (quoted) {
      if (char === '"') {
        if (source[index + 1] === '"') {
          cell += '"';
          index += 1;
        } else {
          quoted = false;
        }
      } else {
        cell += char;
      }
      continue;
    }
    if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && source[index + 1] === "\n") index += 1;
      row.push(cell);
      cell = "";
      if (row.some((value) => value.length > 0)) rows.push(row);
      row = [];
    } else {
      cell += char;
    }
  }
  if (cell.length > 0 || row.length > 0) {
    row.push(cell);
    if (row.some((value) => value.length > 0)) rows.push(row);
  }
  return rows;
}

function loadSeries(): Series[] {
  const rows = parseCsv(readFileSync(seriesPath, "utf-8"));
  const [header, ...records] = rows;
  if (!header) throw new Error("series.csv が空です");
  const column = (name: string) => {
    const index = header.indexOf(name);
    if (index < 0) throw new Error(`series.csv に ${name} がありません`);
    return index;
  };
  const identifier = column("identifier");
  const name = column("name");
  const alternateName = column("alternateName");
  const description = column("description");
  const wikipediaUrl = column("wikipedia_url");
  const seen = new Set<string>();
  return records.map((record) => {
    const id = record[identifier]?.trim() ?? "";
    const seriesName = record[name]?.trim() ?? "";
    if (!id || !seriesName) throw new Error("series.csv の identifier か name が空です");
    if (seen.has(id)) throw new Error(`identifier が重複しています: ${id}`);
    seen.add(id);
    const series: Series = { identifier: id, name: seriesName };
    const alternate = record[alternateName]?.trim();
    const about = record[description]?.trim();
    const wikipedia = record[wikipediaUrl]?.trim();
    if (alternate) series.alternateName = alternate;
    if (about) series.description = about;
    if (wikipedia) series.wikipediaUrl = wikipedia;
    return series;
  }).sort((a, b) => serial(a.identifier) - serial(b.identifier));
}

function normalize(value: string): string {
  return value.normalize("NFKC").toLowerCase().replace(/\s+/g, "");
}

const gamestVolumeStarts: Array<[number, number]> = [
  [8, 83],
  [9, 104],
  [10, 135],
  [11, 160],
  [12, 187],
  [13, 210],
  [14, 244],
];

function gamestVolumeLabel(serial: number): string | undefined {
  let current: [number, number] | undefined;
  for (const entry of gamestVolumeStarts) {
    if (serial >= entry[1]) current = entry;
  }
  if (!current) return undefined;
  return `${current[0]}(${serial - current[1] + 1})`;
}

function volumeLabel(fileName: string, volume: number): string {
  const marukatsu = fileName.match(/_(\d+)\((\d+)\)/);
  if (marukatsu) return `${marukatsu[1]}(${marukatsu[2]})`;

  const beep = fileName.match(/^Beep\s+(\d{4})\.\s*(\d{1,2})/);
  if (beep) {
    const label = `${Number(beep[1]) - 1984}(${Number(beep[2])})`;
    return fileName.includes("別冊") ? `${label} 別冊` : label;
  }

  if (fileName.startsWith("ゲーメスト")) {
    return gamestVolumeLabel(volume) ?? String(volume);
  }

  return String(volume);
}

function seriesIdFor(title: string, fileName: string, seriesList: Series[]): string {
  const normalizedTitle = normalize(title);
  const normalizedFile = normalize(fileName.replace(/\.json$/i, ""));
  let match: { id: string; score: number } | undefined;
  for (const series of seriesList) {
    for (const key of [series.name, series.alternateName]) {
      if (!key) continue;
      const normalized = normalize(key);
      const titleHit = normalizedTitle === normalized || normalizedTitle.includes(normalized);
      const fileHit = normalizedFile.startsWith(normalized);
      if (!titleHit && !fileHit) continue;
      const score = normalized.length + (titleHit ? 1000 : 0);
      if (!match || score > match.score) match = { id: series.identifier, score };
    }
  }
  if (!match) throw new Error(`シリーズが決まりません: ${fileName} (${title})`);
  return match.id;
}

function loadIssues(seriesList: Series[]): Issue[] {
  const seen = new Set<string>(seriesList.map((series) => series.identifier));
  const issues = readdirSync(dataDir)
    .filter((name) => name.endsWith(".json"))
    .sort()
    .map((name) => {
      const raw = JSON.parse(readFileSync(join(dataDir, name), "utf-8")) as IssueFile;
      const issueId = raw.bib.identifier;
      if (seen.has(issueId)) throw new Error(`identifier が重複しています: ${issueId}`);
      seen.add(issueId);
      const articles = raw.article.map((article) => {
        if (seen.has(article.identifier)) {
          throw new Error(`identifier が重複しています: ${article.identifier}`);
        }
        seen.add(article.identifier);
        return { ...article, issueId };
      });
      return {
        identifier: issueId,
        title: raw.bib.title,
        volume: raw.bib.volume,
        volumeLabel: volumeLabel(name, raw.bib.volume),
        issued: raw.bib.issued,
        seriesId: seriesIdFor(raw.bib.title, name, seriesList),
        articles,
      };
    });
  return issues.sort((a, b) => serial(a.identifier) - serial(b.identifier));
}

const series = loadSeries();
const issues = loadIssues(series);
const articles = issues.flatMap((issue) => issue.articles);

export function allSeries(): Series[] {
  return series;
}

export function seriesById(id: string): Series | undefined {
  return series.find((item) => item.identifier === id);
}

export function issuesBySeries(id: string): Issue[] {
  return issues.filter((issue) => issue.seriesId === id);
}

export function allIssues(): Issue[] {
  return issues;
}

export function allArticles(): Article[] {
  return articles;
}

export function issueById(id: string): Issue | undefined {
  return issues.find((issue) => issue.identifier === id);
}

export function articleById(id: string): Article | undefined {
  return articles.find((article) => article.identifier === id);
}

export function label(category: string): string {
  return categoryLabels[category] ?? category;
}
