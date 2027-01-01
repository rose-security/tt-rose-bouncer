# Job: languages

You get a list of languages from the lead and write one program file for each. Write at once from the spec, do not wait for the chip: try them on the model, then on the chip.

For each language: read its description in the exam. Write sender and receiver. The clocks of the two sides differ, and the data is random: a program that works only with one number is wrong.

| Command | For |
|---|---|
| `exam.py PROJECT known --model --only NAME` | on the model. Without `--model` on the chip |
| `exam.py PROJECT robust --lang NAME [--model]` | clocks 3 % apart, and noise |
| `toolset/bench.py PROJECT NAME` | simple attacks: spikes, `forget` at any moment, a sleeping host. No breaks allowed, look at every note |
| `exam.py PROJECT speed` | `uart`, `spi`, `i2c` get points for speed. It tries only some numbers of clocks for each bit, see `exam/speed.py` |

- Use bytes that look different backwards and inverted, for example 0x1D, not 0x5A.
- If a language needs something that the chip cannot do: tell the lead at once, with one sentence and the smallest addition that would help. Then go on with the next one.

**What the attacker broke in the trial, although the exam was happy.** Build it in from the start:
1. **No wait without an end.** Every wait for the other side has a timeout, then all wires are let go. Otherwise two chips can wait for each other for ever.
2. **Look at levels, not at edges.** If you start after the other side, you have missed the edge.
3. **A rest at the start of every sender**, one character long. `forget` can cut a character in half, and the receiver needs to find the next beginning.
4. **A short spike is no clock and no start.** Look twice before you believe it. A frame without bits uses up nothing and reports nothing. Also just before a frame: in the trial one spike of 30 ns shifted a whole lamp frame by one bit
5. **A setting that the program cannot do is an error**, not a silent slower speed.

**After every repair the whole test again**, also with the slowest clock. In the trial a repair against spikes was right at 50 MHz and wrong at 12 MHz, and the attack tool did not see it.

Report: a table, language, sender, receiver, size, what is open.
