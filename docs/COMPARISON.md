# Rose Bouncer and the other entries

Is Rose Bouncer better than the others? In some things yes, in others no. This page says how we checked. It shows the public entries as they were on 24 December 2026. They may be better by now.

## 1. How we looked

- We searched GitHub and found 350 projects that look like entries. We copied 300 of them and searched their documents and Verilog.
- One entry has a complete flash firewall, like Rose Bouncer: [PinV](https://github.com/Edoouuard/protocol-emulator-ASIC). We put both chips on the same test bench.
- Everything else on this page is what the authors write about their own chips. We did not run it.
- "None found" means that our search found none. A private entry, or one that uses other words, can be missing.

## 2. The duel: two flash firewalls, one test bench

`sim/tb_duel.v` has one SPI controller, one flash chip and one list of allowed commands (03, 0B, 05, 9F, 90: the list in PinV's own program). Only the chip in the middle changes. PinV runs at its 40 MHz with its own finished program, from commit `a6cd09c`.

| | Rose Bouncer | PinV |
|---|---|---|
| How it works | hardware on the controller's clock | a program on a small RISC-V processor |
| Fastest clock with every read right | **50 MHz** (200 of 200) | **0.083 MHz** (20 of 20). At 0.1 MHz no read is right. Its manual promises 0.033 MHz |
| Forbidden commands that reached the flash | 0 of 1,000 | 0 of 140 |
| The same with a hostile controller: spikes, broken frames, short pauses | 0 in 20,000 frames | 0 in 500 frames |
| Proof that nothing forbidden gets through | yes, for every waveform on the three wires ([details](VERIFICATION.md)) | its authors list this proof as open |

So both are safe in this test, and Rose Bouncer is about 600 times faster. PinV's authors know this limit: a "hardware fast path" is on their list.

**Can this test find a hole?** Yes. The first version of our own gate let 7 forbidden commands through in 6,000 hostile frames.

**What the test does not show.** Both chips are simulated from their Verilog. Rose Bouncer has a fixed delay per cell here, PinV has none. In the finished layout the answer from the flash comes later, so a controller at 50 MHz has to sample it late ([numbers](VERIFICATION.md)).

Run it yourself, it takes a minute or a few:

```
git clone https://github.com/Edoouuard/protocol-emulator-ASIC pinv && git -C pinv checkout a6cd09c
test/t_duel.sh pinv
```

## 3. Other firewalls we found

| Entry | What it does | Difference |
|---|---|---|
| [Chimaera](https://github.com/AarushLenka/Chimaera) | checks one command byte and sends an allowed 03 on to a second bus | its report says: no address, no way back for the data that is read, and some patterns still produce 03 |
| [Wirelingo](https://github.com/josusanmartin/wirelingo) | takes messages from a UART and sends them on as SPI at 2.5 MHz | it translates between two buses; it does not sit between a controller and its flash |

## 4. Ethernet

At least two entries have 100 Mbit/s Ethernet as an experiment: Wirelingo and [Polyglot by Tyler913](https://github.com/Tyler913/polyglot-protocol-emulator-jane-street-asic-competition). Several more send or receive at 10 Mbit/s. We found none that stands between two network ports and stops forbidden frames. Rose Bouncer does this at 100 Mbit/s in both directions.

## 5. Where others are ahead

| | They | Rose Bouncer |
|---|---|---|
| Real hardware | [tt-polyglot](https://github.com/as5161/tt-polyglot) ran 20 of 20 jobs on an FPGA board. Others used boards as well | simulation and layout only |
| Languages added after the hardware was finished | [Loom](https://github.com/thomasgilbert481/tt_um_loom): 146 of its 156 protocols | 5, in the [blind trial](TRIAL.md) |
| Number of programs | Loom: 285 | 127 programs, 156 tested setups |

A setup is not the same as a protocol: SPI mode 0 and SPI mode 3 are two setups. So Loom speaks more languages than Rose Bouncer. What Rose Bouncer adds is that all 156 setups also run with the chip in the middle of the bus.
