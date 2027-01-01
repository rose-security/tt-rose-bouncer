<!-- SPDX-License-Identifier: Apache-2.0 -->
# s09-encoder: a position sensor

A sensor for a position, two wires: `clk` from the controller, rests high; `d` from the target, rests high. The clock has 1 MHz (+- 3 %) during a reading. The target changes `d` after a rising clock edge, the controller takes it at the next falling edge.
A reading: the controller starts with a falling edge of `clk`. After the second rising edge the target pulls `d` low (I am here). It keeps `d` low while it measures: 1 to 20 clocks. Then the bits, one for each clock: 1 (start), 0, 12 bits position (highest first), 2 bits flags, 6 bits check. Then the target pulls `d` low again.
The check: a register of 6 bits starts with 0; for each of the 14 bits of position and flags: shift left; if the bit that falls out differs from the data bit, xor with 3. The check is sent with all bits turned round, highest bit first.
After the check the clock makes one more rising edge and then stops for at least 20 us. If the controller wants to give the target a 1, it pulls `clk` low again after this edge and holds it low; for a 0 the clock stays high.
After the clock has stood still for 15 to 25 us the target lets `d` get high, then `clk` gets high (if it was low). The next reading starts at least 20 us later.
A frame of the controller is [k]: one reading that gives the target the bit k. The target sends one frame [position, flags] for each reading. The controller reports [position, flags] (not if the check is wrong), the target reports [k].

Wires: `clk`: rests high; `d`: rests high.

Tested with: chip clock as fast as the chip can
