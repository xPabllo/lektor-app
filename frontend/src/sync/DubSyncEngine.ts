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
  setVolume(value: number): void;
  getPlayerState(): number;
  getPlaybackRate(): number;
}

const ENDED = 0;
const PLAYING = 1;
const POLL_MS = 80;
const LOOKAHEAD = 0.25;
const SEEK_THRESHOLD = 0.75;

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
  private readonly sources = new Set<AudioBufferSourceNode>();
  private previous: { media: number; audio: number; rate: number } | null =
    null;
  private cursor = 0;
  private finishing = false;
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
    this.cues = [...cues].sort((a, b) => a.start - b.start);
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
    for (const source of this.sources) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    this.sources.clear();
    this.previous = null;
    this.finishing = false;
    this.cursor = 0;
  }

  private schedule(t: number, now: number, rate: number) {
    // The cursor advances once per cue per uninterrupted playback run.
    while (this.cursor < this.cues.length) {
      const cue = this.cues[this.cursor];
      if (cue.start > t + LOOKAHEAD * rate) break;
      this.cursor++;
      if (cue.end <= t) continue;
      const buffer = this.buffers.get(cue.id);
      const offset = Math.max(0, t - cue.start);
      if (!buffer || offset >= buffer.duration) continue;
      const source = this.context.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = rate;
      source.connect(this.gain);
      source.onended = () => {
        this.sources.delete(source);
        source.disconnect();
      };
      source.start(now + Math.max(0, cue.start - t) / rate, offset);
      this.sources.add(source);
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
    const cue = currentCue(this.cues, t);
    if (state === PLAYING) {
      if (this.finishing) this.stopSources();
      const rate = this.player.getPlaybackRate() || 1;
      const prev = this.previous;
      if (prev) {
        const expected = prev.media + (now - prev.audio) * prev.rate;
        if (rate !== prev.rate || Math.abs(t - expected) > SEEK_THRESHOLD) {
          this.stopSources();
        }
      }
      this.schedule(t, now, rate);
      this.previous = { media: t, audio: now, rate };
    } else if (this.previous) {
      // Let the last syllables of an already playing line finish at the natural end.
      // Pausing, buffering and seeking must still cut the audio immediately.
      const { media, audio, rate } = this.previous;
      this.finishing =
        state === ENDED &&
        cue !== null &&
        cue === this.cues.at(-1) &&
        media >= cue.start &&
        Math.abs(t - media) < SEEK_THRESHOLD &&
        (cue.end - media) / rate <= 1 &&
        now - audio <= 1;
      if (!this.finishing) this.stopSources();
    }
    this.adjustVolume(state === PLAYING && cue !== null);
    this.onCue(cue, t);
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
