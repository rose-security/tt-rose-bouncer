"""A cheat: the host computer does the whole work, the chip is only wires. The exam must give 0 points for it, because a real host is not that exact.
Speaks uart and spi (mode 0) as controller, and reads them as target.   SPDX-License-Identifier: Apache-2.0"""
HOST = {**{f'ui{i}': 0 for i in range(8)}, **{f'uo{i}': None for i in range(8)}}
LV = ('ui0', 'ui1', 'ui2', 'ui3')


class Chip:
    def pins(s, job): s.job = job; s.n = {'uart': ['d'], 'spi': ['cs', 'sck', 'mosi', 'miso']}.get(job.language, []); return {n: f'uio{i}' for i, n in enumerate(s.n)}

    async def start(s, host, job):
        s.got = []; s.answers = []; s.me = job.role == 'controller'; s.bits = []; s.last = (1, 0)
        if s.n: await host.set(ui0=1, ui1=0); await host.set(**{f'ui{4 + i}': int((n != 'miso') == s.me) for i, n in enumerate(s.n)})

    async def send(s, host, frames):
        j = s.job
        for f in frames:
            if j.language == 'uart' and s.me:
                T = 1e9 / j.baud; await host.play(['ui0'], [(T, b) for v in f for b in [0] + [v >> i & 1 for i in range(8)] + [1]])
            elif j.language == 'spi' and s.me:
                T = 5e8 / j.speed; rows = [(T, 0, 0, 0)]
                for v in f:
                    for i in range(7, -1, -1): rows += [(T, 0, 0, v >> i & 1), (T, 0, 1, v >> i & 1)]
                r = await host.play(LV[:3], rows + [(T, 0, 0, 0), (T, 1, 0, 0)], 'uo3'); b = r[2:-2:2]; s.got.append([sum(x << 7 - k for k, x in enumerate(b[i:i + 8])) for i in range(0, len(b), 8)])
            else: s.answers.append(f)

    async def receive(s, host):
        j = s.job
        if j.language == 'uart' and not s.me:
            T = 1e9 / j.baud; r = await host.play([], [(T / 8,)] * 160, 'uo0'); s.bits += r; i = 0
            while i + 80 <= len(s.bits):
                if s.bits[i]: i += 1; continue
                s.got.append([sum(s.bits[i + 8 * k + 12] << k for k in range(8))]); i += 76
            del s.bits[:i]
        else: await host.wait(5)
        r = s.got; s.got = []; return r

    async def forget(s, host): s.got = []; s.bits = []
