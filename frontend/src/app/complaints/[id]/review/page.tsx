"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { BookOpenCheck, ChevronDown, ChevronRight, FilePlus2, Loader2, RefreshCw, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplainantForm } from "@/components/complainant-form";
import { ComplaintHeader } from "@/components/complaint-header";
import { ConfirmPanel } from "@/components/confirm-panel";
import { ConsistencyPanel } from "@/components/consistency-panel";
import { DraftEditor } from "@/components/draft-editor";
import { EnglishConversation } from "@/components/english-conversation";
import { StoryBoard } from "@/components/story-board";
import { useStatementEnglish } from "@/components/statement-english";
import { MissingInfoPanel } from "@/components/missing-info-panel";
import { OtherVoicesPanel } from "@/components/other-voices-panel";
import { PeoplePanel } from "@/components/people-panel";
import { Recorder } from "@/components/recorder";
import { TranscriptPanel } from "@/components/transcript-panel";
import { VersionHistory } from "@/components/version-history";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { langName } from "@/lib/languages";
import type { Block, ConsistencyAlert, Draft, MissingField, OtherSpeaker, Segment } from "@/lib/types";
import { useComplainantLanguage } from "@/lib/complainant-language";
import { useComplaint } from "@/lib/use-complaint";

const bySeq = (a: Segment, b: Segment) => a.seq - b.seq;

