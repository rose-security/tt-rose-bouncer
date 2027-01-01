<!-- SPDX-License-Identifier: Apache-2.0 -->
# s08-pulse-place: the place of a pulse is the value

One wire `d` from the controller, rests high. Time is cut into slots of 10 us (+- 1 %). The wire is low only in single slots; the place of the low slot is the information.
A symbol has 8 slots and carries two bits: low in slot 1 = 0, in slot 3 = 1, in slot 5 = 2, in slot 7 = 3 (the slots count from 0). A frame starts with 8 slots, low in slots 0 and 5. Then the symbols follow without a gap: 4 for each byte, the lowest two bits first. The frame ends with 4 slots, low in slot 2.
The last two bytes are a check: a register of 16 bits starts with 65535; for each bit in the order of sending (lowest bit of each byte first): shift left; if the bit that falls out differs from the data bit, xor with 4129. At the end turn all 16 bits round and send the register highest bit first
(so bit 15 of the register is the lowest bit of the first check byte). At least 100 us high between two frames.
A frame of the controller is a list of 1 to 8 bytes without the check. The target reports the same. A frame with a wrong check must not be reported.

Wires: `d`: rests high.

Tested with: chip clock 24 MHz
