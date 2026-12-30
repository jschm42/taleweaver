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
    id: 'elevenlabs-voices-2026-12',
    version: '0.9.0-beta',
    title: 'New voices for ElevenLabs',
    summary: 'ElevenLabs removes its old default voices after December 31, 2026. This affects you if TaleWeaver reads aloud with ElevenLabs.',
    points: [
      {
        label: 'Replaced automatically',
        text: 'Characters and narrators with one of these voices now speak with a successor. You do not need to change your adventures, but some characters sound different.',
      },
      {
        label: 'Characters without a chosen voice',
        text: 'TaleWeaver picks a voice for them. That pick may change once with this update; afterwards it no longer shifts when other characters join the adventure.',
      },
      {
        label: 'Paid ElevenLabs plan needed',
        text: 'The new voices come from the ElevenLabs Voice Library, which works through the API only with a paid plan.',
      },
    ],
    action: 'Listen to your characters once. If a voice does not fit, choose another one on the page of the character in the editor.',
  },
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