/** Step 2: the statement (all corrections applied) + Step 3: add more details, any number of times. */
export default function StatementPage() {
  const { id } = useParams<{ id: string }>();
  const [complainantLanguage, setComplainantLanguage] = useComplainantLanguage(id);
  const router = useRouter();
  const { complaint: c, error, reload } = useComplaint(id);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [hover, setHover] = useState<Set<string>>(new Set());
  const [alertHover, setAlertHover] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [recording, setRecording] = useState(false);
  const [converting, setConverting] = useState(false);
  const [showHeard, setShowHeard] = useState(false);
  const [showConversation, setShowConversation] = useState(false);
  const [conversationTab, setConversationTab] = useState<"original" | "english">("original");
  const [showDetails, setShowDetails] = useState<boolean | null>(null);
  const [problem, setProblem] = useState<{ msg: string; list: string[] } | null>(null);

  useEffect(() => {
    if (!c) return;
    if (c.status === "finalized" || c.status === "purged" || c.status === "deleted") router.replace(`/complaints/${id}/finalize`);
    setDraft(c.draft);
    setSegments(c.segments);
  }, [c, id, router]);

  const uncited = useMemo(
    () => new Set((draft?.content.draft_flags ?? []).filter((f) => f.code === "UNCITED_SEGMENT").map((f) => f.evidence ?? "")),
    [draft],
  );
  // what was said after the statement was made, and not yet submitted into it
  const newTurns = useMemo(() => {
    if (!draft) return [];
    const used = new Set(draft.content.blocks.flatMap((b) => b.source_segment_ids));
    draft.content.omitted_segments.forEach((o) => used.add(o.segment_id));
    return segments.filter((s) => !used.has(s.id)).sort(bySeq);
  }, [draft, segments]);
  const statementBlocks = useMemo(() => (draft?.content.blocks ?? []).filter((b) => !b.addition), [draft]);
  const additionBlocks = useMemo(() => (draft?.content.blocks ?? []).filter((b) => b.addition), [draft]);
  const english = useStatementEnglish(id, draft?.content.blocks ?? [], c?.narration_language ?? "en");
  const pendingIds = useMemo(() => new Set(draft?.content.pending_addition_turns ?? []), [draft]);
  const heardForAddition = useMemo(() => segments.filter((s) => pendingIds.has(s.id) || newTurns.includes(s)).sort(bySeq),
    [segments, pendingIds, newTurns]);
  const hasPending = additionBlocks.length > 0 || pendingIds.size > 0;
  const prefilledCount = Object.keys(c?.complainant.prefilled ?? {}).length;
  const detailsOpen = showDetails ?? (prefilledCount > 0 || !c?.complainant.name);

  const fail = (e: unknown, fallback: Draft | null) => {
    if (e instanceof ApiError) {
      setProblem({ msg: e.message, list: e.problemList });
      if (e.status === 409) reload(); else if (fallback) setDraft(fallback);
    }
  };

  const save = async (blocks: Block[], missing?: MissingField[], alerts?: ConsistencyAlert[], others?: OtherSpeaker[]) => {
    if (!draft) return;
    const m = missing ?? draft.content.missing_fields;
    const a = alerts ?? draft.content.consistency_alerts ?? [];
    const o = others ?? draft.content.other_speakers ?? [];
    setDraft({ ...draft, content: { ...draft.content, blocks, missing_fields: m, consistency_alerts: a, other_speakers: o } });  // optimistic
    setSaving(true);
    setProblem(null);
    try {
      setDraft(await api.put<Draft>(`/complaints/${id}/draft`, {
        base_version: draft.version, blocks, missing_fields: m,
        consistency_alerts: a.map((x) => ({ id: x.id, status: x.status })),
        other_speakers: o.filter((x) => x.id).map((x) => ({ id: x.id, status: x.status })),
      }));
    } catch (e) { fail(e, draft); } finally { setSaving(false); }
  };

  const regenerate = async () => {
    if (!confirm("Re-create the whole statement from the conversation? Your current edits remain available in History.")) return;
    setSaving(true);
    try { await api.post<Draft>(`/complaints/${id}/draft/generate`); await reload(); } catch (e) { fail(e, null); } finally { setSaving(false); }
  };

  /** Step 3a: on Stop, convert what was heard into statement sentences (questions left out) — a proposal. */
  const convertAddition = async () => {
    setConverting(true);
    setProblem(null);
    try {
      await api.post<Draft>(`/complaints/${id}/draft/incorporate?as_addition=true`);
      await reload();          // proposal + any newly filled complainant details
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 422)) fail(e, null);   // 422 = nothing new was heard
    } finally { setConverting(false); }
  };

  /** Step 3b: Submit — the proposed sentences join the main statement. */
  const submitAddition = () => draft && save(draft.content.blocks.map((b) => ({ ...b, addition: false })));

  /** Discard the proposal and what was heard for it. */
  const discardAddition = async () => {
    if (!draft || !confirm("Discard these additional details? What was heard for them is deleted.")) return;
    await save(statementBlocks);
    for (const sgm of heardForAddition) {
      try { await api.del(`/complaints/${id}/segments/${sgm.id}`); } catch { /* already gone */ }
    }
    await reload();
  };

  const tileTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const onStopped = useCallback(() => { convertAddition(); }, [id]);
  const upsert = (s: Segment) => setSegments((prev) => (prev.some((x) => x.id === s.id) ? prev.map((x) => (x.id === s.id ? s : x)) : [...prev, s]));
  // edits to already-used conversation -> save so the server re-checks the statement against the corrected text
  const onConversationChange = (list: Segment[]) => {
    const keep = heardForAddition.filter((t) => !list.some((x) => x.id === t.id));   // the panel shows only used turns
    setSegments([...list, ...keep].sort(bySeq));
    if (draft) save(draft.content.blocks);
  };
  // edits to the not-yet-submitted additional details -> no statement re-check needed yet
  const onNewTurnsChange = (updated: Segment[]) => {
    const newIds = new Set(heardForAddition.map((t) => t.id));
    setSegments((prev) => [...prev.filter((s) => !newIds.has(s.id)), ...updated].sort(bySeq));
  };

  return (
    <AppShell roles={["officer", "sho"]}>
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      {c && (
        <>
          <ComplaintHeader c={c} step="review" onLanguageChanged={reload} actions={
            draft && (
              <>
                {saving && <span className="flex items-center gap-1 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Saving</span>}
                <VersionHistory complaintId={id} currentVersion={draft.version} language={c.narration_language} disabled={saving} onRestored={setDraft} />
                <Button variant="outline" size="sm" onClick={regenerate} disabled={saving}><RefreshCw /> Re-create statement</Button>
                <Button size="sm" disabled={saving || draft.readiness.length > 0 || !c.complainant.name || newTurns.length > 0}
                        title={newTurns.length > 0 || hasPending ? "Submit or discard the additional details first" : undefined}
                        onClick={() => router.push(`/complaints/${id}/readback`)}>
                  <BookOpenCheck /> Read back to complainant
                </Button>
              </>
            )
          } />
          {!c.complainant.name && (
            <Alert variant="warning" className="mb-3"><AlertDescription>Complainant name is missing. Add it on the <Link className="underline" href={`/complaints/${id}/record`}>Record</Link> step.</AlertDescription></Alert>
          )}
          {c.status === "read_back" && (
            <Alert variant="warning" className="mb-3"><AlertDescription>Read-back has started. Any change here sends the complaint back and it must be read back again.</AlertDescription></Alert>
          )}
          {problem && (
            <Alert variant="destructive" className="mb-3">
              <AlertTitle>{problem.msg}</AlertTitle>
              {problem.list.length > 0 && <AlertDescription><ul className="list-disc pl-5">{problem.list.map((p) => <li key={p}>{p}</li>)}</ul></AlertDescription>}
            </Alert>
          )}
          {!draft ? (
            <Card><CardContent className="p-6">No statement yet. <Link className="underline" href={`/complaints/${id}/record`}>Record the conversation first.</Link></CardContent></Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
              <div className="space-y-4">
                <ComplainantForm key={JSON.stringify(c.complainant)} complaintId={id} initial={c.complainant} compact
                                 open={detailsOpen} onToggle={() => setShowDetails(!detailsOpen)} />
                {/* STEP 2 — the statement with all corrections applied */}
                <section>
                  <h2 className="mb-2 flex items-baseline gap-2 text-lg font-semibold">
                    Statement <span className="text-xs font-normal text-muted-foreground">v{draft.version} · first person · {langName(c.narration_language)}</span>
                  </h2>
                  <DraftEditor blocks={statementBlocks} segments={segments} language={c.narration_language} disabled={saving} complaintId={id}
                               english={english.lines} englishBusy={english.busy}
                               onChange={(b) => save([...b, ...additionBlocks])} onHover={(ids) => setHover(new Set(ids ?? []))} />
                </section>

                {/* STEP 3 — add more details, any number of times */}
                <Card className="border-primary/40">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2"><FilePlus2 className="h-5 w-5 text-primary" /> Add more details</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <Recorder complaintId={id} language={c.narration_language} onSegment={upsert} onStopped={onStopped}
                              complainantLanguage={complainantLanguage} onComplainantLanguageChange={setComplainantLanguage}
                              onRecordingChange={setRecording} title="Record additional information"
                              disabled={saving || converting}
                              description="Ask your questions and let the complainant answer. When you press Stop, the answers are turned into statement sentences — questions are left out." />
                    {converting && (
                      <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Turning the answers into statement sentences…</p>
                    )}

                    {additionBlocks.length > 0 && (
                      <div className="space-y-2 rounded-lg border-2 border-primary/40 bg-primary/5 p-3">
                        <p className="text-sm font-semibold">To be added to the statement</p>
                        <DraftEditor blocks={additionBlocks} segments={segments} language={c.narration_language} disabled={saving} hideAdd complaintId={id}
                                     english={english.lines} englishBusy={english.busy}
                                     onChange={(b) => save([...statementBlocks, ...b])} onHover={(ids) => setHover(new Set(ids ?? []))} />
                        <div className="flex flex-wrap gap-2">
                          <Button size="lg" className="flex-1" onClick={submitAddition} disabled={saving || recording || converting}>
                            {saving ? <Loader2 className="animate-spin" /> : <FilePlus2 />} Submit — add to the statement
                          </Button>
                          <Button size="lg" variant="outline" onClick={discardAddition} disabled={saving || recording || converting}><Trash2 /> Discard</Button>
                        </div>
                      </div>
                    )}
                    {additionBlocks.length === 0 && pendingIds.size > 0 && !converting && (
                      <Alert>
                        <AlertDescription className="space-y-2">
                          <p>Only questions were heard, so there is nothing to add to the statement. Anything that needs the complainant’s confirmation is listed on the right.</p>
                          <div className="flex gap-2">
                            <Button size="sm" onClick={() => save(statementBlocks)} disabled={saving}>OK</Button>
                            <Button size="sm" variant="outline" onClick={discardAddition} disabled={saving}>Discard recording</Button>
                          </div>
                        </AlertDescription>
                      </Alert>
                    )}
                    {newTurns.length > 0 && !recording && !converting && (
                      <Button variant="outline" className="w-full" onClick={convertAddition} disabled={saving}>
                        <FilePlus2 /> Turn what was heard into statement sentences ({newTurns.length})
                      </Button>
                    )}

                    {heardForAddition.length > 0 && (
                      <div>
                        <button type="button" className="flex items-center gap-1 text-xs text-muted-foreground underline" onClick={() => setShowHeard((v) => !v)}>
                          {showHeard ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                          Show what was heard ({heardForAddition.length}) — includes your questions; not part of the complaint
                        </button>
                        {showHeard && (
                          <div className="mt-2">
                            <TranscriptPanel complaintId={id} segments={heardForAddition} onChange={onNewTurnsChange} language={c.narration_language} hideTyping />
                          </div>
                        )}
                      </div>
                    )}
                    {!hasPending && newTurns.length === 0 && (
                      <TranscriptPanel complaintId={id} segments={[]} language={c.narration_language}
                                       onChange={(list) => { onNewTurnsChange(list); if (list.length) setTimeout(convertAddition, 0); }} />
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <button type="button" className="flex w-full items-center gap-2 p-4 text-left font-semibold" onClick={() => setShowConversation((v) => !v)}>
                    {showConversation ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    Full conversation ({segments.length})
                  </button>
                  {showConversation && (
                    <CardContent className="space-y-3">
                      {c.narration_language !== "en" && (
                        <div className="inline-flex rounded-lg border bg-muted/40 p-1 text-sm" role="tablist">
                          {(["original", "english"] as const).map((t) => (
                            <button key={t} type="button" role="tab" aria-selected={conversationTab === t}
                                    onClick={() => setConversationTab(t)}
                                    className={`rounded-md px-3 py-1 font-medium ${conversationTab === t ? "bg-background shadow-sm" : "text-muted-foreground"}`}>
                              {t === "original" ? `In ${langName(c.narration_language)}` : "In English"}
                            </button>
                          ))}
                        </div>
                      )}
                      {conversationTab === "english" && c.narration_language !== "en" ? (
                        <EnglishConversation complaintId={id} segments={segments.filter((s) => !heardForAddition.includes(s))} />
                      ) : (
                        <TranscriptPanel complaintId={id} segments={segments.filter((s) => !heardForAddition.includes(s))} onChange={onConversationChange}
                                         highlight={hover} alertIds={alertHover} uncited={uncited} language={c.narration_language} readOnly={false} />
                      )}
                    </CardContent>
                  )}
                </Card>
              </div>

              <aside className="space-y-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:self-start lg:overflow-y-auto">
                <StoryBoard complaintId={id} segments={segments} language={c.narration_language} columns={2}
                            onHover={(ids) => setHover(new Set(ids ?? []))} disabled={saving}
                            missing={draft.content.missing_fields} onMissingChange={(m) => save(draft.content.blocks, m)}
                            people={draft.content.people ?? []} complainantName={c.complainant.name}
                            onAnswered={(sg) => {
                              upsert(sg);
                              // answers given in a tile become a proposed addition (submit or discard, as usual)
                              if (tileTimer.current) clearTimeout(tileTimer.current);
                              tileTimer.current = setTimeout(() => void convertAddition(), 3000);
                            }} />
                <ConfirmPanel content={draft.content} language={c.narration_language} onHover={(ids) => setHover(new Set(ids ?? []))} />
                <MissingInfoPanel content={draft.content} readiness={draft.readiness} language={c.narration_language} disabled={saving}
                                  showMissing={false}
                                  onMissingChange={(m) => save(draft.content.blocks, m)}
                                  onHover={(ids) => setHover(new Set(ids ?? []))} />
                <ConsistencyPanel alerts={draft.content.consistency_alerts ?? []} segments={segments} language={c.narration_language}
                                  checking={converting} disabled={saving}
                                  onHover={(ids) => setAlertHover(new Set(ids ?? []))}
                                  onStatus={(aid, st) => save(draft.content.blocks, undefined,
                                    (draft.content.consistency_alerts ?? []).map((a) => (a.id === aid ? { ...a, status: st } : a)))} />
                <OtherVoicesPanel speakers={draft.content.other_speakers ?? []} unclear={draft.content.unclear_parts ?? []}
                                  language={c.narration_language} disabled={saving}
                                  onHover={(ids) => setAlertHover(new Set(ids ?? []))}
                                  onStatus={(oid, st) => save(draft.content.blocks, undefined, undefined,
                                    (draft.content.other_speakers ?? []).map((o) => (o.id === oid ? { ...o, status: st } : o)))} />
                <PeoplePanel people={draft.content.people ?? []} language={c.narration_language} onHover={(ids) => setHover(new Set(ids ?? []))} />
              </aside>
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
