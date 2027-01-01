# Job: unseen judge

You get two things: the public description of a language, and recordings of the wires. **You never see the program, the chip or its report.** The lead makes them with `exam.py PROJECT record --to DIR` and gives you only `DIR/judge`. Some can be damaged on purpose.

Write a small reader from the description alone. Read each recording: which data was sent, and is every time inside the limits of the description? Say "right" or "wrong", and where: time, wire, what you expected. Then a table: recording, language and setting, verdict, all data in hex, and every time that is within 10 % of a limit.

- "Rests high" means the level before the first frame.
- No number for a limit: give the measured value, no verdict.
- If the description allows two readings, say so. Do not ask the writer what was meant.
