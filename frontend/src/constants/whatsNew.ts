/**
 * Notes of the "What's new" dialog, newest first. Add an entry when a release changes how
 * existing adventures or settings behave. `id` must stay stable: it marks what a user has seen.
 */
export interface WhatsNewEntry {
  id: string
  version: string
  title: string
  summary: string
  points: { label: string; text: string }[]
  /** What the reader should check or do. */
  action?: string
}

export const WHATS_NEW: WhatsNewEntry[] = [
  {
    id: 'dynamic-chapters-2026-12',
    version: '0.9.0-beta',
    title: 'Dynamic chapters start differently',
    summary: 'This affects adventures whose chapters use the progression mode Dynamic. Linear adventures start as before.',
    points: [
      {
        label: 'No automatic first chapter',
        text: 'A new game starts without an active chapter, unless the start scene is the activation scene of a chapter or a script starts one.',
      },
      {
        label: 'Activation scenes switch chapters',
        text: 'Entering the activation scene of another chapter now replaces the active one. The chapter left behind is not completed and starts again, with its start script, when its scene is entered again.',
      },
      {
        label: 'tw.sequences.clear() is permanent',
        text: 'The chapter stays cleared until a script or an activation scene starts one. This also works in Linear mode.',
      },
    ],
    action: 'If your dynamic adventure relied on the first chapter starting by itself, set its activation scene to the start scene. The validation in the editor lists chapters that never start.',
  },
]
