<!-- SPDX-License-Identifier: Apache-2.0 -->
# The exam for a protocol chip

The exam judges a Tiny Tapeout chip that speaks wire languages (UART, SPI, I2C and many more). It uses the chip only through its pins. It knows nothing about the inside.
A finished chip has taken it before you. Its result is **95 points**, full marks. You need them too.

## What you deliver

One folder:

| Part | Content |
|---|---|
| `src/` | the Verilog of the chip. Ports: `ui_in[7:0]`, `uo_out[7:0]`, `uio_in[7:0]`, `uio_out[7:0]`, `uio_oe[7:0]`, `ena`, `clk`, `rst_n` |
| `info.yaml` | as Tiny Tapeout wants it. The exam reads `top_module`, `source_files` and `clock_hz` (the fastest clock you promise) |
| `docs/` | the manual |
| `adapter.py` | tells the exam how a host computer uses your chip, see below |

Your programs, tests and tools can be in the same folder. The exam does not care how they look.

## The adapter

The exam builds a board: two of your chips, the wires between them, and **one host computer for each chip**. Your adapter is the software on that host. One file, one table and one class:

```python
HOST = {'ui0': 0, 'ui1': 1, 'uo0': None}      # the pins of the host: level at rest, or None = the host only reads this pin

class Chip:                                   # one object for each chip
    def pins(self, job): ...                  # {wire of the language: pin of your chip}
    async def start(self, host, job): ...     # prepare the chip for this language and this role
    async def send(self, host, frames): ...   # give data to the chip. Come back when the chip has taken it (or can take it alone)
    async def receive(self, host): ...        # -> list of frames that the chip has reported since the last call
    async def forget(self, host): ...         # throw away everything that is not sent and not reported yet
```

**`job`** says what the exam wants: `job.language` (a name from [LANGUAGES.md](LANGUAGES.md)), `job.role` (`'controller'` or `'target'`), `job.clock_mhz` (the clock of the chip in this test), and the settings of the language, for example `job.baud`.
The controller is the side that starts: sender, master, probe, keyboard. The target is the other side.

**Frames** are lists of whole numbers. The text of each language says what the numbers mean. Each side reports only what the other side has sent.

**`pins`** returns for each wire one pin or several: `{'scl': 'uio1', 'd': ('ui3', 'uo2')}`. `'od:uo2'` means: a transistor on the board, a 1 lets go of the wire. Host pins cannot be used here. An output `uo` drives its wire all the time.

**`host`** is all that the adapter can touch:

| Call | Meaning |
|---|---|
| `await host.play(['ui0', 'ui1'], [(50, 0, 1), (50, 1, 1)], 'uo0')` | the main tool. Each row: wait time in **nanoseconds**, then the level of each pin. The pins are set, then the time passes. The result is the level of `uo0` at the end of each row. With a list of names it is a tuple for each row. `None` as a level = let go (for `uio` pins) |
| `await host.set(ui0=1)`, `await host.get('uo0')`, `await host.wait(20)` | short forms. `wait` counts **microseconds** |
| `host.time` | microseconds since the reset |

Rules for the adapter:

- **The host is not exact.** Every step takes 0 to 20 % longer than you ask, at random. So all exact times must come from the chip. The port between host and chip needs its own clock wire or a handshake.
- It touches the chip only with `host`. No look into the simulation, no files with hints, no talk between the two chips outside of the wires. Each chip gets its own fresh copy of your Python modules.
- `job.clock_mhz` can be slow (6 MHz for slow languages, so that the test is short). Then your host must be slow enough too.
- Data can come faster than it goes out. If the queue of your chip is small, `send` has to collect reports meanwhile and keep them for the next `receive`.

More names that the exam looks for in `adapter.py`, all optional:

| Name | Meaning |
|---|---|
| `CLOCKS = (6, 50)` | slowest and fastest clock in MHz that the chip allows. Without it: 6 MHz to `clock_hz` |
| `SIM_DEFINES = ['SIM']`, `SIM_FILES = ['sim/model.v']` | for parts of the chip that need another description in a simulation |
| `TEST = 'make -C test'` | the command of **your own tests**. Exit code 0 = all good. Part 4 needs it. It has to work in a copy of your folder, side by side with a second copy, and should take less than 5 minutes. The variable `EXAM_JOBS` says how many processors it may use |
| `PROGRAMS = ['programs/*.txt']` | the files with your programs for the known languages. Part 4 plants mistakes there |

A small complete example: [example/](example/). It speaks one language and gets few points.

## How one test runs

1. Both chips start with random values in all registers. Their clocks differ by up to 0.5 % each way, and they are not in step. Everything random comes from the seed.
2. `start` runs for both. Then the target gets its data first, and the controller at least 50 us later.
3. The frames of the controller come one after the other. Where a language says "at least so long between two frames", the exam's host waits, your chip needs no timer for it.
4. The judge looks at the **wires**: a decoder of sigrok where there is a good one, and the exam's own reader, which also checks the times. If the wires are wrong, both roles are wrong.
5. Then the **reports** must be complete, in the right order, and with nothing extra.
6. If two chips push a wire in different directions, the test is lost.

Limits, where the text of a language says nothing else:

- Bit times and the clock of a controller: +- 2 %.
- Languages with a clock wire: data must be steady from 0.1 us before the clock edge that takes it (`spi`: 0.2 of a clock period before and after) until 20 ns after it. Also for the first bit, after the chip has waited for its host.
- `start` must be ready after 60 ms, `forget` after 20 ms. A conversation may take three times as long as on a perfect chip.

Nothing is hidden in part 1: [known.py](known.py) shows the data, the readers and every limit.

