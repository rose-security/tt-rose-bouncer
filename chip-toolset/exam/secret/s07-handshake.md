<!-- SPDX-License-Identifier: Apache-2.0 -->
# s07-handshake: two wires that wait for each other

Two wires `x` and `y`, open drain with resistors (1 us), both rest high. There is no clock and no fixed time: each step waits for the other side. One bit takes four steps. For a 0 the sender uses `x` and the receiver `y`; for a 1 the sender uses `y` and the receiver `x`:
1. the sender pulls its wire low, 2. the receiver pulls the other wire low, 3. the sender lets go and its wire gets high, 4. the receiver lets go and the other wire gets high. Then the next bit can start. Between two steps at least 1 us, the whole bit in at most 60 us.
Bytes, lowest bit first. A message: number of data bytes, the data bytes, check = xor of all bytes before it. The controller sends a message, then the target sends a message (its answer), and so on. The exam gives the controller its next frame only after the answer.
A frame of either side is a list of 1 to 4 data bytes. Frame k of the target is the answer to frame k of the controller. Each side reports the frames of the other side. A message with a wrong check must not be reported.

Wires: `x`: open drain, a resistor makes it high in 1000 ns; `y`: open drain, a resistor makes it high in 1000 ns.

Tested with: chip clock 24 MHz
