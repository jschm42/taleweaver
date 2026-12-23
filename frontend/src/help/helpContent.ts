/**
 * Bundled player help: every `content/help/*.md` file with frontmatter becomes an article with
 * rendered HTML, a table-of-contents heading list, search text and context tags. No backend is
 * involved, so the help works offline and ships with the app version.
 */
import { renderMarkdown, type MarkdownHeading } from '@/utils/markdown'
import {
  parseHelpDocument,
  plainText,
  searchHelp,
  type HelpFrontmatter,
  type HelpSearchEntry,
  type HelpSearchHit,
} from './parseHelp'

export interface HelpArticle extends HelpFrontmatter {
  html: string
  headings: MarkdownHeading[]
  text: string
  entry: HelpSearchEntry
}

export interface HelpCategory {
  name: string
  articles: HelpArticle[]
}

/** Categories are shown in this order; categories outside the list follow alphabetically. */
const rawHelpFiles = import.meta.glob('../content/help/*.md', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

export const HELP_CATEGORY_ORDER: readonly string[] = [
  'Getting Started',
  'Playing',
  'Combat',
  'AI Companion',
  'Cards & Dice',
  'Settings',
  'Reference',
]

function buildArticles(): HelpArticle[] {
  const articles = Object.entries(rawHelpFiles).map(([path, raw]) => {
    const { meta, body } = parseHelpDocument(raw, path)
    const rendered = renderMarkdown(body)
    const text = plainText(body)
    return {
      ...meta,
      html: rendered.html,
      headings: rendered.headings,
      text,
      entry: {
        slug: meta.slug,
        title: meta.title,
        category: meta.category,
        summary: meta.summary,
        text: `${meta.summary} ${text}`,
      },
    }
  })

  const categoryRank = (name: string): number => {
    const rank = HELP_CATEGORY_ORDER.indexOf(name)
    return rank === -1 ? HELP_CATEGORY_ORDER.length + 1 : rank
  }

  return articles.sort((a, b) => {
    const byCategory = categoryRank(a.category) - categoryRank(b.category)
    if (byCategory !== 0) return byCategory
    if (a.category !== b.category) return a.category.localeCompare(b.category)
    return a.order - b.order || a.title.localeCompare(b.title)
  })
}

export const HELP_ARTICLES: readonly HelpArticle[] = buildArticles()

const ARTICLE_BY_SLUG = new Map(HELP_ARTICLES.map((article) => [article.slug, article]))
const SEARCH_ENTRIES = HELP_ARTICLES.map((article) => article.entry)

export function getHelpArticle(slug: string | null | undefined): HelpArticle | null {
  if (!slug) return null
  return ARTICLE_BY_SLUG.get(slug.trim().toLowerCase()) ?? null
}

export function getHelpCategories(): HelpCategory[] {
  const categories: HelpCategory[] = []
  for (const article of HELP_ARTICLES) {
    const last = categories[categories.length - 1]
    if (last && last.name === article.category) {
      last.articles.push(article)
    } else {
      categories.push({ name: article.category, articles: [article] })
    }
  }
  return categories
}

export function searchHelpArticles(query: string): HelpArticle[] {
  const hits: HelpSearchHit[] = searchHelp(SEARCH_ENTRIES, query)
  return hits
    .map((hit) => ARTICLE_BY_SLUG.get(hit.slug))
    .filter((article): article is HelpArticle => Boolean(article))
}

/** Articles matching the active context tags, in article order. */
export function articlesForContexts(contexts: readonly string[]): HelpArticle[] {
  if (!contexts.length) return []
  const wanted = new Set(contexts)
  return HELP_ARTICLES.filter((article) => article.contexts.some((context) => wanted.has(context)))
}

export function relatedArticles(article: HelpArticle): HelpArticle[] {
  return article.related
    .map((slug) => ARTICLE_BY_SLUG.get(slug))
    .filter((related): related is HelpArticle => Boolean(related))
}

/** Resolves `/help <topic>`: an exact slug, else a slug/title prefix, else null. */
export function resolveHelpTopic(topic: string | null | undefined): HelpArticle | null {
  const value = (topic ?? '').trim().toLowerCase()
  if (!value) return null
  const exact = ARTICLE_BY_SLUG.get(value)
  if (exact) return exact
  return (
    HELP_ARTICLES.find((article) => article.slug.startsWith(value) || article.title.toLowerCase().startsWith(value))
    ?? null
  )
}
