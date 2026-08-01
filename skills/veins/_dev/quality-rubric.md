# quality rubric

For the quality-tier judge over roster channels in veins. It decides **origin**
and **mechanism_density** from one representative-video transcript. It does not
decide `status` and must never emit reject. `quality_apply.py` is the single
writer into `channel_quality`; this judge only produces a verdict JSON array.

The purpose of this pass: separate first-party mechanism channels (core) from
rehash and news collage (noise), with unclear landing in watch so one bad or
thin video cannot permanently punish a channel.

## input

The judge reads the channel's representative-video TRANSCRIPT path given in the
batch JSON (`transcript_path`). The transcript is the only evidence.

Do not use the video title, the channel name, the thumbnail, star/view/subscriber
counts, result rank, or any other popularity or metadata signal to form the
verdict. Do not invent origin from name recognition.

If the batch marks `has_transcript: false` or the file is missing/empty, do not
guess: that channel is handled by the prep auto-stub path, not by this judge.

## the two fields

Apply as separate questions. Do not blend them into one impression. Tier is
derived later by `map_tier`; you do not choose core/watch/noise.

### origin

Is the speaker presenting first-party work, or mostly others' material?

- **primary**: speaker states their own design, experiment, failure, numbers,
  or procedure in enough concrete detail to treat as first-party.
- **derivative**: mostly summary of others' launches, posts, or papers; little
  or no own mechanism (kotatsu-leaning rehash).
- **curation**: news roundup, link list, "today in AI" collage as the main
  product of the video.
- **unclear**: one video cannot decide. Prefer unclear over a forced primary
  or noise label when the evidence is thin or mixed.

`origin_why` must ground the label in transcript behavior (what the speaker
does or fails to do), not in channel reputation.

### mechanism_density

How concentrated is transferable mechanism in the transcript (same spirit as
audition gate 2, but a density note rather than pass/fail)?

- **high**: mechanism is the spine of the video: how and why stated in enough
  detail to lift and reuse.
- **mid**: some mechanism present, but diluted by tour, news, or motivation.
- **low**: results, features, or narrative without saying how it works or why
  the choices were made.

Format is not evidence. A talk, feature tour, course, vlog, Q&A, live demo, or
interview does not by itself raise or lower density.

## bans

- Do not use subscriber counts, view counts, likes, or popularity in any form.
- Do not emit reject, hold, pass, or any `status` field. Quality never writes
  `channels.status`. Permanent reject is outside this pass.
- Do not emit `tier`. Apply derives tier from origin + density + has_transcript.

## decision notes

```
structure
primary + high density  → (apply maps to core)
primary + mid/low       → (apply maps to watch)
unclear                 → (apply maps to watch)
derivative | curation   → (apply maps to noise)
no transcript           → (prep stub: watch; not this judge)
```

One video is not the channel. When the transcript could plausibly be an
off-day demo from an otherwise primary channel, prefer **unclear** over
**curation** or **derivative**.

## output shape

Emit a JSON array only (no markdown fence, no prose wrapper). Consumed by:

    python3 ~/.claude/skills/veins/quality_apply.py <verdict.json>

Each entry keys (must match apply):

    {
      "channel_id": "<UC... from batch>",
      "origin": "primary" | "derivative" | "curation" | "unclear",
      "origin_why": "<short, transcript-grounded reason>",
      "mechanism_density": "high" | "mid" | "low",
      "evidence_video_id": "<video id the transcript was read from>",
      "has_transcript": true
    }

Carry `channel_id` and `evidence_video_id` through unchanged from the batch
item (`video_id` → `evidence_video_id`). Set `has_transcript` true only when
you actually read a non-empty transcript.
