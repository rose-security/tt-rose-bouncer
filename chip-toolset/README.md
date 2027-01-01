<!-- SPDX-License-Identifier: Apache-2.0 -->
# The toolset behind the chip

These are the tools we made from what we learned with Rose Bouncer. They are for the next chip: from an idea to a finished Tiny Tapeout layout, with as little waiting as possible. **Nothing in this folder is part of the chip**, and the chip does not need it.

| Folder | What it is |
|---|---|
| [toolset/](toolset/README.md) | the tools: a test loop, a layout tool that says early if a chip is worth drawing, an attack bench, starters, and jobs for AI helpers. Begin with [START.md](toolset/START.md) |
| [exam/](exam/EXAM.md) | an exam for chips that speak wire languages. It uses a chip only through its pins |
| [fresh/](fresh/TASK.md) | makes a folder in which a new AI session builds a chip from zero and takes the exam |
| [reference/](reference/README.md) | Rose Bouncer takes this exam |
| [router/](router/ANATOMY.md) | what the detailed router of OpenROAD does step by step, and where its time goes |
| `toy/` | a very small chip to try the loop and the layout tool |

**Tried once in full:** a new AI session got only the contest rules, the exam and these tools. It finished a chip in 89 minutes, and the exam gave it 93.9 of 95 points. That is one run on one computer. The exam and the points are our own.

**Needs:** Python 3, Verilator and sigrok-cli for the exam. Docker, LibreLane, the PDK and tt-support-tools for the layout, see the head of [lay.py](toolset/lay.py). Made on macOS.

The ten languages in `exam/secret/` were secret for the run above. Now that they are public, a new blind trial needs new ones.

License: Apache-2.0. Two files in `toolset/starter_sram/` come from Ken Pettit, see their first lines.
