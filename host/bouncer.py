"""Host library for the Rose Bouncer chip. Runs on MicroPython (RP2350 on the Tiny Tapeout demo board) and on normal Python.
SPDX-License-Identifier: Apache-2.0

  on the computer:  python3 tools/basm.py --json programs/uart.bn BAUD=115200 > uart.json
  on the board:     import json; uart = json.load(open('uart.json'))
                    chip = Bouncer(over_spi(spi, cs))       # a machine.SPI in mode 0, at most 1/8 of the chip clock, and a machine.Pin
                    chip.load(0, uart, 'A', {'d': 0})       # core 0 sends, program pin d is uio[0]
                    chip.load(1, uart, 'B', {'d': 0})       # core 1 receives on the same pin
                    chip.start(0, 1); chip.send(0, b'Hi'); print(chip.receive(1))     # [('data', 72, ''), ('data', 105, '')]
"""
ROLES = {'A': 0, 'B': 1, 'listen': 2, 'middle': 3}

def over_spi(spi, cs):
    def transfer(data):
        answer = bytearray(len(data)); cs.value(0); spi.write_readinto(data, answer); cs.value(1); return answer
    return transfer

class Bouncer:
    def __init__(self, transfer, guard=False):
        """transfer(bytes) -> bytes of the same length: one SPI transfer with cs low.
        guard: the chip checks every program before it starts. It cannot be switched off again without a reset."""
        self.transfer = transfer; self.guard = guard; self.running = 0; self.names = {}
        if self.read(2, 2) != 0x424E4331: raise OSError('no Rose Bouncer chip answers')

    # ---- registers: 4 bits space, 12 bits address, words of 32 bits
    def write(self, space, address, *words):
        self.transfer((0x8000 | space << 12 | address).to_bytes(2, 'big') + b''.join([(w & 0xFFFFFFFF).to_bytes(4, 'big') for w in words]))

    def read(self, space, address):
        return int.from_bytes(self.transfer((space << 12 | address).to_bytes(2, 'big') + bytes(5))[3:7], 'big')

    # ---- cores
    def load(self, core, program, role, x, y=None, rules=(), chain=False):
        """x, y: {pin name in the program: 0-7 for uio, 8-15 for ui (in) and uo (out)}; y is the second side of the role 'middle'.
        rules, at most four: ('allow' or 'deny', label, value) or (..., value, mask).
        chain: what this core reports goes into the send queue of the next core (3: of core 0) instead of to receive(); the kind is the label's number & 3."""
        self.stop(core); words = program['words']; self.write(1, core << 8 | 7, 0)
        self.names[core] = {v: k for k, v in program['tags'].items()}
        self.write(0, core << 8, *words)
        pins = lambda m: sum([(16 | n) << 5 * program['pins'].index(p) for p, n in (m or {}).items()])
        self.write(1, core << 8, program['idle'] << 4 | bool(chain) << 2 | ROLES[role], pins(x), pins(y), 0xFFFF)
        r = [1 << 21 | (k[0] == 'deny') << 20 | program['tags'][k[1]] << 16 | (k[3] if len(k) > 3 else 255) << 8 | k[2] for k in rules]
        self.write(1, core << 8 | 8, *(r + [0] * 4)[:4])
        if self.guard:
            self.write(0, core << 8 | len(words), program['checksum']); self.write(3, 6, 1 << 31 | core << 8 | len(words))
            while self.read(3, 6) >> 8 & 1: pass
            if not self.read(3, 6) >> core & 1: raise ValueError('the guard refuses this program')

    def start(self, *cores):
        for c in cores: self.running |= 1 << c
        self.write(2, 0, self.running)
        if self.read(2, 0) != self.running: raise OSError('the guard did not let every core start')

    def stop(self, *cores):
        for c in cores: self.running &= ~(1 << c)
        self.write(2, 0, self.running)

    def status(self, core):
        s = self.read(1, core << 8 | 6); flags = 'late role0 role1 blocked lost lerr eop timeout alert overflow halted run'.split()
        d = {n: s >> 4 + i & 1 for i, n in enumerate(flags) if n[:4] != 'role'}; d['to send'] = s >> 24 & 15; d['received'] = s >> 16 & 31; return d

    def send(self, core, items):
        """items: bytes, or a list of numbers and (kind, number). What a kind means is written at the top of each program."""
        for x in items:
            kind, v = x if isinstance(x, tuple) else (0, x)
            while True:
                s = self.read(1, core << 8 | 6)
                if s >> 24 & 15 < 8: break
                if s >> 14 & 3 != 2: raise OSError('the queue is full and the core does not run')
            self.write(1, core << 8 | 4, kind << 8 | v)

    def receive(self, core):
        """-> [(label, value, marks)]: 'x' = against the rules, 'b' = came while the middle was already blocking"""
        out = []
        while True:
            w = self.read(1, core << 8 | 5)
            for v in (w >> 16, w & 0xFFFF):
                if not v >> 15: return out
                out.append((self.names[core].get(v >> 8 & 15, v >> 8 & 15), v & 255, 'x' * (v >> 13 & 1) + 'b' * (v >> 12 & 1)))

    # ---- flash gate
    def gate(self, allow, checked=(), parts=0xFFFF, fine=False):
        """allow: commands that may pass. checked: up to four of them whose address must be in an allowed part of the flash.
        parts: 16 bits, one for each MB; with fine=True one for each 256 KB (for flash chips up to 4 MB)."""
        self.write(2, 3, 0); bits = sum([1 << c for c in set(allow)])
        for i in range(7, -1, -1): self.write(2, 4, bits >> 32 * i & 0xFFFFFFFF)
        c = (list(checked) + [0] * 4)[:4]
        self.write(2, 5, c[0] | c[1] << 8 | c[2] << 16 | c[3] << 24); self.write(2, 6, bool(fine) << 20 | ((1 << len(checked)) - 1) << 16 | parts); self.write(2, 3, 1)

    def gate_log(self):
        """-> [('passed', 'command stopped', 'address stopped' or 'bad timing', command)]"""
        out = []
        while True:
            v = self.read(2, 7)
            if not v >> 16 & 1: return out
            out.append((('passed', 'command stopped', 'address stopped', 'bad timing')[v >> 8 & 3], v & 255))
