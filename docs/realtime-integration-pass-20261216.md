# PC collaboration integration pass — 2026-12-16

## Scope

This pass prioritized the existing PC collaboration system: integrated-token receiver recovery, an expert view projected from the received integrated token, checkpoint boundary behavior, and comparable periodic/event/hybrid HTTP studies. Existing uncommitted project work was preserved. The work did not claim Unity, Quest, two-device, real speech, or human-effect validation.

## PC data path

```text
Learner PC workbench
  actions / pose / utterance
        │
        ▼
capture() → pc-support/1 adapter → scene-token-integrated/1
        │ Snapshot, Delta, or Checkpoint over localhost HTTP
        ▼
independent integrated receiver process
  Schema validation → restore/interpret → optional detail request
        │
        ├─ support candidate → expert review/approval → learner hint + outcome log
        │
        └─ integrated-token-only projection
              → expert browser canvas (positions, held state, events, gap/freshness)
```

The browser still uses the compatibility token for its long-poll cursor and existing controls. The expert canvas and its displayed position/rotation/attachment/held state are now projected by `pc_receiver.expert_display()` from the integrated token. This is a PC browser 3D-style view, not a Unity runtime rendering result.

## Changes

- `Tools/pc_receiver.py`: added `expert_display(token)`, validating `scene-token-integrated/1` and projecting current points, rotations, attachments, held parts, latest event, operation-order scope, and observation-gap status into `scene-token-expert-view/1`.
- `Tools/pc_support_loop.py`: `/state` now returns that expert view. Delta request failures (base mismatch, timeout, or connection error) trigger a full current-state checkpoint request; the receiver still validates the session and refuses history rewind. Recovery is logged as `integrated_resync`.
- `Tools/pc_support_loop.html`: expert-side drawing and position/status text use the integrated expert view. It displays observation gaps separately from browser time since the last new Token; the gap flag is not described as network health.
- `Tools/compare_preview_http.py`: added a 5 ms default hybrid mode (configurable 1–100 ms) alongside periodic and event-driven publication.

Core route selection:

```python
if previous is None or previous["identity"]["session_id"] != current["identity"]["session_id"]:
    return "integrated-token"
if current["identity"]["sequence"] // 256 > previous["identity"]["sequence"] // 256:
    return "integrated-checkpoint"
return "integrated-delta"
```

On a Delta request error, the sender retries that update as `integrated-checkpoint` with current state and a contiguous bounded tail (up to 256 source events). The tested recovery injected a receiver “missing delta base” error; it verified the fallback route and final sequence. It was a controlled PC test, not a physical network packet-loss test.

## Executed checks

- Full Python suite: **499 tests passed** (`python -X utf8 -m unittest discover -s Tools/tests`).
- Checkpoint routing: 254→255 uses Delta; 255→256 uses Checkpoint; 256→257 uses Delta; 255→257 promotes to Checkpoint. Actual checkpoint tail lengths were 255, 256, and 256 respectively; the 257 checkpoint starts at event 2.
- Injected Delta base failure: automatically recovered by checkpoint; received sequence and expert view matched the latest workbench sequence, with no stale UI state.
- Browser observation: the independent expert page updated from the integrated-token projection as the learner grabbed, rotated, and attempted an invalid attachment. The 3D-style view reflected the moved coordinate and “held” status; the expert page showed the corresponding `attachment_rejected` event. Unity rendering was not involved.
- Long-session benchmark reused `Tools/research_task_long_session.py` on its deterministic synthetic event stream. Cumulative compact JSON payloads:

| Operations | Full snapshot each send | Delta only | Fixed 256-event window | Checkpoint + Delta |
|---:|---:|---:|---:|---:|
| 100 | 0.635 MB | 0.020 MB | 0.635 MB | 0.020 MB |
| 1,000 | 63.531 MB | 0.207 MB | 28.466 MB | 0.308 MB |
| 10,000 | 6,488.137 MB | 2.100 MB | 329.666 MB | 3.449 MB |
| 100,000 | 663,659.243 MB | 21.305 MB | 3,411.743 MB | 35.103 MB |

At 100,000 operations, the synthetic receiver checkpoint/tail occupied 35,487 B. This benchmark does **not** exercise the new integrated-token HTTP route, Python heap/RSS, or a real network. Delta-only is smallest but has no old exact event range without the sender archive; the checkpoint method bounds receiver history to the configured tail.

## Periodic / event / hybrid HTTP comparison

Existing complete observation archives were replayed through the loopback HTTP publisher, checkpoint interval 4. All cases replayed every source observation. Payload and HTTP bytes below include the instrumented localhost request/response traffic and are specific to those captures.

| Capture | Mode | Updates | HTTP bytes | Observations replayed |
|---|---|---:|---:|---:|
| drone automation (23 observations) | Periodic | 6 | 42,011 B | 23 |
|  | Event-driven | 17 | 86,636 B | 23 |
|  | Hybrid, 5 ms | 9 | 58,241 B | 23 |
| panel holdout (22 observations) | Periodic | 5 | 23,887 B | 22 |
|  | Event-driven | 20 | 62,398 B | 22 |
|  | Hybrid, 5 ms | 20 | 62,398 B | 22 |

The panel stream consisted mainly of urgent work events, so the hybrid scheduler could not coalesce them. These are finite, saved observation replays on localhost using the existing collaboration preview protocol, not the current integrated-token PC loop and not two-PC network results. The measurements show that event-driven publishing can increase traffic when event frequency is high; hybrid only helps when there are coalescible updates.

Captured loopback export-to-ack latency (median / p95) was:

| Capture | Periodic | Event-driven | Hybrid, 5 ms |
|---|---:|---:|---:|
| drone | 3.212 / 27.697 ms | 26.997 / 28.224 ms | 3.222 / 23.253 ms |
| panel | 12.986 / 17.917 ms | 21.282 / 27.538 ms | 1.778 / 2.414 ms |

These are replay-run timings, not controlled one-variable latency estimates. The captures differ in event mix and the HTTP timings include localhost process scheduling.

Output artifacts: `SceneTokenLogs/event-hybrid-study-drone-20261216/result.json`, `SceneTokenLogs/event-hybrid-study-panel-20261216/result.json`. Long-session values were calculated directly by the existing benchmark functions to avoid overwriting its `latest.json` artifact.

## Status

| Work | Status |
|---|---|
| Integrated-token expert-view projection | Implemented; Python tests and browser page verified |
| 255/256/257 checkpoint boundary | Verified in Python routing and document tests |
| Delta failure → checkpoint recovery | Verified using injected receiver base error |
| 1k/10k/100k long-session payload study | Executed on deterministic synthetic stream; not integrated HTTP stress |
| Periodic/event/hybrid comparison | Executed on saved localhost replay archives; distinct wire protocol |
| Independent two-process network reconnect | Not verified |
| Integrated-token 100k sustained replay and memory/RSS | Not verified |
| Unity Editor 3D runtime / Quest / two-device link | Not verified; Unity license constraint remains |
| Local AI and real speech through browser flow | Not newly validated |

The scripted Node browser smoke runner could not start because the `playwright` Node package is absent. The browser UI was instead inspected and driven with the connected Playwright browser. No dependencies were installed.
