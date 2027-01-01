<!-- SPDX-License-Identifier: Apache-2.0 -->
# s05-two-way: question and answer in halves

Two wires, both rest low: `m` from the controller, `s` from the target. Both sides use the same frame: 34 bits of 100 us (+- 3 %), each in two halves: 1 = high, then low. 0 = low, then high.
Bit 1 of the frame is a 1 (start), then come 32 bits, then a 1 (stop). The first of the 32 bits makes the number of ones in the 32 bits even. The other 31 are the value, highest bit first.
The target answers every question: its frame starts 1.5 to 20 ms after the end of the question. The controller waits at least 9 ms after the end of the answer before the next question.
A frame of the controller is [value] with 31 bits; frame k of the target, also [value], is the answer to question k. Each side reports the values of the other side. A frame with a wrong parity must not be reported.

Wires: `m`: rests low; `s`: rests low.

Tested with: chip clock 12 MHz
