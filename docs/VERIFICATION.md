# Verification report

The results below cover simulation, formal verification and post-layout analysis. Interoperability with physical devices remains untested. The [test guide](../test/README.md) lists the commands and dependencies.

| Check | Recorded result |
|---|---|
| [Reference model](#1-reference-model) | No mismatches in the compared state over 763,382,071 cycles |
| [Protocol simulation](#2-protocol-simulation) | All 220 configurations from 171 programs passed on a shared bus and with an inline relay |
| [Wire decoding](#3-wire-decoding) | sigrok decoded 109 configurations. Project decoders covered the remainder and cross-checked some sigrok results. |
| [Flash gate](#4-flash-gate) | The formal properties hold under the model assumptions. All 11 delay checks passed at three timing corners. |
| [Inline filtering](#5-inline-filtering) | 434 cases measured which bytes reached the receiver. The result depends on protocol and direction. |
| [Mutation testing](#6-mutation-testing) | Initial tests detected 530 of 595 RTL mutations. Review of the remaining 65 led to additional tests. |
| [Ethernet and program guard](#7-ethernet-and-program-guard) | All 24,000 test frames matched the expected forwarding decision. The guard also passed concurrent write and start tests. |
| [Clock domain crossings](#8-clock-domain-crossings) | 37 crossings reviewed in the synthesised netlist |
| [Physical implementation](#9-physical-implementation) | Setup and hold constraints met at 80 MHz. All 10 prechecks passed. The timing report flags 28 slow transitions. |

## 1. Reference model

[The C++ model](../model/model.hpp) implements the cores from the [specification](SPEC.md). A separate Claude session developed the initial model under instructions to work from the specification alone. Later revisions updated both the model and RTL together, limiting their independence. These revisions cover the settle rule, register 13, the SYS CRC step, sampled output pins, relayed STOP handling, strict timing, chained cores and guarded pins.

[The comparison harness](../sim/cosim.cpp) generates random programs, pin inputs and host accesses. After each cycle it compares all pins, 51 registers per core and every entry in both queues. Instruction prefetch registers are excluded. The [recorded run](results/model.txt) covered 150,400 programs across 188 seeds. [Section 10 of the specification](SPEC.md#10-settled-questions) documents decisions prompted by discrepancies.

## 2. Protocol simulation

`test/run.py` connects simulated chips through their pins. The shared bus connects two endpoints and a listener. In the inline configuration, a relay connects two bus segments, each with its own listener. The test checks each chip’s reports against the expected sequence for its role. The same 220 configurations pass on the first RTL revision, which predates 130 of the programs.

- Clock phases vary independently. Frequencies can differ by up to 1% between chips (±0.5% each). Twelve configurations use clocks within 50 ppm of nominal, including three pulse-width applications and nine protocols with tighter timing requirements.
- Each seed changes initial register and memory contents, clock offsets and phases. Five complete runs passed with the final programs. Twelve earlier runs exposed two program defects.
- The board models open-drain rise times up to 10 µs for DALI and reports conflicting output drivers.

**Recovery after noise.** `test/noise.py` injects one to eight random spikes into a transfer and repeats the transfer without noise. In 130 configurations the first or second retry succeeded in every run. Another 59 required a host restart in at least one run and recovered afterwards. The remaining 31 lack a repeatable baseline transfer, so this test gives no recovery result for them. See the [per-configuration results](LANGUAGES.md).

## 3. Wire decoding

Endpoints running the same program can agree on an incorrect waveform. The tests therefore decode captured wire transitions separately. The [protocol table](LANGUAGES.md) identifies each decoder.

| sigrok coverage | Configurations | Scope |
|---|---:|---|
| Protocol decoder | 77 | Includes native UART, SPI and I²C |
| Underlying UART stream | 22 | Byte values for protocols including MIDI, NMEA, smart cards and UPDI |
| Underlying SPI stream | 10 | Byte values for devices including LED chains and game controllers |

The 32 byte-stream checks leave higher-level framing and timing unverified by sigrok. Additional readers check framing in 16 of those configurations. Decoder counts overlap.

**Project decoders.** `test/lang_readers.py` derives bit timing and checksums from published formats and reads only signal transitions. These readers identified errors shared by the sender and receiver in Sony infrared and DCC.

**Program mutations.** `test/progmut.py` changes an edge, bit order, delay or checksum in the program used by all endpoints. Wire decoding detected 382 of 444 changes. Of the remaining 62, 23 extended permitted delays or timeouts and four were detected by another configuration. The other 35 affected levels outside the transfer, unused data, frame alignment within tolerance or unreachable instructions in the selected configuration.

**Separately developed decoders.** Four AI sessions implemented the final 44 programs (64 configurations). Four other sessions received only protocol names and wire captures. They located format references and wrote `test/readers_*.py` without access to the programs. They were instructed to report discrepancies against the references. These readers cover 60 configurations. Dedicated sigrok decoders cover the other four.

Of the first 58 configurations reviewed, 48 matched the reference format on the first pass. The other ten showed the following discrepancies.

| Protocol | Observed discrepancy |
|---|---|
| EPC Gen2 RFID (2 configurations) | The extended tag preamble contained eight zeros and four ones instead of twelve zeros. |
| ISO 14443 | Subcarrier pulses were uneven across bit boundaries. |
| HCS08 debug port | The target acknowledged three commands that require no acknowledgement. |
| UPDI and TPI (2 configurations) | Responses followed the wrong number of idle bits. |
| SLE4442 | The card released the data line one clock early. |
| UNI/O | Consecutive device selections lacked the required 600 µs interval. Line handover produced short pulses. |
| DisplayPort AUX | A rejected write omitted the number of bytes written. |
| SMPTE time code | A direction change corrupted a word. |

All ten configurations passed after correction. Changes to decoder rules followed the reference documents, with one simulation-specific tolerance of 60 ppm for Z-Wave because the board represents clock periods in whole picoseconds. Decoding the output of the inline relay also revealed that a ZX Spectrum block ended 0.2 ms early.

## 4. Flash gate

The SPI flash gate uses the controller’s clock. The model checks that the flash never receives a complete denied command or an address outside the regions enabled for an address-checked operation.

**Randomised simulation.** `test/t_gate.py` checks the behaviour of a flash model over 14,000 frames with random rules and clock rates up to 50 MHz. The first revision passed these tests but failed on some out-of-specification waveforms.

**Formal model.** In `formal/gate.v` each time step represents one delay cell. The solver can choose the rules and vary `cs_n`, `sck` and `mosi` at each step, including short pulses. The flash model samples every output clock pulse. If the data has been stable for fewer than six steps, either sampled value is possible.

| Task | Property in the model | Result |
|---|---|---|
| `command` | the flash never holds a forbidden command | proven |
| `flash` | the flash holds exactly the bits of the pulses that came out of the gate | proven |
| `count` | the gate has counted the same pulses and bits | proven |
| `match`, `hit`, `address` | a command with a forbidden address never gets its 16th pulse | proven |
| `join` | `flash` and `address` together: the flash never holds an erase or write at a forbidden address | proven |
| `same` | the decision logic as it is built equals the one in the proofs | proven |
| `cover` | an allowed command and an allowed erase do get through | shown |

[The formal suite](../formal/run.sh) checks `command`, `flash`, `count`, `match`, `hit` and `address` at counter delays of two, three and four cells. Together with `join`, `same` and `cover` this gives [21 passing tasks](results/proofs.txt). The [CI workflow](../.github/workflows/formal.yaml) runs the suite.

**Timing assumptions.** The model assumes bounds on 11 internal delays, including closure of the data latch within two cells of the clock edge. `tools/gate_sta.py` checks those bounds against the routed layout. All passed at all three corners with a minimum margin of approximately 13% ([delay report](results/gate_delays.txt)).

**Fault injection.** `formal/broken.py` removes one protection at a time. The proofs detected 17 of 17 injected faults. They still pass without two additional safeguards for effects outside the model, including slow latch resolution.

**Adversarial simulation.** `sim/tb_gate.v` applies spikes, late data, short pauses and clock edges immediately after selection. RTL simulation uses a fixed delay per cell. Post-layout simulation uses extracted delays at three corners.

| Implementation | Frames | Denied commands received by flash model |
|---|---:|---:|
| First revision, RTL | 6,000 | 100 |
| Current RTL | 24,000 | 0 |
| Routed design, slow, typical and fast corners | 2,400 | 0 |

The post-layout set included 273 valid frames, all received unchanged. See the [simulation log](results/layout_check.txt) and [design changes](WRITEUP.md#flash-gate-verification).

**Scope.** The proof excludes device behaviour outside the pulse and data setup assumptions. In simulation, a 2 ns flash setup requirement was supported and 2.5 ns was not. The gate enforces the configured allowlist. The [configuration guide](SPEC.md#9-the-gate) identifies commands that would invalidate the assumed flash mode.

## 5. Inline filtering

**I²C.** `test/t_firewall.py` uses a separate decoder on the target side. In 360 random writes, the relay inverted the last bit of each denied byte and issued STOP. If the byte ended in zero, START preceded STOP. In 360 random reads the controller received the denied byte before the decision. The relay then sent NACK and STOP to the target and prevented further data. Timing met the requirements of 400 kHz devices.

**Select-based protocols.** `test/t_break.py` covers all four SPI modes, three-wire and dual SPI, DS1302, Microwire and nine-bit displays. It varies selection, clock and data timing, interrupts frames and inserts extra bits. A target model evaluates the resulting waveform under both early and late sampling.

The test counts a failure when a denied command reaches the target **followed by more than one additional bit**. The command itself can arrive. Before the fix, 152 of 202 SPI mode 0 cases failed. The revised implementation passed 16,796 cases across nine configurations and four seeds, with all interleaved allowed frames intact. For single-byte flash commands, use the [dedicated gate](#4-flash-gate).

**Protocol-wide coverage.** `test/block.py` applies a rule to one byte in an otherwise valid transfer. The following results cover 434 cases across all 220 configurations.

| Receiver observation | Cases |
|---|---:|
| The original byte did not arrive. | 44 |
| The byte arrived and the remainder of the frame was suppressed. | 245 |
| The byte ended the frame or formed a complete frame by itself. Later transfers could proceed. | 145 |

After removing the rule, 277 transfers succeeded immediately and 29 on the second attempt. Another 128 cases across 73 configurations required a host restart.

**Electrical constraint.** In at least eight cases, two push-pull drivers briefly drove the same wire after blocking. Use series resistors on shared push-pull data lines such as SWD, C2, EnDat, SD card and TPI when enabling inline filtering.

## 6. Mutation testing

`test/mutants.py` changes a single operator or constant in a copy of the RTL and runs the regression tests. The initial runs detected 530 of 595 mutations. The table accounts for all 65 remaining cases.

| Run | Initially detected | Review and follow-up |
|---|---:|---|
| First two runs | 181/210 | Two failed to compile. Twenty-three had no observable effect. Host burst tests now detect three more. Modelling an explicit reset edge with random initial values exposed the fourth, a gate log error at startup. |
| Ethernet and program guard | 173/192 | Seven changed unobservable initial values. Six had limited effects, including reduced noise tolerance in the 10 Mbit/s receiver. Expanded tests and Ethernet coverage of shared memory now detect the remaining six. |
| Select and clock monitoring | 113/115 | One changed an overwritten initial value. Increasing the model comparison from 400 to 4,000 programs detected the other. |
| Final RTL | 63/78 | Two failed to compile, four changed overwritten initial values and two had no relevant observed effect. Three weakened safeguards outside the formal model. The proof detected one removed check. New tests detect the remaining three. |

The new tests compare flash log entries with commands received by the flash model during malformed transfers. They also vary the arrival of an Ethernet frame one clock at a time around a guarded program start.

## 7. Ethernet and program guard

`sim/eth.cpp` drives the complete design through its pins. It models the PHYs, cable, checksums and forwarding rules separately and compares the resulting wire traffic with the expected frames.

| Test | Coverage |
|---|---|
| `rmii_tx`, `rmii_rx`, `duplex` | 100 Mbit/s PHY model with variable carrier timing, short preambles, invalid checksums and full receive buffers |
| `man_tx`, `man_rx` | 10 Mbit/s transmit edge timing and reception with ±100 ppm clock offsets, crossed wires and up to 13.5 ns edge displacement |
| `firewall` | Random rules and simultaneous bidirectional traffic with independently computed forwarding decisions |
| `tricks` | Malformed preambles, shifted frame starts and embedded frames |
| `race` | A receive operation writes to program memory at 140 one-cycle offsets around a start request. The original program must run unchanged or the guard must reject the start. |
| `guard` | Random programs, incorrect checksums and writes during or after validation, checked against a separate implementation of the guard rules |
| `regs` | Register access, interrupt handling, counter limits, loss of transmit memory and reset |

The 10 Mbit/s receiver lost 0, 1, 10, 53 and 240 frames in batches of 900 at edge displacements of 13.5, 15, 16, 17 and 18 ns respectively. It accepted no corrupted frame as valid in those runs.

`test/t_late.py` exercises instructions marked `!` before, at and one clock after the deadline. With strict timing enabled for all timed instructions, 47 of the 53 original configurations passed in all roles. The other six wait for host input or a slow device during a frame.

## 8. Clock domain crossings

The flash gate uses the SPI controller’s clock. The rest of the design uses the system clock. `tools/cdc.py` inspects the synthesised netlist for flip-flops receiving signals from another clock domain or directly from pins. The [report](results/layout_check.txt) records 37 crossings and no flagged paths.

Inputs to the system clock domain pass through synchronisers, except for gate log data held stable until the handshake completes. The gate receives its own input pins and configuration settings. The host must hold those settings constant during operation.

## Verification findings and design changes

| Detected by | Observation | Resolution |
|---|---|---|
| Inline tests | Slow open-drain signals on DALI, DHT22 and 1-Wire caused the relay to interpret its previous low level as a new edge. | Wait for the previous transition to settle. |
| Host tests | A report arriving during a read could be discarded. | Remove a record only when the host reads a valid entry. |
| Model comparison | Two instructions accessing the same pin in one step had ambiguous behaviour. | Specify the ordering. |
| High-speed bus tests | Host throughput limited the bus rate. | Pack two reports per word. |
| I²C review | For a denied byte ending in zero, the relay suppressed only the acknowledgement clock. | Always invert the last bit. |
| Flash gate review | A full log dropped entries without reporting the loss. | Add an overflow indicator. |
| Layout timing | A host register read output pins carrying the flash clock without synchronisation. The model comparison omitted that register. | Add two sampling stages and compare the register. |
| Model comparison, once in 40 million cycles | The end of a relayed STOP left the behaviour of a driven pin ambiguous. | Document the RTL behaviour and update the model. |
| Random initialisation | The MIL-STD-1553 program ran past its last instruction. | Add a jump and reject fall-through in the assembler. |
| Random clocks | A slow Wiegand receiver accumulated a timing offset with each bit. | Move the receive window earlier. |
| Random clocks and sigrok | At the fast clock limit, the 1-Wire reset pulse fell to 479 µs, below the required 480 µs. | Set the nominal pulse to 500 µs. |
| Back-to-back I²C transfers | Relay latency of about 2 µs could hide a START after STOP. The target then interpreted the address as data. | Generate a local pause. The minimum passing bus interval was 1.27 µs, within the 1.3 µs budget at 400 kHz. |
| Formal and layout checks | Seven flash gate timing cases could invalidate filtering. | See the [failure modes and fixes](WRITEUP.md#flash-gate-verification). |
| Clock tree synthesis | Automatic clock balancing added 250 delay buffers to the gate. | Exclude the manually constructed gate clock tree from balancing. |
| Manual tests | A fast receiver treated the end of a byte as another start bit. | Replace `drv` with `edge` in the example. |
| Ethernet mutation tests | Coverage gaps included interframe gaps, reserved loop value 3, concurrent guard writes in long programs, waits before strict edges, corrupted initial 10 Mbit/s bits and frames over 2,047 bytes. | Extend the tests for these cases. |
| Layout timing | Falling-edge Ethernet sampling registers had half a clock to leave reset. | Remove the unnecessary reset from these registers. |
| Final timing analysis | A shared Ethernet delay made flash data arrive 0.23 ns late. A constraint masked the path in earlier runs. | Split the input buffers at the pin and constrain the flash path explicitly. |
| Wire decoding | A Sony infrared zero lasted 1.8 ms instead of 1.2 ms. Both endpoints accepted it. | Start the next burst 0.6 ms after the previous one ends. |
| Wire decoding | The DCC end bit lasted 116 µs high instead of 58 µs, followed by silence between packets. | Send ones while awaiting the next packet. |
| Program mutations | Symmetric bytes masked reversed bit order in HDQ, ADB, SWIM, C2 and Game Boy. Tests omitted PS/2 host commands, USB packets ending with a stuff bit and smart card guard time. | Use asymmetric data and add two configurations and one decoder. |
| Malformed SPI frames | Mid-byte deselection desynchronised the relay and target in 152 of 202 mode 0 cases. | Guard select and clock pins. Unexpected edges isolate the bus segments and restart the program. |
| SPI sampling | The relay and target sampled different data when it changed one clock after the edge. | Reject changes between the edge and the read. |
| Malformed frames | Microwire counted leading zeros. An invalid mode or unknown dual SPI command could leave the relay in commandless mode. | Correct the start-bit and mode handling in the programs. |
| Noise recovery | LIN continued waiting for an earlier frame after a missing response or an intervening break. | Add a timeout and handle missing stop bits as breaks. |
| Clock domain analysis | Two simultaneous signal changes could produce a 0.1 ns glitch and a false timing error in the gate log. | Require two matching samples. |
| Post-layout timing | Two gate delays exceeded the typical-corner proof bounds, 1.65 vs 1.08 ns for a bit decision and 4.53 vs 2.88 ns for updated counters. | Precompute both bit decisions and select the result with a manually placed switch. |
| Linux CI | The board simulator accessed released memory during shutdown and could hang after the test. | Correct the lifetime in `sim/bsim.cpp`. Nine tests then passed the memory checker. |
| I²C blocking | A target held the data line low after a denied read. | Terminate with NACK and STOP. |
| Netlist simulation | Zero-delay simulation collapsed clock pulses in the gate delay chain. | Model each delay cell at 0.35 ns with `tools/slowcells.py`. |
| 80 MHz tests | The assembler truncated an HDMI CEC timer divider. | Reject out-of-range values. |

## Known limits

- **Inline SPI** can forward a complete denied command before blocking later data. A one-byte command such as `0x06` (write enable) can take effect. Use the dedicated gate for SPI flash.
- **Shift registers** such as 74HC595, MAX7219 and TLC5620 retain the final bits before the latch pulse regardless of the total count. Rules can catch accidental misuse but cannot enforce a security boundary here.
- **Noise recovery** depends on the program. Some configurations require a host restart. See the [protocol table](LANGUAGES.md).
- **Flash gate** filtering assumes one data line. Exclude commands that switch to dual or quad operation or four-byte addresses.
- **CAN** omits active error frames and treats length codes above eight as eight bytes.
- **USB and HDLC** rely on the host to verify packet CRCs. USB full speed requires a 60 MHz system clock. One bit per packet can be one clock (17 ns) too long. The relay can add a second clock, exceeding the 18.5 ns receiver tolerance. Simulated endpoints still communicate, but sigrok misdecodes some of these packets.
- **CAN FD** supports 11-bit identifiers and up to 16 data bytes.
- **FlexRay** at 10 Mbit/s has sufficient host bandwidth for back-to-back frames with two data bytes each.
- **SpaceWire** uses one core per direction, two per link.
- **AES3 and S/PDIF** require an audio clock such as 61.44 MHz.
- **Profibus** delegates frame checksum generation and checking to the host at 1.5 Mbit/s.
- **J1708 and J1850 PWM** implement arbitration but lack simultaneous-transmitter tests.
- **Low-rate protocols** use accelerated simulation where indicated. Pager, magnetic stripe, animal tag, EM4100, IRIG-B, Baudot, SDI-12, OpenTherm and ISO 9141 also passed one shared-bus run at nominal speed. DCF77 and Morse have no nominal-speed run.
- **SD card** covers the command line only and excludes 136-bit responses.
- **I²C** uses seven-bit addresses. The project decoder evaluates blocked transfers because sigrok omits mid-byte STOP conditions.
- **Ethernet** requires full duplex. The host pads frames to 60 bytes. Rules inspect only the first 59 bytes. A blocked frame can reach the receiver as a truncated frame and increment its error counter.
- **Ethernet initialisation** requires the PHY to remain in reset until Ethernet mode is selected. Otherwise `tx_en` is high because it shares the flash `cs_n` pin.
- **Program guard** checks integrity and structure. It provides no authentication.
- **The latest 44 programs** document host responsibilities and unsupported features in their source headers. Six configurations require 60 MHz.
- **Report queues** hold 16 entries per core. A flag indicates lost entries when the host cannot keep up.

### Throughput at a 60 MHz system clock

The following rates were measured in simulation between complete designs with independent clocks.

| Interface | Shared bus | Inline relay or gate |
|---|---|---|
| UART | 12 Mbit/s | 12 Mbit/s |
| I2C | 3.75 MHz (fastest tried) | 2.5 MHz |
| SPI mode 0, chip as target | 4.3 MHz | 2.5 MHz |
| SWD, chip as target | 7.5 MHz | 3.75 MHz |
| Flash gate | — | 50 MHz in simulation and layout timing analysis, with 0.6 ns slow-corner margin for `mosi` stable 2 ns before the rising edge |

The layout targets 80 MHz. With `MHZ=80 python3 test/run.py`, 152 of the first 156 configurations passed. Four configurations covering AES3, MIL-STD-1553 and full-speed USB require a clock suited to their bit periods.

The gate adds 3.4 ns on the flash clock path and 1.5 ns on the return data path at the typical corner (5.3 ns and 2.4 ns at the slow corner). These figures exclude the Tiny Tapeout pads and multiplexer. The controller must account for the round-trip delay when sampling. The six clock delay cells required by the proof roughly doubled the first revision’s delay.

## 9. Physical implementation

The [layout reports](results/README.md) cover LibreLane 3.1.0 on IHP SG13CMOS5L, 8 × 4 tiles, targeting 80 MHz. The [timing report](results/layout_timing.txt) covers slow (1.08 V, 125 °C), typical (1.20 V, 25 °C) and fast (1.32 V, −40 °C) corners.

The local Tiny Tapeout flow and the [GDS workflow](https://github.com/rose-security/tt-rose-bouncer/actions/runs/52084445900) produced matching cell counts and clock limits, including 81.86 MHz at the slow corner. The project records seven passing netlist tests in CI. The [local layout run](results/layout_check.txt) skipped the cocotb netlist test and ran the flash gate simulations with extracted delays.

| Metric | Result |
|---|---|
| Standard cells | 46,021 plus four 256 × 32-bit SRAMs |
| Core utilisation | 75%, including SRAMs |
| Worst setup slack | 0.28 ns between registers, 0.00 ns overall |
| Worst hold slack | 0.085 ns with 0.25 ns clock uncertainty |
| Routing, LVS and antenna violations | 0 in each category |
| Tiny Tapeout precheck | All 10 checks passed, including KLayout DRC |
| Transition times | 28 pins exceed the 0.75 ns limit. The worst transition is 1.4 ns at the flash clock output. The timing analysis includes these transitions. |
| Estimated power | 33 mW at 80 MHz with default switching activity |

**Power connectivity.** The tool reports 424 power grid violations before the SRAM stripes are added. `tools/power_check.py` confirms that the earlier layout lacks SRAM power and that the final grid connects all 174,814 cell supply pins and four SRAMs without shorting the supplies.

**Overlaps and disabled checks.** Magic reports [190 overlaps](results/overlaps.txt), all inside the four SRAMs where the added power stripes cross them. [The flow configuration](../src/config.json) disables `ERROR_ON_PDN_VIOLATIONS`, `ERROR_ON_ILLEGAL_OVERLAPS` and Magic DRC. The precheck uses KLayout DRC.
