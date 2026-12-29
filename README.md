![GDS](../../workflows/gds/badge.svg) ![Documentation](../../workflows/docs/badge.svg) ![Tests](../../workflows/test/badge.svg)

# Rose Bouncer

Rose Bouncer is a programmable protocol emulator with hardware traffic filtering. A single program describes both ends of a bus transaction. The host selects a role for each core at load time, so the same binary can drive the bus, respond to a request, monitor traffic or filter transfers between two devices.

The design targets the [Jane Street Protocol Emulator ASIC Competition](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/) on Tiny Tapeout, using 8 × 4 tiles on IHP 130 nm SG13CMOS5L.

**Validation status** — Results cover RTL simulation, formal verification and post-layout analysis. FPGA and physical device testing remain open.

[Signal demo](https://rose-security.github.io/tt-rose-bouncer/) · [Design write-up](docs/WRITEUP.md) · [Programming guide](docs/PROGRAMMING.md) · [Verification results](docs/VERIFICATION.md)

![Host and four programmable cores connected to a peripheral bus, an Ethernet interface and an SPI flash gate](docs/bouncer.svg)

## Programming model

Each of the four cores holds up to 256 instructions. An instruction identifies which endpoint drives a signal. For example, `edge A scl 0` tells the controller to pull the clock low. A target or listener waits for that edge. An inline core observes it on the controller side and relays it to the target side.

The [protocol suite](docs/LANGUAGES.md) covers **220 configurations from 171 programs**. Each ran in simulation on a shared bus and with an inline core between two bus segments. Of those programs, 130 were written after the first RTL revision. The [compatibility test](test/old_chip.sh) runs the current suite against that earlier hardware description.

## Filtering behaviour

The point at which a receiver acts determines where the filter must intervene.

| Interface | Decision and effect |
|---|---|
| Programmable cores | Each core has four rules for tagged bytes. The program chooses when to check them. On an I²C write the filter can prevent delivery of the original eighth bit. On ordinary SPI it can only stop the bytes that follow. |
| SPI flash | A dedicated gate checks the command on the controller’s clock and suppresses the eighth pulse for a denied command. Selected commands also support address restrictions. The design reached **50 MHz** in simulation under the [documented timing assumptions](docs/VERIFICATION.md#4-flash-gate). |
| Ethernet | Two RMII ports forward traffic at **100 Mbit/s in each direction** with 100 ns pin-to-pin latency in simulation. Up to 16 rules inspect bytes 0–58. The filter truncates rejected frames before they reach 64 bytes. |

The interfaces share pins. See the [pin map](docs/SPEC.md#1-pins) and [operating limits](docs/VERIFICATION.md#known-limits) before selecting a configuration.

## Try the examples

With Python 3, Verilator, Make and a C++17 compiler installed, run these commands from the repository root.

```sh
make -C sim board
python3 test/t_first.py
python3 test/t_manual.py
```

The first test exercises the host interface and checks the register sequences in the [datasheet](docs/info.md). The second assembles the examples in the programming guide and checks the simulated waveform against the published trace. The [test guide](test/README.md) lists additional dependencies and commands.

## Verification highlights

| Check | Recorded result |
|---|---|
| [C++ model against RTL](docs/results/model.txt) | 150,400 random programs across 763,382,071 clock cycles with no mismatches in the compared state |
| [Flash gate](docs/VERIFICATION.md#4-flash-gate) | All 11 delay assumptions checked at three timing corners. No forbidden command completed in 24,000 adversarial RTL frames or 2,400 post-layout frames. |
| [Ethernet filtering](docs/VERIFICATION.md#7-ethernet-and-program-guard) | All 24,000 test frames matched the expected forwarding decision. |
| [Physical implementation](docs/VERIFICATION.md#9-physical-implementation) | 46,021 standard cells and four SRAMs. The layout met setup and hold constraints at 80 MHz across three corners. All 10 Tiny Tapeout prechecks passed. The timing report flags 28 pins above the transition-time limit. |

![Physical layout of Rose Bouncer](docs/layout.png)

## Documentation

- [Architecture, design decisions and use of AI](docs/WRITEUP.md)
- [Instruction set and register reference](docs/SPEC.md)
- [Protocol programming guide](docs/PROGRAMMING.md) and [example programs](programs/)
- [Protocol implementation trial](docs/TRIAL.md)
- [Verification methods and limitations](docs/VERIFICATION.md) and [tool reports](docs/results/)
- [RTL](src/), [assembler](tools/basm.py), [host library](host/bouncer.py), [reference model](model/), [simulation](sim/) and [formal verification](formal/)

## License and attribution

[Apache License 2.0](LICENSE). The [SRAM simulation models](test/sram_model/README.md) come from the IHP Open PDK. The [SRAM power routing step](odb_stripes.py) and [LibreLane plugin](librelane_plugin_sram_pdn.py) derive from Ken Pettit’s work. The [power grid configuration](src/pdn_cfg.tcl) derives from LibreLane. [Physical design settings](src/config.json) include source credits for SRAM placement, layer parameters and timing repair.
