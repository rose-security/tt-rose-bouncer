# A starter with one SRAM

This is Tiny Tapeout's own example ([ttihp-cmos5l-sram-example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example), Apache-2.0), with a `loop.json`. The power step was made by Ken Pettit. The explanation is in [README-tinytapeout.md](README-tinytapeout.md). Read its part "Using this in your own design" before you place a memory.

**When is it worth it?** The block 256x16 (4,096 bits) needs 28,000 µm². That is the area of 900 latches or 570 flip-flops, without the logic to read them. So from about 1,000 bits on, think of an SRAM. It reads or writes **one** word per clock, and the word comes one clock later.

| Block in the PDK, words x bits | Size in µm |
|---|---|
| 64x64 | 784 x 64 |
| 256x8, 256x16, 256x32, 256x48, 256x64 | 237 x 74, 237 x 119, 417 x 119, 596 x 119, 784 x 119 |
| 512x8, 512x16, 512x32, 512x64 | 237 x 110, 237 x 191, 417 x 191, 784 x 191 |
| 1024x8, 1024x16, 1024x32, 1024x64 | 147 x 336, 237 x 336, 417 x 336, 784 x 336 |
| 2048x32, 2048x64, 4096x8, 4096x16 | 417 x 627, 784 x 627, 237 x 618, 417 x 618 |

One tile is about 202 x 155 µm. The exact names are in `tools/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lef/`.

**More memories, or another size:** first set `tiles` in `info.yaml`, then

```
python3 place.py PROJECT 256x32 core0.prog.sram core0.data.sram 'g[1].m.sram'
```

It writes places, files and power lines into `src/config.json`: a row at the bottom, the rest at the top, pins towards the logic in the middle. If you place a memory by hand, keep these three rules, or the wires never get clean:
- x = 3.36 + a multiple of 11.24 µm.
- Two memories above each other have the same x. Their power lines run through the whole height of the chip.
- No memory at the top edge left of x = 215 µm. The 43 pins of the chip are there.

 The names are the ways to the memories in your Verilog, each one a word of its own. Write the block into `src/sram_bb.v` and `sim/sram.v` too.

**What cost us time before**
- **`A_DLY` = 1**, all `A_BIST_...` inputs = 0.
- **Logic needs room around the pins.** Do not fill the space between two memories.
- **`RUN_IRDROP_REPORT` = false.** This report does not see the power stripes over the memory and stops the whole layout with "Check connectivity failed on VPWR". LVS and the precheck prove the power connection. `lay.py init` sets it.
- After the layout: `lay.py` shows "LVS errors: 0". Magic reports overlaps inside the memories, they are not real ones.
- **Simulation:** `sim/sram.v` is a small model for your tests. The exam uses it when `adapter.py` says `SIM_FILES = ['sim/sram.v']` and `SIM_DEFINES = ['SIM']` (then `src/sram_bb.v` is empty). For the finished netlist the exam takes the model of the factory.
