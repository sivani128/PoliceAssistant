import { Badge } from "@/components/ui/badge";
import type { ComplaintStatus } from "@/lib/types";

const MAP: Record<ComplaintStatus, { label: string; variant: "secondary" | "warning" | "default" | "success" | "outline" }> = {
  recording: { label: "Recording", variant: "secondary" },
  review: { label: "In review", variant: "warning" },
  read_back: { label: "Read-back", variant: "default" },
  finalized: { label: "Finalized", variant: "success" },
  purged: { label: "Finalized · draft deleted", variant: "outline" },
  deleted: { label: "Deleted", variant: "outline" },
};

export function StatusBadge({ status }: { status: ComplaintStatus }) {
  const s = MAP[status];
  return <Badge variant={s.variant}>{s.label}</Badge>;
}
