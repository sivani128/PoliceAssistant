/**
 * Voice pitch (fundamental frequency) of one utterance, by autocorrelation on 16 kHz mono audio.
 * Used only to suggest the complainant's gender for the officer to confirm; never stored, never final.
 */
export function medianPitch(x: Float32Array, rate = 16000): number | null {
  const win = Math.round(rate * 0.04), hop = Math.round(rate * 0.02);
  const minLag = Math.floor(rate / 400), maxLag = Math.ceil(rate / 70);
  const f0: number[] = [];
  for (let start = 0; start + win + maxLag < x.length; start += hop) {
    let energy = 0;
    for (let i = 0; i < win; i++) energy += x[start + i] * x[start + i];
    if (Math.sqrt(energy / win) < 0.01) continue;                 // quiet frame: not voiced speech
    const rs = new Float32Array(maxLag + 1);
    let best = 0;
    for (let lag = minLag; lag <= maxLag; lag++) {
      let num = 0, e2 = 0;
      for (let i = 0; i < win; i++) { num += x[start + i] * x[start + i + lag]; e2 += x[start + i + lag] * x[start + i + lag]; }
      rs[lag] = num / Math.sqrt(energy * e2 + 1e-12);
      if (rs[lag] > best) best = rs[lag];
    }
    if (best <= 0.6) continue;
    // the shortest period that is nearly as strong as the best: avoids reading a high voice an octave too low
    let bestLag = 0;
    for (let lag = minLag + 1; lag < maxLag; lag++) {
      if (rs[lag] >= 0.9 * best && rs[lag] >= rs[lag - 1] && rs[lag] >= rs[lag + 1]) { bestLag = lag; break; }
    }
    if (bestLag) f0.push(rate / bestLag);
  }
  if (f0.length < 10) return null;
  f0.sort((a, b) => a - b);
  return f0[Math.floor(f0.length / 2)];
}

/** Adult voices: typically 85–155 Hz (male), 165–255 Hz (female). 155–165 Hz: no guess. */
export function genderFromPitch(hz: number): "Male" | "Female" | null {
  return hz < 155 ? "Male" : hz > 165 ? "Female" : null;
}
