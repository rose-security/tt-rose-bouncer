# The design story

What we wanted, which ways we could go, what we chose, and what went wrong. For the exact behaviour see [SPEC.md](SPEC.md), for the tests [VERIFICATION.md](VERIFICATION.md).

## 1. The question behind the contest

A protocol emulator has to speak languages that nobody has thought of yet. So the first question was not "which protocols?" but "what do all of them have in common?"

Our answer: **a protocol is a list of steps, and every step has an owner.** "The controller pulls the clock low." "The target answers with a bit." The list is the same for everybody on the bus. Only the owner differs.

So Rose Bouncer's instructions name the owner, not the action of this chip:

```
edge A scl 0 @half      A pulls the clock low, half a bit after the last event
bit  B:sda              B puts out its next bit
get  B:sda              everybody reads it
```

One program is then enough for four roles. The owner acts. The other side waits for it. A listener waits for both. And a chip **between** two halves of the bus waits on one side and repeats on the other. The fourth role is what we built the chip for: it can stop a message, not only read it.

What this costs: every instruction needs a defined meaning in four roles. The table for `edge` in the specification is the hardest part of the design, and most bugs were in the role "middle".

## 2. The big decisions

| Question | Choices | What we took, and why |
|---|---|---|
| How to describe a protocol | fixed blocks (UART, SPI, ...), a small CPU, a state machine per side | a small processor with steps that name their owner. New languages need no new hardware: 86 of the 127 programs were written after version 1 was finished. The cores have changed little since then: a flag for steps that start late, a flag for a full queue between chained cores, and the watch over select and clock wires. No language needed a new instruction |
| How to keep time | count instructions, or a timer | a timer that starts again at every edge. Nobody has to count instructions, and small delays do not add up |
| Line codes and checksums | in software, or fixed per protocol | a 16-bit table for line codes, a CRC with any polynomial up to 32 bits, bit stuffing with a setting. These three cover Manchester, NRZI, CAN, USB, HDLC and others without a word about them in the hardware |
| How many cores | 2 large, 4 small, 8 tiny | 4 with 256 instructions each. The largest program needs 256 words. Four SRAMs fit along two edges of the chip |
| Speed or freedom | | both, in separate places. The cores are free but need some clocks per step. What has to be faster than the chip clock (SPI flash at 50 MHz, Ethernet at 100 Mbit/s) has its own small path next to them |

## 3. Stopping a message in time

A firewall that reports a bad message after it has arrived is only a log. The three places where Rose Bouncer stops something are all built around one question: **what is the last moment at which the receiver does not have it yet?**

- **I2C, and other languages with a clock that can be held:** the rules are asked after the 8th bit is known on one side, while the other side has seen only 7. If the byte is forbidden, the 8th bit goes out inverted, followed by a proper STOP.
- **SPI flash:** there is no time. The 8th bit and the 8th clock edge come together, and the flash acts on that edge. So the gate decides on the controller's own clock, and holds the 8th clock pulse back.
- **Ethernet:** the frame is passed on 100 ns after it comes in, bit by bit. A forbidden frame is cut off before it is 64 bytes long. Every network card has to throw such a short frame away.

## 4. The gate, or what a proof is good for

In version 1 the gate was simple: a shift register, a table of allowed commands, one clock-gate cell. It passed 14,000 random frames with a model of a flash chip. We thought it was finished.

Then we wrote down the promise as a formal statement: *whatever happens on the three wires, the flash never holds a complete forbidden command.* No limits for the controller: it may send spikes, change data together with the clock, or make pauses that are too short. The solver needed seconds to break it. Every fix led to the next hole:

| | Hole that the solver found | What changed in the chip |
|---|---|---|
| 1 | Data that changes together with the clock: the gate reads 0, the flash reads 1 | one latch in front of both. They cannot read different values any more |
| 2 | A clock pulse so short that one of the two misses it. From then on they count different bits | the gate runs on a delayed clock, checks how long each phase was, and stops the frame |
| 3 | A clock pulse just before cs_n falls, while the gate is opening | the gate opens last, after everything behind it is reset |
| 4 | Data changes right after a very short 8th pulse | the latch stays closed for three more delay cells |
| 5 | At the end of a frame the data wire was switched to 0 while the flash was still reading it | it is not switched any more |
| 6 | A decision takes time. With real delays, a fast row of pulses got through before the gate had decided | the clock waits six cells, not three, and the switch opens only after a long enough low phase |
| 7 | In the layout, the counters hear the clock later than the switch does. In this window they counted pulses that the flash never got | the gate looks at the flash's own clock wire. A pulse that it has counted but that is not there ends the frame |

We also built the attack as a simulation with real delays. Of 1500 frames from this hostile controller, 22 to 29 broke into the flash through the version 1 gate, depending on the random seed. Through the new one: none, in 24,000 (RTL) and 2,400 (finished layout, delay of every wire) frames.

Three things we learned:

