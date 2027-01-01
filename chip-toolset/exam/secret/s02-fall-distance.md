<!-- SPDX-License-Identifier: Apache-2.0 -->
# s02-fall-distance: the distance of falling edges is the value

One wire `d` from the controller, rests high. The wire only makes low pulses of 5 ticks; a tick is 4 us (+- 1.5 %). The message is the time from the start of one low pulse to the start of the next one.
A message: first a distance of 48 ticks (the start), then 8 distances of 10 + n ticks, each one carries a number n from 0 to 15. So a message has 10 low pulses, the last one only marks the end. Then the wire is high for at least 60 ticks.
The 8 numbers: status, six numbers with a value of 24 bits (highest four bits first), check. The check: a register of 4 bits starts with 5. For each of the 28 bits before it (each number highest bit first): shift the register one to the left; if the bit that falls out differs from the data bit, xor the register with 13.
A frame of the controller is [status, value]. The target reports the same. A message with a wrong check must not be reported.

Wires: `d`: rests high.

Tested with: chip clock 12 MHz
