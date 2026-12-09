# Main menu redesign

## Why

The main menu was drawn for 640x480: 190x45 plank buttons pinned to the left edge. At 1440p they look tiny and lost.
Every game now runs its own server process (single-player too) and co-op is coming, so the menu also needs a place
to host and join games. Joining is only possible with `-join` on the command line today.

## Goals

- Resolution independent: everything sized in UI pixels (1920x1080 = scale 1.0, `ui_render.bb`), anchored to the
  screen edges, so it looks the same from 1080p to 4K and from 4:3 to 32:9.
- Keep the desolate Stranded look: the weathered plank buttons and the Stranded logo, no modern flat panels.
- One flow for single-player and co-op: New / Load / Join instead of a Singleplayer/Multiplayer split.
- Keyboard and gamepad navigable (focus moves between entries, Enter activates, Escape goes back).

## Non-goals

- No Editor, no Adventure, no prepared Single Island maps (Xaymar, 2026-12-09: all worlds are generated; those
  stop working in the future). The menu stops offering them. Deleting their code is separate work.
- No redesign of the Options pages' contents in this pass; they move next to the column unchanged.
- No relay/master server browser (direct address + LAN discovery only, per the co-op plan).

## Anti-goals

- A menu that looks like a generic flat launcher.
- Blurry stretched 190x45 plank art at large sizes.

## Approaches considered

- **A: Full-height left column, sub-pages beside it (picked by Xaymar).** Keeps the menu fly-through visible,
  works on any aspect ratio. Xaymar's refinement: keep the plank buttons, no wood panel behind them.
- B: Big cards along the bottom. Console-like, hides the island, needs a new visual language.
- C: Top tab bar with one big centered panel. Good for dense pages, hides most of the scene.

Mockups: project files `menu-redesign/` (a, b, c, d, e). The chosen look is `e-planks-quit-entry.png`.

## Layout (UI pixels, 1920x1080 reference)

- **Logo** (`sys\gfx\title.webp`) top left, ~460 wide, at 30,60. The centered title over the scene goes away.
- **Entries**, planks ~400x90 with 12 gap, stacked from the bottom of the left column:
  New Game, Load Game, Join Game, Options, then a gap, then Quit. Hover/focus uses `bigbutton_over`.
- **Credits box** bottom right: Unreal Software logo, "Credits", version line. Clicking opens the credits page.
- **Sub-pages** open as a panel right of the column (existing window art for now), the column stays visible with
  the active entry highlighted; Escape or the active entry again closes the page.

Quit placement (column entry vs top right) was left open by Xaymar; builder's call: column entry (easier to find,
reachable with keyboard/gamepad). Both mockups exist if he prefers the corner.

## Pages

- **New Game:** the random island options that exist today (size, terrain, profile), a "Let others join" switch
  (makes the server reachable and LAN-discoverable, shows address:port and join token once running), Start.
  Once world generation is playable this page takes a seed and island settings instead.
- **Load Game:** save list (newest first) with the same "Let others join" switch, Load.
- **Join Game:** LAN list filled by `NetDiscover` (net.bb), plus an address:port and token field, Join. Uses the
  same path as `-join`.
- **Options:** the existing input/graphics/sound pages, positioned beside the column.
- **Credits:** the existing scroller.

## Building blocks

- A retained `TMenuButton` Type (label, rect, state, action) in a new include, drawn through the UI layer; menu
  pages own lists of them instead of the many `MENU_*` Consts and `inSlider/inCheck` Dims where it's practical.
- The plank is split into left cap / repeating middle / right cap (cut from `bigbutton.webp` or a new higher
  resolution plank) so it stays sharp at any width.
- Text via the existing bitmap font for now; a larger font size may be needed for the 90 px planks.

## Left to the builder

- Exact sizes and spacing, and how the plank is sliced.
- How much of the old `Menu()` Select is replaced in the first PR vs. later ones (small commits, one change each).
- Test on Irkela or Shibela (Vulkan), screenshots at 1080p, 1440p and an ultrawide size.
