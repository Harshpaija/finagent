import { create } from "zustand";
import { api, streamChat } from "@/lib/api";
import type { AgentStep, Citation, Message, StreamEvent } from "@/types";

interface ChatState {
  conversationId: string | null;
  messages: Message[];
  selectedDocIds: string[];
  isStreaming: boolean;
  activeCitation: Citation | null;
  abort: AbortController | null;

  setSelectedDocs: (ids: string[]) => void;
  openCitation: (c: Citation | null) => void;
  newConversation: () => void;
  loadConversation: (id: string) => Promise<void>;
  send: (query: string, onConversation?: (id: string) => void) => Promise<void>;
  regenerate: (onConversation?: (id: string) => void) => Promise<void>;
  stop: () => void;
  setFeedback: (messageId: string, rating: "up" | "down") => Promise<void>;
}

const uid = () => Math.random().toString(36).slice(2);

function upsertStep(steps: AgentStep[], ev: AgentStep): AgentStep[] {
  const next = [...steps];
  // a "running" event opens a new step; completed/failed closes the latest open step of that agent
  if (ev.status === "running") return [...next, ev];
  for (let i = next.length - 1; i >= 0; i--) {
    if (next[i].agent === ev.agent && next[i].status === "running") {
      next[i] = ev;
      return next;
    }
  }
  return [...next, ev];
}

export const useChat = create<ChatState>((set, get) => ({
  conversationId: null,
  messages: [],
  selectedDocIds: [],
  isStreaming: false,
  activeCitation: null,
  abort: null,

  setSelectedDocs: (ids) => set({ selectedDocIds: ids }),
  openCitation: (c) => set({ activeCitation: c }),

  newConversation() {
    get().abort?.abort();
    set({ conversationId: null, messages: [], isStreaming: false, activeCitation: null });
  },

  async loadConversation(id) {
    get().abort?.abort();
    const conv = await api.conversation(id);
    set({ conversationId: id, messages: conv.messages, isStreaming: false, activeCitation: null });
  },

  async send(query, onConversation) {
    if (get().isStreaming || !query.trim()) return;
    const assistantId = uid();
    const controller = new AbortController();
    set((s) => ({
      isStreaming: true,
      abort: controller,
      messages: [
        ...s.messages,
        { id: uid(), role: "user", content: query, citations: [] },
        { id: assistantId, role: "assistant", content: "", citations: [], streaming: true, workflow: [] },
      ],
    }));
    const patch = (fn: (m: Message) => Message) =>
      set((s) => ({ messages: s.messages.map((m) => (m.id === assistantId ? fn(m) : m)) }));

    const onEvent = (e: StreamEvent) => {
      switch (e.type) {
        case "conversation":
          set({ conversationId: e.conversation_id });
          onConversation?.(e.conversation_id);
          break;
        case "agent_status":
          patch((m) => ({ ...m, workflow: upsertStep(m.workflow ?? [], e) }));
          break;
        case "token":
          patch((m) => ({ ...m, content: m.content + e.content }));
          break;
        case "citations":
          patch((m) => ({ ...m, citations: e.citations }));
          break;
        case "calculation":
          patch((m) => ({ ...m, calculations: e.results }));
          break;
        case "verification":
          patch((m) => ({ ...m, verification: e.result }));
          break;
        case "done":
          patch((m) => ({ ...m, id: e.message_id ?? m.id, content: e.answer || m.content, streaming: false }));
          break;
        case "error":
          patch((m) => ({ ...m, streaming: false, error: e.message }));
          break;
      }
    };

    try {
      const { conversationId, selectedDocIds } = get();
      await streamChat({ query, conversation_id: conversationId, document_ids: selectedDocIds.length ? selectedDocIds : undefined }, onEvent, controller.signal);
    } catch (err) {
      if ((err as Error).name !== "AbortError") patch((m) => ({ ...m, streaming: false, error: (err as Error).message }));
    } finally {
      patch((m) => ({ ...m, streaming: false }));
      set({ isStreaming: false, abort: null });
    }
  },

  async regenerate(onConversation) {
    const { messages, isStreaming } = get();
    if (isStreaming) return;
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    // drop the last assistant reply locally; the backend keeps history, so the new answer is appended there too
    set({ messages: messages.slice(0, messages.lastIndexOf(lastUser)) });
    await get().send(lastUser.content, onConversation);
  },

  stop() {
    get().abort?.abort();
  },

  async setFeedback(messageId, rating) {
    set((s) => ({ messages: s.messages.map((m) => (m.id === messageId ? { ...m, feedback: rating } : m)) }));
    try {
      await api.feedback(messageId, rating);
    } catch {
      /* feedback is best-effort */
    }
  },
}));
