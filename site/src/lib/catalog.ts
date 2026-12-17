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

export type Issue = {
  identifier: string;
  title: string;
  volume: number;
  issued: string;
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

function serial(id: string): number {
  return Number(id.replace(/\D/g, "")) || 0;
}

function loadIssues(): Issue[] {
  const seen = new Set<string>();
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
        issued: raw.bib.issued,
        articles,
      };
    });
  return issues.sort((a, b) => serial(a.identifier) - serial(b.identifier));
}

const issues = loadIssues();
const articles = issues.flatMap((issue) => issue.articles);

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
