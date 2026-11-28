import { client } from "./client";
import type { ChatMessage, ChatThread } from "../types/chat";

export const chatApi = {
  listThreads: () => client.get<{ threads: ChatThread[] }>("/api/v1/chat/threads").then((r) => r.data.threads),

  start: (payload: { message: string; candidate_id?: string; job_id?: string }) =>
    client.post<ChatThread>("/api/v1/chat/threads", payload).then((r) => r.data),

  messages: (threadId: string) =>
    client
      .get<{ thread: ChatThread; messages: ChatMessage[] }>(`/api/v1/chat/threads/${threadId}/messages`)
      .then((r) => r.data),

  send: (threadId: string, body: string) =>
    client.post<ChatMessage>(`/api/v1/chat/threads/${threadId}/messages`, { body }).then((r) => r.data),
};
