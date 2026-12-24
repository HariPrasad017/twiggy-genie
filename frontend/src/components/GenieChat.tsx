import React, { useEffect, useRef, useState } from "react";
import { Loader2, Send, Sparkles } from "lucide-react";
import { addToCart, streamChat } from "../api/client";
import { ChatMessage as ChatMessageType, RecommendedDish, ToolCallTrace } from "../types";
import { ChatMessage } from "./ChatMessage";
import { StatusIndicator } from "./ui/StatusIndicator";

interface GenieChatProps {
  token: string;
  onCartOrOrderChanged: () => void;
  initialPrompt?: string | null;
  onConsumeInitialPrompt?: () => void;
}

const EXAMPLE_PROMPTS = [
  "Suggest spicy dishes under ₹300",
  "Show Jain-friendly restaurants nearby",
  "Find meals without peanuts",
  "Show my cart",
];

export const GenieChat: React.FC<GenieChatProps> = ({
  token,
  onCartOrOrderChanged,
  initialPrompt,
  onConsumeInitialPrompt,
}) => {
  const [messages, setMessages] = useState<ChatMessageType[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Hi! I'm Genie, your food companion. Tell me what you're craving—like \"dosa\", \"spicy vegetarian dinner under ₹300\", or \"no peanuts\"—and I'll find safe options for you to choose from.",
    },
  ]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [providerName, setProviderName] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const inFlightRef = useRef<boolean>(false);
  const lastInitialPromptRef = useRef<string | null>(null);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || inFlightRef.current || streaming) return;
    inFlightRef.current = true;

    const userMsg: ChatMessageType = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    const assistantId = `a-${Date.now()}`;
    const assistantPlaceholder: ChatMessageType = {
      id: assistantId,
      role: "assistant",
      content: "",
      tool_calls: [],
    };

    setMessages((prev) => [...prev, userMsg, assistantPlaceholder]);
    setInput("");
    setStreaming(true);

    const collectedTools: ToolCallTrace[] = [];

    try {
      await streamChat(
        token,
        { message: trimmed, conversation_id: conversationId },
        {
          onMeta: (meta) => {
            setConversationId(meta.conversation_id);
            setProviderName(meta.provider);
          },
          onToolCall: (tc) => {
            collectedTools.push(tc);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, tool_calls: [...collectedTools] } : m
              )
            );
          },
          onToken: (chunk) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + chunk } : m
              )
            );
            endRef.current?.scrollIntoView({ behavior: "smooth" });
          },
          onDone: (done) => {
            setConversationId(done.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: done.reply,
                      tool_calls: done.tool_calls,
                      recommended_dishes: done.recommended_dishes,
                      provider: done.provider,
                    }
                  : m
              )
            );
            const mutating = done.tool_calls.some((t) =>
              ["add_to_cart", "place_order", "cancel_order", "preview_order"].includes(t.tool)
            );
            if (mutating) {
              onCartOrOrderChanged();
            }
          },
        }
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                content: err instanceof Error ? err.message : "Could not reach Genie right now.",
              }
            : m
        )
      );
    } finally {
      inFlightRef.current = false;
      setStreaming(false);
    }
  };

  useEffect(() => {
    if (
      initialPrompt &&
      initialPrompt !== lastInitialPromptRef.current &&
      !inFlightRef.current &&
      !streaming
    ) {
      lastInitialPromptRef.current = initialPrompt;
      sendMessage(initialPrompt);
      onConsumeInitialPrompt?.();
    }
    if (!initialPrompt) {
      lastInitialPromptRef.current = null;
    }
  }, [initialPrompt]);

  const handleAddRecommended = async (dish: RecommendedDish) => {
    await addToCart(token, dish.id, 1);
    onCartOrOrderChanged();
    setMessages((prev) => [
      ...prev,
      {
        id: `sys-${Date.now()}`,
        role: "assistant",
        content: `Added **${dish.name}** (₹${dish.price}) from **${dish.restaurant_name}** to your cart. Say **checkout** or use the cart panel when you're ready to preview and confirm.`,
      },
    ]);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-11.5rem)] min-h-[540px] bg-[#FFF9F1] rounded-3xl border border-[#EBC7BE] overflow-hidden shadow-warm-md">
      {/* Assistant Header */}
      <div className="px-5 py-3.5 border-b border-[#EBC7BE] bg-white flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#EF654A] text-white flex items-center justify-center shadow-warm-sm">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="font-display text-sm font-bold text-[#252323]">
              Genie Food Concierge
            </div>
            <div className="text-xs text-[#6A5F5F]">
              Checks diet, allergens &amp; budget in real time
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {streaming && <StatusIndicator tone="coral" label="Thinking..." />}
          {providerName && (
            <StatusIndicator
              tone={providerName === "fallback" ? "neutral" : "success"}
              label={
                providerName === "fallback"
                  ? "Engine: Deterministic Fallback"
                  : `Engine: ${providerName.toUpperCase()}`
              }
              dot={false}
            />
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
        {messages.map((m, idx) => (
          <ChatMessage
            key={m.id}
            message={m}
            isStreaming={streaming && idx === messages.length - 1 && m.role === "assistant"}
            onAddRecommendedDish={handleAddRecommended}
          />
        ))}
        <div ref={endRef} />
      </div>

      {/* Suggested Prompts */}
      <div className="px-4 py-2.5 border-t border-[#EBC7BE] bg-[#F7EFE5]/70 flex gap-2 overflow-x-auto">
        {EXAMPLE_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={streaming}
            onClick={() => sendMessage(q)}
            className="shrink-0 text-xs px-3 py-1.5 rounded-full bg-white border border-[#EBC7BE] hover:border-[#EF654A] text-[#482C42] font-medium transition disabled:opacity-50"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="p-3.5 border-t border-[#EBC7BE] bg-white flex gap-2.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie for dosa, spicy veg under ₹300, or checkout..."
          aria-label="Message Genie Assistant"
          className="flex-1 px-4 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold flex items-center gap-2 transition disabled:opacity-50"
        >
          {streaming ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
};
