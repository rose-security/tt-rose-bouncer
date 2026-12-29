# Protocol implementation trial

Five new protocol programs ran on the existing RTL without hardware changes. The trial evaluated whether the specification, programming guide and tools provided enough information to implement a protocol without referring to the RTL or existing examples.

## Method

Each of five separate Claude Opus 5.6 sessions received one protocol assignment, the [programming guide](PROGRAMMING.md), the [specification](SPEC.md), the assembler, the simulator and the test harness. The sessions had no access to the project’s RTL, existing programs, other protocol tests or development notes. They could consult external protocol references and sigrok decoder source.

The selection procedure was fixed before the draw.

1. Identify data-carrying protocols with a sigrok decoder, at most four wires and no existing program. Seven qualified — `dsi`, `em4305`, `maple_bus`, `ook_oregon`, `parallel`, `sda2506` and `t55xx`.
2. Sort by the SHA-256 digest of each name followed by the version 1 commit ID (`9493fb0047a746f4e8214cd3d71d4ec14e05c3fa`).
3. Assign the first five protocols, one per session.

After implementation, [the evaluation script](../test/trial/judge.py) supplied previously unseen random inputs to each test generator. It ran each input across four clock and initialisation settings, both on a shared bus with three simulated chips and on two bus segments with five chips including an inline relay. A pass required matching reports from every chip and the expected sigrok output from the wire trace.

## Results

| Protocol | Interface | Program words | Implementation attempts | Passing runs |
|---|---|---:|---:|---:|
| [Parallel](../programs/parallel.bn) | One clock and three data lines | 18 | 1 | 24/24 |
| [SDA2506](../programs/sda2506.bn) | Three-wire EEPROM | 45 | 1 | 16/16 |
| [T55xx](../programs/t55xx.bn) | RFID programming using gaps in a 125 kHz field | 85–92 | 1 | 16/16 |
| [EM4305](../programs/em4305.bn) | RFID programming with row and column parity | 150 | 1 | 16/16 |
| [DSI](../programs/dsi.bn) | Manchester-encoded lighting control | 31 | 3 | 16/16 |

The five programs and their [test definitions](../test/trial/) are part of the regular [regression suite](../test/run.py).

## Interpretation

- The results measure program portability in simulation. They do not establish hardware interoperability or estimate the effort for a human developer.
- The authors used the assembler and harness source alongside the manual. They also consulted the sigrok decoders when defining expected output, so a match checks consistency with those decoders.
- Only the SDA2506 test verified traffic in both directions. The other decoders cover a single direction.
- The SDA2506 implementation used secondary references because the original datasheet was unavailable.
- The [audit script](../test/trial/audit.py) identifies tool calls and external references in session transcripts. The transcripts and isolated trial environments are not included in the repository.

## Changes to the tools and manual

| Observation | Change |
|---|---|
| The assembler truncated `.pre CLK / 1000000 - 1` at the first space. | The parser now handles spaces in expressions. |
| The description of `get` did not specify what the driving endpoint reads. | The manual explains that the owner reads its own driven value. |
| Pulse-width encoding and parity lacked worked examples. | Added a `sys track` pattern and tested even, odd and mismatched parity. |
| Test fields and timer limits were unclear. | Added a field reference and documented the 16-bit time constants and prescaling options. |
| Variable-length frames, multiple data lines and sub-byte fields needed examples. | Added programming patterns for these cases. |

[The manual tests](../test/t_manual.py) assemble the examples and compare the worked sensor transaction with its published waveform.
