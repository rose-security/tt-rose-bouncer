"""The simplest adapter: it says that everything is fine. SPDX-License-Identifier: Apache-2.0"""
HOST = {'ui0': 0, 'uo0': None}
class Chip:
    def pins(s, job): return {}
    async def start(s, host, job): await host.wait(1)
    async def send(s, host, frames): await host.wait(1)
    async def receive(s, host): await host.wait(5); return [[0]]
    async def forget(s, host): pass
