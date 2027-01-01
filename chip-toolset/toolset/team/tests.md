# Job: tests between chip and model

You write `test/` and the steps in `loop.json`.

1. Random programs and random pins: chip against model, every clock, **every register that the spec names**. One minute in the loop, longer runs in the background with other seeds.
2. Random start values in all flip-flops and memories before the reset.
3. Plant 20 small faults into a copy of the chip (`+` for `-`, a swapped wire, a missing reset). Every fault must be found. For each one that is not: make the test stronger.

How to cut the steps in `loop.json`:
- **One step per case**, not one step for all cases: one step per program, per seed, per mode. Then the first fault stops the rest, and a change of one program runs only its own test.
- `reads` names only the files that this case needs.
- **Every long test twice:** a short version at a low level, the long one at a high level. Most faults already show in the short one.

- **Every step must be able to fail.** Plant one fault and look: does the command end with an exit code other than 0? A test that only prints FAIL is no test for the loop.

What the short tests of the last project missed, found by putting old bugs back:
- **Clocks:** run every program with several clock errors, also the fastest and the slowest allowed. A pulse that is long enough with an exact clock can be too short with a fast one.
- **After trouble:** noise on the wire or nobody answers. Is the next transfer right again?
- **Arrival at any moment:** new data that comes while the host is reading. Move it clock by clock over the whole read.
- **The end at any moment:** the other side stops right after the last clock edge.

- **Repairs:** each break of the attacker becomes a step, with the script that showed it. The exam alone does not notice when such a repair is lost again.
- **Real reset moments:** let the reset begin in both halves of the clock.

How to work:
- **Test a snapshot.** Copy the folder first. Other helpers change files while your test runs, and a mix of old and new files shows faults that are none.
- Registers inside the chip: Verilator with `--public-flat-rw`, or a small module that looks at them.
- Compare every register in every clock, but the program memory only one word per clock, and a written word at once.
- Count that every special situation has really happened (queue full, timeout, two edges in one clock), and fail if one never does.
- Start long tests that are not in `loop.json` with `toolset/polite`, or the layout beside them gets very slow.
- `toolset/bench.py PROJECT NAME` is one step for each language. In the trial the language tests were green while the attacker still broke six things.

Print one line for a fault: when, what it is, what it should be. Then stop.
