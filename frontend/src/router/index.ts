import { createRouter, createWebHistory } from 'vue-router'
import { authState } from '@/store/auth'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'portal',
      component: () => import('@/views/PortalView.vue'),
    },
    {
      path: '/leaderboard',
      redirect: { path: '/', query: { section: 'leaderboard' } },
    },
    {
      // Player guide (docs/specs/in_app_help.md), deep-linked per article.
      path: '/help/:slug?',
      name: 'help',
      component: () => import('@/views/HelpView.vue'),
    },
    {
      path: '/admin',
      name: 'admin',
      component: () => import('@/views/AdminView.vue'),
    },
    {
      // OpenRouter returns here after the sign-in of an admin (docs/model-selection.md).
      path: '/openrouter/callback',
      name: 'openrouter-callback',
      component: () => import('@/views/OpenRouterCallbackView.vue'),
    },
    {
      path: '/adventures/new',
      name: 'adventure-create',
      component: () => import('@/views/CreateAdventureView.vue'),
    },
    {
      path: '/game/:id',
      name: 'game',
      component: () => import('@/views/GameEntryView.vue'),
      // Pass the route params as props to the component easily
      props: true, 
    },
    {
      path: '/adventures/:adventureId/editor',
      name: 'adventure-editor',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      path: '/adventures/:adventureId/editor/scenes/:sceneId',
      name: 'adventure-editor-scene',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      // Detail page of a character or item (docs/specs/workbench_ui.md, 6.2).
      path: '/adventures/:adventureId/editor/entities/:entityId',
      name: 'adventure-editor-entity',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      // Region Builder of a planned region (docs/specs/region_builder.md).
      path: '/adventures/:adventureId/editor/regions/:sectionId/build',
      name: 'adventure-editor-region-build',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      // Detail page of one character of the adventure (docs/specs/selectable_protagonists.md).
      path: '/adventures/:adventureId/editor/heroes/:heroId',
      name: 'adventure-editor-hero',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      path: '/adventures/:adventureId/editor/exits/:exitId',
      name: 'adventure-editor-exit',
      component: () => import('@/views/AdventureEditorView.vue'),
      props: true,
    },
    {
      path: '/characters',
      name: 'characters',
      component: () => import('@/views/CharacterLibraryView.vue'),
    },
    {
      path: '/characters/chats',
      name: 'character-chats',
      component: () => import('@/views/CharacterChatsView.vue'),
    },
    {
      path: '/characters/chats/:chatId',
      name: 'character-chat',
      component: () => import('@/views/CharacterChatView.vue'),
      props: true,
    },
    {
      // The player's own music (docs/specs/player_music.md): tracks, playback, one profile.
      path: '/music/:page?',
      name: 'music',
      component: () => import('@/views/MusicLibraryView.vue'),
      props: true,
    },
    {
      path: '/characters/:characterId',
      name: 'character-edit',
      component: () => import('@/views/CharacterLibraryView.vue'),
      props: true,
    },
    {
      path: '/cards',
      name: 'cards',
      component: () => import('@/views/CardCollectionView.vue'),
    },
    {
      path: '/decks',
      name: 'decks',
      component: () => import('@/views/DeckLibraryView.vue'),
    },
    {
      path: '/decks/:deckId',
      name: 'deck-edit',
      component: () => import('@/views/DeckLibraryView.vue'),
      props: true,
    },
    {
      path: '/arenas',
      name: 'arenas',
      component: () => import('@/views/ArenaLibraryView.vue'),
    },
    // Workbench component showcase (docs/specs/workbench_ui.md); dev server only.
    ...(import.meta.env.DEV
      ? [{ path: '/dev/ui', name: 'dev-ui', component: () => import('@/views/dev/UiShowcaseView.vue') }]
      : []),
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
    },
    {
      path: '/oauth/consent',
      name: 'oauth-consent',
      component: () => import('@/views/OAuthConsentView.vue'),
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('@/views/RegisterView.vue'),
    },
    {
      path: '/reset-password',
      name: 'reset-password',
      component: () => import('@/views/ResetPasswordView.vue'),
    },
    {
      path: '/setup',
      name: 'setup',
      component: () => import('@/views/SetupView.vue'),
    },
    {
      // Suno's OAuth redirect target (it accepts loopback /callback URIs only); hands the
      // code and state on to the backend, which stores the tokens and returns to /admin.
      path: '/callback',
      name: 'suno-callback',
      component: () => import('@/views/ErrorView.vue'),
      beforeEnter: () => {
        window.location.replace(`/api/settings/audio/suno/oauth/callback${window.location.search}`)
        return false
      },
    },
    {
      path: '/error',
      name: 'error',
      component: () => import('@/views/ErrorView.vue'),
    },
  ],
})

// The consent view handles its own sign-in redirect so the pending request
// survives the round trip through the login page.
const PUBLIC_ROUTE_NAMES = new Set([
  'login',
  'register',
  'setup',
  'error',
  'reset-password',
  'oauth-consent',
  'suno-callback',
])

export function isPublicRoute(name: unknown): boolean {
  return typeof name === 'string' && PUBLIC_ROUTE_NAMES.has(name)
}

router.beforeEach(async (to, _from, next) => {
  // If we're not initialized yet, we don't know the auth state or if setup is needed.
  // We allow the navigation to proceed, and App.vue will handle the final redirection
  // once the bootstrap status is known.
  if (!authState.isInitialized) {
    // Continue navigation; App.vue will redirect if necessary after init.
    return next()
  }

  if (isPublicRoute(to.name)) {
    return next()
  }

  if (!authState.token) {
    return next({ name: 'login', query: { redirect: to.fullPath } })
  }

  if (to.name === 'admin' && authState.user?.role !== 'admin') {
    return next({ name: 'portal' })
  }

  next()
})

export default router

