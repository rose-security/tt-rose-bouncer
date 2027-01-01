<!-- SPDX-License-Identifier: Apache-2.0 -->
# s06-low-length: question and answer on one wire

One wire `d`, open drain with a resistor (100 ns), rests high. Both sides use it. Every bit starts with a falling edge: low for 1.5 us = 1, low for 4.5 us = 0 (+- 0.4 us). The next bit starts 6 us after the start of the last one (+- 0.5 us; between two bytes and before the final pulse up to 9 us). Lowest bit first.
The controller sends one byte and then a final pulse (low for 1.5 us, +- 0.4). The target answers with 3 bytes and a final pulse (low for 1.5 to 3.5 us). The answer starts 2 to 12 us after the end of the controller's final pulse. The wire is high for at least 20 us before the next question.
A frame of the controller is [byte], frame k of the target is [byte, byte, byte], the answer to question k. Each side reports the frames of the other side.

Wires: `d`: open drain, a resistor makes it high in 100 ns.

Tested with: chip clock as fast as the chip can
