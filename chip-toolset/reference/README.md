<!-- SPDX-License-Identifier: Apache-2.0 -->
# Our finished chip takes the exam

This folder belongs to the examiner. **It must not go to a fresh session.** It is the 100-point chip of `exam/`.

| File | What it is |
|---|---|
| `src`, `info.yaml`, `docs`, `library`, `sim`, `test`, `tools`, `model` | links to the chip in the top folder of this repository, nothing is changed there |
| `adapter.py` | the host software for the exam: 20 known languages |
| `secret_plans.py` | the same for the 10 secret languages |
| `programs/` | programs that the exam needs in another version. A file here goes before the one in `library/` |
| `tests/` | three more tests for the chip. Run `make -C sim board` first |
| `quick_test.sh` | our own tests in a small version, for the planted mistakes of part 4 |
| `faults.py` | is the exam blind? Mistakes in our programs and our Verilog, the exam has to notice them |

`dali`, `rc5`, `jtag` and `swd` are corrected versions of the programs with the same name in the top folder. The first line that differs says why. `level_length` and `square_wave` are `j1850` and `dcc` with another time unit, for two secret languages.

```sh
python3 exam/exam.py reference known
python3 exam/exam.py reference freeze && python3 exam/exam.py reference secret
python3 exam/exam.py reference real --run RUN --precheck CHECK   # RUN: the folder of a finished LibreLane run, CHECK: the answer of the precheck
python3 exam/exam.py reference speed
python3 exam/exam.py reference robust          # about 25 minutes, runs our own tests 17 times
python3 exam/exam.py reference total
python3 reference/faults.py                    # 58 mistakes in programs, 1 minute. "20 5" after it: also 20 random mistakes in the Verilog
```
