// AudioWorklet: forwards raw mono Float32 PCM blocks to the main thread.
class PcmRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = [];
    this.size = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) {
      this.buf.push(new Float32Array(ch));
      this.size += ch.length;
      if (this.size >= 2048) {
        const out = new Float32Array(this.size);
        let off = 0;
        for (const b of this.buf) { out.set(b, off); off += b.length; }
        this.port.postMessage(out, [out.buffer]);
        this.buf = [];
        this.size = 0;
      }
    }
    return true;
  }
}
registerProcessor("pcm-recorder", PcmRecorder);
