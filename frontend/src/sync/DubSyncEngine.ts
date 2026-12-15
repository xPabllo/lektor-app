export interface Cue {
  id: number;
  start: number;
  end: number;
  duration: number;
  text: string;
  translated_text: string;
  url: string;
}

export interface SyncSettings {
  offset: number;
  originalVolume: number;
  dubVolume: number;
  ducking: boolean;
}

interface Player {
  getCurrentTime(): number;
  getDuration?(): number;
  setVolume(value: number): void;
  getPlayerState(): number;
  getPlaybackRate(): number;
}

interface Scheduled {
  index: number;
  cue: Cue;
  when: number;
  offset: number;
  rate: number;
}

const ENDED = 0;
const PLAYING = 1;
const POLL_MS = 80;
const LOOKAHEAD = 0.25;
const SEEK_THRESHOLD = 0.14;
const END_TOLERANCE = 0.75;
const STALL_SECONDS = 0.28;
const MAX_SPEECH_LEAD = 0.12;
const MAX_START_LEAD = 0.04;

/** When voices overlap, display the most recently started line. */
export function currentCue(items: Cue[], t: number): Cue | null {
  for (let i = items.length - 1; i >= 0; i--) {
    const cue = items[i];
    if (cue.start <= t && t < cue.end) return cue;
  }
  return null;
}

export class DubSyncEngine {
  private readonly gain: GainNode;
  private readonly timer: ReturnType<typeof setInterval>;
  private readonly sources = new Map<AudioBufferSourceNode, Scheduled>();
  private previous: {
    media: number;
    audio: number;
    rate: number;
    polled: number;
  } | null = null;
  private cursor = 0;
  private resumeOffset = 0;
  private tailAt: number | null = null;
  private scheduledUntil = 0;
  private volume: number | null = null;
  private destroyed = false;

  constructor(
    private readonly player: Player,
    private readonly context: AudioContext,
    private readonly cues: Cue[],
    private readonly buffers: Map<number, AudioBuffer>,
    private settings: SyncSettings,
    private readonly onCue: (cue: Cue | null, t: number) => void,
  ) {
    // Older projects may overlap. The browser's decoded MP3 lengths can also
    // differ slightly from the server measurements. Reclaim any delay in gaps.
    let end = 0;
    this.cues = [...cues]
      .sort((a, b) => a.start - b.start)
      .map((cue) => {
        const start = Math.max(end, cue.start);
        const duration = buffers.get(cue.id)?.duration ?? cue.duration;
        end = start + duration;
        if (start === cue.start && end === cue.end && duration === cue.duration)
          return cue;
        return { ...cue, start, end, duration };
      });
    this.gain = context.createGain();
    this.gain.gain.value = settings.dubVolume / 100;
    this.gain.connect(context.destination);
    this.setState(player.getPlayerState());
    this.timer = setInterval(
      () => this.setState(player.getPlayerState()),
      POLL_MS,
    );
  }

  private stopSources() {
    for (const source of this.sources.keys()) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    this.sources.clear();
    this.previous = null;
    this.tailAt = null;
    this.scheduledUntil = 0;
    this.cursor = 0;
    this.resumeOffset = 0;
  }

  private guardStarts(t: number, now: number, staleFor: number) {
    // The iframe can keep reporting PLAYING during a stall. Check queued
    // starts against the film again, even if each individual poll drifted
    // by only a few milliseconds. Never cut the beginning of a delayed cue.
    let remainingEnd = 0;
    let requeue = false;
    for (const [source, { index, cue, when, offset, rate }] of this.sources) {
      if (!requeue) {
        const end = when + (cue.duration - offset) / rate;
        if (end <= now) continue;
        const pending = when > now;
        const lead = now + (cue.start + offset - t) / rate - when;
        // A coarse player clock can repeat the same sample. Postpone an
        // imminent start but allow active speech to bridge short plateaus.
        const holdOnStall = pending
          ? when - now <= (POLL_MS + 5) / 1000
          : staleFor >= STALL_SECONDS;
        const hold =
          staleFor > 0
            ? holdOnStall
            : lead > (pending ? MAX_START_LEAD : MAX_SPEECH_LEAD);
        if (!hold) {
          remainingEnd = end;
          continue;
        }
        this.cursor = index;
        this.resumeOffset = offset + Math.max(0, now - when) * rate;
        this.scheduledUntil = remainingEnd;
        requeue = true;
      }
      source.onended = null;
      source.stop();
      source.disconnect();
      this.sources.delete(source);
    }
  }

