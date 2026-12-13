/**
 * Energy-based voice activity / pause detector.
 *
 * Splits a continuous stream into utterances: speech starts when frame RMS rises
 * well above an adaptive noise floor; the utterance ends after `silenceMs` of
 * quiet (speaker pause) or at `maxUtteranceMs`. A short pre-roll is kept so the
 * first syllable is not clipped.
 */
export interface VadOptions {
  sampleRate: number;
  frameMs?: number;
  silenceMs?: number;          // pause length that ends an utterance
  minSpeechMs?: number;        // ignore clicks / coughs shorter than this
  maxUtteranceMs?: number;
  preRollMs?: number;
  startRatio?: number;         // speech threshold = noiseFloor * startRatio
  onUtterance: (samples: Float32Array) => void;
  onState?: (s: { speaking: boolean; level: number; pauseMs: number }) => void;
}

export class PauseDetector {
  private o: Required<VadOptions>;
  private frameLen: number;
  private pending: number[] = [];
  private preRoll: Float32Array[] = [];
  private current: Float32Array[] = [];
  private speaking = false;
  private speechMs = 0;
  private silenceRun = 0;
  private uttMs = 0;
  private noiseFloor = 0.005;

  constructor(opts: VadOptions) {
    this.o = {
      frameMs: 20, silenceMs: 700, minSpeechMs: 300, maxUtteranceMs: 25000, preRollMs: 300, startRatio: 3,
      onState: () => {}, ...opts,
    };
    this.frameLen = Math.round((this.o.sampleRate * this.o.frameMs) / 1000);
  }

  push(chunk: Float32Array) {
    for (let i = 0; i < chunk.length; i++) this.pending.push(chunk[i]);
    while (this.pending.length >= this.frameLen) {
      const frame = Float32Array.from(this.pending.splice(0, this.frameLen));
      this.processFrame(frame);
    }
  }

  private processFrame(frame: Float32Array) {
    let sum = 0;
    for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
    const rms = Math.sqrt(sum / frame.length);
    const threshold = Math.max(this.noiseFloor * this.o.startRatio, 0.012);
    const isSpeech = rms > threshold;
    const f = this.o.frameMs;

    if (!this.speaking) {
      // adapt noise floor only while not speaking
      this.noiseFloor = 0.95 * this.noiseFloor + 0.05 * Math.min(rms, 0.05);
      this.preRoll.push(frame);
      const maxPre = Math.ceil(this.o.preRollMs / f);
      if (this.preRoll.length > maxPre) this.preRoll.shift();
      if (isSpeech) {
        this.speaking = true;
        this.current = [...this.preRoll];
        this.preRoll = [];
        this.speechMs = f;
        this.silenceRun = 0;
        this.uttMs = this.current.length * f;
      }
    } else {
      this.current.push(frame);
      this.uttMs += f;
      if (isSpeech) {
        this.speechMs += f;
        this.silenceRun = 0;
      } else {
        this.silenceRun += f;
      }
      if (this.silenceRun >= this.o.silenceMs || this.uttMs >= this.o.maxUtteranceMs) this.endUtterance();
    }
    this.o.onState({ speaking: this.speaking, level: Math.min(1, rms * 12), pauseMs: this.silenceRun });
  }

  private endUtterance() {
    if (this.speechMs >= this.o.minSpeechMs) {
      const total = this.current.reduce((n, a) => n + a.length, 0);
      const out = new Float32Array(total);
      let off = 0;
      for (const a of this.current) { out.set(a, off); off += a.length; }
      this.o.onUtterance(out);
    }
    this.speaking = false;
    this.current = [];
    this.speechMs = 0;
    this.silenceRun = 0;
    this.uttMs = 0;
  }

  /** Start fresh after a pause: drop any half-heard audio but keep the learned noise level. */
  reset() {
    this.pending = [];
    this.preRoll = [];
    this.current = [];
    this.speaking = false;
    this.speechMs = 0;
    this.silenceRun = 0;
    this.uttMs = 0;
  }

  /** Force-close the current utterance (Stop / Pause pressed). */
  flush() {
    if (this.speaking) this.endUtterance();
    this.pending = [];
  }
}
