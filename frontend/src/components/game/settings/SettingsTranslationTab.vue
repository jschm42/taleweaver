<script setup lang="ts">
import { computed } from 'vue'
import { BookOpen } from 'lucide-vue-next'
import { BABLE_FISH_LANGUAGES } from './bableFishLanguages'
import SettingToggle from './SettingToggle.vue'

const language = defineModel<string>('language', { required: true })
const readingHelp = defineModel<boolean>('readingHelp', { required: true })
const myLanguage = defineModel<string>('myLanguage', { required: true })

const MY_LANGUAGES = computed(() => BABLE_FISH_LANGUAGES.filter((lang) => lang.code !== ''))
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-start gap-3 rounded-2xl border border-cyan-500/20 bg-cyan-500/[0.06] p-4">
      <i class="ra ra-fish mt-0.5 shrink-0 text-lg text-cyan-400"></i>
      <div class="space-y-1.5">
        <h4 class="text-xs font-black uppercase tracking-widest text-cyan-200">Bable Fish · Story Language</h4>
        <p class="text-xs italic leading-relaxed text-slate-400">
          "Small, yellow, and probably the oddest thing in the Universe."
        </p>
        <p class="text-xs leading-relaxed text-slate-300">
          Translates all narration and dialogue into your chosen language while it is generated. Choose
          <span class="font-bold text-white">Default</span> to play in the adventure's original language.
        </p>
      </div>
    </div>

    <div role="radiogroup" aria-label="Bable Fish language" class="grid grid-cols-2 gap-2 sm:grid-cols-3">
      <button
        v-for="lang in BABLE_FISH_LANGUAGES"
        :key="lang.code"
        type="button"
        role="radio"
        :aria-checked="language === lang.code"
        class="flex min-h-[40px] items-center gap-2.5 rounded-xl border px-3 py-2 text-left transition-all cursor-pointer"
        :class="
          language === lang.code
            ? 'border-cyan-400/60 bg-cyan-500/15 text-white shadow-[0_0_14px_-4px_rgba(34,211,238,0.5)]'
            : 'border-white/10 bg-white/[0.03] text-slate-400 hover:border-white/20 hover:text-white'
        "
        @click="language = lang.code"
      >
        <i :class="['ra shrink-0 text-sm', lang.icon, language === lang.code ? 'text-cyan-300' : 'text-slate-500']"></i>
        <span class="min-w-0 flex-1 truncate text-xs font-bold tracking-wide">{{ lang.name }}</span>
        <span v-if="lang.code" class="font-mono text-[10px] text-slate-500">{{ lang.short }}</span>
      </button>
    </div>

    <!-- Reading help -->
    <div class="border-t border-white/10 pt-4 space-y-3">
      <div class="flex items-start justify-between gap-3 rounded-2xl border border-amber-500/20 bg-amber-500/[0.06] p-4">
        <div class="flex items-start gap-3 min-w-0">
          <BookOpen class="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          <div class="space-y-1">
            <h4 class="text-xs font-black uppercase tracking-widest text-amber-200">Reading Help</h4>
            <p class="text-xs leading-relaxed text-slate-300">
              Tap any word in narration, dialogue, or choices to look up its meaning in this sentence, hear it aloud, or
              translate the whole bubble below the original.
            </p>
          </div>
        </div>
        <SettingToggle v-model="readingHelp" label="Enable reading help" />
      </div>

      <div class="space-y-2">
        <div class="flex items-baseline justify-between gap-2">
          <h5 class="text-[11px] font-black uppercase tracking-widest text-slate-300">My Language</h5>
          <span class="text-[11px] text-slate-500">Used for word lookups, bubble translations &amp; readables</span>
        </div>
        <div role="radiogroup" aria-label="My language" class="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <button
            v-for="lang in MY_LANGUAGES"
            :key="lang.code"
            type="button"
            role="radio"
            :aria-checked="myLanguage === lang.code"
            class="flex min-h-[40px] items-center gap-2.5 rounded-xl border px-3 py-2 text-left transition-all cursor-pointer"
            :class="
              myLanguage === lang.code
                ? 'border-amber-400/60 bg-amber-500/15 text-white shadow-[0_0_14px_-4px_rgba(245,158,11,0.45)]'
                : 'border-white/10 bg-white/[0.03] text-slate-400 hover:border-white/20 hover:text-white'
            "
            @click="myLanguage = lang.code"
          >
            <i :class="['ra shrink-0 text-sm', lang.icon, myLanguage === lang.code ? 'text-amber-300' : 'text-slate-500']"></i>
            <span class="min-w-0 flex-1 truncate text-xs font-bold tracking-wide">{{ lang.name }}</span>
            <span class="font-mono text-[10px] text-slate-500">{{ lang.short }}</span>
          </button>
        </div>
      </div>
    </div>

    <p class="text-[11px] leading-relaxed text-slate-500">
      <span class="font-bold uppercase tracking-wider text-slate-400">How it works · </span>Bable Fish also drives the
      language of speech output, while the compressed chronicle summary stays in English. Until you pick a language
      here, the default language from your profile is used. Reading help translations never enter the story history.
    </p>
  </div>
</template>
