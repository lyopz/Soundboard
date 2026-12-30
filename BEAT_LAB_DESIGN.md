# Beat Lab hardware workflow design

This independent app combines a hardware-inspired **performance grid** (64 stable squares) with an editable per-square **sample lab** (8 tracks × 16 steps). No hardware brand, firmware or proprietary samples are reproduced.

## Research and design mapping

- **Novation Launchpad Pro / Launchpad X.** The official sequencer and hardware manuals describe a square pad matrix with separate sequencing, pattern, session and transport controls. Session mode distinguishes clip states visually. Our interpretation is a dark 8×8 outer launch surface with clear selection/playing feedback, a separate step editor, and compact perimeter controls. This is a local one-shot grid rather than MIDI hardware or Ableton clip-launch integration.
  - [Launchpad Pro sequencer](https://userguides.novationmusic.com/hc/en-gb/articles/25494505907346-Using-Launchpad-Pro-MK3-s-Sequencer)
  - [Launchpad Pro hardware overview](https://userguides.novationmusic.com/hc/en-gb/articles/25494505681042-Launchpad-Pro-MK3-hardware-overview)
  - [Launchpad X session mode](https://userguides.novationmusic.com/hc/en-gb/articles/23731420256018-Using-Launchpad-X-s-Session-mode)
- **Ableton Live.** Session clips are independently launchable objects, Drum Racks associate sounds/chains with pads, and instruments expose sample start/end, pitch, fade and filters. We use a stable per-square local sample reference, non-destructive pitch/gain/low-pass/decay settings, and an editable layered project behind each square. Viewing the matrix or editor does not itself change audio routing or restart playback.
  - [Launching clips](https://www.ableton.com/en/manual/launching-clips/)
  - [Instrument, Drum and Effect Racks](https://www.ableton.com/en/manual/instrument-drum-and-effect-racks/)
  - [Live instrument reference](https://www.ableton.com/en/manual/live-instrument-reference/)
  - [Live concepts](https://www.ableton.com/en/manual/live-concepts/)
- **Akai MPC, Native Instruments Maschine, and FL Studio FPC.** Their sampling workflows map edited samples or slices to pads; FPC provides per-pad layers and grouping controls. Our square editor uses multiple local sample tracks as a small buildable pattern, then seals a rendered one-measure clip to that square. Unlike destructive cropping, the source WAVs, exact pattern state, old bounces and saved boards stay distinct. This implementation does not claim to duplicate proprietary slicing engines or choke-group behavior.
  - [MPC chopped samples to drums](https://support.akaipro.com/en/support/solutions/articles/69000859300-mpc-series-convert-your-chopped-samples-into-a-drum-program)
  - [Maschine sampling and mapping](https://docs.native-instruments.com/online-guides/maschine-mk3-manual/en/sampling-and-sample-mapping.html)
  - [FPC manual](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/plugins/FPC.htm)
- **Novation Circuit Rhythm.** Its sample-track workflow and tactile macros motivated an eight-track editor plus four simple per-square controls. Gain controls amplitude, sampler pitch changes sample duration, low-pass shapes brightness, and decay shortens/fades the tail. The optional kit provides eight locally synthesized one-shots only when requested, without external recordings.
  - [Circuit Rhythm sample tracks](https://userguides.novationmusic.com/hc/en-gb/articles/25494393500562-Using-Circuit-Rhythm-sample-tracks)
  - [Circuit Rhythm](https://novationmusic.com/products/circuit-rhythm)

## What is implemented now

- Local performance grid: up to 64 squares, user samples or nested one-measure bounces, up to 16 simultaneous one-shot voices, retrigger same square, named full grids and draft.
- Sample Lab: eight layers, sixteen step toggles, sample audition, per-track level, BPM, editable per-square project and seal to a new WAV. Standalone sequencer boards remain available.
- Non-destructive four-dial sample shaping, local storage, explicit virtual-microphone send, one shared rendering clock and safety limiter.
- Original procedural percussion kit on explicit request; no preinstalled sounds and no cloud publishing.

## Future opportunities, not included

Quantized clip starts/stops and synchronized looping, swing, velocity-sensitive MIDI controls, independent time-stretching, waveform slice editor, choke/cut groups, and per-step velocity/probability. These require additional timing and UX verification. Current performance squares are explicitly one-shots.
