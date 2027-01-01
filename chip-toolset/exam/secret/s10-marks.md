<!-- SPDX-License-Identifier: Apache-2.0 -->
# s10-marks: frames between two marks

Two wires from the controller: `clk` rests low, `d` rests high. Clock 500 kHz (+- 3 %). `d` changes after the falling clock edge and is taken at the rising edge. The clock may pause (low).
A frame: a mark (the 8 bits 0, 1, 1, 1, 1, 1, 1, 0), the data bytes, two check bytes, a mark. Lowest bit of each byte first. Inside the frame the sender puts in a 0 after every five ones in a row, so that no mark can show up in the data; the receiver takes it out. The marks have no such extra bits.
The check: a register of 16 bits starts with 65535; for each data bit in the order of sending: shift left; if the bit that falls out differs from the data bit, xor with 4129. At the end turn all 16 bits round and send the register highest bit first (so bit 15 is the lowest bit of the first check byte).
A frame of the controller is a list of 1 to 12 bytes without the check. The target reports the same. A frame with a wrong check must not be reported.

Wires: `clk`: rests low; `d`: rests high.

Tested with: speed = 500000, chip clock as fast as the chip can
