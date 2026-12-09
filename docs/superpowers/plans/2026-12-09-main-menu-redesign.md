# Main Menu Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 640x480 plank stack with a resolution-independent left column (logo, New/Load/Join/Options, Quit, credits box), then give New/Load a "let others join" switch and add a Join page.

**Architecture:** New `includes/menu_column.bb` holds Types for the column (`TMenuColumn`, `TMenuButton`) drawn through the existing UI layer (`ui_render.bb`, 1920x1080 = scale 1.0). Two small additions to the UI layer draw images and bitmap text scaled. `menu.bb`'s `MENU_MAIN` case calls the column; sub-pages keep their 800x600 window code, moved right of the column by `ui_layout.bb`.

**Tech Stack:** BlitzLLVM (modern mode, strict typing), existing UI layer, bitmap fonts (`load_bmpf.bb`), `net.bb` discovery.

**Spec:** `docs/superpowers/specs/2026-12-09-main-menu-design.md`

## Global Constraints

- Functions/Types PascalCase, Locals/Globals camelCase, Consts SCREAMING_SNAKE_CASE; run `tools/stylefix` if unsure.
- Types over Globals/Consts (Xaymar 2026-12-09): no new Dims; new state lives in Type fields; Consts only for true constants.
- No Gosub, no large Local arrays, all declarations typed (`tools/typefix` rules).
- No BlitzLLVM changes; report missing engine features instead.
- One change per commit, author `Narta Xaymar Dirks <info@xaymar.com>`, Co-Authored-By Claude line.
- Layout values in UI pixels: logo 460 wide at 30,60; planks 400x90, gap 12, x=30; Quit after an extra 28 gap; credits box 360x120, 30 from the bottom-right corner.
- Test with Vulkan (lavapipe in the cloud; Irkela or Shibela for the real-GPU check).

## Review Focus

- Small windows (800x600, uiScale 1.0, uiHeight 600): the column must still fit; planks shrink (min 60 high) before overlapping the logo. Test at 800x600.
- Ultrawide (3440x1440, 5120x1440): column stays left, credits box right, sub-page window not stretched. Screenshot at 3440x1440.
- Resolution change in Options (ApplyDisplayMode): column relayouts without restart. Change 1920x1080 -> 2560x1440 at runtime and screenshot.
- Hover with the mouse and keyboard focus at the same time: only one highlighted plank; mouse movement takes over focus.
- Escape on the main page still asks to quit; Escape on a sub-page goes back to the main page (no quit prompt).

---

## PR 1: Main column

### Task 1: Scaled drawing in the UI layer

**Files:**
- Modify: `includes/ui_render.bb` (next to `UIDrawPart`)
- Modify: `includes/load_bmpf.bb` (next to `BmpfTxtC`)

**Interfaces:**
- Produces: `UIDrawImageScaled:Void(image:Int32,x:Int32,y:Int32,w:Int32,h:Int32,frame:Int32=0)` (whole frame into w x h, ignores handle), `UIDrawImageRectScaled:Void(image:Int32,x:Int32,y:Int32,w:Int32,h:Int32,rx:Int32,ry:Int32,rw:Int32,rh:Int32,frame:Int32=0)`, `BmpfTxtCScaled:Void(x:Int32,y:Int32,txt$,id:Int32,scale#)` and `BmpfLenScaled:Int32(txt$,id:Int32,scale#)`.

- [ ] Step 1: Implement both UI functions on `UIQuad` (same frame/UV math as `UIDrawPart`, destination rect w x h). With `uiToScreen=0` fall back to the unscaled call.
- [ ] Step 2: Implement `BmpfTxtCScaled` via `UIDrawImageRectScaled` per glyph, advancing by `Int(width*scale)`.
- [ ] Step 3: Verify: temporary call in the main menu drawing `title.webp` at 460 wide and "New Game" at scale 2.0; build, run under Xvfb 2560x1440, screenshot; glyphs evenly spaced, no gaps. Remove the temporary call.
- [ ] Step 4: Commit "Draw images and bitmap text scaled in the UI layer".

### Task 2: Three-slice plank

**Files:**
- Create: `includes/menu_column.bb` (Included after `gui.bb` in `StrandedII.bb`)

**Interfaces:**
- Consumes: Task 1.
- Produces: `Type TPlankArt` (fields `image:Int32[2]` normal/over, `capW:Int32`), `PlankArtLoad.TPlankArt()`, `PlankDraw:Void(art.TPlankArt,x:Int32,y:Int32,w:Int32,h:Int32,over:Int32)`.

- [ ] Step 1: `capW` = 24 source pixels. Caps scaled by h/45 in both axes; middle stretched to fill. If w is smaller than both caps, draw the whole image scaled.
- [ ] Step 2: Verify with planks of width 200, 400 and 900 at height 90 under Xvfb 2560x1440: no seams, caps undistorted.
- [ ] Step 3: Commit "Draw plank buttons in three slices at any size".

### Task 3: Menu column Types and input

**Files:**
- Modify: `includes/menu_column.bb`

