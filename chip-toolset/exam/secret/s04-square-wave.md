<!-- SPDX-License-Identifier: Apache-2.0 -->
# s04-square-wave: a wave with two lengths

One wire `d` from the controller. It never rests: the controller sends bits all the time. A 1 is 29 us high, then 29 us low (+- 3 us). A 0 is 50 us high, then 50 us low (+- 4 us). The controller sends ones as long as there is nothing to say (before the first frame the wire may rest low).
A frame: at least 14 ones, then for each byte a 0 and 8 bits (highest bit first), and after the last byte a 1. This last 1 may already belong to the next row of ones. The last byte is a check: the inverse of the sum of all bytes before (modulo 256).
A frame of the controller is a list of 2 to 5 bytes without the check. The target reports the same. A frame with a wrong check must not be reported.

Wires: `d`: rests low.

Tested with: chip clock 12 MHz
