# Rose Bouncer design and verification

A Rose Bouncer program assigns each signal transition to an endpoint. The host selects which endpoint to emulate, or configures the core to listen or filter traffic between both endpoints.

Filtering must take effect before the receiver acts. For SPI flash commands, the deadline is the eighth clock pulse. For Ethernet, it is the minimum valid frame length. Dedicated paths handle both cases.

[Architecture diagram](bouncer.svg) · [Specification](SPEC.md) · [Verification report](VERIFICATION.md) · [Use of AI](#use-of-ai)

## One program for four roles

In this example, controller `A` reads one bit from peripheral `B`.

```text
edge A scl 0 @half
bit  B:sda
get  B:sda
```

The controller lowers the clock at the specified time. The peripheral drives the next data bit. Both endpoints sample it. A listener observes both sides without driving the bus. In the middle, a core follows the owner of each step and relays traffic to the opposite bus segment.

The host selects the role, maps logical signals to physical pins and loads up to four rules per core. The program determines when to check a byte and assigns a tag such as `addr` or `data`. The host can change the permitted values without rewriting the protocol.

An open-drain line takes time to rise after a device releases it. The inline core waits for the previous change to settle before accepting a new edge. The [instruction specification](SPEC.md#4-owners) defines these transitions.

## Architecture choices

| Design constraint | Implementation | Trade-off |
|---|---|---|
| Independent traffic on several interfaces | Four cores, each with a private 256 × 32-bit SRAM and its own queues | Each program must fit in 256 words. Concurrent roles must have compatible pin assignments. |
| Timing across branches | An event timer schedules operations relative to the previous event. A strict step that misses its deadline releases the pins and stops the core. | Programs must budget enough cycles between events. |
| Different wire encodings | A configurable line-code table, bit stuffing and CRC logic support several protocols. | Some programs still rely on the host for checksums or framing. |
| Limited I/O | Ethernet and SPI flash share pins with the programmable cores. | The host must select compatible modes and keep the Ethernet PHY in reset during configuration. |

### Extending the protocol set

The [first RTL revision](https://github.com/rose-security/tt-rose-bouncer/commit/9493fb0047a746f4e8214cd3d71d4ec14e05c3fa) predates 130 of the 171 programs. It [passes all 220 configurations](../test/old_chip.sh) in simulation, including protocol variants.

In the [implementation trial](TRIAL.md), five new programs passed simulation without their authors consulting the RTL or existing examples. The trial led to fixes in the assembler and new examples in the manual.

## Where filtering takes effect

**I²C transfers.** On a write, the core can hold the clock on the target side while it samples the eighth bit on the controller side. If a rule rejects the byte, the core inverts the final bit and generates a STOP. In the reverse direction, the controller has already received the byte by the time the rule fires. The core can prevent subsequent bytes.

**SPI transfers.** On a programmable core the clock edge that reveals the final bit also delivers it to the target. A rule can stop subsequent data, but a single-byte command may already have taken effect. Guarded pins monitor select and clock transitions even between instructions. An unexpected transition isolates the two sides so a partial frame cannot silently change the program’s position in the transaction.

**SPI flash.** The [dedicated gate](../src/bn_gate.v) works in the controller’s clock domain. It delays the outgoing clock long enough to check the command before the flash samples the eighth bit. The host configures a 256-bit command allowlist and can restrict the address ranges of up to four commands. The gate assumes a single data line and a compatible flash command set. See the [configuration constraints](SPEC.md#9-the-gate).

**Ethernet.** The RMII path forwards data between two PHYs with a five-cycle delay at 50 MHz. Sixteen rules can examine selected bytes in the first 59 bytes of the frame. A rejection terminates transmission before the minimum valid frame length. A receiver can observe the prefix and should discard the resulting short frame. The [Ethernet specification](SPEC.md#11-ethernet) describes the shared rule registers and receive buffers.

## Flash gate verification

The flash must never receive a complete denied command, even if the controller violates SPI timing. The initial gate passed 14,000 random frames within timing limits. Formal analysis exposed a waveform that let the gate and flash sample different values. Simulation reproduced the failure.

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

The revised gate passed [24,000 adversarial RTL frames and 2,400 post-layout frames](VERIFICATION.md#4-flash-gate). The test checks what the flash model receives.

## Cross-checks and physical implementation

- **Reference model.** [Cycle-by-cycle comparison](../sim/cosim.cpp) checks pins, registers and queues against a C++ model. Discrepancies led to clarifications in the [specification](SPEC.md#10-settled-questions), including how a relay releases a wire after STOP.
- **Wire decoding.** A receiver running the same program as the sender can reproduce the same error. Decoding recorded edges with sigrok and separate readers exposed timing errors in the Sony infrared and DCC programs. [Decoder coverage](VERIFICATION.md#3-wire-decoding) distinguishes full protocol checks from checks of the underlying byte stream.
- **Mutation testing.** Deliberate changes to the RTL and protocol programs test whether the checks detect regressions. Replacing symmetric test bytes such as `0x5A` made reversed bit order observable. [Formal mutation tests](../formal/broken.py) detected all 17 injected faults in the flash gate.
- **Timing closure.** An early layout shared an input buffer between Ethernet and the flash path. A delay added for Ethernet made the flash path 0.23 ns late. Separate buffers at the pin resolved the conflict. The [repair tool](../tools/try_repair.py) compares layout variants at the slow and fast corners before a complete run.
- **Power routing.** The flow extends the power stripes over the SRAMs after initial grid generation. [Connectivity checks](../tools/power_check.py) trace the completed grid to the supply pins. The [layout report](VERIFICATION.md#9-physical-implementation) documents the earlier tool warnings, disabled checks and remaining transition-time violations.

## Validation scope

The flash gate relies on IHP cell delays. Board timing must also include the pads, multiplexer and external device. The program guard checks integrity and structure without authenticating the host. See the [verification scope](VERIFICATION.md) and [operating limits](VERIFICATION.md#known-limits).

## Use of AI

Three Rose Labs team members set the design goals and constraints, chose features and reviewed results. Claude Code generated the original RTL, protocol programs, tools, tests, formal properties and documentation. Codex helped edit the documentation. See [third-party credits](../README.md#license-and-attribution).

Separate AI sessions developed the [initial reference model](VERIFICATION.md#1-reference-model), [wire decoders](VERIFICATION.md#3-wire-decoding) and [trial programs](TRIAL.md).
