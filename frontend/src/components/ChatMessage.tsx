import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import { Bot, Clock, Flame, Plus, ShieldCheck, User as UserIcon } from "lucide-react";
import { ChatMessage as ChatMessageType, RecommendedDish, ToolCallTrace } from "../types";
import { ToolExecutionCard } from "./ToolExecutionCard";

function normalizeMarkdown(raw: string): string {
  if (!raw) return "";
  return raw
    .replace(/\\([*_`~])/g, "$1")
    .replace(/\r\n/g, "\n");
}

interface ChatMessageProps {
  message: ChatMessageType;
  isStreaming?: boolean;
  onAddRecommendedDish?: (dish: RecommendedDish) => Promise<void>;
}

function deriveSafetyChecks(toolCalls?: ToolCallTrace[]): string[] {
  if (!toolCalls || toolCalls.length === 0) return [];
  const checks = new Set<string>();
  for (const tc of toolCalls) {
    if (tc.is_error) continue;
    if (tc.tool === "search_restaurants") {
      checks.add("Restaurant availability checked");
      checks.add("Dietary & allergen filters applied");
    }
    if (tc.tool === "get_menu") {
      checks.add("Menu safety checked");
    }
    if (tc.tool === "add_to_cart") {
      checks.add("Diet & allergen rules verified");
    }
    if (tc.tool === "preview_order") {
      checks.add("Order preview & budget checked");
    }
  }
  return Array.from(checks);
}

export const ChatMessage: React.FC<ChatMessageProps> = ({
  message,
  isStreaming,
  onAddRecommendedDish,
}) => {
  const isUser = message.role === "user";
  const safetyChecks = !isUser ? deriveSafetyChecks(message.tool_calls) : [];
  const [addingId, setAddingId] = useState<string | null>(null);

  const handleAdd = async (dish: RecommendedDish) => {
    if (!onAddRecommendedDish || addingId) return;
    setAddingId(dish.id);
    try {
      await onAddRecommendedDish(dish);
    } finally {
      setAddingId(null);
    }
  };

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="w-8 h-8 rounded-2xl bg-[#EF654A] text-white flex items-center justify-center shrink-0 mt-0.5 shadow-warm-sm">
          <Bot className="w-4 h-4" />
        </div>
      )}

      <div className={`max-w-[88%] sm:max-w-[80%] space-y-2.5 ${isUser ? "items-end" : ""}`}>
        {!isUser && message.tool_calls && message.tool_calls.length > 0 && (
          <div className="space-y-1.5">
            {message.tool_calls.map((tc, idx) => (
              <ToolExecutionCard key={`${tc.tool}-${idx}`} trace={tc} />
            ))}
          </div>
        )}

        <div
          className={`px-4 py-3 rounded-2xl text-sm leading-relaxed shadow-warm-sm ${
            isUser
              ? "bg-[#482C42] text-white rounded-br-sm whitespace-pre-wrap"
              : "bg-white border border-[#EBC7BE] text-[#252323] rounded-bl-sm"
          }`}
        >
          {isUser ? (
            message.content
          ) : message.content ? (
            <div className="space-y-2 [&>p:last-child]:mb-0">
              <ReactMarkdown
                components={{
                  p: ({ children }) => <p className="leading-relaxed">{children}</p>,
                  strong: ({ children }) => (
                    <strong className="font-semibold text-[#252323]">{children}</strong>
                  ),
                  em: ({ children }) => <em className="italic opacity-90">{children}</em>,
                  ul: ({ children }) => (
                    <ul className="list-disc pl-5 space-y-1">{children}</ul>
                  ),
                  ol: ({ children }) => (
                    <ol className="list-decimal pl-5 space-y-1.5">{children}</ol>
                  ),
                  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
                  code: ({ children }) => (
                    <code className="px-1.5 py-0.5 rounded bg-[#F7EFE5] text-[#482C42] font-mono text-xs">
                      {children}
                    </code>
                  ),
                }}
              >
                {normalizeMarkdown(message.content)}
              </ReactMarkdown>
            </div>
          ) : isStreaming ? (
            "Checking safe restaurants and menus for you..."
          ) : (
            ""
          )}
          {isStreaming && message.content && (
            <span className="inline-block w-1.5 h-4 ml-1 bg-[#EF654A] align-middle animate-pulse" />
          )}
        </div>

        {/* Interactive Recommended Dish Cards with explicit Add to Cart */}
        {!isUser && message.recommended_dishes && message.recommended_dishes.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-0.5">
            {message.recommended_dishes.map((d) => (
              <div
                key={d.id}
                className="p-3 rounded-2xl bg-white border border-[#EBC7BE] shadow-warm-sm flex flex-col justify-between gap-2"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-display font-bold text-xs text-[#252323]">
                      {d.name}
                    </div>
                    <span className="font-bold text-xs text-[#EF654A] shrink-0">
                      ₹{d.price}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#6A5F5F]">{d.restaurant_name}</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-[#6A5F5F]">
                    <span className="inline-flex items-center gap-0.5">
                      <Flame className="w-3 h-3 text-[#C88925]" /> {d.spice_level}/5
                    </span>
                    {d.estimated_eta_minutes && (
                      <span className="inline-flex items-center gap-0.5">
                        <Clock className="w-3 h-3" /> ~{d.estimated_eta_minutes}m
                      </span>
                    )}
                    {d.jain_friendly && (
                      <span className="px-1.5 py-0.5 rounded-full bg-[#27845B]/10 text-[#27845B] font-medium">
                        Jain
                      </span>
                    )}
                  </div>
                </div>

                {onAddRecommendedDish && (
                  <button
                    type="button"
                    disabled={addingId === d.id}
                    onClick={() => handleAdd(d)}
                    className="w-full py-1.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-xs font-semibold flex items-center justify-center gap-1 transition disabled:opacity-50"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    {addingId === d.id ? "Adding..." : "Add to Cart"}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {safetyChecks.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-0.5">
            {safetyChecks.map((label) => (
              <span
                key={label}
                className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#27845B]/10 border border-[#27845B]/25 text-[11px] font-medium text-[#27845B]"
              >
                <ShieldCheck className="w-3 h-3" />
                {label}
              </span>
            ))}
          </div>
        )}
      </div>

      {isUser && (
        <div className="w-8 h-8 rounded-2xl bg-[#F7EFE5] border border-[#EBC7BE] text-[#482C42] flex items-center justify-center shrink-0 mt-0.5">
          <UserIcon className="w-4 h-4" />
        </div>
      )}
    </div>
  );
};
