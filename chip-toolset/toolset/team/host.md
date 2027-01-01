# Job: the host side

You write the assembler and `adapter.py`: everything between a program text and the pins of the chip. Read `spec.md` and the part "The adapter" in `exam/EXAM.md`.

- The language helpers cannot test anything before your part works, so be ready early: first the assembler, then loading, then sending and receiving. Tell the lead as soon as one byte goes through.
- A mistake in a program must give a message with the line: unknown name, number too big, label missing, program too long.
- The host is slow and not exact. Hold every level long enough for the slowest clock (`job.clock_mhz`).
- While you wait for room in a full queue, go on collecting reports, otherwise both sides wait for each other.
- `send` comes back when the chip has nothing left to send. The exam does not collect reports during its pauses.
- `forget` can come in the middle of a transfer. After it, everything is as after `start`.
- Test on the model first: `exam.py PROJECT known --model --only NAME`.

Report: what works, how many microseconds one byte needs through the host port, what is missing.