  private schedule(t: number, now: number, rate: number, throughEnd = false) {
    const entering = !this.previous;
    // The cursor advances once per cue per uninterrupted playback run.
    while (this.cursor < this.cues.length) {
      const index = this.cursor;
      const cue = this.cues[index];
      if (!throughEnd && cue.start > t + LOOKAHEAD * rate) break;
      this.cursor++;
      if (entering && cue.end <= t) continue;
      const buffer = this.buffers.get(cue.id);
      // Enter at an offset only on a real seek/resume. A late timer must
      // never discard the beginning of a sentence in continuous playback.
      const offset = entering ? Math.max(0, t - cue.start) : this.resumeOffset;
      this.resumeOffset = 0;
      if (!buffer || offset >= buffer.duration) continue;
      const source = this.context.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = rate;
      source.connect(this.gain);
      source.onended = () => {
        this.sources.delete(source);
        source.disconnect();
      };
      const when = Math.max(
        now,
        now + (cue.start + offset - t) / rate,
        this.scheduledUntil,
      );
      source.start(when, offset);
      this.scheduledUntil = when + (buffer.duration - offset) / rate;
      this.sources.set(source, { index, cue, when, offset, rate });
    }
  }

  private adjustVolume(speaking: boolean) {
    const { ducking, originalVolume } = this.settings;
    const target = ducking && !speaking ? 80 : originalVolume;
    let value = target;
    if (ducking && this.volume !== null) {
      const delta = target - this.volume;
      value = this.volume + Math.sign(delta) * Math.min(20, Math.abs(delta));
    }
    if (this.volume !== value) {
      this.player.setVolume(value);
      this.volume = value;
    }
  }

  setState(state: number) {
    if (this.destroyed) return;
    const t = this.player.getCurrentTime() + this.settings.offset;
    const now = this.context.currentTime;
    if (state === PLAYING) {
      if (this.tailAt !== null) this.stopSources();
      const rate = this.player.getPlaybackRate() || 1;
      const prev = this.previous;
      let staleFor = 0;
      if (prev) {
        const elapsed = now - prev.audio;
        const movement = (t - prev.media) / prev.rate;
        // A seek during a stall can be shorter than the elapsed wall time.
        // Ignore an ordinary catch-up to the extrapolated player clock.
        const jumpedWhileStalled =
          prev.polled - prev.audio >= STALL_SECONDS &&
          movement >
            Math.max(STALL_SECONDS, now - prev.polled + SEEK_THRESHOLD) &&
          movement < elapsed - SEEK_THRESHOLD;
        // Compare distinct samples, so a normal quantized timestamp followed
        // by a jump is not mistaken for a seek. A stall only delays speech.
        if (
          rate !== prev.rate ||
          movement < -0.05 ||
          movement - elapsed > SEEK_THRESHOLD ||
          jumpedWhileStalled
        ) {
          this.stopSources();
        } else if (elapsed > 0) {
          if (movement <= 0) {
            staleFor = elapsed;
            prev.polled = now;
          }
          this.guardStarts(t, now, staleFor);
        }
      }
      if (!staleFor) {
        this.schedule(t, now, rate);
        this.previous = { media: t, audio: now, rate, polled: now };
      }
    } else if (state === ENDED && this.previous) {
      const { media, audio, rate } = this.previous;
      const duration = this.player.getDuration?.();
      const expected = Math.min(
        media + (now - audio) * rate,
        duration ? duration + this.settings.offset : Infinity,
      );
      const position = t - this.settings.offset;
      // stopVideo can also report ENDED. A jump or an early stop must not
      // trigger the remaining narration. The natural end freezes the film clock.
      if (
        position > 0 &&
        Math.abs(t - expected) <= END_TOLERANCE &&
        (!duration || Math.abs(position - duration) <= END_TOLERANCE)
      ) {
        this.tailAt = t;
        this.schedule(t, now, rate, true);
        this.previous = null;
      } else {
        this.stopSources();
      }
    } else if (
      this.previous ||
      (this.tailAt !== null &&
        (state !== ENDED || Math.abs(t - this.tailAt) > END_TOLERANCE))
    ) {
      this.stopSources();
    }

    // Follow the actual source clock through delayed starts and past the last
    // video frame. Never repeat the final subtitle while ENDED keeps polling.
    for (const { cue, when, offset, rate } of this.sources.values()) {
      const elapsed = offset + (now - when) * rate;
      if (now >= when && elapsed < cue.duration) {
        this.adjustVolume(true);
        this.onCue(cue, cue.start + elapsed);
        return;
      }
    }
    this.adjustVolume(false);
    this.onCue(
      state === PLAYING || state === ENDED ? null : currentCue(this.cues, t),
      t,
    );
  }

  update(settings: SyncSettings) {
    if (this.destroyed) return;
    if (settings.offset !== this.settings.offset) this.stopSources();
    if (settings.dubVolume !== this.settings.dubVolume) {
      this.gain.gain.setTargetAtTime(
        settings.dubVolume / 100,
        this.context.currentTime,
        0.015,
      );
    }
    this.settings = settings;
    this.setState(this.player.getPlayerState());
  }

  destroy() {
    if (this.destroyed) return;
    this.destroyed = true;
    clearInterval(this.timer);
    this.stopSources();
    this.gain.disconnect();
    this.player.setVolume(100);
  }
}
