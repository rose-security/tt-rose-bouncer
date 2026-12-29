# Verification and layout reports

These files record the tool output for the design. The [verification report](../VERIFICATION.md) explains the test conditions, coverage and remaining limitations. The [test guide](../../test/README.md) lists reproduction commands.

| File | Source | Contents |
|---|---|---|
| [model.txt](model.txt) | `sim/obj_cosim/cosim` | Cycle-by-cycle RTL comparison with the C++ model across 188 seeds |
| [proofs.txt](proofs.txt) | `formal/run.sh` | Results of the 21 flash gate [formal tasks](../../.github/workflows/formal.yaml) |
| [gate_delays.txt](gate_delays.txt) | `tools/gate_sta.py` | Checks of the 11 delay assumptions at three timing corners |
| [layout_timing.txt](layout_timing.txt) | LibreLane | Setup and hold slack at three corners and 28 transition-time violations |
| [layout_metrics.csv](layout_metrics.csv) | LibreLane | Detailed physical design metrics |
| [layout_checks.txt](layout_checks.txt) | LibreLane | Antenna and layout-versus-schematic checks. The Tiny Tapeout precheck runs KLayout DRC separately. |
| [layout_check.txt](layout_check.txt) | `test/layout.sh` | Clock crossings, delay bounds, power connectivity and 2,400 flash transfers with extracted delays. This run skipped the cocotb netlist test. |
| [overlaps.txt](overlaps.txt) | `tools/overlaps.py` | Locations of the 190 overlaps reported by Magic inside the SRAMs |
