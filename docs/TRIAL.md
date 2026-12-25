# The blind trial: can a stranger teach the chip a language?

151 languages say what the chip can do in the hands of the people who built it. They do not say how hard it is for somebody else. So we asked five strangers.

**The strangers** were five fresh sessions of an AI model (Claude Opus 5.6). None had seen the chip, this repository or our notes. Each got a folder with the manual, the bit-exact specification, the assembler and the simulator, one language to teach, and no help. No example program was in the folder.

**What they did not get:** `programs/`, the test entries of other languages, the other documents, the hardware source.

## Who chose the languages?

Not us. The rule was fixed before the draw:

1. Every protocol that [sigrok](https://sigrok.org) can decode directly from the wires, that carries data, that needs at most four wires, and that the project did not have yet. Seven were left: `dsi`, `em4305`, `maple_bus`, `ook_oregon`, `parallel`, `sda2506`, `t55xx`.
2. Sort them by SHA-256 of the name followed by the commit id of version 1 (`9493fb0047a746f4e8214cd3d71d4ec14e05c3fa`).
3. Take the first five: `t55xx`, `em4305`, `dsi`, `parallel`, `sda2506`.

`maple_bus` and `ook_oregon` were not drawn, and nobody has tried them.

## Who judged?

`test/trial/judge.py`, after a session had finished. It takes the session's program and its function `make(data)`, and calls it with random data that the session never saw. Every transfer runs with four sets of clocks and power-up values, once with three chips on one bus and once with five chips and a middle. A run counts as right only if every chip reports the right data **and** sigrok, which knows nothing of the chip, reads the right data from the wires.

## Result

| Language | What it is | Words | Runs until it worked | Judge |
|---|---|---|---|---|
| `parallel` | parallel bus, one clock and three data wires | 18 | 1 | 24 of 24 |
| `sda2506` | Siemens EEPROM of old TV sets, three wires | 45 | 1 | 16 of 16 |
| `t55xx` | writing RFID tags: 125 kHz field with gaps | 85 to 92 | 1 | 16 of 16 |
| `em4305` | writing RFID tags of another maker, with parity in rows and columns | 150 | 1 | 16 of 16 |
| `dsi` | lamp control, Manchester code | 31 | 3 | 16 of 16 |

All five work. No session needed a change of the chip. The time was 5 to 30 minutes per language, with 11 to 36 calls of a tool.

The programs are in `programs/`, the test entries in `test/trial/`, unchanged. They run with all other languages in `test/run.py`.

## What the trial does not show

- The strangers are AI sessions, not people. A person needs longer.
- They did not use the manual alone. All five also read the assembler and the test program in the folder.
- The sessions wrote the expected text of sigrok after reading its decoder. That proves that the data arrives, not that sigrok is right about the language.
- Only `sda2506` goes in both directions. For the others sigrok does not decode an answer.
- `sda2506` was written from summaries on the web, because the data sheet could not be read.
- Every command of the sessions was logged. `test/trial/audit.py` lists each call that left the folder: web pages about the language, sigrok, and one log file of a session's own test.

## What it changed

The sessions wrote down where the manual let them down. This was worth more than the score:

| What they said | What we did |
|---|---|
| `.pre CLK / 1000000 - 1` was silently cut at the first space | repaired in the assembler |
| the owner's `get` reads what it drives itself; the manual said "reads the wires" (cost `dsi` one run) | corrected |
| nothing about languages where the length of a pulse is the bit | new pattern, with `sys track` |
| no example for parity | new example, tested even, odd and mixed |
| the words of a test entry are not explained | new table |
| time constants have 16 bits | said, with a way around it |
| how a frame of any length ends, several data wires, numbers with fewer than 8 bits | new patterns |

`test/t_manual.py` runs the examples of the manual with every test, so they stay true.
