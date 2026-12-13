"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiUrl, getToken } from "@/lib/api";
import { PauseDetector } from "@/lib/vad";
import { encodeWav, resample } from "@/lib/wav";
import { cn } from "@/lib/utils";
import type { Segment } from "@/lib/types";

interface DictationResult {
  text: string;
  spoken_text: string;
  spoken_language: string;
  converted: boolean;
  flags: { code: string; severity: string; message: string }[];
}

/**
 * Speak instead of typing, for corrections and answers. Each pause sends what was said for transcription.
 * target "statement": the words come back converted into the statement language (same checks as recorded speech).
 * target "field": the words come back as spoken (names, addresses). Nothing is added to the transcript and
 * audio is never stored.
 */
export function DictateButton({ complaintId, target = "statement", onText, disabled, label = "Speak", className, onSegment, compact }: {
  complaintId: string;
  target?: "statement" | "field";
  onText: (text: string) => void;
  onSegment?: (s: Segment) => void;     // set: the answer is saved as a new conversation entry (as spoken)
  compact?: boolean;                    // small icon-only button (story board tiles)
  disabled?: boolean;
  label?: string;
  className?: string;
}) {
  const [listening, setListening] = useState(false);
  const [pending, setPending] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const vad = useRef<PauseDetector | null>(null);
  const onTextRef = useRef(onText);
  onTextRef.current = onText;
  const onSegmentRef = useRef(onSegment);
  onSegmentRef.current = onSegment;

  useEffect(() => () => teardown(), []);

  function teardown() {
    stream.current?.getTracks().forEach((t) => t.stop());
    ctx.current?.close().catch(() => {});
    stream.current = null;
    ctx.current = null;
    vad.current = null;
  }

  async function send(samples: Float32Array, rate: number) {
    setPending((n) => n + 1);
    try {
      const fd = new FormData();
      fd.append("file", encodeWav(resample(samples, rate)), onSegmentRef.current ? "utterance.wav" : "dictation.wav");
      if (onSegmentRef.current) { fd.append("language", "auto"); fd.append("speaker", "conversation"); }
      else fd.append("target", target);
      const res = await fetch(`${apiUrl()}/complaints/${complaintId}/${onSegmentRef.current ? "segments/audio" : "dictate"}`, {
        method: "POST", headers: { Authorization: `Bearer ${getToken()}` }, body: fd,
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
        throw new Error(typeof body?.detail === "string" ? body.detail : "Could not transcribe that. Please say it again, or type it.");
      }
      if (onSegmentRef.current) { onSegmentRef.current((await res.json()) as Segment); return; }
      const r = (await res.json()) as DictationResult;
      if (r.text) onTextRef.current(r.text);
      if (r.flags?.some((f) => f.severity === "blocking")) {
        setError("Part of this may not have converted correctly. Please check the text.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not transcribe that. Please say it again, or type it.");
    } finally {
      setPending((n) => Math.max(0, n - 1));
    }
  }

  async function start() {
    setError(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ac = new AudioContext();
      await ac.audioWorklet.addModule("/worklets/pcm-recorder.js");
      const src = ac.createMediaStreamSource(s);
      const node = new AudioWorkletNode(ac, "pcm-recorder");
      const rate = ac.sampleRate;
      vad.current = new PauseDetector({ sampleRate: rate, onUtterance: (samples) => { void send(samples, rate); } });
      node.port.onmessage = (e: MessageEvent<Float32Array>) => vad.current?.push(e.data);
      src.connect(node);
      stream.current = s;
      ctx.current = ac;
      setListening(true);
    } catch (e) {
      setError(e instanceof DOMException && e.name === "NotAllowedError"
        ? "Microphone permission was denied. Allow it in the browser and try again."
        : "Could not start the microphone.");
      teardown();
    }
  }

  function stop() {
    vad.current?.flush();
    teardown();
    setListening(false);
  }

  const busy = pending > 0;
  if (compact) return (
    <span className={cn("inline-flex items-center", className)} title={error ?? (listening ? "Stop" : "Speak the answer")}>
      <button type="button" disabled={!listening && disabled} onClick={listening ? stop : start} aria-label={listening ? "Stop" : "Speak the answer"}
              className={cn("rounded-md border p-1", listening ? "border-destructive bg-destructive text-white" : "bg-background text-muted-foreground hover:text-foreground",
                            error && !listening && "border-destructive text-destructive")}>
        {listening ? <Square className="h-3.5 w-3.5" /> : busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mic className="h-3.5 w-3.5" />}
      </button>
    </span>
  );
  return (
    <span className={cn("inline-flex flex-col items-start gap-1", className)}>
      <Button type="button" size="sm" variant={listening ? "destructive" : "outline"}
              disabled={!listening && disabled} onClick={listening ? stop : start}
              title={listening ? "Stop listening" : "Speak instead of typing"}>
        {listening ? <Square /> : busy ? <Loader2 className="animate-spin" /> : <Mic />}
        {listening ? "Stop" : busy ? "Converting…" : label}
      </Button>
      {listening && <span className="text-[11px] text-muted-foreground">Listening… pause briefly after each sentence.</span>}
      {error && <span className="text-[11px] text-destructive">{error}</span>}
    </span>
  );
}

/** Join dictated text onto what is already in a box. */
export function appendText(current: string, addition: string): string {
  const a = current.trimEnd();
  return a ? `${a} ${addition.trim()}` : addition.trim();
}
