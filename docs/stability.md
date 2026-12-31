# Borealis stability audit

**31 December 2026 · Desktop evaluation only · Vehicle release blocked**

The priority is to let the factory system keep control of the center screen and driver display whenever it needs them. The simulated app can ask for fullscreen during an interruption, undo a factory map hide and finish shutdown before resources are free. Hold vehicle deployment until those behaviors are corrected and verified independently on representative hardware.

This audit covers fullscreen CarPlay and the separate navigation stream. It changes the Core reference, adds desktop tests and records findings. No runtime fix, vehicle installation or road test is part of this revision. The tests cannot establish the cause of an owner-reported reboot or shutdown.

## Revisions and results

| Configuration | Core revision | Default and fake 3.0 builds | Qt page checks | ARM simulation |
| --- | --- | --- | ---: | ---: |
| [Original app 0.8.1](https://github.com/mabdelhafizstudio/MoudLabs.Borealis/tree/a12ed15b6c3985eef274b9538a51d9cd4127cc02) | [378594a](https://github.com/nis057489/Sensus-CarPlay-Core/tree/378594a59e32837b7df98b380fbf5defd047359c) | Both passed | 290/290 | 290/290 |
| [Wired app](https://github.com/mabdelhafizstudio/MoudLabs.Borealis/tree/d574c632b3db71564cdf40f1378d4f74ff54da41) | [b2b2334](https://github.com/mabdelhafizstudio/MoudLabs.Borealis-Core/tree/b2b23348392e39a1412b5a35f10e74d2bff96eb6) | Both passed | 290/290 | 290/290 with one rerun |
| Core example alone | b2b2334 | Both passed | 47/47 | 290/290 |

All 870 baseline scenarios passed across the three configurations, including one isolated rerun. Each configuration ran 104 cases for 3.2 and 186 cases for the simulated 3.0. The wired run first passed 289 cases. A duplicate local invocation of `show` created the same temporary directory, causing Python to report `FileExistsError`. With a separate directory and a byte-identical package, all 31 checks in `show` passed. Each result set was checked against its revision's list of 290 unique cases.

The app now pins the Borealis Core fork by URL and commit. A fresh recursive checkout resolved both correctly. Core moved forward seven commits, including earlier touch setup, changes to video queue wakeups, batched map reads and software decoder bookkeeping. No changes to Core source were needed to connect the repositories.

Core passed 14 A9 checks and 48 trace checks. The two H.264 implementations agreed on all 60,000 generated inputs. All 70 checks against the recorded work counts and frame delivery passed without changing the baseline. These checks count emulated work and cannot measure the car’s frame rate.

**Legacy graphics showed timing sensitivity.** Eight assertions failed during the first emulated run alongside the ARM suites (five x86, three Thumb). The failures concerned renderer timing, frame selection and direct presentation. With the other suites finished, all 654 assertions passed at the original thresholds, 327 per architecture. A second cross-check ran the 14 invocations one at a time. All 654 assertions passed. The results are sensitive to the host environment. They do not establish real hardware timing margins.

**Additional tests on both app configurations** — All three controls passed. Eighteen of 21 scenarios failed the proposed stability checks. They include multiple ways to trigger the same issue, and some test stricter behavior than the inherited suite requires. The failure count measures test scenarios only. It cannot predict how often a problem might happen in a vehicle.

| Area | Controls passed | Additional scenarios failing |
| --- | ---: | ---: |
| Packaged QML | 2 | 4 |
| Native window | 1 | 5 |
| Shutdown, ownership and lifecycle | 0 | 5 |
| Cluster | 0 | 4 |

Every scenario produced the same pass or fail result at the old and new Core pins. Reverting this update alone would leave all of these failures in place. The wired app also reproduced them on a second run with the combined test runner.

The ARM harness runs the packaged executable with simulated Windows CE, Qt, graphics, phone, receiver, timing and decoder behavior. Its legacy 3.0 cases substitute a fake graphics pipeline. The separate graphics test exercises that pipeline on the host. Page tests load the actual packaged QML on desktop Qt 6. Neither setup measures in-vehicle timing, cluster accuracy or display priority.

## Release blockers

Source references below use app paths for QML and paths relative to [Core b2b2334](https://github.com/mabdelhafizstudio/MoudLabs.Borealis-Core/tree/b2b23348392e39a1412b5a35f10e74d2bff96eb6) for native code. Each item includes the condition a fix must satisfy.

### 1. Fullscreen can be requested during a factory interruption

**Reproduced · page and window.** The normal return after one interruption and cancellation on closing the tile worked. A second interruption 100 ms into the 400 ms return delay still produced a request while the display was on loan. Opening the tile just before a loan did too. Disconnecting the phone during the delay still triggered a return. A Home transition shortly after a completed return generated a second request.

The separate native probe delivered the same signal to the ARM app during a loan. It forwarded the fullscreen request. With no first frame acknowledgement it also retried show and activation at simulated seconds 9 and 11 during the loan. The probes observed outgoing requests. They cannot show whether the factory UI granted them or whether a camera image was ever obscured.

- **Where** — `qml/main.qml:61–84`, `example/shell.cpp:158–162,239–248,272–284`, `core/turn.c:78–100`.
- **Pass condition** — Cancel pending opens and returns on a new loan, disconnect, closure or Home. Check the current session and owner again in the native window code before every request or retry. Permit one return after a confirmed release. Exercise delayed and reordered ownership messages as well as overlapping camera and call events.

### 2. Startup can activate a window without a working UI

**Reproduced · window.** With the system UI extension absent, the simulated factory state was 3 (tile) but the app reported 4 (fullscreen). A missing page root or failed widget-state change connection still led to show and activation requests. Normal tile startup passed.

- **Where** — `example/main.cpp:40–63`, `example/shell.cpp:179–191,318–377`.
- **Pass condition** — Require a valid root, functioning ownership notifications and an explicitly granted layout before showing or activating. If any prerequisite disappears, leave the factory UI in control and stop retries.

### 3. A factory request to hide the map can be reversed

**Reproduced · cluster ownership.** With the phone map live, the simulated factory system hid its map layer. Within 300 ms the app had made the layer visible again. After map disable, both original simulated factory buffers were zeroed and the factory visibility choice was lost.

The implementation deliberately attempts to re-show a hidden layer up to 20 times per 10-second window. It can also paint over stock buffers when separate storage is unavailable. The crash path restores addresses in one mode. Address restoration alone cannot guarantee original contents or visibility. The existing 3.2 `Dim.untouched()` check compares registers, and the `maptaken` story expects repeated reclamation.

- **Where** — `core/display.c:216,334–351,372–375,401–449`, `tests/test_unit.py:921–924,2424–2443`.
- **Pass condition** — Yield on the first hide or ownership loss. Never reveal a hidden layer, clear factory pixels or paint into stock storage as a fallback. Require a fresh grant and private storage. Compare both buffers, addresses and visibility after hide, disable, restart and forced exit, including when the factory changed them during use.

### 4. Navigation can look live after the stream goes quiet

**Reproduced · cluster stale.** The simulated phone delivered 20 map frames, kept the link open and stopped sending updates. After another 15 seconds, the cluster still showed the identical picture and the app reported live navigation (`dim=5`). The center stream remained live. The last simulated frame was 17,128 ms old on the wired app and 17,130 ms old at the original pin.

- **Where** — `core/map.c:300–325`, `core/video.c:680–687`, `core/display.c:401–406`.
- **Pass condition** — Track stream and decoder progress separately. Distinguish a valid static view from a stalled source using a proved freshness signal. When freshness is uncertain, yield the layer and clear the live status. Require a fresh decoded frame from the current session before resuming. Test silence, a genuinely stationary map and a reconnect with a delayed old frame.

### 5. Decoder buffers can be released during a copy

**Reproduced · lifecycle slowcopy.** Extending the stock 400 ms copy hold to 800 ms caused a timeout log after 500 ms. The simulated buffer was released while the reader still held it. This demonstrates unsafe ordering. No hardware memory fault was observed.

- **Where** — `core/video.c:218–229,648–669`. Also review the bounded graphics wait in `core/screen.c:565–582`.
- **Pass condition** — Stop new readers, wait for explicit completion and retain any referenced storage on timeout. Test completion on either side of the timeout, a permanently blocked reader and delayed callbacks from a previous session.

### 6. Menu acknowledgement and shutdown can lose synchronization

**Reproduced · lifecycle ack and shutdown.** Delaying the simulated receiver's final lock release from 2 to 1,200 ms caused two attempts to release an unowned mutex. The receiver was still waiting 10.8 simulated seconds later. In a second test, contention during shutdown produced exit code 0 while the phone still owned the screen (owner 3) and the decoder release count was zero.

The final 1,000 ms lock wait result is ignored before the queue is marked free. The earlier loop permits 100 attempts with a 5 ms sleep and potentially a 200 ms lock wait each, already longer than the ordinary 3.2 close budget. The worker completion wait can expire without reporting failure.

- **Where** — `core/menu.c:65–96`, `core/carplay.c:451–484`, `core/car32.c:52–54`.
- **Pass condition** — Only the confirmed owner may mutate or release a queue. Cancel pending work before shutdown, enforce a shared deadline and report incomplete cleanup explicitly. Recheck screen ownership, worker completion and decoder release before declaring success.

### 7. Failed exclusivity checks can allow competing instances

**Reproduced · lifecycle ownership.** When the ownership mutex could not be created, the app proceeded in the simulator with a rival already present. Source review also found a permissive path when the error-reset function is unavailable.

- **Where** — `core/dipo.c:89–100`.
- **Pass condition** — Require positive proof of exclusive ownership before changing shared state. Test unavailable APIs, creation failure, duplicate starts and rival exit. The app still shares its original package identity.

## Recovery and resource use

| Finding | Evidence | Required change and retest |
| --- | --- | --- |
| False software decoder crash marker | **Cluster shutdown** returned success and restored the simulated layer addresses after 20 frames, but left `soft-try`. The next launch interprets that marker as a failed software decoder start. | Explicitly stop the map decoder and acknowledge that stop before a clean exit. Keep genuine crash protection. Test clean and interrupted exits before and after frame 100. See `core/carplay.c:451–484`, `core/video.c:152–165,188,431–441,730–743`, `core/marks.c:27`. |
| Short sessions erase the map setting | **Cluster retries** reached live status in three short sessions. With the map request 220 ms ahead of the phone session, the fourth connection yielded `dim=-1` and removed `dim-60`. The reset depends on observing a narrow 20–21 second window. | Count actual failed connections. Reset on confirmed success and use a monotonic elapsed threshold. Keep user preference separate from temporary backoff. See `core/map.c:306–312`. |
| Handles accumulate across receiver restarts | **Lifecycle handles** tracked six simulated handle categories. Three successful restarts increased the total from 6 to 24. | Retire each old set after its last reader exits. Stress repeated restarts and check for a stable count and memory footprint on a bench. See `core/unit.c:4–10`, `core/menu.c:14–41,104`, `core/dipo.c:140–146`, `core/carplay.c:160–163`. |

## Further risks from source review

These items need separate fault tests. They are excluded from the reproduced case counts.

- **Decoder and worker startup.** Some event and thread creation outcomes are unchecked. Buffer growth leaves old storage allocated while a reader may still be active. Partial allocation failure can trigger further attempts. Inject each failure independently, refuse partial startup and retire old storage after reader completion. See `core/video.c:542–548,706–727`, `core/carplay.c:462–468`, `core/ring.c:77–93`.
- **Input and video ordering.** Core now publishes the touch area before reporting a live picture. The loan path disables input, while the touch thread uses display and live state. Check for queued gestures during handoff and across reconnects. Stress the changed ring wakeup path with delayed and interrupted producers. No misrouted touch was demonstrated. See `core/turn.c:85–91`, `core/touch.c:81–128`, `core/carplay.c:307–332`, `core/ring.c:131–167`.
- **Log durability.** The writer can advance its recorded position without validating full writes and flushes. A missing final log line cannot identify a crash cause. Test a full disk, short writes and slow storage, and report lost log records. See `core/log.c:44–64,193–204,217–226`.

## Performance and hardware limits

The center view is 748 × 856. On the 3.2 path the map requests 640 × 384 with a 448 × 352 safe region. The page selects software decoding and requests 60 fps. A saved 30 fps choice can be raised back to 60 while waiting. The first overload response hides the map. Decoding can continue until a second escalation, and turning the display off can keep an existing stream warm. See `qml/main.qml:104–110`, `core/map.c:21–25,220–246,271–277`.

Measure 30 and 60 fps separately using delivered frames, decoder backlog, center latency, map age and CPU load. The requested rate alone cannot establish actual throughput or a crash cause. Leave the map disabled whenever it cannot yield cleanly.

Before any vehicle release, verify the actual head unit, firmware and display combination on an isolated bench. Observe factory camera, parking overlays and call priority independently of app logs. Exercise interruption bursts, phone removal, sleep and resume, forced termination and receiver restarts with both screens active. Require no interference with factory views or input, no stale guidance, bounded cleanup and stable memory over repeated cycles. There is no hardware sign-off in this audit.

## Reproduce on a desktop

Use the [repository build steps](../README.md#reproduce-the-fork-build) first. The extra checks are separate from the inherited suite and deliberately return nonzero for open failures. They use temporary test directories and adapt the pinned simulator in memory. They do not edit the app binary or the upstream test files.

```sh
python tests/audit/run.py
# Individual examples
python tests/audit/page.py
python tests/audit/window.py
python tests/audit/lifecycle.py slowcopy
python tests/audit/cluster.py ownership
```

To compare revisions, build the original app and its original submodule in a second checkout, copy only `tests/audit` to it and run the same commands there. For standalone Core, run the following from its own checkout with the same Python environment.

```sh
python build.py
python build.py --fake30
python tests/test_page.py
python tests/test_unit.py
python tests/test_speed.py
python tests/test_a9.py
python tests/test_h264.py
python tests/test_trace.py
python tests/test_graph30.py
```

Environment used here included Python 3.12.16, Zig 0.17.1, Pillow 13, Unicorn 2.1.4 and offscreen Qt 6.12.1. The legacy graphics test requires 32-bit x86 execution and QEMU for Thumb on Linux x86-64. This kernel rejected native 32-bit x86 execution with an executable format error. A local launcher used QEMU 10.0.13 and prefixed the x86 binaries with `qemu-i386`. The Thumb runs used `qemu-arm -cpu cortex-a9`. All pass thresholds were unchanged. For the serial cross-check on a host without native x86-32 support, use the binaries built by `tests/test_graph30.py` in Core. Run each command with a 60-second limit.

```bash
cd build/host
for arch in x86 thumb; do
    runner=(qemu-i386)
    if [[ "$arch" == thumb ]]; then runner=(qemu-arm -cpu cortex-a9); fi
    timeout 60 "${runner[@]}" "./graph30_test-$arch"
    for mode in drawing ways directly trial first; do
        timeout 60 "${runner[@]}" "./graph30_test-$arch" "$mode"
    done
    timeout 60 "${runner[@]}" "./direct_test-$arch"
done
```
