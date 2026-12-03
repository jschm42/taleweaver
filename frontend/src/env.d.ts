/// <reference types="vite/client" />

interface ImportMetaEnv {
	/** "true" for reduced effects (see src/utils/reducedEffects.ts). */
	readonly VITE_REDUCED_EFFECTS?: string
}

declare module '*.vue' {
	import type { DefineComponent } from 'vue'
	const component: DefineComponent<{}, {}, any>
	export default component
}

