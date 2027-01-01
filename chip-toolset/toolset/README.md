# Chip toolset

From an idea to a finished Tiny Tapeout chip, with as little waiting as possible. Every tool answers one question and says what to do next.

**New here? Read [START.md](START.md).**

| Tool | Question | Time |
|---|---|---|
| `loop.py` | did my last change break something? | seconds |
| `lay.py look` | is this chip worth drawing? | about 7 min for a full 8x4 chip, 2 min for 2x2 |
| `lay.py draw` | the finished layout: is it clean? | 6 min for an 8x4 chip that is 40 % full, about 35 min when it is 70 % full, 3 min for 2x2. The official check needs 1 to 6 min more |
| `bench.py` | two chips, their hosts and a free hand on the wires, for attacks | |
| `polite` | how does a test give way to the layout? | |
| `latch.tcl` | how to measure the timing behind latches | |
| `team/` | what does each helper do? | |
| `starter/` | an empty project that already passes lint and layout | |
| `starter_sram/` | the same with one SRAM, and how to place more | |

## loop.py

`python3 loop.py PROJECT` after every change. The project's `loop.json` lists the steps, see the head of the file.

- The cheapest level runs first, the steps of a level run side by side.
- A step whose files did not change is skipped.
- It stops at the first fault and shows only that one, with the command that repeats it.
- Cut big tests into one step per case, and give long tests a short version at a lower level. See `team/tests.md`.
- A step can name the files that it builds (`makes`). When one is missing, the step runs again.
- If a step ends with 0 but its answer says FAIL, the loop warns you.
- Slow steps, such as the layout, run in the background. When their files change, they are stopped and started again.

## lay.py

```
python3 lay.py init PROJECT     # once: writes the recommended settings into src/config.json
python3 lay.py look PROJECT     # after every change of the chip
python3 lay.py draw PROJECT     # once, after a GO
```

**Why a look first?** Drawing the wires takes most of the time. But whether signals arrive in time is known before. In the project where this tool comes from, five full layouts failed, all five only because of timing, and took 6.5 hours. The standard flow measures the timing before drawing in one case only (typical) and draws anyway.

**The rule for GO** (main clock, before the wires):

| | Slow and hot: setup | Fast and cold: hold |
|---|---|---|
| Look 1, after placing and the clock tree | at least -0.30 ns | at least 0.07 ns |
| Look 2, after planning the wires | at least 0.05 ns | at least 0.07 ns |

Other clocks need 0 in both. The limits come from 16 finished layouts of two chips on IHP SG13CMOS5L. On other chips they are a good start, not a law.

**The wire load (`LAYERS_RC`).** The files of the factory give a wire only its capacitance towards the ground: 0.093 fF for each µm. In 18 finished layouts it was 0.15 to 0.19, because about half of it goes to the neighbour wires. So the setup forecast was wrong for every chip:

| Assumed load, fF per µm | Finished setup compared with look 2, 16 layouts |
|---|---|
| 0.093 (factory) | 1.4 to 2.7 ns worse |
| 0.16 | between 0.5 worse and 0.4 better |
| 0.18 (our setting) | between 0.03 worse and 0.9 better |

`lay.py init` writes 0.18 into `src/config.json`. Then the tool also repairs slow ways before the wires are drawn, not after. Without the setting `look` still counts with 0.18.

**What the settings do**

| Setting | Effect, measured on that chip |
|---|---|
| `GRT_LAYER_ADJUSTMENTS` = 0, 0.5, 0, 0, 0 | wires move from the crowded layer 2 to the nearly empty layer 4: half the mistakes in every round |
| `DRT_ANTENNA_REPAIR_ITERS` = 3 | the tool drew everything again up to 8 times, also with nothing left to repair |
| all processors | for drawing: 15 instead of 8, 1.3 times faster. For the looks only 6: the placement waits at every step for its slowest thread |
| the four slack margins | the last timing repair leaves enough reserve for the finished wires |
| `RUN_MAGIC_DRC` = 0 | the official precheck looks for the same mistakes with KLayout. Magic needed 81 s for 2x2 tiles and minutes for 8x4 |
| `LAYERS_RC` | the forecast knows how slow the wires really are, see above |

**Good to know**
- In the first minute `look` says how full the chip is. Above 50 % the wires get crowded: take more tiles if the rules allow it.
- `draw` asks the finished drawing if every cell has power. The number `power_grid_violation` in LibreLane's own files is counted before the last stripes are drawn. It can be 12,000 on a good chip.
- The settings live in the project's own `src/config.json`. So the official build on GitHub makes the same layout.
- A hold error cannot be cured by a slower clock. A setup error can.
- If the forecast is above 40 minutes, the chip is too crowded. Make it smaller first.
- **Tests beside a layout have to be polite** (`toolset/polite`). Placement of a chip with 15,700 cells: 11 s on a free computer, 349 s with 30 busy tests and 15 threads, 30 s with 6 threads, 8.5 s with 6 threads and polite tests.
- A drawing leaves 4 processors free for the tests. If nothing else is running, set `CHIP_CORES` to all of them.
- Do not draw the empty starter on 8x4 tiles as a test: it is filled with 115,000 tiny cells, and the official check then needs more than 10 minutes. With 2x2 tiles it takes 3 minutes in all. A real 8x4 chip needs 5 for this check.
- Never draw two chips at the same time: each of them wants all processors, and both get slow. Two looks side by side are fine.
- When `lay.py` is stopped, it also stops its container.
- The times of all steps are in `$CHIP_WORK/times.jsonl`.
