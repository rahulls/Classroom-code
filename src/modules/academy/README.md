# Rahul Shah Academy

Teaching tools for Rahul Shah Classes, kept apart from the classroom.

- **Address:** `/academy` (home), `/academy/solution-player` (the Solution Player).
- **Access:** the same teacher sign-in as the classroom (`requireUser`). The pages are not public.
- **Separate interfaces:** the Academy has its own layout (`src/app/academy/layout.tsx`) and its own header.
  It has no links to the classroom menu, and the classroom layout does not link to it.
- **No database:** nothing here reads or writes the database.

## Solution Player

Built from `SOLUTION_PLAYER.md` (the spec). It is ported to React because the app's Content Security Policy
(a per-request nonce, no inline scripts) blocks the plain-HTML version.

| Part | Where |
|---|---|
| Data format (section 4) | `solution-player/types.ts` |
| Step model (section 2): reveal index, notes, counter | `solution-player/steps.ts` (pure, tested) |
| Player: board, controls, keys, hash links, MathJax, script | `solution-player/SolutionPlayer.tsx` |
| Look (section 7), scoped under `.sp` | `solution-player/player.css` |
| Problems (section 9) | `solution-player/problems/*.ts`, registered in `problems/index.ts` |
| Template for a new problem | `solution-player/problems/_template.ts` |
| MathJax config and loader | `src/app/academy/solution-player/page.tsx` |
| Vendor files | `public/academy/vendor/` (MathJax 3.2.2 `tex-svg-full.js`; Lexend woff2 from `@fontsource/lexend` 5.3.0) |

**Adding a problem:** copy `_template.ts`, fill it in, import it in `problems/index.ts` and add it to `PROBLEMS`.
No change to the player is needed.

**Tests:** `npx vitest run src/modules/academy`.

**Not yet checked in a browser:** the acceptance checks in section 8 of the spec (keyboard, full screen, MathJax
rendering, no console errors) need a signed-in browser session. The type check and the step-model tests pass.
