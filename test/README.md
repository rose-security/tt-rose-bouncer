# Tests

| Command | What it does | Needs |
|---|---|---|
| `cd test && make -B` | the Tiny Tapeout test on the RTL (Icarus, unknown and floating values) | cocotb, Icarus |
| `cd test && make -B GATES=yes` | the same test on the finished netlist (`gate_level_netlist.v`) | + PDK |
| `make -C sim cosim && sim/obj_cosim/cosim 1 800 4000` | random programs: chip against the model, every clock | Verilator |
| `make -C sim board && python3 test/run.py` | all languages, three and five chips on a bus | + sigrok-cli |
| `test/old_chip.sh` | puts the chip of version 1 (from the git history) under all languages of today: do the languages that came later run on it? | git history |
| `SEED=7 python3 test/run.py` | the same with other power-up values, clock errors and phases; `MHZ=80` for a faster clock | |
| `python3 test/progmut.py 2 7 5` | puts mistakes into the programs (2 per setup, seed 7, 5 jobs), the same for all chips, and checks that somebody notices | |
| `python3 test/t_firewall.py` | I2C firewall, judged on the target's wires | |
| `python3 test/t_gate.py` | flash gate with a model of a flash chip | |
| `python3 test/t_host.py` | host port, random bursts | |
| `make -C sim eth && sim/obj_eth/eth firewall 1` | Ethernet. Other tests: `rmii_tx rmii_rx rmii_rx_neg duplex tricks latency man_tx man_rx man_sweep guard race regs`; the number is the seed | Verilator |
| `python3 test/t_late.py` | steps marked `!` never start late | |
| `python3 test/t_break.py 400 1` | a hostile controller breaks frames on languages with a select wire (400 frames per setup, seed 1); nothing forbidden may reach the target | |
| `test/t_gate_time.sh` | flash gate with real delays against a hostile controller. `NL=netlist SDF=delays PDK_ROOT=...`: the same on the finished layout with the delay of every wire (`tools/plainnames.py` makes both files readable for Icarus) | Icarus |
| `python3 test/t_xcvr.py 70` | CAN, CAN FD, LIN, K-line and J1708 behind transceivers that answer 70 ns late in each direction | |
| `python3 test/t_chain.py`, `t_first.py`, `t_manual.py` | cores that feed each other, four languages at once, the first steps from `docs/info.md`, the examples from the manual | |
| `python3 test/noise.py 3 1` | spikes on the wires, then a clean transfer: which languages are right again, and when (3 runs per setup, from seed 1) | |
| `python3 test/block.py 2` | the middle forbids one byte: what comes through, and does the bus work afterwards (2 bytes per setup) | |
| `python3 tools/page.py --check` | the [web page](../docs/demo/index.html) shows what the Verilog does: the signals of eight languages, the pulse that is held back, and 1,500 hostile messages to a memory, without the chip and with it | Verilator, Icarus, sigrok-cli |
| `formal/run.sh 14400` | proofs about the flash gate, at most 14400 seconds each. `python3 formal/broken.py`: the proofs have to notice planted bugs | yosys, sby, yices |
| `python3 tools/gate_sta.py run-folder` | the timing promises that the proofs need, measured on the layout | a LibreLane run |
| `python3 tools/overlaps.py run-folder` | are all overlaps that Magic counts inside the SRAMs, where the power stripes cross them? | a LibreLane run, PDK |
| `python3 tools/power_check.py run-folder` | does power reach every cell and every SRAM in the finished layout? | a LibreLane run |
| `python3 tools/try_repair.py run-folder [KEY=json ...]` | repeats only the last timing repair with other settings, then measures the slow and the fast corner | a LibreLane run |
| `python3 test/t_basic.py`, `t_middle.py` | UART, SPI, I2C in detail | sigrok-cli |
| `python3 -I tools/cdc.py netlist.nl.v` | every place where two clocks meet, on the netlist after synthesis | a LibreLane run |
| `python3 test/t_links.py` | do all links in the documents lead somewhere? | |
| `test/all.sh` | everything that needs no layout, all parts side by side; the Tiny Tapeout test only if cocotb is there. `PART=2/3 test/all.sh`: the second third, GitHub runs three parts at once | |
| `PDK_ROOT=... test/layout.sh run-folder` | everything that needs the finished layout, in one go: violations, the two clocks, the delays that the proof needs, the power connections, the Tiny Tapeout test on the netlist, the hostile controller in three corners | a LibreLane run, cocotb, Icarus |
| `python3 test/mutants.py 90 12 4` | plants 90 bugs, one at a time (seed 12, 4 jobs), and checks that a test fails. A fourth word picks the part: `core`, `edge` or `eth` | |

More languages: put a file `lang_<group>.py` next to `languages.py`. It is loaded by itself. `lang_readers.py` holds the independent readers for languages that sigrok does not know.

What was found with them: [docs/VERIFICATION.md](../docs/VERIFICATION.md).
