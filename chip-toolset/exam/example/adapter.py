"""An example of an adapter. SPDX-License-Identifier: Apache-2.0"""
HOST = {'ui0': 0, 'ui1': 0, 'ui2': 0, 'ui3': 0, **{f'uo{i}': None for i in range(8)}, 'uio6': None, 'uio7': None}


class Chip:
    def pins(s, job): return {'d': 'uio0'} if job.language == 'uart' else {}

    async def bits(s, host, value):                                          # 18 bits, highest first, then "use them"
        t = s.t; rows = [(t, b, c, 0) for b in [value >> i & 1 for i in range(17, -1, -1)] for c in (0, 1)]
        await host.play(['ui0', 'ui1', 'ui2'], rows + [(t, 0, 0, 0), (t, 0, 0, 1), (t, 0, 0, 0)])

    async def start(s, host, job):
        s.t = 3000 / job.clock_mhz; s.got = []                               # nanoseconds: three clocks of the chip, because the clock can be slow
        await s.bits(host, 1 << 17 | (job.role == 'controller') << 16 | round(job.clock_mhz * 1e6 / getattr(job, 'baud', 9600)) - 1)

    async def look(s, host):
        r = (await host.play([], [(20,)], ['uio7', 'uio6'] + [f'uo{i}' for i in range(8)]))[0]
        if r[0]: s.got.append([sum(b << i for i, b in enumerate(r[2:]))]); await host.play(['ui3'], [(s.t, 1), (s.t, 0)])
        return r[1]                                                          # the send buffer is still full

    async def send(s, host, frames):
        for f in frames:
            for v in f:
                while await s.look(host): await host.wait(.5)
                await s.bits(host, v)
                await host.wait(s.t / 200)

    async def receive(s, host): await s.look(host); r = s.got; s.got = []; return r
    async def forget(s, host): s.got = []
