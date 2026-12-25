# Tests

| Command | What it does | Needs |
|---|---|---|
| `cd test && make -B` | the Tiny Tapeout test on the RTL (Icarus, unknown and floating values) | cocotb, Icarus |
| `cd test && make -B GATES=yes` | the same test on the finished netlist (`gate_level_netlist.v`) | + PDK |
| `make -C sim cosim && sim/obj_cosim/cosim 1 800 4000` | random programs: chip against the model, every clock | Verilator |
| `make -C sim board && python3 test/run.py` | all languages, three and five chips on a bus | + sigrok-cli |
| `SEED=7 python3 test/run.py` | the same with other power-up values, clock errors and phases; `MHZ=80` for a faster clock | |
| `python3 test/t_firewall.py` | I2C firewall, judged on the target's wires | |
| `python3 test/t_gate.py` | flash gate with a model of a flash chip | |
| `python3 test/t_host.py` | host port, random bursts | |
| `python3 test/t_basic.py`, `t_middle.py` | UART, SPI, I2C in detail | sigrok-cli |
| `python3 -I tools/cdc.py netlist.nl.v` | every place where two clocks meet, on the netlist after synthesis | a LibreLane run |
| `test/all.sh` | everything that needs no layout, about 4 minutes | |
| `python3 test/mutants.py 90 12 4` | plants 90 bugs, one at a time, and checks that a test fails | |

What was found with them: [docs/VERIFICATION.md](../docs/VERIFICATION.md).
