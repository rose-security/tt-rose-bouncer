# Start here: a chip in 65 minutes

You are the **lead**. You have three things: the contest rules, the exam (`exam/EXAM.md`) and this toolset. You build a chip from an empty folder until the exam gives full marks.
You may use up to 10 helpers at the same time. Give each one a file from `team/` and its own files to write. Two helpers never write the same file.

## The order

| Minute | You | Helpers |
|---|---|---|
| 0-15 | Read the rules and the exam. Choose one design. Write `spec.md`: everything that chip, model and programs must agree on. Short, but nothing open, see [spec](team/spec.md) | up to 3 [rivals](team/rival.md): each proposes a design on one page, you pick |
| 15-25 | Copy `starter/`, or `starter_sram/` if the design needs a memory. Answer questions about the spec at once, and write every answer into it | [chip](team/chip.md), [model](team/model.md), [host](team/host.md) (assembler and adapter), all from the spec alone. [Languages](team/language.md) write their programs at the same time and try them on the model as soon as it runs |
| 20-45 | `loop.py` after every change. The first look starts as soon as the lint is clean. First GO of the layout: start drawing at once | [tests](team/tests.md): chip against model, random, written from the spec at the same time as the chip. [attacker](team/attacker.md) as soon as the first language works, then the language helpers repair |
| 45-60 | The chip is frozen. If a fault forces a change of the chip, the layout starts again, so ask first: can a program work around it? | languages, [judges](team/judge.md), [writer](team/writer.md) |
| 55-65 | Test on the finished netlist (`exam.py PROJECT real --run RUN`), exam, secret languages | languages for the secret ones, one each |

**Measured in a full run** (8x4 tiles, 21,000 cells, 11 helpers in all, one Mac): spec after 16 minutes, chip after 24, first language after 26, all known languages after 31, last repair of the chip after 57, secret languages 9 minutes, finished after 89. The layout was started three times: too few tiles, then a forecast that was too good. And it was 3 times slower than on a free computer, because tests ran beside it. All three are repaired, so plan 65 minutes.

**Measured in a trial** (a small chip, 4 languages, 9 helpers, one Mac): first byte after 3 minutes, all languages right on the chip after 10, layout finished after 14, the attacker's six breaks repaired after 19. The helpers waited for each other almost never, because all of them began with the spec.

## Rules that save the most time

1. **After every change: `python3 toolset/loop.py .`** Never run a slow test by hand. Never wait for one either: slow steps run in the background, and the loop reports them.
2. **Never draw a chip without a GO** from `lay.py look`. **Begin with the most tiles that the rules allow.** Making a finished chip smaller is easy. In a full run the first size was too small, and 8 minutes were lost.
3. **Tests give way to the layout.** `loop.py`, `exam.py` and `bench.py` do it by themselves. Start every other test with `toolset/polite`, for example `toolset/polite python3 test/run.py`. Without it the layout is up to 40 times slower while tests run. Tell every helper.
4. **If two things do not need each other, do them at the same time.** If you catch yourself waiting, give a helper something.
5. **When the chip is frozen, repair in the programs.** In the trial the attacker broke six things, and none needed a change of the chip.
6. **When chip and model differ, look into the spec first.** Say there who is right, then repair. Write every answer into the spec and tell the helpers it concerns.
7. **Whoever wrote something does not judge it.** The judge gets the outside description of a language and the recording, not the program.
8. When the same fault comes back three times, stop and name the assumption that could be wrong.

## Tools

| Command | For |
|---|---|
| `loop.py PROJECT` | all tests that the last change can have broken |
| `loop.py PROJECT times` | where the time goes |
| `lay.py look PROJECT` | is the chip worth drawing? |
| `lay.py draw PROJECT` | the finished layout, with the official check |
| `exam.py PROJECT known` | the open languages of the exam |
| `exam.py PROJECT known --model` | the same on the model, before the chip is ready |
| `exam.py PROJECT robust --lang uart` | clocks far apart and noise, for daily work |
| `exam.py PROJECT real --run RUN --only uart` | one language on the gates of the finished layout |
| `exam.py PROJECT record --to DIR` | recordings of the wires for the unseen judges |
| `polite COMMAND` | every test of your own, so that the layout keeps its speed |
| `bench.py PROJECT uart` | 120 simple attacks in some seconds. For the attacker and for every language helper |

Write down the minute at every step of the table in `minutes.md`: one line, time and what is done.
