![GDS](../../workflows/gds/badge.svg) ![Documentation](../../workflows/docs/badge.svg) ![Tests](../../workflows/test/badge.svg)

# Rose Bouncer

**One program. Four roles. A programmable hardware firewall for protocols that don't exist yet.**

**220 tested configurations · 171 programs · 4 programmable cores · 50 MHz SPI Flash Firewall · 100 Mbit/s Ethernet Firewall · [Formally verified flash protection](docs/VERIFICATION.md#4-flash-gate)**

Load the same binary as a controller, target, passive listener or inline filter. Update protocols and filtering rules over SPI.

Designed for the [Jane Street Protocol Emulator ASIC Competition](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/) on Tiny Tapeout · IHP 130 nm SG13CMOS5L · 8 × 4 tiles

[Signal demo](https://rose-security.github.io/tt-rose-bouncer/) · [Design write-up](docs/WRITEUP.md) · [Programming guide](docs/PROGRAMMING.md) · [Verification results](docs/VERIFICATION.md)

![Host and four programmable cores connected to a peripheral bus, an Ethernet interface and an SPI flash gate](docs/bouncer.svg)

## Programming model

Each of the four cores holds up to 256 instructions. An instruction identifies which endpoint drives a signal. For example, `edge A scl 0` tells the controller to pull the clock low. A target or listener waits for that edge. An inline core observes it on the controller side and relays it to the target side.

The [protocol suite](docs/LANGUAGES.md) runs on a shared bus and with an inline relay. All 130 programs added after the first RTL revision also [run on that revision](test/old_chip.sh) in simulation.

## Filtering behaviour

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

These tests check the host interface, [datasheet examples](docs/info.md) and [programming guide](docs/PROGRAMMING.md) waveforms. See the [test guide](test/README.md) for the full suite.

## Verification highlights

Performance figures come from RTL simulation and post-layout analysis.

| Check | Recorded result |
|---|---|
| [C++ model against RTL](docs/results/model.txt) | 150,400 random programs across 763,382,071 clock cycles with no mismatches in the compared state |
| [Flash gate](docs/VERIFICATION.md#4-flash-gate) | All 11 delay assumptions checked at three timing corners. No forbidden command completed in 24,000 adversarial RTL frames or 2,400 post-layout frames. |
| [Ethernet filtering](docs/VERIFICATION.md#7-ethernet-and-program-guard) | All 24,000 test frames matched the expected forwarding decision. |
| [Physical implementation](docs/VERIFICATION.md#9-physical-implementation) | 46,021 standard cells and four SRAMs. The layout met setup and hold constraints at 80 MHz across three corners. All 10 Tiny Tapeout prechecks passed. The timing report flags 28 pins above the transition-time limit. |

![Physical layout of Rose Bouncer](docs/layout.png)

## Documentation

- [Architecture and design decisions](docs/WRITEUP.md)
- [Instruction set and register reference](docs/SPEC.md)
- [Protocol programming guide](docs/PROGRAMMING.md) and [example programs](programs/)
- [Protocol implementation trial](docs/TRIAL.md)
- [Verification methods](docs/VERIFICATION.md) and [tool reports](docs/results/)
- [RTL](src/), [assembler](tools/basm.py), [host library](host/bouncer.py), [reference model](model/), [simulation](sim/) and [formal verification](formal/)

## License and attribution

[Apache License 2.0](LICENSE). The [SRAM simulation models](test/sram_model/README.md) come from the IHP Open PDK. The [SRAM power routing step](odb_stripes.py) and [LibreLane plugin](librelane_plugin_sram_pdn.py) derive from Ken Pettit’s work. The [power grid configuration](src/pdn_cfg.tcl) derives from LibreLane. [Physical design settings](src/config.json) include source credits for SRAM placement, layer parameters and timing repair.
