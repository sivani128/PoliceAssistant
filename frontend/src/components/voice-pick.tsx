"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Square, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiUrl, getToken } from "@/lib/api";
import { langBcp47 } from "@/lib/languages";
import { PauseDetector } from "@/lib/vad";
import { encodeWav, resample } from "@/lib/wav";
import { cn } from "@/lib/utils";

export interface VoicePickResult {
  heard: string;
  language?: string | null;
  how?: string;
  category?: string | null;
  clear?: boolean;
}

/**
 * One sentence of speech instead of choosing from a list: for complainants who cannot read.
 * Listens until the speaker pauses (or 12 seconds), sends it once, and reports what the app understood.
 * purpose "language": the language they spoke, or the language whose name they said.
 * purpose "matter": a suggested type of matter from what they said happened. Audio is never stored.
 */
export function VoicePick({ purpose, onResult, label, className, language }: {
  purpose: "language" | "matter";
  /** The complainant's language if already chosen: "matter" speech is then heard in that language. */
  language?: string;
  onResult: (r: VoicePickResult) => void;
  label: string;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "listening" | "working">("idle");
  const [error, setError] = useState<string | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const vad = useRef<PauseDetector | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sent = useRef(false);
  const onResultRef = useRef(onResult);
  onResultRef.current = onResult;

  useEffect(() => () => teardown(), []);

  function teardown() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    stream.current?.getTracks().forEach((t) => t.stop());
    ctx.current?.close().catch(() => {});
    stream.current = null;
    ctx.current = null;
    vad.current = null;
  }

  async function send(samples: Float32Array, rate: number) {
    if (sent.current) return;
    sent.current = true;
    teardown();
    setState("working");
    try {
      const fd = new FormData();
      fd.append("file", encodeWav(resample(samples, rate)), "intake.wav");
      fd.append("purpose", purpose);
      if (language) fd.append("language", language);
      const res = await fetch(`${apiUrl()}/intake/voice`, {
        method: "POST", headers: { Authorization: `Bearer ${getToken()}` }, body: fd,
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
        throw new Error(typeof body?.detail === "string" ? body.detail : "Could not understand that. Please try again or choose from the list.");
      }
      onResultRef.current((await res.json()) as VoicePickResult);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not understand that. Please try again or choose from the list.");
    } finally {
      setState("idle");
    }
  }

  async function start() {
    setError(null);
    sent.current = false;
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ac = new AudioContext();
      await ac.audioWorklet.addModule("/worklets/pcm-recorder.js");
      const src = ac.createMediaStreamSource(s);
      const node = new AudioWorkletNode(ac, "pcm-recorder");
      const rate = ac.sampleRate;
      vad.current = new PauseDetector({ sampleRate: rate, silenceMs: 1200, maxUtteranceMs: 12000,
                                        onUtterance: (samples) => { void send(samples, rate); } });
      node.port.onmessage = (e: MessageEvent<Float32Array>) => vad.current?.push(e.data);
      src.connect(node);
      stream.current = s;
      ctx.current = ac;
      setState("listening");
      timer.current = setTimeout(stop, 15000);   // never listen for long
    } catch (e) {
      setError(e instanceof DOMException && e.name === "NotAllowedError"
        ? "Microphone permission was denied. Allow it in the browser and try again."
        : "Could not start the microphone.");
      teardown();
      setState("idle");
    }
  }

  function stop() {
    vad.current?.flush();   // sends what was said so far, if anything
    if (!sent.current) { teardown(); setState("idle"); }
  }

  return (
    <span className={cn("inline-flex flex-col items-start gap-1", className)}>
      <Button type="button" size="sm" variant={state === "listening" ? "destructive" : "outline"}
              disabled={state === "working"} onClick={state === "listening" ? stop : start}>
        {state === "listening" ? <Square /> : state === "working" ? <Loader2 className="animate-spin" /> : <Mic />}
        {state === "listening" ? "Listening… tap when done" : state === "working" ? "Understanding…" : label}
      </Button>
      {error && <span className="text-[11px] text-destructive">{error}</span>}
    </span>
  );
}

/** Say a short text aloud in a language, if this device has a voice for it (to confirm with the complainant). */
export function speakAloud(text: string, lang: string): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return false;
  const want = langBcp47(lang).toLowerCase();
  const vs = window.speechSynthesis.getVoices();
  const voice = vs.find((v) => v.lang.toLowerCase() === want) ?? vs.find((v) => v.lang.toLowerCase().startsWith(want.slice(0, 2)));
  if (!voice) return false;
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang;
  u.rate = 0.9;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
  return true;
}

export function SpeakButton({ text, lang, compact }: { text: string; lang: string; compact?: boolean }) {
  const [none, setNone] = useState(false);
  if (compact) {
    return (
      <button type="button" onClick={() => setNone(!speakAloud(text, lang))}
              title={none ? "No voice for this language on this device" : "Play aloud"}
              className={cn("rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground", none && "opacity-40")}>
        <Volume2 className="h-4 w-4" />
      </button>
    );
  }
  return (
    <Button type="button" size="sm" variant="ghost" onClick={() => setNone(!speakAloud(text, lang))}
            title="Play it aloud for the complainant">
      <Volume2 /> {none ? "No voice for this language on this device" : "Play aloud"}
    </Button>
  );
}
