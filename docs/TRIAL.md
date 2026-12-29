# Protocol implementation trial

Five new protocol programs passed all 88 simulation runs on the existing RTL.

## Method

Five Claude Opus 5.6 sessions each implemented one protocol using the [programming guide](PROGRAMMING.md), [specification](SPEC.md), assembler, simulator and test harness. Each had access to protocol references and sigrok decoder source. The trial excluded the project RTL, existing programs, other protocol tests and development notes.

The trial used a predetermined selection rule.

1. Identify data-carrying protocols with a sigrok decoder, at most four wires and no existing program. Seven qualified — `dsi`, `em4305`, `maple_bus`, `ook_oregon`, `parallel`, `sda2506` and `t55xx`.
2. Sort by the SHA-256 digest of each name followed by the version 1 commit ID (`9493fb0047a746f4e8214cd3d71d4ec14e05c3fa`).
3. Assign the first five protocols, one per session.

[The evaluation script](../test/trial/judge.py) tested new random inputs under four clock and initialisation settings. Each input ran on a shared bus with three chips and on two segments with five chips, including an inline relay. A pass required matching chip reports and the expected sigrok output.

## Results

| Protocol | Interface | Program words | Implementation attempts | Passing runs |
|---|---|---:|---:|---:|
| [Parallel](../programs/parallel.bn) | One clock and three data lines | 18 | 1 | 24/24 |
| [SDA2506](../programs/sda2506.bn) | Three-wire EEPROM | 45 | 1 | 16/16 |
| [T55xx](../programs/t55xx.bn) | RFID programming using gaps in a 125 kHz field | 85–92 | 1 | 16/16 |
| [EM4305](../programs/em4305.bn) | RFID programming with row and column parity | 150 | 1 | 16/16 |
| [DSI](../programs/dsi.bn) | Manchester-encoded lighting control | 31 | 3 | 16/16 |

The five programs and their [test definitions](../test/trial/) are part of the regular [regression suite](../test/run.py).

## Coverage

- The trial measured simulated behaviour. It did not measure hardware interoperability or human development time.
- Expected output came from the same sigrok decoders used for validation. SDA2506 covered both directions and used secondary references. The other four tests covered one direction each.
- The [audit script](../test/trial/audit.py) lists tool calls and external references. Session transcripts and isolated environments are outside the repository.

## Changes to the tools and manual

| Observation | Change |
|---|---|
| The assembler truncated `.pre CLK / 1000000 - 1` at the first space. | The parser now handles spaces in expressions. |
| The description of `get` did not specify what the driving endpoint reads. | The manual explains that the owner reads its own driven value. |
| Pulse-width encoding and parity lacked worked examples. | Added a `sys track` pattern and tested even, odd and mismatched parity. |
| Test fields and timer limits were unclear. | Added a field reference and documented the 16-bit time constants and prescaling options. |
| Variable-length frames, multiple data lines and sub-byte fields needed examples. | Added programming patterns for these cases. |

[The manual tests](../test/t_manual.py) assemble the examples and compare the worked sensor transaction with its published waveform.
