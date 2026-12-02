# Headless probe

A stand-alone BlitzLLVM program that checks what the co-op server process needs when it runs with
`BLITZLLVM_HEADLESS=1` (no window, no GPU): loading a real Stranded map (preview image, colour map
texture, terrain, objects, units), collisions, picks, animation, a 60 Hz `CreateTimer` loop and UDP
on loopback. It is work item 1.0 of the co-op plan.

Build and run it from the repository root, so that `mods/Stranded II/` is found:

```sh
blitzcc -O2 -o build/headless_probe tools/headless-probe/headless_probe.bb
BLITZLLVM_HEADLESS=1 build/headless_probe -out headless_probe.txt
```

Options:

- `-map <file>` picks the map (default `mods/Stranded II/maps/adventure/map05.s2`, the largest).
- `-out <file>` is where the results go (default `headless_probe.txt`).
- `-graphics 0` skips `Graphics3D`.
- `-idle <seconds>` keeps the process running a 60 Hz loop afterwards, to test signals such as SIGTERM.

Every check writes one line: `PASS`, `FAIL` or `INFO`, its name and the details. Run it once headless
and once with a window and compare the two files to see what headless mode changes.
