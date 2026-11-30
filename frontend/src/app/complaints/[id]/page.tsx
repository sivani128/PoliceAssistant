"use client";
import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import type { ComplaintDetail } from "@/lib/types";

const STEP = { recording: "record", review: "review", read_back: "readback", finalized: "finalize", purged: "finalize", deleted: "" } as const;

export default function ComplaintIndex() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  useEffect(() => {
    api.get<ComplaintDetail>(`/complaints/${id}`).then((c) =>
      router.replace(c.status === "deleted" ? "/complaints?status=deleted" : `/complaints/${id}/${STEP[c.status]}`));
  }, [id, router]);
  return null;
}
