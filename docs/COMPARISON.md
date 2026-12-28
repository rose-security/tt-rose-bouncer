# Rose Bouncer and the other entries

Is Rose Bouncer better than the others? In some things yes, in others no. This page says how we checked. It shows the public entries as they were on 24 December 2026. They may be better by now. We do not name them: this page is about what our chip can and cannot do.

## 1. How we looked

- We searched GitHub and found 350 projects that look like entries. We copied 300 of them and searched their documents and Verilog.
- One entry has a complete flash firewall, like Rose Bouncer. We put both chips on the same test bench.
- Everything else on this page is what the authors write about their own chips. We did not run it.
- "None found" means that our search found none. A private entry, or one that uses other words, can be missing.

## 2. The duel: two flash firewalls, one test bench

The bench has one SPI controller, one flash chip and one list of allowed commands (03, 0B, 05, 9F, 90: the list in the other entry's own program). Only the chip in the middle changes. The other chip runs at its 40 MHz with its own finished program.

| | Rose Bouncer | The other entry |
|---|---|---|
| How it works | hardware on the controller's clock | a program on a small RISC-V processor |
| Fastest clock with every read right | **50 MHz** (200 of 200) | **0.083 MHz** (20 of 20). At 0.1 MHz no read is right. Its manual promises 0.033 MHz |
| Forbidden commands that reached the flash | 0 of 1,000 | 0 of 140 |
| The same with a hostile controller: spikes, broken frames, short pauses | 0 in 20,000 frames | 0 in 500 frames |
| Proof that nothing forbidden gets through | yes, for any signal on the three wires, with [11 measured assumptions](VERIFICATION.md#4-flash-gate) | its authors list this proof as open |

So both are safe in this test, and Rose Bouncer is about 600 times faster. That is no surprise: it has a circuit made for this, the other chip has a program. The authors of the other entry know this limit and plan a faster path in hardware.

**Can this test find a hole?** Yes. The first version of our own gate let 7 forbidden commands through in 6,000 hostile frames.

**What the test does not show.** Both chips are simulated from their Verilog. Rose Bouncer has a fixed delay per cell here, the other chip has none. In the finished layout the answer from the flash comes later, so a controller at 50 MHz has to sample it late ([numbers](VERIFICATION.md)).

This test bench is not in the repo, because it needs the files of the other entry. The tests of our own gate are here: [test/README.md](../test/README.md).

## 3. Ethernet

At least two entries have 100 Mbit/s Ethernet as an experiment. Several more send or receive at 10 Mbit/s. We found none that stands between two network ports and stops forbidden frames. Rose Bouncer does this at 100 Mbit/s in both directions.

## 4. Where others are ahead

| | They | Rose Bouncer |
|---|---|---|
| Real hardware | One entry ran 20 of 20 jobs on an FPGA board. Others used boards as well | simulation and layout only |
| Languages added after the hardware was finished | One entry: 146 of its 156 protocols | 130 of our 171 programs are younger than the chip of version 1 and run on it unchanged. 49 are younger than the final chip: 44 new ones and the 5 of the [blind trial](TRIAL.md) |
| Number of programs | The same entry: 285 | 171 programs, 220 tested setups |

A setup is not the same as a protocol: SPI mode 0 and SPI mode 3 are two setups. So that entry speaks more languages than Rose Bouncer. What Rose Bouncer adds is that all 220 setups also run with the chip in the middle of the bus.
