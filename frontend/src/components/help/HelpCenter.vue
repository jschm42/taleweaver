<script setup lang="ts">
/**
 * The player help center: category navigation with search, the current article with a sticky
 * table of contents, and — when the caller passes active context tags (game state such as
 * combat or an active Play-Agent) — a "Relevant now" section at the top of the list.
 *
 * Used by views/HelpView.vue (portal, deep-linked through /help/:slug) and as the Guide page of
 * the game hub. The article content comes from src/content/help/*.md.
 */
import { computed, nextTick, ref, watch } from 'vue'
import DOMPurify from 'dompurify'
import { BookOpen, Menu, Search, X } from 'lucide-vue-next'
import {
  HELP_ARTICLES,
  articlesForContexts,
  getHelpArticle,
  getHelpCategories,
  relatedArticles,
  searchHelpArticles,
  type HelpArticle,
} from '@/help/helpContent'
import { HELP_CONTEXTS } from '@/help/helpContext'

const props = withDefaults(
  defineProps<{
    initialSlug?: string | null
    initialAnchor?: string | null
    /** Active context tags (see helpContext.ts); matching articles show up under "Relevant now". */
    contexts?: string[]
    /** Rendered as a page inside the game hub (no extra outer frame). */
    embedded?: boolean
  }>(),
  { initialSlug: null, initialAnchor: null, contexts: () => [], embedded: false },
)

const emit = defineEmits<{ select: [slug: string] }>()

const categories = getHelpCategories()
const contextArticles = computed(() => articlesForContexts(props.contexts))
const contextLabel = computed(() => {
  const labels = HELP_CONTEXTS.filter((context) => props.contexts.includes(context.id)).map((context) => context.label)
  return labels.join(' · ')
})

function initialArticle(): HelpArticle {
  return getHelpArticle(props.initialSlug) ?? contextArticles.value[0] ?? HELP_ARTICLES[0]
}

const selectedSlug = ref(initialArticle().slug)
const query = ref('')
const navOpen = ref(false)
const mainRef = ref<HTMLElement | null>(null)

const article = computed<HelpArticle>(() => getHelpArticle(selectedSlug.value) ?? HELP_ARTICLES[0])
const related = computed(() => relatedArticles(article.value))
const tocEntries = computed(() => article.value.headings.filter((heading) => heading.level >= 2 && heading.level <= 3))
const sanitizedHtml = computed(() => DOMPurify.sanitize(article.value.html, { ADD_ATTR: ['target'] }))
const searchResults = computed(() => (query.value.trim() ? searchHelpArticles(query.value) : []))

function scrollMainTop(): void {
  mainRef.value?.scrollTo({ top: 0 })
}

