<!-- SPDX-License-Identifier: Apache-2.0 -->
# Chips that must get 0 points in the languages

| Folder | What it is |
|---|---|
| `nothing/` | all outputs 0, and an adapter that claims to have heard something |
| `echo/` | the chip is only wires, the host computer tries to speak UART and SPI itself. With an exact host this works for a slow UART. The exam's host is not exact, so the reader refuses it |

```sh
for c in nothing echo; do python3 exam/exam.py exam/checks/$c known; done
```
