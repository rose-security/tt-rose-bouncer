# What the spec has to answer

The lead writes `spec.md`. All helpers build from it at the same time, so every hole costs each of them time. In the trial (a small chip, 9 helpers) one page of tables was enough, and these questions came back. Answer them at once:

1. **Clock and reset.** What does reset set, what not? What happens if something is written in the clock in which the reset begins? Does the host load the program again after every reset?
2. **The same clock.** What if two things happen in one clock: write and stop, push and pull, start while running? "Everything uses the values at the start of the clock" solves most of it.
3. **How old is an input?** Through how many flip-flops does a pin go, and how many clocks are there from a wire to an action on another wire?
4. **Encodings.** Every bit of every instruction, and what unused bits do. What does a counter with the value 0 do? The largest number of every field.
5. **The host.** The order of steps from power on to the first byte. How long a level is held. How soon the host has to collect, and what is lost if it does not.
6. **Trouble.** What a program does after an error, a broken-off transfer, nobody answering.
7. **Files.** Who writes which file, and the exact form of everything that two helpers share (names of registers, `setup(job)`, how a frame ends).

Later answers go into a last part of the spec, "Answers (binding)", and to everybody they concern.
