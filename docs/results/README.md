# Results

What the tools said about the final chip, so that nobody has to take our word for it.

| File | From | What it shows |
|---|---|---|
| [layout_timing.txt](layout_timing.txt) | LibreLane, after the layout | setup and hold in three corners, and the 28 slow edges |
| [layout_metrics.csv](layout_metrics.csv) | the same | every number of the layout tool |
| [layout_checks.txt](layout_checks.txt) | the same | antenna and LVS. DRC is done by the Tiny Tapeout precheck: see the `gds` job on GitHub |
| [gate_delays.txt](gate_delays.txt) | `tools/gate_sta.py` | the 11 promises that the proof needs, measured in three corners |
| [proofs.txt](proofs.txt) | `formal/run.sh` | the 21 proofs of the flash gate. They also run on GitHub: `formal.yaml` |
| [model.txt](model.txt) | `sim/obj_cosim/cosim` | chip against model, 188 seeds |
