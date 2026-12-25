/** Editor shapes of an NPC's daily routine (backend: engine/rules/npc_routines.py). */

export const WEEKDAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'] as const
export type Weekday = (typeof WEEKDAYS)[number]
export const MAX_WINDOWS = 12
const DAY_MINUTES = 1440

export interface RoutineWindow {
  from: string
  to: string
  scene_id: string
  /** Empty = every day. */
  days?: Weekday[]
  position?: string
  activity?: string
  outfit?: string
}

export interface RoutineFormFields {
  routine: RoutineWindow[]
  stay_while_engaged: boolean
}

type RoutineSource = Partial<RoutineFormFields> | null | undefined

export function emptyWindow(): RoutineWindow {
  return { from: '08:00', to: '18:00', scene_id: '', days: [], position: '', activity: '', outfit: '' }
}

/** Defaults of the entity form (every entity type; only NPCs show them). */
export function routineFormDefaults(): RoutineFormFields {
  return { routine: [], stay_while_engaged: false }
}

/** Form values of a loaded NPC (editor payload first, raw metadata as fallback). */
export function routineFormFromNpc(npc: RoutineSource, metadata: RoutineSource): RoutineFormFields {
  const routine = npc?.routine ?? metadata?.routine ?? []
  return {
    routine: routine.map((window) => ({ ...emptyWindow(), ...window, days: [...(window.days ?? [])] })),
    stay_while_engaged: (npc?.stay_while_engaged ?? metadata?.stay_while_engaged) === true,
  }
}

/** The save payload part; windows without a scene would be dropped by the backend anyway. */
export function routineSavePayload(data: RoutineSource): RoutineFormFields {
  return {
    routine: (data?.routine ?? []).filter((window) => window.scene_id),
    stay_while_engaged: data?.stay_while_engaged === true,
  }
}

export function toggleDay(days: Weekday[] | undefined, day: Weekday): Weekday[] {
  const current = days ?? []
  const next = current.includes(day) ? current.filter((entry) => entry !== day) : [...current, day]
  return WEEKDAYS.filter((entry) => next.includes(entry))
}

export interface RoutineTemplate {
  id: string
  label: string
  /** Scenes are left open: the author picks them. */
  windows: Pick<RoutineWindow, 'from' | 'to' | 'activity'>[]
}

export const ROUTINE_TEMPLATES: RoutineTemplate[] = [
  {
    id: 'work',
    label: 'Day job',
    windows: [
      { from: '08:00', to: '17:00', activity: 'working' },
      { from: '18:00', to: '21:00', activity: 'spending the evening' },
      { from: '22:00', to: '07:00', activity: 'sleeping' },
    ],
  },
  {
    id: 'night-shift',
    label: 'Night shift',
    windows: [
      { from: '21:00', to: '05:00', activity: 'working' },
      { from: '06:00', to: '14:00', activity: 'sleeping' },
      { from: '16:00', to: '20:00', activity: 'running errands' },
    ],
  },
  {
    id: 'retired',
    label: 'Retired',
    windows: [
      { from: '09:00', to: '12:00', activity: 'taking a walk' },
      { from: '15:00', to: '18:00', activity: 'meeting friends' },
      { from: '21:00', to: '07:00', activity: 'sleeping' },
    ],
  },
]

/** The template's windows; every scene starts as the NPC's own scene. */
export function windowsFromTemplate(template: RoutineTemplate, homeSceneId: string): RoutineWindow[] {
  return template.windows.map((window) => ({ ...emptyWindow(), ...window, scene_id: homeSceneId }))
}

export function clockMinutes(text: string | undefined): number | null {
  const match = /^(\d{1,2}):([0-5]\d)$/.exec((text ?? '').trim())
  if (!match) return null
  const minutes = Number(match[1]) * 60 + Number(match[2])
  return minutes > DAY_MINUTES ? null : minutes % DAY_MINUTES
}

export interface TimelineSegment {
  /** Position in the routine; null = outside all windows (the NPC's own scene). */
  index: number | null
  start: number
  end: number
  left: number
  width: number
}

function isOpen(window: RoutineWindow, minute: number): boolean {
  const from = clockMinutes(window.from)
  const to = clockMinutes(window.to)
  if (from === null || to === null) return false
  const length = (to - from + DAY_MINUTES) % DAY_MINUTES || DAY_MINUTES
  return (minute - from + DAY_MINUTES) % DAY_MINUTES < length
}

/** The 24 hours of one weekday (or of a day without weekday windows) from midnight to midnight. */
export function routineTimeline(routine: RoutineWindow[], day: Weekday | null): TimelineSegment[] {
  const runsOn = (window: RoutineWindow, minute: number): boolean => {
    if (!window.days?.length) return true
    if (!day) return false
    // After midnight a window belongs to the day it started on.
    const startedToday = minute >= (clockMinutes(window.from) ?? 0)
    const startDay = startedToday ? day : WEEKDAYS[(WEEKDAYS.indexOf(day) + 6) % 7]
    return window.days.includes(startDay)
  }
  const borders = new Set([0, DAY_MINUTES])
  for (const window of routine) {
    for (const minute of [clockMinutes(window.from), clockMinutes(window.to)]) {
      if (minute !== null) borders.add(minute)
    }
  }
  const sorted = [...borders].sort((a, b) => a - b)
  return sorted.slice(0, -1).map((start, position) => {
    const end = sorted[position + 1]
    const index = routine.findIndex((window) => isOpen(window, start) && runsOn(window, start))
    return {
      index: index < 0 ? null : index,
      start,
      end,
      left: (start / DAY_MINUTES) * 100,
      width: ((end - start) / DAY_MINUTES) * 100,
    }
  })
}
