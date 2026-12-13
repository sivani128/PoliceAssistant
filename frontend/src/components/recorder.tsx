"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Pause, Play, Square } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { api, apiUrl, getToken, wsUrl } from "@/lib/api";
import { LANGUAGES, langName } from "@/lib/languages";
import type { Segment } from "@/lib/types";
import { PauseDetector } from "@/lib/vad";
import { encodeWav, resample } from "@/lib/wav";
import { cn } from "@/lib/utils";
import { VoiceLanes, type Utterance, type Who } from "@/components/voice-lanes";

type State = "idle" | "connecting" | "recording" | "paused" | "stopping";

/**
 * Listens to the whole conversation — no speaker selection. Each Start→Stop recording becomes one
 * transcript entry. Pauses are detected in the browser and each utterance is streamed over a WebSocket;
 * speech in any language comes back converted into the complaint's language. Audio is never stored.
 */
export function Recorder({ complaintId, language, onSegment, onStopped, onRecordingChange, title = "Listen", description, disabled,
  complainantLanguage = "", onComplainantLanguageChange }: {
  complaintId: string; language: string; onSegment: (s: Segment) => void;
  complainantLanguage?: string;                   // the complainant's language: a hint when detection is unsure
  onComplainantLanguageChange?: (code: string) => void;
  onStopped?: () => void;                         // after Stop, once the last words are transcribed
  onRecordingChange?: (recording: boolean) => void;
  title?: string; description?: string; disabled?: boolean;
}) {
  const [state, setStateRaw] = useState<State>("idle");
  const stateRef = useRef<State>("idle");
  const onRecChangeRef = useRef(onRecordingChange);
  onRecChangeRef.current = onRecordingChange;
  const setState = (s: State) => { stateRef.current = s; setStateRaw(s); onRecChangeRef.current?.(s !== "idle"); };

  const [lang, setLang] = useState("auto");
  const langRef = useRef(lang);
  langRef.current = lang;
  const fallbackRef = useRef(complainantLanguage);
  fallbackRef.current = complainantLanguage;
  const [level, setLevel] = useState(0);
  const [speaking, setSpeaking] = useState(false);
  const [pending, setPendingState] = useState(0);
  const pendingRef = useRef(0);
  const stopRequested = useRef(false);
  const [error, setError] = useState<string | null>(null);

  const ws = useRef<WebSocket | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const vad = useRef<PauseDetector | null>(null);
  const meter = useRef({ level: 0, speaking: false });
  // voice lanes: each utterance's words (the growth of its transcript entry) and who most likely said them
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const seenText = useRef(new Map<string, string>());
  const recent = useRef<string[]>([]);
  const onSegmentRef = useRef((s: Segment) => { onSegment(s); laneFor(s); });
  onSegmentRef.current = (s: Segment) => { onSegment(s); laneFor(s); };

  function laneFor(seg: Segment) {
    const before = seenText.current.get(seg.id) ?? "";
    seenText.current.set(seg.id, seg.text);
    const text = (seg.text.startsWith(before) ? seg.text.slice(before.length) : seg.text).trim();
    if (!text) return;
    const id = `${seg.id}:${seg.text.length}`;
    setUtterances((u) => [...u, { id, text, who: "pending", sure: false }]);
    const context = recent.current.slice(-3);
    recent.current.push(text);
    api.post<{ who: Who; sure: boolean }>(`/complaints/${complaintId}/who-spoke`, { text, before: context })
      .then((r) => setUtterances((u) => u.map((x) => (x.id === id ? { ...x, who: r.who, sure: r.sure } : x))))
      .catch(() => setUtterances((u) => u.filter((x) => x.id !== id)));
  }
  const onStoppedRef = useRef(onStopped);
  onStoppedRef.current = onStopped;

  const changePending = (d: number) => {
    pendingRef.current = Math.max(0, pendingRef.current + d);
    setPendingState(pendingRef.current);
    maybeFireStopped();
  };
  function maybeFireStopped() {
    if (pendingRef.current === 0 && stopRequested.current) {
      stopRequested.current = false;
      onStoppedRef.current?.();
    }
  }

  useEffect(() => {
    if (state !== "recording") return;
    const t = setInterval(() => { setLevel(meter.current.level); setSpeaking(meter.current.speaking); }, 100);
    return () => clearInterval(t);
  }, [state]);

  useEffect(() => () => teardown(), []);

  function teardown() {
    stream.current?.getTracks().forEach((t) => t.stop());
    ctx.current?.close().catch(() => {});
    ctx.current = null;
    stream.current = null;
    vad.current = null;
  }

  const sendTurn = () => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ type: "turn", speaker: "conversation", language: langRef.current,
                                       fallback: fallbackRef.current || undefined }));
    }
  };

  async function uploadFallback(blob: Blob) {
    const fd = new FormData();
    fd.append("file", blob, "utterance.wav");
    fd.append("speaker", "conversation");
    fd.append("language", langRef.current);
    if (fallbackRef.current) fd.append("fallback", fallbackRef.current);
    const res = await fetch(`${apiUrl()}/complaints/${complaintId}/segments/audio`, {
      method: "POST", headers: { Authorization: `Bearer ${getToken()}` }, body: fd,
    });
    if (res.ok) onSegmentRef.current(await res.json());
    else setError("Some speech could not be transcribed. Ask for it to be repeated, or type it.");
  }

  function sendUtterance(samples: Float32Array, rate: number) {
    const blob = encodeWav(resample(samples, rate));
    changePending(1);
    const sock = ws.current;
    if (sock && sock.readyState === WebSocket.OPEN) blob.arrayBuffer().then((buf) => sock.send(buf));
    else uploadFallback(blob).finally(() => changePending(-1));
  }

  async function startAudio() {
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ac = new AudioContext();
      await ac.audioWorklet.addModule("/worklets/pcm-recorder.js");
      const src = ac.createMediaStreamSource(s);
      const node = new AudioWorkletNode(ac, "pcm-recorder");
      vad.current = new PauseDetector({
        sampleRate: ac.sampleRate,
        onUtterance: (samples) => sendUtterance(samples, ac.sampleRate),
        onState: (st) => { meter.current = { level: st.level, speaking: st.speaking }; },
      });
      node.port.onmessage = (e: MessageEvent<Float32Array>) => vad.current?.push(e.data);
      src.connect(node);
      stream.current = s;
      ctx.current = ac;
      setState("recording");
    } catch (e) {
      setError(e instanceof DOMException && e.name === "NotAllowedError"
        ? "Microphone permission was denied. Allow microphone access in the browser and try again."
        : "Could not start the microphone.");
      ws.current?.close();
      setState("idle");
    }
  }

  function start() {
    setError(null);
    setUtterances([]);
    recent.current = [];
    setState("connecting");
    const sock = new WebSocket(`${wsUrl()}/complaints/${complaintId}/transcribe`);
    sock.binaryType = "arraybuffer";
    ws.current = sock;
    sock.onopen = () => sock.send(JSON.stringify({ type: "auth", token: getToken() }));
    sock.onmessage = (ev) => {
      const m = JSON.parse(ev.data as string);
      if (m.type === "ready") { sendTurn(); startAudio(); }
      else if (m.type === "segment") { onSegmentRef.current(m.segment as Segment); changePending(-1); }
      else if (m.type === "empty") changePending(-1);
      else if (m.type === "error") { setError(m.message); changePending(-1); }
    };
    sock.onclose = (ev) => {
      if (ev.code === 4401 || ev.code === 4403) setError("Not allowed to record for this complaint.");
      const s = stateRef.current;
      if (s === "recording" || s === "paused") setError("Connection lost. New speech will be uploaded directly.");
      else { teardown(); setState("idle"); }
      pendingRef.current = 0;
      setPendingState(0);
      maybeFireStopped();
    };
  }

  function changeLanguage(l: string) {
    setLang(l);
    langRef.current = l;
    if (stateRef.current === "recording" || stateRef.current === "paused") { vad.current?.flush(); sendTurn(); }
  }

  function pause() { vad.current?.flush(); ctx.current?.suspend(); setState("paused"); }
  function resume() { ctx.current?.resume(); setState("recording"); }

  function stop() {
    vad.current?.flush();
    stopRequested.current = true;
    setState("stopping");
    stream.current?.getTracks().forEach((t) => t.stop());
    setTimeout(() => {
      if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ type: "end" }));
      else { teardown(); setState("idle"); }
      maybeFireStopped();
    }, 50);
  }

  const active = state === "recording" || state === "paused";
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {!active && (
            <Button size="lg" onClick={start} disabled={disabled || state === "connecting" || state === "stopping"}>
              {state === "connecting" ? <Loader2 className="animate-spin" /> : <Mic />} Start
            </Button>
          )}
          {state === "recording" && <Button size="lg" variant="outline" onClick={pause}><Pause /> Pause</Button>}
          {state === "paused" && <Button size="lg" variant="outline" onClick={resume}><Play /> Resume</Button>}
          {active && <Button size="lg" variant="destructive" onClick={stop}><Square /> Stop</Button>}
          {state === "stopping" && <span className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Finishing…</span>}
          <Select aria-label="Spoken language" className="ml-auto h-9 w-56 text-xs" value={lang} onChange={(e) => changeLanguage(e.target.value)}>
            <option value="auto">Spoken language: auto-detect</option>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>Spoken language: {l.name}</option>)}
          </Select>
        </div>
        {onComplainantLanguageChange && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>Complainant’s language:</span>
            <Select aria-label="Complainant’s language" className="h-9 w-52 text-xs" value={complainantLanguage}
                    disabled={active} onChange={(e) => onComplainantLanguageChange(e.target.value)}>
              <option value="">Not sure — detect</option>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
            </Select>
          </div>
        )}
        {active && (
          <div className="flex items-center gap-3">
            <div className="h-3 w-48 overflow-hidden rounded-full bg-muted" aria-label="Microphone level">
              <div className={cn("h-full transition-[width] duration-100", speaking ? "bg-success" : "bg-primary/40")} style={{ width: `${Math.round(level * 100)}%` }} />
            </div>
            <span className="text-sm text-muted-foreground">{state === "paused" ? "Paused" : speaking ? "Listening…" : "Waiting for speech"}</span>
          </div>
        )}
        {(active || utterances.length > 0) && <VoiceLanes utterances={utterances} speaking={state === "recording" && speaking} />}
        {pending > 0 && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Converting speech to text…
          </p>
        )}
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      </CardContent>
    </Card>
  );
}