1. **The random test was blind because it was polite.** It only sent waveforms that a data sheet allows.
2. **A proof is only as good as its model.** Holes 6 and 7 appeared when the model learned that decisions take time and that clocks arrive late. So the proof now has a list of promises about delays, and `tools/gate_sta.py` measures each of them in the finished layout, in three corners.
3. **A proof has to be tested too.** `formal/broken.py` takes one protection out of the gate at a time. The proof must fail then. It does, for all 17 planted mistakes.

The layout tools had to learn the same lesson. The clock tree tool saw unequal delays in the gate and "repaired" them with 250 buffers, exactly where every delay has a purpose. The gate's small clock tree is now built by hand.

## 5. How it was built

Everything was written by an AI (Claude) under the direction of one person, who chose the goal, the features and the limits. That is fast, and it has one danger: **the same mind writes the chip and the test, and makes the same mistake twice.** Most of our process exists because of this danger.

| Danger | What we did | What it found |
|---|---|---|
| The chip does what the author thinks, not what the text says | a second AI agent wrote a model from the specification without seeing the Verilog; both run in lockstep | unclear places in the specification, 1 case in 40 million clocks |
| All chips run the same wrong program and understand each other | sigrok reads the wires, and for languages that it does not know, small readers written from the published formats | Sony infrared and the DCC railway signal were wrong, although all our chips agreed |
| The tests pass because they look away | bugs planted in the chip and in the programs | 14 blind spots in the tests |
| The documents describe what was planned | the first steps, the manual's examples and the drawing of the waveform are read out of the documents and executed | a mistake in an example of the manual |
| Only polite inputs | the proof and the hostile controller | the seven holes above |
| The layout does something else than the proof assumes | the proof's promises about delays are measured in the finished layout | two broken promises in a layout without any routing, DRC or LVS error |

**Short loops.** A step that takes an hour gets skipped when one is tired. So we spent time on making the checks fast:

- All 156 language setups, each with three and with five complete chips: 2.5 minutes on a laptop.
- The quick layout stops before the wires are routed and takes 9 minutes. The full one takes 60 to 85. The quick one shows most timing problems.
- `tools/try_repair.py` repeats a single step of a layout, the last timing repair, with other settings. It takes about 3 minutes for two variants, side by side.
- The proof for forbidden addresses gave no answer, not even after 30 minutes. The solver had to follow the flash, the counters and 16 single bits at the same time. We cut it into small parts, and gave the solver one extra bit that says "so far, everything looks like the forbidden pattern". Small proofs show that the parts fit together and that this bit is right. Now the hard part takes 16 seconds. The mistakes that we plant into the gate are still found, so the proof did not get blind.

## 6. What went wrong

- **The first flash gate was not safe,** see above. It would have been in the chip if we had stopped at "all tests pass".
- **The firewall for SPI could be broken as well.** After the gate we built the same kind of hostile controller for the cores in the middle. It ended frames inside a byte, and 152 of 202 attacks got through. The programs could not repair this alone, because a program only sees the wires it is looking at. So the cores got one more piece of hardware: they watch the select and clock wires all the time.
- **A wrong idea of the timing rules cost several layouts.** A clock used as data needs its own exceptions. Without them the tool added hundreds of buffers and did not finish.
- **We hid a problem from our own tool.** The layout tool got a limit that made it hurry in one part of the gate, and for that we told it to ignore the way from the data pin. The tool then put a delay there, which Ethernet needs on the same pin. The quick layout used the same limits and looked fine. Only the last check, after more than an hour, showed that the flash data came 0.23 ns too late. Now each part has its own buffer at the pin.
- **Two full layouts failed in a corner that we looked at too late.** The first was 0.04 ns short on hold in the fast corner. We asked for more hold time at the memories. The next one was 0.33 ns short on setup in the slow corner: the tool had put its delay cells into the slowest paths, after it had finished repairing setup. Our check before routing used only the typical corner, so it showed neither. Now we measure all variants in the slow and the fast corner first. The cure was the order: hold first, then setup, with a larger goal. Before routing, the worst setup path went from 0.73 ns too slow to 0.07 ns to spare.
- **Ethernet on the same pins as the flash gate** means that `tx_en` is high until the Ethernet mode is set. The network chip has to stay in reset until then. With more pins we would have separated them.
- **The first test bytes read the same backwards** (0x5A, 0xC3). A program with the wrong bit order would have passed. Changing one line of a program on purpose showed it.

## 7. What it cannot do

- SPI through a core in the middle can only stop after a complete byte. That is why the flash gate exists.
- It has not been on an FPGA board, and it has not talked to real devices. All results are from simulation, proofs and the layout's own checks.
- The guard finds damaged programs. It is not a signature against an attacker who controls the host.
- The complete list is in [VERIFICATION.md](VERIFICATION.md#known-limits).

## 8. With more time

A second person's test bench on an FPGA board with real devices; more than four rules per core; quad SPI in the gate; a compiler from sigrok decoders to Rose Bouncer programs.
