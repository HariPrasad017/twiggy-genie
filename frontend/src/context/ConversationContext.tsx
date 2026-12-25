import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import {
  addToCart,
  getConversationMessages,
  listConversations,
  streamChat,
} from "../api/client";
import {
  ChatMessage,
  OrderingModeType,
  RecommendedDish,
  ToolCallTrace,
} from "../types";

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "Hi! I'm Genie, your food companion. Tell me what you're craving—like \"dosa\", \"spicy vegetarian dinner under ₹300\", or \"no peanuts\"—and I'll find safe options for you to choose from.",
};

interface ConversationContextValue {
  messages: ChatMessage[];
  conversationId: string | null;
  streaming: boolean;
  restoring: boolean;
  providerName: string | null;
  sendMessage: (text: string) => Promise<void>;
  addRecommendedDish: (dish: RecommendedDish, messageId?: string) => Promise<void>;
  startNewConversation: () => void;
  resetClientConversation: () => void;
}

const ConversationContext = createContext<ConversationContextValue | null>(null);

interface ConversationProviderProps {
  token: string | null;
  onCartOrOrderChanged: () => void;
  onOrderingModeChanged?: (mode: OrderingModeType) => void;
  children: React.ReactNode;
}

export const ConversationProvider: React.FC<ConversationProviderProps> = ({
  token,
  onCartOrOrderChanged,
  onOrderingModeChanged,
  children,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [providerName, setProviderName] = useState<string | null>(null);

  const inFlightRef = useRef<boolean>(false);
  const addingDishRef = useRef<boolean>(false);
  const loadedTokenRef = useRef<string | null>(null);
  const convIdRef = useRef<string | null>(null);

  useEffect(() => {
    convIdRef.current = conversationId;
  }, [conversationId]);

  const resetClientConversation = useCallback(() => {
    loadedTokenRef.current = null;
    inFlightRef.current = false;
    convIdRef.current = null;
    setConversationId(null);
    setMessages([WELCOME_MESSAGE]);
    setStreaming(false);
    setRestoring(false);
    setProviderName(null);
  }, []);

  const startNewConversation = useCallback(() => {
    if (inFlightRef.current || streaming) return;
    convIdRef.current = null;
    setConversationId(null);
    setMessages([WELCOME_MESSAGE]);
    setProviderName(null);
  }, [streaming]);

  // Restore the authenticated user's latest persisted conversation from PostgreSQL on login / refresh
  useEffect(() => {
    if (!token) {
      resetClientConversation();
      return;
    }
    if (loadedTokenRef.current === token) return;
    loadedTokenRef.current = token;

    let cancelled = false;
    setRestoring(true);
    (async () => {
      try {
        const convs = await listConversations(token);
        if (cancelled) return;
        if (convs && convs.length > 0) {
          const latest = convs[0];
          const persisted = await getConversationMessages(token, latest.id);
          if (cancelled) return;
          if (persisted && persisted.length > 0) {
            setConversationId(latest.id);
            convIdRef.current = latest.id;
            setMessages(
              persisted.map((m) => ({
                id: m.id,
                role: m.role,
                content: m.content,
                created_at: m.created_at,
                tool_calls: m.tool_calls || [],
                presentation: m.presentation,
                recommended_dishes: m.recommended_dishes,
                recommended_restaurants: m.recommended_restaurants,
              }))
            );
            return;
          }
        }
        setConversationId(null);
        convIdRef.current = null;
        setMessages([WELCOME_MESSAGE]);
      } catch {
        // Keep welcome message on transient error; never block the rest of the app
      } finally {
        if (!cancelled) setRestoring(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [token, resetClientConversation]);

  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!token || !trimmed || inFlightRef.current || streaming) return;
      inFlightRef.current = true;

      const userMsg: ChatMessage = {
        id: `u-${Date.now()}`,
        role: "user",
        content: trimmed,
        created_at: new Date().toISOString(),
      };
      const assistantId = `a-${Date.now()}`;
      const assistantPlaceholder: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        tool_calls: [],
      };

      setMessages((prev) => [...prev, userMsg, assistantPlaceholder]);
      setStreaming(true);

      const collectedTools: ToolCallTrace[] = [];

      try {
        await streamChat(
          token,
          { message: trimmed, conversation_id: convIdRef.current },
          {
            onMeta: (meta) => {
              convIdRef.current = meta.conversation_id;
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
            },
            onDone: (done) => {
              convIdRef.current = done.conversation_id;
              setConversationId(done.conversation_id);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        content: done.reply,
                        presentation: done.presentation,
                        tool_calls: done.tool_calls,
                        recommended_dishes: done.recommended_dishes,
                        recommended_restaurants: done.recommended_restaurants,
                        applied_filters: done.applied_filters,
                        provider: done.provider,
                      }
                    : m
                )
              );
              const lowerReply = (done.reply || "").toLowerCase();
              const mutating =
                done.presentation === "cart_summary" ||
                lowerReply.includes("updated your saved meal budget") ||
                done.tool_calls.some((t) =>
                  ["add_to_cart", "place_order", "cancel_order", "preview_order"].includes(t.tool)
                );
              if (mutating) {
                onCartOrOrderChanged();
              }
              if (lowerReply.includes("switched to **mixed / family**")) {
                onOrderingModeChanged?.("mixed");
              } else if (lowerReply.includes("switched back to **individual**")) {
                onOrderingModeChanged?.("individual");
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
    },
    [token, streaming, onCartOrOrderChanged, onOrderingModeChanged]
  );

  const addRecommendedDish = useCallback(
    async (dish: RecommendedDish, messageId?: string) => {
      if (!token) return;
      let latestDishMsgId: string | null = null;
      for (let i = messages.length - 1; i >= 0; i--) {
        const m = messages[i];
        if (
          m.role === "assistant" &&
          m.presentation !== "category_summary" &&
          m.recommended_dishes &&
          m.recommended_dishes.length > 0
        ) {
          latestDishMsgId = m.id;
          break;
        }
      }
      if (messageId && latestDishMsgId && messageId !== latestDishMsgId) {
        throw new Error("This menu card is from an earlier result. Please use the latest menu shown below.");
      }
      if (addingDishRef.current) return;
      addingDishRef.current = true;
      try {
        const cart = await addToCart(token, dish.id, 1);
        const matched = cart.items.find((i) => i.dish_id === dish.id);
        const verifiedId = matched ? matched.dish_id : dish.id;
        const verifiedRest = matched ? matched.restaurant_name : dish.restaurant_name;
        onCartOrOrderChanged();
        setMessages((prev) => [
          ...prev,
          {
            id: `sys-${Date.now()}`,
            role: "assistant",
            presentation: "cart_summary",
            content: `Added **${dish.name}** (\`${verifiedId}\`, ₹${dish.price}) from **${verifiedRest}** to your cart. Say **checkout** or use the cart panel when you're ready to preview and confirm.`,
          },
        ]);
      } finally {
        addingDishRef.current = false;
      }
    },
    [token, messages, onCartOrOrderChanged]
  );

  return (
    <ConversationContext.Provider
      value={{
        messages,
        conversationId,
        streaming,
        restoring,
        providerName,
        sendMessage,
        addRecommendedDish,
        startNewConversation,
        resetClientConversation,
      }}
    >
      {children}
    </ConversationContext.Provider>
  );
};

export function useConversation(): ConversationContextValue {
  const ctx = useContext(ConversationContext);
  if (!ctx) {
    throw new Error("useConversation must be used within a ConversationProvider");
  }
  return ctx;
}