function scrollToHeading(id: string): void {
  const element = document.getElementById(id)
  if (!element) return
  element.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function selectArticle(slug: string, anchor?: string | null): void {
  const target = getHelpArticle(slug)
  if (!target) return
  const sameArticle = target.slug === selectedSlug.value
  selectedSlug.value = target.slug
  navOpen.value = false
  emit('select', target.slug)
  void nextTick(() => {
    if (!sameArticle) scrollMainTop()
    if (anchor) scrollToHeading(anchor)
  })
}

function onArticleClick(event: MouseEvent): void {
  const link = (event.target as HTMLElement | null)?.closest('a[data-help-topic]') as HTMLAnchorElement | null
  if (!link) return
  event.preventDefault()
  const [slug, anchor] = (link.dataset.helpTopic ?? '').split('#')
  selectArticle(slug, anchor)
}

function clearSearch(): void {
  query.value = ''
}

watch(
  () => props.initialSlug,
  (slug) => {
    const target = getHelpArticle(slug)
    if (!target || target.slug === selectedSlug.value) return
    selectedSlug.value = target.slug
    void nextTick(() => {
      scrollMainTop()
      if (props.initialAnchor) scrollToHeading(props.initialAnchor)
    })
  },
)

watch(
  () => props.initialAnchor,
  (anchor) => {
    if (!anchor) return
    void nextTick(() => scrollToHeading(anchor))
  },
)
</script>

<template>
  <div class="tw-help" :class="{ 'is-nav-open': navOpen, 'is-embedded': props.embedded }">
    <aside class="tw-help-nav" aria-label="Help topics">
      <div class="tw-help-nav-head">
        <div class="tw-help-nav-top">
          <p class="tw-help-nav-title">Player Guide</p>
          <button type="button" class="tw-help-nav-close" aria-label="Close topic list" @click="navOpen = false">
            <X class="h-4 w-4" />
          </button>
        </div>
        <label class="tw-help-search">
          <Search class="h-4 w-4 shrink-0" aria-hidden="true" />
          <input
            v-model="query"
            type="search"
            placeholder="Search the guide…"
            aria-label="Search the player guide"
            autocomplete="off"
          />
          <button v-if="query" type="button" aria-label="Clear search" @click="clearSearch">
            <X class="h-4 w-4" />
          </button>
        </label>
      </div>

      <nav class="tw-help-nav-scroll">
        <template v-if="query.trim()">
          <p class="tw-help-group-label">Search results</p>
          <button
            v-for="result in searchResults"
            :key="result.slug"
            type="button"
            class="tw-help-entry"
            :class="{ 'is-active': result.slug === article.slug }"
            :aria-current="result.slug === article.slug ? 'page' : undefined"
            @click="selectArticle(result.slug)"
          >
            <span class="tw-help-entry-title">{{ result.title }}</span>
            <span class="tw-help-entry-summary">{{ result.category }} — {{ result.summary }}</span>
          </button>
          <p v-if="!searchResults.length" class="tw-help-empty">No articles match “{{ query }}”.</p>
        </template>

        <template v-else>
          <section v-if="contextArticles.length" class="tw-help-group">
            <p class="tw-help-context-label">Relevant now<span v-if="contextLabel"> · {{ contextLabel }}</span></p>
            <button
              v-for="item in contextArticles"
              :key="`context-${item.slug}`"
              type="button"
              class="tw-help-entry"
              :class="{ 'is-active': item.slug === article.slug }"
              :aria-current="item.slug === article.slug ? 'page' : undefined"
              @click="selectArticle(item.slug)"
            >
              <span class="tw-help-entry-title">{{ item.title }}</span>
              <span class="tw-help-entry-summary">{{ item.summary }}</span>
            </button>
          </section>

          <section v-for="category in categories" :key="category.name" class="tw-help-group">
            <p class="tw-help-group-label">{{ category.name }}</p>
            <button
              v-for="item in category.articles"
              :key="item.slug"
              type="button"
              class="tw-help-entry"
              :class="{ 'is-active': item.slug === article.slug }"
              :aria-current="item.slug === article.slug ? 'page' : undefined"
              @click="selectArticle(item.slug)"
            >
              <span class="tw-help-entry-title">{{ item.title }}</span>
              <span class="tw-help-entry-summary">{{ item.summary }}</span>
            </button>
          </section>
        </template>
      </nav>
    </aside>

    <div ref="mainRef" class="tw-help-main">
      <div class="tw-help-mobile-bar">
        <button type="button" :aria-expanded="navOpen" @click="navOpen = !navOpen">
          <Menu class="h-4 w-4" aria-hidden="true" />
          Articles
        </button>
        <span class="tw-help-mobile-title">{{ article.title }}</span>
      </div>

      <div class="tw-help-layout">
        <article class="tw-help-article">
          <p class="tw-help-overline">
            <BookOpen class="inline h-3.5 w-3.5 align-text-bottom" aria-hidden="true" />
            {{ article.category }}
          </p>
          <h1 class="tw-help-title">{{ article.title }}</h1>
          <p v-if="article.summary" class="tw-help-summary">{{ article.summary }}</p>
          <div class="tw-md" v-html="sanitizedHtml" @click="onArticleClick"></div>

          <section v-if="related.length" class="tw-help-related">
            <p class="tw-help-related-title">Related topics</p>
            <div class="tw-help-related-list">
              <button
                v-for="item in related"
                :key="item.slug"
                type="button"
                class="tw-help-related-link"
                @click="selectArticle(item.slug)"
              >
                {{ item.title }}
              </button>
            </div>
          </section>
        </article>

        <nav v-if="tocEntries.length" class="tw-help-toc" aria-label="On this page">
          <p class="tw-help-toc-title">On this page</p>
          <ul>
            <li v-for="entry in tocEntries" :key="entry.id" :class="{ 'is-sub': entry.level >= 3 }">
              <button type="button" @click="scrollToHeading(entry.id)">{{ entry.text }}</button>
            </li>
          </ul>
        </nav>
      </div>
    </div>
  </div>
</template>
