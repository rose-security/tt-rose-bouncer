# Rose Bouncer design and verification

A protocol emulator has to handle devices its designers have never seen. Rose Bouncer describes a transaction once and assigns each signal transition to an endpoint. Loading the same program with a different role turns a controller into a target, a listener or an inline filter.

The filter introduces a timing constraint. A decision can prevent an operation only while the receiver still lacks information it needs to act. That point differs across protocols, so the design combines programmable cores with dedicated paths for SPI flash and Ethernet.

[Architecture diagram](bouncer.svg) · [Specification](SPEC.md) · [Verification report](VERIFICATION.md) · [Use of AI](#use-of-ai)

## One program for four roles

Consider a controller reading a bit from a peripheral. The following excerpt identifies the controller as `A` and the peripheral as `B`.

```text
edge A scl 0 @half
bit  B:sda
get  B:sda
```

The controller lowers the clock at the specified time. The peripheral drives the next data bit. Both endpoints sample it. A listener observes both sides without driving the bus. In the middle, a core follows the owner of each step and relays traffic to the opposite bus segment.

The host selects the role, maps logical signals to physical pins and loads up to four rules per core. The program determines when to check a byte and assigns a tag such as `addr` or `data`. The host can change the permitted values without rewriting the protocol.

This approach keeps the wire format in one place. It also requires precise rules for direction changes. On an open-drain bus, for example, a line takes time to rise after a device releases it. The inline core waits for the previous change to settle before accepting a new edge. The [instruction specification](SPEC.md#4-owners) defines these transitions.

## Architecture choices

| Design constraint | Implementation | Trade-off |
|---|---|---|
| Independent traffic on several interfaces | Four cores, each with a private 256 × 32-bit SRAM and its own queues | Each program must fit in 256 words. Concurrent roles must have compatible pin assignments. |
| Timing across branches | An event timer schedules operations relative to the previous event. A strict step that misses its deadline releases the pins and stops the core. | Programs must budget enough cycles between events. |
| Different wire encodings | A configurable line-code table, bit stuffing and CRC logic support several protocols. | Some programs still rely on the host for checksums or framing. |
| Limited I/O | Ethernet and SPI flash share pins with the programmable cores. | The host must select compatible modes and keep the Ethernet PHY in reset during configuration. |

### Extending the protocol set

Of the 171 programs in the current suite, 130 were written after [the first RTL revision](https://github.com/rose-security/tt-rose-bouncer/commit/9493fb0047a746f4e8214cd3d71d4ec14e05c3fa). The [compatibility test](../test/old_chip.sh) pairs that revision with the current programs and test harness. All 220 configurations pass in simulation. The count includes variants of the same protocol.

The [implementation trial](TRIAL.md) evaluated whether the published interfaces were sufficient to implement new protocols without the RTL or existing examples. All five programs passed the simulation checks. The trial also exposed gaps in the manual and assembler.

## Where filtering takes effect

**I²C transfers.** On a write, the core can hold the clock on the target side while it samples the eighth bit on the controller side. If a rule rejects the byte, the core inverts the final bit and generates a STOP. In the reverse direction, the controller has already received the byte by the time the rule fires. The core can prevent subsequent bytes.

**SPI transfers.** On a programmable core the clock edge that reveals the final bit also delivers it to the target. A rule can stop subsequent data, but a single-byte command may already have taken effect. Guarded pins monitor select and clock transitions even between instructions. An unexpected transition isolates the two sides so a partial frame cannot silently change the program’s position in the transaction.

**SPI flash.** The [dedicated gate](../src/bn_gate.v) works in the controller’s clock domain. It delays the outgoing clock long enough to check the command before the flash samples the eighth bit. The host configures a 256-bit command allowlist and can restrict the address ranges of up to four commands. The gate assumes a single data line and a compatible flash command set. See the [configuration constraints](SPEC.md#9-the-gate).

**Ethernet.** Buffering a complete frame would increase latency. The RMII path forwards data between two PHYs with a five-cycle delay at 50 MHz. Sixteen rules can examine selected bytes in the first 59 bytes of the frame. A rejection terminates transmission before the minimum valid frame length. A receiver can observe the prefix and should discard the resulting short frame. The [Ethernet specification](SPEC.md#11-ethernet) describes the shared rule registers and receive buffers.

## Flash gate verification

The initial gate passed 14,000 random frames generated within normal timing limits. Formal analysis then found a case in which the gate and flash could sample different values. Replaying the resulting timing patterns in simulation confirmed the discrepancy. The property under test was that the flash must never receive a complete disallowed command, even when the input waveform violates normal SPI timing.

The following changes address the seven cases identified during design and layout verification.

| Failure mode | Design response |
|---|---|
| Data changes at the sampling edge | A shared latch supplies the command decoder and the flash data output. |
| A short pulse changes only one side’s bit count | The gate checks both clock phases and terminates a frame on a timing violation. |
| Clock activity overlaps selection | Forwarding starts only after internal reset completes. |
| Data changes immediately after a short eighth pulse | The latch stays closed for three additional delay cells. |
| The data output changes while the flash is still sampling at frame end | The output retains the latched data through deselection. |
| A decision arrives after the corresponding clock edge | The clock path uses six delay cells and requires a sufficient low phase. |
| Clock skew causes the counter to advance without a corresponding pulse at the flash | The gate monitors the outgoing clock and stops the frame if the counts diverge. |

The proof models time in discrete delay-cell steps. [Static timing checks](../tools/gate_sta.py) evaluate its 11 delay assumptions against the routed design at slow, typical and fast corners. Two assumptions failed in an intermediate layout that had passed routing and connectivity checks. Precomputing the decisions for both values of the final bit shortened the critical path. The [final report](results/gate_delays.txt) records the margin for each assumption.

The revised gate also passed 24,000 adversarial RTL frames and 2,400 frames with post-layout delays. These tests measure what the flash model receives. The [verification report](VERIFICATION.md#4-flash-gate) specifies the model, timing assumptions and limits of the proof.

## Cross-checks and physical implementation

- **Reference model.** [Cycle-by-cycle comparison](../sim/cosim.cpp) checks pins, registers and queues against a C++ model. Discrepancies led to clarifications in the [specification](SPEC.md#10-settled-questions), including how a relay releases a wire after STOP.
- **Wire decoding.** A receiver running the same program as the sender can reproduce the same error. Decoding recorded edges with sigrok and separate readers exposed timing errors in the Sony infrared and DCC programs. [Decoder coverage](VERIFICATION.md#3-wire-decoding) distinguishes full protocol checks from checks of the underlying byte stream.
- **Mutation testing.** Deliberate changes to the RTL and protocol programs test whether the checks detect regressions. Replacing symmetric test bytes such as `0x5A` made reversed bit order observable. [Formal mutation tests](../formal/broken.py) detected all 17 injected faults in the flash gate.
- **Timing closure.** An early layout shared an input buffer between Ethernet and the flash path. A delay added for Ethernet made the flash path 0.23 ns late. Separate buffers at the pin resolved the conflict. The [repair tool](../tools/try_repair.py) compares layout variants at the slow and fast corners before a complete run.
- **Power routing.** The flow extends the power stripes over the SRAMs after initial grid generation. [Connectivity checks](../tools/power_check.py) trace the completed grid to the supply pins. The [layout report](VERIFICATION.md#9-physical-implementation) documents the earlier tool warnings, disabled checks and remaining transition-time violations.

## Validation scope

Results come from simulation, formal analysis and physical design tools. The design has not been tested on an FPGA or with physical peripherals. The SPI flash gate depends on process-specific delays. Board-level timing must also account for the pads, multiplexer and external device. The program guard checks integrity and structure. It does not authenticate the host. See [known limits](VERIFICATION.md#known-limits).

## Use of AI

Three members of Rose Labs selected the goals, features and constraints and reviewed the results. Claude (Anthropic), running in Claude Code, generated the project’s original Verilog, protocol programs, software tools, tests, formal properties and initial documentation. Codex assisted with documentation editing. The implementation uses the [third-party components and settings credited in the repository](../README.md#license-and-attribution).

A separate Claude session implemented the initial C++ model from the specification under instructions to avoid consulting the RTL. Subsequent changes updated both implementations together, which limits their independence. The [verification report](VERIFICATION.md) describes the additional checks against wire traces, injected faults and physical timing. The [trial report](TRIAL.md) documents the separate sessions used to evaluate the programming interface.
