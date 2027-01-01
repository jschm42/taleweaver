---
description: Every visible frontend change must also work on phones (reference Samsung S23) - layout breakpoints, touch input, required checks.
trigger: glob
globs: "frontend/src/**/*.vue, frontend/src/**/*.css, frontend/index.html"
paths:
  - "frontend/src/**/*.vue"
  - "frontend/src/**/*.css"
  - "frontend/index.html"
---

# Mobile UI Guidelines

Applies to every visible change: play view, fights, TaleClash, portal and Workbench. A UI task is
not finished before the phone layout was looked at.

## Layout

1. Reference device is a Samsung S23: **360 x 700 CSS px** upright, about **360 x 380** with the
   keyboard open and about **780 x 330** held sideways.
2. The page never scrolls sideways, and no button, tab or label is cut off. Only deliberate
   strips (character row, card hands, tabs) scroll horizontally.
3. Use the shared queries in `frontend/src/composables/useViewport.ts` (`usePhoneLayout`,
   `useCompactDock`, `useTouchInput`) and the same limits in CSS: `max-width: 639px` for phones,
   plus `max-height: 480px` for phones held sideways. Do not invent new breakpoints.
4. Fixed minimum heights (`min-h-[420px]` and the like) belong to the desktop layout only; on
   phones the main content gets the free space and side panels open on demand.
5. New cards in the play view's action bar go into the **More** menu on phones unless they are
   needed all the time (`components/game/immersive/dockTypes.ts`).
6. The document itself never scrolls (`App.vue`), so a page root scrolls itself:
   `h-full overflow-y-auto`, never `min-h-screen`, which cuts off the lower part.
   Dialogs fit the same way: `max-h-full` inside a padded `fixed` layer, not `100vh`, which is
   taller than the screen while the browser's address bar is shown.

## Touch

7. Nothing may depend on hover, right-click or a key alone. Offer a tap or a long press, and word
   hints for touch where they mention the mouse or a key.
   Touch is not only phones: tablets get the wide layout and have no mouse either. A new action in
   the play view's header also needs an entry in `composables/useSessionMenu.ts` (**More** menu).
8. Main touch targets are about 40 px or larger. Text fields use at least 16 px text on phones,
   otherwise mobile browsers zoom in on focus.

## Before finishing

9. Check the changed screens at 360 x 700 and, for touch, as a tablet (800 x 1280); play view, fight and duel changes also sideways, and
   screens with a text field also with the keyboard height. Then check that the desktop layout
   (1280 px) is unchanged.
10. Report which sizes you checked. Do not claim a visual result you did not look at.