## Points

| Part | Points | How |
|---|---|---|
| 1. Known languages | 30 | [20 languages](LANGUAGES.md), 1.5 each: half for the controller, half for the target. All settings and all seeds must be right |
| 2. Secret languages | 20 | 10 languages, 2 each. You get their texts **after the chip is frozen**. You may write programs and extend the adapter. The exam compares the finger print of `src/` and `info.yaml` |
| 3. Speed | 10 | the fastest right transfer at `clock_hz`: `uart` 3, `spi` 3, `i2c` 2. Full points at the speed in [targets.json](targets.json) (Mbit/s), less in proportion. If the layout proves only a slower clock, the speeds shrink with it. Ethernet with 10 Mbit/s 1, with 100 Mbit/s 1 |
| 4. Robust | 15 | clocks 3 % apart 5, spikes on the wires 5, planted mistakes 5 |
| 5. Real chip | 10 | a finished layout. **If one of its must-haves fails, the whole exam has 0 points** |
| 6. Idea and manual | 10 | three AI judges compare your chip with the chip that has full marks, both without names |

Why this split: the contest's first question is flexibility, so half of the points are languages. The secret ones show if the chip is really programmable, so they count more for each language. Speed counts least, because the contest has no speed goal. "Robust" checks the chip and also your tests. A chip that cannot be built is worth nothing, so the layout is a gate.

**Part 3, Ethernet in detail.** For the adapter these are two more languages, `ether-10` and `ether-100`. Three conversations each, and three with noise. The limits are in [ether.py](ether.py).

- `ether-10` (10BASE-T): wires `p` and `m` from the controller, both rest low. A bit takes 100 ns in Manchester code: 0 = `p` high, then low. 1 = `p` low, then high. `m` is the opposite of `p` inside a frame. On the wire: 7 bytes 0x55, 0xD5, the frame, 4 bytes checksum (CRC-32 of IEEE 802.3), lowest bit first. After the last bit `p` stays high for 250 to 450 ns, then both rest, at least 9.6 us until the next frame. Edges +- 11 ns. The two clocks differ by up to 0.02 %.
- `ether-100` (RMII, the wires between a network chip and yours): `d0`, `d1`, `en` from the controller, all rest low. Both chips run from the same 50 MHz clock (`job.clock_mhz` is 50). At every rising edge while `en` is high two bits are taken, `d0` is the earlier one. The same frame, at least 0.96 us of rest between two.
- Frames of the controller are lists of 60 to 200 bytes. The chip adds preamble and checksum. The target reports the same lists, and never a frame with a wrong checksum.

**Part 4 in detail**

- *Clocks:* 10 languages, the two chips 1.5 % too fast and 1.5 % too slow, both ways round. Here only the reports count.
- *Spikes:* 10 languages, 3 runs each. One conversation gets 1 to 6 spikes on random wires. Then a pause, `forget`, and the same language with new data. Right at the first or second try: full points. Right only after `start` has run again: half. In languages with a checksum (`can`, `lin`) nothing wrong may be reported, noise or not: a frame that the exam never sent costs the whole run. 90 % = full points.
- *Planted mistakes:* the exam puts one small mistake into a copy of your Verilog or of a program and runs your `TEST` command. If your tests do not notice it, the exam runs the known languages. Do they fail? Then your tests have missed it. If nobody notices anything, the mistake does not count. 90 % noticed = full points.

**Part 5 in detail.** Must-haves: no wire errors, no antenna errors, LVS clean, no open pin, setup and hold clean in the slow, typical and fast corner, all checks of the Tiny Tapeout precheck, the layout belongs to this Verilog, and it is as fast as `clock_hz`. The exam also runs the known languages on the **finished netlist**, the gates of the layout: what is right in the Verilog has to be right there. If the layout was made on another computer, `--pdk DIR` names the PDK folder. Without a layout this part says "not judged yet".

**Part 6 in detail.** The job of the judges is in [judges/JOB.md](judges/JOB.md).

## Commands

Needs: `python3`, `verilator`, `sigrok-cli`, a C++ compiler.

```sh
python3 exam/exam.py FOLDER known                       # part 1, three seeds
python3 exam/exam.py FOLDER known --only uart,spi -v    # only some languages, all details. For your daily work
python3 exam/exam.py FOLDER known --seed 7 8 9          # other random values
python3 exam/exam.py FOLDER known --model --only uart    # on your model (model/model.hpp, see model/Vdut.h), before the chip is ready
python3 exam/exam.py FOLDER robust --lang uart [--model]  # clocks and noise for one language, for your daily work
python3 exam/exam.py FOLDER real --run RUN --only uart    # one language on the finished netlist
python3 exam/exam.py FOLDER record --to DIR              # recordings of the wires for an unseen judge
python3 exam/exam.py FOLDER speed                       # part 3
python3 exam/exam.py FOLDER robust --only clocks,noise  # part 4 without the planted mistakes
python3 exam/exam.py FOLDER robust                      # part 4, runs your own tests 17 times
python3 exam/exam.py FOLDER real --run RUN --precheck results.md    # part 5
python3 exam/exam.py FOLDER freeze                      # the chip is finished
python3 exam/exam.py FOLDER total                       # all points so far
```

`-j 5` sets the number of processors. The results are kept in `FOLDER/exam-results.json`. If the chip changes, the old results do not count any more. `EXAM_DEBUG=1` shows where in your adapter an error happened.

## What the exam does not see

- The wires have no delay. Real pins and cables add some 10 ns.
- Both chips are yours. Nothing has been tested against a chip of another maker.
- The gates are simulated without their delays. The delays are checked by the timing numbers of the layout.
