<!-- SPDX-License-Identifier: Apache-2.0 -->
# s01-pulse-pairs: pulses on two wires

Two wires `p` and `n`, both from the controller, both rest low. A bit is one high pulse of 3 us on one of the two wires: on `p` for a 1, on `n` for a 0. A new bit starts every 8 us. The two wires are never high together. All times +- 5 %.
A word has 24 bits, lowest bit first. Bits 0 to 22 are the value, bit 23 makes the number of ones in the word odd. After the last pulse of a word both wires are low for at least 60 us, then the next word can start.
A frame of the controller is [value], a number of 23 bits. The target reports [value] for every word. A word with the wrong parity must not be reported.

Wires: `p`: rests low; `n`: rests low.

Tested with: chip clock 24 MHz
