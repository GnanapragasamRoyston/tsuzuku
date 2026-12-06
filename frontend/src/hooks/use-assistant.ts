/** Assistant IA (phase 14, ADR 018) : POST /me/assistant, question sur le projet ou explication. */
"use client";

import { useMutation } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { AssistantResponse } from "@/lib/types";

export function useAsk() {
  return useMutation({
    mutationFn: (question: string) =>
      apiFetch<AssistantResponse>("/me/assistant", { method: "POST", body: { type: "ask", question } }),
  });
}

export function useExplain() {
  return useMutation({
    mutationFn: (mediaId: number) =>
      apiFetch<AssistantResponse>("/me/assistant", { method: "POST", body: { type: "explain", media_id: mediaId } }),
  });
}
