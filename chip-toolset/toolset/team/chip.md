# Job: the chip

You write `src/`, `src/config.json`, `info.yaml`, and in `loop.json` only the lint and layout steps. Read `spec.md` first, nothing else is binding. If something is open there, take the reading that is closest to the text, go on, and tell the lead.

- One clock for everything, if the spec does not demand another one. Every input pin goes through two flip-flops before you use it.
- A reset for every flip-flop that decides something.
- Keep the logic between two flip-flops short. `lay.py look` names the two ends of the longest way.
- Small is fast to draw: count flip-flops before you add some.
- **More than about 1,000 bits:** take an SRAM block of the PDK, see `toolset/starter_sram/README.md`.
- **A memory made of cells:** latches need about 60 % of the area of flip-flops. Open each word with its own flip-flop, never with a gate in the clock. In the trial the gated version cost 390 clock buffers instead of 43, 7 ns, and wrote a wrong word during a reset. The layout tool does not measure these ways by itself, see `toolset/latch.tcl`.
- After every change: `loop.py`. Hand over when it says OK and `lay.py look` says GO. Then draw at once. Programs may still change, the chip not.

Report: what works, how big it is, the timing, what is missing.
