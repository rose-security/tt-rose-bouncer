# Running the tests

Run commands from the repository root. The [verification report](../docs/VERIFICATION.md) explains the scope and results of each check. The [report index](../docs/results/README.md) links to the recorded tool output.

## Documentation and examples

The board simulator requires Python 3, Make, Verilator and a C++17 compiler. Build it once before running the simulation examples.

```sh
make -C sim board
python3 test/t_first.py
python3 test/t_manual.py
python3 test/t_links.py
```

- `t_first.py` exercises the host library and the UART and flash gate register sequences in the [datasheet](../docs/info.md).
- `t_manual.py` assembles the [programming guide](../docs/PROGRAMMING.md) examples and compares the sensor transaction against its published waveform.
- `t_links.py` checks local Markdown links and heading references. It needs only Python.
- `python3 tools/page.py --check` compares the [demo](../docs/demo/index.html) with fresh simulation output for eight protocol waveforms, the suppressed clock pulse and 1,500 flash transfers with and without the gate. It also requires Icarus Verilog and sigrok-cli.

## Protocol and interface tests

These commands use the board simulator. Install sigrok-cli for tests that decode protocol traces.

| Command | Coverage |
|---|---|
| `python3 test/run.py` | All configurations on a shared bus and with an inline relay |
| `test/old_chip.sh` | Current suite against the first RTL revision. Requires Git history. |
| `SEED=7 python3 test/run.py` | Alternate initial state, clock offsets and phases. Use `MHZ=80` for an 80 MHz clock. |
| `python3 test/t_basic.py` and `python3 test/t_middle.py` | Detailed UART, SPI and I²C checks |
| `python3 test/t_firewall.py` | I²C filtering measured at the target pins |
| `python3 test/t_gate.py` | SPI flash gate with a flash device model |
| `python3 test/t_host.py` | Random host port bursts |
| `python3 test/t_late.py` | Deadline enforcement on instructions marked `!` |
| `python3 test/t_break.py 400 1` | Malformed frames on select-based protocols (400 frames per configuration, seed 1). See the [target-side failure criterion](../docs/VERIFICATION.md#5-inline-filtering). |
| `python3 test/t_xcvr.py 70` | CAN, CAN FD, LIN, K-line and J1708 with 70 ns of transceiver delay per direction |
| `python3 test/t_chain.py` | Chained cores and four concurrent protocols |
| `python3 test/noise.py 3 1` | Recovery after signal spikes, three runs per configuration starting at seed 1 |
| `python3 test/block.py 2` | Delivery and recovery after blocking one byte at a time, two byte selections per configuration |
| `python3 test/progmut.py 2 7 5` | Detect shared program errors by injecting two changes per configuration, seed 7, five workers |

To add configurations, place `lang_<group>.py` next to `languages.py`. The runner discovers these files automatically. See `lang_readers.py` for waveform decoders and the [programming guide](../docs/PROGRAMMING.md#testing-a-new-language) for a worked example.

## RTL and formal verification

| Command | Coverage | Requirements |
|---|---|---|
| `cd test && make -B` | Tiny Tapeout RTL tests, including unknown and floating values | cocotb, Icarus |
| `make -C sim cosim && sim/obj_cosim/cosim 1 800 4000` | Cycle-by-cycle RTL comparison with the reference model | Verilator |
| `make -C sim eth && sim/obj_eth/eth firewall 1` | Ethernet forwarding and filtering with seed 1 | Verilator |
| `test/t_gate_time.sh` | Malformed flash transfers with simulated cell delays | Icarus |
| `formal/run.sh 14400` | Flash gate formal tasks with a 14,400-second timeout per task | Yosys, sby, Yices |
| `python3 formal/broken.py` | Check that the proofs detect injected gate faults | Yosys, sby, Yices |
| `python3 test/mutants.py 90 12 4` | Apply 90 individual RTL mutations, seed 12, four workers. Optionally select `core`, `edge` or `eth` as the fourth argument. | Simulation tools |

For the Ethernet binary, replace `firewall` with `rmii_tx`, `rmii_rx`, `rmii_rx_neg`, `duplex`, `tricks`, `latency`, `man_tx`, `man_rx`, `man_sweep`, `guard`, `race` or `regs`.

`test/all.sh` runs the suite that does not require a routed layout. The Tiny Tapeout test runs when cocotb is available. CI divides the suite into three jobs. Use `PART=2/3 test/all.sh` to run the second group.

## Netlist and layout checks

Replace `run-folder` with a LibreLane run directory. Set `PDK_ROOT` to the local PDK installation for the netlist tests.

| Command | Coverage |
|---|---|
| `cd test && make -B GATES=yes` | Tiny Tapeout tests on `gate_level_netlist.v` with cocotb, Icarus and the PDK |
| `python3 -I tools/cdc.py netlist.nl.v` | Clock domain crossings in the synthesised netlist |
| `python3 tools/gate_sta.py run-folder` | Physical delay bounds required by the flash gate proof |
| `python3 tools/overlaps.py run-folder` | Locations of Magic overlaps relative to the SRAMs and power stripes |
| `python3 tools/power_check.py run-folder` | Final connectivity of standard cell and SRAM power pins |
| `python3 tools/try_repair.py run-folder [KEY=json ...]` | Repeat the final timing repair with different settings and evaluate the slow and fast corners |
| `NL=netlist.nl.v SDF=file.sdf test/t_gate_time.sh` | Flash transfers with extracted delays. `tools/plainnames.py` prepares the netlist and delay file for Icarus. |
| `test/layout.sh run-folder` | Layout metrics, clock crossings, delay bounds, power connectivity, netlist checks and flash transfers at three corners. Check the log for skipped tests when dependencies are missing. |