**Interfaces:**
- Consumes: Task 2.
- Produces:
  - `Type TMenuButton` fields `label$`, `action:Int32`, `x/y/w/h:Int32`, `group:Int32` (0 entries, 1 Quit), `TMenuColumn` field `buttons:TList`-style list via `First/After` of a column id, `focus.TMenuButton`, `over.TMenuButton`, `art.TPlankArt`, `logo:Int32`, `logoW/logoH:Int32`.
  - `MenuColumnCreate.TMenuColumn()`, `MenuColumnAdd.TMenuButton(col.TMenuColumn,label$,action:Int32,group:Int32=0)`, `MenuColumnLayout:Void(col.TMenuColumn)` (uses uiWidth/uiHeight; call on create and when uiWidth/uiHeight changed since last layout), `MenuColumnUpdate:Int32(col.TMenuColumn)` (returns the activated action or 0), `MenuColumnDraw:Void(col.TMenuColumn,active:Int32)`.
  - Action Consts in `load_const.bb`: `MENU_ACTION_NEW`, `MENU_ACTION_LOAD`, `MENU_ACTION_JOIN`, `MENU_ACTION_OPTIONS`, `MENU_ACTION_QUIT`, `MENU_ACTION_CREDITS` (1..6).
- [ ] Step 1: Layout from the bottom up: Quit at uiHeight-30-90, extra gap 28, entries above with gap 12. If the top entry would be above logo bottom+20, shrink plank height (min 60) and gaps proportionally.
- [ ] Step 2: Input: mouse over a plank sets `over` and `focus`; Up/Down (KEY 200/208) move focus with wrap; Enter (28) or left click activates. Mouse only takes focus when it moved (`inMx<>inMxo Or inMy<>inMyo`).
- [ ] Step 3: Draw: logo scaled to logoW at 30,60; planks via `PlankDraw` (over = focused or active page); labels `BmpfTxtCScaled` scale `h/45.0`, font 1 when highlighted, Quit label font 3.
- [ ] Step 4: Commit "Add a menu column of plank buttons".

### Task 4: Main page uses the column

**Files:**
- Modify: `includes/menu.bb` (`MENU_MAIN` case, `MenuStart`)

**Interfaces:**
- Consumes: Task 3.
- [ ] Step 1: Create the column once in `MenuStart` (stored in a field of the existing menu state; add `Type TMenuState` with `column.TMenuColumn` and one Global `menuState.TMenuState` if no menu Type exists yet). Entries New Game, Load Game, Join Game (inactive-looking label until PR 3 but still present), Options, Quit. Strings: add to the mod's string file next to sm$(40..48), don't hard-code.
- [ ] Step 2: Replace the `MENU_MAIN` button block: New -> `MenuSet(MENU_RANDOM)`, Load -> existing load path, Options -> `MenuSet(MENU_SET_IN)`, Quit/Escape -> existing quit prompt. Drop Adventure, Single Island, Editor and the centered `gfxTitle`. Keep right-click explosion and the version text (moved into the credits box in Task 5).
- [ ] Step 3: Verify under Xvfb at 800x600, 1920x1080, 2560x1440, 3440x1440: screenshots; mouse hover and Up/Down/Enter work (xdotool).
- [ ] Step 4: Commit "Show the main menu as a plank column".

### Task 5: Credits box

**Files:**
- Modify: `includes/menu_column.bb`, `includes/menu.bb`
- [ ] Step 1: `MenuCreditsBoxDraw:Int32()` draws `woodback_dark` scaled to 360x120 at the bottom-right (30 margin), `logo.webp` 170x73 inside left, "Credits" label (font 0, scale 1.5) and `GAME_VERSION$` (font 5) right; returns 1 when clicked. Click -> `MenuSet(MENU_CREDITS)`.
- [ ] Step 2: Screenshot at 1920x1080 and 3440x1440; commit "Move credits and version into a box at the bottom right".

### Task 6: Sub-pages beside the column

**Files:**
- Modify: `includes/ui_layout.bb` (`UpdateUILayout`), `includes/menu.bb` (sub-page Back/OK buttons)
- [ ] Step 1: In the menu section, `uiOriginX` puts window x 215 at column right (30+400) + 40, vertically centered; in-game keeps today's layout.
- [ ] Step 2: Sub-pages draw the column (active page highlighted) instead of their own left-edge buttons; their Back/OK/Start move into the window's bottom row (window coords y 545, x 236 and 640). Escape on a sub-page = Back.
- [ ] Step 3: Screenshots of every sub-page at 1920x1080 and 800x600 (window must not overlap the column at 800x600: if it would, hide the column while a page is open). Commit "Open menu pages beside the column".

Open PR 1 (draft until the real-GPU check on Irkela or Shibela passes).

## PR 2: Let others join (New and Load)

### Task 7: Host switch

- [ ] Step 1: Investigate first: how the server binds its port and whether `discoverable` (net.bb `TNetHost`) can be set from the game (server_process.bb / server_control.bb). Write findings into the PR description.
- [ ] Step 2: Add a "Let others join" checkbox to New Game and Load Game; store in `settings\hostOpen` (saved like other settings). Pass it to the server start so it listens on `NET_DEFAULT_PORT` and answers DISCOVER only when on.
- [ ] Step 3: In game, the join line (address:port token) already printed to the console also shows in the pause menu when hosting. Commit per change.

## PR 3: Join page

### Task 8: Join Game page

- [ ] Step 1: `MENU_JOIN` page: list from `NetDiscover` (refresh every 2 s while open, entries name/map/players), address:port input and token input (`GUIInput`), Join button.
- [ ] Step 2: Joining reuses the `-join` path: factor the startup join out of `load_commandline.bb`/`server_process.bb` into `ServerJoin(sp.TServerProcess,address$,port:Int32,token$)` and call it from both.
- [ ] Step 3: Verify: two game instances on one machine (host with switch on, second joins via LAN list and via address). Commit per change.
