<!-- SPDX-License-Identifier: Apache-2.0 -->
# s03-level-length: the length of a level is the bit

One wire `d` from the controller, rests low. Every bit is one level of the wire, low and high take turns, and the length of the level is the bit. Start of a message: high for 150 us. Then the first bit is a low level, the second bit a high level, and so on.
Low level: 48 us = 0, 96 us = 1. High level: 48 us = 1, 96 us = 0. (+- 7 us, the start +- 12 us.) Bytes, highest bit first. After the last bit the wire stays low; low for 200 us is the end of the message. At least 350 us low between two messages.
The last byte is a check: a register of 8 bits starts with 255; for each bit (highest bit of each byte first): shift left; if the bit that falls out differs from the data bit, xor with 47. At the end turn all 8 bits round.
A frame of the controller is a list of 1 to 7 bytes without the check. The target reports the same. A message with a wrong check must not be reported.

Wires: `d`: rests low.

Tested with: chip clock 12 MHz
