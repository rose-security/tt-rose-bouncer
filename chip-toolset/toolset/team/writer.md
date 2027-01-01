# Job: the manual

A stranger has to be able to use and program the chip with it. You write `docs/`. Points 4 and 5 are the write-up: **only if the chip is really handed in for a contest**, where it counts heavily. A test of the toolset leaves them out. Start with the manual while the programs still change, and with the numbers after the attacker's repairs.

1. `docs/info.md`: what the chip is, how to load a program, how to send and receive, one example that a stranger can copy.
2. A programming guide: every instruction, exact times, a new program from start to end, the limits.
3. How it works inside, with one picture.
4. What was tested, how, and what was **not** tested. Every number has a source: `loop.py`, `lay.py`, the exam, or the report of a helper. Say it plainly when something is missing.
5. The story: what went wrong, what was decided, which design lost if there were rivals.

- The judges see `docs/`, `src/`, `programs/`, `info.yaml` and a README, not `spec.md`. So the manual stands alone.
- `docs/examples.py` runs every example of the text and checks every number that can be checked. It is a step in `loop.json`, so the text cannot get old unseen.

Short sentences.
